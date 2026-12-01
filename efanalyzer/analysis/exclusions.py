"""Exclusión de eventos o latidos de los resúmenes, con motivo y sin borrar nada.

Una exclusión se identifica por el tiempo del evento o del latido (y, si lo hay, por el id del marcador),
de modo que sobrevive a una nueva medición o a una nueva detección. La fila sigue en las tablas y en las
exportaciones, con la columna «excluido» y su motivo; solo deja de contar en medias, DE y n.
"""
from __future__ import annotations

TOL_S = 0.0005  # dos eventos a menos de 0,5 ms se consideran el mismo


def key(kind: str, recording_id: str, signal: str) -> str:
    return f"{kind}|{recording_id}|{signal}"


def find(excl: list[dict], t: float | None, ident: str | None = None) -> dict | None:
    for e in excl:
        if ident and e.get("id") == ident:
            return e
        if t is not None and e.get("t") is not None and abs(e["t"] - t) <= TOL_S:
            return e
    return None


def mark(rows: list[dict], excl: list[dict], time_key: str, id_key: str | None = None) -> list[dict]:
    """Anota row['excluido'] = motivo en las filas excluidas y devuelve las incluidas."""
    included = []
    for r in rows:
        t = (r.get(time_key) or {}).get("valor") if isinstance(r.get(time_key), dict) else r.get(time_key)
        e = find(excl, t, r.get(id_key) if id_key else None)
        if e is not None:
            r["excluido"] = e.get("motivo") or "excluido"
        else:
            r.pop("excluido", None)
            included.append(r)
    return included


def add(excl: list[dict], t: float, motivo: str, ident: str | None = None, when: str = "") -> list[dict]:
    if not motivo.strip():
        raise ValueError("Indique el motivo de la exclusión.")
    out = [e for e in excl if find([e], t, ident) is None]
    out.append({"t": float(t), "id": ident, "motivo": motivo.strip(), "fecha": when})
    return out


def remove(excl: list[dict], t: float, ident: str | None = None) -> list[dict]:
    return [e for e in excl if find([e], t, ident) is None]
