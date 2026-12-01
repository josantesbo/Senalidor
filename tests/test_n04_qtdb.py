"""N04: lector WFDB de las herramientas de validación, onda T a 250 Hz (fallo hallado con la QT Database) y QTc
por defecto de cada especie. Datos SINTÉTICOS; la QT Database no se incluye en el repositorio."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import wfdb_lectura as W  # noqa: E402

from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.analysis import profiles as PR  # noqa: E402
from efanalyzer.synthetic.generators import synthetic_ecg  # noqa: E402


def test_formato_212_ida_y_vuelta():
    d = np.array([[0, 1], [-1, 2047], [-2048, 100], [5, -7], [1234, -1234]], dtype=np.int32)
    assert np.array_equal(W.decode_212(W.encode_212(d), 2), d)


def test_anotaciones_mit_ida_y_vuelta_con_skip():
    items = [(10, W.WFON), (15, 1), (20, W.WFOFF), (60, W.TWAVE), (75, W.WFOFF), (5000, W.PWAVE), (70000, 5)]
    assert W.decode_annotations(W.encode_annotations(items)) == items


def test_ondas_desde_anotaciones():
    ann = [(10, W.WFON), (14, W.PWAVE), (18, W.WFOFF), (30, W.WFON), (35, 1), (40, W.WFOFF), (70, W.TWAVE),
           (85, W.WFOFF), (90, W.UWAVE), (95, W.WFOFF)]
    ws = W.waves(ann)
    assert [w["tipo"] for w in ws] == ["P", "QRS", "T"]  # la onda U no es un latido
    assert ws[1] == {"tipo": "QRS", "pico": 35, "inicio": 30, "fin": 40}
    assert ws[2]["inicio"] is None and ws[2]["fin"] == 85


def test_cabecera_sin_comentarios(tmp_path):
    p = tmp_path / "r.hea"
    p.write_text("r 2 250 100\nr.dat 212 200(0) 11 1024 945 -1 0 MLII\nr.dat 212 200 11 1024 9 1 0 V5\n# 69 M\n")
    h = W.read_header(str(p))
    assert h["fs"] == 250.0 and h["n_muestras"] == 100
    assert h["senales"][0]["basal"] == 0 and h["senales"][1]["basal"] == 1024
    assert "69" not in repr(h)  # los comentarios clínicos no se leen


@pytest.mark.parametrize("fs", [250.0, 200.0, 500.0])
def test_onda_t_humana_a_frecuencias_clinicas(fs):
    t, y, _ = synthetic_ecg(fs=fs, duration=10.0, hr_bpm=70.0, species="humano", noise_sd=0.005)
    cfg = G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    q = G.qrs_assisted(y, fs, 0.0, det["indices"], cfg)
    tw = G.t_wave_assisted(y, fs, 0.0, det["indices"], cfg, [b["QRS_inicio"] for b in q], [b["QRS_fin"] for b in q])
    ok = [b for b in tw if b["T_fin"] is not None]
    assert len(ok) >= len(tw) - 2, [b["nota"] for b in tw if b["T_fin"] is None][:3]


def test_qtc_por_defecto_de_cada_especie():
    assert G.QTC_DEFAULT == {"humano": "Fridericia", "rata": "ninguna", "raton": "ninguna"}
    ps = {p["especie"]: p for p in PR.builtin_profiles() if p["tipo_senal"] == "ecg"}
    assert ps["humano"]["paneles"]["ecg"]["qtc"] == "Fridericia"
    assert ps["rata"]["paneles"]["ecg"]["qtc"] == "ninguna" and ps["raton"]["paneles"]["ecg"]["qtc"] == "ninguna"


pytest.importorskip("PySide6")


def test_panel_cambia_qtc_con_la_especie(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    try:
        g = w.ecg
        assert g.qtc.currentData() == "ninguna"  # rata por defecto, como en N03
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        assert g.qtc.currentData() == "Fridericia"
        g.qtc.setCurrentIndex(g.qtc.findData("Bazett"))  # la elección del usuario se guarda y se restaura
        st = g.get_state()
        g.preset.setCurrentIndex(g.preset.findData("rata"))
        assert g.qtc.currentData() == "ninguna"
        g.set_state(st)
        assert g.preset.currentData() == "humano" and g.qtc.currentData() == "Bazett"
    finally:
        w.project.dirty = False
        w.close()
