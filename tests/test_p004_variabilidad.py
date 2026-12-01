"""P0-04 (fase 2): advertencias de variabilidad proporcionales a la procedencia de cada variable.

Un intervalo que usa un marcador copiado del promedio puede tener un valor adecuado, pero su variación entre latidos
está limitada por el método. Las advertencias lo dicen sin declarar inválidos los valores ni cambiarlos, sin
umbrales y separando valor/mediana de las estadísticas de variabilidad.
"""
import pytest

from efanalyzer.analysis import provenance as PV


def _var(prov, name):
    return {p["variable"]: p for p in prov["variables"]}[name]


def _rows_cats(spec):
    """spec: lista de (cat QRS_inicio, cat T_fin) por latido con QT disponible."""
    rows = [{"QT": {"valor": 400.0 + i}, "excluido": None} for i in range(len(spec))]
    cats = [{"QRS_inicio": a, "T_fin": b} for a, b in spec]
    return rows, cats


def test_particion_por_procedencia_del_valor_y_componentes():
    spec = ([("asistido_por_latido", "asistido_por_latido")] * 3 + [("ajustado", "ajustado")] * 2
            + [("ajustado", "copiado")] * 4 + [("ajustado", "corregido")] + [("ajustado", "plantilla_no_registrada")])
    rows, cats = _rows_cats(spec)
    q = _var(PV.provenance(rows, cats, ["automatico"] * len(rows)), "QT")
    part = q["procedencia_valor"]
    assert part == {"localizado_en_el_latido": 3, "trasladado_ajustado": 2, "con_correccion_manual": 1,
                    "con_copiado": 4, "procedencia_desconocida": 1}
    assert sum(part.values()) == q["n_disponibles"] == 11
    comp = q["componentes"]
    assert comp["T_fin"]["copiado"] == 4 and comp["QRS_inicio"]["copiado"] == 0
    assert comp["QRS_inicio"]["trasladado_ajustado"] == 8 and comp["T_fin"]["localizado_en_el_latido"] == 3


def test_advertencia_especifica_proporcional_y_sin_declarar_invalido():
    rows, cats = _rows_cats([("ajustado", "copiado")] * 4 + [("ajustado", "ajustado")] * 7)
    q = _var(PV.provenance(rows, cats, ["automatico"] * 11), "QT")
    t = q["advertencia_variabilidad"]
    assert "QT" in t and "36 %" in t and "4/11" in t and "T_fin" in t
    assert "variación entre latidos" in t and "mediana" in t
    for w in ("inválid", "incorrect", "erróne"):
        assert w not in t.lower()


def test_sin_umbral_un_solo_copiado_tambien_se_avisa():
    rows, cats = _rows_cats([("ajustado", "copiado")] + [("ajustado", "ajustado")] * 19)
    q = _var(PV.provenance(rows, cats, ["automatico"] * 20), "QT")
    assert "5 %" in q["advertencia_variabilidad"] and "1/20" in q["advertencia_variabilidad"]
    assert "mitad" not in q["nota"]  # la regla «≥ 50 %» de P0-02 era un umbral arbitrario


def test_sin_copiados_ni_desconocidos_no_hay_advertencia():
    rows, cats = _rows_cats([("ajustado", "asistido_por_latido")] * 5)
    assert _var(PV.provenance(rows, cats, ["automatico"] * 5), "QT")["advertencia_variabilidad"] == ""


def test_procedencia_desconocida_se_dice_aparte():
    rows, cats = _rows_cats([("plantilla_no_registrada", "plantilla_no_registrada")] * 3)
    t = _var(PV.provenance(rows, cats, ["automatico"] * 3), "QT")["advertencia_variabilidad"]
    assert "no está registrada" in t and "copiad" not in t


def test_qtc_hereda_la_procedencia_del_qt():
    rows, cats = _rows_cats([("ajustado", "copiado")] * 2)
    for r in rows:
        r["QTc"] = {"valor": 410.0}
    p = PV.provenance(rows, cats, ["automatico"] * 2)
    assert _var(p, "QTc")["n_con_copiado"] == 2 and "QTc" in _var(p, "QTc")["advertencia_variabilidad"]


# --------------------------------------------------------------------------- integración (datos sintéticos)
@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _copied_case(win, tmp_path):
    from test_m02_asociacion import _propagate, _setup
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    res = win.project.results["ecg"]
    cop = [r for r in res["filas"] if "T_fin" in (r.get("marcadores_copiados") or "") and r["QT"]["valor"] is not None]
    return rec, g, res, cop


def test_notas_de_celda_qt_y_qtc(win, tmp_path):
    rec, g, res, cop = _copied_case(win, tmp_path)
    if not cop:
        pytest.skip("el traslado no copió ningún T_fin en esta señal")
    r = next(x for x in cop if (x.get("QTc") or {}).get("valor") is not None)
    assert "variación entre latidos limitada por el método" in r["QT"]["nota"]
    assert "variación entre latidos limitada por el método" in r["QTc"]["nota"]
    assert r["QT"]["valor"] is not None and r["QT"]["estado"] == "pendiente_revision"


def test_resumen_pantalla_y_exportacion(win, tmp_path):
    rec, g, res, cop = _copied_case(win, tmp_path)
    adv = res["resumen"]["advertencia_variabilidad"]
    q = {p["variable"]: p for p in res["procedencia"]["variables"]}["QT"]
    if q["n_con_copiado"]:
        assert "QT" in adv and "variabilidad limitada por el método" in win.sum_ecg.text()
        assert "QT" in win.sum_ecg.toolTip()
    t = win.measurement_tables()
    row = next(x for x in t["ecg_procedencia"] if x["variable"] == "QT")
    assert "advertencia_variabilidad" in row and "componentes" in row and isinstance(row["componentes"], str)
    files = win.write_measurements(str(tmp_path / "m.xlsx"), t)
    assert files


def test_periodos_y_curso_temporal_llevan_la_advertencia(win, tmp_path):
    """Registro de 6 min con comentarios: las DE por periodo y por minuto de QT quedan acompañadas del aviso."""
    import numpy as np
    from efanalyzer.core.model import Marker, new_id
    from efanalyzer.gui import automation as AU
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, y, _ = synthetic_ecg(fs=500.0, duration=360.0, hr_bpm=70, species="humano", noise_sd=0.005, seed=4)
    p = tmp_path / "SINTETICO_6min.txt"
    write_labchart_txt(str(p), np.arange(y.size) / 500.0, {"ECG": y}, {"ECG": "mV"}, 500.0)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    win.add_markers([Marker(new_id("mk"), rec.id, 180.0, "nota", None, "fármaco", "manual")])
    rep = AU.analyze_recording(win)
    t = win.measurement_tables()
    q = {x["variable"]: x for x in win.project.results["ecg"]["procedencia"]["variables"]}["QT"]
    per = [r for r in t.get("periodos", []) if r["medida"] == "QT"]
    ct = t.get("curso_temporal", [])
    assert per and ct
    if q["n_con_copiado"]:
        assert all("QT" in r["advertencia_variabilidad"] for r in per)
        assert all("QT" in r["advertencia_variabilidad"] for r in ct)
        html_txt = AU.report_html(rep)
        assert "variabilidad limitada por el método" in html_txt
    rr = [r for r in t["periodos"] if r["medida"] == "RR"]
    assert all(r.get("advertencia_variabilidad", "") == "" for r in rr)  # RR no depende de fiduciales copiados
