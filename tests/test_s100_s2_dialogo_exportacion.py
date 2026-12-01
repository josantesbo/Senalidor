"""S100 (S2, puerta G2): diálogo «Exportar resultados» sin ambigüedad sobre qué registros entran.

Lista Seleccionar · Registro · ID · Especie · Canales · Estado; modos actual, seleccionados y todos; resumen previo;
excluidos deshabilitados; módulos sin resultados deshabilitados; exportación real a una carpeta temporal.
Solo datos SINTÉTICOS.
"""
import os

import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setattr(MB, "question", staticmethod(lambda *a, **kw: MB.StandardButton.Yes))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _add(win, tmp_path, tag, hr, seed, name):
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=5.0, hr_bpm=hr, species="rata", noise_sd=0.005, seed=seed)
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "rata"
    recs[0].name = name
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    return recs[0].id


def test_dialogo_modos_resumen_y_exportacion(win, tmp_path):
    from efanalyzer.gui.export_wizard import ExportDialog
    a = _add(win, tmp_path, "A", 330, 1, "PRIMERO")
    b = _add(win, tmp_path, "B", 350, 2, "SEGUNDO")
    c = _add(win, tmp_path, "C", 370, 3, "TERCERO")
    win.set_recording_in_outputs(c, False)
    win.rec_id = b
    win.refresh_all()
    dlg = ExportDialog(win)
    try:
        assert dlg.table.rowCount() == 3
        assert [dlg.table.horizontalHeaderItem(j).text() for j in range(1, 6)] == \
            ["Registro", "ID", "Especie", "Canales", "Estado"]
        ids = [dlg.table.item(i, 2).text() for i in range(3)]
        assert ids == [a, b, c]
        # el excluido está deshabilitado y lo dice
        assert "excluido" in dlg.table.item(2, 5).text()
        # por defecto, el registro actual (B), nunca el primero importado
        assert dlg.mode() == "actual"
        assert dlg.summary.text().startswith("<b>Se exportará 1 registro")
        assert "SEGUNDO" in dlg.summary.text() and "PRIMERO" not in dlg.summary.text()
        assert dlg.base.text().startswith("SEGUNDO")
        # la presión no tiene resultados: su casilla está deshabilitada
        assert not dlg.mod_checks["presion"].isEnabled() and dlg.mod_checks["ecg"].isEnabled()
        dlg.set_checked([a, b])
        assert dlg.mode() == "seleccionados"
        assert dlg.summary.text().startswith("<b>Se exportarán 2 registros")
        dlg.r_all.setChecked(True)
        dlg._mode_changed()
        sel = dlg.selection(validate=True)
        assert sel.recording_ids == (a, b)  # «todos» sin el excluido
        for k, chk in dlg.fmt_checks.items():
            chk.setChecked(k in ("xlsx", "csv"))
        dlg.r_actual.setChecked(True)
        dlg._mode_changed()
        res = dlg.do_export(str(tmp_path / "salida"))
        assert res and not res["errores"], res
        assert all(os.path.isfile(f) for f in res["archivos"])
        xlsx = next(f for f in res["archivos"] if f.endswith(".xlsx"))
        assert os.path.basename(xlsx).startswith("SEGUNDO")
        import openpyxl
        wb = openpyxl.load_workbook(xlsx)
        txt = "\n".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)
        assert b in txt and a not in txt and "PRIMERO" not in txt and "TERCERO" not in txt
        assert dlg.b_open.isEnabled()
    finally:
        dlg.close()
        dlg.deleteLater()


def test_vista_previa_lleva_registro_id(win, tmp_path):
    from efanalyzer.gui.export_wizard import ExportDialog
    a = _add(win, tmp_path, "A", 330, 1, "UNO")
    dlg = ExportDialog(win)
    try:
        dlg.preview_box.setChecked(True)
        assert dlg.preview.rowCount() > 0
        assert dlg.preview.horizontalHeaderItem(0).text() == "registro_id"
        assert dlg.preview.item(0, 0).text() == a
    finally:
        dlg.close()
        dlg.deleteLater()


def test_seleccion_vacia_no_exporta(win, tmp_path):
    from efanalyzer.gui.export_wizard import ExportDialog
    _add(win, tmp_path, "A", 330, 1, "UNO")
    _add(win, tmp_path, "B", 340, 2, "DOS")
    dlg = ExportDialog(win)
    try:
        dlg.set_checked([])
        assert "No se puede exportar" in dlg.summary.text()
        assert not dlg.b_export.isEnabled()
        assert dlg.do_export(str(tmp_path / "x")) is None
    finally:
        dlg.close()
        dlg.deleteLater()
