"""S100 (S4, puerta G2): informe científico completo y breve con el orden de la misión, índice navegable, calidad
de señal, presión arterial, parámetros, notas, trazabilidad y versión. Datos SINTÉTICOS."""
import re

import numpy as np
import pytest

from efanalyzer.synthetic import bp_signals as B
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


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


def _project(win, tmp_path):
    from efanalyzer.io import importers as I
    fs = 1000.0
    _, e, _ = synthetic_ecg(fs=fs, duration=10.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=3)
    g = B.generate("limpio", "rata", 7, duration=10.0)
    pbp = np.interp(np.arange(e.size) / fs, g["t"], g["p"])
    p = tmp_path / "SINTETICO_ECG_PA.txt"
    write_labchart_txt(str(p), np.arange(e.size) / fs, {"ECG": e, "Presion": pbp}, {"ECG": "mV", "Presion": "mmHg"},
                       fs)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "rata"
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("rata"))
    win.ecg.detect()
    win.ecg.compute(silent=True)
    win.pressure.refresh_channels()
    win.pressure.sig.setCurrentIndex(win.pressure.sig.findText("Presion", flags=__import__(
        "PySide6").QtCore.Qt.MatchFlag.MatchStartsWith))
    win.pressure.analyze(species="rata", ptype="arterial")
    return recs[0].id


def test_informe_completo_orden_e_indice(win, tmp_path):
    rid = _project(win, tmp_path)
    path = win.export_report(str(tmp_path / "inf.html"), anonymize=False)
    txt = open(path, encoding="utf-8").read()
    titles = re.findall(r"<h2>(.*?)</h2>", txt)
    order = ["Identificación del análisis", "Metodología computacional (Métodos y referencias)",
             "Registros y procedencia", "Calidad de señal", "Advertencias", "Parámetros", "Notas",
             "Bitácora y trazabilidad", "Versión del software"]
    pos = [next(i for i, t in enumerate(titles) if t.startswith(o)) for o in order if any(t.startswith(o)
                                                                                         for t in titles)]
    assert pos == sorted(pos), titles
    assert any(t.startswith("Presión arterial") for t in titles)
    assert '<nav class="indice">' in txt and txt.count('<a name="s') == len(titles)
    assert "SEÑALIDOR · INFORME CIENTÍFICO COMPLETO" in txt and rid in txt
    assert "CALIDAD:" in txt and "PAS" in txt
    assert "FC 0,9" in txt  # preguntas pendientes del laboratorio, sin respuesta inventada


def test_pdf_completo_y_breve(win, tmp_path):
    _project(win, tmp_path)
    for modality in ("completo", "breve"):
        path = win.export_report(str(tmp_path / f"inf_{modality}.pdf"), anonymize=False, modality=modality)
        data = open(path, "rb").read()
        assert data.startswith(b"%PDF") and len(data) > 3000
    brief = win.export_report(str(tmp_path / "breve.html"), anonymize=False, modality="breve")
    t = open(brief, encoding="utf-8").read()
    assert "CALIDAD:" in t and "Presión arterial" in t
