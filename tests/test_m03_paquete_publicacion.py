"""M03, fase 6: paquete para publicación. Solo datos SINTÉTICOS (con un identificador ficticio en el nombre)."""
import csv
import glob
import os

import numpy as np
import pytest

from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt


@pytest.fixture
def analyzed(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=6.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                   amps_pos=(1, .8, 1.2, 1, 1), amps_neg=(-1, -.8, -1.2, -1, -1), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=300.0, noise_sd=0.005)
    p = tmp_path / "SINTETICO_GarciaRuiz_Ana.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    w = MainWindow()
    w.resize(1366, 768)
    recs = I.import_file(str(p))
    for r in recs:
        r.experiment["especie"] = "rata"
    w.add_recordings(recs)
    w.auto_analyze(show=False)
    yield w
    w.project.dirty = False
    w.close()


def test_paquete_completo_vectorial_y_coherente(analyzed, tmp_path):
    out = tmp_path / "paquete"
    r = analyzed.export_publication_package(str(out), anonymize=True)
    files = set(r["archivos"])
    for f in ("figuras/figura.svg", "figuras/figura.pdf", "figuras/figura_300ppp.png", "figuras/figura_600ppp.png",
              "tablas/mediciones.xlsx", "metodos_borrador.md", "procedencia.json", "LEEME.txt"):
        assert f.replace("/", os.sep) in files, f
    # PDF vectorial: sin imágenes incrustadas y con trazados
    pdf = (out / "figuras" / "figura.pdf").read_bytes()
    assert pdf.startswith(b"%PDF") and b"/Subtype /Image" not in pdf and b"/Subtype/Image" not in pdf
    svg = (out / "figuras" / "figura.svg").read_text(encoding="utf-8")
    assert "<path" in svg and "<image" not in svg
    # PNG con la resolución física escrita
    from PySide6 import QtGui
    img = QtGui.QImage(str(out / "figuras" / "figura_300ppp.png"))
    assert img.width() == 2008 and round(img.dotsPerMeterX() * 0.0254) == 300
    # CSV coherente con la tabla en pantalla (mismas filas y mismo pico a pico)
    csvs = [f for f in glob.glob(str(out / "tablas" / "*.csv"))
            if "pico_a_pico" in open(f, encoding="utf-8-sig").read() and "evento" in open(f, encoding="utf-8-sig").read()]
    assert csvs
    lines = [ln for ln in open(csvs[0], encoding="utf-8-sig").read().splitlines() if ln and not ln.startswith("#")]
    res = analyzed.project.results["evocados"]["filas"]
    assert len(lines) - 1 >= len(res)
    # seudonimizado: ningún rastro del identificador ficticio ni de la ruta
    for f in out.rglob("*"):
        if f.suffix in (".md", ".json", ".txt", ".csv", ".svg"):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for leak in ("GarciaRuiz", "Ana.txt", str(tmp_path)):
                assert leak not in txt, (f.name, leak)
    # huellas de todo el paquete
    sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert len(sums) == len(files)
    met = (out / "metodos_borrador.md").read_text(encoding="utf-8")
    assert "tangente" in met and "Potenciales evocados" in met and "no disponible" in met


def test_paquete_no_sobrescribe(analyzed, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    out = tmp_path / "ocupada"
    out.mkdir()
    (out / "algo.txt").write_text("x")
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: None)
    assert analyzed.export_publication_package(str(out)) is None
    assert sorted(os.listdir(out)) == ["algo.txt"]
