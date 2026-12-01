"""P0-03 (fase 3): RR = 0 ms por dos R en el mismo instante (detección o marcador duplicados).

No es un intervalo fisiológico: RR y FC de ese latido quedan «no disponible» con la causa, el resumen se calcula con
los RR positivos y no aparecen infinitos ni avisos de división por cero. Los casos con RR positivo no cambian.
"""
import warnings

import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.core.model import Marker, new_id

CFG = G.ECGConfig.from_preset("humano")


def _rr(times):
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # ningún RuntimeWarning de NumPy
        return G.rr_analysis(times, CFG)


def test_r_duplicado_no_da_rr_cero_ni_entra_en_el_resumen():
    res = _rr([1.0, 2.0, 2.0, 3.0, 4.0, 5.0])
    b = res["latidos"][2]
    assert b["RR"]["valor"] is None and b["RR"]["estado"] == "no_disponible" and "RR = 0 ms" in b["RR"]["nota"]
    assert b["FC"]["valor"] is None and "RR = 0 ms" in b["FC"]["nota"]
    s = res["resumen"]
    assert s["rr_media_ms"] == 1000.0 and s["rr_min_ms"] == 1000.0 and s["rr_de_ms"] == 0.0
    assert s["fc_media_lpm"] == 60.0 and s["n_rr"] == 4 and s["n_rr_cero"] == 1 and s["n_rr_atipicos"] == 0
    assert s["rmssd_ms"] == 0.0  # solo pares consecutivos de RR positivos (aquí 2 diferencias: 3→4 y 4→5)
    assert np.isnan(_rr([1.0, 2.0, 2.0, 3.0, 4.0])["resumen"]["rmssd_ms"])  # 1 diferencia: como antes, no estimable
    assert any("RR = 0 ms" in a for a in res["advertencias"])


def test_todos_los_r_iguales_sin_infinitos():
    res = _rr([1.0, 1.0, 1.0])
    s = res["resumen"]
    assert all(b["RR"]["valor"] is None for b in res["latidos"])
    for k in ("rr_media_ms", "rr_mediana_ms", "rr_de_ms", "rr_min_ms", "rr_max_ms", "fc_media_lpm", "rmssd_ms"):
        assert s[k] is None or not np.isinf(s[k]), k
    assert s["n_rr"] == 0 and s["n_rr_cero"] == 2


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_rr_positivos_identicos_al_calculo_anterior(seed):
    """Referencia: la fórmula de 0.6.0rc2 escrita aparte (sin RR = 0 no debe cambiar nada)."""
    rng = np.random.default_rng(seed)
    t = np.cumsum(rng.uniform(0.4, 1.4, 40))
    res = _rr(t)
    rr = np.diff(t) * 1000.0
    med = float(np.median(rr))
    s = res["resumen"]
    assert s["rr_media_ms"] == float(np.mean(rr)) and s["rr_mediana_ms"] == med
    assert s["rr_de_ms"] == float(np.std(rr, ddof=1)) and s["fc_media_lpm"] == float(60000.0 / np.mean(rr))
    assert s["rmssd_ms"] == float(np.sqrt(np.mean(np.diff(rr) ** 2)))
    assert s["n_rr_atipicos"] == int(np.sum(np.abs(rr - med) / med * 100.0 > CFG.rr_outlier_pct))
    for k, b in enumerate(res["latidos"][1:]):
        assert b["RR"]["valor"] == float(rr[k]) and b["FC"]["valor"] == float(60000.0 / rr[k])
    assert s.get("n_rr_cero", 0) == 0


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


def test_r_manual_sobre_otro_en_la_interfaz_y_exportacion(win, tmp_path):
    import openpyxl
    from test_m02_asociacion import _propagate, _setup
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    r = g._r_markers(rec.channels[0].id)[4]
    win.add_markers([Marker(new_id("mk"), rec.id, r.time, "R", rec.channels[0].id, "", "manual")])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        g.compute(silent=True)
    res = win.project.results["ecg"]
    dup = [row for row in res["filas"] if "RR = 0 ms" in (row["RR"].get("nota") or "")]
    assert len(dup) == 1 and dup[0]["RR"]["valor"] is None and dup[0]["FC"]["valor"] is None
    assert res["resumen"]["n_rr_cero"] == 1 and np.isfinite(res["resumen"]["fc_media_lpm"])
    files = win.write_measurements(str(tmp_path / "m.xlsx"), win.measurement_tables())
    wb = openpyxl.load_workbook(files[0], read_only=True)
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            assert not any(isinstance(v, float) and not np.isfinite(v) for v in row), ws.title
            assert not any(isinstance(v, str) and v.strip().lower() in ("inf", "nan", "-inf") for v in row), ws.title
