"""Análisis inicial de ECG.

Implementado:
- Detección de picos R (filtro pasa banda + umbral relativo + periodo refractario,
  con refinamiento sobre la señal original). Estado: automatica.
- Intervalos RR y frecuencia cardíaca, con marcado de RR atípicos (pendiente_revision).
- QRS asistido (inicio/fin por criterio de pendiente). Estado: pendiente_revision siempre.
- Intervalos PR/PQ, QRS, QT, Tp–Te y TQ calculados SOLO a partir de marcadores
  fiduciales presentes (manuales o asistidos). Si falta un marcador → no_disponible.

- Onda T e inicio de P asistidos (N01-B); polaridad de P elegible y cota de ruido por
  cuantización (N02).
- Coherencia de fiduciales entre latidos y traslado de fiduciales fijados sobre el latido
  promedio a cada latido (N02). Ambos son ayudas de revisión, no criterios validados.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from scipy import signal as sps

from ..dsp.transforms import bandpass, moving_average
from .common import AUTOMATICA, MANUAL, PENDIENTE, NO_DISPONIBLE, measure, unavailable

PRESETS = {
    # banda (Hz), refractario (s), semiventana de refinamiento (s), búsqueda QRS (s), sostenido (s)
    # humano (N05): búsqueda QRS 0,14 s y tramo sostenido 12 ms (antes 0,10 s y 8 ms). A 250 Hz, 8 ms son 2
    # muestras y el fin del QRS se paraba en la muesca de la onda S; elegido en el conjunto de desarrollo de la
    # QT Database (docs/VALIDACION_ECG_N05.md) entre 4 combinaciones, sin mirar el conjunto de prueba.
    "humano": dict(low_hz=5.0, high_hz=25.0, refractory_s=0.25, refine_s=0.05, qrs_search_s=0.14, sustain_s=0.012),
    "rata": dict(low_hz=10.0, high_hz=60.0, refractory_s=0.08, refine_s=0.012, qrs_search_s=0.03, sustain_s=0.002),
    "raton": dict(low_hz=10.0, high_hz=80.0, refractory_s=0.05, refine_s=0.008, qrs_search_s=0.02, sustain_s=0.0015),
}


@dataclass
class ECGConfig:
    preset: str = "rata"
    low_hz: float = 10.0
    high_hz: float = 60.0
    refractory_s: float = 0.08
    refine_s: float = 0.012
    qrs_search_s: float = 0.03
    sustain_s: float = 0.002
    polarity: str = "auto"  # auto | positiva | negativa
    rel_threshold: float = 0.4  # fracción del percentil 99.5 de la señal filtrada
    abs_threshold: float | None = None  # umbral absoluto sobre la señal filtrada (anula rel)
    rr_outlier_pct: float = 20.0
    slope_frac: float = 0.10  # QRS asistido: fracción de la pendiente máxima
    # Onda T y onda P (N04). None = valor base de la especie (T_PRESETS / P_PRESETS); un número lo sustituye.
    t_lowpass_hz: float | None = None
    t_window_s: float | None = None
    t_rr_frac: float | None = None
    p_smooth_ms: float | None = None
    p_window_s: float | None = None
    p_guard_s: float | None = None
    # Método del fin de T y del inicio de P (N05). None = método de la especie (T_END_METHOD / P_ONSET_METHOD).
    t_end_method: str | None = None
    p_onset_method: str | None = None

    @staticmethod
    def from_preset(name: str, **kw) -> "ECGConfig":
        p = dict(PRESETS[name])
        p.update(kw)
        return ECGConfig(preset=name, **p)

    def t_params(self) -> dict:
        base = dict(T_PRESETS.get(self.preset, T_PRESETS["humano"]))
        for k in base:
            if getattr(self, k) is not None:
                base[k] = float(getattr(self, k))
        return base

    def t_method(self) -> str:
        return self.t_end_method or T_END_METHOD.get(self.preset, "tangente")

    def p_method(self) -> str:
        return self.p_onset_method or P_ONSET_METHOD.get(self.preset, "tangente")

    def p_params(self) -> dict:
        base = dict(P_PRESETS.get(self.preset, P_PRESETS["humano"]))
        for k in base:
            if getattr(self, k) is not None:
                base[k] = float(getattr(self, k))
        return base

    def to_dict(self):
        return asdict(self)


def species_defaults(preset: str) -> dict:
    """Todos los parámetros base de una especie (detección, QRS, T y P), para mostrarlos y editarlos."""
    out = dict(PRESETS[preset])
    out.update(T_PRESETS[preset])
    out.update(P_PRESETS[preset])
    return out


def adjusted_parameters(cfg: "ECGConfig") -> dict:
    """{parámetro: (valor base, valor usado)} de los que difieren del valor base de la especie."""
    base = species_defaults(cfg.preset)
    used = {k: getattr(cfg, k) for k in PRESETS[cfg.preset]}
    used.update(cfg.t_params())
    used.update(cfg.p_params())
    return {k: (base[k], used[k]) for k in base if abs(float(used[k]) - float(base[k])) > 1e-12}


def quantization_step(x, max_samples: int = 1_000_000) -> float:
    """Paso de cuantización aparente: la menor diferencia positiva entre valores distintos.

    Sirve como cota inferior del ruido (q/√12) cuando la señal llega suavizada y redondeada, caso en
    el que los estimadores robustos basados en diferencias devuelven 0. Devuelve 0 si no hay al menos
    dos valores distintos. Se ignoran diferencias menores que 1e-9 × el rango (ruido de coma flotante).
    """
    v = np.asarray(x, dtype=np.float64).ravel()
    if v.size > max_samples:
        v = v[:: int(np.ceil(v.size / max_samples))]
    v = np.unique(v[np.isfinite(v)])
    if v.size < 2:
        return 0.0
    d = np.diff(v)
    tol = 1e-9 * max(float(v[-1] - v[0]), 1e-300)
    d = d[d > tol]
    return float(d.min()) if d.size else 0.0


def _effective_band(cfg: ECGConfig, fs: float) -> tuple[float, float]:
    high = min(cfg.high_hz, 0.45 * fs)
    low = min(cfg.low_hz, 0.5 * high)
    return low, high


def detect_r_peaks(x, fs: float, t0: float, cfg: ECGConfig) -> dict:
    x = np.asarray(x, dtype=np.float64)
    warnings = []
    if fs < 100:
        warnings.append(f"Frecuencia de muestreo baja ({fs:g} Hz) para detectar QRS.")
    low, high = _effective_band(cfg, fs)
    f = bandpass(x, fs, low, high, order=2)
    if cfg.polarity == "auto":
        hi = np.nanpercentile(f, 99.5)
        lo = -np.nanpercentile(f, 0.5)
        sign = 1.0 if hi >= lo else -1.0
    else:
        sign = 1.0 if cfg.polarity == "positiva" else -1.0
    s = sign * f
    if cfg.abs_threshold is not None:
        thr = float(cfg.abs_threshold)
    else:
        thr = cfg.rel_threshold * float(np.nanpercentile(s, 99.5))
    dist = max(int(round(cfg.refractory_s * fs)), 1)
    s_clean = np.nan_to_num(s, nan=-np.inf)
    cand, _ = sps.find_peaks(s_clean, height=thr, distance=dist)
    # refinamiento: extremo de la señal original pasada por un pasa bajos de fase
    # cero (no desplaza el pico; reduce el efecto del ruido en crestas anchas)
    hw = max(int(round(cfg.refine_s * fs)), 1)
    lp = min(2.0 * high, 0.45 * fs)
    xr = bandpass(x, fs, 0.0, lp, order=2)
    xs = sign * np.nan_to_num(xr - np.nanmedian(xr), nan=-np.inf)
    refined = []
    for c in cand:
        a, b = max(c - hw, 0), min(c + hw + 1, x.size)
        refined.append(a + int(np.argmax(xs[a:b])))
    refined = np.unique(np.asarray(refined, dtype=np.int64))
    # imponer de nuevo el refractario conservando el mayor
    keep = []
    for i in refined:
        if keep and i - keep[-1] < dist:
            if xs[i] > xs[keep[-1]]:
                keep[-1] = int(i)
        else:
            keep.append(int(i))
    idx = np.asarray(keep, dtype=np.int64)
    if idx.size < 2:
        warnings.append("Se detectaron menos de 2 picos R; revise polaridad, banda o umbral.")
    return {
        "indices": idx,
        "times": t0 + idx / fs,
        "polaridad": "positiva" if sign > 0 else "negativa",
        "umbral_filtrada": thr,
        "banda_hz": (low, high),
        "advertencias": warnings,
    }


RR_ZERO_NOTE = "RR = 0 ms: dos R en el mismo instante (detección o marcador duplicados); elimine uno y recalcule"


def rr_analysis(r_times, cfg: ECGConfig) -> dict:
    r = np.asarray(r_times, dtype=np.float64)
    beats = []
    if r.size < 2:
        return {"latidos": [], "resumen": {"n_latidos": int(r.size)},
                "advertencias": ["Menos de 2 picos R: RR no disponible."]}
    rr_all = np.diff(r) * 1000.0  # ms
    # P0-03: RR ≤ 0 = dos R en el mismo instante (detección o marcador duplicados): no es un intervalo; no entra en
    # el resumen y RR/FC de ese latido quedan no disponibles con la causa (antes: RR = 0 y FC infinita)
    pos = rr_all > 0
    rr = rr_all[pos]
    med = float(np.median(rr)) if rr.size else float("nan")
    for k in range(r.size):
        row = {"n": k + 1, "t_R_s": measure(r[k], "s")}
        if k == 0:
            row["RR"] = unavailable("ms", "primer latido: sin RR previo")
            row["FC"] = unavailable("lpm", "primer latido: sin RR previo")
        elif not pos[k - 1]:
            note = RR_ZERO_NOTE
            row["RR"] = unavailable("ms", note)
            row["FC"] = unavailable("lpm", note)
        else:
            v = rr_all[k - 1]
            atipico = abs(v - med) / med * 100.0 > cfg.rr_outlier_pct
            st = PENDIENTE if atipico else AUTOMATICA
            note = f"RR difiere > {cfg.rr_outlier_pct:g} % de la mediana" if atipico else ""
            row["RR"] = measure(v, "ms", st, note)
            row["FC"] = measure(60000.0 / v, "lpm", st, note)
        beats.append(row)
    sd = float(np.std(rr, ddof=1)) if rr.size > 1 else float("nan")
    if pos.all():
        rmssd = float(np.sqrt(np.mean(np.diff(rr) ** 2))) if rr.size > 2 else float("nan")
    else:  # solo pares de RR consecutivos y positivos
        dd = [rr_all[i + 1] - rr_all[i] for i in range(rr_all.size - 1) if pos[i] and pos[i + 1]]
        rmssd = float(np.sqrt(np.mean(np.square(dd)))) if len(dd) > 1 else float("nan")
    nan = float("nan")
    resumen = {
        "n_latidos": int(r.size),
        "n_rr": int(rr.size),
        "rr_media_ms": float(np.mean(rr)) if rr.size else nan,
        "rr_mediana_ms": med,
        "rr_de_ms": sd,
        "rr_min_ms": float(np.min(rr)) if rr.size else nan,
        "rr_max_ms": float(np.max(rr)) if rr.size else nan,
        "fc_media_lpm": float(60000.0 / np.mean(rr)) if rr.size else nan,
        "rmssd_ms": rmssd,
        "n_rr_atipicos": int(np.sum(np.abs(rr - med) / med * 100.0 > cfg.rr_outlier_pct)) if rr.size else 0,
    }
    warns = []
    if not pos.all():
        resumen["n_rr_cero"] = int(np.sum(~pos))
        warns.append(f"{int(np.sum(~pos))} RR = 0 ms (dos R en el mismo instante): excluidos del resumen; elimine el R "
                     "duplicado")
    return {"latidos": beats, "resumen": resumen, "advertencias": warns}


def qrs_assisted(x, fs: float, t0: float, r_indices, cfg: ECGConfig, polarity: str = "positiva") -> list[dict]:
    """Inicio y fin de QRS por criterio de pendiente (asistido; requiere revisión).

    Para cada R: se toma la pendiente absoluta de la señal filtrada en
    [R − búsqueda, R + búsqueda]; umbral = slope_frac · pendiente máxima local.
    Inicio: desde la máxima pendiente previa a R hacia atrás, primer punto donde la
    pendiente queda bajo el umbral durante `sustain_s`. Fin: análogo hacia delante
    desde la máxima pendiente posterior a R.
    """
    x = np.asarray(x, dtype=np.float64)
    low, high = _effective_band(cfg, fs)
    f = bandpass(x, fs, max(0.5, low / 10.0), high, order=2)
    slope = np.abs(np.gradient(f))
    w = max(int(round(cfg.qrs_search_s * fs)), 2)
    sus = max(int(round(cfg.sustain_s * fs)), 1)
    out = []
    for r in np.asarray(r_indices, dtype=np.int64):
        a, b = max(r - w, 0), min(r + w + 1, x.size)
        loc = slope[a:b]
        res = {"R_idx": int(r)}
        if loc.size < 4 or r - a < 2 or b - r < 2:
            res.update(QRS_inicio=None, QRS_fin=None, estado=NO_DISPONIBLE, nota="latido en el borde del registro")
            out.append(res)
            continue
        thr = cfg.slope_frac * float(np.max(loc))
        r_loc = r - a
        up = int(np.argmax(loc[:r_loc + 1]))
        down = r_loc + int(np.argmax(loc[r_loc:]))
        onset = None
        i = up
        while i - sus >= 0:
            if np.all(loc[i - sus + 1:i + 1] < thr):
                onset = i
                break
            i -= 1
        offset = None
        i = down
        while i + sus <= loc.size:
            if np.all(loc[i:i + sus] < thr):
                offset = i
                break
            i += 1
        if onset is None or offset is None:
            res.update(QRS_inicio=None, QRS_fin=None, estado=NO_DISPONIBLE,
                       nota="no se encontró tramo de pendiente baja en la ventana de búsqueda")
        else:
            res.update(QRS_inicio=t0 + (a + onset) / fs, QRS_fin=t0 + (a + offset) / fs, estado=PENDIENTE,
                       nota=f"asistido: pendiente < {cfg.slope_frac:g}·máx durante {cfg.sustain_s * 1000:g} ms")
        out.append(res)
    return out


T_PRESETS = {
    # paso bajo para T (Hz), duración máx. de búsqueda tras el QRS (s), fracción máx. del RR
    "humano": dict(t_lowpass_hz=30.0, t_window_s=0.45, t_rr_frac=0.7),
    "rata": dict(t_lowpass_hz=100.0, t_window_s=0.09, t_rr_frac=0.7),
    "raton": dict(t_lowpass_hz=120.0, t_window_s=0.07, t_rr_frac=0.7),
}


# Métodos de fin de T e inicio de P (N05):
# - «tangente»: cruce con la basal de la tangente en el punto de máxima pendiente (N01-B a N04).
# - «trapecio»: punto que maximiza el área del trapecio formado por el punto de máxima pendiente, el punto
#   candidato y un punto de referencia alejado (Vázquez-Seisdedos CR, Neto JE, Marañón Reyes EJ, Klautau A,
#   Limão de Oliveira RC. New approach for T-wave end detection on electrocardiogram: performance in noisy
#   conditions. Biomed Eng Online 2011;10:77). Para el inicio de P se aplica el mismo criterio en espejo.
# En la QT Database (conjunto de desarrollo, N05) la tangente marcaba el fin de T unos 14 ms antes y el inicio de
# P unos 20 ms después que el anotador, aun con el pico bien situado. Rata y ratón conservan la tangente: no hay
# anotaciones de referencia de esas especies para justificar el cambio.
T_END_METHOD = {"humano": "trapecio", "rata": "tangente", "raton": "tangente"}
P_ONSET_METHOD = {"humano": "trapecio", "rata": "tangente", "raton": "tangente"}
T_END_METHODS = ("tangente", "trapecio")
# Distancia del punto de referencia del trapecio desde el punto de máxima pendiente (s). T: tras el fin de T;
# P: antes del inicio de P (la mitad de la duración máxima de una P adulta, 120 ms, con margen). Una referencia
# más lejana acumula deriva de la basal (ECG sintético con deriva de 0,3 mV, N05).
TRAPEZIUM_REF_S = {"humano": 0.15, "rata": 0.03, "raton": 0.025}
TRAPEZIUM_REF_P_S = {"humano": 0.08, "rata": 0.015, "raton": 0.012}


def _trapezium_knee(f, m: int, r: int) -> int | None:
    """Índice entre m (máxima pendiente) y r (referencia) que maximiza el área del trapecio
    A(i) = ½·(f[m] − f[i])·(2r − i − m), con el signo de la rama. Vale en los dos sentidos (r > m o r < m)."""
    if r == m:
        return None
    step = 1 if r > m else -1
    idx = np.arange(m, r + step, step)
    y = f[idx]
    sgn = np.sign(f[m] - f[r]) or 1.0
    area = 0.5 * sgn * (f[m] - y) * np.abs(2 * r - idx - m)
    k = int(np.argmax(area))
    if k == 0 or area[k] <= 0:
        return None
    return int(idx[k])


def t_wave_assisted(x, fs: float, t0: float, r_indices, cfg: ECGConfig, qrs_on=None, qrs_off=None,
                    min_snr: float = 3.0) -> list[dict]:
    """Pico y fin de la onda T (asistido; SIEMPRE pendiente de revisión).

    Señal: paso banda 0,5 Hz–t_lowpass_hz (fase cero).
    Basal isoeléctrica: mediana en los 10 ms previos al inicio del QRS (o a R − búsqueda QRS).
    Ventana: desde el fin del QRS (o R + búsqueda QRS) hasta min(t_window_s, t_rr_frac·RR siguiente).
    Pico T: máxima |x − basal| en la ventana (polaridad por latido).
    Fin T (método de la tangente): recta tangente en el punto de máxima pendiente de la
    rama descendente posterior al pico; fin = su cruce con la basal.
    Si |T| < min_snr · DE robusta de la basal, o la geometría no es válida → no disponible.
    """
    x = np.asarray(x, dtype=np.float64)
    q_floor = quantization_step(x) / np.sqrt(12.0)
    tp = cfg.t_params()
    method = cfg.t_method()
    if method not in T_END_METHODS:
        raise ValueError(f"Método de fin de T desconocido: {method}")
    lp = min(tp["t_lowpass_hz"], 0.45 * fs)
    f = bandpass(x, fs, 0.5, lp, order=2)
    df = np.gradient(f) * fs
    r_idx = np.asarray(r_indices, dtype=np.int64)
    w_qrs = int(round(cfg.qrs_search_s * fs))
    if qrs_on is None or qrs_off is None:
        # sin marcadores de QRS: usar el QRS asistido para ubicar basal y comienzo de la búsqueda
        q = qrs_assisted(x, fs, t0, r_idx, cfg)
        qrs_on = [b["QRS_inicio"] for b in q] if qrs_on is None else qrs_on
        qrs_off = [b["QRS_fin"] for b in q] if qrs_off is None else qrs_off
    out = []
    for k, r in enumerate(r_idx):
        res = {"R_idx": int(r), "T_pico": None, "T_fin": None, "estado": NO_DISPONIBLE, "nota": ""}
        on = int(round((qrs_on[k] - t0) * fs)) if qrs_on is not None and qrs_on[k] is not None else r - w_qrs
        off = int(round((qrs_off[k] - t0) * fs)) if qrs_off is not None and qrs_off[k] is not None else r + w_qrs
        # basal: 10 ms y nunca menos de 3 muestras (a 250 Hz, 10 ms son 2,5 muestras y se redondeaban a 2:
        # la onda T quedaba siempre «sin tramo basal»; hallado con la QT Database en N04)
        b0, b1 = max(on - max(int(round(0.010 * fs)), 3), 0), max(on, 1)
        if b1 - b0 < 3:
            res["nota"] = "sin tramo basal previo al QRS"
            out.append(res)
            continue
        base_seg = f[b0:b1]
        base = float(np.median(base_seg))
        noise = max(1.4826 * float(np.median(np.abs(np.diff(f[max(on - int(0.03 * fs), 0):b1])))), q_floor) + 1e-12
        rr_next = (r_idx[k + 1] - r) if k + 1 < r_idx.size else None
        end = off + int(round(tp["t_window_s"] * fs))
        if rr_next is not None:
            end = min(end, r + int(tp["t_rr_frac"] * rr_next))
        if rr_next is None and x.size - 1 < off + int(round(0.5 * tp["t_window_s"] * fs)):
            # último latido con el registro cortado antes de media ventana: la T está incompleta y el borde del
            # filtro crea un falso máximo (ECG sintético humano, último latido, N05)
            res["nota"] = "el registro termina antes de completar la onda T"
            out.append(res)
            continue
        end = min(end, x.size - 1)
        if end - off < 5:
            res["nota"] = "ventana de búsqueda de T demasiado corta"
            out.append(res)
            continue
        seg = f[off:end] - base
        ip = int(np.argmax(np.abs(seg)))
        amp = float(seg[ip])
        sgn = 1.0 if amp > 0 else -1.0
        if abs(amp) < min_snr * max(noise, float(np.std(base_seg))):
            res["nota"] = "onda T no distinguible del ruido"
            out.append(res)
            continue
        edge_n = max(int(round(0.002 * fs)), 2)
        if ip < edge_n or ip > seg.size - 1 - edge_n:
            res["nota"] = "el máximo cae en el borde de la ventana: no hay pico T definido"
            out.append(res)
            continue
        p = off + ip
        # rama descendente: máxima pendiente en sentido de retorno a la basal
        d = -sgn * df[p:end]
        if d.size < 3:
            res["nota"] = "pico T en el borde de la ventana"
            out.append(res)
            continue
        js = int(np.argmax(d))
        s = p + js
        slope = df[s]
        if sgn * slope >= 0 or js == 0:
            res["nota"] = "no hay rama descendente definida tras el pico T"
            out.append(res)
            continue
        if method == "trapecio":
            ref = min(s + int(round(TRAPEZIUM_REF_S.get(cfg.preset, 0.15) * fs)), end, x.size - 1)
            kn = _trapezium_knee(f, s, ref) if ref > s + 1 else None
            if kn is None:
                res["nota"] = "el método del trapecio no encontró el fin de T dentro de la ventana"
                out.append(res)
                continue
            t_end = float(kn)
            how = "fin = máxima área del trapecio tras la máxima pendiente (Vázquez-Seisdedos 2011)"
        else:
            t_end = s + (base - f[s]) / (slope / fs)  # en muestras (fraccionarias); slope está en unidades/s
            how = "fin = tangente de máxima pendiente ∩ basal"
        if not (p < t_end <= end + 0.05 * fs):
            res["nota"] = "el fin de T calculado queda fuera de la ventana"
            out.append(res)
            continue
        res.update(T_pico=t0 + p / fs, T_fin=t0 + t_end / fs, estado=PENDIENTE,
                   amplitud_T=amp, metodo_fin=method,
                   nota="asistido: pico = máx |x−basal|; " + how)
        out.append(res)
    return out


P_PRESETS = {
    # media móvil (ms), ventana de búsqueda antes del inicio del QRS (s), margen antes del QRS (s).
    # Se usa media móvil y no Butterworth: el pasa bajos IIR hace oscilar el QRS decenas de ms hacia
    # atrás y esas oscilaciones se confundían con una onda P.
    "humano": dict(p_smooth_ms=8.0, p_window_s=0.25, p_guard_s=0.02),
    "rata": dict(p_smooth_ms=2.0, p_window_s=0.05, p_guard_s=0.005),
    "raton": dict(p_smooth_ms=1.5, p_window_s=0.04, p_guard_s=0.004),
}


def p_wave_assisted(x, fs: float, t0: float, r_indices, cfg: ECGConfig, qrs_on=None, prev_t_end=None,
                    min_snr: float = 5.0, p_polarity: str = "auto") -> list[dict]:
    """Inicio de la onda P (asistido; SIEMPRE pendiente de revisión).

    Señal: la recibida (esta función no aplica pasa altos: deformaba la línea tras el QRS) y media móvil centrada
    de p_smooth_ms. La deriva de la línea de base no se corrige aquí; si existe, debe filtrarse antes.
    Ventana: [QRS_inicio − p_window_s, QRS_inicio − p_guard_s], sin retroceder más allá del fin
    de T del latido anterior (si se conoce) ni de la mitad del RR previo.
    Basal: mediana de los 10 ms anteriores a la ventana.
    Pico P: máxima |x − basal| en la ventana. Inicio (método de la tangente): recta tangente en el
    punto de máxima pendiente de la rama ascendente previa al pico; inicio = su cruce con la basal.
    Si |P| < min_snr · σ del ruido (estimada de la 2.ª diferencia, con el ruido de cuantización como
    mínimo), si el máximo cae en el borde de la ventana o la geometría no es válida → no disponible.

    p_polarity: «auto» toma la mayor deflexión en valor absoluto; «positiva» o «negativa» la fijan.
    En el ECG real de rata de N02 el modo automático alternaba entre una deflexión positiva y una
    negativa según el latido; fijar la polaridad es una decisión del usuario, no del programa.
    """
    if p_polarity not in ("auto", "positiva", "negativa"):
        raise ValueError(f"Polaridad de P desconocida: {p_polarity}")
    x = np.asarray(x, dtype=np.float64)
    q_floor = quantization_step(x) / np.sqrt(12.0)
    pp = cfg.p_params()
    method = cfg.p_method()
    if method not in T_END_METHODS:
        raise ValueError(f"Método de inicio de P desconocido: {method}")
    # Sin pasa altos: deformaba la línea tras el QRS (cola lenta); la basal se mide localmente.
    f = moving_average(x, fs, pp["p_smooth_ms"])
    df = moving_average(np.gradient(f) * fs, fs, pp["p_smooth_ms"])  # derivada suavizada: menos sensible al ruido
    r_idx = np.asarray(r_indices, dtype=np.int64)
    if qrs_on is None:
        qrs_on = [b["QRS_inicio"] for b in qrs_assisted(x, fs, t0, r_idx, cfg)]
    w = int(round(pp["p_window_s"] * fs))
    guard = int(round(pp["p_guard_s"] * fs))
    b10 = max(int(round(0.010 * fs)), 3)
    n_ma = int(round(pp["p_smooth_ms"] * 1e-3 * fs)) | 1  # muestras de la media móvil (impar)
    out = []
    for k, r in enumerate(r_idx):
        res = {"R_idx": int(r), "P_pico": None, "P_inicio": None, "estado": NO_DISPONIBLE, "nota": ""}
        if qrs_on[k] is None:
            res["nota"] = "sin inicio de QRS"
            out.append(res)
            continue
        on = int(round((qrs_on[k] - t0) * fs))
        a, b = on - w, on - guard
        if k > 0:
            a = max(a, (r_idx[k - 1] + r) // 2)
            if prev_t_end is not None and prev_t_end[k] is not None:
                a = max(a, int(round((prev_t_end[k] - t0) * fs)))
        if a - b10 < 0 or b - a < 5:
            res["nota"] = "ventana de búsqueda de P vacía o fuera del registro"
            out.append(res)
            continue
        base_seg = f[a - b10:a]
        base = float(np.median(base_seg))
        # ruido: DE robusta de la 2.ª diferencia de la señal original (ruido blanco: σ·√6),
        # propagada por la media móvil (÷√n). Las ondas lentas apenas contribuyen a la 2.ª diferencia.
        # Con señales suavizadas y cuantizadas (p. ej. exportaciones con 3 decimales) la mediana de la
        # 2.ª diferencia es 0; el ruido no puede ser menor que el de cuantización (q/√12).
        d2 = np.diff(x[a - b10:b], 2)
        sigma_raw = 1.4826 * float(np.median(np.abs(d2 - np.median(d2)))) / np.sqrt(6.0)
        sigma_f = max(sigma_raw / np.sqrt(max(n_ma, 1)), q_floor) + 1e-12
        seg = f[a:b] - base
        if p_polarity == "positiva":
            ip = int(np.argmax(seg))
        elif p_polarity == "negativa":
            ip = int(np.argmin(seg))
        else:
            ip = int(np.argmax(np.abs(seg)))
        amp = float(seg[ip])
        sgn = 1.0 if amp > 0 else -1.0
        if abs(amp) < min_snr * sigma_f:
            res["nota"] = f"onda P no distinguible del ruido (|P| < {min_snr:g}·σ estimada)"
            out.append(res)
            continue
        edge_n = max(int(round(0.002 * fs)), 2)
        if ip < edge_n or ip > seg.size - 1 - edge_n:
            res["nota"] = "el máximo cae en el borde de la ventana: no hay pico P definido"
            out.append(res)
            continue
        p = a + ip
        d = sgn * df[a:p + 1]  # rama ascendente: pendiente hacia el pico
        if d.size < 3:
            res["nota"] = "pico P en el borde de la ventana"
            out.append(res)
            continue
        js = int(np.argmax(d))
        s = a + js
        slope = df[s]
        if sgn * slope <= 0 or s >= p:
            res["nota"] = "no hay rama ascendente definida antes del pico P"
            out.append(res)
            continue
        if method == "trapecio":
            ref = max(s - int(round(TRAPEZIUM_REF_P_S.get(cfg.preset, 0.08) * fs)), a - b10)
            kn = _trapezium_knee(f, s, ref) if s > ref + 1 else None
            if kn is None:
                res["nota"] = "el método del trapecio no encontró el inicio de P dentro de la ventana"
                out.append(res)
                continue
            t_on = float(kn)
            how = "inicio = máxima área del trapecio antes de la máxima pendiente (Vázquez-Seisdedos 2011, en espejo)"
        else:
            t_on = s + (base - f[s]) / (slope / fs)  # muestras fraccionarias
            how = "inicio = tangente de máxima pendiente ∩ basal"
        if not (a - b10 <= t_on < p):
            res["nota"] = "el inicio de P calculado queda fuera de la ventana"
            out.append(res)
            continue
        res.update(P_pico=t0 + p / fs, P_inicio=t0 + t_on / fs, estado=PENDIENTE, amplitud_P=amp,
                   metodo_inicio=method, nota="asistido: pico = máx |x−basal| antes del QRS; " + how)
        out.append(res)
    return out


QTC_FORMULAS = {
    # nombre: (descripción, referencia, advertencia)
    "ninguna": ("Sin corrección", "", ""),
    "Bazett": ("QTc = QT / √(RR en s)", "Bazett HC, Heart 1920;7:353-370",
               "Desarrollada en humanos; sobrecorrige a frecuencias altas. No es universal."),
    "Fridericia": ("QTc = QT / ∛(RR en s)", "Fridericia LS, Acta Med Scand 1920;53:469-486",
                   "Desarrollada en humanos. No es universal."),
    "Framingham": ("QTc = QT + 154 ms · (1 − RR en s)",
                   "Sagie A, Larson MG, Goldberg RJ, Bengtson JR, Levy D, Am J Cardiol 1992;70:797-801",
                   "Regresión lineal en adultos de la cohorte de Framingham. Desarrollada en humanos. No es universal."),
    "Hodges": ("QTc = QT + 1,75 ms · (FC en lpm − 60)",
               "Hodges M, Salerno D, Erlien D, J Am Coll Cardiol 1983;1:694 (resumen)",
               "Corrección lineal por FC desarrollada en humanos. No es universal."),
    "Mitchell": ("QTc = QT / √(RR en ms / 100)",
                 "Mitchell GF, Jeron A, Koren G, Am J Physiol 1998;274:H747-H751 (ratón); forma citada en "
                 "Roussel J et al., PMC4853711 (2016)",
                 "Propuesta para ratón consciente; su validez ha sido cuestionada (Mulla W et al., Front Physiol "
                 "2022;13:1002203: puede sobrecorregir en ratón; presente también el QT sin corregir). No verificada "
                 "para rata."),
}

# Corrección QT por defecto de cada especie (N04). Humano: Fridericia, la corrección fija que la práctica de los
# estudios de QT con fármacos (ICH E14) considera más fiable; no es universalmente óptima y Bazett, Framingham o
# Hodges se pueden elegir. Rata y ratón: ninguna (no hay fórmula verificada; Mitchell se puede elegir en ratón).
QTC_DEFAULT = {"humano": "Fridericia", "rata": "ninguna", "raton": "ninguna"}

# especie en la que se desarrolló cada fórmula: usarla en otra especie se advierte en la nota del valor
QTC_SPECIES = {"Bazett": "humano", "Fridericia": "humano", "Framingham": "humano", "Hodges": "humano",
               "Mitchell": "raton"}


def qtc_warnings(formula: str, preset: str, rr_ms: float | None, rr_atypical: bool = False) -> list[str]:
    """Advertencias de aplicabilidad de una corrección QT en un latido (no cambian el valor)."""
    out = []
    sp = QTC_SPECIES.get(formula)
    if sp and sp != preset:
        name = {"humano": "humanos", "raton": "ratón", "rata": "rata"}[sp]
        out.append(f"fórmula desarrollada en {name}, aplicada a un ECG con preajuste «{preset}»")
    if rr_ms is not None and preset == "humano" and not 600.0 <= rr_ms <= 1000.0:
        out.append("FC fuera de 60–100 lpm: lejos de RR = 1 s las fórmulas divergen entre sí")
    if rr_atypical:
        out.append("RR atípico: la corrección supone un ritmo estable")
    return out


def qtc(qt_ms: float, rr_ms: float, formula: str) -> float | None:
    """QT corregido (ms) con la fórmula indicada; None si 'ninguna' o datos inválidos."""
    if formula == "ninguna" or qt_ms is None or rr_ms is None or rr_ms <= 0:
        return None
    if formula == "Bazett":
        return qt_ms / np.sqrt(rr_ms / 1000.0)
    if formula == "Fridericia":
        return qt_ms / np.cbrt(rr_ms / 1000.0)
    if formula == "Framingham":
        return qt_ms + 154.0 * (1.0 - rr_ms / 1000.0)
    if formula == "Hodges":
        return qt_ms + 1.75 * (60000.0 / rr_ms - 60.0)
    if formula == "Mitchell":
        return qt_ms / np.sqrt(rr_ms / 100.0)
    raise ValueError(f"Fórmula QTc desconocida: {formula}")


# Fracción del RR mediano que cubre la plantilla antes y después de R. En humano el fin de T queda a menudo más
# allá de 0,45·RR tras R: con la ventana simétrica de 0.5.0b1 solo se podía trasladar en el 59–68 % de los latidos
# de la QT Database; con 0,65·RR, en el 100 % (tools/evaluar_traslado_qtdb.py, N05). Rata y ratón sin cambios.
TEMPLATE_WINDOW_FRAC = {"humano": (0.45, 0.65), "rata": (0.45, 0.45), "raton": (0.45, 0.45)}


def beat_quality(x, fs: float, t0: float, r_times, half_window_s: float, exclude=(),
                 post_window_s: float | None = None) -> dict:
    """Promedio de latidos alineados en R y calidad: correlación de cada latido con la plantilla.

    half_window_s: tramo antes de R (y después, si no se da post_window_s).
    exclude: índices de latidos a excluir (p. ej. RR atípicos). Devuelve plantilla, DE y r por latido.
    """
    from .evoked import epochs
    keep = [i for i in range(len(r_times)) if i not in set(exclude)]
    post = half_window_s if post_window_s is None else post_window_s
    ep = epochs(x, fs, t0, [r_times[i] for i in keep], half_window_s * 1000, post * 1000)
    mat = ep["matriz"]
    r = [float(np.corrcoef(row, ep["media"])[0, 1]) if mat.shape[0] > 1 and np.std(row) > 0 else float("nan")
         for row in mat]
    return {"t_ms": ep["t_ms"], "media": ep["media"], "de": ep["de"], "n": int(mat.shape[0]),
            "incluidos": [keep[i] for i in ep["incluidos"]], "excluidos_borde": [keep[i] for i in ep["excluidos"]],
            "excluidos_usuario": sorted(set(exclude)), "r_por_latido": r,
            "r_mediana": float(np.nanmedian(r)) if r else float("nan")}


# P01 (D3): control de revisión, no de detección. Correlación mediana de cada latido con el latido mediano por
# debajo de la cual se avisa de que los «R» pueden ser ruido. En señales sintéticas (P01/P01-1): ECG de las tres
# especies, con ruido, deriva, 200 Hz o derivación invertida, r ≥ 0,91; ruido puro y ruido browniano 0,16–0,51.
# No está validado con registros reales: solo añade un aviso; no cambia R, RR, FC ni HRV.
COHERENCE_MIN = 0.6


def beat_coherence(x, fs: float, r_indices, max_beats: int = 2000) -> dict:
    """Correlación de Pearson de cada latido (±0,4·RR mediano, máx. ±0,4 s) con el latido mediano.

    Devuelve r_mediana y r_p10 (None con menos de 3 latidos completos y finitos) y n latidos usados."""
    x = np.asarray(x, dtype=np.float64)
    idx = np.asarray(r_indices, dtype=np.int64)
    out = {"r_mediana": None, "r_p10": None, "n": 0}
    if idx.size < 3:
        return out
    h = int(max(5, min(0.4 * float(np.median(np.diff(idx))), 0.4 * fs)))
    idx = idx[(idx - h >= 0) & (idx + h < x.size)]
    if idx.size > max_beats:
        idx = idx[np.linspace(0, idx.size - 1, max_beats).astype(np.int64)]
    if idx.size < 3:
        return out
    seg = np.stack([x[i - h:i + h + 1] for i in idx])
    seg = seg[np.all(np.isfinite(seg), axis=1)]
    if seg.shape[0] < 3:
        return out
    seg = seg - seg.mean(axis=1, keepdims=True)
    tpl = np.median(seg, axis=0)
    tpl = tpl - tpl.mean()
    den = np.sqrt((seg ** 2).sum(axis=1) * float((tpl ** 2).sum()))
    r = np.where(den > 0, (seg @ tpl) / np.where(den > 0, den, 1.0), 0.0)
    return {"r_mediana": float(np.median(r)), "r_p10": float(np.percentile(r, 10)), "n": int(r.size)}


def coherence_warning(coh: dict) -> str | None:
    """Aviso de revisión si los latidos no se parecen entre sí (P01, D3); None si no aplica o no es evaluable."""
    rm = coh.get("r_mediana")
    if rm is None or rm >= COHERENCE_MIN:
        return None
    return (f"REQUIERE REVISIÓN: los latidos detectados no son coherentes entre sí (correlación mediana con el latido "
            f"mediano r = {rm:.2f} < {COHERENCE_MIN:g}, {coh.get('n', 0)} latidos). La señal puede no contener ECG "
            "evaluable (ruido, electrodo suelto o canal equivocado). No use RR, FC ni HRV sin confirmar los R en la "
            "gráfica.")


def r_placement_review(x, fs: float, r_indices, polarity: str, r_per_beat=None, beat_ids=None,
                       pos_frac: float = 0.5, near_ms: float = 80.0, min_sep_ms: float = 15.0,
                       premature_frac: float = 0.6, low_r: float = 0.8, low_amp_frac: float = 0.4) -> dict:
    """Revisión de la posición de R (N06). No corrige nada: devuelve avisos para el investigador.

    - Complejo predominantemente negativo (polaridad «negativa»): un R negativo no es un error por sí mismo
      (complejo QS, derivación con QRS negativo). Si en ±near_ms hay una onda positiva de al menos pos_frac de la
      amplitud negativa, separada ≥ min_sep_ms, el R detectado puede estar en S: se avisa con su amplitud y posición.
    - Latido prematuro (RR previo < premature_frac·mediana) con forma distinta del promedio (r < low_r): posible R
      sobre T o artefacto.
    - R de baja amplitud (< low_amp_frac de la mediana, mismo signo): posible R sobre otra onda o ruido.
    La basal de cada latido es la mediana de la señal entre 300 ms antes y 500 ms después de R.
    r_per_beat: correlación de cada latido con el promedio (alineada con beat_ids, índices de latido).
    P01: además, aviso global si los latidos no son coherentes entre sí (`beat_coherence`, `COHERENCE_MIN`).
    """
    x = np.asarray(x, dtype=np.float64)
    idx = np.asarray(r_indices, dtype=np.int64)
    out = {"global": [], "latidos": []}
    if idx.size < 3:
        return out
    cw = coherence_warning(beat_coherence(x, fs, idx))
    if cw:
        out["global"].append(cw)
    pre, post = int(0.3 * fs), int(0.5 * fs)
    near, sep = int(near_ms * fs / 1000.0), int(min_sep_ms * fs / 1000.0)
    amps, pos_amp, pos_lag = [], [], []
    for i in idx:
        a, b = max(0, i - pre), min(x.size, i + post)
        base = float(np.nanmedian(x[a:b]))
        amps.append(float(x[i] - base))
        s0, s1 = max(0, i - near), min(x.size, i + near + 1)
        seg = x[s0:s1] - base
        far = np.abs(np.arange(s0, s1) - i) >= sep
        if far.any():
            k = int(np.nanargmax(np.where(far, seg, -np.inf)))
            pos_amp.append(float(seg[k]))
            pos_lag.append((s0 + k - i) * 1000.0 / fs)
        else:
            pos_amp.append(float("nan"))
            pos_lag.append(float("nan"))
    amps = np.asarray(amps)
    med_amp = float(np.median(amps))
    if polarity == "negativa" and med_amp < 0:
        ratio = float(np.nanmedian(np.asarray(pos_amp)) / abs(med_amp))
        lag = float(np.nanmedian(np.asarray(pos_lag)))
        if ratio >= pos_frac:
            out["global"].append(
                f"R detectado en la deflexión negativa dominante; hay una onda positiva de {ratio * 100:.0f} % de su "
                f"amplitud a {lag:+.0f} ms (mediana): el «R» puede estar en S. Confirme con la morfología y la "
                "derivación antes de usar QRS, PR o QT.")
        else:
            out["global"].append(
                "Complejo predominantemente negativo (QS o derivación con QRS negativo): el R se situó en la "
                f"deflexión negativa; la mayor onda positiva cercana es {max(ratio, 0) * 100:.0f} % de su amplitud. "
                "No es un error por sí mismo; confirme la derivación.")
    rr = np.diff(idx) / fs
    med_rr = float(np.median(rr)) if rr.size else float("nan")
    rmap = dict(zip(beat_ids, r_per_beat)) if (r_per_beat is not None and beat_ids is not None) else {}
    for k in range(idx.size):
        notes = []
        if k > 0 and rr[k - 1] < premature_frac * med_rr:
            rv = rmap.get(k)
            if rv is not None and np.isfinite(rv) and rv < low_r:
                notes.append(f"latido prematuro (RR {rr[k - 1] * 1000:.0f} ms) con forma distinta del promedio "
                             f"(r = {rv:.2f}): posible R sobre T o artefacto")
        if np.sign(amps[k]) == np.sign(med_amp) and abs(amps[k]) < low_amp_frac * abs(med_amp):
            notes.append(f"R de baja amplitud ({abs(amps[k]) / abs(med_amp) * 100:.0f} % de la mediana): posible R "
                         "sobre otra onda o ruido")
        elif np.sign(amps[k]) != np.sign(med_amp) and amps[k] != 0:
            notes.append("R con polaridad contraria a la del resto: posible R sobre otra onda o artefacto")
        if notes:
            out["latidos"].append({"latido": k, "avisos": notes})
    return out


FIDUCIAL_KINDS = ("P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")


def fiducial_dispersion(offsets_ms, tol_ms: float = 3.0, min_cluster_frac: float = 0.2) -> dict:
    """Coherencia de un fiducial entre latidos, a partir de su posición relativa a R (ms).

    offsets_ms: secuencia con None para los latidos sin marcador.
    Un latido es discrepante si se aparta de la mediana más de max(tol_ms, 3·DE robusta).
    Se declara «bimodal» si, al ordenar las posiciones, hay un salto mayor que 2·tol_ms que deja a
    cada lado al menos min_cluster_frac de los latidos: el criterio está eligiendo rasgos distintos
    según el latido y sus valores no deben promediarse sin revisión.
    """
    vals = np.array([np.nan if v is None else float(v) for v in offsets_ms], dtype=np.float64)
    ok = np.isfinite(vals)
    n = int(ok.sum())
    out = {"n": n, "mediana_ms": None, "de_robusta_ms": None, "discrepantes": [], "bimodal": False,
           "grupos_ms": [], "tol_ms": float(tol_ms)}
    if n == 0:
        return out
    v = vals[ok]
    med = float(np.median(v))
    rsd = float(1.4826 * np.median(np.abs(v - med)))
    lim = max(tol_ms, 3.0 * rsd)
    out.update(mediana_ms=med, de_robusta_ms=rsd,
               discrepantes=[int(i) for i in np.flatnonzero(ok & (np.abs(vals - med) > lim))])
    if n >= 4:
        s = np.sort(v)
        gaps = np.diff(s)
        j = int(np.argmax(gaps))
        k_min = max(int(np.ceil(min_cluster_frac * n)), 2)
        if gaps[j] > 2.0 * tol_ms and j + 1 >= k_min and n - (j + 1) >= k_min:
            out["bimodal"] = True
            out["grupos_ms"] = [float(np.median(s[:j + 1])), float(np.median(s[j + 1:]))]
    return out


# Referencia de variabilidad para decidir si un tramo de la plantilla «no tiene forma» (N06):
#  «forma»: DE entre latidos tras restar la media de cada tramo (sin el desplazamiento de basal). Corrige que en ECG
#           humanos reales todos los fiduciales se copiaran sin ajuste.
#  «de_plantilla»: la DE entre latidos sin corregir (criterio de 0.6.0rc1 y anteriores).
# Rata y ratón conservan el criterio anterior: no se cambian sus métodos sin anotaciones de referencia de esas
# especies (en el ECG real de rata de N02 el criterio nuevo cambiaba el fin de T de 15 de 18 latidos).
FLAT_REFERENCE = {"humano": "forma", "rata": "de_plantilla", "raton": "de_plantilla"}


def propagate_fiducials(x, fs: float, t0: float, r_indices, template_t_ms, template, offsets_ms: dict,
                        search_ms: float = 5.0, window_ms: float = 12.0, min_r: float = 0.8,
                        min_gain: float = 0.002, template_sd=None, flat_k: float = 4.0,
                        flat_reference: str = "de_plantilla") -> list[dict]:
    """Traslada a cada latido los fiduciales que el usuario fijó sobre el latido promedio.

    template_t_ms/template: plantilla alineada en R (p. ej. la media de `beat_quality`).
    offsets_ms: {tipo de marcador: posición relativa a R en la plantilla (ms)}.
    Para cada latido y fiducial se toma el tramo de la plantilla de ±window_ms alrededor del fiducial y
    se busca, con un desplazamiento de hasta ±search_ms, la posición del latido con mayor correlación
    (sin interpolar: resolución de una muestra). Con search_ms = 0 se copia la posición tal cual.
    Si la correlación máxima es menor que min_r, o el tramo sale del registro, el fiducial de ese
    latido queda sin asignar (con su motivo): no se coloca un punto que la forma local no respalda.
    Si el máximo cae en el borde de la búsqueda o mejora r en menos de min_gain respecto a no
    desplazar, se conserva la posición de la plantilla y la nota lo indica (en tramos casi lineales la
    correlación no localiza nada).
    template_sd (DE entre latidos en cada punto de la plantilla, opcional): si se da, se activa la comprobación de
    forma. Si el tramo de la plantilla tiene un rango menor que flat_k veces la variabilidad entre latidos, no hay
    forma que comparar; se copia la posición y la nota lo dice.
    flat_reference (N06, ver FLAT_REFERENCE): «de_plantilla» usa template_sd tal cual (criterio anterior);
    «forma» mide la variabilidad en la ventana de comparación tras restar la media de cada latido. La correlación
    no ve la basal de cada latido y template_sd la incluye: con la deriva de basal de ECG humanos reales superaba
    el rango de cualquier tramo y todos los fiduciales se copiaban sin ajuste.
    """
    if flat_reference not in ("forma", "de_plantilla"):
        raise ValueError(f"flat_reference desconocido: {flat_reference!r}")
    x = np.asarray(x, dtype=np.float64)
    tt = np.asarray(template_t_ms, dtype=np.float64)
    tpl = np.asarray(template, dtype=np.float64)
    tsd = None if template_sd is None else np.asarray(template_sd, dtype=np.float64)
    if tsd is not None and tsd.size != tpl.size:
        raise ValueError("La DE de la plantilla debe tener el tamaño de la plantilla.")
    if tt.size != tpl.size or tt.size < 3:
        raise ValueError("Plantilla vacía o con ejes de distinto tamaño.")
    dt_ms = 1000.0 / fs
    i_r_tpl = int(np.argmin(np.abs(tt)))
    hw = max(int(round(window_ms / dt_ms)), 2)
    sw = max(int(round(search_ms / dt_ms)), 0)
    r_arr = np.asarray(r_indices, dtype=np.int64)
    beats = [{"R_idx": int(r)} for r in r_arr]
    lags = list(range(-sw, sw + 1))
    for kind, off in offsets_ms.items():
        j = i_r_tpl + int(round(off / dt_ms))  # índice del fiducial en la plantilla
        if j - hw < 0 or j + hw >= tpl.size:
            for beat in beats:
                beat[kind] = {"t": None, "r": None, "desplazamiento_ms": None,
                              "nota": "el fiducial está demasiado cerca del borde de la plantilla"}
            continue
        seg_t = tpl[j - hw:j + hw + 1]
        centers = r_arr + (j - i_r_tpl)  # posición equivalente en cada latido
        if template_sd is None:
            flat = False
        elif flat_reference == "forma":
            flat = float(np.ptp(seg_t)) < flat_k * _shape_sd(x, centers, hw)
        else:
            flat = float(np.ptp(seg_t)) < flat_k * float(np.nanmean(tsd[j - hw:j + hw + 1]))
        # bloques de latidos para acotar la memoria (n_latidos × desplazamientos × muestras)
        chunk = max(1, int(4_000_000 // max((2 * sw + 1) * (2 * hw + 1), 1)))
        for k0 in range(0, centers.size, chunk):
            rho_m = _lag_correlations(x, centers[k0:k0 + chunk], hw, sw, seg_t)
            for k, row in enumerate(rho_m.tolist()):
                c = int(centers[k0 + k])
                best = (None, -np.inf)
                rho0 = -np.inf
                for lag, rho in zip(lags, row):
                    if rho != rho:  # NaN: el tramo sale del registro o no es finito
                        continue
                    if lag == 0:
                        rho0 = rho
                    if rho > best[1] + 1e-12 or (abs(rho - best[1]) <= 1e-12 and best[0] is not None
                                                 and abs(lag) < abs(best[0])):
                        best = (lag, rho)
                beats[k0 + k][kind] = _fiducial_entry(best, rho0, c, sw, min_gain, min_r, flat, flat_k, t0, fs, dt_ms)
    return beats


def _shape_sd(x, centers, hw: int) -> float:
    """DE media entre latidos de los tramos x[c−hw : c+hw+1], restada la media de cada tramo (variabilidad de forma,
    sin el desplazamiento de basal). Solo tramos dentro del registro y finitos; NaN si quedan menos de 2."""
    c = np.asarray(centers, dtype=np.int64)
    c = c[(c - hw >= 0) & (c + hw < x.size)]
    if c.size < 2:
        return float("nan")
    segs = x[c[:, None] + np.arange(-hw, hw + 1)[None, :]]
    segs = segs[np.isfinite(segs).all(axis=1)]
    if segs.shape[0] < 2:
        return float("nan")
    segs = segs - segs.mean(axis=1, keepdims=True)
    return float(np.mean(np.std(segs, axis=0, ddof=1)))


def _lag_correlations(x, centers, hw: int, sw: int, seg_t) -> np.ndarray:
    """r de Pearson (n_latidos × 2·sw+1) entre seg_t y x[c+lag−hw : c+lag+hw+1]; NaN si el tramo sale del
    registro o contiene valores no finitos. Un tramo (o plantilla) constante da 1 si coincide con la plantilla
    salvo una constante y 0 si no, como en la comparación muestra a muestra."""
    w = 2 * hw + 1
    n = int(centers.size)
    rel = np.arange(-sw, sw + 1)[:, None] + np.arange(w)[None, :] - hw
    idx = np.asarray(centers, dtype=np.int64)[:, None, None] + rel[None, :, :]
    inside = (idx[:, :, 0] >= 0) & (idx[:, :, -1] < x.size)
    segs = x[np.clip(idx, 0, max(x.size - 1, 0))] if x.size else np.full(idx.shape, np.nan)
    ok = inside & np.isfinite(segs).all(axis=2)
    segs = np.where(ok[:, :, None], segs, 0.0)
    sc = segs - segs.mean(axis=2, keepdims=True)
    tc = seg_t - seg_t.mean()
    with np.errstate(invalid="ignore", divide="ignore"):
        num = sc @ tc
        den = np.sqrt((sc * sc).sum(axis=2)) * np.sqrt(float(tc @ tc))
        rho = np.clip(num / den, -1.0, 1.0)
    degenerate = ok & ((np.std(segs, axis=2) == 0) | (np.std(seg_t) == 0))
    if degenerate.any():
        for a, b in zip(*np.nonzero(degenerate)):
            rho[a, b] = 1.0 if np.allclose(sc[a, b], tc) else 0.0
    rho[~ok] = np.nan
    return rho.reshape(n, 2 * sw + 1)


def _fiducial_entry(best, rho0, c, sw, min_gain, min_r, flat, flat_k, t0, fs, dt_ms) -> dict:
    note_extra = ""
    if sw == 0 and best[0] is not None:
        # sin búsqueda la posición es la de la plantilla: copiada, no ajustada (N06: antes no se distinguía)
        note_extra = "; sin refinamiento: búsqueda de 0 ms, se copia la posición de la plantilla"
    elif best[0] is not None and best[0] != 0 and (abs(best[0]) == sw or best[1] - rho0 < min_gain):
        # en tramos casi lineales (p. ej. la cola de T) la correlación apenas cambia con el
        # desplazamiento: un máximo en el borde de la búsqueda o una mejora mínima no son evidencia
        note_extra = ("; sin refinamiento: la correlación no tiene un máximo interior claro"
                      if abs(best[0]) == sw else
                      f"; sin refinamiento: mejora de r < {min_gain:g}")
        best = (0, rho0)
    if best[0] is None:
        return {"t": None, "r": None, "desplazamiento_ms": None,
                "nota": "el tramo de comparación sale del registro"}
    if flat:
        # el tramo de la plantilla no varía más que los latidos entre sí: la correlación mide ruido y no
        # puede confirmar ni rechazar la forma; se copia la posición de la plantilla
        return {"t": t0 + c / fs, "r": rho0 if np.isfinite(rho0) else None, "desplazamiento_ms": 0.0,
                "nota": f"plantilla; tramo sin forma distinguible (rango < {flat_k:g}·DE entre latidos): "
                        "se copia la posición, sin refinamiento ni comprobación de forma"}
    if best[1] < min_r:
        return {"t": None, "r": best[1], "desplazamiento_ms": best[0] * dt_ms,
                "nota": f"forma local distinta de la plantilla (r = {best[1]:.2f} < {min_r:g})"}
    return {"t": t0 + (c + best[0]) / fs, "r": best[1], "desplazamiento_ms": best[0] * dt_ms,
            "nota": f"plantilla; desplazamiento {best[0] * dt_ms:+.2f} ms, r = {best[1]:.3f}" + note_extra}


INTERVALS = {
    # nombre: (marcador inicial, marcador final, usa_siguiente_latido_para_final)
    "PR_PQ": ("P_inicio", "QRS_inicio", False),
    "segmento_PR_PQ": ("P_fin", "QRS_inicio", False),
    "QRS": ("QRS_inicio", "QRS_fin", False),
    "QT": ("QRS_inicio", "T_fin", False),
    "Tp_Te": ("T_pico", "T_fin", False),
    "TQ": ("T_fin", "QRS_inicio", True),
}


def intervals_from_fiducials(beats: list[dict]) -> list[dict]:
    """beats: lista ordenada de dicts {marcador: (tiempo_s, origen)} con origen
    'manual' | 'automatico' | 'asistido' | 'corregido'. Devuelve intervalos (ms) por latido.
    """
    out = []
    for k, beat in enumerate(beats):
        row = {"n": k + 1}
        for name, (m_a, m_b, nxt) in INTERVALS.items():
            fa = beat.get(m_a)
            fb = (beats[k + 1].get(m_b) if k + 1 < len(beats) else None) if nxt else beat.get(m_b)
            if nxt and k + 1 >= len(beats):
                row[name] = unavailable("ms", "último latido del segmento: no hay QRS siguiente")
                continue
            if fa is None or fb is None:
                missing = [m for m, f in ((m_a, fa), (m_b + (" (latido siguiente)" if nxt else ""), fb)) if f is None]
                row[name] = unavailable("ms", "falta marcador: " + ", ".join(missing))
                continue
            (ta, oa), (tb, ob) = fa, fb
            v = (tb - ta) * 1000.0
            if v <= 0:
                row[name] = unavailable("ms", "orden de marcadores inconsistente")
                continue
            origins = {oa, ob}
            if "asistido" in origins or "automatico" in origins:
                st = PENDIENTE
                note = "incluye marcadores asistidos/automáticos sin confirmar"
            else:
                st = MANUAL
                note = "calculado desde marcadores manuales"
            if name == "TQ":
                note = "TQ = QRS_inicio(latido siguiente) − T_fin; " + note
            row[name] = measure(v, "ms", st, note)
        out.append(row)
    return out


TQ_METHOD = ("TQ(i) = inicio del QRS del latido i+1 − fin de T del latido i, medido entre marcadores. El inicio "
             "de Q se usa como inicio del QRS solo si el marcador QRS_inicio se colocó en Q; no se infiere una Q.")


def tq_checks(rows: list[dict], beats: list[dict], finite_between=None) -> None:
    """Revisa TQ en las filas ya calculadas (modifica `rows`).

    - Latido siguiente excluido: TQ queda pendiente de revisión; `tq_summary_values` lo deja fuera del resumen.
    - RR del latido siguiente atípico (posible latido perdido o discontinuidad): pendiente de revisión.
    - finite_between(t_a, t_b) → False si faltan muestras entre T_fin y el QRS siguiente: no disponible.
    """
    for k, row in enumerate(rows):
        m = row.get("TQ")
        if not isinstance(m, dict) or m.get("valor") is None:
            continue
        nxt = rows[k + 1] if k + 1 < len(rows) else None
        if nxt is None:
            continue
        t_a = (beats[k].get("T_fin") or (None,))[0]
        t_b = (beats[k + 1].get("QRS_inicio") or (None,))[0]
        if finite_between is not None and t_a is not None and t_b is not None and not finite_between(t_a, t_b):
            row["TQ"] = unavailable("ms", "faltan muestras del registro entre T_fin y el QRS siguiente")
            continue
        notes = []
        if nxt.get("excluido"):
            notes.append("el latido siguiente está excluido: no cuenta en el resumen")
        if (nxt.get("RR") or {}).get("estado") == PENDIENTE:
            notes.append("RR siguiente atípico (posible latido perdido o discontinuidad)")
        elif (nxt.get("RR") or {}).get("nota") == RR_ZERO_NOTE:
            notes.append("RR siguiente = 0 ms (R duplicado)")
        if notes:
            row["TQ"] = dict(m, estado=PENDIENTE, nota=m.get("nota", "") + "; " + "; ".join(notes))


def tq_summary_values(rows: list[dict]) -> list[float]:
    """Valores de TQ que cuentan en el resumen: latido incluido y latido siguiente incluido."""
    out = []
    for k, r in enumerate(rows):
        v = (r.get("TQ") or {}).get("valor")
        if v is None or r.get("excluido") or (k + 1 < len(rows) and rows[k + 1].get("excluido")):
            continue
        out.append(float(v))
    return out


def tq_consistency(beats: list[dict], r_times) -> list[dict]:
    """Comprobación de TQ con QT y RR, latido a latido.

    Con QR(i) = R(i) − QRS_inicio(i) se cumple exactamente TQ(i) = RR(i→i+1) − QT(i) − (QR(i+1) − QR(i)).
    RR − QT solo coincide con TQ si QR no cambia entre latidos; el término (QR(i+1) − QR(i)) mide esa diferencia.
    Devuelve, por latido: TQ directo, RR − QT, diferencia de QR y residuo de la identidad (ms; None si falta algo).
    """
    out = []
    r = [float(t) for t in r_times]
    for k in range(len(beats)):
        e = {"n": k + 1, "TQ_directo_ms": None, "RR_menos_QT_ms": None, "dif_QR_ms": None, "residuo_ms": None}
        if k + 1 < len(beats):
            q0, te = (beats[k].get("QRS_inicio") or (None,))[0], (beats[k].get("T_fin") or (None,))[0]
            q1 = (beats[k + 1].get("QRS_inicio") or (None,))[0]
            if None not in (q0, te, q1):
                tq = (q1 - te) * 1000.0
                rr_qt = ((r[k + 1] - r[k]) - (te - q0)) * 1000.0
                dqr = ((r[k + 1] - q1) - (r[k] - q0)) * 1000.0
                e.update(TQ_directo_ms=tq, RR_menos_QT_ms=rr_qt, dif_QR_ms=dqr, residuo_ms=tq - (rr_qt - dqr))
        out.append(e)
    return out
