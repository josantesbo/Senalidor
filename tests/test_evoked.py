"""Pruebas de mediciones evocadas con señales SINTÉTICAS de solución conocida."""
import numpy as np
import pytest

from efanalyzer.analysis import evoked as E
from efanalyzer.analysis.common import NO_DISPONIBLE, MANUAL, PENDIENTE, AUTOMATICA
from efanalyzer.synthetic.generators import biphasic_train

FS = 10000.0


@pytest.fixture
def clean():
    return biphasic_train(fs=FS)


def cfg(**kw):
    c = E.EvokedConfig(win_start_ms=1.0, win_end_ms=15.0, base_start_ms=-10, base_end_ms=-1)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_detecta_eventos_por_umbral(clean):
    t, y, stim, truth = clean
    ev = E.detect_events(stim, FS, 0.0, 2.5, "subida", 0.01)
    assert np.allclose(ev, [tr["t_evento_s"] for tr in truth], atol=1 / FS)


def test_tiempo_muerto_evita_dobles():
    x = np.zeros(1000)
    x[100:103] = 1
    x[105:108] = 1
    x[500] = 1
    ev = E.detect_events(x, 1000.0, 0.0, 0.5, "subida", 0.05)
    assert np.allclose(ev, [0.1, 0.5])


def test_amplitudes_latencias_y_areas(clean):
    t, y, stim, truth = clean
    ev = [tr["t_evento_s"] for tr in truth]
    res = E.analyze_events(y, FS, 0.0, ev, cfg(duration_method="ventana"), "mV")
    for r, tr in zip(res, truth):
        assert r["pico_positivo"]["valor"] == pytest.approx(tr["pico_positivo"], rel=1e-6)
        assert r["pico_negativo"]["valor"] == pytest.approx(tr["pico_negativo"], rel=1e-6)
        assert r["pico_a_pico"]["valor"] == pytest.approx(tr["pico_a_pico"], rel=1e-6)
        assert r["latencia_pico_positivo"]["valor"] == pytest.approx(4.0, abs=0.1001)
        assert r["duracion_entre_picos"]["valor"] == pytest.approx(tr["duracion_entre_picos_ms"], abs=0.1001)
        neto = tr["area_positiva_mV_ms"] + tr["area_negativa_mV_ms"]
        assert r["area_neta"]["valor"] == pytest.approx(neto, abs=1e-4)
        # |área| exacta por integración fina: las colas se solapan (~0,1 %), así que
        # |A+| + |A−| no es la solución exacta del área absoluta.
        tt = np.linspace(-0.002, 0.012, 1_400_001)
        g = (tr["pico_positivo"] * np.exp(-0.5 * ((tt - 0.004) / 0.0006) ** 2)
             + tr["pico_negativo"] * np.exp(-0.5 * ((tt - 0.008) / 0.0006) ** 2))
        absol = np.trapezoid(np.abs(g), tt) * 1000.0
        assert r["area_absoluta"]["valor"] == pytest.approx(absol, rel=2e-4)
        assert r["pico_positivo"]["estado"] == AUTOMATICA


def test_basal_desplazada_no_altera_amplitud():
    t, y, stim, truth = biphasic_train(fs=FS, offset=2.5)
    ev = [tr["t_evento_s"] for tr in truth]
    res = E.analyze_events(y, FS, 0.0, ev, cfg(), "mV")
    for r, tr in zip(res, truth):
        assert r["basal"]["valor"] == pytest.approx(2.5, abs=1e-9)
        assert r["pico_positivo"]["valor"] == pytest.approx(tr["pico_positivo"], rel=1e-6)


def test_basal_por_region_global():
    t, y, stim, truth = biphasic_train(fs=FS, offset=-1.0)
    c = cfg(baseline_mode="region", base_region=(0.0, 0.1))
    r = E.measure_response(y, FS, 0.0, truth[0]["t_evento_s"], c, "mV")
    assert r["basal"]["valor"] == pytest.approx(-1.0)


def test_duracion_por_umbral_con_ruido():
    t, y, stim, truth = biphasic_train(fs=FS, noise_sd=0.01, seed=4)
    r = E.measure_response(y, FS, 0.0, truth[2]["t_evento_s"], cfg(duration_method="umbral_de", k_sd=5), "mV")
    # amplitud 2.0 / -1.6 mV, sigma 0.6 ms: |y|>0.05 aprox. ±2.6σ alrededor de cada centro
    d = r["duracion_respuesta"]["valor"]
    assert 4.0 + 2 * 1.5 < d < 4.0 + 2 * 3.5
    assert r["inicio_respuesta"]["valor"] < 4.0 < 8.0 < r["fin_respuesta"]["valor"]


def test_duracion_porcentaje_pico():
    t, y, stim, truth = biphasic_train(fs=FS)
    r = E.measure_response(y, FS, 0.0, truth[0]["t_evento_s"], cfg(duration_method="porcentaje_pico", pct_peak=50),
                           "mV")
    # pico pos 1.0 → umbral 0.5; |y|>0.5 en pos ±1.177σ; neg 0.8 → ±0.668σ... solo extremos cuentan
    sig = 0.6
    on = 4.0 - np.sqrt(2 * np.log(2)) * sig
    off = 8.0 + np.sqrt(2 * np.log(0.8 / 0.5)) * sig
    assert r["inicio_respuesta"]["valor"] == pytest.approx(on, abs=0.11)
    assert r["fin_respuesta"]["valor"] == pytest.approx(off, abs=0.11)


def test_sin_respuesta_da_no_disponible():
    rng = np.random.default_rng(0)
    y = rng.normal(0, 0.01, 20000)
    r = E.measure_response(y, FS, 0.0, 1.0, cfg(duration_method="umbral_de", k_sd=8), "mV")
    assert r["duracion_respuesta"]["estado"] == NO_DISPONIBLE
    assert r["duracion_respuesta"]["valor"] is None
    # picos de ruido se marcan pendientes de revisión, no como automáticos
    assert r["pico_positivo"]["estado"] in (PENDIENTE, NO_DISPONIBLE)


def test_ventana_fuera_de_registro():
    y = np.zeros(100)
    r = E.measure_response(y, FS, 0.0, 5.0, cfg(), "mV")
    assert r["pico_a_pico"]["estado"] == NO_DISPONIBLE


def test_correccion_manual_de_picos(clean):
    t, y, stim, truth = clean
    te = truth[0]["t_evento_s"]
    tp_manual = te + 0.0035
    r = E.measure_response(y, FS, 0.0, te, cfg(), "mV", overrides={"t_pos": tp_manual})
    assert r["pico_positivo"]["estado"] == MANUAL
    assert r["latencia_pico_positivo"]["valor"] == pytest.approx(3.5, abs=1e-6)
    assert r["pico_positivo"]["valor"] < truth[0]["pico_positivo"]
    assert r["pico_a_pico"]["estado"] == MANUAL


def test_region_stats_area_gaussiana():
    t = np.arange(20000) / FS
    sig = 0.001
    y = 2.0 * np.exp(-0.5 * ((t - 1.0) / sig) ** 2) + 0.3
    s = E.region_stats(y, FS, 0.0, 0.99, 1.01, "mV", baseline=0.3)
    assert s["area_neta"]["valor"] == pytest.approx(2.0 * 1.0 * np.sqrt(2 * np.pi), rel=1e-6)  # mV·ms
    assert s["maximo"]["valor"] == pytest.approx(2.3)
    assert s["t_maximo"]["valor"] == pytest.approx(1.0)
    assert s["pico_a_pico"]["valor"] == pytest.approx(2.0, abs=1e-6)


def test_umbral_automatico():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 1, 100000)
    assert E.auto_threshold(x, 5) == pytest.approx(5.0, rel=0.05)


def test_resumen_excluye_no_disponibles(clean):
    t, y, stim, truth = clean
    ev = [tr["t_evento_s"] for tr in truth] + [1.95]
    res = E.analyze_events(y, FS, 0.0, ev, cfg(), "mV")
    s = E.summarize(res)
    assert s["pico_a_pico"]["n"] == 4
    assert s["pico_a_pico"]["media"] == pytest.approx(np.mean([tr["pico_a_pico"] for tr in truth]), rel=1e-6)


@pytest.mark.parametrize("fs", [1000.0, 4000.0, 20000.0])
def test_independencia_de_fs(fs):
    t, y, stim, truth = biphasic_train(fs=fs, sigma_ms=1.0, lat_pos_ms=5, lat_neg_ms=12)
    c = cfg(win_end_ms=20, duration_method="ventana")
    r = E.measure_response(y, fs, 0.0, truth[1]["t_evento_s"], c, "mV")
    assert r["pico_a_pico"]["valor"] == pytest.approx(truth[1]["pico_a_pico"], rel=1e-3)
    assert r["duracion_entre_picos"]["valor"] == pytest.approx(7.0, abs=1000 / fs + 1e-9)
    area = (truth[1]["area_positiva_mV_ms"] + truth[1]["area_negativa_mV_ms"])
    assert r["area_neta"]["valor"] == pytest.approx(area, abs=1e-3)


def test_promedio_de_epocas_reduce_ruido():
    fs = 10000.0
    ev = tuple(0.1 + 0.05 * k for k in range(36))
    t, y, stim, truth = biphasic_train(fs=fs, duration=2.0, event_times=ev, amps_pos=(1.0,) * 36,
                                       amps_neg=(-1.0,) * 36, noise_sd=0.1, seed=7)
    ep = E.epochs(y, fs, 0.0, ev + (1.999,), pre_ms=5, post_ms=15)
    assert ep["excluidos"] == [36] and len(ep["incluidos"]) == 36
    assert ep["matriz"].shape == (36, 201)
    # el ruido del promedio baja ~1/sqrt(36) = 1/6
    pre = ep["t_ms"] < 0
    assert np.std(ep["media"][pre]) == pytest.approx(0.1 / 6, rel=0.3)
    r = E.measure_response(ep["media"], fs, ep["t_ms"][0] / 1000, 0.0, cfg(duration_method="ventana",
                                                                          base_start_ms=-5), "mV")
    assert r["pico_a_pico"]["valor"] == pytest.approx(2.0, abs=0.1)
    assert r["latencia_pico_positivo"]["valor"] == pytest.approx(4.0, abs=0.3)


def test_region_con_nan_interpola_y_avisa():
    y = np.ones(1000)
    y[500:510] = np.nan
    s = E.region_stats(y, 1000.0, 0.0, 0.4, 0.6, "mV")
    assert s["media"]["valor"] == pytest.approx(1.0)
    assert "interpoladas" in s["media"]["nota"]


def test_inicio_sobre_umbral_no_es_evento():
    x = np.ones(100)
    x[50:] = 0
    x[80] = 1
    ev = E.detect_events(x, 1000.0, 0.0, 0.5, "subida", 0.001)
    assert np.allclose(ev, [0.08])


def test_rechazo_de_epocas_por_amplitud():
    fs = 10000.0
    ev = (0.2, 0.7, 1.2, 1.7)
    t, y, stim, truth = biphasic_train(fs=fs, event_times=ev, amps_pos=(1,) * 4, amps_neg=(-1,) * 4)
    y = y.copy()
    y[int(1.205 * fs)] += 10.0  # artefacto en la tercera respuesta
    ep = E.epochs(y, fs, 0.0, ev, 5, 15, reject_abs=3.0)
    assert ep["rechazados"] == [2] and ep["incluidos"] == [0, 1, 3]
    assert np.max(ep["media"]) == pytest.approx(1.0, abs=1e-3)
    assert E.epochs(y, fs, 0.0, ev, 5, 15)["rechazados"] == []


def test_velocidades_y_extras_de_ventana():
    fs = 10000.0
    t, y, stim, truth = biphasic_train(fs=fs, offset=1.0)
    c = cfg(duration_method="ventana")
    r = E.measure_response(y, fs, 0.0, truth[0]["t_evento_s"], c, "mV")
    # gaussiana A=1 mV, σ=0,6 ms: pendiente máx = A/σ·e^(−1/2) en t = c − σ (mV/s)
    vmax = 1.0 / 0.0006 * np.exp(-0.5)
    assert r["velocidad_despolarizacion"]["valor"] == pytest.approx(vmax, rel=0.01)
    assert r["velocidad_despolarizacion"]["unidad"] == "mV/s"
    assert r["t_velocidad_despolarizacion_s"]["valor"] == pytest.approx(truth[0]["t_pico_positivo_s"] - 0.0006, abs=1.5e-4)
    assert r["velocidad_repolarizacion"]["valor"] < 0
    w0 = int(round((truth[0]["t_evento_s"] + 0.001) * fs))
    w1 = int(round((truth[0]["t_evento_s"] + 0.015) * fs)) + 1
    seg = y[w0:w1]
    assert r["integral_ventana"]["valor"] == pytest.approx(seg.sum() / fs)
    assert r["integral_rel_inicio"]["valor"] == pytest.approx((seg - seg[0]).sum() / fs)
    assert r["integral_rel_minimo"]["valor"] >= 0
    assert r["amplitud_max_menos_inicio"]["valor"] == pytest.approx(seg.max() - seg[0])


def test_areas_por_signo_y_duracion_de_fases_solucion_analitica():
    """N02: fase gaussiana A·exp(−t²/2σ²) por encima de h dura 2σ·√(2·ln(A/h)); su área es A·σ·√(2π)."""
    fs = 20000.0
    t, y, stim, truth = biphasic_train(fs=fs, duration=1.0, event_times=(0.3,), amps_pos=(1.0,), amps_neg=(-0.8,),
                                       lat_pos_ms=5.0, lat_neg_ms=10.0, sigma_ms=0.6)
    cfg = E.EvokedConfig(win_start_ms=1.0, win_end_ms=16.0, duration_method="porcentaje_pico", pct_peak=10.0)
    r = E.measure_response(y, fs, 0.0, 0.3, cfg, "mV")
    h = 0.1 * 1.0
    dp = 2 * 0.6 * np.sqrt(2 * np.log(1.0 / h))
    dn = 2 * 0.6 * np.sqrt(2 * np.log(0.8 / h))
    assert r["duracion_fase_positiva"]["valor"] == pytest.approx(dp, abs=2 / fs * 1000)
    assert r["duracion_fase_negativa"]["valor"] == pytest.approx(dn, abs=2 / fs * 1000)
    assert r["duracion_fase_positiva"]["estado"] == "automatica"
    # áreas por signo dentro de [inicio, fin] de la respuesta: el umbral del 10 % recorta la cola exterior de
    # cada fase (la izquierda de la positiva y la derecha de la negativa); fracción perdida = ½·erfc(√ln(A/h))
    from scipy.special import erfc
    ap, an = truth[0]["area_positiva_mV_ms"], truth[0]["area_negativa_mV_ms"]
    assert r["area_positiva"]["valor"] == pytest.approx(ap * (1 - 0.5 * erfc(np.sqrt(np.log(1.0 / h)))), rel=0.005)
    assert r["area_negativa"]["valor"] == pytest.approx(an * (1 - 0.5 * erfc(np.sqrt(np.log(0.8 / h)))), rel=0.005)
    assert r["area_neta"]["valor"] == pytest.approx(r["area_positiva"]["valor"] + r["area_negativa"]["valor"], abs=1e-9)
    assert r["area_absoluta"]["valor"] == pytest.approx(r["area_positiva"]["valor"] - r["area_negativa"]["valor"], abs=1e-9)
    # con «ventana» no hay umbral: la duración de fase no se inventa
    r2 = E.measure_response(y, fs, 0.0, 0.3, E.EvokedConfig(win_start_ms=1.0, win_end_ms=16.0,
                                                            duration_method="ventana"), "mV")
    assert r2["duracion_fase_positiva"]["valor"] is None and "umbral" in r2["duracion_fase_positiva"]["nota"]
