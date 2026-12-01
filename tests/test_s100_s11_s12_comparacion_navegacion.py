"""S100 (S11 y S12): comparación manual frente a Señalidor (por sujeto, nunca por latido) y navegación en los diez
espacios de la misión. Datos SINTÉTICOS."""
import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


def test_bland_altman_clasico_con_numeros_conocidos():
    from efanalyzer.analysis.agreement import agreement
    manual = [100.0, 102.0, 98.0, 101.0, 99.0, 100.0]
    diffs = [1.0, -1.0, 2.0, 0.0, 1.0, 3.0]
    rows = [{"registro_id": f"rec_{i}", "sujeto": f"S{i}", "especie": "rata", "parametro": "QT", "unidad": "ms",
             "manual": m, "programa": m + d} for i, (m, d) in enumerate(zip(manual, diffs))]
    s = agreement(rows)[0]
    sd = float(np.std(diffs, ddof=1))
    assert s["n_sujetos"] == 6 and s["sesgo_por_registro"] == pytest.approx(np.mean(diffs))
    assert s["loa_inferior"] == pytest.approx(np.mean(diffs) - 1.96 * sd)
    assert s["loa_superior"] == pytest.approx(np.mean(diffs) + 1.96 * sd)
    assert "orientativos" not in s["avisos"]
    # dos registros del mismo sujeto: no cuentan como sujetos independientes
    rows[1]["sujeto"] = "S0"
    s2 = agreement(rows)[0]
    assert s2["n_sujetos"] == 5 and "medidas repetidas" in s2["metodo"]
    assert s2["sesgo_por_sujeto"] == pytest.approx(np.mean([np.mean(diffs[:2])] + diffs[2:]))


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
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


def _add(win, tmp_path, tag, hr, seed, animal, two=False):
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=6.0, hr_bpm=hr, species="rata", noise_sd=0.005, seed=seed)
    ch, un = {"ECG": e}, {"ECG": "mV"}
    if two:
        ch["ECG2"], un["ECG2"] = 0.5 * e, "mV"
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, ch, un, 1000.0)
    recs = I.import_file(str(p))
    recs[0].experiment.update(especie="rata", animal_id=animal)
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    return recs[0].id


def test_navegacion_diez_espacios(win, tmp_path):
    from efanalyzer.gui.main_window import WORKSPACES
    _add(win, tmp_path, "N", 330, 1, "A1")
    labels = [a.text() for a in win.nav.actions()]
    # 1.2.0: «Estadística» después de «Comparación»; los atajos Ctrl+1 … Ctrl+0 de los demás no cambian
    assert labels == ["Datos", "Señal", "ECG", "Presión", "Evocados", "Multicanal", "Resultados", "Comparación",
                      "Estadística", "Exportación", "Ayuda"]
    assert win.ws_actions["ayuda"].shortcut().toString() == "Ctrl+0"
    assert "procesamiento" in win.ws_actions and "Procesamiento" not in labels
    win.project.dirty = False
    for key, _, _ in WORKSPACES + [("procesamiento", "", "")]:
        win.set_workspace(key)
        assert win.workspace == key
    win.set_workspace("comparacion")
    assert win.stack.currentIndex() == 2
    win.set_workspace("ayuda")
    assert win.stack.currentIndex() == 3
    win.set_workspace("presion")
    assert win.right_tabs.tabText(win.right_tabs.currentIndex()) == "Presión"
    win.set_workspace("multicanal")
    assert win.right_tabs.tabText(win.right_tabs.currentIndex()) == "Multicanal"
    assert not win.project.dirty, "cambiar de espacio no modifica el proyecto"


def test_comparacion_por_sujeto_y_exportacion(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a = _add(win, tmp_path, "A", 320, 1, "RATA_1")
    b = _add(win, tmp_path, "B", 340, 2, "RATA_1")
    c = _add(win, tmp_path, "C", 360, 3, "RATA_2")
    pg = win.comparison
    rows = pg.add_rows([a, b, c], ["RR"])
    assert [r["programa"] is not None for r in rows] == [True, True, True]
    for i, r in enumerate(rows):
        r["manual"] = r["programa"] - (1.0 + i)  # el programa mide 1, 2 y 3 ms más
    pg._set_rows(rows)
    stats = pg.compute()
    s = stats[0]
    assert s["n_registros"] == 3 and s["n_sujetos"] == 2
    assert s["sesgo_por_sujeto"] == pytest.approx(np.mean([1.5, 3.0]))
    assert "orientativos" in s["avisos"]
    path = pg.export(str(tmp_path / "comp.xlsx"))
    import openpyxl
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["PARES", "CONCORDANCIA"]
    # en las exportaciones y respetando el alcance
    win.set_recording_in_outputs(b, False)
    t = win.measurement_tables()["comparacion_manual"]
    assert {r["registro_id"] for r in t} == {a, c}
    out = run_export(win, ExportSelection(mode="todos"), ["xlsx"], str(tmp_path / "x"))
    assert "COMPARACION" in openpyxl.load_workbook(out["archivos"][0]).sheetnames


def test_ayuda_y_multicanal(win, tmp_path):
    rid = _add(win, tmp_path, "M", 330, 4, "R", two=True)
    hp = win.help_page
    for i in range(hp.list.count()):
        hp.list.setCurrentRow(i)
        assert hp.text.toPlainText().strip()  # la guía o el aviso de que falta, nunca vacío
    mp = win.multichannel_panel
    mp.refresh_channels()
    assert mp.tree.topLevelItemCount() == 2
    rec = win.project.recording(rid)
    k1, k2 = f"orig:{rec.channels[0].id}", f"orig:{rec.channels[1].id}"
    mp.tree.setCurrentItem(mp.tree.topLevelItem(1))
    mp.sup.setCurrentIndex(mp.sup.findData(k1))
    mp._superpose()
    assert win.ui_channels()["superpuestos"].get(k2) == k1
