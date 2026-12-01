"""S100 (S9): control de calidad de los resultados del ECG (variante V-SQA del plan prerregistrado).

Aplica la regla de la misión: si la señal permite medir, se mide; con confianza moderada, se mide y se avisa; sin
evidencia suficiente, no se entrega un número.

1. Latidos en una ventana NO EVALUABLE (sin señal, plana, saturada o con ruido que tapa el QRS): sus RR, FC e
   intervalos no se entregan (valor vacío, estado «no_evaluable», nota con el motivo) y el latido queda excluido de
   los resúmenes y de la HRV con el motivo «control de calidad». El valor calculado se conserva en el resultado
   (`control_calidad["retenidos"]`) para auditoría, nunca en las tablas.
2. Un latido cuyo RR cruza un tramo sin señal: su RR y su FC no se entregan.
3. Latidos con confianza baja, latidos sanos dentro de una ventana no evaluable por falta de señal y todos los
   latidos de un registro no evaluable en conjunto: RR y FC automáticos pasan a «pendiente_revision» (REQUIERE
   REVISIÓN) con el motivo. El valor no cambia.

No cambia la detección de R, la delineación ni ninguna fórmula. En una señal en la que todas las ventanas son
evaluables y todos los latidos tienen confianza alta o moderada, los valores y estados son idénticos a los de P02-R1.
"""
from __future__ import annotations

from .ecg_quality import NO_EVALUABLE

GATE_VERSION = "S100-control-1"
INTERVAL_KEYS = ("RR", "FC", "PR_PQ", "segmento_PR_PQ", "QRS", "QT", "QTc", "Tp_Te", "TQ")
EXCLUSION_PREFIX = "control de calidad: "


def _t(row):
    v = row.get("t_R") if "t_R" in row else row.get("t_R_s")
    return v.get("valor") if isinstance(v, dict) else v


def match_report_beats(rows, report, tol_s: float):
    """Latido del informe de calidad que corresponde a cada fila (por tiempo de R); None si no hay."""
    beats = report.get("latidos") or []
    times = [b["t_R_s"] for b in beats]
    out, j = [], 0
    import bisect
    for r in rows:
        t = _t(r)
        if t is None or not times:
            out.append(None)
            continue
        j = bisect.bisect_left(times, t)
        best = None
        for k in (j - 1, j):
            if 0 <= k < len(times) and abs(times[k] - t) <= tol_s:
                if best is None or abs(times[k] - t) < abs(times[best] - t):
                    best = k
        out.append(beats[best] if best is not None else None)
    return out


def annotate_rows(rows, report, fs: float):
    """Añade a cada fila la confianza, la clasificación del latido y la calidad del tramo (solo información)."""
    for r, b in zip(rows, match_report_beats(rows, report, 1.5 / fs)):
        if b is None:
            continue
        r["confianza_latido"] = {"valor": b["confianza"], "unidad": "", "estado": "automatica",
                                 "nota": f"confianza {b['confianza_clase']}" + (f": {b['motivos']}" if b["motivos"]
                                                                                else "")}
        r["clase_latido"] = b["clase"]
        r["calidad_tramo"] = b["calidad_tramo"]


def _withhold(row, key, reason, retained):
    v = row.get(key)
    if not isinstance(v, dict) or "valor" not in v:
        return
    if v.get("valor") is not None:
        n = row.get("n")
        retained.append({"n": n.get("valor") if isinstance(n, dict) else n, "t_R_s": _t(row), "medida": key,
                         "valor": v["valor"], "estado_original": v.get("estado"), "motivo": reason})
    row[key] = {"valor": None, "unidad": v.get("unidad", ""), "estado": "no_evaluable", "nota": reason}


def apply_gate(rows, report, fs: float) -> dict:
    """Aplica el control EN EL SITIO sobre filas ECG ya anotadas con `annotate_rows`. Devuelve qué cambió.

    Decisión por latido (no por ventana entera): se retiene un latido si su tramo es no evaluable por ruido (QRS no
    distinguibles) o si falta señal alrededor de su R; se retiene su RR si entre su R y el anterior falta señal. Un
    latido sano dentro de una ventana con pérdida parcial pasa a REQUIERE REVISIÓN en lugar de retenerse."""
    retained, downgraded, excluded = [], 0, 0
    beats = match_report_beats(rows, report, 1.5 / fs)
    whole = report.get("calidad") == NO_EVALUABLE  # registro entero sin evidencia suficiente
    for row, b in zip(rows, beats):
        if b is None:
            continue
        ne_window = b["calidad_tramo"] == NO_EVALUABLE
        if b.get("tramo_ne_por_ruido") or b.get("sin_senal_alrededor"):
            why = b["motivos"].split("; ")[0] if b["motivos"] else "tramo no evaluable"
            if b.get("sin_senal_alrededor") and not b.get("tramo_ne_por_ruido"):
                why = "falta señal alrededor del latido (pérdida, tramo plano o saturación)"
            reason = f"NO EVALUABLE: {why}"
            for k in INTERVAL_KEYS:
                _withhold(row, k, reason, retained)
            if not row.get("excluido"):
                row["excluido"] = EXCLUSION_PREFIX + why
                excluded += 1
            continue
        if b.get("rr_cruza_sin_senal"):
            for k in ("RR", "FC"):
                _withhold(row, k, "NO EVALUABLE: el RR cruza un tramo sin señal", retained)
        if b["confianza_clase"] == "baja" or ne_window or whole:
            for k in ("RR", "FC"):
                v = row.get(k)
                if isinstance(v, dict) and v.get("estado") == "automatica" and v.get("valor") is not None:
                    if b["confianza_clase"] == "baja":
                        why = f"confianza baja del latido ({b['confianza']:.2f}): {b['motivos'] or b['clase']}"
                    elif whole:
                        why = f"registro no evaluable en conjunto: {report.get('explicacion', '')}"
                    else:
                        why = "latido junto a un tramo sin señal"
                    row[k] = dict(v, estado="pendiente_revision",
                                  nota=(v.get("nota") + "; " if v.get("nota") else "") + why)
                    downgraded += 1
    return {"version": GATE_VERSION, "retenidos": retained, "n_valores_retenidos": len(retained),
            "n_degradados_a_revision": downgraded, "n_latidos_excluidos_por_calidad": excluded}


def is_gate_exclusion(row) -> bool:
    return str(row.get("excluido") or "").startswith(EXCLUSION_PREFIX)
