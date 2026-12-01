"""Disponibilidad de cada medición ECG y especie usada (L01). Solo describe resultados ya calculados.

Nada de este módulo cambia valores, estados ni marcadores: cuenta lo que hay en las filas para que la pantalla,
el informe y las exportaciones digan cuántos latidos sostienen cada promedio y por qué faltan los demás.
"""
from __future__ import annotations

INTERVALS = ("RR", "QRS", "PR_PQ", "QT", "Tp_Te", "TQ")

SPECIES_TEXT = {"humano": "humano", "rata": "rata", "raton": "ratón"}


def species_record(confirmed: str | None, origin: str, preset_used: str) -> dict:
    """Especie confirmada, su origen, el preajuste usado y si coinciden (None si la especie no está confirmada)."""
    rec = {"confirmada": confirmed, "origen": origin, "preajuste_usado": preset_used,
           "coincide": (confirmed == preset_used) if confirmed else None}
    rec["aviso"] = species_warning(rec)
    return rec


def species_warning(rec: dict | None) -> str:
    """Texto del aviso de especie, o «» si la especie está confirmada y coincide con el preajuste."""
    if not rec:
        return ""
    used = SPECIES_TEXT.get(rec.get("preajuste_usado"), rec.get("preajuste_usado") or "?")
    if rec.get("confirmada") is None:
        return (f"Especie no confirmada: se usó el preajuste «{used}». Confírmela en los metadatos del registro o "
                "con un perfil; un ECG humano medido con el preajuste de rata deja PR, QT, Tp–Te y TQ sin valor.")
    if rec.get("coincide") is False:
        return (f"El preajuste usado («{used}») no es el de la especie confirmada "
                f"(«{SPECIES_TEXT.get(rec['confirmada'], rec['confirmada'])}», {rec.get('origen', '')}). "
                "Vuelva a detectar R para usar los parámetros de esa especie.")
    return ""


def availability(rows: list[dict], intervals=INTERVALS) -> dict:
    """Por intervalo: latidos, n con valor (incluidos), excluidos, pendientes, no disponibles y sus motivos."""
    out = {}
    n = len(rows)
    for k in intervals:
        d = {"latidos": n, "con_valor": 0, "con_valor_incluidos": 0, "pendientes": 0, "manuales": 0,
             "no_disponibles": 0, "excluidos": 0, "motivos": {}}
        for r in rows:
            m = r.get(k) or {}
            excl = bool(r.get("excluido"))
            if excl:
                d["excluidos"] += 1
            if m.get("valor") is None:
                d["no_disponibles"] += 1
                why = m.get("nota") or "sin causa registrada"
                d["motivos"][why] = d["motivos"].get(why, 0) + 1
                continue
            d["con_valor"] += 1
            if not excl:
                d["con_valor_incluidos"] += 1
            if m.get("estado") == "pendiente_revision":
                d["pendientes"] += 1
            elif m.get("estado") in ("manual", "corregida_manual"):
                d["manuales"] += 1
        d["motivos"] = dict(sorted(d["motivos"].items(), key=lambda kv: -kv[1]))
        out[k] = d
    return out


def main_reason(d: dict) -> str:
    """Motivo más frecuente de «no disponible» con su recuento, o «»."""
    if not d or not d.get("motivos"):
        return ""
    why, cnt = next(iter(d["motivos"].items()))
    return f"{why} ({cnt} de {d['latidos']})"


def summary_stats(rows: list[dict], intervals=INTERVALS) -> dict:
    """Media, DE, mínimo, máximo y n por intervalo con la MISMA selección de latidos que el resumen del panel ECG:
    filas no excluidas con valor; TQ con `ecg.tq_summary_values` (latido y latido siguiente incluidos)."""
    import numpy as np
    from .ecg import tq_summary_values
    out = {}
    inc = [r for r in rows if not r.get("excluido")]
    for k in intervals:
        if k == "TQ":
            vals = tq_summary_values(rows)
        else:
            vals = [r[k]["valor"] for r in inc if isinstance(r.get(k), dict) and r[k].get("valor") is not None]
        v = np.asarray(vals, dtype=float)
        out[k] = {"n": int(v.size), "media": float(v.mean()) if v.size else None,
                  "de": float(v.std(ddof=1)) if v.size > 1 else None,
                  "min": float(v.min()) if v.size else None, "max": float(v.max()) if v.size else None}
    return out
