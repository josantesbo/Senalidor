"""P0-03 (fase 2): integridad de la revisión ECG (datos sintéticos).

Tras cambiar un R o un fiducial sin recalcular, la tabla debe decir «Resultados pendientes de recalcular»; el aviso
no recalcula, no marca el proyecto como modificado y sobrevive a guardar y reabrir. La vista detallada muestra los
marcadores excluidos por M02 sin reasignarlos.
"""
import pytest

from test_m02_asociacion import _add_r, _propagate, _setup, _t_peak

STALE = "Resultados pendientes de recalcular"


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _warn(win):
    win.check_stale()
    return win.tbl_ecg._bar.warn.text()


def _ready(win, tmp_path, false_r=False):
    rec, g = _setup(win, tmp_path)
    if false_r:
        _add_r(win, rec, _t_peak(rec, g._r_markers(rec.channels[0].id)[5].time))
    _propagate(win, rec, g)
    return rec, g


def test_sin_aviso_tras_calcular(win, tmp_path):
    _ready(win, tmp_path)
    assert win.ecg_results_stale() is False
    assert STALE not in _warn(win)


def test_mover_sin_recalculo_automatico_avisa_y_recalcular_lo_quita(win, tmp_path):
    rec, g = _ready(win, tmp_path)
    g.auto.setChecked(False)
    m = next(x for x in win.project.markers if x.kind == "T_fin")
    win._on_marker_moved(m.id, m.time + 0.004)
    assert win._stale_timer.isActive()  # el cambio programa la comprobación
    assert STALE in _warn(win)
    g.compute(silent=True)
    assert STALE not in _warn(win)


def test_mover_con_recalculo_automatico_no_avisa(win, tmp_path):
    rec, g = _ready(win, tmp_path)
    m = next(x for x in win.project.markers if x.kind == "T_fin")
    win._on_marker_moved(m.id, m.time + 0.004)
    assert STALE not in _warn(win)


def test_eliminar_r_deshacer_y_rehacer(win, tmp_path):
    rec, g = _ready(win, tmp_path, false_r=True)
    g.auto.setChecked(False)  # 1.1.1: con el recálculo automático activo, deshacer recalcula (prueba siguiente)
    r = g._r_markers(rec.channels[0].id)[6]
    win.remove_markers(lambda x: x.id == r.id)
    assert STALE in _warn(win)
    g.compute(silent=True)
    assert STALE not in _warn(win)
    win.undo()  # vuelve el R: la tabla (sin él) queda desfasada
    assert STALE in _warn(win)
    win.redo()  # sin el R otra vez: coincide con la tabla
    assert STALE not in _warn(win)


def test_la_comprobacion_no_marca_el_proyecto_como_modificado(win, tmp_path):
    rec, g = _ready(win, tmp_path)
    win.project.dirty = False
    for _ in range(3):
        win.check_stale()
        win.ecg_results_stale()
    assert win.project.dirty is False


def test_guardar_y_reabrir_conserva_el_aviso_y_las_correcciones(win, tmp_path, app):
    from efanalyzer.gui.main_window import MainWindow
    rec, g = _ready(win, tmp_path)
    g.auto.setChecked(False)
    m = next(x for x in win.project.markers if x.kind == "T_fin")
    t_new = m.time + 0.004
    win._on_marker_moved(m.id, t_new)
    win.project.path = str(tmp_path / "p.efproj")
    assert win.save_project()
    w2 = MainWindow()
    try:
        w2.open_project(str(tmp_path / "p.efproj"))
        m2 = next(x for x in w2.project.markers if x.id == m.id)
        assert m2.time == pytest.approx(t_new) and m2.origin == "corregido"
        assert w2.project.dirty is False
        assert STALE in _warn(w2)
        assert w2.project.dirty is False
    finally:
        w2.project.dirty = False
        w2.close()


def test_resultado_antiguo_sin_firma_no_afirma_nada(win, tmp_path):
    _ready(win, tmp_path)
    del win.project.results["ecg"]["firma_marcadores"]
    assert win.ecg_results_stale() is None
    assert STALE not in _warn(win)


def test_exportacion_declara_resultados_pendientes(win, tmp_path):
    rec, g = _ready(win, tmp_path)
    g.auto.setChecked(False)
    m = next(x for x in win.project.markers if x.kind == "T_fin")
    win._on_marker_moved(m.id, m.time + 0.004)
    assert "PENDIENTES DE RECALCULAR" in win._export_meta().get("estado_resultados_ecg", "")
    g.compute(silent=True)
    assert "estado_resultados_ecg" not in win._export_meta()


def test_vista_detallada_muestra_excluidos_sin_reasignar(win, tmp_path):
    rec, g = _ready(win, tmp_path, false_r=True)
    ex = next(e for e in win.project.results["ecg"]["marcadores_excluidos"] if e["tipo"] == "T_fin")
    own = ex["latido_propietario"] - 1
    pts = win.excluded_points(own)
    assert ex["id"] in [p["id"] for p in pts]  # el T_fin (y aquí también el T_pico) del latido propietario
    p = next(q for q in pts if q["id"] == ex["id"])
    assert p["latido_propietario"] == own + 1 and p["origen"] == "asistido" and "queda detrás" in p["causa"]
    assert ex["id"] in [q["id"] for q in win.excluded_points(ex["latido_por_tiempo"] - 1)]
    assert "T_fin" not in win.beat_points(own)  # sigue sin asignarse
    from efanalyzer.gui.event_review import EventDetailDialog
    d = EventDetailDialog(win)
    d.set_kind("ecg")
    d.show_row(own)
    assert any(k.startswith("excluido:") for k in d._lines)
    assert not d._lines[next(k for k in d._lines if k.startswith("excluido:"))].movable
    d.close()


def test_el_resumen_repite_el_aviso(win, tmp_path):
    rec, g = _ready(win, tmp_path)
    g.auto.setChecked(False)
    m = next(x for x in win.project.markers if x.kind == "T_fin")
    win._on_marker_moved(m.id, m.time + 0.004)
    win.check_stale()
    assert win.sum_ecg.text().startswith(f"<b>⚠ {STALE}</b>")
    g.compute(silent=True)
    win.check_stale()
    assert STALE not in win.sum_ecg.text()


def test_eliminar_r_deshacer_con_recalculo_automatico(win, tmp_path):
    """1.1.1: como al mover un marcador, deshacer y rehacer recalculan con los parámetros del resultado."""
    rec, g = _ready(win, tmp_path, false_r=True)
    ch = rec.channels[0].id
    n0 = len(g._r_markers(ch))
    r = g._r_markers(ch)[6]
    win.remove_markers(lambda x: x.id == r.id)
    g.compute(silent=True)
    n_rows = len(next(iter(win.project.results["ecg_por_registro"].values()))["filas"])
    win.undo()  # vuelve el R y la tabla se recalcula con él
    assert STALE not in _warn(win)
    assert len(g._r_markers(ch)) == n0
    assert len(next(iter(win.project.results["ecg_por_registro"].values()))["filas"]) == n_rows + 1
    win.redo()
    assert STALE not in _warn(win)
    assert len(next(iter(win.project.results["ecg_por_registro"].values()))["filas"]) == n_rows
