"""Centro de control de calidad: comprobaciones de un canal y de las mediciones.

Cada comprobación devuelve hallazgos con su criterio explícito. Son avisos para revisar, no veredictos:
el programa no elimina ni corrige nada por su cuenta. Los umbrales son valores de partida razonables,
no validados; se pueden cambiar en `QCConfig` y quedan registrados con cada informe.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

INFO, AVISO = "info", "aviso"
CHUNK = 1 << 20


@dataclass
class QCConfig:
    sat_min_run_ms: float = 2.0       # tramo mínimo pegado al máximo o al mínimo absoluto
    sat_range_frac: float = 0.995     # o |x| ≥ esta fracción del rango de adquisición (Range=), si se conoce
    sat_far_frac: float = 0.9         # N06: meseta con |x| < esta fracción del rango conocido → no es saturación
    outlier_k: float = 2.0            # N06: extremo aislado si dista de la mediana > k veces lo que el p99,9
    jump_k: float = 25.0              # salto entre muestras > jump_k · DE robusta de la 1.ª diferencia
    flat_min_s: float = 0.5           # tramo constante (señal sin variación) más largo que esto
    noise_frac: float = 0.05          # ruido de alta frecuencia > esta fracción del rango robusto
    drift_frac: float = 0.25          # deriva lineal de la mediana por segundo > esta fracción del rango robusto
    max_listed: int = 50              # tiempos listados por hallazgo

    def to_dict(self):
        return asdict(self)


TIPO_TEXTO = {
    "registro_corto": "registro corto", "sin_datos": "sin datos", "muestras_ausentes": "muestras ausentes",
    "canal_de_estimulo": "canal de estímulo", "posible_saturacion": "posible saturación",
    "discontinuidad": "salto o discontinuidad", "tramo_plano": "tramo plano", "interferencia_de_red": "interferencia de red",
    "ruido_alta_frecuencia": "ruido de alta frecuencia", "deriva_basal": "deriva de la basal",
    "medidas_baja_confianza": "medidas de baja confianza", "eventos_incompletos": "eventos incompletos",
    "amplitud_insuficiente": "amplitud insuficiente",
}


def tipo_texto(tipo: str) -> str:
    """Nombre legible de un tipo de hallazgo (la clave se conserva en las exportaciones)."""
    return TIPO_TEXTO.get(tipo, tipo.replace("_", " "))


def _finding(tipo, nivel, descripcion, criterio, tiempos=(), valor=None, canal=""):
    return {"tipo": tipo, "nivel": nivel, "canal": canal, "descripcion": descripcion, "criterio": criterio,
            "tiempos_s": [float(t) for t in tiempos], "valor": valor}


def _plateau_by_rounding(x, i: int, j: int, q: float, k: float = 3.0) -> bool:
    """¿La meseta x[i:j] en un extremo se explica por el redondeo de un pico liso? (N06)

    Se ajusta una parábola a las muestras de ambos lados (tantas como dure la meseta, mínimo 10 por lado) y se
    calcula cuánto habría sobrepasado la meseta un pico con esa curvatura: |a|·(w/2)². Si el redondeo al paso q
    explica la meseta, ese exceso es del orden de q; una señal recortada da mesetas mucho más largas de lo que su
    curvatura permite. Devuelve True si exceso ≤ k·q y la curvatura tiene el signo de un extremo de ese lado.
    """
    if q <= 0:
        return False
    n = int(np.asarray(x).shape[0])
    w = j - i
    L = max(w, 10)
    a0, b1 = max(i - L, 0), min(j + L, n)
    if i - a0 < 3 or b1 - j < 3:
        return False
    left = np.asarray(x[a0:i], dtype=np.float64)
    right = np.asarray(x[j:b1], dtype=np.float64)
    tt = np.r_[np.arange(a0, i), np.arange(j, b1)] - (i + j - 1) / 2.0
    yy = np.r_[left, right]
    ok = np.isfinite(yy)
    if ok.sum() < 6:
        return False
    a = float(np.polyfit(tt[ok], yy[ok], 2)[0])
    v = float(np.median(np.asarray(x[i:j], dtype=np.float64)))
    side = np.sign(v - float(np.median(yy[ok])))  # +1: meseta arriba (máximo), −1: abajo (mínimo)
    if side == 0 or np.sign(-a) != side:
        return False
    return abs(a) * (w / 2.0) ** 2 <= k * q


def _runs(mask: np.ndarray, min_len: int):
    if mask.size == 0:
        return []
    m = np.concatenate([[False], mask, [False]]).astype(np.int8)
    d = np.diff(m)
    s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(int(a), int(b)) for a, b in zip(s, e) if b - a >= min_len]


def check_channel(x, fs: float, t0: float, name: str = "", unit: str = "", acq_range: float | None = None,
                  cfg: QCConfig | None = None, role: str = "") -> list[dict]:
    """Comprobaciones sobre un canal (por tramos: sirve con canales mapeados de horas).

    role="estimulo": solo se comprueban las muestras ausentes; un tren de pulsos pasa casi todo el tiempo en
    su valor mínimo y sin variación, y las comprobaciones de forma no tienen sentido.
    """
    cfg = cfg or QCConfig()
    n = int(np.asarray(x).shape[0])
    out = []
    if n < 3:
        return [_finding("registro_corto", AVISO, "El canal tiene menos de 3 muestras.", "n < 3", canal=name)]
    # --- pasada 1: NaN, extremos, cuantiles aproximados (sobre una submuestra regular)
    n_nan, lo, hi = 0, np.inf, -np.inf
    step = max(n // 2_000_000, 1)
    sample = np.asarray(x[::step], dtype=np.float64)
    for a in range(0, n, CHUNK):
        s = np.asarray(x[a:a + CHUNK], dtype=np.float64)
        f = np.isfinite(s)
        n_nan += int((~f).sum())
        if f.any():
            lo, hi = min(lo, float(s[f].min())), max(hi, float(s[f].max()))
    if n_nan == n:
        return [_finding("sin_datos", AVISO, "El canal no contiene valores numéricos.", "todas las muestras NaN",
                         canal=name)]
    sf = sample[np.isfinite(sample)]
    p_lo, p_hi = np.percentile(sf, [0.5, 99.5])
    rrange = float(p_hi - p_lo) or float(hi - lo) or 1.0
    full = float(hi - lo) or 1.0  # ruido y deriva frente al rango total: con respuestas breves y escasas, el
    # rango robusto es casi todo ruido y cualquier canal parecería ruidoso
    if n_nan:
        # tramos de NaN (muestras ausentes o celdas vacías)
        times = []
        for a in range(0, n, CHUNK):
            s = np.asarray(x[a:a + CHUNK], dtype=np.float64)
            for i, j in _runs(~np.isfinite(s), 1):
                if len(times) < cfg.max_listed:
                    times.append(t0 + (a + i) / fs)
        out.append(_finding("muestras_ausentes", AVISO, f"{n_nan} muestras sin valor numérico (NaN) en "
                            f"{'al menos ' if len(times) >= cfg.max_listed else ''}{len(times)} tramos.",
                            "celdas vacías o no numéricas en el archivo de origen", times, n_nan, name))
    if role == "estimulo":
        out.append(_finding("canal_de_estimulo", INFO, "Canal de estímulo: solo se comprueban las muestras ausentes.",
                            "función del canal = estímulo", (), None, name))
        return out
    # un «extremo» que comparten muchas muestras es una línea de base (p. ej. un canal casi siempre en 0),
    # no una saturación
    frac_lo = float(np.mean(sf <= lo)) if sf.size else 0.0
    frac_hi = float(np.mean(sf >= hi)) if sf.size else 0.0
    check_lo, check_hi = frac_lo <= 0.10, frac_hi <= 0.10
    # N06: valor extremo aislado, independiente de la saturación. El máximo o el mínimo del canal quedan a más de
    # outlier_k veces la distancia entre la mediana y el percentil 99,9 (o 0,1): un pico que no se parece al resto
    # de la señal (artefacto, golpe, desconexión breve). No dice qué es; pide revisar ese tramo.
    # Solo en canales ECG: cada latido alcanza amplitudes parecidas. En respuestas evocadas breves y escasas el
    # máximo puede quedar muy por encima del percentil 99,9 sin ser un artefacto.
    med = float(np.median(sf))
    p_lo3, p_hi3 = np.percentile(sf, [0.1, 99.9])
    iso = []
    for ext, ref in (((hi, p_hi3), (lo, p_lo3)) if role == "ecg" else ()):
        if abs(ref - med) > 0 and abs(ext - med) > cfg.outlier_k * abs(ref - med):
            iso.append(ext)
    if iso:
        times = []
        for a in range(0, n, CHUNK):
            s = np.asarray(x[a:a + CHUNK], dtype=np.float64)
            for e in iso:
                times += [t0 + (a + int(i)) / fs for i in np.flatnonzero(s == e)[:1]]
        out.append(_finding("extremo_aislado", AVISO,
                            f"{len(iso)} valor(es) extremo(s) aislado(s) ({', '.join(f'{e:.4g}' for e in iso)} {unit}): "
                            "muy por fuera de la amplitud habitual del canal. Posible artefacto; revise ese tramo y los "
                            "latidos o eventos cercanos.",
                            f"|extremo − mediana| > {cfg.outlier_k:g} × |percentil 99,9 (o 0,1) − mediana|",
                            times[:cfg.max_listed], len(iso), name))
    # --- pasada 2: saturación, saltos, tramos planos (con solapamiento de una muestra entre tramos)
    d_sample = np.diff(sf)
    sd_d = 1.4826 * float(np.median(np.abs(d_sample - np.median(d_sample)))) if d_sample.size else 0.0
    q = np.diff(np.unique(sf))
    q_step = float(q[q > 1e-9 * max(rrange, 1e-300)].min()) if q.size and (q > 1e-9 * max(rrange, 1e-300)).any() else 0.0
    jump_thr = cfg.jump_k * max(sd_d, q_step, 1e-12)
    sat_min = max(int(round(cfg.sat_min_run_ms * fs / 1000)), 2)
    flat_min = max(int(round(cfg.flat_min_s * fs)), 3)
    sat_t, jump_t, flat_t, far_t = [], [], [], []
    n_sat = n_jump = n_flat = n_round = n_far = 0
    tol = max(q_step, 1e-12 * max(abs(hi), abs(lo), 1.0))
    for a in range(0, n, CHUNK):
        b = min(a + CHUNK + 1, n)
        s = np.asarray(x[a:b], dtype=np.float64)
        at_ext = np.zeros(s.shape, dtype=bool)
        if check_hi:
            at_ext |= s >= hi - 0.5 * tol
        if check_lo:
            at_ext |= s <= lo + 0.5 * tol
        if acq_range:
            at_ext |= np.abs(s) >= cfg.sat_range_frac * acq_range
        for i, j in _runs(at_ext, sat_min):
            if a > 0 and i == 0:
                continue  # tramo que empieza en el solapamiento: ya contado en el bloque anterior
            v = float(np.median(s[i:j]))
            in_range = bool(acq_range) and abs(v) >= cfg.sat_range_frac * acq_range
            if not in_range:
                # N06: meseta en el extremo del canal. Si la explica el redondeo de un pico liso, no es saturación;
                # si el rango de adquisición se conoce y queda lejos, no puede ser saturación del conversor
                if _plateau_by_rounding(x, a + i, a + j, max(q_step, tol)):
                    n_round += 1
                    continue
                if acq_range and abs(v) < cfg.sat_far_frac * acq_range:
                    n_far += 1
                    if len(far_t) < cfg.max_listed:
                        far_t.append(t0 + (a + i) / fs)
                    continue
            n_sat += 1
            if len(sat_t) < cfg.max_listed:
                sat_t.append(t0 + (a + i) / fs)
        ds = np.abs(np.diff(s))
        jj = np.flatnonzero(ds > jump_thr)
        n_jump += jj.size
        sat_jumps = jj[:max(cfg.max_listed - len(jump_t), 0)]
        jump_t += [t0 + (a + int(k) + 1) / fs for k in sat_jumps]
        for i, j in _runs(ds == 0, flat_min):
            n_flat += 1
            if len(flat_t) < cfg.max_listed:
                flat_t.append(t0 + (a + i) / fs)
    if n_sat:
        crit = (f"≥ {cfg.sat_min_run_ms:g} ms seguidos en el valor máximo o mínimo del canal"
                + (f" o con |x| ≥ {cfg.sat_range_frac:g}·{acq_range:g} {unit} (rango de adquisición)" if acq_range else ""))
        out.append(_finding("posible_saturacion", AVISO, f"{n_sat} tramos pegados a un extremo: posible saturación "
                            "del amplificador o del conversor.", crit, sat_t, n_sat, name))
    if n_far:
        out.append(_finding("meseta_en_extremo", AVISO,
                            f"{n_far} meseta(s) en el valor extremo del canal, lejos del rango de adquisición: no es "
                            "saturación del conversor; puede ser un artefacto de gran amplitud. Revise ese tramo.",
                            f"≥ {cfg.sat_min_run_ms:g} ms en el extremo, |x| < {cfg.sat_far_frac:g}·{acq_range:g} {unit}, "
                            "meseta más larga de lo que explica el redondeo", far_t, n_far, name))
    if n_round:
        out.append(_finding("meseta_por_redondeo", INFO,
                            f"{n_round} meseta(s) en el extremo del canal explicadas por el redondeo de los datos (paso "
                            f"{max(q_step, tol):.4g} {unit}): no se consideran saturación.",
                            "exceso esperado |a|·(w/2)² ≤ 3 pasos de cuantización, con a la curvatura a ambos lados "
                            "de la meseta y w su duración", (), n_round, name))
    if n_jump:
        out.append(_finding("discontinuidad", AVISO, f"{n_jump} saltos bruscos entre muestras consecutivas "
                            "(posible discontinuidad, artefacto o reinicio).",
                            f"|Δx| > {cfg.jump_k:g} × DE robusta de Δx ({jump_thr:.4g} {unit})", jump_t, n_jump, name))
    if n_flat:
        out.append(_finding("tramo_plano", AVISO, f"{n_flat} tramos sin ninguna variación durante más de "
                            f"{cfg.flat_min_s:g} s (posible desconexión o señal retenida).",
                            f"Δx = 0 durante ≥ {cfg.flat_min_s:g} s", flat_t, n_flat, name))
    mi = mains_interference(x, fs)
    if mi:
        out.append(_finding("interferencia_de_red", AVISO,
                            f"Interferencia de red a {mi['frecuencia_hz']:g} Hz, amplitud estimada {mi['amplitud']:.4g} {unit} "
                            f"({mi['amplitud'] / max(full, 1e-300) * 100:.1f} % del rango total). Puede afectar a picos y "
                            "áreas; valore un filtro notch y compare con el original.",
                            f"potencia en {mi['frecuencia_hz']:g} Hz ≥ 20 × la mediana de las frecuencias vecinas (Welch, 1 Hz)",
                            (), mi["amplitud"], name))
    # --- ruido de alta frecuencia y deriva (indicadores sobre la submuestra)
    if step == 1 and sf.size > 10:
        d2 = np.diff(sf, 2)
        noise = 1.4826 * float(np.median(np.abs(d2 - np.median(d2)))) / np.sqrt(6.0)
        floor = q_step / np.sqrt(12.0)
        at_floor = noise < floor
        noise = max(noise, floor)
        frac = noise / full
        lvl = AVISO if frac > cfg.noise_frac else INFO
        out.append(_finding("ruido_alta_frecuencia", lvl,
                            f"Ruido de alta frecuencia estimado: {noise:.4g} {unit} ({frac * 100:.2f} % del rango total)."
                            + (" Por debajo de la resolución de los datos: se informa el ruido de cuantización "
                               f"(paso {q_step:.4g} {unit}); la señal parece suavizada o redondeada." if at_floor else "")
                            + (" Revise la relación señal/ruido." if lvl == AVISO else ""),
                            f"DE robusta de la 2.ª diferencia / √6; aviso si > {cfg.noise_frac * 100:g} % del rango "
                            "total (máx − mín)", (), float(noise), name))
    seg = max(int(round(fs)), 1)
    if n >= 4 * seg:
        meds, tt = [], []
        for a in range(0, n - seg + 1, seg):
            s = np.asarray(x[a:a + seg], dtype=np.float64)
            s = s[np.isfinite(s)]
            if s.size:
                meds.append(float(np.median(s)))
                tt.append(t0 + (a + seg / 2) / fs)
        if len(meds) >= 4:
            slope = float(np.polyfit(np.asarray(tt) - tt[0], meds, 1)[0])
            total = abs(slope) * (n / fs)
            lvl = AVISO if total > cfg.drift_frac * full else INFO
            out.append(_finding("deriva_basal", lvl,
                                f"Deriva lineal de la mediana por segundo: {slope:.4g} {unit}/s "
                                f"({total:.4g} {unit} en todo el registro)."
                                + (" Considere corregir la línea basal." if lvl == AVISO else ""),
                                f"pendiente de la mediana de cada segundo; aviso si el cambio total supera "
                                f"{cfg.drift_frac * 100:g} % del rango total", (), slope, name))
    return out


def mains_interference(x, fs: float, ratio_min: float = 20.0, max_s: float = 20.0) -> dict | None:
    """Interferencia de red a 50 o 60 Hz.

    Densidad espectral (Welch, segmentos de 1 s → resolución 1 Hz) en los primeros max_s segundos. Para cada f0 se
    compara la potencia en f0 (±1 Hz) con la mediana de f0 ± 3 a 10 Hz. Si la mayor razón supera ratio_min, se
    estima la amplitud ajustando seno y coseno de f0 por mínimos cuadrados. Devuelve None si no hay interferencia
    clara o si el registro dura menos de 2 s o fs < 150 Hz.
    """
    from scipy import signal as sps
    n = int(min(np.asarray(x).shape[0], max_s * fs))
    if n < 2 * fs or fs < 150:
        return None
    v = np.asarray(x[:n], dtype=np.float64)
    v = v[np.isfinite(v)]
    if v.size < 2 * fs:
        return None
    v = v - np.median(v)
    f, p = sps.welch(v, fs=fs, nperseg=int(fs), noverlap=int(fs) // 2, detrend="constant")
    best = None
    for f0 in (50.0, 60.0):
        if f0 > fs / 2 - 10:
            continue
        peak = float(p[(f >= f0 - 1) & (f <= f0 + 1)].max())
        nb = p[((f >= f0 - 10) & (f <= f0 - 3)) | ((f >= f0 + 3) & (f <= f0 + 10))]
        ref = float(np.median(nb)) if nb.size else 0.0
        ratio = peak / ref if ref > 0 else np.inf
        # una señal periódica (ECG a 360 lpm = 6 Hz) tiene armónicos en f0 y también a su alrededor; la red es un
        # pico aislado: si hay otros máximos locales cercanos de ≥ 10 % del pico, es una serie armónica
        zone = np.flatnonzero((f >= f0 - 10) & (f <= f0 + 10) & (np.abs(f - f0) > 1.5))
        comb = [i for i in zone if 0 < i < p.size - 1 and p[i] >= p[i - 1] and p[i] >= p[i + 1] and p[i] >= 0.1 * peak]
        if comb:
            continue
        if ratio >= ratio_min and (best is None or ratio > best["razon"]):
            best = {"frecuencia_hz": f0, "razon": float(ratio)}
    if best is None:
        return None
    t = np.arange(v.size) / fs
    w = 2 * np.pi * best["frecuencia_hz"]
    A = np.column_stack([np.sin(w * t), np.cos(w * t)])
    coef, *_ = np.linalg.lstsq(A, v, rcond=None)
    best["amplitud"] = float(np.hypot(*coef))
    return best


def check_results(results: dict) -> list[dict]:
    """Medidas pendientes de revisión o no disponibles, eventos incompletos y señal/ruido baja."""
    out = []
    groups = []
    for key in ("evocados_por_senal", "ecg_por_registro"):
        for k, r in (results.get(key) or {}).items():
            groups.append((key, r.get("registro", k), r.get("senal", ""), r.get("filas", [])))
    for kind, reg, sig, rows in groups:
        pend = nd = incompl = low_snr = 0
        t_inc, t_low = [], []
        for row in rows:
            for k, v in row.items():
                if isinstance(v, dict) and "estado" in v:
                    pend += v["estado"] == "pendiente_revision"
                    nd += v["estado"] == "no_disponible"
            notes = " ".join(str(v.get("nota", "")) for v in row.values() if isinstance(v, dict))
            t = (row.get("t_evento_s") or row.get("t_R") or {}).get("valor")
            if "fuera del registro" in notes or "borde" in notes:
                incompl += 1
                if t is not None and len(t_inc) < 50:
                    t_inc.append(t)
            snr = (row.get("relacion_senal_ruido") or {}).get("valor")
            if snr is not None and snr < 5:
                low_snr += 1
                if t is not None and len(t_low) < 50:
                    t_low.append(t)
        label = f"{'Evocados' if kind.startswith('evocados') else 'ECG'} · {reg} · {sig}"
        if pend or nd:
            out.append(_finding("medidas_baja_confianza", AVISO if pend else INFO,
                                f"{label}: {pend} medidas pendientes de revisión y {nd} no disponibles.",
                                "estado de cada medida", (), {"pendientes": pend, "no_disponibles": nd}, label))
        if incompl:
            out.append(_finding("eventos_incompletos", AVISO, f"{label}: {incompl} eventos o latidos tocan el borde "
                                "del registro o su ventana sale de él.", "nota de la medida", t_inc, incompl, label))
        if low_snr:
            out.append(_finding("amplitud_insuficiente", AVISO, f"{label}: {low_snr} eventos con relación señal/ruido "
                                "< 5 (pico a pico / DE basal).", "relación señal/ruido < 5 (indicador, sin "
                                "umbral validado)", t_low, low_snr, label))
    return out
