"""E101 · E1: una corrección manual solo afecta a su marcador, su canal y su registro (informe de Isac). SINTÉTICO.

Defecto reproducido en 1.0.0 (E101/E1_edicion/reproducir_edicion.py): al mover un R del canal 1 con el panel ECG en el
canal 2 se reescribía el resultado del canal 2 con los parámetros del panel y el del canal 1 quedaba sin actualizar.
"""
import copy
import hashlib
import json

import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


def huella(res):
    r = {k: v for k, v in res.items() if k != "fecha"}
    return hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


def huellas(w):
    return {k: huella(v) for k, v in w.project.results["ecg_por_registro"].items()}


def estado(w):
    return {m.id: (m.time, m.origin, m.kind, m.channel_id, m.recording_id, m.group) for m in w.project.markers}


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
    w.ecg.auto.setChecked(True)
    yield w
    w.project.dirty = False
    w.close()


def _add(win, tmp_path, tag):
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=8.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=3)  # idénticos
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e, "ECG2": 0.5 * e}, {"ECG": "mV", "ECG2": "mV"},
                       1000.0)
    rec = I.import_file(str(p))[0]
    rec.experiment.update(especie="rata", animal_id=tag)
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    for i in range(win.ecg.sig.count()):
        win.ecg.sig.setCurrentIndex(i)
        win.ecg.compute(silent=True)
    return rec


@pytest.fixture
def dos(win, tmp_path):
    a, b = _add(win, tmp_path, "A"), _add(win, tmp_path, "B")
    win.rec_id = a.id
    win.refresh_all()
    win.ecg.sig.setCurrentIndex(0)
    return win, a, b


def _r(w, rec, idx=0, n=None):
    ch = rec.channels[idx].id
    rs = sorted((m for m in w.project.markers if m.recording_id == rec.id and m.channel_id == ch and m.kind == "R"),
                key=lambda m: m.time)
    return rs[len(rs) // 2 if n is None else n]


def _clave(rec, idx):
    return next(k for k in ("ECG [mV] (original)", "ECG2 [mV] (original)")
                if k.startswith(rec.channels[idx].name + " ")) and f"{rec.id}|{rec.channels[idx].name} [mV] (original)"


def test_1_y_12_marcador_de_a_no_cambia_b(dos):
    w, a, b = dos
    h0, e0 = huellas(w), estado(w)
    m = _r(w, a)
    w._on_marker_moved(m.id, m.time + 0.002)
    h1, e1 = huellas(w), estado(w)
    for k in h0:
        if k.startswith(b.id):
            assert h0[k] == h1[k]
    assert all(e0[i] == e1[i] for i, x in e0.items() if x[4] == b.id)


def test_2_un_latido_no_modifica_los_demas(dos):
    w, a, _ = dos
    e0 = estado(w)
    m = _r(w, a)
    w._on_marker_moved(m.id, m.time + 0.002)
    e1 = estado(w)
    assert [i for i in e0 if e0[i] != e1[i]] == [m.id]
    assert m.origin == "corregido"


def test_3_otro_canal_no_cambia_aunque_el_panel_apunte_a_el(dos):
    """La prueba que falla en 1.0.0."""
    w, a, _ = dos
    w.ecg.sig.setCurrentIndex(1)  # panel en ECG2
    i = w.ecg.qtc.findData("Bazett")
    w.ecg.qtc.setCurrentIndex(i)  # y con otro parámetro sin aplicar
    h0 = huellas(w)
    m = _r(w, a, 0)
    w._on_marker_moved(m.id, m.time + 0.002)
    h1 = huellas(w)
    assert h1[_clave(a, 1)] == h0[_clave(a, 1)], "se reescribió el resultado de otro canal"
    assert h1[_clave(a, 0)] != h0[_clave(a, 0)], "el canal corregido no se actualizó"
    res = w.project.results["ecg_por_registro"][_clave(a, 0)]
    assert res["resumen"]["QTc_formula"] == "ninguna", "se aplicó el parámetro del panel sin pedirlo"
    assert res["firma_marcadores"] == w.ecg_marker_signature(a.id, a.channels[0].id)


def test_4_senales_identicas_siguen_independientes(dos):
    w, a, b = dos
    assert np.array_equal(a.channels[0].data, b.channels[0].data)
    ma, mb = _r(w, a), _r(w, b)
    assert ma is not mb and ma.id != mb.id and ma.time == mb.time
    t = mb.time
    w._on_marker_moved(ma.id, ma.time + 0.003)
    assert mb.time == t and mb.origin != "corregido"


def test_5_guardar_y_reabrir_conserva_la_correccion(dos, tmp_path):
    from efanalyzer.io.project_io import load_project, save_project
    w, a, b = dos
    m = _r(w, a)
    mid, t = m.id, m.time + 0.002
    w._on_marker_moved(mid, t)
    e = estado(w)
    p = save_project(w.project, str(tmp_path / "estudio.efproj"))
    otro = load_project(p)
    e2 = {x.id: (x.time, x.origin, x.kind, x.channel_id, x.recording_id, x.group) for x in otro.markers}
    assert e2 == e
    assert next(x for x in otro.markers if x.id == mid).time == pytest.approx(t)


def test_6_y_7_deshacer_y_rehacer(dos):
    w, a, _ = dos
    h0, e0 = huellas(w), estado(w)
    m = _r(w, a)
    t0, t1 = m.time, m.time + 0.002
    w._on_marker_moved(m.id, t1)
    h1, e1 = huellas(w), estado(w)
    w.undo()
    assert estado(w) == e0 and huellas(w) == h0
    w.redo()
    assert estado(w) == e1 and huellas(w) == h1
    assert m.time == t1 and t0 != t1
    acciones = [x.action for x in w.project.log]
    assert "deshacer" in acciones and "rehacer" in acciones


def test_6b_deshacer_vuelve_al_registro_del_cambio(dos):
    w, a, b = dos
    m = _r(w, a)
    t0 = m.time
    w._on_marker_moved(m.id, t0 + 0.002)
    w.rec_id = b.id
    w.refresh_all()
    w.undo()
    assert w.rec_id == a.id and m.time == t0


def test_8_sin_operacion_global_implicita(dos):
    w, a, _ = dos
    e0 = estado(w)
    for k in range(4):
        m = _r(w, a, 0, 3 + k)
        w._on_marker_moved(m.id, m.time + 0.001)
    e1 = estado(w)
    assert sum(e0[i] != e1[i] for i in e0) == 4


def test_9_resumen_del_registro_se_actualiza(dos):
    w, a, _ = dos
    k = _clave(a, 0)
    antes = copy.deepcopy(w.project.results["ecg_por_registro"][k]["resumen"])
    m = _r(w, a)
    w._on_marker_moved(m.id, m.time + 0.004)
    despues = w.project.results["ecg_por_registro"][k]["resumen"]
    assert despues["rr_de_ms"] != antes["rr_de_ms"]


def test_10_sin_referencias_compartidas(dos):
    w, a, b = dos
    assert len({id(m) for m in w.project.markers}) == len(w.project.markers)
    assert len({m.id for m in w.project.markers}) == len(w.project.markers)
    t = w.project.results["ecg_por_registro"]
    ka, kb = _clave(a, 0), _clave(b, 0)
    assert t[ka] is not t[kb] and t[ka]["filas"] is not t[kb]["filas"]
    assert t[ka]["filas"][0] is not t[kb]["filas"][0]


def test_11_la_tabla_visible_no_muestra_otro_canal(dos):
    w, a, _ = dos
    w.ecg.sig.setCurrentIndex(1)
    w._sync_active_results()
    visible = w.active_result("ecg")
    ultimo = w.project.results["ecg"]
    m = _r(w, a, 0)
    w._on_marker_moved(m.id, m.time + 0.002)
    assert w.active_result("ecg") is visible and visible["canal_id"] == a.channels[1].id
    assert w.project.results["ecg"] is ultimo  # corregir otro canal no cambia el «último cálculo»


def test_calidad_reutilizada_igual_a_calcularla_de_nuevo(dos):
    w, a, _ = dos
    k = _clave(a, 0)
    tf = next(m for m in w.project.markers if m.recording_id == a.id and m.channel_id == a.channels[0].id
              and m.kind == "T_fin")
    w._on_marker_moved(tf.id, tf.time + 0.001)  # con la calidad reutilizada
    con_cache = huella(w.project.results["ecg_por_registro"][k])
    w.ecg.__dict__["_quality_cache"] = []
    w.ecg.compute(silent=True, target=w.ecg.stored_target(w.project.results["ecg_por_registro"][k]))
    assert huella(w.project.results["ecg_por_registro"][k]) == con_cache


def test_lista_de_marcadores_coincide_tras_actualizar_una_fila(dos):
    w, a, _ = dos
    w.markers_panel.reload()
    m = _r(w, a)
    w._on_marker_moved(m.id, m.time + 0.001)
    fila = w.markers_panel._ids.index(m.id)
    assert w.markers_panel.table.item(fila, 3).text() == f"{m.time:.6f}"
    assert w.markers_panel.table.item(fila, 4).text() == "corregido"
    visibles = [w.markers_panel.table.item(i, 3).text() for i in range(w.markers_panel.table.rowCount())]
    w.markers_panel.reload()
    assert visibles == [w.markers_panel.table.item(i, 3).text() for i in range(w.markers_panel.table.rowCount())]


def test_recalculo_con_parametros_guardados_equivale_al_original(dos):
    """Recalcular por `target` sin cambios da el mismo resultado que el cálculo del panel."""
    w, a, _ = dos
    k = _clave(a, 0)
    res = w.project.results["ecg_por_registro"][k]
    h = huella(res)
    w.ecg.compute(silent=True, target=w.ecg.stored_target(res))
    assert huella(w.project.results["ecg_por_registro"][k]) == h
