"""Libro XLSX con formato: contenido exacto, hojas solo si hay datos, texto nunca como fórmula."""
import openpyxl
import pytest

from efanalyzer.io import export as X
from efanalyzer.io import xlsx_export as XX


def m(v, unit="mV", st="automatica", note=""):
    return {"valor": v, "unidad": unit, "estado": st, "nota": note}


def _rows():
    return [
        {"registro": "R1", "animal": "A1", "senal": "EF", "n_evento": m(1.0, ""), "t_evento_s": m(0.5, "s"),
         "etiqueta_evento": "1 V", "pico_a_pico": m(1.234567890123), "duracion_respuesta": m(6.9, "ms"),
         "estado_revision": "revisado"},
        {"registro": "R1", "animal": "A1", "senal": "EF", "n_evento": m(2.0, ""), "t_evento_s": m(1.5, "s"),
         "etiqueta_evento": "2 V", "pico_a_pico": m(2.0, st="pendiente_revision", note="pico < 5·DE"),
         "duracion_respuesta": m(None, "ms", "no_disponible", "sin criterio"), "estado_revision": "pendiente"},
        {"registro": "R1", "animal": "A1", "senal": "EF", "n_evento": m(3.0, ""), "t_evento_s": m(2.5, "s"),
         "etiqueta_evento": "=HYPERLINK(\"http://x\")", "pico_a_pico": m(3.0), "duracion_respuesta": m(7.0, "ms"),
         "estado_revision": "rechazado", "excluido": "artefacto"},
    ]


def _write(tmp_path, **kw):
    p = str(tmp_path / "r.xlsx")
    extras = {"parameters": [["evocados", "R1", "EF", "win_end_ms", 15.0]],
              "corrections": [["2026-10-26", "mover_marcador", "{}"]], "provenance": [["R1", "SHA-256", "abc"]],
              "names": {"pico_a_pico": "Amplitud pico a pico"}}
    extras.update(kw)
    X.export_measurements(p, {"evocados": _rows()}, {"proyecto": "P"}, {"pico_a_pico": {
        "media": 2.0, "de": 1.0, "n": 2, "n_no_disponible": 0, "unidad": "mV"}}, extras)
    return openpyxl.load_workbook(p)


def test_hojas_y_orden(tmp_path):
    wb = _write(tmp_path)
    assert wb.sheetnames == ["Resumen del proyecto", "evocados", "Por canal", "Por condición", "Estadísticas",
                             "Excluidos", "Pendientes", "Parámetros", "Diccionario", "Correcciones", "Procedencia"]


def test_sin_hojas_vacias(tmp_path):
    p = str(tmp_path / "s.xlsx")
    rows = [r for r in _rows() if not r.get("excluido")]
    for r in rows:
        r["pico_a_pico"] = m(1.0)
        r.pop("etiqueta_evento")
    X.export_measurements(p, {"evocados": rows}, {}, None, {"names": {}})
    names = openpyxl.load_workbook(p).sheetnames
    assert "Excluidos" not in names and "Pendientes" not in names and "Por condición" not in names
    assert "Parámetros" not in names and "Correcciones" not in names and "Estadísticas" not in names


def test_valores_exactos_estados_y_formato(tmp_path):
    ws = _write(tmp_path)["evocados"]
    head = [c.value for c in ws[1]]
    j = head.index("Amplitud pico a pico (mV)") + 1
    assert ws.cell(2, j).value == 1.234567890123  # precisión completa
    assert ws.cell(3, j + 1).value == "pendiente_revision" and ws.cell(3, j + 2).value == "pico < 5·DE"
    jd = head.index("duracion_respuesta (ms)") + 1
    assert ws.cell(3, jd).value is None  # no disponible = vacío, nunca número
    assert ws.freeze_panes is not None and ws.auto_filter.ref.startswith("A1:")
    assert ws.cell(1, 1).font.bold
    # las columnas de identificación van primero
    assert head[:3] == ["registro", "animal", "senal"]


def test_texto_nunca_formula(tmp_path):
    ws = _write(tmp_path)["evocados"]
    head = [c.value for c in ws[1]]
    c = ws.cell(4, head.index("etiqueta_evento") + 1)
    assert c.data_type == "s" and c.value == "=HYPERLINK(\"http://x\")"


def test_por_canal_y_condicion_sin_excluidos(tmp_path):
    wb = _write(tmp_path)
    ws = wb["Por canal"]
    head = [c.value for c in ws[1]]
    row = next(r for r in ws.iter_rows(min_row=2, values_only=True) if r[head.index("medida")] == "pico_a_pico")
    assert row[head.index("filas incluidas")] == 2  # el excluido no cuenta
    assert row[head.index("media")] == pytest.approx((1.234567890123 + 2.0) / 2)
    assert row[head.index("n pendientes")] == 1
    wc = wb["Por condición"]
    assert {r[4] for r in wc.iter_rows(min_row=2, values_only=True)} == {"1 V", "2 V"}
    resumen = [r[0] for r in wb["Resumen del proyecto"].iter_rows(values_only=True)]
    assert "Unidad experimental" in resumen


def test_excluidos_y_pendientes(tmp_path):
    wb = _write(tmp_path)
    ex = list(wb["Excluidos"].iter_rows(min_row=2, values_only=True))
    assert len(ex) == 1 and ex[0][-1] == "artefacto" and ex[0][4] == 2.5
    pe = list(wb["Pendientes"].iter_rows(min_row=2, values_only=True))
    assert len(pe) == 1 and pe[0][5] == "Amplitud pico a pico" and pe[0][-1] == "pico < 5·DE"


def test_sin_extras_formato_anterior(tmp_path):
    p = str(tmp_path / "v.xlsx")
    X.export_measurements(p, {"evocados": _rows()}, {}, None)
    assert openpyxl.load_workbook(p).sheetnames[0] == "Procedencia"


def test_safe_text():
    assert X.safe_text("=1+1") == "'=1+1"
    assert X.safe_text("-x") == "'-x"
    assert X.safe_text("normal") == "normal"
    assert X.safe_text(-3.0) == -3.0
    assert XX._scalar(float("nan")) is None
