"""Pruebas de ECG con ECG ARTIFICIAL (suma de gaussianas) de tiempos R conocidos."""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis.common import NO_DISPONIBLE, PENDIENTE, MANUAL
from efanalyzer.synthetic.generators import synthetic_ecg


def _match(det, ref, tol):
    det = np.asarray(det)
    hits = sum(1 for r in ref if np.min(np.abs(det - r)) <= tol) if det.size else 0
    return hits


@pytest.mark.parametrize("species,hr,fs", [("rata", 360, 2000.0), ("rata", 420, 1000.0), ("humano", 72, 1000.0),
                                           ("raton", 600, 4000.0)])
def test_deteccion_r(species, hr, fs):
    t, y, truth = synthetic_ecg(fs=fs, duration=20, hr_bpm=hr, species="humano" if species == "humano" else "rata",
                                noise_sd=0.02)
    cfg = G.ECGConfig.from_preset(species)
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    ref = truth["r_times_s"]
    assert len(det["times"]) == len(ref)
    # tolerancia: 1 ms o 2 muestras (el ruido desplaza el máximo en crestas anchas)
    assert _match(det["times"], ref, max(2.0 / fs, 0.001)) == len(ref)


def test_r_con_polaridad_invertida_y_deriva():
    fs = 1000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=30, hr_bpm=72, species="humano", invert=True, wander_amp=0.5,
                                mains_hz=60, mains_amp=0.05, noise_sd=0.02)
    det = G.detect_r_peaks(y, fs, 0.0, G.ECGConfig.from_preset("humano"))
    assert det["polaridad"] == "negativa"
    assert len(det["times"]) == len(truth["r_times_s"])
    assert _match(det["times"], truth["r_times_s"], 3 / fs) == len(truth["r_times_s"])


def test_rr_y_fc():
    fs = 2000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=10, hr_bpm=300)
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    rr = G.rr_analysis(det["times"], cfg)
    assert rr["resumen"]["rr_media_ms"] == pytest.approx(200.0, abs=0.5)
    assert rr["resumen"]["fc_media_lpm"] == pytest.approx(300.0, abs=1.0)
    assert rr["latidos"][0]["RR"]["estado"] == NO_DISPONIBLE


def test_rr_atipico_pendiente():
    r = [0.0, 0.2, 0.4, 0.75, 0.95]
    out = G.rr_analysis(r, G.ECGConfig())
    estados = [b["RR"]["estado"] for b in out["latidos"][1:]]
    assert estados[2] == PENDIENTE and estados[0] != PENDIENTE
    assert out["resumen"]["n_rr_atipicos"] == 1


def test_qrs_asistido_es_pendiente_y_ordenado():
    fs = 4000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=5, hr_bpm=360, noise_sd=0.005)
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    q = G.qrs_assisted(y, fs, 0.0, det["indices"], cfg)
    valid = [b for b in q if b["estado"] != NO_DISPONIBLE]
    assert len(valid) >= len(q) - 2
    for b in valid:
        assert b["estado"] == PENDIENTE
        tr = det["times"][list(det["indices"]).index(b["R_idx"])]
        assert b["QRS_inicio"] < tr < b["QRS_fin"]
        width_ms = (b["QRS_fin"] - b["QRS_inicio"]) * 1000
        # modelo: Q en −6 ms y S en +6 ms con σ = 1.8 ms → ancho visible ≈ 12–25 ms
        assert 8.0 < width_ms < 30.0


def test_intervalos_desde_marcadores():
    beats = [
        {"P_inicio": (0.960, "manual"), "QRS_inicio": (1.000, "manual"), "QRS_fin": (1.020, "manual"),
         "T_pico": (1.040, "manual"), "T_fin": (1.060, "manual")},
        {"P_inicio": (1.120, "manual"), "QRS_inicio": (1.160, "asistido"), "QRS_fin": (1.180, "manual")},
    ]
    out = G.intervals_from_fiducials(beats)
    assert out[0]["PR_PQ"]["valor"] == pytest.approx(40.0)
    assert out[0]["QRS"]["valor"] == pytest.approx(20.0)
    assert out[0]["QT"]["valor"] == pytest.approx(60.0)
    assert out[0]["Tp_Te"]["valor"] == pytest.approx(20.0)
    assert out[0]["TQ"]["valor"] == pytest.approx(100.0)
    assert out[0]["QT"]["estado"] == MANUAL
    assert out[0]["TQ"]["estado"] == PENDIENTE  # QRS_inicio siguiente es asistido
    assert out[1]["QT"]["estado"] == NO_DISPONIBLE and out[1]["QT"]["valor"] is None
    assert out[1]["TQ"]["estado"] == NO_DISPONIBLE


def test_marcadores_inconsistentes():
    out = G.intervals_from_fiducials([{"QRS_inicio": (1.0, "manual"), "QRS_fin": (0.99, "manual")}])
    assert out[0]["QRS"]["estado"] == NO_DISPONIBLE


def test_senal_plana_no_inventa_latidos():
    y = np.zeros(5000)
    det = G.detect_r_peaks(y, 1000.0, 0.0, G.ECGConfig.from_preset("humano"))
    assert det["times"].size <= 1
    rr = G.rr_analysis(det["times"], G.ECGConfig())
    assert rr["latidos"] == [] or rr["latidos"][0]["RR"]["valor"] is None


@pytest.mark.parametrize("species,preset,fs,hr,c,sig", [("humano", "humano", 1000.0, 72, 0.25, 0.04),
                                                         ("rata", "rata", 4000.0, 360, 0.035, 0.007)])
def test_onda_T_tangente_solucion_analitica(species, preset, fs, hr, c, sig):
    # Gaussiana: pico en c; tangente de máxima pendiente (c+σ) corta la basal en c+2σ.
    t, y, truth = synthetic_ecg(fs=fs, duration=10, hr_bpm=hr, species=species, noise_sd=0.002)
    cfg = G.ECGConfig.from_preset(preset, t_end_method="tangente")  # el humano usa el trapecio desde N05
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = G.t_wave_assisted(y, fs, 0.0, det["indices"], cfg)
    ok = [r for r in res if r["estado"] == PENDIENTE]
    assert len(ok) >= len(res) - 1
    tol_pk = 0.002 if species == "humano" else 0.0006
    tol_end = 0.006 if species == "humano" else 0.0015
    for r in ok:
        tr = det["times"][list(det["indices"]).index(r["R_idx"])]
        assert r["T_pico"] - tr == pytest.approx(c, abs=tol_pk)
        assert r["T_fin"] - tr == pytest.approx(c + 2 * sig, abs=tol_end)


def test_onda_T_ausente_no_disponible():
    fs = 1000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=10, hr_bpm=72, species="humano", noise_sd=0.002)
    # quitar la onda T: restar las gaussianas T conocidas
    from efanalyzer.synthetic.generators import add_gaussian
    for tr in truth["r_times_s"]:
        add_gaussian(y, fs, tr + 0.25, 0.04, -0.3)
    cfg = G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = G.t_wave_assisted(y, fs, 0.0, det["indices"], cfg)
    assert sum(r["estado"] == NO_DISPONIBLE for r in res) >= len(res) - 1


@pytest.mark.parametrize("species,preset,fs,hr,c,sig", [("humano", "humano", 1000.0, 72, -0.16, 0.02),
                                                         ("rata", "rata", 4000.0, 360, -0.035, 0.004)])
def test_onda_P_tangente_solucion_analitica(species, preset, fs, hr, c, sig):
    # Gaussiana P centrada en c: la tangente de máxima pendiente (c−σ) corta la basal en c−2σ.
    t, y, truth = synthetic_ecg(fs=fs, duration=10, hr_bpm=hr, species=species, noise_sd=0.001)
    cfg = G.ECGConfig.from_preset(preset, p_onset_method="tangente")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg)
    ok = [r for r in res if r["estado"] == PENDIENTE]
    assert len(ok) >= len(res) - 1
    tol = 0.003 if species == "humano" else 0.0008
    for r in ok:
        tr = det["times"][list(det["indices"]).index(r["R_idx"])]
        assert r["P_pico"] - tr == pytest.approx(c, abs=tol)
        assert r["P_inicio"] - tr == pytest.approx(c - 2 * sig, abs=tol)


def test_sin_onda_P_no_disponible():
    from efanalyzer.synthetic.generators import add_gaussian
    fs = 1000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=10, hr_bpm=72, species="humano", noise_sd=0.002)
    for tr in truth["r_times_s"]:
        add_gaussian(y, fs, tr - 0.16, 0.02, -0.12)  # quitar P (como en fibrilación auricular)
    cfg = G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg)
    assert sum(r["estado"] == NO_DISPONIBLE for r in res) >= len(res) - 1


def test_qtc_formulas_valores_conocidos():
    assert G.qtc(60.0, 200.0, "Mitchell") == pytest.approx(60.0 / np.sqrt(2.0))
    assert G.qtc(400.0, 1000.0, "Bazett") == pytest.approx(400.0)
    assert G.qtc(400.0, 640.0, "Fridericia") == pytest.approx(400.0 / np.cbrt(0.64))
    assert G.qtc(60.0, 200.0, "ninguna") is None and G.qtc(None, 200.0, "Bazett") is None
    for k, (desc, ref, warn) in G.QTC_FORMULAS.items():
        assert k == "ninguna" or (ref and warn)  # toda fórmula lleva referencia y advertencia


def test_segmento_pr_distinto_de_intervalo_pr():
    beats = [{"P_inicio": (0.957, "manual"), "P_fin": (0.975, "manual"), "QRS_inicio": (1.000, "manual")}]
    iv = G.intervals_from_fiducials(beats)[0]
    assert iv["PR_PQ"]["valor"] == pytest.approx(43.0) and iv["segmento_PR_PQ"]["valor"] == pytest.approx(25.0)
    assert G.intervals_from_fiducials([{"QRS_inicio": (1.0, "manual")}])[0]["segmento_PR_PQ"]["valor"] is None


def test_calidad_de_latidos_detecta_latido_anomalo():
    fs = 2000.0
    t, y, truth = synthetic_ecg(fs=fs, duration=5, hr_bpm=360, noise_sd=0.005)
    rt = truth["r_times_s"]
    i = int(round(rt[5] * fs))
    y[i - 40:i + 40] = -y[i - 40:i + 40]  # latido 6 invertido (artefacto)
    q = G.beat_quality(y, fs, 0.0, rt, 0.07)
    r = dict(zip(q["incluidos"], q["r_por_latido"]))
    assert r[5] < 0.5 and q["r_mediana"] > 0.95
    q2 = G.beat_quality(y, fs, 0.0, rt, 0.07, exclude=[5])
    assert 5 not in q2["incluidos"] and q2["n"] == q["n"] - 1
