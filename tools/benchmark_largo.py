"""Mide el rendimiento con un registro SINTÉTICO largo (por defecto 30 min, 3 canales, 1 kHz).

Uso: python tools/benchmark_largo.py [carpeta_salida] [duracion_s]
El archivo generado (~90 MB) NO debe guardarse en Git ni en carpetas sincronizadas.
"""
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(errors='replace')
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.io import project_io as P  # noqa: E402
from efanalyzer.core.model import Project  # noqa: E402
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt  # noqa: E402


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "efanalyzer_largos")
    dur = float(sys.argv[2]) if len(sys.argv) > 2 else 1800.0
    os.makedirs(out, exist_ok=True)
    fs = 1000.0
    n = int(dur * fs)
    rng = np.random.default_rng(9)
    t = np.arange(n) / fs
    T = {}
    t0 = time.time()
    _, e, tr = synthetic_ecg(fs=fs, duration=dur, hr_bpm=350.0, noise_sd=0.01)
    T["generar"] = time.time() - t0
    p = os.path.join(out, f"SINTETICO_largo_{int(dur)}s.txt")
    t0 = time.time()
    write_labchart_txt(p, t, {"C1": rng.normal(0, .05, n), "ECG": e, "C3": np.cumsum(rng.normal(0, .001, n))},
                       {"C1": "mV", "ECG": "mV", "C3": "mV"}, fs)
    T["escribir_txt"] = time.time() - t0
    t0 = time.time()
    raw = I.read_table(p)
    T["leer_txt"] = time.time() - t0
    t0 = time.time()
    rec = I.build_recordings(raw, I.suggest_spec(raw))[0]
    T["construir_registro"] = time.time() - t0
    cfg = G.ECGConfig.from_preset("rata")
    t0 = time.time()
    d = G.detect_r_peaks(rec.channels[1].data, fs, 0, cfg)
    T["detectar_R"] = time.time() - t0
    ref = np.asarray(tr["r_times_s"])
    t0 = time.time()
    G.qrs_assisted(rec.channels[1].data, fs, 0, d["indices"], cfg)
    T["qrs_asistido"] = time.time() - t0
    t0 = time.time()
    rr = G.rr_analysis(d["times"], cfg)
    T["rr"] = time.time() - t0
    pr = Project(name="bench")
    pr.add_recording(rec)
    t0 = time.time()
    pp = P.save_project(pr, os.path.join(out, "bench.efproj"))
    T["guardar_proyecto"] = time.time() - t0
    t0 = time.time()
    P.load_project(pp)
    T["abrir_proyecto"] = time.time() - t0
    idx = np.searchsorted(ref, d["times"])
    idx = np.clip(idx, 1, ref.size - 1)
    err = np.minimum(np.abs(d["times"] - ref[idx - 1]), np.abs(d["times"] - ref[idx]))
    print(f"muestras={n:,}  archivo={os.path.getsize(p) / 1e6:.0f} MB  proyecto={os.path.getsize(pp) / 1e6:.0f} MB")
    print(f"R detectados={d['times'].size} esperados={ref.size} error_max={err.max() * 1000:.2f} ms "
          f"FC={rr['resumen']['fc_media_lpm']:.2f} lpm (nominal 350)")
    for k, v in T.items():
        print(f"{k:20s} {v:7.2f} s")


if __name__ == "__main__":
    main()
