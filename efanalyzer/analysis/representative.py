"""E101 (E3): latido y pulso representativos para el informe integrado. No importa Qt y no cambia ninguna medición.

Una **morfología mediana** es la mediana, muestra a muestra, de latidos alineados por R (o de pulsos alineados por su
pie). Es una construcción descriptiva: **no es un latido observado** y el resultado lo dice en `tipo` y `metodo`.

Reglas:
- Solo entran latidos o pulsos no excluidos, sin intervalo atípico, en tramos evaluables y sin muestras ausentes.
- Tras una primera mediana se descartan los de forma distinta (correlación < `R_MIN`) y se recalcula.
- Con menos de `MIN_N` válidos no se construye una mediana: se usa un individual identificado, o se declara no evaluable.
- P, QRS y T solo se señalan si sus marcadores existen en la mayoría de los latidos usados y son coherentes entre sí.
"""
from __future__ import annotations

import numpy as np

from . import ecg as G
from . import overlay as O

MIN_N = 8           # latidos o pulsos para construir una mediana
MIN_INDIVIDUAL = 3  # candidatos para poder elegir un individual «típico»
R_MIN = 0.8         # correlación mínima con la mediana inicial
R_HETEROGENEO = 0.9  # por debajo: aviso de heterogeneidad
IBI_TOL = 0.15      # pulsos: desviación máxima del intervalo respecto a la mediana
BAD_SEGMENT = ("Deficiente", "No evaluable")
FIDUCIALS = ("P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")


def _no_eval(motivo: str, **extra) -> dict:
    return {"tipo": "no_evaluable", "motivo": motivo, "avisos": [motivo], **extra}


def _corr(mat: np.ndarray, tpl: np.ndarray) -> np.ndarray:
    a = mat - mat.mean(axis=1, keepdims=True)
    b = tpl - tpl.mean()
    den = np.sqrt((a ** 2).sum(axis=1) * float((b ** 2).sum()))
    return np.where(den > 0, (a @ b) / np.where(den > 0, den, 1.0), 0.0)


def _stack(x, centers, n_pre: int, n_post: int) -> tuple[np.ndarray, np.ndarray]:
    """Segmentos completos y finitos; devuelve (matriz, posiciones usadas dentro de `centers`)."""
    keep, rows = [], []
    for j, c in enumerate(centers):
        a, b = int(c) - n_pre, int(c) + n_post + 1
        if a < 0 or b > x.size:
            continue
        s = np.asarray(x[a:b], dtype=np.float64)
        if np.isfinite(s).all():
            rows.append(s)
            keep.append(j)
    if not rows:
        return np.zeros((0, n_pre + n_post + 1)), np.zeros(0, dtype=np.int64)
    return np.stack(rows), np.asarray(keep, dtype=np.int64)


def beat_candidates(rows: list[dict]) -> tuple[list[float], list[int], dict]:
    """(tiempos de R de todas las filas, índices candidatos, recuento de descartes por causa)."""
    r_times, cand = [], []
    out = {"excluido": 0, "rr_atipico": 0, "tramo_no_evaluable": 0}
    for i, r in enumerate(rows):
        t = (r.get("t_R") or {}).get("valor")
        if t is None:
            continue
        r_times.append(float(t))
        k = len(r_times) - 1
        if r.get("excluido"):
            out["excluido"] += 1
        elif (r.get("RR") or {}).get("estado") == "pendiente_revision":
            out["rr_atipico"] += 1
        elif r.get("calidad_tramo") in BAD_SEGMENT:
            out["tramo_no_evaluable"] += 1
        else:
            cand.append(k)
    return r_times, cand, out


def _fiducial_offsets(fiducials, used_beats, r_times, fs, rr_ms) -> dict:
    """{tipo: {ms, n, riq_ms}} de los fiduciales coherentes en la mayoría de los latidos usados."""
    if not fiducials:
        return {}
    r = np.asarray(r_times)
    used = set(int(b) for b in used_beats)
    offs: dict[str, dict[int, float]] = {}
    for kind, t in fiducials:
        if kind not in FIDUCIALS:
            continue
        k = O.beat_index_by_time(kind, t, r)
        if k is not None and k in used:
            offs.setdefault(kind, {})[k] = (t - r[k]) * 1000.0
    out = {}
    limit = max(2000.0 / fs, 0.05 * rr_ms)
    for kind, by_beat in offs.items():
        v = np.array(list(by_beat.values()))
        if v.size < max(MIN_INDIVIDUAL if len(used) >= MIN_INDIVIDUAL else 1, 0.5 * len(used)):
            continue
        q1, q3 = np.percentile(v, [25, 75])
        if q3 - q1 <= limit:
            out[kind] = {"ms": float(np.median(v)), "n": int(v.size), "riq_ms": float(q3 - q1)}
    return out


def median_beat(x, fs: float, t0: float, rows: list[dict], preset: str = "rata", fiducials=None) -> dict:
    """Latido representativo de un resultado ECG. `fiducials`: [(tipo, tiempo)] de los marcadores del canal."""
    x = np.asarray(x, dtype=np.float64)
    r_times, cand, descartes = beat_candidates(rows)
    base = {"n_latidos_totales": len(r_times), "descartes": descartes}
    if len(r_times) < 3:
        return _no_eval("Menos de 3 latidos con R: no hay latido representativo evaluable.", **base)
    rr = float(np.median(np.diff(r_times)))
    if not rr > 0:
        return _no_eval("Intervalo RR no válido.", **base)
    pre_f, post_f = G.TEMPLATE_WINDOW_FRAC.get(preset, (0.45, 0.45))
    n_pre, n_post = max(int(round(pre_f * rr * fs)), 3), max(int(round(post_f * rr * fs)), 3)
    idx = np.round((np.asarray(r_times) - t0) * fs).astype(np.int64)
    if not cand:
        return _no_eval("Ningún latido cumple los criterios de calidad.", **base)
    mat, pos = _stack(x, idx[cand], n_pre, n_post)
    descartes["borde_o_sin_datos"] = len(cand) - int(pos.size)
    if pos.shape[0] < MIN_INDIVIDUAL:
        return _no_eval(f"Solo {pos.shape[0]} latido(s) completos y válidos: no hay resultado evaluable.", **base)
    beats = np.asarray(cand)[pos]
    mat = mat - np.median(mat, axis=1, keepdims=True)  # línea de base propia de cada latido
    r0 = _corr(mat, np.median(mat, axis=0))
    ok = r0 >= R_MIN
    descartes["forma_distinta"] = int((~ok).sum())
    t_ms = np.arange(-n_pre, n_post + 1) / fs * 1000.0
    common = {**base, "t_ms": t_ms, "unidad_nota": "amplitud relativa a la mediana de cada segmento",
              "ventana_ms": [float(t_ms[0]), float(t_ms[-1])], "rr_mediano_ms": rr * 1000.0}
    if int(ok.sum()) < MIN_N:
        if not ok.any():
            return _no_eval("Los latidos no se parecen entre sí (correlación baja): no hay resultado evaluable.", **base)
        k = int(np.argmax(r0))
        beat = int(beats[k])
        return {**common, "tipo": "latido_individual", "y": mat[k], "n_usados": 1, "latido_n": beat + 1,
                "t_R_s": r_times[beat], "r_mediana": float(r0[k]),
                "metodo": f"Latido individual observado n.º {beat + 1} (el más parecido a la mediana de los candidatos). "
                          f"No se construyó una mediana: solo {int(ok.sum())} latido(s) válidos (mínimo {MIN_N}).",
                "avisos": [f"Pocos latidos válidos ({int(ok.sum())}): se muestra un latido individual."],
                "fiduciales": _fiducial_offsets(fiducials, [beat], r_times, fs, rr * 1000.0)}
    use = mat[ok]
    y = np.median(use, axis=0)
    q1, q3 = np.percentile(use, [25, 75], axis=0)
    r = _corr(use, y)
    r_med = float(np.median(r))
    avisos = []
    if r_med < R_HETEROGENEO:
        avisos.append(f"Morfología heterogénea (correlación mediana {r_med:.2f}): interprete la forma con cautela.")
    if ok.sum() < 0.5 * len(r_times):
        avisos.append(f"Se usó menos de la mitad de los latidos ({int(ok.sum())} de {len(r_times)}).")
    return {**common, "tipo": "morfologia_mediana", "y": y, "p25": q1, "p75": q3, "n_usados": int(ok.sum()),
            "r_mediana": r_med, "avisos": avisos,
            "metodo": f"Mediana muestra a muestra de {int(ok.sum())} latidos alineados por R a la muestra más cercana, "
                      f"cada uno referido a su propia mediana; correlación mínima {R_MIN:g}. "
                      "Es una morfología calculada, no un latido observado.",
            "fiduciales": _fiducial_offsets(fiducials, beats[ok], r_times, fs, rr * 1000.0)}


def median_pulse(p, fs: float, t0: float, rows: list[dict]) -> dict:
    """Pulso representativo de un resultado de presión. `p`: señal ya en la unidad del resultado."""
    p = np.asarray(p, dtype=np.float64)
    good = [r for r in rows if not r.get("excluido") and r.get("calidad_pulso") == "aceptable"
            and (r.get("IBI") or {}).get("valor") and (r.get("t_pie_s") or {}).get("valor") is not None]
    base = {"n_pulsos_totales": len(rows), "n_aceptables": len(good)}
    if len(good) < MIN_INDIVIDUAL:
        return _no_eval(f"Solo {len(good)} pulso(s) aceptables: no hay pulso representativo evaluable.", **base)
    ibi = np.array([r["IBI"]["valor"] for r in good], dtype=float)
    med = float(np.median(ibi))
    sel = [r for r, v in zip(good, ibi) if abs(v - med) <= IBI_TOL * med]
    if len(sel) < MIN_INDIVIDUAL:
        return _no_eval("Intervalos entre pulsos demasiado variables para alinear los pulsos.", **base)
    n_pre = max(int(round(0.05 * med / 1000.0 * fs)), 1)
    n_post = max(int(round(med / 1000.0 * fs)), 3)
    feet = np.round((np.array([r["t_pie_s"]["valor"] for r in sel]) - t0) * fs).astype(np.int64)
    mat, pos = _stack(p, feet, n_pre, n_post)
    if pos.size < MIN_INDIVIDUAL:
        return _no_eval("Muy pocos pulsos completos y finitos.", **base)
    r0 = _corr(mat, np.median(mat, axis=0))
    ok = r0 >= R_MIN
    t_ms = np.arange(-n_pre, n_post + 1) / fs * 1000.0
    common = {**base, "t_ms": t_ms, "ibi_mediano_ms": med, "unidad_nota": "valores absolutos de la señal"}
    if int(ok.sum()) < MIN_N:
        if not ok.any():
            return _no_eval("Los pulsos no se parecen entre sí: no hay resultado evaluable.", **base)
        k = int(np.argmax(r0))
        row = sel[int(pos[k])]
        n = int((row.get("n_pulso") or {}).get("valor") or 0)
        return {**common, "tipo": "pulso_individual", "y": mat[k], "n_usados": 1, "pulso_n": n,
                "r_mediana": float(r0[k]),
                "metodo": f"Pulso individual observado n.º {n}. No se construyó una mediana: solo {int(ok.sum())} "
                          f"pulso(s) válidos (mínimo {MIN_N}).",
                "avisos": [f"Pocos pulsos válidos ({int(ok.sum())}): se muestra un pulso individual."]}
    use = mat[ok]
    y = np.median(use, axis=0)
    q1, q3 = np.percentile(use, [25, 75], axis=0)
    r_med = float(np.median(_corr(use, y)))
    avisos = [f"Morfología heterogénea (correlación mediana {r_med:.2f})."] if r_med < R_HETEROGENEO else []
    return {**common, "tipo": "pulso_mediano", "y": y, "p25": q1, "p75": q3, "n_usados": int(ok.sum()),
            "r_mediana": r_med, "avisos": avisos,
            "metodo": f"Mediana muestra a muestra de {int(ok.sum())} pulsos aceptables alineados por su pie, con "
                      f"intervalo a ±{IBI_TOL * 100:.0f} % de la mediana y correlación mínima {R_MIN:g}. Es una "
                      "morfología calculada, no un pulso observado. PAS, PAD y PAM del informe son las medidas pulso a "
                      "pulso, no las de esta curva."}


def minmax_envelope(x, n_bins: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(centros en muestras, mínimos, máximos) por columna. Conserva todos los extremos: ningún pico desaparece al
    reducir un registro largo. Una columna sin datos finitos queda en NaN (se ve como hueco)."""
    x = np.asarray(x, dtype=np.float64)
    n_bins = max(int(n_bins), 1)
    edges = np.linspace(0, x.size, n_bins + 1).astype(np.int64)
    lo, hi = np.full(n_bins, np.nan), np.full(n_bins, np.nan)
    for i in range(n_bins):
        s = x[edges[i]:max(edges[i + 1], edges[i] + 1)]
        s = s[np.isfinite(s)]
        if s.size:
            lo[i], hi[i] = float(s.min()), float(s.max())
    return (edges[:-1] + edges[1:]) / 2.0, lo, hi
