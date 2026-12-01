"""S100 (S8, puerta G5): corpus sintético de ECG difícil con verdad conocida, para humano, rata y ratón.

Condiciones: limpio, ruido blanco (moderado y extremo), ruido de alta frecuencia tipo EMG (moderado y extremo),
deriva de la línea de base, interferencia de red, amplitud baja, QRS deformado, pérdida de señal, saturación,
ectópicos, pausas, cambios de amplitud, señal parcialmente perdida, QRS doble y artefactos de movimiento.

Cada registro trae su verdad: tiempos de R reales (incluidos los ectópicos y excluidos los que caen en tramos sin
señal), tipo de cada latido, tramos no evaluables (sin señal, planos, saturación total o ruido que tapa el QRS) y
los parámetros de generación. Todo es sintético; nada procede de registros del laboratorio.
"""
from __future__ import annotations

import numpy as np

from .generators import add_gaussian

CONDITIONS = ("limpio", "ruido_blanco", "ruido_blanco_extremo", "ruido_alta_frecuencia", "emg_extremo",
              "deriva_linea_base", "red_50_60", "amplitud_baja", "qrs_deformado", "perdida_senal", "saturacion",
              "ectopicos", "pausas", "cambios_amplitud", "parcialmente_perdida", "qrs_doble", "artefactos")
# condiciones cuyas ventanas pueden ser no evaluables según la verdad (el resto es evaluable de principio a fin)
NON_EVALUABLE_CONDITIONS = ("ruido_blanco_extremo", "emg_extremo", "perdida_senal", "parcialmente_perdida",
                            "saturacion")

SPECIES_MODEL = {
    # fs (Hz), FC (lpm), ondas: (desplazamiento s, sigma s, amplitud mV) respecto de R, ancho de EMG (Hz)
    "humano": dict(fs=500.0, hr=(55.0, 95.0), duration=60.0,
                   waves=dict(P=(-0.16, 0.02, 0.12), Q=(-0.025, 0.008, -0.15), R=(0.0, 0.010, 1.0),
                              S=(0.025, 0.008, -0.25), T=(0.25, 0.04, 0.3)),
                   emg=(20.0, 150.0), wander_hz=0.3, resp_hz=0.25),
    "rata": dict(fs=2000.0, hr=(300.0, 420.0), duration=30.0,
                 waves=dict(P=(-0.035, 0.004, 0.10), Q=(-0.006, 0.0018, -0.12), R=(0.0, 0.0025, 1.0),
                            S=(0.006, 0.0018, -0.30), T=(0.035, 0.007, 0.25)),
                 emg=(60.0, 400.0), wander_hz=1.2, resp_hz=1.3),
    "raton": dict(fs=4000.0, hr=(480.0, 680.0), duration=20.0,
                  waves=dict(P=(-0.025, 0.003, 0.10), Q=(-0.004, 0.0012, -0.12), R=(0.0, 0.0017, 1.0),
                             S=(0.004, 0.0012, -0.30), T=(0.022, 0.005, 0.22)),
                  emg=(80.0, 600.0), wander_hz=2.5, resp_hz=2.8),
}


def _band_noise(rng, n, fs, lo, hi, sd):
    from scipy import signal as sps
    w = rng.normal(0, 1, n)
    hi = min(hi, 0.45 * fs)
    b, a = sps.butter(4, [lo / (0.5 * fs), hi / (0.5 * fs)], btype="band")
    y = sps.filtfilt(b, a, w)
    s = np.std(y)
    return y * (sd / s) if s > 0 else y


def generate(condition: str, species: str = "humano", seed: int = 1, duration: float | None = None,
             fs: float | None = None) -> dict:
    """Un registro sintético con su verdad. Devuelve {"t", "x", "fs", "verdad"}."""
    if condition not in CONDITIONS:
        raise ValueError(f"condición desconocida: {condition}")
    m = SPECIES_MODEL[species]
    rng = np.random.default_rng(seed)
    fs = float(fs or m["fs"])
    dur = float(duration or m["duration"])
    n = int(round(dur * fs))
    t = np.arange(n) / fs
    hr = rng.uniform(*m["hr"])
    rr0 = 60.0 / hr
    # serie de RR con modulación respiratoria y variación lenta (HRV realista y conocida)
    beats, kinds = [], []
    tr = 0.3 + rng.uniform(0, rr0)
    k = 0
    while tr < dur - 0.3:
        beats.append(tr)
        kind = "normal"
        nxt = rr0 * (1 + 0.03 * np.sin(2 * np.pi * m["resp_hz"] * tr) + 0.01 * rng.normal())
        if condition == "ectopicos" and k > 3 and k % 8 == 0:
            # el latido actual es prematuro (62 % del RR) y lo sigue una pausa compensadora completa (2·RR)
            beats[-1] = beats[-2] + 0.62 * rr0
            kind = "ectopico"
            tr = beats[-1]
            nxt = 1.38 * rr0
        if condition == "pausas" and k > 3 and k % 12 == 0:
            nxt = 2.1 * rr0  # pausa: falta un latido de verdad (no es pérdida de señal)
        kinds.append(kind)
        tr += nxt
        k += 1
    beats = np.asarray(beats)
    x = np.zeros(n)
    w = m["waves"]
    widen = 3.0 if condition == "qrs_deformado" else 1.0
    for b, kind in zip(beats, kinds):
        amp = 1.0
        if condition == "cambios_amplitud":
            seg = int(b // (dur / 4))
            amp = (1.0, 0.3, 1.5, 0.6)[min(seg, 3)]
        if kind == "ectopico":  # ancho, sin P, polaridad de T invertida
            add_gaussian(x, fs, b, w["R"][1] * 3.5, 1.1 * amp)
            add_gaussian(x, fs, b + w["S"][0] * 3, w["S"][1] * 3, -0.5 * amp)
            add_gaussian(x, fs, b + w["T"][0] * 1.2, w["T"][1] * 1.3, -0.4 * amp)
            continue
        for name, (dt, sg, a) in w.items():
            sgx = sg * widen if name in ("Q", "R", "S") else sg
            add_gaussian(x, fs, b + dt, sgx, a * amp)
        if condition == "qrs_doble":
            add_gaussian(x, fs, b + 2.4 * w["R"][1] * 2, w["R"][1], 0.75 * amp)
    unevaluable = np.zeros(n, dtype=bool)
    lost = np.zeros(n, dtype=bool)
    r_amp = 1.0
    if condition == "amplitud_baja":
        x *= 0.05
        r_amp = 0.05
        x += rng.normal(0, 0.004, n)
    noise_floor = 0.01 * r_amp
    x += rng.normal(0, noise_floor, n)
    if condition == "ruido_blanco":
        x += rng.normal(0, 0.12, n)
    elif condition == "ruido_blanco_extremo":
        x += rng.normal(0, 2.5, n)
        unevaluable[:] = True
    elif condition == "ruido_alta_frecuencia":
        x += _band_noise(rng, n, fs, *m["emg"], 0.15)
    elif condition == "emg_extremo":
        a0, a1 = int(0.3 * n), int(0.7 * n)
        x[a0:a1] += _band_noise(rng, a1 - a0, fs, *m["emg"], 3.0)
        unevaluable[a0:a1] = True
    elif condition == "deriva_linea_base":
        x += 1.2 * np.sin(2 * np.pi * m["wander_hz"] * t) + 0.4 * np.sin(2 * np.pi * m["wander_hz"] * 0.37 * t)
    elif condition == "red_50_60":
        x += 0.25 * np.sin(2 * np.pi * 60.0 * t)
    elif condition == "perdida_senal":
        for frac in (0.25, 0.65):
            a0 = int(frac * n)
            a1 = min(a0 + int(0.12 * n), n)
            x[a0:a1] = 0.0
            lost[a0:a1] = True
    elif condition == "parcialmente_perdida":
        a0 = int(0.5 * n)
        x[a0:] = np.nan
        lost[a0:] = True
    elif condition == "saturacion":
        x = np.clip(x, -0.35, 0.7)  # recorta los R: los R siguen ahí, pero recortados
        a0, a1 = int(0.4 * n), int(0.55 * n)
        x[a0:a1] = 0.7  # electrodo pegado al extremo: sin señal
        lost[a0:a1] = True
    elif condition == "artefactos":
        for _ in range(int(dur / 6)):
            c = rng.uniform(0.5, dur - 0.5)
            add_gaussian(x, fs, c, 0.03 if species == "humano" else 0.008, rng.choice((-1, 1)) * 3.0)
    unevaluable |= lost
    keep = ~lost[np.clip(np.round(beats * fs).astype(int), 0, n - 1)]
    truth = {"condicion": condition, "especie": species, "semilla": seed, "fs_hz": fs, "duracion_s": dur,
             "fc_nominal_lpm": hr, "r_times_s": beats[keep].tolist(), "tipos": [k for k, ok in zip(kinds, keep) if ok],
             "r_times_todos_s": beats.tolist(), "no_evaluable": unevaluable, "sin_senal": lost,
             "amplitud_r_mv": r_amp, "condicion_no_evaluable": condition in NON_EVALUABLE_CONDITIONS}
    return {"t": t, "x": x, "fs": fs, "verdad": truth}


def window_truth(truth: dict, fs: float, window_s: float, n: int) -> list[bool]:
    """Para cada ventana del análisis de calidad: ¿no evaluable según la verdad? (más de la mitad del tiempo)."""
    win = max(int(round(window_s * fs)), 1)
    edges = list(range(0, n, win))
    if len(edges) > 1 and n - edges[-1] < 0.5 * win:
        edges = edges[:-1]
    out = []
    ne = truth["no_evaluable"]
    for i, a in enumerate(edges):
        b = edges[i + 1] if i + 1 < len(edges) else n
        out.append(bool(ne[a:b].mean() > 0.5))
    return out
