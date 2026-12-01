"""E110: el cálculo ECG fuera de la interfaz da exactamente el mismo resultado que el panel. SINTÉTICO."""
import json

import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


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


def _sin_fecha(d):
    # «lectura_estricta» la añade el análisis automático DESPUÉS del cálculo (automation.py) y se pierde al recalcular
    return json.dumps({k: v for k, v in d.items() if k not in ("fecha", "registro", "lectura_estricta")}, sort_keys=True,
                      default=str)


@pytest.mark.parametrize("species,hr", [("rata", 330), ("humano", 72)])
def test_pipeline_igual_al_panel(win, tmp_path, species, hr):
    from efanalyzer.analysis import ecg_pipeline as EP
    from efanalyzer.gui.automation import species_of
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=12.0, hr_bpm=hr, species=species, noise_sd=0.01, seed=4)
    p = tmp_path / "SINTETICO_P.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(str(p))[0]
    rec.experiment["especie"] = species
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    panel = win.active_result("ecg")
    key = panel["senal_clave"]
    y, _u, ch = win.get_signal(key)
    sp, src = species_of(rec, win.project)
    t = win.ecg.stored_target(panel)
    inp = EP.ECGInputs(rec=rec, y=y, key=key, sig_label=panel["senal"], ch_id=ch, cfg=t["cfg"], qtc_formula=t["qtc"],
                       r_markers=win.ecg._r_markers(ch), markers=win.markers_for_rec(), nnx_thresholds=t["nnx"],
                       species=sp, species_source=src, quality_enabled=win.quality_control_enabled(),
                       marker_signature=win.ecg_marker_signature(rec.id, ch),
                       species_warning=win.ecg.species_guard(rec, enforce=False, preset=t["cfg"].preset))
    res, _ = EP.compute_ecg(inp)  # sin memoria de calidad: evaluación completa
    assert _sin_fecha(res) == _sin_fecha(panel)


def test_pipeline_no_importa_qt():
    import ast
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "efanalyzer" / "analysis" / "ecg_pipeline.py").read_text("utf-8")
    names = [a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)]
    assert not any(x.startswith(("PySide", "pyqtgraph")) or ".gui" in x for x in names)


def test_menos_de_dos_r():
    from efanalyzer.analysis import ecg as G
    from efanalyzer.analysis import ecg_pipeline as EP
    with pytest.raises(ValueError):
        EP.compute_ecg(EP.ECGInputs(rec=None, y=np.zeros(10), key="orig:x", sig_label="x", ch_id="x",
                                    cfg=G.ECGConfig(), qtc_formula="ninguna", r_markers=[], markers=[]))
