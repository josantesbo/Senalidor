"""U01 (GA): núcleo de alcance por registro (`core/scope.py`), sin interfaz."""
import os

import numpy as np

from efanalyzer.core import scope as S
from efanalyzer.core.model import Channel, Project, Recording


def _rec(rid, name):
    return Recording(id=rid, name=name, fs=1000.0, t0=0.0,
                     channels=[Channel(f"ch_{rid}", "ECG", "mV", np.zeros(100), "ecg")])


def _results():
    return {
        "ecg_por_registro": {"rA|ECG": {"recording_id": "rA", "registro": "A", "filas": [1]},
                             "rB|ECG": {"recording_id": "rB", "registro": "B", "filas": [2]}},
        "evocados_por_senal": {"rA|R": {"recording_id": "rA", "filas": []}},
        "revision": {"ecg|rA|ECG": [], "ecg|rB|ECG": []},
        "exclusiones": {"ecg|rA|ECG": [{"t": 1}]},
        "series": {"rA|x": {}, "rB|x": {}},
        "analisis_automatico": {"rA": {"registro": "A"}, "rB": {"registro": "B"}},
        "ecg_automatico_original": {"rA|ECG": [{"x": 1}]},
        "ecg": {"recording_id": "rA", "filas": []},
        "ecg_deteccion": {"recording_id": "rB"},
        "regiones": {"filas": [{"recording_id": "rA"}, {"recording_id": "rB"}]},
        "impacto_filtros": {"dA": {"recording_id": "rA"}},
        "ui_paneles": {"x": 1},
    }


def test_purge_elimina_solo_el_registro_indicado():
    res = _results()
    removed = S.purge_recording(res, "rA", ["dA"])
    assert list(res["ecg_por_registro"]) == ["rB|ECG"]
    assert res["evocados_por_senal"] == {} and res["exclusiones"] == {}
    assert list(res["revision"]) == ["ecg|rB|ECG"] and list(res["series"]) == ["rB|x"]
    assert list(res["analisis_automatico"]) == ["rB"] and res["ecg_automatico_original"] == {}
    assert "ecg" not in res and res["ecg_deteccion"]["recording_id"] == "rB"
    assert res["regiones"]["filas"] == [{"recording_id": "rB"}] and res["impacto_filtros"] == {}
    assert res["ui_paneles"] == {"x": 1}
    assert removed["ecg_por_registro"] == 1 and removed["ecg"] == 1


def test_vista_filtrada_no_modifica_el_proyecto():
    p = Project(recordings=[_rec("rA", "A"), _rec("rB", "B")], results=_results())
    S.set_excluded(p.results, "rA", True)
    v = S.scoped_project(p)
    assert [r.id for r in v.recordings] == ["rB"]
    assert list(v.results["ecg_por_registro"]) == ["rB|ECG"] and "ecg" not in v.results
    assert len(p.results["ecg_por_registro"]) == 2 and "ecg" in p.results  # el proyecto no cambia
    man = S.manifest_of(v)
    assert [x["registro_id"] for x in man["excluidos_del_informe"]] == ["rA"]
    assert man["resultados_omitidos"]["ecg_por_registro"] == 1


def test_huerfanos_de_registros_quitados_se_omiten():
    p = Project(recordings=[_rec("rB", "B")], results=_results())
    v = S.scoped_project(p)
    assert list(v.results["ecg_por_registro"]) == ["rB|ECG"]
    assert v.results["regiones"]["filas"] == [{"recording_id": "rB"}]


def test_resultado_antiguo_sin_id_solo_se_atribuye_con_un_unico_registro():
    legacy = {"evocados_promedio": {"senal": "R", "filas": [{"a": 1}]},
              "regiones": {"filas": [{"senal": "R"}]}}
    one = Project(recordings=[_rec("rA", "A")], results=dict(legacy))
    assert "evocados_promedio" in S.scoped_project(one).results
    assert S.scoped_project(one).results["regiones"]["filas"] == [{"senal": "R"}]
    two = Project(recordings=[_rec("rA", "A"), _rec("rB", "B")], results=dict(legacy))
    v = S.scoped_project(two)
    assert "evocados_promedio" not in v.results and v.results["regiones"]["filas"] == []
    assert S.manifest_of(v)["resultados_omitidos"] == {"evocados_promedio": 1, "regiones": 1}


def test_set_excluded_y_huella_estable():
    res = {}
    assert S.set_excluded(res, "x", True) and not S.set_excluded(res, "x", True)
    assert S.excluded_ids(res) == {"x"}
    assert S.set_excluded(res, "x", False) and S.excluded_ids(res) == set()
    p = Project(recordings=[_rec("rA", "A"), _rec("rB", "B")], results={})
    h1 = S.manifest_of(S.scoped_project(p))["huella_alcance"]
    h2 = S.manifest_of(S.scoped_project(p))["huella_alcance"]
    S.set_excluded(p.results, "rA", True)
    h3 = S.manifest_of(S.scoped_project(p))["huella_alcance"]
    assert h1 == h2 != h3


def test_include_explicito_intersecta():
    p = Project(recordings=[_rec("rA", "A"), _rec("rB", "B")], results=_results())
    v = S.scoped_project(p, include=["rA"])
    assert [r.id for r in v.recordings] == ["rA"] and list(v.results["ecg_por_registro"]) == ["rA|ECG"]


def test_exportacion_atomica_no_deja_destino_a_medias(tmp_path):
    from efanalyzer.io.atomic import atomic_target
    dst = tmp_path / "m.csv"
    dst.write_text("anterior", encoding="utf-8")
    try:
        with atomic_target(str(dst)) as t:
            open(t.path, "w").write("nuevo a medias")
            raise RuntimeError("fallo simulado durante la exportación")
    except RuntimeError:
        pass
    assert dst.read_text(encoding="utf-8") == "anterior"
    assert [p.name for p in tmp_path.iterdir()] == ["m.csv"]  # sin carpetas temporales
    with atomic_target(str(dst)) as t:
        open(t.path, "w").write("nuevo")
        open(t.path.replace("m.csv", "m_ecg.csv"), "w").write("tabla")
        out = t.commit()
    assert sorted(os.path.basename(p) for p in out) == ["m.csv", "m_ecg.csv"]
    assert dst.read_text() == "nuevo" and sorted(p.name for p in tmp_path.iterdir()) == ["m.csv", "m_ecg.csv"]
