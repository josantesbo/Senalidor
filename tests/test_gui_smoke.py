"""Prueba de humo de la GUI (sin pantalla) con un registro SINTÉTICO de tres canales.

Ejercita: importación, canales derivados, detección y medición de evocados,
corrección manual por marcador, ECG (R, QRS asistido, RR), región, guardado y apertura.
"""
import json
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield a


@pytest.fixture
def three_channel_file(tmp_path):
    fs = 4000.0
    t, y, stim, truth = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1, 1),
                                       amps_neg=(-1, -1, -1), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=3.0, hr_bpm=300.0, noise_sd=0.005)
    p = tmp_path / "SINTETICO_gui.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    return str(p), truth


def test_flujo_completo(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    path, truth = three_channel_file
    win = MainWindow()
    win.show()
    app.processEvents()
    win.add_recordings(I.import_file(path))
    rec = win.current_recording()
    assert rec is not None and len(win.view.plots) == 3
    stim_id, resp_id, ecg_id = [c.id for c in rec.channels]

    # canales derivados (incluido encadenado)
    win.create_derived(f"orig:{resp_id}", "derivada", {"method": "central", "smooth_ms": 0.0})
    d2 = win.create_derived(f"orig:{resp_id}", "pasabanda", {"low_hz": 1.0, "high_hz": 1000.0, "order": 2})
    d3 = win.create_derived(f"der:{d2.id}", "integral", {"baseline": "ninguna", "baseline_value": 0.0,
                                                         "rectify": False, "reset_s": 0.0})
    assert d3.operations[0].kind == "pasabanda" and d3.operations[1].kind == "integral"
    assert len(win.view.plots) == 6
    assert np.array_equal(rec.channel(resp_id).data, I.import_file(path)[0].channels[1].data)  # original intacto

    # evocados
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{stim_id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    assert len(win.markers_of_kind("evento")) == 3
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{resp_id}"))
    ev.w0.setValue(1.0)
    ev.w1.setValue(15.0)
    ev.measure(use_corrections=False)
    res = win.project.results["evocados"]
    assert len(res["filas"]) == 3
    assert res["filas"][0]["pico_a_pico"]["valor"] == pytest.approx(2.0, abs=0.03)
    assert win.tbl_ev.rowCount() == 3
    # corrección manual: mover el pico positivo del evento 1
    mk = next(m for m in win.project.markers if m.kind == "pico_positivo" and m.group == res["filas"][0]["evento_id"])
    win._on_marker_moved(mk.id, mk.time + 0.0005)
    assert mk.origin == "corregido"
    ev.measure(use_corrections=True)
    r0 = win.project.results["evocados"]["filas"][0]
    assert r0["pico_positivo"]["estado"] == "corregida_manual"
    assert r0["latencia_pico_positivo"]["valor"] == pytest.approx(4.5, abs=0.26)

    # ECG
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ecg_id}"))
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.detect()
    n_r = len(win.markers_of_kind("R"))
    assert 13 <= n_r <= 15  # 300 lpm en ~2,7 s útiles
    g.qrs()
    assert any(m.kind == "QRS_inicio" for m in win.project.markers)
    ecg = win.project.results["ecg"]
    assert ecg["resumen"]["fc_media_lpm"] == pytest.approx(300, abs=2)
    assert all(r["QT"]["estado"] == "no_disponible" for r in ecg["filas"])  # sin T_fin no hay QT
    g.twave()
    ecg = win.project.results["ecg"]
    qt = [r["QT"] for r in ecg["filas"] if r["QT"]["valor"] is not None]
    assert len(qt) >= len(ecg["filas"]) - 2
    assert all(q["estado"] == "pendiente_revision" for q in qt)
    # modelo rata: QRS_inicio ≈ R−10 ms y fin de T analítico = R + 35 + 2·7 ms → QT ≈ 59 ms
    assert np.median([q["valor"] for q in qt]) == pytest.approx(59.0, abs=3.0)
    assert all(r["PR_PQ"]["valor"] is None for r in ecg["filas"])  # sin P_inicio no hay PR
    g.pwave()
    pr = [r["PR_PQ"] for r in win.project.results["ecg"]["filas"] if r["PR_PQ"]["valor"] is not None]
    assert len(pr) >= len(ecg["filas"]) - 2 and all(p["estado"] == "pendiente_revision" for p in pr)
    # modelo rata: P_inicio analítico = R − 35 − 2·4 ms; QRS_inicio asistido ≈ R − 10 ms → PR ≈ 33 ms
    assert np.median([p["valor"] for p in pr]) == pytest.approx(33.0, abs=3.0)

    # región
    win.view.set_x_range(0.4, 0.6)
    win.new_region("analisis")
    rid = win.project.regions[-1].id
    win.regions_panel.sig.setCurrentIndex(win.regions_panel.sig.findData(f"orig:{resp_id}"))
    win.regions_panel.measure(region_id=rid)
    assert win.project.results["regiones"]["filas"]

    # guardar (con estado de paneles) y abrir
    ev.thr.setValue(2.25)
    g.rel.setValue(0.33)
    win.project.path = str(tmp_path / "gui_proj.efproj")
    assert win.save_project()
    out = win.project.path
    ev.thr.setValue(9.0)
    g.rel.setValue(0.9)
    win.open_project(out)
    assert win.evoked.thr.value() == pytest.approx(2.25)
    assert win.ecg.rel.value() == pytest.approx(0.33)
    assert win.ecg.sig.currentData() == f"orig:{ecg_id}"
    assert len(win.project.derived) == 3
    assert len(win.project.markers) >= n_r
    assert win.tbl_ev.rowCount() == 3
    shot = os.environ.get("EF_SCREENSHOT")
    if shot:
        win.resize(1500, 920)
        app.processEvents()
        win.grab().save(shot)
    win.project.dirty = False
    win.close()


def test_run_busy_hilo(app, tmp_path, monkeypatch):
    import time
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    win = MainWindow()
    assert win.run_busy(lambda a: (time.sleep(0.8), a * 2)[1], "prueba", 21) == 42

    def boom():
        time.sleep(0.5)
        raise ValueError("fallo controlado")
    with pytest.raises(ValueError, match="controlado"):
        win.run_busy(boom, "prueba")
    win.close()


def test_dialogo_promedio(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.panels import AverageDialog
    from efanalyzer.analysis import evoked as E
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    cfg = ev.config()
    ep = E.epochs(rec.channels[1].data, rec.fs, rec.t0, [m.time for m in win.markers_of_kind("evento")], 10, 20)
    dlg = AverageDialog(win, ep, cfg, "mV", "Respuesta", rec.fs, win)
    dlg.measure()
    row = win.project.results["evocados_promedio"]["filas"][0]
    assert row["n_respuestas"]["valor"] == 3
    assert row["pico_a_pico"]["valor"] == pytest.approx(2.0, abs=0.03)
    dlg.close()
    win.project.dirty = False
    win.close()


def test_cursores_y_espectro(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.tools import SpectrumDialog
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    win.view.set_x_range(0.0, 3.0)
    win.a_cursors.setChecked(True)
    assert win.view.cursor_positions() == pytest.approx((1.0, 2.0), abs=1e-6)
    assert "Δt = 1000.0000 ms" in win.cursor_ab.text()
    win.refresh_view()  # recrear filas conserva los cursores
    assert len(win.view._cursors) == 2 * len(win.view.plots)
    win.a_cursors.setChecked(False)
    assert win.view.cursor_positions() is None and win.view._cursors == []
    dlg = SpectrumDialog(win, win)
    ecg_key = f"orig:{win.current_recording().channels[2].id}"
    dlg.sig.setCurrentIndex(dlg.sig.findData(ecg_key))
    dlg.rng.setCurrentIndex(dlg.rng.findData("todo"))
    dlg.compute()
    f, p, unit, a, b = dlg.result
    assert unit == "mV" and f[1] - f[0] == pytest.approx(1.0)
    # ECG a 300 lpm: la fundamental del ritmo es 5 Hz; debe haber potencia en armónicos de 5 Hz
    k5 = int(np.argmin(np.abs(f - 5.0)))
    assert p[k5] > 10 * np.median(p)
    dlg.close()
    win.project.dirty = False
    win.close()


def test_deshacer(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)  # elimina y crea marcadores: un solo paso
    n_after = len(win.project.markers)
    assert n_after == 3 + 3 * 4
    mk = next(m for m in win.project.markers if m.kind == "pico_positivo")
    t_old = mk.time
    win._on_marker_moved(mk.id, t_old + 0.001)
    win.undo()  # deshace el movimiento
    mk2 = next(m for m in win.project.markers if m.id == mk.id)
    assert mk2.time == t_old and mk2.origin == "automatico"
    win.undo()  # deshace la medición
    assert len(win.project.markers) == 3
    win.undo()  # deshace la detección
    assert win.project.markers == []
    win.create_derived(f"orig:{rec.channels[1].id}", "absoluto", {})
    assert len(win.project.derived) == 1
    win.undo()
    assert win.project.derived == [] and len(win.view.plots) == 3
    win.project.dirty = False
    win.close()


def test_revision_rr_atipico(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.synthetic.generators import write_labchart_txt
    fs = 2000.0
    t, e, tr = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=300.0, noise_sd=0.005)
    # quitar un latido (pausa): su RR siguiente será ~2x la mediana → atípico
    from efanalyzer.synthetic.generators import add_gaussian
    r_del = tr["r_times_s"][10]
    for dt, sg, a in ((-0.035, 0.004, 0.10), (-0.006, 0.0018, -0.12), (0.0, 0.0025, 1.0),
                      (0.006, 0.0018, -0.30), (0.035, 0.007, 0.25)):
        add_gaussian(e, fs, r_del + dt, sg, -a)
    p = tmp_path / "SINTETICO_pausa.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    win = MainWindow()
    win.add_recordings(I.import_file(str(p)))
    g = win.ecg
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.detect()
    rows = win.review_rows()
    assert len(rows) == 1
    win.view.set_x_range(0.0, 1.0)
    win.goto_review(+1)
    a, b = win.view.x_range()
    t_r = win.project.results["ecg"]["filas"][rows[0]]["t_R"]["valor"]
    assert a < t_r < b and t_r == pytest.approx(tr["r_times_s"][11], abs=0.002)
    win.project.dirty = False
    win.close()


def test_evocados_todas_las_senales_y_exportacion(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io.export import export_measurements
    import openpyxl
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    rec = win.current_recording()
    # declarar también el canal ECG como electrofisiología para tener 2 señales EF
    sha = rec.channels[2].sha256
    win.edit_channel_meta(rec.channels[2].id, "ECG como EF", "mV", "electrofisiologia")
    assert rec.channels[2].sha256 == sha and rec.channels[2].role == "electrofisiologia"
    assert win.project.log[-1].action == "editar_metadatos_canal"
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.measure_all()
    per = win.project.results["evocados_por_senal"]
    assert len(per) == 2
    summ = win._export_summary()
    assert any(k.endswith("· pico_a_pico") for k in summ)
    out = export_measurements(str(tmp_path / "m.xlsx"), {"evocados": [
        {"senal": s, **row} for s, r in per.items() for row in r["filas"]]}, {"x": "y"}, summ)
    ws = openpyxl.load_workbook(out[0])["evocados"]
    assert ws.max_row == 1 + 2 * 3 and ws.cell(1, 1).value == "senal"
    win.project.dirty = False
    win.close()


def test_region_eventos_y_quitar_registro(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    win.add_recordings(I.import_file(path))
    assert len(win.project.recordings) == 2
    rec = win.current_recording()
    win.view.set_x_range(1.0, 2.0)
    win.new_region("analisis")  # región [1.4, 1.6] s: contiene el evento de 1.5 s
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.only_region.setChecked(True)
    ev.detect()
    ts = [m.time for m in win.markers_of_kind("evento")]
    assert ts == [pytest.approx(1.5, abs=1e-3)]
    win.remove_recording(rec.id)
    assert len(win.project.recordings) == 1 and win.rec_id != rec.id
    assert all(m.recording_id != rec.id for m in win.project.markers)
    assert os.path.isfile(path)
    win.project.dirty = False
    win.close()


def test_tendencia(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.tools import TrendDialog, trend_series
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    win = MainWindow()
    win.open_project(os.path.join(root, "datos_sinteticos", "SINTETICO_demo.efproj"))
    dlg = TrendDialog(win, win)
    assert dlg.key.currentData() == "pico_a_pico"
    t, v, st = trend_series(win.project.results["evocados"]["filas"], "pico_a_pico", "t_evento_s")
    assert t.size == 5 and np.allclose(v, 2.0, atol=0.1)
    dlg.table.setCurrentIndex(next(i for i in range(dlg.table.count()) if dlg.table.itemText(i).startswith("ECG")))
    assert dlg.key.currentData() == "RR"
    t, v, st = trend_series(win.project.results["ecg"]["filas"], "RR", "t_R")
    assert np.allclose(v, 200.0, atol=1.0)
    dlg.close()
    win.project.dirty = False
    win.close()


def test_plantilla(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    win.evoked.w1.setValue(33.0)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
    win.ecg.rel.setValue(0.55)
    tpl = json.loads(json.dumps(win.template_state()))
    sig_before = win.evoked.sig.currentData()
    win.evoked.w1.setValue(5.0)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("rata"))
    win.apply_template(tpl)
    assert win.evoked.w1.value() == 33.0 and win.ecg.preset.currentData() == "humano"
    assert win.ecg.rel.value() == pytest.approx(0.55) and win.ecg.refr.value() == pytest.approx(250.0)
    assert win.evoked.sig.currentData() == sig_before
    with pytest.raises(ValueError):
        win.apply_template({"x": 1})
    win.project.dirty = False
    win.close()


def test_lote_todos_los_registros(app, three_channel_file, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    path, truth = three_channel_file
    win = MainWindow()
    win.add_recordings(I.import_file(path))
    win.add_recordings(I.import_file(path))
    win.project.recordings[1].name = "bloque B"
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    done = win.run_on_all_recordings("evocados")
    assert len(done) == 2 and len(win.project.results["evocados_por_senal"]) == 2
    assert win.rec_id == rec.id
    for r in win.project.recordings:
        assert len([m for m in win.project.markers if m.recording_id == r.id and m.kind == "evento"]) == 3
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[2].id}"))
    assert len(win.run_on_all_recordings("ecg")) == 2
    assert len(win.project.results["ecg_por_registro"]) == 2
    summ = win._export_summary()
    assert sum(1 for k in summ if k.startswith("ECG ") and k.endswith("fc_media_lpm")) == 2
    win.undo()  # deshace el lote de ECG completo
    assert not [m for m in win.project.markers if m.kind == "R"]
    win.project.dirty = False
    win.close()


def test_run_busy_cancelable_pasa_evento(app, tmp_path, monkeypatch):
    import time
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    win = MainWindow()

    def tarea(n, progress=None, cancel=None):
        for i in range(n):
            progress(i / n)
            time.sleep(0.05)
        return cancel is not None

    assert win.run_busy(tarea, "prueba", 12, cancellable=True) is True
    win.close()
