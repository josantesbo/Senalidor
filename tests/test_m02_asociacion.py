"""M02: asociación entre latidos, marcadores y mediciones ECG (datos sintéticos).

Invariante: cada intervalo con valor se reconstruye con marcadores del mismo latido (el R para el que se crearon,
campo `group`), salvo el extremo final de TQ, que es el QRS_inicio del latido siguiente. Un marcador que, por su
tiempo, cae en otro latido (p. ej. el fin de T del latido k detrás de un R falso k+1) no se usa en ningún latido y
los intervalos que lo necesitan lo explican.
"""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis import overlay as O
from efanalyzer.core.model import Marker, new_id
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt

FS = 1000.0
OFFS = {"P_inicio": -160.0, "QRS_inicio": -40.0, "QRS_fin": 45.0, "T_pico": 270.0, "T_fin": 340.0}
NEEDS = {"PR_PQ": ("P_inicio", "QRS_inicio", 0), "QRS": ("QRS_inicio", "QRS_fin", 0),
         "QT": ("QRS_inicio", "T_fin", 0), "Tp_Te": ("T_pico", "T_fin", 0), "TQ": ("T_fin", "QRS_inicio", 1)}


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


def _setup(win, tmp_path, hr=60, dur=12.0):
    from efanalyzer.io import importers as I
    t, y, _ = synthetic_ecg(fs=FS, duration=dur, hr_bpm=hr, species="humano", noise_sd=0.002, seed=3)
    p = tmp_path / "SINTETICO_m02.txt"
    write_labchart_txt(str(p), t, {"Canal 1": y}, {"Canal 1": "mV"}, FS)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    return rec, g


def _add_r(win, rec, t):
    m = Marker(new_id("mk"), rec.id, float(t), "R", rec.channels[0].id, "", "automatico")
    win.add_markers([m])
    return m


def _propagate(win, rec, g, offs=OFFS):
    y = np.asarray(rec.channels[0].data)
    rms = g._r_markers(rec.channels[0].id)
    q = G.beat_quality(y, rec.fs, rec.t0, [m.time for m in rms], 0.4, post_window_s=0.6)
    g.apply_template_fiducials(q, offs, search_ms=5.0)
    return g._r_markers(rec.channels[0].id)


def _owned(win, rec):
    """{id_R: {tipo: tiempo}} con el latido propietario de cada marcador (group)."""
    out = {}
    for m in win.project.markers:
        if m.recording_id == rec.id and m.kind in OFFS and m.group:
            out.setdefault(m.group, {})[m.kind] = m.time
    return out


def _violations(win, rec, rms):
    """Intervalos con valor que no se reconstruyen con los marcadores propios del latido."""
    rows = win.project.results["ecg"]["filas"]
    own = _owned(win, rec)
    bad = []
    for k, (r, m) in enumerate(zip(rows, rms)):
        for name, (a, b, nxt) in NEEDS.items():
            v = (r.get(name) or {}).get("valor")
            if v is None:
                continue
            ta = own.get(m.id, {}).get(a)
            tb = own.get(rms[k + nxt].id, {}).get(b) if k + nxt < len(rms) else None
            if ta is None or tb is None or abs((tb - ta) * 1000.0 - v) > 1e-6:
                bad.append((k + 1, name, round(v, 1), ta, tb))
    return bad


def _t_peak(rec, t_r):
    y = np.asarray(rec.channels[0].data)
    i0 = rec.index_of_time(t_r + 0.15)
    i1 = rec.index_of_time(t_r + 0.40)
    return rec.t0 + (i0 + int(np.argmax(y[i0:i1]))) / rec.fs


# --------------------------------------------------------------------------- casos con defecto (M02 A–C)
def test_r_falso_sobre_t_no_mezcla_marcadores_de_latidos_distintos(win, tmp_path):
    """Casos A–C: un R falso sobre la onda T del latido k; el fin de T de k queda detrás de ese R."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    k = 5
    t_false = _t_peak(rec, rms0[k].time)
    _add_r(win, rec, t_false)
    rms = _propagate(win, rec, g)
    assert _violations(win, rec, rms) == []


def test_latido_propietario_explica_por_que_no_tiene_qt(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    k = 5
    _add_r(win, rec, _t_peak(rec, rms0[k].time))
    rms = _propagate(win, rec, g)
    own = _owned(win, rec)
    i = next(j for j, m in enumerate(rms) if abs(m.time - rms0[k].time) < 1e-9)
    assert own[rms[i].id].get("T_fin") is not None and own[rms[i].id]["T_fin"] > rms[i + 1].time
    row = win.project.results["ecg"]["filas"][i]
    assert row["QT"]["valor"] is None
    assert "R siguiente" in row["QT"]["nota"], row["QT"]["nota"]
    assert win.project.results["ecg"]["resumen"].get("marcadores_fuera_de_su_latido", 0) >= 1


def test_tq_con_latido_dudoso_entre_dos_validos(win, tmp_path):
    """TQ del latido intermedio (sin QRS_inicio ni T_fin propios) no puede salir de los latidos vecinos."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    k = 6
    _add_r(win, rec, _t_peak(rec, rms0[k].time))
    rms = _propagate(win, rec, g)
    i = next(j for j, m in enumerate(rms) if abs(m.time - rms0[k].time) < 1e-9) + 1  # latido del R falso
    own = _owned(win, rec).get(rms[i].id, {})
    row = win.project.results["ecg"]["filas"][i]
    if own.get("T_fin") is None:
        assert row["TQ"]["valor"] is None
    if own.get("QRS_inicio") is None:
        assert row["QT"]["valor"] is None


def test_dos_r_demasiado_proximos(win, tmp_path):
    """Doble detección dentro del QRS (30 ms): el fin del QRS del primero queda detrás del segundo R."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, rms0[4].time + 0.030)
    rms = _propagate(win, rec, g)
    assert _violations(win, rec, rms) == []


def test_fin_de_t_posterior_al_r_siguiente_en_las_anotaciones(win, tmp_path):
    """Las anotaciones y la vista detallada usan la misma asignación que la tabla."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    rms = _propagate(win, rec, g)
    ch = rec.channels[0].id
    mk = [m for m in win.project.markers if m.recording_id == rec.id and m.channel_id == ch]
    fid = O.beat_fiducials([(m.kind, m.time, m.group) for m in mk], [m.time for m in rms], [m.id for m in rms])
    own = _owned(win, rec)
    for k, m in enumerate(rms):
        for kind, t in fid[k].items():
            assert own.get(m.id, {}).get(kind) == t, (k + 1, kind)


# --------------------------------------------------------------------------- controles (sin defecto esperado)
def test_control_registro_limpio_sin_violaciones(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    rms = _propagate(win, rec, g)
    assert _violations(win, rec, rms) == []
    assert win.project.results["ecg"]["resumen"].get("marcadores_fuera_de_su_latido", 0) == 0


def test_control_marcador_descartado_queda_no_disponible(win, tmp_path):
    """Latido intermedio sin QRS_inicio ni T_fin (descartados): sus intervalos y el TQ previo no disponibles."""
    rec, g = _setup(win, tmp_path)
    rms = _propagate(win, rec, g)
    k = 4
    win.project.markers = [m for m in win.project.markers
                           if not (m.group == rms[k].id and m.kind in ("QRS_inicio", "T_fin"))]
    g.compute(silent=True)
    rows = win.project.results["ecg"]["filas"]
    assert rows[k]["QT"]["valor"] is None and rows[k]["TQ"]["valor"] is None
    assert rows[k - 1]["TQ"]["valor"] is None and "latido siguiente" in rows[k - 1]["TQ"]["nota"]
    assert rows[k + 1]["QT"]["valor"] is not None
    assert _violations(win, rec, rms) == []


def test_control_marcadores_manuales_sin_propietario_siguen_la_regla_temporal():
    """Sin `group` (marcadores a mano o proyectos antiguos) la asignación por tiempo no cambia."""
    r = [1.0, 2.0, 3.0]
    fid = O.beat_fiducials([("QRS_inicio", 1.96), ("T_fin", 2.35), ("T_fin", 1.35)], r)
    assert fid[1] == {"QRS_inicio": 1.96, "T_fin": 2.35} and fid[0] == {"T_fin": 1.35}


def test_borrar_el_r_falso_devuelve_el_fin_de_t_a_su_latido(win, tmp_path):
    """Flujo de revisión: al eliminar el R falso, el fin de T vuelve a su latido y el QT se calcula con él."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    k = 5
    falso = _add_r(win, rec, _t_peak(rec, rms0[k].time))
    rms = _propagate(win, rec, g)
    win.project.markers = [m for m in win.project.markers if m.id != falso.id]
    g.compute(silent=True)
    rms = g._r_markers(rec.channels[0].id)
    own = _owned(win, rec)[rms[k].id]
    row = win.project.results["ecg"]["filas"][k]
    assert row["QT"]["valor"] == pytest.approx((own["T_fin"] - own["QRS_inicio"]) * 1000.0)
    assert win.project.results["ecg"]["resumen"]["marcadores_fuera_de_su_latido"] == 0


def test_proyecto_sin_propietarios_conserva_la_regla_temporal(win, tmp_path):
    """Compatibilidad: si los marcadores no llevan `group` (proyectos anteriores), el resultado es el de siempre."""
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    for m in win.project.markers:
        if m.kind in OFFS:
            m.group = ""
    g.compute(silent=True)
    assert win.project.results["ecg"]["resumen"]["marcadores_fuera_de_su_latido"] == 0
    rows = win.project.results["ecg"]["filas"]
    i = next(j for j, m in enumerate(g._r_markers(rec.channels[0].id)) if abs(m.time - rms0[5].time) < 1e-9)
    assert rows[i]["QT"]["nota"].startswith("falta marcador")  # comportamiento de 0.6.0rc2
