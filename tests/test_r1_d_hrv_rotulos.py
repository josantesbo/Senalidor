"""R1-D: los índices de RR heredados y los de NN no se confunden; la cuantización a 200 Hz se declara."""
import numpy as np

from efanalyzer.analysis import hrv as H
from efanalyzer.analysis.nomenclature import definition, dictionary_rows, display_name


def test_rotulos_distintos_rr_y_nn():
    assert display_name("rmssd_ms") == "RMSSD de todos los RR" and "TODOS" in definition("rmssd_ms")
    assert display_name("RMSSD_ms") == "RMSSD de NN" and "NN" in definition("RMSSD_ms")
    assert display_name("rr_de_ms") == "DE de todos los RR" and display_name("SDNN_ms") == "SDNN"
    keys = {r[0] for r in dictionary_rows(["rmssd_ms", "RMSSD_ms", "rr_de_ms", "SDNN_ms"])}
    assert keys == {"rmssd_ms", "RMSSD_ms", "rr_de_ms", "SDNN_ms"}


def test_nn5_a_200_hz_cuantizado_y_avisado():
    """A 200 Hz la resolución es 5 ms: |ΔNN| solo toma múltiplos de 5 ms y NN5 cuenta los de 10 ms o más."""
    fs = 200.0
    rr_samples = [40, 41, 40, 42, 40, 41, 41, 40]  # 200, 205, 200, 210, 200, 205, 205, 200 ms
    r = np.concatenate([[0], np.cumsum(rr_samples)]) / fs
    h = H.analyze(r, fs=fs, species="rata", policy=H.HRVPolicy(min_pairs_rmssd=1, ectopic_pct=50))
    # |Δ| en muestras: 1, 1, 2, 2, 1, 0, 1 -> en ms 5, 5, 10, 10, 5, 0, 5; > 5 ms: solo los dos de 10 ms
    assert h["NNx"]["NN5"]["NNx"] == 2 and h["NNx"]["NN5"]["denominador"] == 7
    assert h["resolucion_ms"] == 5.0
    assert any("cuantización" in w for w in h["advertencias"])
