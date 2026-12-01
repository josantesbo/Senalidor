"""Mediciones de regiones y de respuestas evocadas.

Convenciones de unidades en los resultados:
- tiempos, latencias y duraciones en ms;
- amplitudes en la unidad del canal;
- áreas en unidad·ms.

Las amplitudes de picos se expresan respecto a la línea basal elegida.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from .common import (AUTOMATICA, MANUAL, PENDIENTE, idx_range, measure, robust_sd,
                     runs_above, trapz, unavailable)


# ------------------------------------------------------------ regiones

def region_stats(x, fs: float, t0: float, t_start: float, t_end: float, unit: str = "",
                 baseline: float | None = None) -> dict:
    """Estadísticos de una región [t_start, t_end] (s, tiempo absoluto)."""
    x = np.asarray(x, dtype=np.float64)
    i0, i1 = idx_range(fs, t0, t_start, t_end, x.size)
    if i1 - i0 < 2:
        return {"error": "La región contiene menos de 2 muestras."}
    seg = x[i0:i1]
    ok = np.isfinite(seg)
    if not ok.all():
        note = f"{int((~ok).sum())} muestras NaN interpoladas linealmente antes de calcular."
        seg = np.interp(np.arange(seg.size), np.flatnonzero(ok), seg[ok]) if ok.any() else seg
    else:
        note = ""
    b = 0.0 if baseline is None else float(baseline)
    y = seg - b
    dt_ms = 1000.0 / fs
    imax, imin = int(np.argmax(seg)), int(np.argmin(seg))
    au = f"{unit}·ms" if unit else "ms"
    return {
        "inicio_s": measure(t0 + i0 / fs, "s"),
        "fin_s": measure(t0 + (i1 - 1) / fs, "s"),
        "duracion": measure((i1 - 1 - i0) * dt_ms, "ms"),
        "n_muestras": measure(i1 - i0, ""),
        "basal_restada": measure(b, unit, note="0 si no se indicó basal"),
        "media": measure(float(np.mean(seg)), unit, note=note),
        "de": measure(float(np.std(seg, ddof=1)), unit),
        "rms": measure(float(np.sqrt(np.mean(y ** 2))), unit, note="respecto a la basal"),
        "maximo": measure(float(seg[imax]), unit),
        "t_maximo": measure(t0 + (i0 + imax) / fs, "s"),
        "minimo": measure(float(seg[imin]), unit),
        "t_minimo": measure(t0 + (i0 + imin) / fs, "s"),
        "pico_a_pico": measure(float(seg[imax] - seg[imin]), unit),
        "area_neta": measure(trapz(y, dt_ms), au, note="integral con signo de (x − basal)"),
        "area_absoluta": measure(trapz(np.abs(y), dt_ms), au, note="integral de |x − basal|"),
        "area_positiva": measure(trapz(np.clip(y, 0, None), dt_ms), au),
        "area_negativa": measure(trapz(np.clip(y, None, 0), dt_ms), au),
    }


# ------------------------------------------------------------ detección de eventos

def detect_events(x, fs: float, t0: float, threshold: float, direction: str = "subida",
                  dead_time_s: float = 0.01, t_start: float | None = None,
                  t_end: float | None = None) -> np.ndarray:
    """Tiempos (s) de cruce de umbral. direction: subida | bajada | ambas (|x|).

    Tras cada detección se ignoran nuevos cruces durante dead_time_s.
    El tiempo devuelto es el de la primera muestra que cumple el criterio.
    """
    x = np.asarray(x, dtype=np.float64)
    n = x.size
    i0, i1 = 0, n
    if t_start is not None or t_end is not None:
        i0, i1 = idx_range(fs, t0, t_start if t_start is not None else t0,
                           t_end if t_end is not None else t0 + n / fs, n)
    seg = x[i0:i1]
    if direction == "subida":
        above = seg >= threshold
    elif direction == "bajada":
        above = seg <= threshold
    elif direction == "ambas":
        above = np.abs(seg) >= abs(threshold)
    else:
        raise ValueError(f"Dirección desconocida: {direction}")
    above = np.nan_to_num(above, nan=False).astype(bool)
    # solo cruces: si la señal ya empieza por encima del umbral, ese inicio no es un evento
    cross = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    dead = max(int(round(dead_time_s * fs)), 1)
    keep = []
    last = -10 ** 12
    for c in cross:
        if c - last >= dead:
            keep.append(c)
            last = c
    return t0 + (np.asarray(keep, dtype=np.int64) + i0) / fs


def auto_threshold(x, k: float = 5.0, polarity: str = "positiva") -> float:
    """Umbral robusto = mediana ± k·DE robusta (MAD·1.4826)."""
    x = np.asarray(x, dtype=np.float64)
    med = float(np.nanmedian(x))
    sd = robust_sd(x)
    return med + k * sd if polarity == "positiva" else med - k * sd


# ------------------------------------------------------------ respuesta evocada

@dataclass
class EvokedConfig:
    win_start_ms: float = 1.0       # inicio de la ventana de respuesta, relativo al evento
    win_end_ms: float = 20.0        # fin de la ventana de respuesta
    baseline_mode: str = "pre_evento"  # pre_evento | region | ninguna
    base_start_ms: float = -10.0    # relativo al evento (pre_evento)
    base_end_ms: float = -1.0
    base_region: tuple | None = None  # (t_inicio_s, t_fin_s) absolutos (region)
    duration_method: str = "umbral_de"  # umbral_de | porcentaje_pico | ventana
    k_sd: float = 3.0
    pct_peak: float = 10.0
    min_run_ms: float = 0.5
    noise_k: float = 5.0            # picos < noise_k·DE basal se marcan pendientes
    # (con 3·DE, el máximo del ruido en ~100 muestras lo supera ~15 % de las veces)
    slope_window: int = 3           # puntos de la pendiente por mínimos cuadrados (LabChart: 3 por defecto)

    def to_dict(self):
        return asdict(self)


def measure_response(x, fs: float, t0: float, t_event: float, cfg: EvokedConfig, unit: str = "",
                     overrides: dict | None = None) -> dict:
    """Mide una respuesta evocada alrededor de t_event (s).

    overrides (tiempos absolutos en s) permite corrección manual:
    t_pos, t_neg, t_onset, t_offset.
    """
    x = np.asarray(x, dtype=np.float64)
    n = x.size
    ov = overrides or {}
    au = f"{unit}·ms" if unit else "ms"
    res: dict = {"t_evento_s": measure(t_event, "s")}
    # --- basal
    sd = float("nan")
    if cfg.baseline_mode == "pre_evento":
        b0, b1 = idx_range(fs, t0, t_event + cfg.base_start_ms / 1000, t_event + cfg.base_end_ms / 1000, n)
    elif cfg.baseline_mode == "region" and cfg.base_region:
        b0, b1 = idx_range(fs, t0, cfg.base_region[0], cfg.base_region[1], n)
    else:
        b0 = b1 = 0
    if cfg.baseline_mode == "ninguna":
        base = 0.0
        res["basal"] = measure(0.0, unit, note="sin corrección de basal")
    elif b1 - b0 >= 2 and np.isfinite(x[b0:b1]).sum() >= 2:
        base = float(np.nanmean(x[b0:b1]))
        sd = float(np.nanstd(x[b0:b1], ddof=1))
        res["basal"] = measure(base, unit)
        res["de_basal"] = measure(sd, unit)
    else:
        for k in ("basal", "pico_positivo", "pico_negativo", "pico_a_pico", "latencia_pico_positivo",
                  "latencia_pico_negativo", "duracion_entre_picos", "inicio_respuesta", "fin_respuesta",
                  "duracion_respuesta", "area_neta", "area_absoluta"):
            res[k] = unavailable(unit, "ventana basal vacía o fuera del registro")
        return res
    # --- ventana de respuesta
    w0, w1 = idx_range(fs, t0, t_event + cfg.win_start_ms / 1000, t_event + cfg.win_end_ms / 1000, n)
    if w1 - w0 < 3:
        for k in ("pico_positivo", "pico_negativo", "pico_a_pico", "duracion_respuesta", "area_neta"):
            res[k] = unavailable(unit, "ventana de respuesta vacía o fuera del registro")
        return res
    seg = x[w0:w1]
    if not np.isfinite(seg).all():
        for k in ("pico_positivo", "pico_negativo", "pico_a_pico", "duracion_respuesta", "area_neta"):
            res[k] = unavailable(unit, "la ventana contiene valores NaN")
        return res
    y = seg - base
    to_ms = lambda i: ((w0 + i) / fs + t0 - t_event) * 1000.0  # noqa: E731

    def local_index(t_abs):
        i = int(round((t_abs - t0) * fs)) - w0
        return min(max(i, 0), y.size - 1)

    ip = local_index(ov["t_pos"]) if "t_pos" in ov else int(np.argmax(y))
    ineg = local_index(ov["t_neg"]) if "t_neg" in ov else int(np.argmin(y))
    st_p = MANUAL if "t_pos" in ov else AUTOMATICA
    st_n = MANUAL if "t_neg" in ov else AUTOMATICA
    noise = cfg.noise_k * sd if np.isfinite(sd) else 0.0
    note_p = note_n = ""
    if y[ip] <= 0:
        res["pico_positivo"] = unavailable(unit, "no hay deflexión positiva respecto a la basal")
        has_p = False
    else:
        if st_p == AUTOMATICA and y[ip] < noise:
            st_p, note_p = PENDIENTE, f"pico < {cfg.noise_k:g}·DE basal (posible ruido)"
        res["pico_positivo"] = measure(y[ip], unit, st_p, note_p)
        has_p = True
    if y[ineg] >= 0:
        res["pico_negativo"] = unavailable(unit, "no hay deflexión negativa respecto a la basal")
        has_n = False
    else:
        if st_n == AUTOMATICA and -y[ineg] < noise:
            st_n, note_n = PENDIENTE, f"pico < {cfg.noise_k:g}·DE basal (posible ruido)"
        res["pico_negativo"] = measure(y[ineg], unit, st_n, note_n)
        has_n = True
    if has_p:
        res["latencia_pico_positivo"] = measure(to_ms(ip), "ms", st_p)
        res["t_pico_positivo_s"] = measure(t0 + (w0 + ip) / fs, "s", st_p)
    if has_n:
        res["latencia_pico_negativo"] = measure(to_ms(ineg), "ms", st_n)
        res["t_pico_negativo_s"] = measure(t0 + (w0 + ineg) / fs, "s", st_n)
    worst = lambda *s: MANUAL if MANUAL in s and PENDIENTE not in s else (PENDIENTE if PENDIENTE in s else AUTOMATICA)  # noqa: E731
    if has_p and has_n:
        res["pico_a_pico"] = measure(y[ip] - y[ineg], unit, worst(st_p, st_n))
        if np.isfinite(sd) and sd > 0:
            res["relacion_senal_ruido"] = measure((y[ip] - y[ineg]) / sd, "", AUTOMATICA,
                                                  "pico a pico / DE de la basal (indicador de calidad)")
        res["duracion_entre_picos"] = measure(abs(ineg - ip) * 1000.0 / fs, "ms", worst(st_p, st_n),
                                              "positivo primero" if ip < ineg else "negativo primero")
    else:
        res["pico_a_pico"] = unavailable(unit, "falta pico positivo o negativo")
        res["duracion_entre_picos"] = unavailable("ms", "falta pico positivo o negativo")
    # --- duración de respuesta
    min_run = max(int(round(cfg.min_run_ms * fs / 1000.0)), 1)
    a = b = None
    st_d = AUTOMATICA
    crit = ""
    if cfg.duration_method == "ventana":
        a, b = 0, y.size - 1
        crit = "ventana completa"
    else:
        if cfg.duration_method == "umbral_de":
            if not np.isfinite(sd) or sd == 0:
                thr = None
            else:
                thr = cfg.k_sd * sd
            crit = f"|x−basal| > {cfg.k_sd:g}·DE basal durante ≥ {cfg.min_run_ms:g} ms"
        else:
            thr = cfg.pct_peak / 100.0 * float(np.max(np.abs(y)))
            crit = f"|x−basal| > {cfg.pct_peak:g} % del pico absoluto durante ≥ {cfg.min_run_ms:g} ms"
        if thr is not None and thr > 0:
            runs = runs_above(np.abs(y) > thr, min_run)
            if runs:
                a, b = runs[0][0], runs[-1][1]
    if "t_onset" in ov:
        a, st_d = local_index(ov["t_onset"]), MANUAL
    if "t_offset" in ov:
        b, st_d = local_index(ov["t_offset"]), MANUAL
    if a is None or b is None or b < a:
        res["inicio_respuesta"] = unavailable("ms", f"no se cumple el criterio ({crit})")
        res["fin_respuesta"] = unavailable("ms", f"no se cumple el criterio ({crit})")
        res["duracion_respuesta"] = unavailable("ms", f"no se cumple el criterio ({crit})")
        a2, b2 = 0, y.size - 1
        area_note = "área sobre la ventana completa (sin duración definida)"
    else:
        if a == 0 and cfg.duration_method != "ventana":
            st_d, crit = PENDIENTE, crit + "; la respuesta ya supera el umbral al inicio de la ventana"
        if b == y.size - 1 and cfg.duration_method != "ventana":
            st_d, crit = PENDIENTE, crit + "; la respuesta continúa al final de la ventana"
        res["inicio_respuesta"] = measure(to_ms(a), "ms", st_d, crit)
        res["fin_respuesta"] = measure(to_ms(b), "ms", st_d, crit)
        res["duracion_respuesta"] = measure((b - a) * 1000.0 / fs, "ms", st_d, crit)
        res["t_inicio_respuesta_s"] = measure(t0 + (w0 + a) / fs, "s", st_d)
        res["t_fin_respuesta_s"] = measure(t0 + (w0 + b) / fs, "s", st_d)
        a2, b2 = a, b
        area_note = "área entre inicio y fin de respuesta"
    seg_y = y[a2:b2 + 1]
    dt_ms = 1000.0 / fs
    res["area_neta"] = measure(trapz(seg_y, dt_ms), au, AUTOMATICA, area_note)
    res["area_absoluta"] = measure(trapz(np.abs(seg_y), dt_ms), au, AUTOMATICA, area_note)
    res["area_positiva"] = measure(trapz(np.clip(seg_y, 0, None), dt_ms), au, AUTOMATICA,
                                   area_note + "; solo x − basal > 0")
    res["area_negativa"] = measure(trapz(np.clip(seg_y, None, 0), dt_ms), au, AUTOMATICA,
                                   area_note + "; solo x − basal < 0")
    # --- duración de cada fase: tramo contiguo alrededor del pico en el que la señal (con signo)
    # supera el umbral del criterio de duración. Con «ventana» no hay umbral y no se calcula.
    thr_phase = None
    if cfg.duration_method == "umbral_de" and np.isfinite(sd) and sd > 0:
        thr_phase = cfg.k_sd * sd
    elif cfg.duration_method == "porcentaje_pico":
        thr_phase = cfg.pct_peak / 100.0 * float(np.max(np.abs(y)))
    for name, has, ipk, sgn, st in (("duracion_fase_positiva", has_p, ip, 1.0, st_p),
                                    ("duracion_fase_negativa", has_n, ineg, -1.0, st_n)):
        if not has:
            res[name] = unavailable("ms", "no hay pico de esa polaridad")
        elif thr_phase is None or thr_phase <= 0:
            res[name] = unavailable("ms", "requiere un criterio de duración con umbral (DE basal o % del pico)")
        elif sgn * y[ipk] <= thr_phase:
            res[name] = unavailable("ms", "el pico no supera el umbral del criterio de duración")
        else:
            above = sgn * y > thr_phase
            i_a = ipk
            while i_a > 0 and above[i_a - 1]:
                i_a -= 1
            i_b = ipk
            while i_b < y.size - 1 and above[i_b + 1]:
                i_b += 1
            st_f = PENDIENTE if (i_a == 0 or i_b == y.size - 1) else st
            note = (f"tramo contiguo con {'x − basal' if sgn > 0 else '−(x − basal)'} > {thr_phase:.4g} {unit} "
                    "alrededor del pico" + ("; toca el borde de la ventana" if st_f == PENDIENTE else ""))
            res[name] = measure((i_b - i_a) * dt_ms, "ms", st_f, note)
    res.update(_window_extras(x, fs, t0, t_event, w0, w1, cfg, unit))
    return res


def _window_extras(x, fs, t0, t_event, w0, w1, cfg, unit) -> dict:
    """Medidas sobre la ventana de respuesta completa, sin restar basal, con las definiciones
    de LabChart 7 (Data Pad e integral «suma de puntos × intervalo»; pendiente por mínimos
    cuadrados). Unidades de LabChart: unidad/s y unidad·s."""
    out = {}
    seg = x[w0:w1]
    us, uss = (f"{unit}/s" if unit else "1/s"), (f"{unit}·s" if unit else "s")
    w = int(cfg.slope_window)
    h = w // 2
    a0, a1 = w0 - h, w1 + h
    note_v = f"pendiente por mínimos cuadrados, ventana {w} puntos"
    if a0 < 0 or a1 > x.size or not np.isfinite(x[a0:a1]).all():
        out["velocidad_despolarizacion"] = unavailable(us, "la ventana de la pendiente sale del registro o tiene NaN")
        out["velocidad_repolarizacion"] = unavailable(us, "la ventana de la pendiente sale del registro o tiene NaN")
    else:
        from ..dsp.transforms import lsq_slope
        d = lsq_slope(x[a0:a1], fs, w)[h:h + seg.size]
        imax, imin = int(np.argmax(d)), int(np.argmin(d))
        out["velocidad_despolarizacion"] = measure(d[imax], us, AUTOMATICA, "máximo de la " + note_v)
        out["t_velocidad_despolarizacion_s"] = measure(t0 + (w0 + imax) / fs, "s")
        out["velocidad_repolarizacion"] = measure(d[imin], us, AUTOMATICA, "mínimo de la " + note_v)
        out["t_velocidad_repolarizacion_s"] = measure(t0 + (w0 + imin) / fs, "s")
    dt = 1.0 / fs
    out["amplitud_max_menos_inicio"] = measure(float(np.max(seg) - seg[0]), unit, AUTOMATICA,
                                               "máximo de la ventana menos su primer valor")
    lin = np.linspace(seg[0], seg[-1], seg.size)
    out["integral_ventana"] = measure(float(np.sum(seg) * dt), uss, AUTOMATICA,
                                      "Σ puntos × intervalo en la ventana (Integral del Data Pad)")
    out["integral_rel_minimo"] = measure(float(np.sum(seg - np.min(seg)) * dt), uss, AUTOMATICA,
                                         "Integral relative to Minimum del Data Pad")
    out["integral_rel_inicio"] = measure(float(np.sum(seg - seg[0]) * dt), uss, AUTOMATICA,
                                         "Integral relative to Start del Data Pad")
    out["integral_rel_linea"] = measure(float(np.sum(seg - lin) * dt), uss, AUTOMATICA,
                                        "Integral relative to Baseline del Data Pad (recta entre extremos)")
    return out


_SPLIT_KEYS = ("area", "integral", "duracion", "inicio_respuesta", "fin_respuesta")


def overlap_notes(event_times, cfg: EvokedConfig) -> list[str]:
    """M01 (E2): por evento, motivo de solapamiento con otro evento, o «»: la ventana de respuesta contiene el evento
    siguiente, o (basal previa al evento) la respuesta del evento anterior llega a la basal."""
    t = [float(v) for v in event_times]
    order = sorted(range(len(t)), key=lambda i: t[i])
    notes = [""] * len(t)
    w_end, b_start = cfg.win_end_ms / 1000.0, cfg.base_start_ms / 1000.0
    for pos, i in enumerate(order):
        why = []
        if pos + 1 < len(order):
            j = order[pos + 1]
            if t[j] - t[i] <= w_end:
                why.append(f"la ventana de respuesta incluye el evento siguiente (a {(t[j] - t[i]) * 1000:.1f} ms)")
        if pos > 0 and cfg.baseline_mode == "pre_evento":
            j = order[pos - 1]
            if t[j] + w_end > t[i] + b_start:
                why.append(f"la basal incluye la respuesta del evento anterior (a {(t[i] - t[j]) * 1000:.1f} ms)")
        notes[i] = "; ".join(why)
    return notes


def mark_overlaps(rows: list[dict], event_times, cfg: EvokedConfig) -> int:
    """M01 (E2): no se inventan límites en respuestas superpuestas. En un evento solapado, inicio, fin, duraciones,
    áreas e integrales pasan a no disponibles con el motivo, y el resto de medidas a pendientes de revisión.
    Cambia `rows` en el sitio (alineadas con event_times) y devuelve cuántos eventos se marcaron.

    M02 (A1): una corrección manual nunca se borra: los valores corregidos a mano (inicio, fin, duración) se conservan
    con el motivo añadido a la nota.
    M03 (decisión del investigador): las áreas e integrales de una respuesta superpuesta quedan no disponibles también
    con límites manuales, porque el tramo puede contener parte de la otra respuesta y no se pueden atribuir a una sola.
    """
    n = 0
    for row, why in zip(rows, overlap_notes(event_times, cfg)):
        if not why:
            continue
        n += 1
        note = "respuesta superpuesta: " + why
        row["solapamiento"] = {"valor": None, "unidad": "", "estado": PENDIENTE, "nota": note}

        def add_note(v, extra):
            return (v.get("nota", "") + "; " if v.get("nota") else "") + extra
        for k, v in list(row.items()):
            if k in ("t_evento_s", "n_evento", "solapamiento") or not isinstance(v, dict) or "estado" not in v:
                continue
            if v.get("estado") == MANUAL:
                row[k] = {**v, "nota": add_note(v, note + " (valor corregido por el usuario; se conserva)")}
            elif any(s in k for s in _SPLIT_KEYS):
                row[k] = unavailable(v.get("unidad", ""), note + ": límites y áreas no separables (no atribuibles a "
                                     "una sola respuesta)")
            elif v.get("valor") is not None:
                row[k] = {**v, "estado": PENDIENTE, "nota": add_note(v, note)}
    return n



def analyze_events(x, fs: float, t0: float, event_times, cfg: EvokedConfig, unit: str = "",
                   overrides: dict | None = None) -> list[dict]:
    """Mide todos los eventos. overrides: {indice_evento: {...}}. Las respuestas superpuestas se marcan (M01)."""
    out = []
    for k, te in enumerate(event_times):
        r = measure_response(x, fs, t0, float(te), cfg, unit, (overrides or {}).get(k))
        r["n_evento"] = measure(k + 1, "")
        out.append(r)
    mark_overlaps(out, event_times, cfg)
    return out


def epochs(x, fs: float, t0: float, event_times, pre_ms: float = 10.0, post_ms: float = 30.0,
           reject_abs: float | None = None) -> dict:
    """Segmentos alineados a cada evento (por muestra más cercana).

    Devuelve {'t_ms': eje relativo, 'matriz': (n, m), 'incluidos': índices de eventos usados,
    'excluidos': eventos fuera del registro o con NaN, 'rechazados': eventos con algún
    |x − media de la época pre-evento| > reject_abs, 'media', 'de'}.
    Desfase de alineación ≤ 0,5 muestra (no se interpola).
    """
    x = np.asarray(x, dtype=np.float64)
    n_pre = int(round(pre_ms * fs / 1000.0))
    n_post = int(round(post_ms * fs / 1000.0))
    rel = np.arange(-n_pre, n_post + 1)
    rows, inc, exc, rej = [], [], [], []
    for k, te in enumerate(event_times):
        i = int(round((te - t0) * fs))
        a, b = i - n_pre, i + n_post + 1
        if a < 0 or b > x.size or not np.isfinite(x[a:b]).all():
            exc.append(k)
            continue
        seg = x[a:b]
        if reject_abs is not None and reject_abs > 0:
            ref = float(np.mean(seg[:n_pre])) if n_pre > 0 else float(seg[0])
            if np.max(np.abs(seg - ref)) > reject_abs:
                rej.append(k)
                continue
        rows.append(seg)
        inc.append(k)
    mat = np.vstack(rows) if rows else np.empty((0, rel.size))
    mean = mat.mean(axis=0) if rows else np.full(rel.size, np.nan)
    sd = mat.std(axis=0, ddof=1) if len(rows) > 1 else np.full(rel.size, np.nan)
    return {"t_ms": rel * 1000.0 / fs, "matriz": mat, "incluidos": inc, "excluidos": exc, "rechazados": rej,
            "media": mean, "de": sd}


def summarize(results: list[dict], keys=("pico_a_pico", "pico_positivo", "pico_negativo",
                                         "duracion_entre_picos", "duracion_respuesta", "area_neta")) -> dict:
    """Media, DE y n de cada medida, excluyendo no_disponible."""
    summ = {}
    for k in keys:
        vals = [r[k]["valor"] for r in results if k in r and r[k]["valor"] is not None]
        unit = next((r[k]["unidad"] for r in results if k in r), "")
        n_na = sum(1 for r in results if k in r and r[k]["valor"] is None)
        if vals:
            summ[k] = {"media": float(np.mean(vals)), "de": float(np.std(vals, ddof=1)) if len(vals) > 1 else None,
                       "n": len(vals), "n_no_disponible": n_na, "unidad": unit}
        else:
            summ[k] = {"media": None, "de": None, "n": 0, "n_no_disponible": n_na, "unidad": unit}
    return summ
