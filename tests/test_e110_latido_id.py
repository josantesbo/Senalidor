"""E110 (misión 5.2): cada latido lleva el id de su marcador R, estable al corregir y al guardar y reabrir. SINTÉTICO."""
import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.ecg.auto.setChecked(True)
    yield w
    w.project.dirty = False
    w.close()


def test_latido_id_estable(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.io.project_io import load_project, save_project
    _, e, _ = synthetic_ecg(fs=1000.0, duration=8.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=3)
    p = tmp_path / "SINTETICO_L.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(str(p))[0]
    rec.experiment["especie"] = "rata"
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    rows = win.active_result("ecg")["filas"]
    rs = sorted((m for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id), key=lambda m: m.time)
    assert [r["latido_id"] for r in rows] == [m.id for m in rs]
    antes = [r["latido_id"] for r in rows]
    m = rs[10]
    win._on_marker_moved(m.id, m.time + 0.002)
    assert [r["latido_id"] for r in win.active_result("ecg")["filas"]] == antes
    fila = next(r for r in win.active_result("ecg")["filas"] if r["latido_id"] == m.id)
    assert fila["t_R"]["valor"] == pytest.approx(m.time)
    otro = load_project(save_project(win.project, str(tmp_path / "x.efproj")))
    res = next(v for v in otro.results["ecg_por_registro"].values() if v["recording_id"] == rec.id)
    assert [r["latido_id"] for r in res["filas"]] == antes
