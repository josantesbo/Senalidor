"""Perfiles de análisis (N02; perfiles de ratón y humano en N04)."""
import json

import pytest

from efanalyzer.analysis import profiles as PR


def test_perfiles_integrados_validos_y_sin_filtros():
    ps = PR.builtin_profiles()
    # N04: ratón y humano se añaden detrás de la rata; los índices 0 y 1 no cambian
    assert [p["tipo_senal"] for p in ps] == ["respuesta_evocada", "ecg", "ecg", "ecg", "exploratoria"]
    assert [p["especie"] for p in ps[1:4]] == ["rata", "raton", "humano"]
    for p in ps[1:4]:
        for k in ("nombre", "especie", "version", "metodos", "parametros_especie", "referencias", "unidades",
                  "limitaciones", "estado_validacion"):
            assert p.get(k), (p["nombre"], k)
        assert "TQ" in p["metodos"] and "TQ" in p["variables_exportadas"]
    hu = ps[3]
    assert hu["nombre"] == "ECG humano — investigación"
    assert any("diagnóstico" in a for a in hu["advertencias"])
    assert any("12" in a for a in hu["advertencias"])  # una derivación no es un ECG de 12 derivaciones
    assert hu["paneles"]["ecg"]["preset"] == "humano" and ps[2]["paneles"]["ecg"]["preset"] == "raton"
    for p in ps:
        q = PR.validate(p)
        assert q["filtros"] == []  # ningún filtro «óptimo» sin evidencia
        assert q["advertencias"] and q["procedencia"]["origen"] == "integrado"
        assert len(PR.fingerprint(q)) == 64
    ecg = ps[1]
    assert ecg["paneles"]["ecg"]["qtc"] == "ninguna" and ecg["especie"] == "rata"
    assert any("no determinada" in a or "no se deduce" in a for a in ps[0]["advertencias"])


def test_guardar_cargar_y_huella(tmp_path):
    p = PR.from_panels("Mi perfil / ciático 20 V", "respuesta_evocada",
                       {"evocados": {"w0": 1.0, "w1": 12.0, "sig": "orig:x", "det_chan": "orig:y", "dmethod": "umbral_de"}},
                       "prueba", "investigador")
    path = PR.save_user_profile(p, str(tmp_path))
    assert path.endswith(".json") and "/" not in path[len(str(tmp_path)) + 1:]
    q = PR.load_profile(path)
    assert q["nombre"] == "Mi perfil / ciático 20 V" and q["procedencia"]["origen"] == "usuario"
    assert "sig" not in q["paneles"]["evocados"] and "det_chan" not in q["paneles"]["evocados"]
    assert not any("huella" in a for a in q["advertencias"])
    assert [x["nombre"] for x in PR.user_profiles(str(tmp_path))] == [q["nombre"]]
    # modificado fuera del programa: se avisa
    d = json.load(open(path, encoding="utf-8"))
    d["paneles"]["evocados"]["w1"] = 99.0
    json.dump(d, open(path, "w", encoding="utf-8"))
    assert any("huella" in a for a in PR.load_profile(path)["advertencias"])


@pytest.mark.parametrize("bad", [{}, {"formato": "otro"}, {"formato": PR.FORMAT, "nombre": "x", "tipo_senal": "eeg"},
                                 {"formato": PR.FORMAT, "nombre": "", "tipo_senal": "ecg"},
                                 {"formato": PR.FORMAT, "nombre": "x", "tipo_senal": "ecg", "version_formato": 99},
                                 {"formato": PR.FORMAT, "nombre": "x", "tipo_senal": "ecg", "filtros": [{"tipo": "magia"}]}])
def test_perfiles_invalidos(bad):
    with pytest.raises(PR.ProfileError):
        PR.validate(bad)
