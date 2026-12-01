"""1.2.0: espacio «Estadística» (tipo Prism) en la ventana. Datos SINTÉTICOS."""
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    for name in ("information", "warning"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name, lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.resize(1366, 740)
    w.show()
    app.processEvents()
    yield w
    w.project.dirty = False
    w.close()


PASTE = "Control\tFructosa\tFructosa+X\n62.1\t68.5\t64.0\n58.4\t71.2\t62.2\n60.9\t66.9\t66.8\n65.2\t73.4\t61.5\n" \
        "59.7\t69.8\t65.9\n61.3\t70.1\t63.7\n63.0\t\t67.1\n\t\t60.8\n"


def test_espacio_visible_y_atajos_de_antes(win):
    assert "estadistica" in win.ws_actions
    assert win.ws_actions["ayuda"].shortcut().toString() == "Ctrl+0"
    assert win.ws_actions["informes"].shortcut().toString() == "Ctrl+9"
    assert win.ws_actions["estadistica"].shortcut().toString() == "Ctrl+Shift+T"
    win.set_workspace("estadistica")
    assert win.stack.currentWidget().widget() is win.stats_page


def test_pegar_analizar_graficar_exportar(win, tmp_path, app):
    win.set_workspace("estadistica")
    pg_ = win.stats_page
    pg_.table.setCurrentCell(0, 0)
    pg_.table.paste_text(PASTE)
    assert list(pg_.columns()) == ["Control", "Fructosa", "Fructosa+X"]
    assert win.project.dirty
    res = pg_.analyze()
    assert res.prueba == "anova1" and res.posthoc == "tukey"  # automática: normales, varianzas iguales
    assert res.estadistico == pytest.approx(22.822214452505502, rel=1e-9)
    html = pg_.report.toPlainText()
    for txt in ("ANOVA de una vía", "Tukey", "Control vs. Fructosa", "****", "Shapiro-Wilk", "Texto para métodos"):
        assert txt in html, txt
    # p < 0.0001 en la tabla de comparaciones (antes el «<» se tomaba como HTML y la celda salía vacía)
    assert html.count("<0.0001") >= 2
    series, comps, st, *_ = pg_.chart_args()
    assert [s.label for s in series] == ["Control", "Fructosa", "Fructosa+X"] and len(comps) == 3
    for ext in ("png", "svg", "pdf", "tif"):
        p = pg_.export_figure(str(tmp_path / f"fig.{ext}"))
        assert os.path.getsize(p) > 1000, ext
    import openpyxl
    x = pg_.export_excel(str(tmp_path / "e.xlsx"))
    wb = openpyxl.load_workbook(x)
    assert wb.sheetnames == ["DATOS", "PRUEBA", "COMPARACIONES", "DESCRIPTIVOS", "SUPUESTOS", "METODOS"]
    assert wb["COMPARACIONES"].max_row == 4
    # se guarda en el proyecto y se recupera al abrirlo
    from efanalyzer.io.project_io import load_project, save_project
    path = save_project(win.project, str(tmp_path / "p.efproj"))
    P2 = load_project(path)
    assert P2.results["estadistica"]["columnas"]["Fructosa"][:2] == ["68.5", "71.2"]
    assert P2.results["estadistica"]["resultado"]["prueba"] == "anova1"


def test_recargar_no_marca_modificado(win, app):
    win.set_workspace("estadistica")
    win.stats_page.table.setCurrentCell(0, 0)
    win.stats_page.table.paste_text(PASTE)
    win.stats_page.analyze()
    win.project.dirty = False
    win.set_workspace("inicio")
    win.set_workspace("estadistica")
    assert not win.project.dirty
    assert win.stats_page.result is not None and win.stats_page.result.prueba == "anova1"


def test_prueba_elegida_a_mano_y_frente_al_control(win):
    pg_ = win.stats_page
    win.set_workspace("estadistica")
    pg_.table.setCurrentCell(0, 0)
    pg_.table.paste_text(PASTE)
    pg_.test.setCurrentIndex(pg_.test.findData("kruskal"))
    pg_.compare.setCurrentIndex(pg_.compare.findData("control"))
    pg_.control.setCurrentText("Control")
    r = pg_.analyze()
    assert r.prueba == "kruskal" and r.posthoc == "dunn"
    assert {(c.a, c.b) for c in r.comparaciones} == {("Control", "Fructosa"), ("Control", "Fructosa+X")}


def test_dos_vias(win):
    pg_ = win.stats_page
    win.set_workspace("estadistica")
    rows = [("4 sem", "Control", v) for v in (60.1, 61.8, 59.2, 62.4)] + \
           [("4 sem", "Fructosa", v) for v in (64.0, 66.3, 63.1, 65.7, 67.2)] + \
           [("8 sem", "Control", v) for v in (61.0, 60.2, 63.5)] + \
           [("8 sem", "Fructosa", v) for v in (70.4, 72.8, 69.9, 74.1, 71.0, 73.3)]
    pg_.set_long(rows)
    r = pg_.analyze()
    assert {t["fuente"] for t in r["tabla"]} == {"Interacción", "Factor de filas", "Factor de columnas", "Residual"}
    series, comps, st, clusters, legend = pg_.chart_args()
    assert clusters == ["4 sem", "8 sem"] and len(series) == 4 and len(comps) == 2
    assert "Interacción" in pg_.report.toPlainText()


def test_errores_se_explican(win):
    pg_ = win.stats_page
    win.set_workspace("estadistica")
    pg_.set_columns({"A": ["1"], "B": []})
    assert pg_.analyze() is None  # un solo grupo con datos: aviso, sin excepción


def _rec(win, tmp_path, name, hr, group, animal, seed):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=20.0, hr_bpm=hr, rr_jitter_ms=20, species="humano", noise_sd=0.01,
                            seed=seed)
    f = str(tmp_path / f"{name}.txt")
    write_labchart_txt(f, np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(f)[0]
    rec.experiment.update(especie="humano", grupo=group, animal_id=animal)
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    return rec


def test_traer_de_senalidor_media_por_animal(win, tmp_path):
    for k, (g, hr) in enumerate((("Control", 60), ("Control", 62), ("Control", 64), ("Tratado", 80), ("Tratado", 84),
                                 ("Tratado", 88))):
        _rec(win, tmp_path, f"SINTETICO_{k}", hr, g, f"R{k}", 10 + k)
    from efanalyzer.analysis import stats_data as SD
    keys = [k for k, _ in SD.measures(win.project, "ecg")]
    assert "FC" in keys and "QRS" in keys
    r = SD.gather(win.project, "ecg", None, "FC")
    assert sorted(r["columnas"]) == ["Control", "Tratado"]
    assert len(r["columnas"]["Control"]) == 3 and r["unidad"] == "lpm"
    assert np.mean(r["columnas"]["Tratado"]) > np.mean(r["columnas"]["Control"]) + 15
    win.set_workspace("estadistica")

    class _Dlg:
        def result(self):
            return r
    win.stats_page.gather(_Dlg())
    assert win.stats_page.g_y.text() == "FC (lpm)"
    res = win.stats_page.analyze()
    assert res.grupos == ["Control", "Tratado"] and res.p < 0.05
