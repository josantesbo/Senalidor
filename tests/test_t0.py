"""Registros cuyo tiempo no empieza en 0: todas las mediciones deben desplazarse exactamente t0."""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis import evoked as E
from efanalyzer.dsp import transforms as T
from efanalyzer.io import importers as I
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt

T0 = 100.0


def test_evocados_con_t0():
    fs = 10000.0
    t, y, stim, truth = biphasic_train(fs=fs)
    ev0 = E.detect_events(stim, fs, 0.0, 2.5)
    ev = E.detect_events(stim, fs, T0, 2.5)
    assert np.allclose(ev - T0, ev0)
    cfg = E.EvokedConfig(duration_method="ventana", win_end_ms=15)
    r0 = E.measure_response(y, fs, 0.0, ev0[1], cfg, "mV")
    r = E.measure_response(y, fs, T0, ev[1], cfg, "mV")
    for k in ("pico_a_pico", "latencia_pico_positivo", "duracion_entre_picos", "area_neta"):
        assert r[k]["valor"] == pytest.approx(r0[k]["valor"])
    assert r["t_pico_positivo_s"]["valor"] == pytest.approx(r0["t_pico_positivo_s"]["valor"] + T0)
    s = E.region_stats(y, fs, T0, T0 + 0.69, T0 + 0.72, "mV")
    s0 = E.region_stats(y, fs, 0.0, 0.69, 0.72, "mV")
    assert s["area_neta"]["valor"] == pytest.approx(s0["area_neta"]["valor"])
    ep = E.epochs(y, fs, T0, ev, 5, 15)
    ep0 = E.epochs(y, fs, 0.0, ev0, 5, 15)
    assert np.allclose(ep["media"], ep0["media"])


def test_ecg_con_t0():
    fs = 2000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=5, hr_bpm=360)
    cfg = G.ECGConfig.from_preset("rata")
    d0, d = G.detect_r_peaks(y, fs, 0.0, cfg), G.detect_r_peaks(y, fs, T0, cfg)
    assert np.allclose(d["times"] - T0, d0["times"])
    q = G.qrs_assisted(y, fs, T0, d["indices"], cfg)
    tw = G.t_wave_assisted(y, fs, T0, d["indices"], cfg)
    pw = G.p_wave_assisted(y, fs, T0, d["indices"], cfg)
    for b, tt, pp, R in zip(q, tw, pw, d["times"]):
        if b["QRS_inicio"] is not None:
            assert R - 0.03 < b["QRS_inicio"] < R < b["QRS_fin"] < R + 0.03
        if tt["T_fin"] is not None:
            assert tt["T_fin"] - R == pytest.approx(0.049, abs=0.002)
        if pp["P_inicio"] is not None:
            assert pp["P_inicio"] - R == pytest.approx(-0.043, abs=0.002)


def test_basal_region_con_t0():
    fs = 1000.0
    x = np.r_[np.full(500, 3.0), np.full(500, 5.0)]
    y = T.baseline_correct(x, fs, "media_region", T0 + 0.1, T0 + 0.4, t0=T0)
    assert y[0] == pytest.approx(0.0) and y[-1] == pytest.approx(2.0)


def test_importacion_con_tiempo_continuo(tmp_path):
    fs = 1000.0
    t = T0 + np.arange(2000) / fs
    p = tmp_path / "SINTETICO_t0.txt"
    write_labchart_txt(str(p), t, {"A": np.sin(t)}, {"A": "mV"}, fs)
    r = I.import_file(str(p))[0]
    assert r.t0 == pytest.approx(T0) and r.time()[-1] == pytest.approx(T0 + 1.999)
    assert r.index_of_time(T0 + 0.5) == 500
