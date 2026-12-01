"""Resumen por grupo con medidas repetidas: la unidad experimental es el animal."""
import numpy as np
import pytest

from efanalyzer.analysis.groups import summarize_by_group
from efanalyzer.core.model import default_experiment


def m(v):
    return {"valor": v, "unidad": "mV", "estado": "automatica" if v is not None else "no_disponible", "nota": ""}


def test_jerarquia_eventos_registros_animales():
    data = [
        # animal A1 (grupo SD) con dos registros: no deben contar como dos animales
        {"registro": "r1", "animal_id": "A1", "grupo": "SD", "filas": [{"pp": m(10.0)}, {"pp": m(12.0)}]},
        {"registro": "r2", "animal_id": "A1", "grupo": "SD", "filas": [{"pp": m(14.0)}, {"pp": m(None)}]},
        {"registro": "r3", "animal_id": "A2", "grupo": "SD", "filas": [{"pp": m(20.0)}]},
        {"registro": "r4", "animal_id": "B1", "grupo": "taiep", "filas": [{"pp": m(5.0)}, {"pp": m(7.0)}]},
    ]
    s = summarize_by_group(data, "pp")
    sd = next(g for g in s["por_grupo"] if g["grupo"] == "SD")
    # A1: registros 11 y 14 → 12,5; A2: 20 → media de grupo (12,5 + 20) / 2, n = 2 animales
    assert sd["n_animales"] == 2 and sd["media"] == pytest.approx(16.25)
    assert sd["de"] == pytest.approx(np.std([12.5, 20.0], ddof=1))
    r2 = next(r for r in s["por_registro"] if r["registro"] == "r2")
    assert r2["n_no_disponibles"] == 1 and r2["media_eventos"] == 14.0
    tp = next(g for g in s["por_grupo"] if g["grupo"] == "taiep")
    assert tp["n_animales"] == 1 and tp["de"] is None


def test_sin_id_de_animal_avisa():
    s = summarize_by_group([{"registro": "x", "animal_id": "", "grupo": "", "filas": [{"pp": m(1.0)}]}], "pp")
    assert s["avisos"] and s["por_grupo"][0]["grupo"] == "(sin grupo)"


def test_metadatos_por_defecto_no_infieren():
    d = default_experiment()
    assert d["tipo_respuesta"] == "no_determinada" and d["especie"] == "" and d["nervio_estimulado"] == ""


def test_comparar_segmentos():
    from efanalyzer.analysis.groups import compare_segments
    rows = [{"t_evento_s": m(t), "pp": m(v)} for t, v in ((1, 10.0), (2, 12.0), (11, 20.0), (12, 22.0), (13, None))]
    r = compare_segments(rows, (0, 5), (10, 15), ["pp"])[0]
    assert r["media_A"] == 11.0 and r["media_B"] == 21.0 and r["n_eventos_B"] == 2
    assert r["diferencia_B_menos_A"] == 10.0 and r["cambio_relativo_pct"] == pytest.approx(10 / 11 * 100)
    vacio = compare_segments(rows, (50, 60), (0, 5), ["pp"])[0]
    assert vacio["media_A"] is None and vacio["diferencia_B_menos_A"] is None
