"""Prueba de estrés: secuencias aleatorias (semilla fija) de acciones de la GUI sin pantalla.

Invariantes: no hay excepciones; los datos originales no cambian; el proyecto guardado se reabre con el
mismo contenido; el número de marcadores y regiones coincide tras guardar y abrir.
"""
import os
import random

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.dsp.transforms import default_params  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt  # noqa: E402

PARAMS = {
    "derivada": [{"method": "minimos_cuadrados", "window": 3, "smooth_ms": 0.0},
                 {"method": "central", "window": 3, "smooth_ms": 0.5}],
    "integral": [{"rule": "rectangulo", "reset": "cada_ciclo"}, {"rule": "trapecio", "reset_s": 0.5}],
    "pasabanda": [{"low_hz": 1.0, "high_hz": 500.0, "order": 2}, {"low_hz": 0.0, "high_hz": 40.0, "order": 4}],
    "basal": [{"method": "mediana"}, {"method": "tendencia", "order": 1}],
    "notch": [{"freq_hz": 60.0, "q": 30.0, "harmonics": 2}],
    "suavizado": [{"method": "savitzky_golay", "window_ms": 1.0, "polyorder": 3}],
    "absoluto": [{}], "invertir": [{}], "escala": [{"factor": 2.0, "offset": -1.0}],
}


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


# EF_ESTRES_SEMILLAS="1-12" y EF_ESTRES_PASOS=150 permiten exploraciones más largas
_S = os.environ.get("EF_ESTRES_SEMILLAS", "1-3").split("-")
SEEDS = list(range(int(_S[0]), int(_S[-1]) + 1))
STEPS = int(os.environ.get("EF_ESTRES_PASOS", "60"))


@pytest.mark.parametrize("seed", SEEDS)
def test_secuencias_aleatorias(app, tmp_path, monkeypatch, seed):
    from efanalyzer.gui import panels
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.io import project_io as P
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(panels.AverageDialog, "exec", lambda self: 0)
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1.5, 2),
                                   amps_neg=(-1, -1, -1), noise_sd=0.01, seed=seed)
    _, e, _ = synthetic_ecg(fs=fs, duration=3.0, hr_bpm=330.0, noise_sd=0.005, seed=seed)
    f = tmp_path / "SINTETICO_estres.txt"
    write_labchart_txt(str(f), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    rng = random.Random(seed)
    win = MainWindow()
    win.add_recordings(I.import_file(str(f)))
    win.add_recordings(I.import_file(str(f)))
    originals = {c.id: c.data.copy() for r in win.project.recordings for c in r.channels}

    def keys():
        return [k for _, k, _ in win.channel_options()]

    def act_derived():
        kind = rng.choice(list(PARAMS))
        p = dict(default_params(kind))
        p.update(rng.choice(PARAMS[kind]))
        win.create_derived(rng.choice(keys()), kind, p)

    def act_detect():
        rec = win.current_recording()
        ev = win.evoked
        ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
        ev.thr.setValue(2.5)
        ev.detect()

    def act_measure():
        ev = win.evoked
        ev.sig.setCurrentIndex(rng.randrange(ev.sig.count()))
        ev.dmethod.setCurrentIndex(rng.randrange(ev.dmethod.count()))
        ev.bmode.setCurrentIndex(rng.choice([0, 2]))
        ev.measure(rng.random() < 0.5)

    def act_ecg():
        g = win.ecg
        g.sig.setCurrentIndex(g.sig.findData(f"orig:{win.current_recording().channels[2].id}"))
        g.preset.setCurrentIndex(rng.randrange(g.preset.count()))
        g.qtc.setCurrentIndex(rng.randrange(g.qtc.count()))
        rng.choice([g.detect, g.qrs, g.twave, g.pwave, g.compute])()

    def act_move_marker():
        ms = win.markers_for_rec()
        if ms:
            m = rng.choice(ms)
            win._on_marker_moved(m.id, m.time + rng.uniform(-0.002, 0.002))

    def act_delete_marker():
        ms = win.markers_for_rec()
        if ms:
            mid = rng.choice(ms).id
            win.remove_markers(lambda m: m.id == mid)

    def act_region():
        a = rng.uniform(0, 2.5)
        win.view.set_x_range(a, a + rng.uniform(0.05, 0.5))
        win.new_region(rng.choice(["analisis", "basal"]))
        if rng.random() < 0.5:
            win.regions_panel.measure(region_id=win.project.regions[-1].id)

    def act_undo():
        win.undo()

    def act_switch():
        win.rec_combo.setCurrentIndex(rng.randrange(win.rec_combo.count()))

    def act_average():
        win.evoked.average()

    def act_label():
        regs = win.regions_for_rec()
        if regs:
            win.regions_panel.label_events_in_region(rng.choice(["20 V", "30 V", ""]), rng.choice(regs).id)
        ms = win.markers_for_rec()
        if ms and rng.random() < 0.5:
            win.label_markers([rng.choice(ms).id], rng.choice(["40 V", "control"]))

    def act_auto():
        win.auto_analyze(show=False)

    def act_note():
        from efanalyzer.core.model import Marker, new_id
        rec = win.current_recording()
        t = rec.t0 + rng.uniform(0, rec.duration)
        win.add_markers([Marker(new_id("mk"), rec.id, t, "nota", None, rng.choice(["fármaco", "lavado", ""]), "manual")])

    def act_dialogs():
        from efanalyzer.gui.tools import InputOutputDialog, TrendDialog, trend_sources
        d = InputOutputDialog(win, win)
        d.close()
        if trend_sources(win):
            tr = TrendDialog(win, win)
            if tr.key.count():
                tr.key.setCurrentIndex(rng.randrange(tr.key.count()))
            tr.close()

    actions = [act_derived, act_detect, act_measure, act_ecg, act_move_marker, act_delete_marker, act_region,
               act_undo, act_switch, act_average, act_label, act_auto, act_note, act_dialogs]
    for step in range(STEPS):
        rng.choice(actions)()
        app.processEvents()
    # invariantes
    for r in win.project.recordings:
        for c in r.channels:
            assert np.array_equal(c.data, originals[c.id])
    path = P.save_project(win.project, str(tmp_path / "estres.efproj"))
    q = P.load_project(path)
    assert len(q.markers) == len(win.project.markers) and len(q.regions) == len(win.project.regions)
    assert len(q.derived) == len(win.project.derived)
    out = tmp_path / "m.xlsx"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    if any(win.project.results.get(k) for k in ("evocados", "ecg", "regiones")):
        win.export_measurements()
        assert out.exists()
    if win.project.results.get("evocados"):
        hoja = win.export_lab_sheet(str(tmp_path / "hoja.xlsx"), {"amplitud": "pico_a_pico"})
        assert os.path.exists(hoja)
    from efanalyzer.io.report import build_report
    assert "<h2>" in build_report(win.project)
    win.project.dirty = False
    win.close()
