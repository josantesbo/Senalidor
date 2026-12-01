"""Exclusión de filas de los resúmenes (N02)."""
import pytest

from efanalyzer.analysis import exclusions as X


def _rows(ts):
    return [{"t_evento_s": {"valor": t}, "evento_id": f"e{i}", "a": {"valor": float(i)}} for i, t in enumerate(ts)]


def test_marcar_por_tiempo_o_id_y_quitar():
    rows = _rows([0.1, 0.2, 0.3])
    ex = X.add([], 0.2000002, "artefacto de estímulo", None, "hoy")
    inc = X.mark(rows, ex, "t_evento_s", "evento_id")
    assert [r["evento_id"] for r in inc] == ["e0", "e2"] and rows[1]["excluido"] == "artefacto de estímulo"
    ex = X.add(ex, 9.9, "otro", "e0")  # por id aunque el tiempo no coincida
    inc = X.mark(rows, ex, "t_evento_s", "evento_id")
    assert [r["evento_id"] for r in inc] == ["e2"]
    ex = X.remove(ex, 0.2)
    inc = X.mark(rows, ex, "t_evento_s", "evento_id")
    assert "excluido" not in rows[1] and len(inc) == 2
    with pytest.raises(ValueError):
        X.add([], 0.1, "   ")
    assert len(X.add(X.add([], 0.1, "a"), 0.1002, "b")) == 1  # misma fila: se sustituye el motivo
