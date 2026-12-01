"""Pruebas de la comparación cuantitativa (simula un canal 'calculado por LabChart' conocido)."""
import os
import sys

import numpy as np
import pytest

from efanalyzer.analysis.compare import compare_signals
from efanalyzer.dsp import transforms as T
from efanalyzer.synthetic.generators import write_labchart_txt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))


def test_identicas():
    x = np.sin(np.linspace(0, 20, 2000))
    m = compare_signals(x, x.copy(), max_lag=5)
    assert m["error_rms"] == 0 and m["desfase_muestras"] == 0 and m["pendiente_ajuste"] == pytest.approx(1)


def test_desfase_y_escala():
    rng = np.random.default_rng(0)
    x = np.convolve(rng.normal(0, 1, 5000), np.ones(20) / 20, mode="same")
    y = np.roll(x, 3) * 1000.0  # retrasada 3 muestras y en otra unidad (V → mV)
    m = compare_signals(x, y, max_lag=10, edge=10)
    assert m["desfase_muestras"] == 3
    assert m["correlacion"] == pytest.approx(1.0, abs=1e-9)
    assert m["pendiente_ajuste"] == pytest.approx(1e-3, rel=1e-6)


def test_herramienta_barrido_recupera_ventana(tmp_path):
    import comparar_con_labchart as C
    fs = 1000.0
    t = np.arange(5000) / fs
    rng = np.random.default_rng(1)
    x = np.sin(2 * np.pi * 3 * t) + rng.normal(0, 0.2, t.size)
    lc = T.moving_average(x, fs, 9.0)  # "canal de LabChart" simulado: ventana de 9 ms
    p = tmp_path / "SINTETICO_lc_calc.txt"
    write_labchart_txt(str(p), t, {"Ch1": x, "Suav": lc}, {"Ch1": "mV", "Suav": "mV"}, fs, decimals=12)
    rec, src, ref, rows = C.run(str(p), "Ch1", "Suav", "suavizado", {"method": "media_movil"},
                                "window_ms=3,5,9,15", max_lag=5, edge_s=0.05)
    errs = {r[0]["window_ms"]: r[2]["error_rms_relativo"] for r in rows}
    assert min(errs, key=errs.get) == 9.0 and errs[9.0] < 1e-9
