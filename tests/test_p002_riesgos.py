"""P0-02 (1C): riesgos de compatibilidad de la asociación por propietario (datos sintéticos)."""
import pytest

from efanalyzer.analysis import overlay as O
from efanalyzer.core.model import Marker, new_id
from test_m02_asociacion import _add_r, _propagate, _setup, _t_peak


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


def _table_vs_annotations(win, rec):
    """Para cada latido, los fiduciales de la vista detallada deben ser los que usó la tabla."""
    rows = win.project.results["ecg"]["filas"]
    bad = []
    for k, row in enumerate(rows):
        pts = win.beat_points(k)
        for name, (a, b) in {"QRS": ("QRS_inicio", "QRS_fin"), "QT": ("QRS_inicio", "T_fin")}.items():
            v = row[name]["valor"]
            if v is None:
                continue
            if a not in pts or b not in pts or abs((pts[b] - pts[a]) * 1000.0 - v) > 1e-6:
                bad.append((k + 1, name))
    return bad


@pytest.mark.parametrize("dt", [0.0, 1e-12, 0.001])
def test_dos_r_con_tiempos_iguales_o_casi(win, tmp_path, dt):
    """Un R manual sobre otro ya detectado (mismo instante, o casi): tabla y vista detallada coinciden."""
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    r = g._r_markers(rec.channels[0].id)[4]
    ch = rec.channels[0].id
    win.add_markers([Marker(new_id("mk"), rec.id, r.time + dt, "R", ch, "", "manual")])
    g.compute(silent=True)
    assert _table_vs_annotations(win, rec) == []
    r_times = [row["t_R"]["valor"] for row in win.project.results["ecg"]["filas"]]
    assert win._ecg_r_ids(ch, r_times) == [m.id for m in g._r_markers(ch)]  # un id por fila, como el cálculo


def test_proyecto_antiguo_sin_campo_group():
    """Un manifiesto anterior sin la clave `group` se lee con group = "" (regla temporal)."""
    d = {"id": "mk_1", "recording_id": "rec_1", "time": 1.5, "kind": "T_fin", "channel_id": "ch", "label": "",
         "origin": "asistido"}
    m = Marker(**d)
    assert m.group == ""
    assert O.owner_conflict(m.kind, m.time, m.group, [1.0, 1.4, 2.0], {"r0": 0, "r1": 1}) is None


def test_marcador_corregido_detras_del_r_sigue_excluido_y_antes_vuelve(win, tmp_path):
    """Un T_fin corregido conserva su propietario: si el revisor lo deja detrás del R intermedio sigue excluido;
    si lo lleva antes, vuelve a su latido. No se reasigna solo."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    ex = next(e for e in win.project.results["ecg"]["marcadores_excluidos"] if e["tipo"] == "T_fin")
    m = next(x for x in win.project.markers if x.id == ex["id"])
    t_r = g._r_markers(rec.channels[0].id)[ex["latido_propietario"]].time
    win._on_marker_moved(m.id, m.time + 0.002)  # sigue detrás del R
    assert m.origin == "corregido"
    assert m.id in {e["id"] for e in win.project.results["ecg"]["marcadores_excluidos"]}
    win._on_marker_moved(m.id, t_r - 0.005)  # antes del R
    assert m.id not in {e["id"] for e in win.project.results["ecg"]["marcadores_excluidos"]}
    assert win.project.results["ecg"]["filas"][ex["latido_propietario"] - 1]["QT"]["valor"] is not None


def test_marcador_confirmado_conserva_propietario(win, tmp_path):
    """«Confirmar» pasa el origen a manual sin borrar `group`: la asociación no cambia."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    ex = next(e for e in win.project.results["ecg"]["marcadores_excluidos"] if e["tipo"] == "T_fin")
    win._confirm_marker(ex["id"])
    g.compute(silent=True)
    m = next(x for x in win.project.markers if x.id == ex["id"])
    assert m.origin == "manual" and m.group
    assert m.id in {e["id"] for e in win.project.results["ecg"]["marcadores_excluidos"]}
