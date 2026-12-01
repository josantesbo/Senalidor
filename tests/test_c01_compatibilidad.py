"""C01: pruebas negativas de agrupación y de mezcla de métodos, y aviso de consecutividad del QRS siguiente.
Datos sintéticos y seudónimos."""
import pytest

from efanalyzer.validation import concordance as C

BASE = {"registro": "R1", "sujeto": "S1", "canal": "II", "evaluador": "M1", "sesion": "1", "estado": "medido"}


def _csv(rows, issues=None, cols=None, **kw):
    cols = cols or list(C.COLUMNS)
    lines = [",".join(cols)] + [",".join(str({**BASE, **r}.get(c, "")) for c in cols) for r in rows]
    return C.read_csv("\n".join(lines) + "\n", issues, **kw)


def _auto(rows, ev="automatico"):
    return _csv([{**r, "evaluador": ev, "sesion": ""} for r in rows], require_subject=False)


def test_fases_sin_condicion_en_todo_el_archivo_no_se_mezclan():
    """Basal y Valsalva sin ninguna condición escrita: antes se agrupaban juntas (sesgo +10 y −10 → 0)."""
    issues = []
    rows = ([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 400, "conjunto": "piloto"} for k in range(1, 6)]
            + [{"latido": k + 100, "t_R_s": f"{k + 30}.0", "QT_ms": 400, "conjunto": "piloto"} for k in range(1, 6)])
    b = _csv(rows, issues)
    assert b == []
    assert all(i["campo"] == "condicion" for i in issues if i["nivel"] == "error")


def test_columna_de_condicion_ausente_bloquea_la_referencia():
    issues = []
    cols = [c for c in C.COLUMNS if c != "condicion"]
    assert _csv([{"t_R_s": "1.0", "QT_ms": 400, "conjunto": "piloto"}], issues, cols=cols) == []
    assert any("condicion" in i["campo"] for i in issues)


def test_conjunto_omitido_bloquea_la_referencia():
    issues = []
    b = _csv([{"t_R_s": "1.0", "QT_ms": 400, "condicion": "basal"},
              {"registro": "R9", "sujeto": "S9", "t_R_s": "1.0", "QT_ms": 400, "condicion": "basal"}], issues)
    assert b == [] and all(i["campo"] == "conjunto" for i in issues if i["nivel"] == "error")


def test_la_fuente_comparada_no_necesita_condicion_ni_conjunto():
    a = _auto([{"t_R_s": "1.0", "QT_ms": 405}])
    assert len(a) == 1


def test_dos_metodos_en_la_serie_comparada_fallan_explicitamente():
    man = _csv([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 400, "condicion": "basal", "conjunto": "piloto"}
                for k in range(1, 6)])
    a = _auto([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 410} for k in range(1, 6)], "A")
    b = _auto([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 420} for k in range(1, 6)], "B1")
    with pytest.raises(ValueError, match="método"):
        C.compare(man, a + b, n_boot=20)


def test_dos_series_del_mismo_metodo_y_registro_fallan_explicitamente():
    """P. ej. dos proyectos del mismo registro: latidos duplicados en la serie comparada."""
    man = _csv([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 400, "condicion": "basal", "conjunto": "piloto"}
                for k in range(1, 6)])
    a = _auto([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 410} for k in range(1, 6)])
    with pytest.raises(ValueError, match="duplicad"):
        C.compare(man, a + _auto([{"latido": k, "t_R_s": f"{k}.0", "QT_ms": 430} for k in range(1, 6)]), n_boot=20)


def test_qrs_siguiente_lleva_aviso_de_consecutividad_no_verificada():
    issues = []
    b = _csv([{"latido": 4, "t_R_s": "4.0", "T_fin_s": "4.36", "QRS_inicio_siguiente_s": "5.76",
               "condicion": "basal", "conjunto": "piloto"}], issues)
    assert len(b) == 1  # no se rechaza: la herramienta no puede saberlo
    assert any(i["nivel"] == "revision" and "consecutividad no verificada" in i["problema"] for i in issues)
