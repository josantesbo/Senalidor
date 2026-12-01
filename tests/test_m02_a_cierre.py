"""M02, fase A: cierre de las decisiones pendientes de M01. Solo datos SINTÉTICOS generados en la prueba.

A2: el lote exige especie confirmada en los ECG por defecto; el modo exploratorio es explícito y queda trazado.
A3: la lista «revisar» guarda todas las incidencias; la bandeja pinta por páginas, filtra y ordena sobre la lista
completa sin bloquear la interfaz.
"""
import inspect
import time
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


# ------------------------------------------------------------------ A2
def test_lote_exige_especie_por_defecto():
    from efanalyzer.gui import automation as AU
    assert inspect.signature(AU.run_batch).parameters["species_mode"].default == "exigir"


def test_dialogo_de_lote_exige_especie_por_defecto(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.automation_dialogs import BatchDialog
    w = MainWindow()
    try:
        d = BatchDialog(w)
        assert d.exploratory.isChecked() is False
        assert d.species_mode() == "exigir"
        d.exploratory.setChecked(True)
        assert d.species_mode() == "advertir"
        d.close()
    finally:
        w.project.dirty = False
        w.close()


def test_linea_de_comandos_exige_especie_por_defecto():
    from efanalyzer import __main__ as M
    assert "--especie exigir (por defecto)" in M.LOTE_AYUDA


# ------------------------------------------------------------------ A3
def _stub_discrepancies(n_beats: int, monkeypatch):
    """Ventana mínima con n latidos y un T_fin por latido; la medida individual falta en todos (→ incidencia)."""
    from efanalyzer.analysis import ecg as G
    from efanalyzer.analysis import ecg_individual as EI
    rec = SimpleNamespace(id="r1", t0=0.0, fs=500.0)
    c = SimpleNamespace(id="c1", name="ECG")
    rms = [SimpleNamespace(id=f"b{k}", time=0.5 + 0.8 * k) for k in range(n_beats)]
    markers = [SimpleNamespace(recording_id="r1", channel_id="c1", kind="T_fin", group=f"b{k}", time=0.8 + 0.8 * k)
               for k in range(n_beats)]
    win = SimpleNamespace(project=SimpleNamespace(markers=markers))
    monkeypatch.setattr(EI, "assisted_beats", lambda y, fs, cfg, idx: [{} for _ in idx])
    return win, rec, c, rms, G.ECGConfig.from_preset("humano")


def test_discrepancias_se_guardan_todas_sin_tope(monkeypatch):
    from efanalyzer.gui import automation as AU
    win, rec, c, rms, cfg = _stub_discrepancies(1200, monkeypatch)
    info, rep = {}, {"revisar": [], "avisos": []}
    AU._method_discrepancies(win, rec, c, np.zeros(10), list(range(1200)), rms, cfg, info, rep)
    assert len(rep["revisar"]) == 1200
    d = info["discrepancias_metodos"]
    assert d["latidos_con_discrepancia"] == 1200 and d["en_lista_revisar"] == 1200


def test_bandeja_pagina_filtra_y_ordena_sobre_la_lista_completa(app):
    from efanalyzer.gui.review_tray import PAGE, ReviewTrayModel
    items = []
    for k in range(5000):
        if k % 2:
            items.append({"tipo": "RR atípico", "canal": "ECG I" if k % 3 else "ECG II", "t": float(k)})
        else:
            items.append({"tipo": f"discrepancia entre la medida del latido y la plantilla: T_fin {k % 97} ms",
                          "canal": "ECG I", "t": float(k), "magnitud_ms": float(k % 97)})
    items.append({"tipo": "especie no confirmada: preajuste «humano»", "canal": "ECG I", "t": None})
    m = ReviewTrayModel(items)
    assert m.total() == 5001 and m.filtered_count() == 5001 and m.rowCount() == PAGE
    # prioridad: especie primero, luego discrepancias de mayor magnitud
    assert m.item_at(0)["tipo"].startswith("especie")
    assert m.item_at(1)["magnitud_ms"] == 96.0
    assert m.canFetchMore()
    m.fetchMore()
    assert m.rowCount() == 2 * PAGE
    m.fetch_all()
    assert m.rowCount() == 5001 and not m.canFetchMore()
    # filtro por canal y texto sobre la lista completa (no sobre lo pintado)
    m.set_filter(channel="ECG II")
    assert m.filtered_count() == sum(1 for i in items if i["canal"] == "ECG II") and m.rowCount() == PAGE
    m.set_filter(channel=None, text="rr atíp")
    assert m.filtered_count() == 2500
    m.set_filter(text="", category="discrepancia latido–plantilla")
    assert m.filtered_count() == 2500
    m.set_sort_mode("tiempo")
    ts = [m.item_at(r)["t"] for r in range(m.rowCount())]
    assert ts == sorted(ts)
    # ninguna incidencia se pierde por filtrar
    m.set_filter(text="", category=None)
    assert m.filtered_count() == m.total() == 5001


def test_dialogo_de_informe_con_miles_de_incidencias_no_bloquea(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.automation_dialogs import AutoReportDialog
    from efanalyzer.gui.review_tray import PAGE
    w = MainWindow()
    try:
        rep = {"registro": "SINTETICO", "recording_id": None, "fecha": "2026-11-11", "segundos": 0.0, "pasos": [],
               "avisos": [], "evocados": [], "ecg": [],
               "revisar": [{"tipo": "RR atípico", "canal": "ECG", "t": 0.5 * k} for k in range(20000)]}
        t0 = time.perf_counter()
        dlg = AutoReportDialog(w, rep)
        elapsed = time.perf_counter() - t0
        assert dlg.tray.total() == 20000 and dlg.tray.rowCount() == PAGE
        assert "20000" in dlg.tray_count.text().replace(".", "").replace(" ", "").replace(" ", "")
        assert elapsed < 5.0  # pintar 20 000 filas de golpe tardaba mucho más con QTableWidget
        dlg.load_more()
        assert dlg.tray.rowCount() == 2 * PAGE
        dlg.close()
    finally:
        w.project.dirty = False
        w.close()


# ------------------------------------------------------------------ A1
def _evk_signal(events, fs, amp=1.0):
    from efanalyzer.synthetic.generators import add_gaussian
    y = np.random.default_rng(1).normal(0, 0.005, int(0.6 * fs))
    for t in events:
        add_gaussian(y, fs, t + 0.004, 0.0008, amp)
        add_gaussian(y, fs, t + 0.007, 0.0012, -0.6 * amp)
    return y


def test_superpuestas_conservan_la_correccion_manual_de_limites():
    """Defecto hallado en M02-A1: la regla de M01 borraba sin aviso el inicio y el fin corregidos a mano."""
    from efanalyzer.analysis import evoked as E
    fs = 10000.0
    cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)
    ev = [0.1, 0.108, 0.3]
    rows = E.analyze_events(_evk_signal(ev, fs), fs, 0.0, ev, cfg, "mV",
                            overrides={0: {"t_onset": 0.1015, "t_offset": 0.1065}})
    r = rows[0]
    assert r["solapamiento"]["estado"] == "pendiente_revision"
    for k, v in (("inicio_respuesta", 1.5), ("fin_respuesta", 6.5), ("duracion_respuesta", 5.0)):
        assert r[k]["estado"] == "corregida_manual" and r[k]["valor"] == pytest.approx(v, abs=0.01)
        assert "superpuesta" in r[k]["nota"]
    # M03 (decisión del investigador): las áreas no se atribuyen a una sola respuesta ni con límites manuales
    for k in ("area_neta", "area_absoluta", "area_positiva", "area_negativa"):
        assert r[k]["valor"] is None and r[k]["estado"] == "no_disponible" and "una sola respuesta" in r[k]["nota"]
    # lo que depende de la ventana completa sigue sin inventarse
    assert r["integral_ventana"]["valor"] is None and r["duracion_entre_picos"]["valor"] is None
    # el evento solapado sin corrección sigue como en M01
    assert rows[1]["area_neta"]["valor"] is None and rows[1]["inicio_respuesta"]["estado"] == "no_disponible"


@pytest.mark.parametrize("ev, solapados", [
    ([0.1, 0.3, 0.5], []),                 # aisladas
    ([0.1, 0.112, 0.3], [0, 1]),           # superposición parcial (12 ms < ventana de 20 ms)
    ([0.1, 0.1, 0.3], [0, 1]),             # superposición completa (mismo instante)
    ([0.1, 0.1205, 0.3], [1]),             # fuera de la ventana, pero la basal del 2.º contiene la 1.ª respuesta
    ([0.1, 0.1305, 0.3], []),              # fuera de la ventana y de la basal
])
def test_casos_de_superposicion(ev, solapados):
    from efanalyzer.analysis import evoked as E
    fs = 10000.0
    cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)
    rows = E.analyze_events(_evk_signal(ev, fs), fs, 0.0, ev, cfg, "mV")
    marked = [k for k, r in enumerate(rows) if "solapamiento" in r]
    assert marked == solapados
    for k in solapados:
        # picos identificables: disponibles pero pendientes; límites y áreas: no disponibles con motivo
        assert rows[k]["pico_positivo"]["valor"] is not None
        assert rows[k]["pico_positivo"]["estado"] == "pendiente_revision"
        assert rows[k]["duracion_respuesta"]["valor"] is None and "superpuesta" in rows[k]["duracion_respuesta"]["nota"]
