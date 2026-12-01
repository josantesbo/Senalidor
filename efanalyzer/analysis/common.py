"""Utilidades comunes de medición.

Estados de una medición:
- automatica: calculada con un criterio definido y explícito.
- corregida_manual: calculada a partir de marcadores ajustados por el usuario.
- pendiente_revision: calculada de forma asistida o con criterio débil; requiere revisión.
- no_disponible: no puede determinarse; NUNCA se sustituye por un número.
"""
from __future__ import annotations

import numpy as np

AUTOMATICA = "automatica"
MANUAL = "corregida_manual"
PENDIENTE = "pendiente_revision"
NO_DISPONIBLE = "no_disponible"
ESTADOS = (AUTOMATICA, MANUAL, PENDIENTE, NO_DISPONIBLE)


def measure(value, unit: str, status: str = AUTOMATICA, note: str = "") -> dict:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return {"valor": None, "unidad": unit, "estado": NO_DISPONIBLE, "nota": note or "sin valor"}
    return {"valor": float(value), "unidad": unit, "estado": status, "nota": note}


def unavailable(unit: str, note: str) -> dict:
    return {"valor": None, "unidad": unit, "estado": NO_DISPONIBLE, "nota": note}


def trapz(y: np.ndarray, dt: float) -> float:
    y = np.asarray(y, dtype=np.float64)
    if y.size < 2:
        return 0.0
    return float(np.sum((y[1:] + y[:-1]) * 0.5) * dt)


def robust_sd(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return float("nan")
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def idx_range(fs: float, t0: float, ta: float, tb: float, n: int) -> tuple[int, int]:
    """Índices [i0, i1) que cubren [ta, tb] en tiempo absoluto, recortados al registro."""
    i0 = int(np.ceil((min(ta, tb) - t0) * fs - 1e-9))
    i1 = int(np.floor((max(ta, tb) - t0) * fs + 1e-9)) + 1
    return max(i0, 0), min(i1, n)


def runs_above(mask: np.ndarray, min_len: int) -> list[tuple[int, int]]:
    """Tramos [a, b] (inclusive) donde mask es True durante al menos min_len muestras."""
    if mask.size == 0:
        return []
    m = np.concatenate([[False], mask, [False]]).astype(np.int8)
    d = np.diff(m)
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1) - 1
    return [(int(a), int(b)) for a, b in zip(starts, ends) if b - a + 1 >= max(min_len, 1)]
