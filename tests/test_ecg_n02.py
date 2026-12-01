"""ECG (N02): cota de ruido por cuantización, polaridad de P, coherencia entre latidos y
traslado de fiduciales desde el latido promedio. Todo con señales sintéticas de solución conocida."""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis.common import NO_DISPONIBLE, PENDIENTE
from efanalyzer.synthetic.generators import add_gaussian, synthetic_ecg


def test_paso_de_cuantizacion():
    rng = np.random.default_rng(0)
    x = np.round(rng.normal(0, 0.05, 5000), 3)
    assert G.quantization_step(x) == pytest.approx(0.001, rel=1e-6)
    assert G.quantization_step(np.full(100, 2.5)) == 0.0
    assert G.quantization_step(np.array([np.nan, 1.0])) == 0.0
    assert G.quantization_step(rng.normal(0, 1, 1000)) < 0.01


def test_senal_cuantizada_no_toma_un_escalon_de_redondeo_por_onda_P():
    # ECG de rata sin ruido y redondeado a 0,001 (como una exportación de 3 decimales) en el que la
    # «onda P» mide un solo escalón de cuantización. La 2.ª diferencia vale 0 casi siempre: sin la cota
    # q/√12, σ ≈ 0 y ese escalón pasaría el umbral de 5σ como si fuera una onda P.
    fs = 4000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=6, hr_bpm=360, species="rata", noise_sd=0.0)
    for tr in truth["r_times_s"]:
        add_gaussian(y, fs, tr - 0.035, 0.004, -0.099)  # P de 0,001: un escalón tras el redondeo
    y = np.round(y, 3)
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg)
    assert sum(r["estado"] == NO_DISPONIBLE for r in res) >= len(res) - 1


def _ecg_con_deflexion_negativa(fs=4000.0):
    t, y, truth = synthetic_ecg(fs=fs, duration=6, hr_bpm=300, species="rata", noise_sd=0.0005)
    for tr in truth["r_times_s"]:
        add_gaussian(y, fs, tr - 0.020, 0.003, -0.16)  # deflexión negativa mayor que P, entre P y QRS
    return y, truth


def test_polaridad_de_P_elegible():
    fs = 4000.0
    y, truth = _ecg_con_deflexion_negativa(fs)
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    qon = [r["R_idx"] / fs - 0.012 for r in [{"R_idx": i} for i in det["indices"]]]  # QRS_inicio fijo
    pos = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg, qon, p_polarity="positiva")
    neg = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg, qon, p_polarity="negativa")
    auto = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg, qon)
    rt = det["times"]
    okp = [(r, t) for r, t in zip(pos, rt) if r["estado"] == PENDIENTE]
    okn = [(r, t) for r, t in zip(neg, rt) if r["estado"] == PENDIENTE]
    assert len(okp) >= len(pos) - 1 and len(okn) >= len(neg) - 1
    for r, t in okp:
        assert r["P_pico"] - t == pytest.approx(-0.035, abs=0.0008)
        assert r["amplitud_P"] > 0
    for r, t in okn:
        assert r["P_pico"] - t == pytest.approx(-0.020, abs=0.0015)
        assert r["amplitud_P"] < 0
    # en automático gana la mayor |deflexión| (la negativa): por eso la polaridad es elegible
    assert all(r["amplitud_P"] < 0 for r in auto if r["estado"] == PENDIENTE)
    with pytest.raises(ValueError):
        G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg, qon, p_polarity="bifasica")


def test_dispersion_detecta_dos_grupos_y_discrepantes():
    d = G.fiducial_dispersion([-56.5, -36.0, -57.0, -36.5, -56.0, -35.5, -36.2, -56.8, None])
    assert d["n"] == 8 and d["bimodal"]
    assert d["grupos_ms"] == pytest.approx([-56.65, -36.1], abs=0.3)
    d = G.fiducial_dispersion([25.0, 25.5, 26.0, 25.75, 26.25, 25.5, 40.0])
    assert not d["bimodal"] and d["discrepantes"] == [6]
    assert d["mediana_ms"] == pytest.approx(25.75)
    d = G.fiducial_dispersion([None, None])
    assert d["n"] == 0 and d["mediana_ms"] is None and not d["bimodal"]
    # un único latido aislado no forma un «grupo»: es discrepante, no bimodal
    d = G.fiducial_dispersion([10.0] * 9 + [30.0])
    assert not d["bimodal"] and d["discrepantes"] == [9]


def _plantilla(y, fs, r_times):
    q = G.beat_quality(y, fs, 0.0, list(r_times), 0.08)
    return q["t_ms"], q["media"]


def test_traslado_desde_plantilla_sigue_desplazamientos_conocidos():
    # T desplazada en cada latido una cantidad conocida (múltiplo de la muestra); P fija.
    fs = 4000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=5, hr_bpm=300, species="rata", noise_sd=0.0005)
    rts = truth["r_times_s"]
    shifts = np.array([0.0, 1.0, -1.5, 2.0, -0.75, 0.5, -2.0, 1.25] * 5)[:len(rts)]  # ms
    for tr, s in zip(rts, shifts):
        add_gaussian(y, fs, tr + 0.035, 0.007, -0.25)          # quita la T del modelo
        add_gaussian(y, fs, tr + 0.035 + s / 1000, 0.007, 0.25)  # y la pone desplazada
    idx = np.round(np.asarray(rts) * fs).astype(int)
    tt, tpl = _plantilla(y, fs, rts)
    off_t = 35.0 + float(np.mean(shifts))  # la plantilla promedia los desplazamientos
    res = G.propagate_fiducials(y, fs, 0.0, idx, tt, tpl, {"T_pico": off_t, "P_inicio": -43.0},
                                search_ms=4.0, window_ms=10.0)
    for b, tr, s in zip(res, rts, shifts):
        assert b["T_pico"]["t"] is not None
        got = (b["T_pico"]["t"] - idx[list(res).index(b)] / fs) * 1000
        assert got - off_t == pytest.approx(s - np.mean(shifts), abs=0.5)
        assert b["P_inicio"]["t"] is not None
        assert (b["P_inicio"]["t"] - idx[list(res).index(b)] / fs) * 1000 == pytest.approx(-43.0, abs=0.3)


def test_traslado_sin_busqueda_copia_la_posicion():
    fs = 2000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=4, hr_bpm=300, species="rata", noise_sd=0.001)
    idx = np.round(np.asarray(truth["r_times_s"]) * fs).astype(int)
    tt, tpl = _plantilla(y, fs, truth["r_times_s"])
    res = G.propagate_fiducials(y, fs, 0.0, idx, tt, tpl, {"QRS_inicio": -10.0}, search_ms=0.0)
    for i, b in zip(idx, res):
        assert b["QRS_inicio"]["t"] == pytest.approx(i / fs - 0.010, abs=1e-9)


def test_traslado_no_asigna_si_la_forma_local_no_se_parece():
    fs = 4000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=4, hr_bpm=300, species="rata", noise_sd=0.0005)
    rts = truth["r_times_s"]
    idx = np.round(np.asarray(rts) * fs).astype(int)
    tt, tpl = _plantilla(y, fs, rts)
    y2 = y.copy()
    k = 3
    add_gaussian(y2, fs, rts[k] + 0.035, 0.007, -0.25)   # el latido 3 pierde la T
    add_gaussian(y2, fs, rts[k] + 0.030, 0.002, -0.4)    # y gana una deflexión estrecha opuesta
    res = G.propagate_fiducials(y2, fs, 0.0, idx, tt, tpl, {"T_pico": 35.0})
    assert res[k]["T_pico"]["t"] is None and "forma local" in res[k]["T_pico"]["nota"]
    assert sum(b["T_pico"]["t"] is not None for b in res) == len(res) - 1


def test_traslado_en_rampa_no_refina():
    # En un tramo lineal la correlación no localiza nada: se conserva la posición de la plantilla.
    fs = 1000.0
    x = np.zeros(4000)
    r_idx = [1000, 2000, 3000]
    for r in r_idx:
        x[r - 50:r + 50] = np.linspace(0, 1, 100)
    tt = np.arange(-200, 201) * 1.0
    tpl = x[800:1201]
    res = G.propagate_fiducials(x, fs, 0.0, r_idx, tt, tpl, {"T_fin": 0.0}, search_ms=5.0, window_ms=10.0)
    for r, b in zip(r_idx, res):
        assert b["T_fin"]["t"] == pytest.approx(r / fs)
        assert b["T_fin"]["desplazamiento_ms"] == 0


def test_traslado_valida_plantilla():
    with pytest.raises(ValueError):
        G.propagate_fiducials(np.zeros(100), 1000.0, 0.0, [50], [0.0, 1.0], [0.0], {"T_fin": 0.0})


def test_traslado_en_tramo_plano_con_la_de_entre_latidos():
    # fiducial en la basal plana tras la T (+75 ms): con ruido, la correlación del tramo mide ruido
    fs = 4000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=6, hr_bpm=300, species="rata", noise_sd=0.01)
    rts = truth["r_times_s"]
    idx = np.round(np.asarray(rts) * fs).astype(int)
    q = G.beat_quality(y, fs, 0.0, list(rts), 0.08)
    sin = G.propagate_fiducials(y, fs, 0.0, idx, q["t_ms"], q["media"], {"T_fin": 75.0}, window_ms=4.0)
    con = G.propagate_fiducials(y, fs, 0.0, idx, q["t_ms"], q["media"], {"T_fin": 75.0}, window_ms=4.0,
                                template_sd=q["de"])
    assert sum(b["T_fin"]["t"] is None for b in sin) > 0  # sin la DE se rechazaban por «forma distinta»
    assert all(b["T_fin"]["t"] is not None and "sin forma distinguible" in b["T_fin"]["nota"] for b in con)
    for i, b in zip(idx, con):
        assert b["T_fin"]["t"] == pytest.approx(i / fs + 0.075, abs=0.5 / fs)
    # donde sí hay forma (pico de T), un latido distinto se sigue rechazando aunque se pase la DE
    y2 = y.copy()
    add_gaussian(y2, fs, rts[3] + 0.035, 0.007, -0.25)
    add_gaussian(y2, fs, rts[3] + 0.030, 0.002, -0.4)
    res = G.propagate_fiducials(y2, fs, 0.0, idx, q["t_ms"], q["media"], {"T_pico": 35.0}, template_sd=q["de"])
    assert res[3]["T_pico"]["t"] is None
    with pytest.raises(ValueError):
        G.propagate_fiducials(y, fs, 0.0, idx, q["t_ms"], q["media"], {"T_fin": 75.0}, template_sd=[1.0])
