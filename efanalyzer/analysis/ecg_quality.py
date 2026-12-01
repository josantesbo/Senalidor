"""S100 (S7, S8): evaluación de la calidad del ECG (ECG Signal Quality Assessment) y confianza por latido.

Objetivo: que Señalidor sepa cuándo puede confiar en lo que mide. No cambia la detección de R ni ningún cálculo: lee
la señal y los R ya detectados y devuelve un informe.

Por ventana (10 s en humano, 5 s en rata, 4 s en ratón) calcula:
- muestras ausentes (NaN), tramos planos (sin variación) y saturación (meseta en el extremo del registro);
- amplitud del QRS (pico a pico del ECG filtrado en la banda del detector alrededor de cada R);
- ruido de alta frecuencia (RMS por encima de la banda del QRS, relativo a la amplitud del QRS);
- ruido dentro de la banda del QRS entre latidos (RMS fuera de las ventanas QRS, relativo a la amplitud del QRS);
- deriva de la línea de base (rango de la mediana móvil, relativo a la amplitud del QRS);
- interferencia de red (potencia en 50 o 60 Hz frente al fondo vecino);
- curtosis del ECG filtrado (un ECG con QRS reconocibles tiene curtosis alta; el ruido gaussiano, ≈ 3);
- acuerdo entre dos detectores independientes (bSQI): el del programa y uno de energía de la derivada;
- estabilidad de RR (RR atípicos e implausibles para la especie);
- consistencia morfológica (correlación de cada latido con la plantilla de la ventana).

Con umbrales explícitos (QualityConfig, registrados con el resultado) clasifica cada ventana como Buena, Aceptable,
Deficiente o No evaluable y explica el motivo. El registro recibe el mismo índice según el porcentaje de señal
utilizable (ventanas Buenas o Aceptables) y los motivos más frecuentes.

Los umbrales se fijaron con el corpus sintético de desarrollo de S100 (semillas 1000–1009, ver
S100/S7_calidad/); no están validados con registros reales del laboratorio. Son una ayuda para decidir si un
resultado se usa, no un diagnóstico de la señal.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from scipy import signal as sps

BUENA, ACEPTABLE, DEFICIENTE, NO_EVALUABLE = "Buena", "Aceptable", "Deficiente", "No evaluable"
GRADES = (BUENA, ACEPTABLE, DEFICIENTE, NO_EVALUABLE)
_RANK = {BUENA: 0, ACEPTABLE: 1, DEFICIENTE: 2, NO_EVALUABLE: 3}

# parámetros por especie: ventana (s), banda del QRS (Hz), corte del ruido de alta frecuencia (Hz), semiventana del
# QRS (s), ventana de la mediana móvil de la línea de base (s), tolerancia de acuerdo entre detectores (s), FC
# plausible (lpm), periodo refractario (s), tolerancia de desplazamiento (s)
SPECIES = {
    "humano": dict(window_s=10.0, band=(5.0, 25.0), hf_hz=45.0, qrs_half_s=0.05, base_s=0.6, match_s=0.15,
                   hr_range=(25.0, 230.0), refractory_s=0.25, shift_tol_s=0.010),
    "rata": dict(window_s=5.0, band=(10.0, 60.0), hf_hz=150.0, qrs_half_s=0.012, base_s=0.15, match_s=0.03,
                 hr_range=(120.0, 700.0), refractory_s=0.08, shift_tol_s=0.003),
    "raton": dict(window_s=4.0, band=(10.0, 80.0), hf_hz=200.0, qrs_half_s=0.008, base_s=0.1, match_s=0.02,
                  hr_range=(200.0, 950.0), refractory_s=0.05, shift_tol_s=0.002),
}


@dataclass
class QualityConfig:
    """Umbrales de la clasificación por ventana (fracciones salvo que se indique). Valores de partida fijados con el
    corpus sintético de desarrollo; se registran con cada resultado."""
    # No evaluable
    ne_nan_frac: float = 0.5
    ne_flat_frac: float = 0.5
    ne_sat_frac: float = 0.3
    ne_min_beats: int = 2
    ne_bsqi: float = 0.7
    ne_kurtosis: float = 4.5
    ne_template_r: float = 0.65
    ne_inband_ratio: float = 0.6
    ne_hf_ratio: float = 0.6
    stuck_s: float = 0.08          # meseta en el extremo más larga que esto = electrodo pegado o fuera de rango
    a_clip_frac: float = 0.002     # picos recortados (mesetas cortas en el extremo): amplitudes no fiables
    d_clip_frac: float = 0.05
    d_mains_db: float = 20.0       # red dentro de la banda del QRS: el detector puede tomar la red por QRS
    # Deficiente
    d_nan_frac: float = 0.05
    d_flat_frac: float = 0.10
    d_sat_frac: float = 0.02
    d_bsqi: float = 0.80
    d_template_r: float = 0.80
    d_hf_ratio: float = 0.30
    d_inband_ratio: float = 0.25
    d_rr_atypical_frac: float = 0.30
    # Aceptable (por debajo de Buena)
    a_bsqi: float = 0.95
    a_template_r: float = 0.90
    a_hf_ratio: float = 0.10
    a_inband_ratio: float = 0.10
    a_baseline_ratio: float = 1.0
    a_mains_db: float = 10.0
    a_rr_atypical_frac: float = 0.10
    # registro: porcentaje utilizable (ventanas Buenas o Aceptables)
    rec_good_usable: float = 0.95
    rec_good_buena: float = 0.80
    rec_acceptable_usable: float = 0.80
    rec_deficient_usable: float = 0.30
    rr_atypical_pct: float = 20.0
    extra: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


# --------------------------------------------------------------------------------------------- utilidades
def _bandpass(x, fs, lo, hi, order=2):
    nyq = 0.5 * fs
    hi = min(hi, 0.45 * fs)
    if lo <= 0:
        b, a = sps.butter(order, hi / nyq, btype="low")
    else:
        b, a = sps.butter(order, [lo / nyq, hi / nyq], btype="band")
    return sps.filtfilt(b, a, x)


def _highpass(x, fs, fc, order=2):
    if fc >= 0.45 * fs:
        return None
    b, a = sps.butter(order, fc / (0.5 * fs), btype="high")
    return sps.filtfilt(b, a, x)


def _robust_rms(x):
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return float("nan")
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def _runs(mask, min_len):
    if mask.size == 0:
        return []
    m = np.concatenate([[False], mask, [False]]).astype(np.int8)
    d = np.diff(m)
    s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(int(a), int(b)) for a, b in zip(s, e) if b - a >= min_len]


def _fill_nan(x):
    x = np.asarray(x, dtype=np.float64).copy()
    bad = ~np.isfinite(x)
    if bad.all():
        return np.zeros_like(x), bad
    if bad.any():
        idx = np.arange(x.size)
        x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return x, bad


def second_detector(x, fs, species: str) -> np.ndarray:
    """Detector independiente del principal: energía de la derivada del ECG filtrado, integrada en una ventana
    móvil, con umbral adaptativo por tramos de 5 s. Devuelve índices de R (máximo |filtrado| junto al pico de
    energía). Solo se usa para el acuerdo entre detectores (bSQI) y la revisión de latidos."""
    p = SPECIES.get(species, SPECIES["humano"])
    xf, _ = _fill_nan(x)
    lo, hi = p["band"]
    if 0.45 * fs <= lo:
        return np.zeros(0, dtype=np.int64)
    y = _bandpass(xf, fs, lo, hi)
    d = np.diff(y, prepend=y[0])
    e = d * d
    w = max(int(round(2.5 * p["qrs_half_s"] * fs)), 1)
    integ = np.convolve(e, np.ones(w) / w, mode="same")
    dist = max(int(round(p["refractory_s"] * fs)), 1)
    chunk = int(5 * fs)
    thr = np.empty_like(integ)
    for a in range(0, integ.size, chunk):
        seg = integ[a:a + chunk]
        thr[a:a + chunk] = 0.25 * np.percentile(seg, 99) if seg.size else 0.0
    cand, _ = sps.find_peaks(integ, distance=dist)
    cand = cand[integ[cand] > thr[cand]]
    out = []
    hw = max(int(round(p["qrs_half_s"] * fs)), 1)
    ay = np.abs(y)
    for c in cand:
        a, b = max(c - 2 * hw, 0), min(c + hw + 1, y.size)
        out.append(a + int(np.argmax(ay[a:b])))
    out = np.unique(np.asarray(out, dtype=np.int64))
    keep = []
    for i in out:
        if keep and i - keep[-1] < dist:
            if ay[i] > ay[keep[-1]]:
                keep[-1] = int(i)
        else:
            keep.append(int(i))
    return np.asarray(keep, dtype=np.int64)


def match_beats(a_idx, b_idx, tol: int):
    """Emparejamiento uno a uno por cercanía (≤ tol muestras). Devuelve (pares (i, j), sin pareja en a, en b)."""
    a_idx = np.asarray(a_idx, dtype=np.int64)
    b_idx = np.asarray(b_idx, dtype=np.int64)
    pairs, used = [], set()
    if b_idx.size == 0:
        return [], list(range(a_idx.size)), []
    for i, v in enumerate(a_idx):
        j = int(np.searchsorted(b_idx, v))
        best, bd = None, tol + 1
        for k in (j - 1, j, j + 1):
            if 0 <= k < b_idx.size and k not in used:
                dd = abs(int(b_idx[k]) - int(v))
                if dd < bd:
                    best, bd = k, dd
        if best is not None and bd <= tol:
            pairs.append((i, best))
            used.add(best)
    ia = {i for i, _ in pairs}
    return pairs, [i for i in range(a_idx.size) if i not in ia], [j for j in range(b_idx.size) if j not in used]


def _kurtosis(x):
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size < 8:
        return float("nan")
    m = x.mean()
    v = ((x - m) ** 2).mean()
    if v <= 0:
        return float("nan")
    return float(((x - m) ** 4).mean() / v ** 2)


def _mains_db(x, fs):
    """Relación (dB) entre la potencia en 50 o 60 Hz (la mayor) y el fondo vecino (mediana de 40–70 Hz)."""
    if fs < 140 or x.size < int(fs):
        return None
    f, p = sps.welch(x - np.mean(x), fs=fs, nperseg=min(x.size, int(fs * 2)))
    sel = (f >= 40) & (f <= 70)
    if sel.sum() < 6:
        return None
    best = None
    for hz in (50.0, 60.0):
        pk = p[(f >= hz - 1) & (f <= hz + 1)]
        bg = p[sel & ((f < hz - 2) | (f > hz + 2))]
        if pk.size and bg.size and np.median(bg) > 0:
            v = 10 * np.log10(pk.max() / np.median(bg))
            best = v if best is None else max(best, v)
    return best


# --------------------------------------------------------------------------------------------- informe
def assess(x, fs: float, t0: float, species: str, r_indices=None, cfg: QualityConfig | None = None,
           quantum: float | None = None, shift_cache: dict | None = None) -> dict:
    """Calidad del ECG por ventana y del registro, y confianza por latido. `r_indices`: R del detector del programa.

    shift_cache (E101): memoria de `_local_shift` para ESTA señal y especie. No cambia ningún resultado: la clave contiene
    todo aquello de lo que depende el desplazamiento de un latido (su R y los R vecinos)."""
    cfg = cfg or QualityConfig()
    sp = species if species in SPECIES else "humano"
    p = SPECIES[sp]
    x = np.asarray(x, dtype=np.float64)
    n = x.size
    xf, nanmask = _fill_nan(x)
    r_idx = np.asarray(r_indices if r_indices is not None else [], dtype=np.int64)
    r_idx = r_idx[(r_idx >= 0) & (r_idx < n)]
    lo, hi = p["band"]
    can_band = 0.45 * fs > lo * 1.5
    y = _bandpass(xf, fs, lo, hi) if can_band and n > 3 * fs / lo else xf - np.median(xf)
    hp = _highpass(xf, fs, p["hf_hz"]) if n > 30 else None
    k_base = max(int(round(p["base_s"] * fs)) | 1, 3)
    base = sps.medfilt(xf[:: max(int(fs // 250), 1)], kernel_size=max(k_base // max(int(fs // 250), 1) | 1, 3)) \
        if n > k_base else np.zeros(1)
    base_step = max(int(fs // 250), 1)
    det2 = second_detector(xf, fs, sp)
    tol = max(int(round(p["match_s"] * fs)), 1)
    hw = max(int(round(p["qrs_half_s"] * fs)), 1)
    # cuanto de la cuantización (para tramos planos): diferencia mínima no nula
    if quantum is None:
        dd = np.abs(np.diff(xf[: min(n, 200000)]))
        dd = dd[dd > 0]
        quantum = float(np.min(dd)) if dd.size else 0.0
    eps = max(quantum, 1e-12) * 1.01
    flat = np.zeros(n, dtype=bool)
    if n > 1:
        # un tramo «sin señal» dura más que un latido: la línea isoeléctrica de un ECG sin ruido o cuantizado puede
        # ser exactamente constante durante cientos de ms (S100: con 40 ms se retenían todos los RR de un ECG limpio)
        rr_med = float(np.median(np.diff(r_idx))) / fs if r_idx.size > 2 else 0.0
        flat_min = max(0.5, 1.2 * rr_med)
        still = np.abs(np.diff(xf)) <= eps
        for a, b in _runs(still, max(int(flat_min * fs), 3)):
            flat[a:b + 1] = True
    finite = x[np.isfinite(x)]
    sat = np.zeros(n, dtype=bool)    # mesetas largas en el extremo: sin señal útil
    clip = np.zeros(n, dtype=bool)   # mesetas cortas en el extremo: picos recortados
    stuck = max(int(cfg.stuck_s * fs), 3)
    if finite.size:
        lo_v, hi_v = float(finite.min()), float(finite.max())
        span = hi_v - lo_v
        if span > 0:
            for v in (lo_v, hi_v):
                at = np.abs(xf - v) <= max(eps, span * 1e-4)
                for a, b in _runs(at, max(int(0.002 * fs), 3)):
                    if b - a >= stuck:
                        sat[a:b] = True
                    else:
                        clip[a:b] = True
    win = max(int(round(p["window_s"] * fs)), 1)
    edges = list(range(0, n, win))
    if len(edges) > 1 and n - edges[-1] < 0.5 * win:
        edges = edges[:-1]  # la cola corta se une a la última ventana
    windows = []
    beat_corr = np.full(r_idx.size, np.nan)
    beat_win = np.full(r_idx.size, -1, dtype=np.int64)
    pairs, only_main, only_2 = match_beats(r_idx, det2, tol)
    matched_main = {i for i, _ in pairs}
    for w_i, a in enumerate(edges):
        b = edges[w_i + 1] if w_i + 1 < len(edges) else n
        seg_y = y[a:b]
        in_w = np.flatnonzero((r_idx >= a) & (r_idx < b))
        beat_win[in_w] = w_i
        rr = np.diff(r_idx[in_w]) / fs * 1000.0 if in_w.size > 1 else np.zeros(0)
        m = {"ventana": w_i + 1, "t_inicio_s": round(t0 + a / fs, 6), "t_fin_s": round(t0 + b / fs, 6),
             "n_R": int(in_w.size)}
        m["frac_nan"] = float(nanmask[a:b].mean()) if b > a else 1.0
        m["frac_plano"] = float(flat[a:b].mean()) if b > a else 1.0
        m["frac_saturado"] = float(sat[a:b].mean()) if b > a else 0.0
        m["frac_recortado"] = float(clip[a:b].mean()) if b > a else 0.0
        # amplitud del QRS: pico a pico del filtrado alrededor de cada R
        amps = [float(np.ptp(y[max(i - hw, 0):min(i + hw + 1, n)])) for i in r_idx[in_w]]
        qrs_amp = float(np.median(amps)) if amps else float(np.ptp(np.percentile(seg_y, [1, 99]))) if seg_y.size else 0.0
        m["amplitud_qrs"] = qrs_amp
        # ruido dentro de la banda, fuera de las ventanas QRS
        mask = np.ones(b - a, dtype=bool)
        for i in r_idx[in_w]:
            mask[max(i - a - 2 * hw, 0):min(i - a + 3 * hw, b - a)] = False
        inband = _robust_rms(seg_y[mask]) if mask.sum() > 10 else float("nan")
        m["ruido_banda_rel"] = (inband / qrs_amp) if qrs_amp > 0 and np.isfinite(inband) else None
        m["ruido_alta_frec_rel"] = (_robust_rms(hp[a:b]) / qrs_amp) if hp is not None and qrs_amp > 0 else None
        bs = base[a // base_step: max(b // base_step, a // base_step + 1)]
        m["deriva_rel"] = float(np.ptp(bs) / qrs_amp) if bs.size and qrs_amp > 0 else None
        m["red_db"] = _mains_db(xf[a:b], fs)
        m["curtosis"] = _kurtosis(seg_y)
        n2 = int(np.sum((det2 >= a) & (det2 < b)))
        nm = sum(1 for i, _ in pairs if a <= r_idx[i] < b)
        denom = in_w.size + n2 - nm
        m["bsqi"] = float(nm / denom) if denom > 0 else 0.0
        m["n_R_segundo"] = n2
        m["red_en_banda"] = bool(hi >= 48.0 and fs > 2 * 62.0)
        if rr.size:
            med = float(np.median(rr))
            atyp = np.abs(rr - med) / med * 100.0 > cfg.rr_atypical_pct if med > 0 else np.zeros(rr.size, bool)
            lo_rr, hi_rr = 60000.0 / p["hr_range"][1], 60000.0 / p["hr_range"][0]
            implaus = (rr < lo_rr) | (rr > hi_rr)
            m["rr_atipicos_frac"] = float(np.mean(atyp | implaus))
            m["fc_mediana_lpm"] = 60000.0 / med if med > 0 else None
        else:
            m["rr_atipicos_frac"] = None
            m["fc_mediana_lpm"] = None
        # plantilla de la ventana y correlación de cada latido
        h2 = int(max(hw * 3, min(0.4 * (np.median(np.diff(r_idx[in_w])) if in_w.size > 1 else 2 * hw * 3),
                                 0.4 * fs)))
        ok = [i for i in in_w if r_idx[i] - h2 >= 0 and r_idx[i] + h2 < n]
        if len(ok) >= 3:
            segs = np.stack([y[r_idx[i] - h2:r_idx[i] + h2 + 1] for i in ok])
            segs = segs - segs.mean(axis=1, keepdims=True)
            tpl = np.median(segs, axis=0)
            tpl -= tpl.mean()
            den = np.sqrt((segs ** 2).sum(axis=1) * float((tpl ** 2).sum()))
            r = np.where(den > 0, (segs @ tpl) / np.where(den > 0, den, 1.0), 0.0)
            beat_corr[ok] = r
            m["correlacion_mediana"] = float(np.median(r))
        else:
            m["correlacion_mediana"] = None
        grade, reasons = classify_window(m, cfg, fs, sp)
        m["calidad"] = grade
        m["motivos"] = reasons
        m["motivo_principal"] = reasons[0] if reasons else ""
        windows.append(m)
    # ---------------------------------------------------------------- registro
    dur = [w["t_fin_s"] - w["t_inicio_s"] for w in windows]
    total = sum(dur) or 1.0
    usable = sum(d for w, d in zip(windows, dur) if w["calidad"] in (BUENA, ACEPTABLE)) / total
    good = sum(d for w, d in zip(windows, dur) if w["calidad"] == BUENA) / total
    if r_idx.size < 3 or usable < cfg.rec_deficient_usable:
        rec_grade = NO_EVALUABLE
    elif usable >= cfg.rec_good_usable and good >= cfg.rec_good_buena:
        rec_grade = BUENA
    elif usable >= cfg.rec_acceptable_usable:
        rec_grade = ACEPTABLE
    else:
        rec_grade = DEFICIENTE
    counts = {}
    for w in windows:
        if w["calidad"] in (DEFICIENTE, NO_EVALUABLE):
            for r in w["motivos"]:
                key = r.split(" (")[0]
                counts[key] = counts.get(key, 0) + 1
    top = [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])][:2]
    if rec_grade in (BUENA,) and not top:
        explanation = "señal sin problemas detectados en las ventanas analizadas"
    elif top:
        explanation = " y ".join(top)
    else:
        explanation = "algunas ventanas con ruido o irregularidad moderados"
    # ---------------------------------------------------------------- latidos
    bad = nanmask | flat | sat
    beats = beat_report(r_idx, y, fs, t0, sp, windows, beat_win, beat_corr, matched_main, det2, pairs, cfg, bad,
                        shift_cache)
    return {"version": "S100-sqa-1", "especie": sp, "fs_hz": fs, "config": cfg.to_dict(),
            "parametros_especie": {k: v for k, v in p.items()}, "ventanas": windows,
            "calidad": rec_grade, "explicacion": explanation,
            "texto": f"CALIDAD: {rec_grade.upper()}. Motivo principal: {explanation}.",
            "porcentaje_utilizable": round(100.0 * usable, 1), "porcentaje_buena": round(100.0 * good, 1),
            "duracion_s": round(total, 3), "n_R": int(r_idx.size), "n_R_segundo_detector": int(det2.size),
            "latidos": beats,
            "n_dudosos": int(sum(1 for b in beats if b["confianza_clase"] == "baja")),
            "n_ventanas_no_evaluables": int(sum(1 for w in windows if w["calidad"] == NO_EVALUABLE))}


def classify_window(m: dict, cfg: QualityConfig, fs: float, species: str) -> tuple[str, list[str]]:
    """Índice de una ventana y sus motivos (más grave primero), con el valor medido y el umbral."""
    ne, de, ac = [], [], []

    def pct(v):
        return f"{100 * v:.0f} %"
    if m["frac_nan"] > cfg.ne_nan_frac:
        ne.append(f"pérdida de señal ({pct(m['frac_nan'])} sin datos)")
    elif m["frac_nan"] > cfg.d_nan_frac:
        de.append(f"pérdida de señal ({pct(m['frac_nan'])} sin datos)")
    if m["frac_plano"] > cfg.ne_flat_frac:
        ne.append(f"señal plana o electrodo suelto ({pct(m['frac_plano'])} sin variación)")
    elif m["frac_plano"] > cfg.d_flat_frac:
        de.append(f"tramos planos o electrodo suelto ({pct(m['frac_plano'])} sin variación)")
    if m["frac_saturado"] > cfg.ne_sat_frac:
        ne.append(f"saturación ({pct(m['frac_saturado'])} pegado al extremo)")
    elif m["frac_saturado"] > cfg.d_sat_frac:
        de.append(f"saturación ({pct(m['frac_saturado'])} pegado al extremo)")
    clipf = m.get("frac_recortado") or 0.0
    if clipf > cfg.d_clip_frac:
        de.append(f"picos saturados ({pct(clipf)} de muestras recortadas): amplitudes no fiables")
    elif clipf > cfg.a_clip_frac:
        ac.append("picos saturados: amplitudes no fiables (los tiempos sí lo son)")
    kurt = m.get("curtosis")
    kurt_ok = kurt is not None and np.isfinite(kurt)
    cr0 = m.get("correlacion_mediana")
    hf0 = m.get("ruido_alta_frec_rel")
    buried = kurt_ok and kurt < cfg.ne_kurtosis and ((cr0 is not None and cr0 < cfg.ne_template_r)
                                                     or m["bsqi"] < cfg.ne_bsqi)
    if m["n_R"] < cfg.ne_min_beats and m.get("n_R_segundo", 0) < cfg.ne_min_beats:
        ne.append(f"QRS no detectables ({m['n_R']} R en la ventana)")
    elif m["n_R"] < cfg.ne_min_beats:
        de.append(f"el detector no encuentra QRS que un segundo detector sí encuentra ({m.get('n_R_segundo')}): "
                  "amplitud baja o cambiante")
    elif buried:
        ne.append(f"QRS no distinguibles del ruido (curtosis {kurt:.1f}; acuerdo entre detectores "
                  f"{m['bsqi']:.2f})")
    elif hf0 is not None and hf0 > cfg.ne_hf_ratio and cr0 is not None and cr0 < 0.75:
        ne.append(f"ruido que tapa el QRS (alta frecuencia {pct(hf0)} de la amplitud del QRS; correlación "
                  f"{cr0:.2f})")
    elif m["bsqi"] < cfg.d_bsqi:
        de.append(f"pérdida intermitente de QRS o latidos dudosos (acuerdo entre detectores {m['bsqi']:.2f})")
    elif m["bsqi"] < cfg.a_bsqi:
        ac.append(f"algunos latidos dudosos (acuerdo entre detectores {m['bsqi']:.2f})")
    inb = m.get("ruido_banda_rel")
    if inb is not None:
        if inb > cfg.ne_inband_ratio:
            ne.append(f"ruido que tapa el QRS (RMS entre latidos {pct(inb)} de la amplitud del QRS)")
        elif inb > cfg.d_inband_ratio:
            de.append(f"ruido en la banda del QRS (RMS entre latidos {pct(inb)} de la amplitud del QRS)")
        elif inb > cfg.a_inband_ratio:
            ac.append(f"ruido moderado en la banda del QRS ({pct(inb)})")
    hf = m.get("ruido_alta_frec_rel")
    if hf is not None:
        if hf > cfg.d_hf_ratio:
            de.append(f"ruido de alta frecuencia (RMS {pct(hf)} de la amplitud del QRS)")
        elif hf > cfg.a_hf_ratio:
            ac.append(f"ruido de alta frecuencia moderado ({pct(hf)})")
    # morfología y ritmo: si los dos detectores coinciden, la irregularidad es del ritmo (ectópicos, pausas), no de la
    # señal: la ventana queda Aceptable con el motivo; sin acuerdo entre detectores, es señal deficiente
    agree = m["bsqi"] >= cfg.a_bsqi
    cr = m.get("correlacion_mediana")
    if cr is not None:
        if cr < cfg.ne_template_r and not agree:
            ne.append(f"latidos sin morfología consistente (correlación mediana {cr:.2f})")
        elif cr < cfg.d_template_r and not agree:
            de.append(f"morfología inconsistente entre latidos (correlación mediana {cr:.2f})")
        elif cr < cfg.a_template_r:
            ac.append(f"latidos de morfología distinta, posibles ectópicos (correlación mediana {cr:.2f})")
    ra = m.get("rr_atipicos_frac")
    if ra is not None:
        if ra > cfg.d_rr_atypical_frac and not agree:
            de.append(f"RR inestable ({pct(ra)} de RR atípicos o implausibles)")
        elif ra > cfg.a_rr_atypical_frac:
            ac.append(f"ritmo irregular ({pct(ra)} de RR atípicos o implausibles)")
    dr = m.get("deriva_rel")
    if dr is not None and dr > cfg.a_baseline_ratio:
        ac.append(f"deriva de la línea de base ({dr:.1f} veces la amplitud del QRS)")
    md = m.get("red_db")
    if md is not None and md > cfg.d_mains_db and m.get("red_en_banda") and m["bsqi"] < cfg.a_bsqi:
        de.append(f"interferencia de red dentro de la banda del QRS ({md:.0f} dB): aplique el filtro notch de "
                  "50/60 Hz y vuelva a detectar")
    elif md is not None and md > cfg.a_mains_db:
        ac.append(f"interferencia de red 50/60 Hz ({md:.0f} dB sobre el fondo)")
    if ne:
        m["ne_por_senal"] = any(r.startswith(("pérdida de señal", "señal plana", "saturación")) for r in ne)
        m["ne_por_ruido"] = any(not r.startswith(("pérdida de señal", "señal plana", "saturación", "QRS no detect"))
                                for r in ne)
        return NO_EVALUABLE, ne + de + ac
    if de:
        return DEFICIENTE, de + ac
    if ac:
        return ACEPTABLE, ac
    return BUENA, []


GRADE_FACTOR = {BUENA: 1.0, ACEPTABLE: 0.9, DEFICIENTE: 0.6, NO_EVALUABLE: 0.2}


def beat_report(r_idx, y, fs, t0, species, windows, beat_win, beat_corr, matched_main, det2, pairs, cfg,
                bad=None, shift_cache=None) -> list[dict]:
    """Confianza (0–1) y clasificación de cada latido detectado. Es una ayuda de revisión: sin referencia no se
    sabe si un latido es correcto; se marca lo que conviene mirar."""
    p = SPECIES[species]
    n = len(r_idx)
    out = []
    if n == 0:
        return out
    rr = np.diff(r_idx) / fs * 1000.0
    hw = max(int(round(p["qrs_half_s"] * fs)), 1)
    amps = np.array([float(np.ptp(y[max(i - hw, 0):min(i + hw + 1, y.size)])) for i in r_idx])
    med_amp = float(np.median(amps)) if amps.size else 0.0
    lo_rr, hi_rr = 60000.0 / p["hr_range"][1], 60000.0 / p["hr_range"][0]
    det2_set = np.asarray(det2, dtype=np.int64)
    matched2 = {j for _, j in pairs}
    shift_tol = p["shift_tol_s"] * fs
    for k in range(n):
        reasons = []
        w = windows[beat_win[k]] if 0 <= beat_win[k] < len(windows) else None
        grade = w["calidad"] if w else NO_EVALUABLE
        corr = beat_corr[k]
        c_tpl = float(np.clip(corr, 0, 1)) if np.isfinite(corr) else 0.6
        if np.isfinite(corr) and corr < 0.7:
            reasons.append(f"forma distinta de la plantilla (r = {corr:.2f})")
        c_b = 1.0 if k in matched_main else 0.3
        if k not in matched_main:
            reasons.append("el segundo detector no lo confirma")
        c_rr = 1.0
        loc = rr[max(k - 4, 0):min(k + 4, rr.size)]
        med = float(np.median(loc)) if loc.size else None
        for v in ([rr[k - 1]] if k > 0 else []) + ([rr[k]] if k < rr.size else []):
            if v < lo_rr or v > hi_rr:
                c_rr = min(c_rr, 0.2)
                reasons.append(f"RR implausible para la especie ({v:.0f} ms)")
            elif med and abs(v - med) / med * 100.0 > cfg.rr_atypical_pct:
                c_rr = min(c_rr, 0.6)
        c_amp = 1.0
        if med_amp > 0 and not (0.4 * med_amp <= amps[k] <= 2.5 * med_amp):
            c_amp = 0.5
            reasons.append(f"amplitud atípica ({amps[k] / med_amp:.1f} veces la mediana)")
        conf = GRADE_FACTOR[grade] * (0.35 * c_tpl + 0.25 * c_b + 0.2 * c_rr + 0.2 * c_amp)
        conf = float(np.clip(conf, 0.0, 1.0))
        cls = "correcto probable"
        if k not in matched_main and ((np.isfinite(corr) and corr < 0.5) or c_amp < 1.0):
            cls = "posible falso positivo"
        elif k < rr.size and med and rr[k] > 1.8 * med:
            gap = det2_set[(det2_set > r_idx[k] + hw) & (det2_set < r_idx[k + 1] - hw)]
            gap = [j for j in gap if int(np.searchsorted(det2_set, j)) not in matched2]
            if len(gap):
                cls = "posible latido perdido después"
                reasons.append("el segundo detector encuentra un QRS en la pausa siguiente")
        if cls == "correcto probable" and np.isfinite(corr):
            # desplazamiento: máximo de la correlación cruzada con el latido vecino (±tolerancia·3)
            lag = _local_shift(y, r_idx, k, hw, int(max(3 * shift_tol, 2)), shift_cache)
            if lag is not None and abs(lag) > shift_tol:
                cls = "posible R desplazado"
                reasons.append(f"posición de R desplazada unos {abs(lag) / fs * 1000:.1f} ms")
                conf *= 0.7
        if grade == NO_EVALUABLE:
            reasons.insert(0, f"tramo no evaluable ({w['motivo_principal'] if w else 'sin ventana'})")
        cat = "alta" if conf >= 0.75 else ("moderada" if conf >= 0.5 else "baja")
        if cls == "correcto probable" and cat == "baja":
            cls = "dudoso"
        # entorno del latido: ¿falta señal alrededor de su R o entre su R y el anterior?
        loc_bad, rr_bad = False, False
        if bad is not None and bad.size:
            hloc = int(max(3 * hw, 0.25 * (med / 1000.0 * fs if med else 6 * hw)))
            a0, a1 = max(r_idx[k] - hloc, 0), min(r_idx[k] + hloc + 1, bad.size)
            loc_bad = bool(bad[a0:a1].mean() > 0.1) if a1 > a0 else True
            if k > 0:
                seg = bad[r_idx[k - 1]:r_idx[k] + 1]
                rr_bad = bool(seg.mean() > 0.05) if seg.size else False
        ne_noise = bool(w and w["calidad"] == NO_EVALUABLE and w.get("ne_por_ruido"))
        out.append({"n": k + 1, "t_R_s": round(t0 + r_idx[k] / fs, 6), "confianza": round(conf, 3),
                    "confianza_clase": cat, "clase": cls, "calidad_tramo": grade,
                    "motivos": "; ".join(dict.fromkeys(reasons)), "sin_senal_alrededor": loc_bad,
                    "rr_cruza_sin_senal": rr_bad, "tramo_ne_por_ruido": ne_noise,
                    "segundo_detector": k in matched_main})
    return out


def _local_shift(y, r_idx, k, hw, maxlag, cache=None):
    """Desfase (muestras) que mejor alinea el latido k con la mediana de sus vecinos (≤ 4 a cada lado)."""
    n = y.size
    h = 3 * hw
    neigh = [r_idx[j] for j in range(max(k - 4, 0), min(k + 5, len(r_idx))) if j != k]
    neigh = [i for i in neigh if i - h - maxlag >= 0 and i + h + maxlag < n]
    i0 = r_idx[k]
    if len(neigh) < 3 or i0 - h - maxlag < 0 or i0 + h + maxlag >= n:
        return None
    key = None
    if cache is not None:
        key = (int(i0), tuple(int(i) for i in neigh), int(hw), int(maxlag))
        if key in cache:
            return cache[key]
    bl = _compute_local_shift(y, i0, neigh, h, maxlag)
    if cache is not None:
        if len(cache) >= 200000:  # límite de memoria en registros muy largos
            cache.clear()
        cache[key] = bl
    return bl


def _compute_local_shift(y, i0, neigh, h, maxlag):
    tpl = np.median(np.stack([y[i - h:i + h + 1] for i in neigh]), axis=0)
    tpl = tpl - tpl.mean()
    best, bl = -np.inf, 0
    for lag in range(-maxlag, maxlag + 1):
        s = y[i0 + lag - h:i0 + lag + h + 1]
        s = s - s.mean()
        den = np.sqrt((s ** 2).sum() * (tpl ** 2).sum())
        r = float(s @ tpl / den) if den > 0 else -np.inf
        if r > best:
            best, bl = r, lag
    return bl


def summary_row(rep: dict, rid: str = "", registro: str = "", senal: str = "") -> dict:
    """Fila de resumen para tablas y exportaciones (hoja CALIDAD_SEÑAL)."""
    return {"registro_id": rid, "registro": registro, "senal": senal, "especie": rep.get("especie"),
            "calidad": rep.get("calidad"), "explicacion": rep.get("explicacion"),
            "porcentaje_utilizable": rep.get("porcentaje_utilizable"),
            "porcentaje_buena": rep.get("porcentaje_buena"), "duracion_s": rep.get("duracion_s"),
            "fs_hz": rep.get("fs_hz"), "n_R": rep.get("n_R"), "n_latidos_dudosos": rep.get("n_dudosos"),
            "n_ventanas": len(rep.get("ventanas") or []),
            "n_ventanas_no_evaluables": rep.get("n_ventanas_no_evaluables"), "version": rep.get("version")}


def window_rows(rep: dict, rid: str = "", registro: str = "", senal: str = "") -> list[dict]:
    keys = ("ventana", "t_inicio_s", "t_fin_s", "calidad", "motivo_principal", "n_R", "bsqi", "correlacion_mediana",
            "ruido_banda_rel", "ruido_alta_frec_rel", "deriva_rel", "red_db", "curtosis", "frac_nan", "frac_plano",
            "frac_saturado", "rr_atipicos_frac", "fc_mediana_lpm", "amplitud_qrs")
    out = []
    for w in rep.get("ventanas") or []:
        r = {"registro_id": rid, "registro": registro, "senal": senal}
        for k in keys:
            v = w.get(k)
            r[k] = round(v, 4) if isinstance(v, float) and np.isfinite(v) else (None if isinstance(v, float) else v)
        r["motivos"] = "; ".join(w.get("motivos") or [])
        out.append(r)
    return out
