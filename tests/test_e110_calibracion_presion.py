"""E110 (misión 7.2): calibración de presión de dos puntos, trazable y sin tocar la señal original. SINTÉTICO."""
import numpy as np
import pytest

from efanalyzer.analysis import bp as BP
from efanalyzer.synthetic import bp_signals as B


def test_calibracion_lineal():
    c = BP.calibration_from_points([(0.1, 0.0), (1.1, 100.0)])
    assert c["ganancia_mmHg_por_unidad"] == pytest.approx(100.0)
    assert c["desplazamiento_mmHg"] == pytest.approx(-10.0)


@pytest.mark.parametrize("pts", [[(1, 0), (1, 100)], [(0, 5), (1, 5)], [(0, 0)], [("a", 0), (1, 1)],
                                 [(0, float("nan")), (1, 1)]])
def test_calibracion_invalida(pts):
    with pytest.raises(ValueError):
        BP.calibration_from_points(pts)


def test_volts_calibrados_dan_lo_mismo_que_mmhg():
    g = B.generate("limpio", "rata", 2001)
    p = g["p"]
    volts = (p + 10.0) / 100.0  # transductor ficticio: 0 V = −10 mmHg, 1 V = 90 mmHg
    ref = BP.analyze(p, g["fs"], 0.0, "mmHg", BP.BPConfig(species="rata"))
    cal = BP.analyze(volts, g["fs"], 0.0, "V", BP.BPConfig(species="rata", extra={
        "calibracion": {"puntos": [[0.0, -10.0], [1.0, 90.0]], "nota": "prueba"}}))
    assert cal["unidad"]["estado"] == "determinada" and "calibrada por el usuario" in cal["unidad"]["nota"]
    assert cal["config"]["extra"]["calibracion"]["puntos"] == [[0.0, -10.0], [1.0, 90.0]]
    for k in ("PAS_media", "PAD_media", "PAM_media", "n_validos"):
        assert cal["resumen"][k] == pytest.approx(ref["resumen"][k], rel=1e-9, abs=1e-9)


def test_sin_calibracion_volts_siguen_sin_calibrar():
    g = B.generate("limpio", "rata", 2001)
    res = BP.analyze(g["p"] / 100.0, g["fs"], 0.0, "V", BP.BPConfig(species="rata"))
    assert res["unidad"]["estado"] == "sin_calibrar" and res["resumen"]["unidad"] == "V"


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def test_panel_guarda_y_aplica_la_calibracion(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.io.project_io import load_project, save_project
    from efanalyzer.synthetic.generators import write_labchart_txt
    g = B.generate("limpio", "rata", 2002)
    f = tmp_path / "SINTETICO_V.txt"
    write_labchart_txt(str(f), g["t"], {"Presion": (g["p"] + 10.0) / 100.0}, {"Presion": "V"}, g["fs"])
    rec = I.import_file(str(f))[0]
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.pressure.refresh_channels()
    win.pressure.sig.setCurrentIndex(win.pressure.sig.findData(f"orig:{rec.channels[0].id}"))
    win.pressure.set_calibration([(0.0, -10.0), (1.0, 90.0)], "manómetro de prueba")
    assert "manómetro de prueba" in win.pressure.cal_lbl.text()
    res = win.pressure.analyze(species="rata", ptype="arterial")
    assert res["resumen"]["unidad"] == "mmHg" and 60 < res["resumen"]["PAM_media"] < 160
    assert any(e.action == "calibrar_presion" for e in win.project.log)
    assert float(np.nanmax(rec.channels[0].data)) < 3.0  # la señal guardada sigue en voltios: no se sobrescribe
    otro = load_project(save_project(win.project, str(tmp_path / "c.efproj")))
    assert list(otro.results["calibracion_presion"].values())[0]["puntos"] == [[0.0, -10.0], [1.0, 90.0]]
    win.pressure.set_calibration(None)
    assert win.pressure.calibration() is None and win.pressure.cal_lbl.text() == "sin calibración"
