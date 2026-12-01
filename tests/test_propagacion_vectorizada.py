"""La propagación de fiduciales vectorizada da los mismos resultados que el bucle original."""
import numpy as np
import pytest

from efanalyzer.analysis.ecg import propagate_fiducials
from efanalyzer.synthetic.generators import synthetic_ecg
from tests._referencia_propagacion import propagate_fiducials_ref


def _template(x, fs, r, half_ms=60.0):
    h = int(round(half_ms * fs / 1000))
    r = [i for i in r if h <= i < x.size - h]
    segs = np.stack([x[i - h:i + h + 1] for i in r])
    return (np.arange(-h, h + 1) * 1000.0 / fs, segs.mean(0), segs.std(0))


def _same(a, b):
    assert len(a) == len(b)
    for ba, bb in zip(a, b):
        assert ba.keys() == bb.keys()
        for k in ba:
            if k == "R_idx":
                assert ba[k] == bb[k]
                continue
            fa, fb = ba[k], bb[k]
            assert fa["desplazamiento_ms"] == fb["desplazamiento_ms"], (k, fa, fb)
            assert (fa["t"] is None) == (fb["t"] is None)
            if fa["t"] is not None:
                assert fa["t"] == pytest.approx(fb["t"], abs=1e-12)
            assert (fa["r"] is None) == (fb["r"] is None)
            if fa["r"] is not None:
                assert fa["r"] == pytest.approx(fb["r"], abs=1e-9)
            assert fa["nota"].split(" r = ")[0] == fb["nota"].split(" r = ")[0]


@pytest.mark.parametrize("fs,noise,seed,use_sd,search", [
    (1000.0, 0.01, 0, True, 5.0), (1000.0, 0.05, 1, False, 5.0), (2000.0, 0.02, 2, True, 3.0),
    (1000.0, 0.0, 3, True, 0.0), (4000.0, 0.03, 4, False, 2.0)])
def test_misma_salida_que_el_bucle(fs, noise, seed, use_sd, search):
    t, x, info = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=330.0, noise_sd=noise, seed=seed) \
        if "seed" in synthetic_ecg.__code__.co_varnames else synthetic_ecg(fs=fs, duration=6.0, hr_bpm=330.0,
                                                                            noise_sd=noise)
    r = np.asarray([int(round(tr * fs)) for tr in info["r_times_s"]])
    tt, tpl, sd = _template(x, fs, r)
    x = x.copy()
    x[int(2.0 * fs):int(2.0 * fs) + 7] = np.nan  # tramo no finito
    x[int(3.0 * fs):int(3.1 * fs)] = 0.25  # tramo plano
    r = np.concatenate([[3, x.size - 4], r])  # latidos en los bordes del registro
    offs = {"P_inicio": -40.0, "QRS_inicio": -8.0, "R": 0.0, "QRS_fin": 9.0, "T_pico": 25.0, "T_fin": 48.0,
            "borde": 58.0}
    kw = dict(search_ms=search, window_ms=12.0, min_r=0.8, template_sd=sd if use_sd else None)
    _same(propagate_fiducials(x, fs, 1.5, r, tt, tpl, offs, **kw),
          propagate_fiducials_ref(x, fs, 1.5, r, tt, tpl, offs, **kw))


def test_registro_corto_y_plantilla_constante():
    fs = 1000.0
    x = np.zeros(30)
    tt = np.arange(-20, 21, dtype=float)
    tpl = np.zeros(41)
    for r in ([15], [], [0, 29]):
        _same(propagate_fiducials(x, fs, 0.0, r, tt, tpl, {"R": 0.0}),
              propagate_fiducials_ref(x, fs, 0.0, r, tt, tpl, {"R": 0.0}))
