"""Caracterización del rango de funcionamiento con señales SINTÉTICAS (simulación repetida).

Escribe docs/CARACTERIZACION_SINTETICA.md. No es validación experimental: describe cómo se
degradan los algoritmos al aumentar el ruido en los modelos sintéticos del proyecto.

Uso: python tools/caracterizacion_sintetica.py
"""
import os
import platform
import sys
import time
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.analysis import evoked as E  # noqa: E402
from efanalyzer.dsp import transforms as T  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg  # noqa: E402

SEEDS = (11, 12, 13)


def match(det, ref, tol):
    det = np.sort(np.asarray(det))
    ref = np.asarray(ref)
    used = np.zeros(det.size, bool)
    tp, errs = 0, []
    for r in ref:
        if det.size == 0:
            break
        i = int(np.argmin(np.abs(det - r)))
        if not used[i] and abs(det[i] - r) <= tol:
            used[i] = True
            tp += 1
            errs.append(abs(det[i] - r))
    return tp, det.size - tp, ref.size - tp, np.asarray(errs)


def r_detection_table():
    rows = []
    fs = 2000.0
    for noise in (0.01, 0.05, 0.1, 0.2, 0.3, 0.5):
        TP = FP = FN = 0
        errs = []
        for s in SEEDS:
            t, y, tr = synthetic_ecg(fs=fs, duration=30, hr_bpm=360, rr_jitter_ms=8, noise_sd=noise, seed=s,
                                     wander_amp=0.2, mains_hz=60, mains_amp=0.05)
            d = G.detect_r_peaks(y, fs, 0.0, G.ECGConfig.from_preset("rata"))
            tp, fp, fn, e = match(d["times"], tr["r_times_s"], 0.010)
            TP, FP, FN = TP + tp, FP + fp, FN + fn
            errs.extend(e)
        errs = np.asarray(errs) * 1000
        rows.append((noise, TP / max(TP + FN, 1), TP / max(TP + FP, 1),
                     float(np.median(errs)) if errs.size else float("nan"),
                     float(np.percentile(errs, 95)) if errs.size else float("nan"), TP + FN))
    return rows


def fiducial_table():
    rows = []
    fs = 4000.0
    cfg = G.ECGConfig.from_preset("rata")
    for noise in (0.005, 0.01, 0.02, 0.05):
        et, ep, nt, npp, ntot = [], [], 0, 0, 0
        for s in SEEDS:
            t, y, tr = synthetic_ecg(fs=fs, duration=10, hr_bpm=360, noise_sd=noise, seed=s)
            d = G.detect_r_peaks(y, fs, 0.0, cfg)
            tw = G.t_wave_assisted(y, fs, 0.0, d["indices"], cfg)
            pw = G.p_wave_assisted(y, fs, 0.0, d["indices"], cfg)
            ntot += len(d["times"])
            for r, R in zip(tw, d["times"]):
                if r["T_fin"] is not None:
                    nt += 1
                    et.append((r["T_fin"] - R - 0.049) * 1000)
            for r, R in zip(pw, d["times"]):
                if r["P_inicio"] is not None:
                    npp += 1
                    ep.append((r["P_inicio"] - R + 0.043) * 1000)
        et, ep = np.abs(et), np.abs(ep)
        rows.append((noise, nt / ntot, float(np.median(et)) if et.size else float("nan"),
                     float(np.percentile(et, 95)) if et.size else float("nan"), npp / ntot,
                     float(np.median(ep)) if ep.size else float("nan"),
                     float(np.percentile(ep, 95)) if ep.size else float("nan")))
    return rows


def evoked_table():
    rows = []
    fs = 10000.0
    ev = tuple(0.1 + 0.05 * k for k in range(30))
    cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=15, base_start_ms=-10, base_end_ms=-1.5,
                         duration_method="ventana")
    for noise in (0.0, 0.02, 0.05, 0.1, 0.2):
        raw_b, lp_b, avg_b = [], [], []
        for s in SEEDS:
            t, y, stim, tr = biphasic_train(fs=fs, duration=1.7, event_times=ev, amps_pos=(1.0,) * 30,
                                            amps_neg=(-1.0,) * 30, noise_sd=noise, seed=s)
            ylp = T.bandpass(y, fs, 0.0, 1000.0, order=4)
            for sig, store in ((y, raw_b), (ylp, lp_b)):
                res = E.analyze_events(sig, fs, 0.0, ev, cfg, "mV")
                store.extend(r["pico_a_pico"]["valor"] - 2.0 for r in res)
            ep = E.epochs(y, fs, 0.0, ev, 10, 15)
            ra = E.measure_response(ep["media"], fs, ep["t_ms"][0] / 1000, 0.0, cfg, "mV")
            avg_b.append(ra["pico_a_pico"]["valor"] - 2.0)
        rows.append((noise, np.mean(raw_b), np.std(raw_b, ddof=1), np.mean(lp_b), np.std(lp_b, ddof=1),
                     np.mean(avg_b)))
    return rows


def main():
    t0 = time.time()
    rd, fd, evk = r_detection_table(), fiducial_table(), evoked_table()
    out = os.path.join(ROOT, "docs", "CARACTERIZACION_SINTETICA.md")
    L = ["# Caracterización con señales sintéticas", "",
         "> **Aviso.** Simulación con los modelos sintéticos del proyecto. Describe cómo se degradan los algoritmos "
         "con el ruido en esos modelos; no sustituye la validación con registros reales.", "",
         f"- Generado: {datetime.now().isoformat(timespec='seconds')} · Señalidor {__version__} · Python "
         f"{platform.python_version()} · NumPy {np.__version__}",
         f"- Script: `tools/caracterizacion_sintetica.py` · semillas {SEEDS} · duración de cálculo "
         f"{time.time() - t0:.0f} s", "",
         "## Detección de R (preajuste rata)", "",
         "ECG gaussiano tipo rata, 360 lpm con variación de RR (DE 8 ms), fs 2 kHz, R = 1 mV, deriva 0,2 mV a 0,3 Hz "
         "y 60 Hz de 0,05 mV, 30 s por semilla. Acierto si el R detectado está a ≤ 10 ms del verdadero.", "",
         "| Ruido DE (mV) | Sensibilidad | VPP | Error mediano (ms) | Error P95 (ms) | R verdaderos |",
         "|---:|---:|---:|---:|---:|---:|"]
    for n, se, ppv, med, p95, tot in rd:
        L.append(f"| {n:g} | {se:.4f} | {ppv:.4f} | {med:.3f} | {p95:.3f} | {tot} |")
    L += ["", "## Fin de T e inicio de P asistidos (modelo rata)", "",
          "fs 4 kHz, 360 lpm, 10 s por semilla. Referencias analíticas: fin de T = R + 49 ms; inicio de P = R − 43 ms. "
          "Disponibles = fracción de latidos con valor (el resto queda como no disponible).", "",
          "| Ruido DE (mV) | T disponibles | T error mediano (ms) | T error P95 (ms) | P disponibles | "
          "P error mediano (ms) | P error P95 (ms) |", "|---:|---:|---:|---:|---:|---:|---:|"]
    for n, ft, tm, t95, fp, pm, p95 in fd:
        L.append(f"| {n:g} | {ft:.3f} | {tm:.3f} | {t95:.3f} | {fp:.3f} | {pm:.3f} | {p95:.3f} |")
    L += ["", "## Sesgo del pico a pico en evocados", "",
          "Potencial bifásico de 2 mV pico a pico (σ = 0,6 ms), fs 10 kHz, 30 eventos × 3 semillas. Sesgo = media de "
          "(medido − 2 mV). «Pasa bajos» aplica Butterworth de 1 kHz antes de medir; «promedio» mide la media de las "
          "30 respuestas alineadas.", "",
          "| Ruido DE (mV) | Sesgo sin filtrar | DE sin filtrar | Sesgo con pasa bajos | DE con pasa bajos | "
          "Sesgo del promedio |", "|---:|---:|---:|---:|---:|---:|"]
    for n, rb, rs, lb, ls, ab in evk:
        L.append(f"| {n:g} | {rb:+.4f} | {rs:.4f} | {lb:+.4f} | {ls:.4f} | {np.mean(ab):+.4f} |")
    L += ["", "Lectura: el máximo y el mínimo tomados sobre ruido sesgan el pico a pico hacia arriba; filtrar o "
          "promediar reduce ese sesgo. Las cifras dependen del modelo sintético y no deben trasladarse sin más a "
          "registros reales."]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
