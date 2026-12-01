"""Estado de revisión de cada evento o latido.

Estados (columna «estado_revision» de tablas y exportaciones):
- detectado_automaticamente: medido por el programa; nadie lo ha revisado.
- pendiente: alguna medida quedó pendiente de revisión (criterio débil o dudoso) y nadie lo ha revisado.
- corregido: alguna medida procede de marcadores corregidos a mano.
- revisado: el usuario lo marcó como revisado (lo vio y acepta las medidas tal como están).
- no_identificable: el usuario indicó que la respuesta o el latido no se puede identificar.
- rechazado: excluido de los resúmenes (con su motivo, en «excluido»).

Ninguno significa «validado»: revisar es una decisión del usuario, no una propiedad de la detección.
Las marcas del usuario se guardan por tiempo del evento (como las exclusiones) y sobreviven a una nueva medición.
"""
from __future__ import annotations

from .exclusions import TOL_S

DETECTADO = "detectado_automaticamente"
PENDIENTE = "pendiente"
CORREGIDO = "corregido"
REVISADO = "revisado"
NO_IDENTIFICABLE = "no_identificable"
RECHAZADO = "rechazado"
STATES = (DETECTADO, PENDIENTE, CORREGIDO, REVISADO, NO_IDENTIFICABLE, RECHAZADO)
USER_STATES = (REVISADO, NO_IDENTIFICABLE)
LABELS = {DETECTADO: "detectado automáticamente", PENDIENTE: "pendiente", CORREGIDO: "corregido",
          REVISADO: "revisado", NO_IDENTIFICABLE: "no identificable", RECHAZADO: "rechazado"}


def _t(row, time_key):
    v = row.get(time_key)
    return v.get("valor") if isinstance(v, dict) else v


def find(entries: list[dict], t, ident=None) -> dict | None:
    for e in entries:
        if ident and e.get("id") == ident:
            return e
        if t is not None and e.get("t") is not None and abs(e["t"] - t) <= TOL_S:
            return e
    return None


def set_state(entries: list[dict], t: float, state: str | None, ident=None, when: str = "", note: str = "") -> list[dict]:
    """Fija (o retira con state=None) la marca del usuario para el evento en t."""
    if state is not None and state not in USER_STATES:
        raise ValueError(f"Estado de revisión no válido: {state}")
    out = [e for e in entries if e is not find(entries, t, ident)]
    if state is not None:
        out.append({"t": float(t), "id": ident, "estado": state, "fecha": when, "nota": note})
    return out


def derived_state(row: dict, entry: dict | None) -> str:
    if row.get("excluido"):
        return RECHAZADO
    if entry is not None and entry.get("estado") in USER_STATES:
        return entry["estado"]
    states = {v.get("estado") for v in row.values() if isinstance(v, dict) and "valor" in v}
    if "corregida_manual" in states or row.get("marcadores_corregidos"):
        return CORREGIDO
    if "pendiente_revision" in states:
        return PENDIENTE
    return DETECTADO


def annotate(rows: list[dict], entries: list[dict], time_key: str, id_key: str | None = None) -> dict:
    """Escribe row['estado_revision'] en cada fila y devuelve el recuento por estado."""
    counts = {s: 0 for s in STATES}
    for r in rows:
        e = find(entries, _t(r, time_key), r.get(id_key) if id_key else None)
        s = derived_state(r, e)
        r["estado_revision"] = s
        counts[s] += 1
    return counts


def key(kind: str, recording_id: str, signal: str) -> str:
    return f"{kind}|{recording_id}|{signal}"
