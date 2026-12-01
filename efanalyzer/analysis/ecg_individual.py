"""Delineación ECG individual con control de consistencia (M01, EXP02). EXPERIMENTAL: no la usa la interfaz.

Combina, sin modificarlos, los dos métodos existentes:
- asistido por latido (`qrs_assisted`, `t_wave_assisted`, `p_wave_assisted`): mide la forma de cada latido;
- automático clásico (`auto.template_fiducials` + `propagate_fiducials`): posición del latido promedio trasladada a
  cada latido (ajustada por correlación o copiada).

Para cada latido y fiducial se acepta la medida individual solo si coincide con la trasladada dentro de una tolerancia
fijada a priori (2·σ_CSE, Martínez JP et al., IEEE TBME 2004;51:570-581). Si no coinciden, o falta la individual, el
fiducial queda «ambiguo» con su motivo y, en la lectura de cobertura completa, toma la posición trasladada; en la
lectura estricta queda no disponible. Ningún valor se inventa: si no hay ni individual ni trasladada, no hay valor.

Los estados («individual», «ambiguo», «no_disponible») describen el origen del valor; no son una validación clínica.
"""
from __future__ import annotations

import numpy as np

from . import auto as A
from . import ecg as G

KINDS = ("P_inicio", "P_pico", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
# 2·σ_CSE; T_pico sin valor CSE: se usa el de T_fin (prerregistro EXP02)
TOLERANCE_MS = {"P_inicio": 10.2, "QRS_inicio": 6.5, "QRS_fin": 11.6, "T_pico": 30.6, "T_fin": 30.6}


def assisted_beats(x, fs: float, cfg: G.ECGConfig, idx) -> list[dict]:
    """Fiduciales asistidos por latido (s, tiempo con t0 = 0), con el mismo encadenamiento que tools/validar_qtdb."""
    q = G.qrs_assisted(x, fs, 0.0, idx, cfg)
    q_on = [b["QRS_inicio"] for b in q]
    q_off = [b["QRS_fin"] for b in q]
    t = G.t_wave_assisted(x, fs, 0.0, idx, cfg, q_on, q_off)
    prev_tend = [None] + [b["T_fin"] for b in t[:-1]]
    q_on_p = [v if v is not None else (r / fs) for v, r in zip(q_on, idx)]
    p = G.p_wave_assisted(x, fs, 0.0, idx, cfg, q_on_p, prev_tend)
    out = []
    for k in range(len(idx)):
        has_p = q_on[k] is not None and p[k]["P_inicio"] is not None
        out.append({"QRS_inicio": q_on[k], "QRS_fin": q_off[k], "T_pico": t[k]["T_pico"], "T_fin": t[k]["T_fin"],
                    "P_inicio": p[k]["P_inicio"] if has_p else None, "P_pico": p[k].get("P_pico") if has_p else None})
    return out


def template_beats(x, fs: float, cfg: G.ECGConfig, idx, p_polarity: str = "auto", search_ms: float = 5.0,
                   min_r: float = 0.8) -> tuple[list[dict], list[dict]]:
    """Fiduciales del automático clásico por latido y, por fiducial, si se copió sin ajuste (True) o se ajustó."""
    idx = np.asarray(idx, dtype=np.int64)
    empty = [dict.fromkeys(KINDS) for _ in range(idx.size)], [{} for _ in range(idx.size)]
    if idx.size < 3:
        return empty
    rr = G.rr_analysis(idx / fs, cfg)
    atyp = [i for i, r in enumerate(rr["latidos"]) if (r.get("RR") or {}).get("estado") == G.PENDIENTE]
    tf = A.template_fiducials(x, fs, idx, cfg, p_polarity, exclude=atyp)
    off = tf["offsets_ms"]
    if not off:
        return empty
    q = tf["plantilla"]
    prop = G.propagate_fiducials(x, fs, 0.0, idx, q["t_ms"], q["media"], off, search_ms=search_ms, min_r=min_r,
                                 template_sd=q.get("de"), flat_reference=G.FLAT_REFERENCE.get(cfg.preset, "forma"))
    p_pk = (tf.get("notas") or {}).get("P_pico_ms")
    beats, copied = [], []
    for k, b in enumerate(prop):
        row = {kind: (b[kind]["t"] if kind in b else None) for kind in KINDS if kind != "P_pico"}
        # el pico de P no se traslada en el programa: posición de la plantilla si hay P_inicio
        row["P_pico"] = (idx[k] / fs + p_pk / 1000.0) if (p_pk is not None and row.get("P_inicio") is not None) else None
        beats.append(row)
        copied.append({kind: ("sin refinamiento" in b[kind]["nota"]) for kind in off
                       if kind in b and b[kind]["t"] is not None})
    return beats, copied


def delineate_beats(x, fs: float, cfg: G.ECGConfig, strict: bool = False, p_polarity: str = "auto",
                    tolerance_ms: dict | None = None) -> dict:
    """{"R": tiempos de R (s), "latidos": [{fiducial: s|None}], "estados": [{fiducial: (estado, motivo)}],
    "copiados": [{fiducial: bool}]}. strict=True deja no disponibles los fiduciales ambiguos."""
    tol = dict(TOLERANCE_MS, **(tolerance_ms or {}))
    x = np.asarray(x, dtype=np.float64)
    det = G.detect_r_peaks(x, fs, 0.0, cfg)
    idx = det["indices"]
    ind = assisted_beats(x, fs, cfg, idx)
    tpl, tcopied = template_beats(x, fs, cfg, idx, p_polarity)
    beats, states, copied = [], [], []
    for k in range(len(idx)):
        row, st, cp = {}, {}, {}
        for kind in KINDS:
            a = ind[k].get(kind)
            t = tpl[k].get(kind)
            tk = tol.get(kind if kind != "P_pico" else "P_inicio")
            if kind == "P_pico":  # sigue al estado de P_inicio: el pico individual va con su inicio
                ok = st.get("P_inicio", ("",))[0] == "individual" and a is not None
            else:
                ok = a is not None and t is not None and abs(a - t) * 1000.0 <= tk
            if ok:
                row[kind], st[kind], cp[kind] = a, ("individual", ""), False
            elif t is not None:
                why = ("sin medida individual" if a is None else
                       f"individual y plantilla difieren {abs(a - t) * 1000.0:.1f} ms (> {tk:g} ms)")
                row[kind] = None if strict else t
                st[kind] = ("ambiguo", why)
                if not strict:
                    cp[kind] = bool(tcopied[k].get(kind))
            else:
                row[kind] = None
                st[kind] = ("no_disponible", "sin medida individual ni posición de la plantilla" if a is None else
                            "sin posición de la plantilla con la que comprobar la medida individual")
        beats.append(row)
        states.append(st)
        copied.append(cp)
    return {"R": idx / fs, "latidos": beats, "estados": states, "copiados": copied}
