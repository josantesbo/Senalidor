"""Verificación de extremo a extremo con los archivos SINTÉTICOS de datos_sinteticos/.

Importa cada archivo con la asignación automática, aplica los análisis con
parámetros fijos y compara con SINTETICO_soluciones.json. Escribe
docs/VERIFICACION_SINTETICA.md. Sale con código 1 si algún criterio falla.

Esto NO es validación experimental: solo comprueba que el programa recupera
valores conocidos de señales artificiales.
"""
from __future__ import annotations

import json
import os
import platform
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(errors='replace')
from datetime import datetime

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.analysis import evoked as E  # noqa: E402
from efanalyzer.dsp import transforms as T  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

DATA = os.path.join(ROOT, "datos_sinteticos")
rows: list[tuple] = []


def check(archivo, medida, esperado, obtenido, tol, unidad, nota=""):
    ok = obtenido is not None and abs(obtenido - esperado) <= tol
    rows.append((archivo, medida, esperado, obtenido, tol, unidad, "PASA" if ok else "FALLA", nota))


def chan(rec, name):
    return next(c for c in rec.channels if c.name == name)


def drift_residual(drift_mV_s, cfg):
    """Residuo de área (mV·ms) al restar una basal constante (media pre-evento) a una deriva lineal."""
    c = (cfg.base_start_ms + cfg.base_end_ms) / 2.0
    a, b = cfg.win_start_ms, cfg.win_end_ms
    return drift_mV_s / 1000.0 * (((b - c) ** 2 - (a - c) ** 2) / 2.0)


def evoked_file(name, cfg, signal_ops=(), tol_amp=1e-4, tol_t=None, tol_area=1e-3, nota="", drift=0.0):
    rec = I.import_file(os.path.join(DATA, name))[0]
    truth = SOL[name]
    stim = chan(rec, "Estimulo").data
    ev = E.detect_events(stim, rec.fs, rec.t0, 2.5, "subida", 0.01)
    check(name, "n eventos detectados", len(truth), len(ev), 0, "", "umbral 2,5 V en canal de estímulo")
    y = chan(rec, "Respuesta").data
    if signal_ops:
        y, _ = T.apply_operations(y, rec.fs, signal_ops, "mV", rec.t0)
    tol_t = tol_t if tol_t is not None else 1000.0 / rec.fs
    for k, (te, tr) in enumerate(zip(ev, truth)):
        r = E.measure_response(y, rec.fs, rec.t0, te, cfg, "mV")
        check(name, f"ev{k + 1} pico a pico", tr["pico_a_pico"], r["pico_a_pico"]["valor"], tol_amp, "mV", nota)
        check(name, f"ev{k + 1} duración entre picos", tr["duracion_entre_picos_ms"],
              r["duracion_entre_picos"]["valor"], tol_t, "ms", nota)
        if cfg.duration_method == "ventana" and not signal_ops:
            area = tr["area_positiva_mV_ms"] + tr["area_negativa_mV_ms"] + drift_residual(drift, cfg)
            check(name, f"ev{k + 1} área neta", area, r["area_neta"]["valor"], tol_area, "mV·ms",
                  nota + ("; esperado incluye residuo analítico de la deriva" if drift else ""))


def ecg_file(name, preset, tol_ms, ops=()):
    rec = I.import_file(os.path.join(DATA, name))[0]
    truth = SOL[name]
    y = rec.channels[0].data
    if ops:
        y, _ = T.apply_operations(y, rec.fs, ops, "mV", rec.t0)
    cfg = G.ECGConfig.from_preset(preset)
    det = G.detect_r_peaks(y, rec.fs, rec.t0, cfg)
    ref = np.asarray(truth["r_times_s"])
    check(name, "n picos R", len(ref), len(det["times"]), 0, "", f"preajuste {preset}")
    if len(det["times"]) == len(ref):
        err = np.max(np.abs(det["times"] - ref)) * 1000
        check(name, "error máx. tiempo R", 0.0, err, tol_ms, "ms")
    rr = G.rr_analysis(det["times"], cfg)
    check(name, "FC media", truth["hr_nominal_bpm"], rr["resumen"]["fc_media_lpm"], 0.5, "lpm")


def gaussian_knee(c, sig, fs, ref_s, side):
    """Rodilla del trapecio sobre una gaussiana pura (pico c, σ): referencia del método «trapecio» (N05).
    side=+1: rama descendente (fin de T, máxima pendiente en c + σ); side=−1: rama ascendente (inicio de P)."""
    t = np.arange(c - 8 * sig, c + 8 * sig, 1.0 / fs)
    g = np.exp(-0.5 * ((t - c) / sig) ** 2)
    m = int(np.argmin(np.abs(t - (c + side * sig))))
    k = G._trapezium_knee(g, m, m + side * int(round(ref_s * fs)))
    return float(t[k])


def ecg_fiducials(name, preset, c_t, s_t, c_p, s_p, tol_med_ms, tol_max_ms, ops=(), nota=""):
    """Fin de T e inicio de P frente a la solución del modelo gaussiano para el método de la especie:
    tangente → c_T + 2σ_T y c_P − 2σ_P; trapecio (N05) → rodilla del trapecio sobre la gaussiana pura."""
    rec = I.import_file(os.path.join(DATA, name))[0]
    y = rec.channels[0].data
    if ops:
        y, _ = T.apply_operations(y, rec.fs, ops, "mV", rec.t0)
    cfg = G.ECGConfig.from_preset(preset)
    det = G.detect_r_peaks(y, rec.fs, rec.t0, cfg)
    n = len(det["times"])
    ref_t = (c_t + 2 * s_t if cfg.t_method() == "tangente"
             else gaussian_knee(c_t, s_t, rec.fs, G.TRAPEZIUM_REF_S[preset], +1))
    ref_p = (c_p - 2 * s_p if cfg.p_method() == "tangente"
             else gaussian_knee(c_p, s_p, rec.fs, G.TRAPEZIUM_REF_P_S[preset], -1))
    for label, res, key, ref in (
            (f"fin de T ({cfg.t_method()})", G.t_wave_assisted(y, rec.fs, rec.t0, det["indices"], cfg), "T_fin", ref_t),
            (f"inicio de P ({cfg.p_method()})", G.p_wave_assisted(y, rec.fs, rec.t0, det["indices"], cfg),
             "P_inicio", ref_p)):
        err = np.array([(r[key] - R - ref) * 1000 for r, R in zip(res, det["times"]) if r[key] is not None])
        check(name, f"{label}: latidos disponibles", n, len(err), max(1, n // 20), "", "tolerancia: 5 % de latidos")
        if err.size:
            check(name, f"{label}: error mediano", 0.0, float(np.median(err)), tol_med_ms, "ms", nota)
            check(name, f"{label}: error máximo por latido", 0.0, float(np.max(np.abs(err))), tol_max_ms, "ms", nota)


if __name__ == "__main__":
    SOL = json.load(open(os.path.join(DATA, "SINTETICO_soluciones.json"), encoding="utf-8"))
    base = E.EvokedConfig(win_start_ms=1, win_end_ms=15, base_start_ms=-10, base_end_ms=-1,
                          duration_method="ventana")
    evoked_file("SINTETICO_bifasicos_limpios_10kHz.txt", base)
    evoked_file("SINTETICO_bifasicos_basal_desplazada.txt", base, tol_amp=1e-3, drift=0.2,
                nota="desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante "
                     "(pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV)")
    noisy = E.EvokedConfig(win_start_ms=1, win_end_ms=15, base_start_ms=-10, base_end_ms=-1.5,
                           duration_method="ventana")
    evoked_file("SINTETICO_bifasicos_ruido_60Hz_artefacto.txt", noisy,
                signal_ops=[("notch", {"freq_hz": 60.0, "q": 30.0, "harmonics": 1}),
                            ("pasabanda", {"low_hz": 0.0, "high_hz": 1000.0, "order": 4})],
                tol_amp=0.2, tol_t=0.3,
                nota="notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a "
                     "pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms")
    for fs in (1000, 4000, 20000):
        cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1,
                             duration_method="ventana")
        evoked_file(f"SINTETICO_bifasicos_fs{fs}Hz.txt", cfg, tol_amp=2e-3, tol_area=2e-3)
    ecg_file("SINTETICO_ECG_rata_360lpm.txt", "rata", 1.0)
    ecg_file("SINTETICO_ECG_humano_72lpm_ruido.txt", "humano", 2.0)
    ecg_fiducials("SINTETICO_ECG_rata_360lpm.txt", "rata", 0.035, 0.007, -0.035, 0.004, 0.5, 2.0,
                  nota="ruido DE 0,01 mV; asistido (pendiente de revisión)")
    ecg_fiducials("SINTETICO_ECG_humano_72lpm_ruido.txt", "humano", 0.25, 0.04, -0.16, 0.02, 5.0, 20.0,
                  ops=[("notch", {"freq_hz": 50.0, "q": 30.0, "harmonics": 1}),
                       ("pasabanda", {"low_hz": 1.0, "high_hz": 0.0, "order": 2})],
                  nota="notch 50 Hz + pasa altos 1 Hz previos; ruido DE 0,02 mV y deriva 0,3 mV: errores por "
                       "latido de hasta ~15 ms")
    # CSV con coma decimal: recuperar fs y valores
    p = os.path.join(DATA, "SINTETICO_tabla_coma_decimal.csv")
    raw = I.read_table(p)
    spec = I.suggest_spec(raw)
    check("SINTETICO_tabla_coma_decimal.csv", "fs deducida", 5000.0, spec["fs"], 1e-6, "Hz",
          f"separador '{raw.delimiter}', decimal '{raw.decimal}'")
    rec = I.build_recordings(raw, spec)[0]
    tr = SOL["SINTETICO_tabla_coma_decimal.csv"]
    r = E.measure_response(rec.channels[0].data, rec.fs, rec.t0, tr[1]["t_evento_s"], base, "mV")
    check("SINTETICO_tabla_coma_decimal.csv", "ev2 pico a pico", tr[1]["pico_a_pico"], r["pico_a_pico"]["valor"],
          1e-4, "mV", "8 cifras significativas en el CSV")

    n_fail = sum(1 for r in rows if r[6] != "PASA")
    out = os.path.join(ROOT, "docs", "VERIFICACION_SINTETICA.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Verificación con señales sintéticas\n\n")
        f.write("> **Aviso.** Señales artificiales con solución conocida. Esto comprueba la implementación, "
                "no constituye validación experimental ni equivalencia con LabChart.\n\n")
        f.write(f"- Generado: {datetime.now().isoformat(timespec='seconds')}\n- Señalidor {__version__} · "
                f"Python {platform.python_version()} · NumPy {np.__version__}\n"
                f"- Script: `tools/verificacion_sintetica.py` · Datos: `datos_sinteticos/`\n"
                f"- Resultado: **{len(rows) - n_fail}/{len(rows)} criterios cumplidos**\n\n")
        f.write("| Archivo | Medida | Esperado | Obtenido | Tolerancia | Unidad | Resultado | Nota |\n")
        f.write("|---|---|---:|---:|---:|---|---|---|\n")
        for a, m, e, o, t, u, res, n in rows:
            fo = "—" if o is None else f"{o:.6g}"
            f.write(f"| {a.replace('SINTETICO_', '')} | {m} | {e:.6g} | {fo} | {t:.3g} | {u} | {res} | {n} |\n")
    print(f"{len(rows) - n_fail}/{len(rows)} criterios cumplidos → {out}")
    for r in rows:
        if r[6] != "PASA":
            print("FALLA:", r)
    sys.exit(1 if n_fail else 0)
