"""Resúmenes de series de medidas: curva entrada-salida por intensidad de estímulo y curso temporal por periodos.

Curva entrada-salida: media de una medida por nivel de estímulo y ajuste de Boltzmann
    y = abajo + (arriba − abajo) / (1 + exp((I50 − x) / k)).
El ajuste se acepta solo si converge, explica la curva de medias (R² ≥ 0,9) e I50 cae dentro del intervalo de
intensidades probado; si no, sus parámetros quedan «no_disponible» con el motivo. Es un modelo descriptivo: con
pocas intensidades o sin meseta, I50 y k están mal determinados aunque el ajuste converja.

Periodos: los comentarios del registro (p. ej. «fármaco», «lavado») dividen el tiempo en periodos; cada medida se
resume por periodo y se expresa como porcentaje del periodo de referencia (el primero). Descriptivo: sin valores
p, porque los eventos o latidos de un mismo animal no son independientes.
"""
from __future__ import annotations

import numpy as np

from .common import AUTOMATICA, NO_DISPONIBLE, measure, unavailable

MIN_LEVELS_FIT = 4
MIN_R2 = 0.9
MIN_N_REF = 3


def boltzmann(x, bottom, top, x50, k):
    return bottom + (top - bottom) / (1.0 + np.exp(np.clip((x50 - x) / k, -500, 500)))


def _level_stats(levels, values, snr=None, noise_limit=None):
    lv = np.asarray(levels, dtype=np.float64)
    vv = np.asarray(values, dtype=np.float64)
    ss = None if snr is None else np.asarray(snr, dtype=np.float64)
    ok = np.isfinite(lv) & np.isfinite(vv)
    out = []
    for L in np.unique(lv[ok]):
        sel = ok & (lv == L)
        v = vv[sel]
        row = {"nivel": float(L), "n": int(v.size), "media": float(np.mean(v)),
               "de": float(np.std(v, ddof=1)) if v.size > 1 else None,
               "ee": float(np.std(v, ddof=1) / np.sqrt(v.size)) if v.size > 1 else None}
        if ss is not None:
            s = ss[sel]
            s = s[np.isfinite(s)]
            row["sr_mediana"] = float(np.median(s)) if s.size else None
            if noise_limit is None:
                row["responde"] = bool(s.size and np.median(s) >= 5.0)
        if noise_limit is not None:
            row["responde"] = bool(np.median(v) > noise_limit)
        out.append(row)
    return out


def input_output_curve(levels, values, unit_level: str, unit_value: str, snr=None, noise=None) -> dict:
    """Curva entrada-salida. levels: intensidad de cada evento; values: medida de cada evento (p. ej. pico a pico);
    snr: relación señal/ruido de cada evento (opcional). noise: la misma medida en un tramo de igual duración antes de
    cada estímulo (solo ruido). Con noise, una intensidad «responde» si la mediana de su medida supera el percentil 95
    de noise y el umbral es la menor que responde; sin noise se usa S/R mediana ≥ 5, que en tramos largos o con fs alta
    puede alcanzarlo el ruido solo (el pico a pico del ruido crece con el número de muestras)."""
    nz = None if noise is None else np.asarray(noise, dtype=np.float64)
    nz = nz[np.isfinite(nz)] if nz is not None else None
    limit = float(np.percentile(nz, 95)) if nz is not None and nz.size >= 10 else None
    rows = _level_stats(levels, values, snr, limit)
    out = {"niveles": rows, "unidad_nivel": unit_level, "unidad_medida": unit_value, "modelo": "Boltzmann"}
    resp = [r for r in rows if r.get("responde")]
    if limit is not None:
        out["ruido_p95"] = measure(limit, unit_value, AUTOMATICA, f"percentil 95 de la medida antes de {nz.size} "
                                   "estímulos, en un tramo de la misma duración que la ventana")
        crit = "mediana de la medida por encima del percentil 95 de la basal"
        out["umbral"] = (measure(resp[0]["nivel"], unit_level, AUTOMATICA, f"menor intensidad con {crit}")
                         if resp else unavailable(unit_level, f"ninguna intensidad tiene {crit}"))
    elif snr is not None:
        out["umbral"] = (measure(resp[0]["nivel"], unit_level, AUTOMATICA,
                                 "menor intensidad con señal/ruido mediana ≥ 5 en sus eventos (sin basal medida)")
                         if resp else unavailable(unit_level, "ninguna intensidad da señal/ruido mediana ≥ 5"))
    names = ("abajo", "arriba", "I50", "k")
    units = (unit_value, unit_value, unit_level, unit_level)

    def fail(note):
        out["ajuste"] = {n: unavailable(u, note) for n, u in zip(names, units)}
        out["ajuste"]["R2"] = unavailable("", note)
        return out

    if len(rows) < MIN_LEVELS_FIT:
        return fail(f"hacen falta al menos {MIN_LEVELS_FIT} intensidades distintas (hay {len(rows)})")
    x = np.array([r["nivel"] for r in rows])
    y = np.array([r["media"] for r in rows])
    if np.ptp(y) == 0:
        return fail("la medida no cambia con la intensidad")
    from scipy.optimize import curve_fit
    lv = np.asarray(levels, dtype=np.float64)
    vv = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(lv) & np.isfinite(vv)
    rising = np.corrcoef(x, y)[0, 1] >= 0
    lo, hi = (y.min(), y.max()) if rising else (y.max(), y.min())
    half = 0.5 * (lo + hi)
    x50_0 = float(np.interp(half, y if rising else y[::-1], x if rising else x[::-1]))
    k0 = max(np.ptp(x) / 8.0, 1e-12)
    span = np.ptp(x)
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # covarianza no estimable: se trata abajo como parámetros no determinados
            p, cov = curve_fit(boltzmann, lv[ok], vv[ok], p0=[lo, hi, x50_0, k0],
                               bounds=([-np.inf, -np.inf, x.min() - span, 1e-6 * span],
                                       [np.inf, np.inf, x.max() + span, 10 * span]), maxfev=20000)
    except Exception as exc:  # noqa: BLE001 - el motivo va al informe
        return fail(f"el ajuste no convergió ({type(exc).__name__})")
    with np.errstate(invalid="ignore"):
        ee = np.sqrt(np.diag(cov)) if cov is not None and np.ndim(cov) == 2 else np.full(4, np.inf)
    pred = boltzmann(x, *p)
    r2 = 1.0 - float(np.sum((y - pred) ** 2)) / float(np.sum((y - y.mean()) ** 2))
    note = "ajuste por mínimos cuadrados sobre todos los eventos; R² sobre las medias por intensidad"
    reason = None
    if r2 < MIN_R2:
        reason = f"R² = {r2:.2f} < {MIN_R2:g}: el modelo no describe la curva"
    elif not (x.min() <= p[2] <= x.max()):
        reason = "I50 fuera del intervalo de intensidades probado (la curva no muestra las dos mesetas)"
    elif not np.all(np.isfinite(ee)) or p[3] <= 1.01e-6 * span or ee[2] > 0.5 * span:
        reason = ("los datos no determinan I50 ni k (p. ej. la respuesta salta entre dos intensidades consecutivas y "
                  "cualquier I50 entre ellas ajusta igual): hacen falta intensidades intermedias")
    if reason:
        fail(reason)
        out["ajuste"]["R2"] = measure(r2, "", NO_DISPONIBLE if not np.isfinite(r2) else AUTOMATICA, note)
        return out
    out["ajuste"] = {n: {**measure(v, u, AUTOMATICA, note + f"; error estándar del ajuste {e:.3g} {u}".rstrip()),
                         "ee": float(e)} for n, v, u, e in zip(names, p, units, ee)}
    out["ajuste"]["R2"] = measure(r2, "", AUTOMATICA, note)
    # amplitud máxima de la curva de medias (sin modelo)
    out["maximo_observado"] = measure(float(np.max(y) if rising else np.min(y)), unit_value, AUTOMATICA,
                                      "media de la intensidad con mayor respuesta")
    out["curva_ajustada"] = {"x": np.linspace(x.min(), x.max(), 50).tolist(),
                             "y": boltzmann(np.linspace(x.min(), x.max(), 50), *p).tolist()}
    return out


def periods_from_comments(comments, t_start: float, t_end: float, min_gap_s: float = 0.0) -> list[dict]:
    """Periodos delimitados por comentarios [(t, texto)]. El primero va del inicio al primer comentario («antes de
    …»); cada comentario abre un periodo que llega hasta el siguiente o hasta el final."""
    cs = sorted((float(t), str(txt or "").strip() or "comentario") for t, txt in comments if t_start <= t <= t_end)
    merged = []
    for t, txt in cs:
        if merged and t - merged[-1][0] <= min_gap_s:
            merged[-1] = (merged[-1][0], merged[-1][1] + " / " + txt)
        else:
            merged.append((t, txt))
    out = []
    if not merged or merged[0][0] > t_start:
        first = merged[0][1] if merged else ""
        out.append({"etiqueta": f"antes de «{first}»" if first else "registro completo", "inicio_s": t_start,
                    "fin_s": merged[0][0] if merged else t_end})
    for i, (t, txt) in enumerate(merged):
        out.append({"etiqueta": txt, "inicio_s": t, "fin_s": merged[i + 1][0] if i + 1 < len(merged) else t_end})
    return [p for p in out if p["fin_s"] > p["inicio_s"]]


def period_summary(times, metrics: dict, periods: list[dict], tail_s: float | None = None) -> list[dict]:
    """Resumen por periodo. metrics: {nombre: (valores, unidad)} alineados con times. tail_s: si se indica, solo los
    últimos tail_s segundos de cada periodo (estado estable). El porcentaje es respecto a la media del primer
    periodo y solo se da si ese periodo tiene al menos MIN_N_REF valores y una media distinta de cero."""
    t = np.asarray(times, dtype=np.float64)
    out = []
    ref = {}
    for k, p in enumerate(periods):
        a, b = p["inicio_s"], p["fin_s"]
        if tail_s:
            a = max(a, b - tail_s)
        sel = (t >= a) & (t < b) if k + 1 < len(periods) else (t >= a) & (t <= b)
        row = {"periodo": p["etiqueta"], "inicio_s": p["inicio_s"], "fin_s": p["fin_s"], "desde_s": a, "medidas": {}}
        for name, (vals, unit) in metrics.items():
            v = np.asarray(vals, dtype=np.float64)[sel]
            v = v[np.isfinite(v)]
            m = {"n": int(v.size), "unidad": unit,
                 "media": float(np.mean(v)) if v.size else None,
                 "de": float(np.std(v, ddof=1)) if v.size > 1 else None,
                 "mediana": float(np.median(v)) if v.size else None}
            if k == 0:
                ref[name] = m
            r = ref.get(name)
            if k > 0 and r and r["n"] >= MIN_N_REF and r["media"] and m["media"] is not None:
                m["pct_referencia"] = 100.0 * m["media"] / r["media"]
                m["cambio"] = m["media"] - r["media"]
            elif k > 0:
                m["pct_referencia"] = None
                m["nota"] = (f"sin porcentaje: el periodo de referencia tiene {r['n'] if r else 0} valor(es) "
                             f"(mínimo {MIN_N_REF}) o media cero")
            row["medidas"][name] = m
        out.append(row)
    return out


def detect_trains(times, gap_ratio: float = 3.0, min_trains: int = 3, max_cv: float = 0.1) -> dict | None:
    """Trenes de estímulos (un par es un tren de 2) a partir de los tiempos de los eventos.

    Criterio: los intervalos entre eventos forman dos grupos, cortos (dentro del tren) y largos (entre trenes), con el
    corto mayor ≤ largo menor / gap_ratio; los cortos son regulares (CV ≤ max_cv); hay al menos min_trains trenes con
    el mismo número de pulsos (el más frecuente, ≥ 2). Los trenes con otro número de pulsos se dejan fuera y se
    cuentan. None si no hay trenes.
    """
    t = np.sort(np.asarray([x for x in times if x is not None and np.isfinite(x)], dtype=np.float64))
    if t.size < 2 * min_trains:
        return None
    d = np.diff(t)
    order = np.sort(d)
    jumps = order[1:] / np.maximum(order[:-1], 1e-12)
    k = int(np.argmax(jumps))
    if jumps[k] < gap_ratio:
        return None  # intervalos de un solo tipo: estimulación regular, sin trenes
    short_max = order[k]
    short = d[d <= short_max]
    if short.size < min_trains or np.std(short) / np.mean(short) > max_cv:
        return None
    trains, cur = [], [0]
    for i, di in enumerate(d):
        if di <= short_max:
            cur.append(i + 1)
        else:
            trains.append(cur)
            cur = [i + 1]
    trains.append(cur)
    sizes = [len(x) for x in trains]
    multi = [s for s in sizes if s >= 2]
    if not multi:
        return None
    n_pulses = max(set(multi), key=multi.count)
    keep = [x for x in trains if len(x) == n_pulses]
    if len(keep) < min_trains:
        return None
    isi = float(np.median(short))
    return {"indices": keep, "pulsos_por_tren": n_pulses, "n_trenes": len(keep),
            "trenes_descartados": len(trains) - len(keep), "intervalo_ms": 1000.0 * isi,
            "frecuencia_hz": 1.0 / isi if isi > 0 else None}


def train_summary(values, trains: dict, unit: str) -> dict:
    """Respuesta por posición en el tren, normalizada al primer pulso de cada tren (P_k / P_1), y su media.

    values alineados con los tiempos usados en detect_trains (en el mismo orden ordenado por tiempo)."""
    v = np.asarray(values, dtype=np.float64)
    n = trains["pulsos_por_tren"]
    mat = np.array([[v[i] for i in idx] for idx in trains["indices"]], dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = mat / mat[:, :1]
    ratio[~np.isfinite(ratio)] = np.nan
    pos = []
    for j in range(n):
        col, rc = mat[:, j], ratio[:, j]
        col, rc = col[np.isfinite(col)], rc[np.isfinite(rc)]
        pos.append({"posicion": j + 1, "n": int(col.size), "media": float(np.mean(col)) if col.size else None,
                    "de": float(np.std(col, ddof=1)) if col.size > 1 else None, "unidad": unit,
                    "relacion_con_p1": float(np.mean(rc)) if rc.size else None,
                    "relacion_de": float(np.std(rc, ddof=1)) if rc.size > 1 else None})
    out = {**{k: trains[k] for k in ("pulsos_por_tren", "n_trenes", "trenes_descartados", "intervalo_ms",
                                     "frecuencia_hz")}, "posiciones": pos}
    last = pos[-1]["relacion_con_p1"]
    if n == 2:
        out["relacion_pares"] = measure(last, "", AUTOMATICA, "P2/P1 medio de los pares (pico a pico); > 1 facilitación, "
                                        "< 1 depresión")
    elif last is not None:
        out["cambio_ultimo_pct"] = measure(100.0 * (last - 1.0), "%", AUTOMATICA,
                                           f"(P{n}/P1 − 1) × 100, media de los trenes; negativo = decremento")
    return out


def binned_summary(times, metrics: dict, t_start: float, t_end: float, bin_s: float = 60.0) -> list[dict]:
    """Curso temporal: media, DE y n de cada medida en intervalos consecutivos de bin_s segundos desde t_start.
    El último intervalo incompleto se incluye con su duración real."""
    t = np.asarray(times, dtype=np.float64)
    out = []
    a = t_start
    k = 0
    while a < t_end - 1e-9:
        b = min(a + bin_s, t_end)
        sel = (t >= a) & (t < b) if b < t_end else (t >= a) & (t <= b)
        row = {"intervalo": k + 1, "inicio_s": a, "fin_s": b, "medidas": {}}
        for name, (vals, unit) in metrics.items():
            v = np.asarray(vals, dtype=np.float64)[sel]
            v = v[np.isfinite(v)]
            row["medidas"][name] = {"n": int(v.size), "unidad": unit, "media": float(np.mean(v)) if v.size else None,
                                    "de": float(np.std(v, ddof=1)) if v.size > 1 else None}
        out.append(row)
        a = b
        k += 1
    return out
