"""N04: intervalo TQ (cálculo, comprobaciones, anotación, corrección), QTc de Framingham y Hodges, parámetros
de especie editables. Datos SINTÉTICOS."""
import os

import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis import overlay as O
from efanalyzer.analysis.common import NO_DISPONIBLE, PENDIENTE


def _beats():
    # tres latidos con QR distinto en cada uno: RR − QT no coincide con TQ
    return [
        {"QRS_inicio": (0.980, "manual"), "T_fin": (1.300, "manual")},
        {"QRS_inicio": (1.775, "manual"), "T_fin": (2.100, "manual")},
        {"QRS_inicio": (2.590, "manual"), "T_fin": (2.910, "manual")},
    ]


R_TIMES = [1.000, 1.800, 2.600]


def test_tq_definicion_y_ultimo_latido():
    iv = G.intervals_from_fiducials(_beats())
    assert iv[0]["TQ"]["valor"] == pytest.approx((1.775 - 1.300) * 1000)
    assert iv[1]["TQ"]["valor"] == pytest.approx((2.590 - 2.100) * 1000)
    assert iv[0]["TQ"]["estado"] == G.MANUAL and "QRS_inicio(latido siguiente) − T_fin" in iv[0]["TQ"]["nota"]
    assert iv[2]["TQ"]["valor"] is None and iv[2]["TQ"]["estado"] == NO_DISPONIBLE
    assert "último latido" in iv[2]["TQ"]["nota"]


def test_tq_negativo_y_falta_extremo():
    iv = G.intervals_from_fiducials([{"QRS_inicio": (1.0, "manual"), "T_fin": (1.5, "manual")},
                                     {"QRS_inicio": (1.4, "manual")}])
    assert iv[0]["TQ"]["valor"] is None and "inconsistente" in iv[0]["TQ"]["nota"]
    iv = G.intervals_from_fiducials([{"QRS_inicio": (1.0, "manual")}, {"QRS_inicio": (1.8, "manual")}])
    assert iv[0]["TQ"]["valor"] is None and "T_fin" in iv[0]["TQ"]["nota"]


def test_identidad_tq_rr_qt():
    cons = G.tq_consistency(_beats(), R_TIMES)
    for c in cons[:2]:
        assert c["residuo_ms"] == pytest.approx(0.0, abs=1e-9)
        assert c["dif_QR_ms"] != pytest.approx(0.0)  # QR cambia: RR − QT ≠ TQ
        assert c["RR_menos_QT_ms"] != pytest.approx(c["TQ_directo_ms"])
    assert cons[2]["TQ_directo_ms"] is None


def _rows(beats):
    iv = G.intervals_from_fiducials(beats)
    rr = G.rr_analysis(R_TIMES, G.ECGConfig.from_preset("humano"))["latidos"]
    return [dict(i, RR=b["RR"]) for i, b in zip(iv, rr)]


def test_tq_latido_siguiente_excluido_y_resumen():
    b = _beats()
    rows = _rows(b)
    rows[1]["excluido"] = "artefacto"
    G.tq_checks(rows, b)
    assert rows[0]["TQ"]["estado"] == PENDIENTE and "excluido" in rows[0]["TQ"]["nota"]
    assert G.tq_summary_values(rows) == []  # fila 0: siguiente excluido; fila 1: excluida


def test_tq_huecos_de_datos():
    b = _beats()
    rows = _rows(b)
    G.tq_checks(rows, b, finite_between=lambda a, c: not (a < 1.5 < c))
    assert rows[0]["TQ"]["valor"] is None and "faltan muestras" in rows[0]["TQ"]["nota"]
    assert rows[1]["TQ"]["valor"] is not None


def test_tq_rr_atipico_pendiente():
    b = _beats()
    rows = _rows(b)
    rows[1]["RR"] = dict(rows[1]["RR"], estado=PENDIENTE)
    G.tq_checks(rows, b)
    assert rows[0]["TQ"]["estado"] == PENDIENTE and "RR siguiente atípico" in rows[0]["TQ"]["nota"]


def test_anotacion_tq_coincide_con_tabla():
    fs = 1000.0
    y = np.zeros(4000)
    rows = _rows(_beats())
    fid = O.beat_fiducials([(k, t) for bt in _beats() for k, (t, _) in bt.items()], R_TIMES)
    row = dict(rows[0], t_R={"valor": 1.0, "unidad": "s"})
    prims = O.ecg_overlay(row, fid[0], y, fs, 0.0, t_next_qrs_on=fid[1]["QRS_inicio"])
    seg = [p for p in prims if p["capa"] == "ecg_tq" and p["tipo"] == "segmento"]
    assert len(seg) == 1
    assert (seg[0]["x"][1] - seg[0]["x"][0]) * 1000 == pytest.approx(rows[0]["TQ"]["valor"])
    assert "TQ" in seg[0]["etiqueta"]
    # sin QRS siguiente no se dibuja TQ
    assert not [p for p in O.ecg_overlay(row, fid[0], y, fs, 0.0) if p["capa"] == "ecg_tq"]
    assert "ecg_tq" in O.LAYER_NAMES


def test_qtc_framingham_hodges():
    assert G.qtc(400.0, 1000.0, "Framingham") == pytest.approx(400.0)
    assert G.qtc(400.0, 800.0, "Framingham") == pytest.approx(400.0 + 154.0 * 0.2)
    assert G.qtc(400.0, 1000.0, "Hodges") == pytest.approx(400.0)
    assert G.qtc(400.0, 750.0, "Hodges") == pytest.approx(400.0 + 1.75 * 20.0)
    for f in ("Bazett", "Fridericia", "Framingham", "Hodges"):
        assert G.qtc(380.0, 1000.0, f) == pytest.approx(380.0)  # todas coinciden en RR = 1 s
    assert G.qtc_warnings("Bazett", "rata", 170.0)  # fórmula humana en rata
    assert G.qtc_warnings("Mitchell", "humano", 900.0)
    assert G.qtc_warnings("Fridericia", "humano", 800.0) == []
    assert any("60–100" in w for w in G.qtc_warnings("Fridericia", "humano", 500.0))


def test_parametros_de_especie_base_y_ajustados():
    for sp in ("humano", "rata", "raton"):
        cfg = G.ECGConfig.from_preset(sp)
        assert G.adjusted_parameters(cfg) == {}
        assert cfg.t_params() == G.T_PRESETS[sp] and cfg.p_params() == G.P_PRESETS[sp]
    cfg = G.ECGConfig.from_preset("humano", t_window_s=0.5, refractory_s=0.3)
    adj = G.adjusted_parameters(cfg)
    assert set(adj) == {"t_window_s", "refractory_s"} and adj["t_window_s"] == (0.45, 0.5)
    assert G.species_defaults("raton")["p_window_s"] == G.P_PRESETS["raton"]["p_window_s"]
    # rata y ratón no comparten parámetros
    assert G.species_defaults("rata") != G.species_defaults("raton")


def test_ventana_t_ajustada_cambia_la_busqueda():
    from efanalyzer.synthetic.generators import synthetic_ecg
    fs = 2000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=3, hr_bpm=360, noise_sd=0.002)
    base = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(y, fs, 0.0, base)
    a = G.t_wave_assisted(y, fs, 0.0, det["indices"], base)
    corta = G.t_wave_assisted(y, fs, 0.0, det["indices"], G.ECGConfig.from_preset("rata", t_window_s=0.002))
    assert sum(b["T_fin"] is not None for b in a) > 0
    assert all(b["T_fin"] is None for b in corta)  # ventana de 2 ms: no hay T que buscar


# ------------------------------------------------------------------ interfaz
pytest.importorskip("PySide6")


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def test_selector_de_especie_carga_base_y_permite_ajustar(win):
    g = win.ecg
    assert g.preset.currentData() == "rata"  # sin cambios respecto a N03
    g.preset.setCurrentIndex(g.preset.findData("humano"))
    assert g.refr.value() == pytest.approx(250.0)
    assert g.twin.value() == pytest.approx(450.0)
    assert G.adjusted_parameters(g.config()) == {}
    g.twin.setValue(400.0)
    cfg = g.config()
    assert cfg.t_window_s == pytest.approx(0.4) and "t_window_s" in G.adjusted_parameters(cfg)
    assert "ajustado" in g.adj_lbl.text()
    # se guarda y se restaura con el estado del panel
    st = g.get_state()
    g.preset.setCurrentIndex(g.preset.findData("raton"))
    assert g.twin.value() == pytest.approx(70.0)
    g.set_state(st)
    assert g.preset.currentData() == "humano" and g.twin.value() == pytest.approx(400.0)
    # restablecer
    g._apply_preset()
    assert G.adjusted_parameters(g.config()) == {}


def test_tq_en_ventana_tabla_anotacion_y_correccion(win, tmp_path):
    from PySide6 import QtWidgets
    from efanalyzer.gui.event_review import NEXT_QRS
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 2000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=4.0, hr_bpm=300.0, noise_sd=0.002)
    p = tmp_path / "SINTETICO_tq.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    win.show()
    rec = win.current_recording()
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    g.qrs()
    g.twave()
    rows = win.project.results["ecg"]["filas"]
    k = next(i for i, r in enumerate(rows[:-1]) if r["TQ"]["valor"] is not None)
    assert rows[-1]["TQ"]["valor"] is None  # último latido
    s = win.project.results["ecg"]["resumen"]
    assert s["TQ_n"] > 0 and s["TQ_media_ms"] is not None and "TQ(i)" in s["TQ_metodo"]
    assert "TQ_RR_menos_QT_media_ms" in s
    got = win.overlay_for("ecg", k)
    assert any(p["capa"] == "ecg_tq" for p in got[1])
    pts = win.beat_points(k)
    assert NEXT_QRS in pts
    tq0 = rows[k]["TQ"]["valor"]
    win.res_tabs.setCurrentIndex(1)
    win.tbl_ecg.selectRow(k)
    win.correct_beat_point(k, NEXT_QRS, pts[NEXT_QRS], pts[NEXT_QRS] + 0.002)
    QtWidgets.QApplication.processEvents()
    tq1 = win.project.results["ecg"]["filas"][k]["TQ"]["valor"]
    assert tq1 == pytest.approx(tq0 + 2.0, abs=0.6)
    win.open_event_detail()
    assert NEXT_QRS in win._detail._lines
    win._detail.close()


def _ecg_win(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 2000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=4.0, hr_bpm=300.0, noise_sd=0.002)
    p = tmp_path / "SINTETICO_export.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    g.qrs()
    g.twave()
    return rec


def test_centro_de_exportacion(win, tmp_path):
    import csv
    import openpyxl
    from efanalyzer.gui import export_center as EC
    _ecg_win(win, tmp_path)
    dlg = win.export_center("ecg")
    assert dlg.table.currentData() == "ecg"
    assert "TQ" in dlg.columns() and "QT" in dlg.columns()
    # solo RR y TQ
    for i in range(dlg.cols.count()):
        it = dlg.cols.item(i)
        k = it.data(EC.QtCore.Qt.ItemDataRole.UserRole)
        it.setCheckState(EC.QtCore.Qt.CheckState.Checked if k in ("RR", "TQ") else EC.QtCore.Qt.CheckState.Unchecked)
    assert set(dlg.columns()) == {"RR", "TQ"}
    heads = [dlg.preview.horizontalHeaderItem(j).text() for j in range(dlg.preview.columnCount())]
    assert "TQ (ms)" in heads and not any(h.startswith("QT") for h in heads) and "registro" in heads
    assert "perfil_especie" in heads and dlg.preview.item(0, heads.index("perfil_especie")).text() == "rata"
    n_all = len(win.project.results["ecg"]["filas"])
    # XLSX solo con esta tabla: números como números, TQ ausente en el último latido
    dlg.all_tables.setChecked(False)
    files = dlg.export(str(tmp_path / "ecg.xlsx"))
    assert files and os.path.exists(files[0]) and dlg.b_open.isEnabled()
    wb = openpyxl.load_workbook(files[0])
    ws = next(wb[s] for s in wb.sheetnames if "ecg" in s.lower() or "medic" in s.lower())
    vals = [c.value for row in ws.iter_rows() for c in row]
    assert any(isinstance(v, float) for v in vals)
    # TXT tabulado de las filas seleccionadas
    win.res_tabs.setCurrentIndex(1)
    win.tbl_ecg.selectRow(2)
    dlg.scope.setCurrentIndex(dlg.scope.findData("seleccion"))
    assert len(dlg.selected_rows()) == 1
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("tab"))
    f = dlg.export(str(tmp_path / "sel"))[0]
    assert f.endswith(".txt")
    lines = [ln for ln in open(f, encoding="utf-8").read().splitlines() if ln and not ln.startswith("#")]
    assert len(lines) == 2  # encabezado + 1 fila
    # CSV: todo
    dlg.scope.setCurrentIndex(dlg.scope.findData("todo"))
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("csv"))
    f = dlg.export(str(tmp_path / "todo.csv"))[0]
    rows = [r for r in csv.reader(open(f, encoding="utf-8-sig")) if r and not r[0].startswith("#")]
    assert len(rows) == n_all + 1
    # configuración guardada y reutilizada
    dlg.save_config()
    dlg.close()
    dlg2 = win.export_center("ecg")
    assert set(dlg2.columns()) == {"RR", "TQ"} and dlg2.fmt.currentData() == "csv"
    dlg2.close()


def test_centro_de_exportacion_selecciona_lo_que_hay():
    from efanalyzer.gui import export_center as EC
    rows = [{"registro": "r", "n": {"valor": 1.0}, "RR": {"valor": 800.0}, "TQ": {"valor": None}},
            {"registro": "r", "n": {"valor": 2.0}, "RR": {"valor": 810.0}, "excluido": "artefacto"}]
    assert EC.measure_keys(rows) == ["RR", "TQ"]
    out = EC.select(rows, ["TQ"], "incluidas")
    assert out == [{"registro": "r", "n": {"valor": 1.0}, "TQ": {"valor": None}}]
    assert "TQ" not in EC.select(rows, ["TQ"], "todo")[1]  # no se inventa una celda para la fila sin TQ


def test_csv_de_mediciones_sin_formulas(tmp_path):
    from efanalyzer.io.export import write_csv
    p = tmp_path / "m.csv"
    write_csv(str(p), ["etiqueta", "v"], [["=HYPERLINK(\"x\")", 1.5], ["@SUM(A1)", -2.0]])
    txt = p.read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in txt and "'@SUM" in txt and ",-2" in txt


def test_boton_ver_tq(win, tmp_path):
    win.show()
    _ecg_win(win, tmp_path)
    win.a_layers["ecg_tq"].setChecked(False)
    i = win.show_tq()
    assert i is not None and win.a_layers["ecg_tq"].isChecked()
    assert win.tbl_ecg.current_source_row() == i and win._detail is not None and win._detail.row == i
    win._detail.close()
