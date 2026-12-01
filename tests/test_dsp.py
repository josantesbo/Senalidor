"""Pruebas de transformaciones con soluciones analíticas conocidas (señales sintéticas)."""
import numpy as np
import pytest

from efanalyzer.dsp import transforms as T

FS = 10000.0


def tvec(dur=1.0, fs=FS):
    return np.arange(int(dur * fs)) / fs


def test_derivada_seno():
    t = tvec()
    f = 5.0
    x = np.sin(2 * np.pi * f * t)
    d = T.derivative(x, FS)
    ref = 2 * np.pi * f * np.cos(2 * np.pi * f * t)
    assert np.max(np.abs(d[1:-1] - ref[1:-1])) < 1e-3 * np.max(np.abs(ref))


def test_derivada_rampa_exacta():
    t = tvec()
    x = 3.0 * t + 1.0
    assert np.allclose(T.derivative(x, FS), 3.0)
    assert np.allclose(T.derivative(x, FS, method="adelante"), 3.0)


def test_integral_constante_y_seno():
    t = tvec()
    x = np.full(t.size, 2.0)
    i = T.integral(x, FS)
    assert i[0] == 0.0
    assert np.allclose(i, 2.0 * t)
    s = np.sin(2 * np.pi * 2 * t)
    iv = T.integral(s, FS)
    ref = (1 - np.cos(2 * np.pi * 2 * t)) / (2 * np.pi * 2)
    assert np.max(np.abs(iv - ref)) < 1e-6


def test_integral_basal_rectificada_y_reinicio():
    t = tvec()
    x = np.full(t.size, 5.0)
    assert np.allclose(T.integral(x, FS, baseline="valor", baseline_value=5.0), 0.0)
    y = np.where(t < 0.5, -1.0, 1.0)
    r = T.integral(y, FS, rectify=True)
    assert abs(r[-1] - (t[-1])) < 2e-4
    rs = T.integral(x, FS, reset_s=0.1)
    assert rs[1000] == 0.0 and abs(rs[999] - 5.0 * 999 / FS) < 1e-9


def test_derivada_de_integral_recupera_senal():
    t = tvec()
    x = np.sin(2 * np.pi * 3 * t) + 0.5
    back = T.derivative(T.integral(x, FS), FS)
    assert np.max(np.abs(back[2:-2] - x[2:-2])) < 1e-3


def test_entrada_no_se_modifica():
    x = np.linspace(0, 1, 1000)
    x.setflags(write=False)
    for kind in T.OPERATIONS:
        params = T.default_params(kind)
        if kind == "basal":
            params.update(t_start=0.0, t_end=0.01)
        if kind == "pasabanda":
            params.update(low_hz=1.0, high_hz=100.0)
        y, _ = T.apply_operations(x, 1000.0, [(kind, params)])
        assert y is not x
    assert np.allclose(x, np.linspace(0, 1, 1000))


def test_basal_region_y_tendencia():
    t = tvec()
    x = np.sin(2 * np.pi * 10 * t) + 4.0
    y = T.baseline_correct(x, FS, "media_region", 0.0, 0.5)
    assert abs(np.mean(y[:5000])) < 1e-9
    drift = 2.0 + 3.0 * t
    y2 = T.baseline_correct(drift, FS, "tendencia", order=1)
    assert np.max(np.abs(y2)) < 1e-9
    with pytest.raises(T.TransformError):
        T.baseline_correct(x, FS, "media_region", 5.0, 6.0)


def test_pasabanda_atenua_fuera_de_banda():
    t = tvec(2.0)
    x = np.sin(2 * np.pi * 10 * t) + np.sin(2 * np.pi * 1000 * t) + 3.0
    y = T.bandpass(x, FS, 2.0, 100.0, order=4)
    mid = slice(4000, 16000)
    resid = y[mid] - np.sin(2 * np.pi * 10 * t[mid])
    assert np.sqrt(np.mean(resid ** 2)) < 0.02


def test_pasabanda_bordes_sin_transitorio_grande():
    fs = 1000.0
    t = np.arange(int(5 * fs)) / fs
    x = np.sin(2 * np.pi * 10 * t) + 2.0 + 0.3 * t  # deriva lenta y desplazamiento
    y = T.bandpass(x, fs, 1.0, 40.0, order=2)
    ref = np.sin(2 * np.pi * 10 * t)
    edge = slice(0, int(0.2 * fs))
    assert np.max(np.abs(y[edge] - ref[edge])) < 0.15


def test_pasabanda_validaciones():
    x = np.zeros(1000)
    with pytest.raises(T.TransformError):
        T.bandpass(x, 1000.0, 10.0, 600.0)
    with pytest.raises(T.TransformError):
        T.bandpass(x, 1000.0, 100.0, 50.0)
    with pytest.raises(T.TransformError):
        T.bandpass(x, 1000.0, 0.0, 0.0)


@pytest.mark.parametrize("mains", [50.0, 60.0])
def test_notch_elimina_red(mains):
    fs = 2000.0
    t = np.arange(int(4 * fs)) / fs
    clean = np.sin(2 * np.pi * 7 * t)
    x = clean + 0.5 * np.sin(2 * np.pi * mains * t)
    y = T.notch(x, fs, mains, q=30)
    mid = slice(int(fs), int(3 * fs))
    assert np.sqrt(np.mean((y[mid] - clean[mid]) ** 2)) < 0.01


def test_suavizado_conserva_constante_y_reduce_ruido():
    rng = np.random.default_rng(0)
    x = 1.0 + rng.normal(0, 1, 20000)
    y = T.smooth(x, FS, "media_movil", 5.0)
    assert np.std(y) < np.std(x) / 5
    c = np.full(100, 2.0)
    assert np.allclose(T.moving_average(c, FS, 1.0), 2.0)
    p = np.polyval([1, -2, 3], np.linspace(0, 1, 1001))
    assert np.allclose(T.savgol(p, 1000.0, 21.0, 3), p, atol=1e-9)


def test_filtros_conservan_nan():
    x = np.sin(np.linspace(0, 20, 5000))
    x[100:110] = np.nan
    y = T.bandpass(x, 1000.0, 0.0, 50.0)
    assert np.all(np.isnan(y[100:110])) and np.isfinite(y[:100]).all()


def test_unidades():
    _, u = T.apply_operations(np.zeros(10), 1000.0, [("derivada", {})], "mV")
    assert u == "mV/s"
    _, u = T.apply_operations(np.zeros(10), 1000.0, [("integral", {})], "mV")
    assert u == "mV·s"


def test_valor_absoluto():
    y, u = T.apply_operations(np.array([-2.0, 0.0, 3.0, np.nan]), 1000.0, [("absoluto", {})], "mV")
    assert np.array_equal(y[:3], [2.0, 0.0, 3.0]) and np.isnan(y[3]) and u == "mV"


def test_espectro_pico_y_potencia():
    fs = 1000.0
    t = np.arange(int(20 * fs)) / fs
    x = 2.0 * np.sin(2 * np.pi * 60 * t) + 0.5
    f, p = T.power_spectrum(x, fs, segment_s=2.0)
    assert f[np.argmax(p)] == pytest.approx(60.0, abs=0.5)
    df = f[1] - f[0]
    # potencia total (sin DC, eliminada por detrend) = A²/2 = 2
    assert np.sum(p) * df == pytest.approx(2.0, rel=0.02)
