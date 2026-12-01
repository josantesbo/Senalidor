"""E110: datos de figuras con el sujeto como unidad y generador de figuras. SINTÉTICO.

La exportación para Kubios se retiró en 1.1.0 por decisión del dueño (no hay acceso a una copia de Kubios para
comprobarla); una prueba impide que vuelva sin querer.
"""
import csv
import math

import numpy as np
import pytest

from efanalyzer.analysis import figure_data as FD
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


def _items(rr, nn):
    t, out = 0.0, []
    for i, (v, k) in enumerate(zip(rr, nn), 1):
        out.append({"i": i, "t_inicio_s": t, "t_fin_s": t + v / 1000.0, "rr_ms": v, "nn": k})
        t += v / 1000.0
    return out


def test_kubios_retirado():
    import importlib.util
    import os
    from efanalyzer.gui import help_page
    from efanalyzer.gui.main_window import MainWindow
    assert importlib.util.find_spec("efanalyzer.io.kubios") is None
    assert not any("KUBIOS" in rel.upper() for _, rel in help_page.GUIDES)
    assert not hasattr(MainWindow, "export_kubios")
    assert not os.path.exists(os.path.join(help_page.docs_dir(), "guias", "GUIA_KUBIOS.md"))


def test_poincare_solo_pares_sucesivos_y_sd1_sd2_conocidos():
    rr = [100.0, 110.0, 100.0, 110.0, 100.0, 400.0, 100.0, 110.0]
    nn = [True] * 5 + [False] + [True] * 2
    d = FD.poincare({"hrv": {"intervalos": _items(rr, nn)}})
    assert d["n_pares"] == 5  # ningún par toca el RR que no es NN
    x, y = d["x"], d["y"]
    assert d["SD1_ms"] == pytest.approx(math.sqrt(np.var(x - y, ddof=1) / 2))
    assert d["SD2_ms"] == pytest.approx(math.sqrt(np.var(x + y, ddof=1) / 2))


def test_jerarquia_cuenta_sujetos_no_registros():
    rows = [{"grupo": "control", "sujeto": f"R{k}", "registro_id": f"r{k}{j}", "valor": 100.0 + k + j}
            for k in range(3) for j in range(4)]
    rows += [{"grupo": "tratado", "sujeto": "", "registro_id": "x1", "valor": 90.0},
             {"grupo": "tratado", "sujeto": "T1", "registro_id": "x2", "valor": 80.0}]
    g = {d["grupo"]: d for d in FD.hierarchical(rows)}
    assert g["control"]["n_sujetos"] == 3 and g["control"]["n_registros"] == 12
    assert g["control"]["sujetos"]["R0"] == pytest.approx(np.mean([100, 101, 102, 103]))
    assert g["control"]["media"] == pytest.approx(np.mean([101.5, 102.5, 103.5]))
    lo, hi = g["control"]["ic95"]
    assert lo < g["control"]["media"] < hi
    assert g["tratado"]["n_sujetos"] == 2 and g["tratado"]["sujetos_sin_identificar"] == 1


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
    yield w
    w.project.dirty = False
    w.close()


def _add(w, tmp_path, tag, seed, grupo, sujeto):
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=10.0, hr_bpm=330 + 10 * seed, species="rata", noise_sd=0.005,
                            rr_jitter_ms=3.0, seed=seed)
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(str(p))[0]
    rec.experiment.update(especie="rata", animal_id=sujeto, grupo=grupo)
    w.add_recordings([rec])
    w.rec_id = rec.id
    w.refresh_all(reset_view=True)
    w.auto_analyze(show=False, ask_species=False)
    return rec


def test_generador_de_figuras(win, tmp_path):
    from efanalyzer.gui.figures_dialog import FiguresDialog
    for k, (g, s) in enumerate((("control", "A"), ("control", "A"), ("control", "B"), ("tratado", "C"))):
        _add(win, tmp_path, f"F{k}", k + 1, g, s)
    d = FiguresDialog(win)
    for i, (kind, _) in enumerate((("tacograma", 0), ("poincare", 0))):
        d.kind.setCurrentIndex(d.kind.findData(kind))
        files = d.export(str(tmp_path / f"fig_{kind}.png"))
        assert files and all((tmp_path / f.split("\\")[-1].split("/")[-1]).exists() for f in files)
        assert "<svg" in open(files[1], encoding="utf-8").read()
    d.kind.setCurrentIndex(d.kind.findData("grupos"))
    d.var.setCurrentIndex(d.var.findData("RR medio"))
    assert "control: n = 2 sujetos (3 registros)" in d.note.text() and "tratado: n = 1 sujetos" in d.note.text()
    assert "Sin valor p" in d.note.text()
    files = d.export(str(tmp_path / "fig_grupos.png"))
    with open(files[2], encoding="utf-8-sig") as fh:
        assert len(list(csv.reader(fh))) == 5
    d.close()
