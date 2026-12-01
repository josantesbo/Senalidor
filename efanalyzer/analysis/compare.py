"""Comparación cuantitativa entre una señal de referencia (p. ej. un canal calculado
por LabChart y exportado a texto) y la misma transformación hecha por este programa.

Sirve para medir equivalencia en lugar de suponerla.
"""
from __future__ import annotations

import numpy as np


def compare_signals(ref, test, max_lag: int = 0, edge: int = 0) -> dict:
    """Métricas de concordancia entre `ref` (referencia) y `test`.

    - Se excluyen `edge` muestras en cada extremo (efectos de borde de filtros).
    - Desfase: el entero en [-max_lag, max_lag] que maximiza la correlación; positivo
      significa que `test` va retrasado respecto a `ref`. Las métricas finales se
      calculan tras alinear.
    - Ajuste lineal ref ≈ a·test + b por mínimos cuadrados (detecta diferencias de escala
      o de desplazamiento, p. ej. unidades distintas).
    """
    r = np.asarray(ref, dtype=np.float64)
    t = np.asarray(test, dtype=np.float64)
    n = min(r.size, t.size)
    r, t = r[:n], t[:n]
    if edge:
        r, t = r[edge:n - edge], t[edge:n - edge]

    def pair(lag):
        if lag > 0:
            return r[:-lag], t[lag:]
        if lag < 0:
            return r[-lag:], t[:lag]
        return r, t

    best_lag, best_c = 0, -np.inf
    for lag in range(-max_lag, max_lag + 1):
        a, b = pair(lag)
        ok = np.isfinite(a) & np.isfinite(b)
        if ok.sum() < 3 or np.std(a[ok]) == 0 or np.std(b[ok]) == 0:
            continue
        c = float(np.corrcoef(a[ok], b[ok])[0, 1])
        if c > best_c:
            best_c, best_lag = c, lag
    a, b = pair(best_lag)
    ok = np.isfinite(a) & np.isfinite(b)
    a, b = a[ok], b[ok]
    if a.size < 3:
        return {"n": int(a.size), "error": "menos de 3 muestras comparables"}
    diff = b - a
    rms_ref = float(np.sqrt(np.mean(a ** 2)))
    rms = float(np.sqrt(np.mean(diff ** 2)))
    A = np.column_stack([b, np.ones_like(b)])
    (slope, intercept), *_ = np.linalg.lstsq(A, a, rcond=None)
    corr = float(np.corrcoef(a, b)[0, 1]) if np.std(a) > 0 and np.std(b) > 0 else float("nan")
    return {
        "n": int(a.size),
        "desfase_muestras": int(best_lag),
        "correlacion": corr,
        "error_rms": rms,
        "error_rms_relativo": rms / rms_ref if rms_ref > 0 else float("nan"),
        "error_max_abs": float(np.max(np.abs(diff))),
        "pendiente_ajuste": float(slope),
        "ordenada_ajuste": float(intercept),
    }
