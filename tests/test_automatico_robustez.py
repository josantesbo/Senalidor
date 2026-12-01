"""Robustez del análisis automático con señales aleatorias o degeneradas.

Cada caso pasa por la cadena completa (archivo de texto → importación → análisis automático → informe HTML). Se
exige que no falle y que no invente resultados: en señales sin estructura (ruido, deriva, constante, rampa, un
escalón) no se detectan estímulos, eventos ni latidos, y todo valor numérico del informe es finito o falta.
"""
import math

import numpy as np
import pytest

from efanalyzer.synthetic.generators import write_labchart_txt


def _gen(kind, n, fs, rng):
    t = np.arange(n) / fs
    if kind == "gauss":
        return rng.normal(0, rng.uniform(1e-3, 2), n)
    if kind == "uniforme":
        return rng.uniform(-1, 1, n) * rng.uniform(1e-3, 5)
    if kind == "deriva":
        return np.cumsum(rng.normal(0, 0.01, n))
    if kind == "constante":
        return np.full(n, rng.uniform(-3, 3))
    if kind == "rampa":
        return np.linspace(rng.uniform(-2, 0), rng.uniform(0, 2), n) + rng.normal(0, 1e-3, n)
    if kind == "escalon":
        y = rng.normal(0, 0.01, n)
        y[n // 2:] += rng.uniform(0.5, 3)
        return y
    if kind == "rosa":  # ruido 1/f
        f = np.fft.rfftfreq(n, 1 / fs)
        s = (rng.normal(size=f.size) + 1j * rng.normal(size=f.size)) / np.sqrt(np.maximum(f, f[1] if f.size > 1 else 1))
        s[0] = 0
        return np.fft.irfft(s, n)
    if kind == "seno":
        return rng.uniform(0.1, 2) * np.sin(2 * np.pi * rng.uniform(0.5, 120) * t) + rng.normal(0, 0.01, n)
    if kind == "espiga":
        y = rng.normal(0, 0.01, n)
        y[rng.integers(0, n)] += rng.choice([-1, 1]) * rng.uniform(1, 50)
        return y
    if kind == "espigas_azar":
        y = rng.normal(0, 0.02, n)
        for i in rng.integers(0, n, rng.integers(2, 40)):
            y[i:i + rng.integers(1, 30)] += rng.normal(0, 3)
        return y
    if kind == "saturada":
        return np.clip(rng.normal(0, 3, n), -1, 1)
    if kind == "escala_extrema":
        return rng.normal(0, 1, n) * rng.choice([1e-9, 1e6])
    if kind == "cuantizada":
        return np.round(rng.normal(0, 0.003, n) / 0.001) * 0.001
    raise ValueError(kind)


SIN_ESTRUCTURA = ("gauss", "uniforme", "deriva", "constante", "rampa", "escalon", "rosa", "saturada",
                  "escala_extrema", "cuantizada")
TODOS = SIN_ESTRUCTURA + ("seno", "espiga", "espigas_azar")


def _numbers(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _numbers(v)
    elif isinstance(obj, (float, np.floating)):
        yield float(obj)


@pytest.fixture(scope="module")
def worker():
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from efanalyzer.gui.automation import _worker_window
    from efanalyzer.gui.main_window import MainWindow
    return _worker_window(MainWindow)


def _run(worker, tmp_path, chans, fs, name):
    from efanalyzer.gui.automation import analyze_recording, report_html
    from efanalyzer.io import importers as I
    from efanalyzer.core.model import Project
    n = len(next(iter(chans.values())))
    p = tmp_path / f"{name}.txt"
    write_labchart_txt(str(p), np.arange(n) / fs, chans, {k: "mV" for k in chans}, fs, decimals=12)
    worker._load(Project(name=name))
    worker.add_recordings(I.import_file(str(p)))
    worker.refresh_all()
    rep = analyze_recording(worker)
    html = report_html(rep)
    assert isinstance(html, str) and html
    bad = [v for v in _numbers(rep) if not math.isfinite(v)]
    assert not bad, f"{name}: valores no finitos en el informe: {bad[:5]}"
    worker.project.dirty = False
    return rep


@pytest.mark.parametrize("seed", range(12))
def test_senales_sin_estructura_no_producen_resultados(worker, tmp_path, seed):
    rng = np.random.default_rng(1000 + seed)
    fs = float(rng.choice([1000.0, 4000.0, 10000.0]))
    n = int(fs * rng.uniform(0.6, 4.0))  # > 0,5 s: no es un extracto
    kinds = rng.choice(SIN_ESTRUCTURA, size=int(rng.integers(1, 4)))
    chans = {f"Canal {i + 1}": _gen(k, n, fs, rng) for i, k in enumerate(kinds)}
    rep = _run(worker, tmp_path, chans, fs, f"azar_{seed}")
    funcs = {c["canal"]: c["funcion"] for c in rep["canales"]}
    assert "estimulo" not in funcs.values() and "ecg" not in funcs.values(), (list(kinds), funcs)
    assert rep["evocados"] == [] and rep["ecg"] == [], list(kinds)
    assert not worker.markers_of_kind("evento") and not worker.markers_of_kind("R")


@pytest.mark.parametrize("seed", range(16))
def test_cualquier_senal_no_rompe_el_analisis(worker, tmp_path, seed):
    rng = np.random.default_rng(2000 + seed)
    fs = float(rng.choice([200.0, 1000.0, 4000.0, 20000.0]))
    dur = float(rng.choice([0.01, 0.2, 0.5, 1.0, 3.0]))
    n = max(int(fs * dur), 4)
    kinds = rng.choice(TODOS, size=int(rng.integers(1, 5)))
    chans = {f"Canal {i + 1}": _gen(k, n, fs, rng) for i, k in enumerate(kinds)}
    _run(worker, tmp_path, chans, fs, f"cualquiera_{seed}")


def test_estimulo_sobre_ruido_puro_mide_sin_inventar_respuesta(worker, tmp_path):
    # un canal de estímulo real con un canal que solo tiene ruido: hay eventos, pero la ventana automática no
    # encuentra respuesta y debe decirlo en vez de medir ruido como si fuera una respuesta
    rng = np.random.default_rng(7)
    fs, n = 4000.0, 16000
    stim = np.zeros(n)
    for te in (0.5, 1.5, 2.5, 3.5):
        stim[int(te * fs):int(te * fs) + 4] = 5.0
    rep = _run(worker, tmp_path, {"Estimulo": stim, "Respuesta": rng.normal(0, 0.05, n)}, fs, "estimulo_ruido")
    funcs = [c["funcion"] for c in rep["canales"]]
    assert funcs == ["estimulo", "electrofisiologia"]
    assert any("no muestra una respuesta distinguible" in a for a in rep["avisos"]), rep["avisos"]


def test_rampas_y_derivas_no_son_ecg():
    # hallazgo del barrido aleatorio: en una rampa con ruido fino los «latidos» (máximos del ruido, regulares por el
    # periodo refractario del detector) se parecían con r ≈ 1 por la tendencia común; en una deriva aleatoria los
    # máximos alineados tienen forma de «tienda» y también se parecían
    from efanalyzer.analysis import auto as A
    rng = np.random.default_rng(11)
    for k in range(40):
        fs = float(rng.choice([200.0, 1000.0, 4000.0]))
        n = int(fs * rng.uniform(1.0, 5.0))
        v = _gen("rampa" if k % 2 else "deriva", n, fs, rng)
        assert A.classify_channel(v, fs)["funcion"] != "ecg", (k, fs)


def test_ecg_con_deriva_fuerte_de_la_basal_se_reconoce():
    from efanalyzer.analysis import auto as A
    from efanalyzer.synthetic.generators import synthetic_ecg
    _, e, _ = synthetic_ecg(fs=1000.0, duration=20.0, hr_bpm=330.0, noise_sd=0.05, wander_amp=3.0, rr_jitter_ms=3.0)
    c = A.classify_channel(e, 1000.0)
    assert c["funcion"] == "ecg" and c["datos"]["r_sin_tendencia"] > 0.9


@pytest.mark.parametrize("preset", ["rata", "humano", "raton"])
def test_ondas_lisas_periodicas_no_son_ecg(preset):
    # una respiración o una senoide son periódicas y se parecen de un ciclo a otro, pero no tienen un QRS: no deben
    # recibir R ni fiduciales. Incluye senoides rápidas que el detector toma cada 2 o 3 ciclos.
    from efanalyzer.analysis import auto as A
    rng = np.random.default_rng(23)
    for fs in (200.0, 1000.0, 4000.0):
        t = np.arange(int(15 * fs)) / fs
        for f in (1.0, 2.0, 2.2, 5.0, 8.0, 12.0, 20.0):
            v = np.sin(2 * np.pi * f * t) * rng.uniform(0.1, 3) + rng.normal(0, 0.02, t.size)
            assert A.classify_channel(v, fs, preset)["funcion"] != "ecg", (fs, f)
        for rate in (1.0, 1.4, 2.0, 3.0):  # inspiración rápida, espiración exponencial
            ph = (t * rate) % 1
            v = np.where(ph < 0.35, np.sin(np.pi * ph / 0.35 / 2), np.exp(-(ph - 0.35) * 6)) + rng.normal(0, 0.02, t.size)
            assert A.classify_channel(v, fs, preset)["funcion"] != "ecg", (fs, rate)


@pytest.mark.parametrize("species,hr", [("rata", 250), ("rata", 550), ("raton", 600), ("humano", 50), ("humano", 180)])
def test_ecg_sintetico_sigue_reconociendose(species, hr):
    from efanalyzer.analysis import auto as A
    from efanalyzer.synthetic.generators import synthetic_ecg
    for fs in (1000.0, 4000.0):
        _, e, _ = synthetic_ecg(fs=fs, duration=15.0, hr_bpm=hr, species=species, noise_sd=0.05, wander_amp=1.0,
                                rr_jitter_ms=3.0)
        c = A.classify_channel(e, fs, species)
        assert c["funcion"] == "ecg", (fs, c["motivo"])
        assert c["datos"]["tau_qrs_ms"] < A.ECG_MAX_TAU_MS[species] / 2
        assert c["datos"]["autocorrelacion_dentro_rr"] < A.ECG_MAX_SUB_RR_AC


def test_umbral_de_estimulo_incluye_pulsos_pequenos_pero_no_otras_ondas():
    from efanalyzer.analysis import auto as A
    from efanalyzer.synthetic.generators import synthetic_ecg
    fs = 4000.0
    n = int(fs * 10)
    stim = np.zeros(n)
    levels = [0.2, 0.5, 1.0, 2.0, 5.0]  # curva entrada-salida de 25 veces
    for k, te in enumerate(np.arange(0.5, 9.5, 0.5)):
        i = int(te * fs)
        stim[i:i + 4] = levels[k % len(levels)]
    th = A.stimulus_threshold(stim, fs=fs)
    assert th["umbral"] == pytest.approx(0.1) and "más pequeño" in th["criterio"]
    assert A.stimulus_threshold(stim)["umbral"] == pytest.approx(1.0)  # sin fs: criterio anterior
    # ECG acoplado (ondas redondeadas, no pulsos): no baja el umbral
    _, e, _ = synthetic_ecg(fs=fs, duration=10.0, hr_bpm=330.0)
    big = np.zeros(n)
    big[int(fs):int(fs) + 4] = 5.0
    big[int(5 * fs):int(5 * fs) + 4] = 5.0
    th2 = A.stimulus_threshold(big + 0.3 * e, fs=fs)
    assert th2["umbral"] > 0.3 * 1.0  # por encima de las R acopladas (0,3)
