"""E110 (1.1): datos de las figuras científicas. No importa Qt y no cambia ningún resultado: solo reorganiza valores ya
calculados para dibujarlos y los resume de forma descriptiva.

Regla central (misión, sección 8.4): la unidad experimental es el sujeto o animal, no el latido ni el registro.
Grupo → sujeto → registro: cada registro aporta su valor; los registros de un mismo sujeto se promedian; el grupo se
describe con un valor por sujeto. No se calcula ningún valor p.
"""
from __future__ import annotations

import math

import numpy as np

VARIABLES = {
    # etiqueta: (módulo, clave del resumen o de la HRV, unidad)
    "RR medio": ("ecg", "rr_media_ms", "ms"),
    "FC media": ("ecg", "fc_media_lpm", "lpm"),
    "QRS medio": ("ecg", "QRS_media_ms", "ms"),
    "PR/PQ medio": ("ecg", "PR_PQ_media_ms", "ms"),
    "QT medio": ("ecg", "QT_media_ms", "ms"),
    "SDNN": ("hrv", "SDNN_ms", "ms"),
    "RMSSD (NN)": ("hrv", "RMSSD_ms", "ms"),
    "PAS media": ("presion", "PAS_media", "mmHg"),
    "PAD media": ("presion", "PAD_media", "mmHg"),
    "PAM media": ("presion", "PAM_media", "mmHg"),
}


def tachogram(res: dict) -> dict:
    """Tiempo (s), RR (ms) y si cada RR es NN, del resultado ECG."""
    items = (res.get("hrv") or {}).get("intervalos") or []
    t = np.array([it["t_fin_s"] for it in items if it.get("rr_ms") is not None], dtype=float)
    rr = np.array([it["rr_ms"] for it in items if it.get("rr_ms") is not None], dtype=float)
    nn = np.array([bool(it.get("nn")) for it in items if it.get("rr_ms") is not None], dtype=bool)
    return {"t_s": t, "rr_ms": rr, "nn": nn, "n_RR": int(rr.size), "n_NN": int(nn.sum())}


def poincare(res: dict) -> dict:
    """Pares (NN_i, NN_i+1) solo de NN sucesivos. SD1 y SD2 descriptivos (Brennan et al., 2001):
    SD1 = sqrt(var(x − y) / 2), SD2 = sqrt(var(x + y) / 2), con varianza muestral."""
    items = (res.get("hrv") or {}).get("intervalos") or []
    x, y = [], []
    for a, b in zip(items, items[1:]):
        if a.get("nn") and b.get("nn") and b["i"] == a["i"] + 1:
            x.append(a["rr_ms"])
            y.append(b["rr_ms"])
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    out = {"x": x, "y": y, "n_pares": int(x.size), "SD1_ms": None, "SD2_ms": None}
    if x.size >= 3:
        out["SD1_ms"] = float(math.sqrt(np.var(x - y, ddof=1) / 2.0))
        out["SD2_ms"] = float(math.sqrt(np.var(x + y, ddof=1) / 2.0))
    return out


def record_value(results: dict, rid: str, variable: str) -> tuple[float | None, str]:
    """Valor de un registro para una variable y la señal de la que sale. Si hay varias señales, la primera por nombre
    (lo dice la figura). None si el registro no tiene ese resultado."""
    mod, key, _ = VARIABLES[variable]
    section = "presion_por_senal" if mod == "presion" else "ecg_por_registro"
    entries = sorted((r for r in (results.get(section) or {}).values()
                      if isinstance(r, dict) and r.get("recording_id") == rid and not r.get("invalidado")),
                     key=lambda r: str(r.get("senal")))
    for r in entries:
        src = r.get("hrv") if mod == "hrv" else r.get("resumen")
        v = (src or {}).get(key)
        if v is not None and math.isfinite(float(v)):
            return float(v), str(r.get("senal"))
    return None, ""


def hierarchical(rows: list[dict]) -> list[dict]:
    """rows: [{grupo, sujeto, registro_id, valor}]. Devuelve por grupo los valores por sujeto y su descripción.
    Un registro sin sujeto cuenta como un sujeto propio («sin identificar»), y se avisa."""
    groups: dict[str, dict[str, list[float]]] = {}
    unidentified = {}
    for r in rows:
        if r.get("valor") is None:
            continue
        g = r.get("grupo") or "sin grupo"
        s = r.get("sujeto") or f"sin identificar ({r['registro_id']})"
        if not r.get("sujeto"):
            unidentified[g] = unidentified.get(g, 0) + 1
        groups.setdefault(g, {}).setdefault(s, []).append(float(r["valor"]))
    out = []
    for g in sorted(groups):
        subj = {s: float(np.mean(v)) for s, v in groups[g].items()}
        vals = np.array(list(subj.values()), dtype=float)
        n = int(vals.size)
        d = {"grupo": g, "sujetos": subj, "n_sujetos": n, "n_registros": sum(len(v) for v in groups[g].values()),
             "media": float(vals.mean()), "de": float(vals.std(ddof=1)) if n > 1 else None,
             "mediana": float(np.median(vals)), "q1": float(np.percentile(vals, 25)), "q3": float(np.percentile(vals, 75)),
             "ic95": None, "sujetos_sin_identificar": unidentified.get(g, 0)}
        if n > 1:
            from scipy import stats
            h = float(stats.t.ppf(0.975, n - 1)) * d["de"] / math.sqrt(n)
            d["ic95"] = (d["media"] - h, d["media"] + h)
        out.append(d)
    return out
