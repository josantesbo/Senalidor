"""P0-02 (fases 2 y 3): aviso de posible solapamiento R–T e indicadores de procedencia (datos sintéticos).

El aviso sale de la misma información que M02 (propietario del marcador): un fin de T creado para el latido k que,
por su tiempo, queda detrás de un R posterior. Es informativo: no crea, borra ni mueve marcadores y no cambia
valores ni estados. Los indicadores de procedencia resumen de dónde viene cada marcador usado.
"""
import numpy as np
import pytest

from efanalyzer.analysis import provenance as PV
from efanalyzer.synthetic.generators import add_gaussian, synthetic_ecg, write_labchart_txt
from test_m02_asociacion import OFFS, _add_r, _propagate, _setup, _t_peak

FS = 1000.0
VALS = ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ")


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


def _res(win):
    return win.project.results["ecg"]


def _values(win):
    return [{k: (r[k]["valor"], r[k]["estado"]) for k in VALS + ("RR",)} for r in _res(win)["filas"]]


def _signal_setup(win, tmp_path, y, name="SINTETICO_p002.txt"):
    from efanalyzer.io import importers as I
    p = tmp_path / name
    write_labchart_txt(str(p), np.arange(y.size) / FS, {"Canal 1": y}, {"Canal 1": "mV"}, FS)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    return rec, g


# --------------------------------------------------------------------------- fase 2: casos positivos
def test_aviso_r_sobre_t_antes_del_traslado(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    rms = _propagate(win, rec, g)
    av = _res(win)["avisos_asociacion"]
    i = next(j for j, m in enumerate(rms) if abs(m.time - rms0[5].time) < 1e-9)
    assert [(a["latido_propietario"], a["latido_R_interpuesto"]) for a in av] == [(i + 1, i + 2)]
    a = av[0]
    assert a["texto"].startswith("Posible solapamiento entre un R detectado y la onda T anterior. Revisar la señal")
    assert "falso" not in a["texto"].lower()
    assert a["t_R_interpuesto_s"] == pytest.approx(rms[i + 1].time)
    assert any(m.id == a["marcador_id"] and m.kind == "T_fin" for m in win.project.markers)
    assert _res(win)["resumen"]["avisos_solapamiento_R_T"] == 1
    assert "Posible solapamiento" in _res(win)["filas"][i + 1]["t_R"]["nota"]


def test_aviso_r_anadido_despues_del_traslado(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[3].time))
    _add_r(win, rec, _t_peak(rec, rms0[8].time))
    g.compute(silent=True)
    assert len(_res(win)["avisos_asociacion"]) == 2


def test_latido_prematuro_real_dentro_de_t_avisa_sin_llamarlo_falso(win, tmp_path):
    """Un complejo real a 300 ms del R anterior (antes del fin de T de ese latido) también avisa: el aviso habla
    de solapamiento, no de detección falsa."""
    _, y, _ = synthetic_ecg(fs=FS, duration=12.0, hr_bpm=60, species="humano", noise_sd=0.002, seed=3)
    t_r5 = 0.15 + 0.5 + 5 * 1.0
    for dt, sg, a in ((-0.025, 0.008, -0.15), (0.0, 0.010, 1.0), (0.025, 0.008, -0.25)):
        add_gaussian(y, FS, t_r5 + 0.30 + dt, sg, a)
    rec, g = _signal_setup(win, tmp_path, y)
    rms = _propagate(win, rec, g)
    assert any(abs(m.time - (t_r5 + 0.30)) < 0.01 for m in rms)
    av = _res(win)["avisos_asociacion"]
    assert len(av) >= 1 and all("falso" not in a["texto"].lower() for a in av)


# --------------------------------------------------------------------------- fase 2: controles negativos
@pytest.mark.parametrize("hr", [50, 60, 100])
def test_sin_aviso_en_ritmo_regular(win, tmp_path, hr):
    rec, g = _setup(win, tmp_path, hr=hr)
    _propagate(win, rec, g, offs=dict(OFFS, T_pico=min(270.0, 0.4 * 60000 / hr), T_fin=min(340.0, 0.55 * 60000 / hr)))
    assert _res(win)["avisos_asociacion"] == []
    assert _res(win)["resumen"]["avisos_solapamiento_R_T"] == 0


def test_sin_aviso_con_latido_prematuro_despues_de_t(win, tmp_path):
    _, y, _ = synthetic_ecg(fs=FS, duration=12.0, hr_bpm=60, species="humano", noise_sd=0.002, seed=3)
    t_r5 = 0.15 + 0.5 + 5 * 1.0
    for dt, sg, a in ((-0.025, 0.008, -0.15), (0.0, 0.010, 1.0), (0.025, 0.008, -0.25)):
        add_gaussian(y, FS, t_r5 + 0.62 + dt, sg, a)
    rec, g = _signal_setup(win, tmp_path, y)
    _propagate(win, rec, g)
    assert _res(win)["avisos_asociacion"] == []


def test_t_prolongada_sin_r_interpuesto_no_avisa(win, tmp_path):
    rec, g = _setup(win, tmp_path, hr=60)
    _propagate(win, rec, g, offs=dict(OFFS, T_pico=420.0, T_fin=560.0))
    assert _res(win)["avisos_asociacion"] == []


def test_sin_fin_de_t_no_avisa(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    rms0 = g._r_markers(rec.channels[0].id)
    owner = rms0[5]
    win.project.markers = [m for m in win.project.markers if not (m.group == owner.id and m.kind == "T_fin")]
    _add_r(win, rec, _t_peak(rec, owner.time))
    g.compute(silent=True)
    assert _res(win)["avisos_asociacion"] == []


def test_marcadores_sin_propietario_no_avisan(win, tmp_path):
    """Límite conocido: sin `group` (a mano o proyectos antiguos) no hay evidencia de propietario."""
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    for m in win.project.markers:
        if m.kind in OFFS:
            m.group = ""
    _add_r(win, rec, _t_peak(rec, g._r_markers(rec.channels[0].id)[5].time))
    g.compute(silent=True)
    assert _res(win)["avisos_asociacion"] == []


def test_el_aviso_no_cambia_marcadores_ni_valores(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    mk = sorted((m.id, m.kind, m.time, m.origin, m.group) for m in win.project.markers)
    vals = _values(win)
    for _ in range(2):
        g.compute(silent=True)
    assert sorted((m.id, m.kind, m.time, m.origin, m.group) for m in win.project.markers) == mk
    assert _values(win) == vals
    nota = _res(win)["filas"][6]["t_R"]["nota"]
    assert nota.count("Posible solapamiento") <= 1  # recalcular no acumula avisos


def test_aviso_en_la_lista_de_revision_del_automatico(win, tmp_path):
    """De extremo a extremo: una T alta y estrecha en un latido hace que el propio detector ponga un R sobre ella;
    el automático traslada la plantilla y el aviso aparece en la lista «revisar» con el tiempo de ese R."""
    from efanalyzer.gui import automation as AU
    from efanalyzer.io import importers as I
    _, y, _ = synthetic_ecg(fs=FS, duration=12.0, hr_bpm=60, species="humano", noise_sd=0.002, seed=3)
    t5 = 0.15 + 0.5 + 5.0
    add_gaussian(y, FS, t5 + 0.27, 0.012, 0.7)
    p = tmp_path / "SINTETICO_p002_T_alta.txt"
    write_labchart_txt(str(p), np.arange(y.size) / FS, {"Canal 1": y}, {"Canal 1": "mV"}, FS)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    rep = AU.analyze_recording(win)
    assert any(abs(m.time - (t5 + 0.27)) < 0.02 for m in win.ecg._r_markers(rec.channels[0].id))
    items = [r for r in rep["revisar"] if r["tipo"].startswith("posible solapamiento")]
    assert len(_res(win)["avisos_asociacion"]) == 1
    assert len(items) == len(_res(win)["avisos_asociacion"])
    for it, a in zip(items, _res(win)["avisos_asociacion"]):
        assert it["t"] == pytest.approx(a["t_R_interpuesto_s"])


# --------------------------------------------------------------------------- fase 3: procedencia
def test_categoria_de_marcador():
    c = PV.marker_category
    assert c("asistido", "plantilla: copiado") == "copiado"
    assert c("asistido", "plantilla: ajustado +1.0 ms, r = 0.950") == "ajustado"
    assert c("asistido", "plantilla") == "plantilla_no_registrada"  # anterior a N06: no se sabe
    assert c("asistido", "") == "asistido_por_latido"
    assert c("asistido", "20 V") == "no_registrada"
    assert c("corregido", "plantilla: copiado") == "corregido"
    assert c("manual", "") == "manual"
    assert c("automatico", "") == "automatico"
    assert c("importado", "de «II»") == "importado"


def test_procedencia_cuentas_y_denominadores(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    res = _res(win)
    rows = res["filas"]
    prov = {p["variable"]: p for p in res["procedencia"]["variables"]}
    for v in VALS:
        p = prov[v]
        disp = sum(r[v]["valor"] is not None for r in rows)
        assert p["n_latidos"] == len(rows)
        assert p["n_disponibles"] == disp and p["n_ausentes"] == len(rows) - disp
        assert p["n_individuales"] + p["n_con_copiado"] + p["n_procedencia_no_registrada"] == disp
    marc = {p["marcador"]: p for p in res["procedencia"]["marcadores"]}
    copied = sum("T_fin" in (r["marcadores_copiados"] or "") for r in rows)
    assert marc["T_fin"]["copiado"] == copied
    assert sum(marc["T_fin"][k] for k in PV.CATEGORIES) + marc["T_fin"]["excluido"] + marc["T_fin"]["ausente"] \
        == len(rows)


def test_de_y_mad_no_estimables_con_pocos_latidos(win, tmp_path):
    rec, g = _setup(win, tmp_path, dur=8.0)
    _propagate(win, rec, g)
    for p in _res(win)["procedencia"]["variables"]:
        if p["n_individuales"] < PV.MIN_N:
            assert p["de_individuales_ms"] is None and p["mad_individuales_ms"] is None
            assert "no estimable" in p["nota"]


def test_estadisticos_individuales_coinciden_con_el_subconjunto():
    rows = [{"QT": {"valor": v}, "excluido": None} for v in [400.0 + i for i in range(12)] + [300.0, 310.0]]
    cats = [{"QRS_inicio": "ajustado", "T_fin": "ajustado"} for _ in range(12)] + \
           [{"QRS_inicio": "ajustado", "T_fin": "copiado"}] * 2
    p = {x["variable"]: x for x in PV.provenance(rows, cats, ["automatico"] * 14)["variables"]}["QT"]
    sub = np.array([400.0 + i for i in range(12)])
    assert p["n_individuales"] == 12 and p["n_con_copiado"] == 2
    assert p["de_individuales_ms"] == pytest.approx(float(np.std(sub, ddof=1)))
    assert p["mad_individuales_ms"] == pytest.approx(float(np.median(np.abs(sub - np.median(sub)))))
    assert p["pct_con_copiado"] == pytest.approx(100 * 2 / 14)


def test_correccion_manual_cuenta_como_corregido(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    m = next(m for m in win.project.markers if m.kind == "T_fin")
    win._on_marker_moved(m.id, m.time + 0.004)
    g.compute(silent=True)
    marc = {p["marcador"]: p for p in _res(win)["procedencia"]["marcadores"]}
    assert marc["T_fin"]["corregido"] == 1
    assert m.origin == "corregido" and m.group  # conserva el propietario


def test_tablas_de_exportacion(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    t = win.measurement_tables()
    assert len(t["ecg_procedencia"]) == len(_res(win)["procedencia"]["variables"])
    assert len(t["ecg_avisos_asociacion"]) == 1
    files = win.write_measurements(str(tmp_path / "m.xlsx"), t)
    assert files


# --------------------------------------------------------------------------- 1B: revisión del marcador excluido
def test_panel_marcadores_y_menu_muestran_el_excluido(win, tmp_path, monkeypatch):
    from PySide6 import QtCore, QtWidgets
    rec, g = _setup(win, tmp_path)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[5].time))
    _propagate(win, rec, g)
    ex = _res(win)["marcadores_excluidos"]
    mp = win.markers_panel
    mp.filter.setCurrentIndex(mp.filter.findData(mp.EXCLUDED))
    assert mp.table.rowCount() == len(ex) >= 1
    e = next(x for x in ex if x["tipo"] == "T_fin")
    r = mp._ids.index(e["id"])
    assert mp.table.item(r, 1).text() == str(e["latido_propietario"])
    assert mp.table.item(r, 2).text().startswith("excluido") and "queda detrás" in mp.table.item(r, 2).toolTip()
    captured = []

    class _Cap(QtWidgets.QMenu):
        def exec(self, *a, **k):
            captured.extend(act.text() for act in self.actions())
    monkeypatch.setattr(QtWidgets, "QMenu", _Cap)
    win._marker_menu(e["id"], QtCore.QPoint(0, 0))
    assert f"Latido {e['latido_propietario']} (para el que se creó)" in captured
    assert any(t.startswith("Excluido del cálculo ECG:") for t in captured)
