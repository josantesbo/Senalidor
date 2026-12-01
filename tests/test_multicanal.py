"""Número variable de canales (1 a 32), presentación de canales y registros con distinta frecuencia.
Datos SINTÉTICOS."""
import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.core import sync as S  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, write_labchart_txt  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.project.dirty = False
    w.close()


def _file(tmp_path, n_ch, fs=4000.0, duration=2.0, name=None):
    t, y, stim, _ = biphasic_train(fs=fs, duration=duration, event_times=(0.5, 1.5), amps_pos=(1, 1),
                                   amps_neg=(-1, -1), noise_sd=0.005)
    cols, units = {}, {}
    rng = np.random.default_rng(n_ch)
    if n_ch >= 2:
        cols["Estimulo"], units["Estimulo"] = stim, "V"
    for k in range(n_ch - len(cols)):
        nm = f"EF{k + 1:02d}"
        cols[nm] = y * (0.5 + 0.1 * k) + rng.normal(0, 0.003, y.size)
        units[nm] = "mV"
    p = tmp_path / (name or f"SINTETICO_{n_ch}canales.txt")
    write_labchart_txt(str(p), t, cols, units, fs)
    return str(p)


@pytest.mark.parametrize("n", [1, 2, 3, 8, 16, 32])
def test_importar_mostrar_y_medir_n_canales(win, tmp_path, n, app):
    path = _file(tmp_path, n)
    win.add_recordings(I.import_file(path))
    rec = win.current_recording()
    assert len(rec.channels) == n
    assert len(win.view.plots) == n
    if n > 1:
        assert win.view.glw.minimumHeight() >= n * win.view.min_row_height  # paneles legibles: se desplaza
    # derivado desde el ÚLTIMO canal (no solo desde el primero)
    last = rec.channels[-1]
    d = win.create_derived(f"orig:{last.id}", "derivada", {"method": "central", "smooth_ms": 0.0})
    assert d.source_channel_id == last.id and len(win.view.plots) == n + 1
    # ocultar la mitad de los canales
    for c in rec.channels[: n // 2]:
        win.hidden.add(f"orig:{c.id}")
    win.refresh_view()
    assert len(win.view.plots) == n - n // 2 + 1
    win.hidden.clear()
    win.refresh_view()
    if n >= 2:
        ev = win.evoked
        ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
        ev.thr.setValue(2.5)
        ev.detect()
        assert len(win.markers_of_kind("evento")) == 2
        ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{last.id}"))
        ev.w0.setValue(1.0)
        ev.w1.setValue(15.0)
        ev.measure(use_corrections=False)
        res = win.project.results["evocados"]
        assert len(res["filas"]) == 2 and res["senal_clave"] == f"orig:{last.id}"
        win.tbl_ev.selectRow(0)
        i = win.view.overlay_trace_index()
        assert win.view.traces[i].key == f"orig:{last.id}"


def test_color_orden_y_superposicion(win, tmp_path, app):
    win.add_recordings(I.import_file(_file(tmp_path, 4)))
    rec = win.current_recording()
    keys = [f"orig:{c.id}" for c in rec.channels]
    win.set_channel_color(keys[2], "#ff0000")
    assert next(tr for tr in win.view.traces if tr.key == keys[2]).color == "#ff0000"
    win.move_channel(keys[3], -3)
    assert [tr.key for tr in win.view.traces][0] == keys[3]
    # superponer EF02 en EF01 (mV con mV); el estímulo (V) también es tensión: compatible
    assert win.superpose(keys[2], keys[1])
    assert len(win.view.plots) == 3
    host = next(tr for tr in win.view.traces if tr.key == keys[1])
    assert len(host.extras) == 1
    # un canal superpuesto no puede alojar otros
    assert not win.superpose(keys[3], keys[2])
    assert not win.superpose(keys[1], keys[0])  # keys[1] aloja a keys[2]
    win.superpose(keys[2], None)
    assert len(win.view.plots) == 4
    # se guarda con el proyecto
    from efanalyzer.io import project_io as P
    out = str(tmp_path / "p.efproj")
    P.save_project(win.project, out)
    q = P.load_project(out)
    assert q.results["ui_canales"]["props"][keys[2]]["color"] == "#ff0000"
    win.reset_channel_layout()
    assert [tr.key for tr in win.view.traces] == keys


def test_superponer_unidades_incompatibles(win, tmp_path, app):
    win.add_recordings(I.import_file(_file(tmp_path, 3)))
    rec = win.current_recording()
    ef = rec.channels[1]
    d = win.create_derived(f"orig:{ef.id}", "derivada", {"method": "central", "smooth_ms": 0.0})  # mV/s
    assert not win.superpose(f"der:{d.id}", f"orig:{ef.id}")


def test_registros_con_distinta_frecuencia_se_ven_juntos_sin_remuestrear(win, tmp_path, app, monkeypatch):
    a = I.import_file(_file(tmp_path, 2, fs=4000.0, name="SINTETICO_a.txt"))
    b = I.import_file(_file(tmp_path, 3, fs=1000.0, duration=3.0, name="SINTETICO_b.txt"))
    win.add_recordings(a + b)
    ra, rb = win.project.recordings
    win.rec_id = ra.id
    win.refresh_all()
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: avisos.append(a[2]))
    win.set_synchronized(rb.id, True)
    assert avisos and "sin remuestrear" in avisos[0]  # archivos distintos sin fecha común: avisa
    ext = [tr for tr in win.view.traces if tr.key.startswith("ext:")]
    assert len(ext) == 3
    assert ext[0].t.size == rb.n_samples and ext[0].y is rb.channels[0].data  # sus propias muestras
    assert ext[0].t[1] - ext[0].t[0] == pytest.approx(1 / 1000.0)
    # lectura de cursores con el eje de cada traza
    k, v = ext[0].value_at(2.5)
    assert k == 2500 and v == rb.channels[0].data[2500]
    assert ext[0].value_at(10.0) is None
    # los marcadores no se ponen sobre canales de otro registro
    win.a_marker.setChecked(True)
    n = len(win.project.markers)
    win._on_plot_clicked(1.0, ext[0].key)
    assert len(win.project.markers) == n
    win.a_marker.setChecked(False)
    win.set_synchronized(rb.id, False)
    assert not [tr for tr in win.view.traces if tr.key.startswith("ext:")]


def test_info_de_sincronizacion():
    from efanalyzer.core.model import Channel, Recording, SourceInfo
    def rec(rid, path="", sha="", block=0, stamp=None):
        md = {"ExcelDateTime": ["1", stamp]} if stamp else {}
        return Recording(rid, rid, 1000.0, 0.0, [Channel("c", "c", "mV", np.zeros(10))],
                         SourceInfo(path=path, sha256=sha, block_index=block, metadata=md))
    a = rec("a", "x.txt", "h", 0, "26/10/2026 10:00:00.000")
    assert S.sync_info(a, rec("b", "x.txt", "h", 1))["comparable"] is False
    assert S.sync_info(a, rec("c", "y.txt", "k", 0, "26/10/2026 10:00:00.500"))["comparable"] is True
    assert S.sync_info(a, rec("d", "y.txt", "k", 0, "26/10/2026 11:00:00.000"))["comparable"] is False
    assert S.sync_info(a, rec("e", "z.txt", "m"))["comparable"] is None
    assert S.compatible_units("mV", "µV") and S.compatible_units("V", "mV")
    assert not S.compatible_units("mV", "mV/s") and not S.compatible_units("mV", "lpm")
    assert S.compatible_units("lpm", "lpm")
    assert S.no_cycles({"a": "b", "b": "c"}) and not S.no_cycles({"a": "b", "b": "a"})


def test_copiar_eventos_de_otro_registro(win, tmp_path, app, monkeypatch):
    a = I.import_file(_file(tmp_path, 2, fs=4000.0, name="SINTETICO_ca.txt"))
    b = I.import_file(_file(tmp_path, 2, fs=1000.0, duration=1.0, name="SINTETICO_cb.txt"))
    win.add_recordings(a + b)
    ra, rb = win.project.recordings
    win.rec_id = rb.id
    win.refresh_all()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rb.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    assert len(win.markers_of_kind("evento")) == 1  # 1 s de registro: solo el estímulo de 0,5 s
    win.rec_id = ra.id
    win.refresh_all()
    # sin fecha de exportación común: pide conformidad
    asked = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: asked.append(1) or QtWidgets.QMessageBox.StandardButton.No)
    assert win.copy_events_from(rb.id) == 0 and asked
    n = win.copy_events_from(rb.id, confirm=True)
    assert n == 1
    m = [m for m in win.markers_of_kind("evento") if m.origin == "importado"]
    assert len(m) == 1 and abs(m[0].time - 0.5) < 0.01
    # bloques del mismo archivo: no se copian
    rb.source.path, rb.source.sha256, rb.source.block_index = ra.source.path, ra.source.sha256, 1
    warned = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: warned.append(1))
    assert win.copy_events_from(rb.id) == 0 and warned


def test_ecg_varias_derivaciones_con_principal(win, tmp_path, app, monkeypatch):
    from efanalyzer.gui import automation as AU
    from efanalyzer.synthetic.generators import synthetic_ecg
    fs = 2000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=4.0, hr_bpm=300.0, noise_sd=0.005)
    rng = np.random.default_rng(3)
    p = tmp_path / "SINTETICO_dos_derivaciones.txt"
    write_labchart_txt(str(p), t, {"ECG I": e, "ECG II": 0.6 * e + rng.normal(0, 0.01, e.size)},
                       {"ECG I": "mV", "ECG II": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    a, b = rec.channels
    assert a.role == "ecg" and b.role == "ecg"
    win.set_lead(a.id, "I", principal=True)
    win.set_lead(b.id, "II")
    assert win.ecg_principal() == a.id
    assert "derivación I principal" in next(tr.label for tr in win.view.traces if tr.key == f"orig:{a.id}")
    rep = AU.analyze_recording(win)
    assert any("tomados de la derivación principal" in s for s in rep["pasos"])
    ra = [m.time for m in win.ecg._r_markers(a.id)]
    rb = [m.time for m in win.ecg._r_markers(b.id)]
    assert ra and ra == rb
    res_b = win.project.results["ecg_por_registro"][f"{rec.id}|{win.key_label(f'orig:{b.id}')}"]
    assert all(r["t_R"]["estado"] != "corregida_manual" for r in res_b["filas"])
    assert "ECG I" in res_b["filas"][0]["t_R"]["nota"]
    # desde el panel, con el diálogo simulado
    win.ecg.sig.setCurrentIndex(win.ecg.sig.findData(f"orig:{b.id}"))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem", lambda *a, **k: (a[3][0], True))
    assert win.ecg.use_r_from() == len(ra)
