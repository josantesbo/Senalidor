"""Impacto de filtros sobre la forma de onda de respuestas REALES exportadas de LabChart.

Uso: python tools/impacto_filtros_real.py CARPETA_TXT [SALIDA.md]

Cada exportación TXT contiene solo ~10 ms alrededor de una respuesta. Para poder filtrarla, el extracto se
prolonga 2 s a cada lado con su primer y último valor (suposición declarada: el registro real tiene datos
distintos fuera del extracto). Las medidas se toman dentro del intervalo del extracto original.
No modifica los archivos; no se usa como validación: describe cuánto cambian las medidas con cada filtro.
"""
import glob
import os
import sys
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from efanalyzer import __version__  # noqa: E402
from efanalyzer.dsp import transforms as T  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

FILTERS = [
    ("sin filtro", []),
    ("pasa bajos 1000 Hz (Butterworth 4, fase cero)", [("pasabanda", {"low_hz": 0.0, "high_hz": 1000.0, "order": 4})]),
    ("pasa bajos 500 Hz", [("pasabanda", {"low_hz": 0.0, "high_hz": 500.0, "order": 4})]),
    ("pasa bajos 45 Hz", [("pasabanda", {"low_hz": 0.0, "high_hz": 45.0, "order": 4})]),
    ("pasa bajos 40 Hz", [("pasabanda", {"low_hz": 0.0, "high_hz": 40.0, "order": 4})]),
    ("pasa bajos 30 Hz", [("pasabanda", {"low_hz": 0.0, "high_hz": 30.0, "order": 4})]),
    ("notch 60 Hz (Q = 30)", [("notch", {"freq_hz": 60.0, "q": 30.0, "harmonics": 1})]),
    ("Savitzky-Golay 1 ms, orden 3", [("suavizado", {"method": "savitzky_golay", "window_ms": 1.0, "polyorder": 3})]),
]


def measures(y, fs):
    imax, imin = int(np.argmax(y)), int(np.argmin(y))
    base = y[0]
    half = base + 0.5 * (y[imax] - base)
    above = np.flatnonzero(y >= half)
    fwhm = (above[-1] - above[0]) / fs * 1000 if above.size else float("nan")
    d = T.lsq_slope(y, fs, 3)
    lin = np.linspace(y[0], y[-1], y.size)
    return {"pico a pico (mV)": y[imax] - y[imin], "máx − inicio (mV)": y[imax] - base,
            "t del máximo (ms)": imax / fs * 1000, "t del mínimo (ms)": imin / fs * 1000,
            "ancho a media altura del máximo (ms)": fwhm, "pendiente máx (mV/s)": float(d.max()),
            "pendiente mín (mV/s)": float(d.min()), "área rel. recta (mV·s)": float(np.sum(y - lin) / fs)}


def main(folder, out_md):
    L = ["# Impacto de los filtros sobre respuestas reales exportadas", "",
         f"Generado {datetime.now().isoformat(timespec='seconds')} · Señalidor {__version__} · "
         "`tools/impacto_filtros_real.py`.", "",
         "Suposición: cada extracto (~10 ms) se prolonga 2 s a cada lado con su valor de borde para poder filtrarlo; "
         "fuera del extracto el registro real es distinto, así que las cifras con cortes bajos (30–45 Hz) "
         "describen el orden de magnitud del efecto, no el valor que se obtendría filtrando el registro completo. "
         "Tiempos medidos desde el inicio del extracto.", ""]
    for p in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        raw = I.read_table(p)
        unit = (raw.metadata.get("Range") or [""])[0].split()[-1]
        if unit != "mV":
            continue
        b = raw.blocks[0].data
        x = b[:, 1]
        fs = 1.0 / float(raw.metadata["Interval"][0].split()[0])
        pad = int(2 * fs)
        xp = np.r_[np.full(pad, x[0]), x, np.full(pad, x[-1])]
        L += [f"## {os.path.basename(p)} (fs = {fs:g} Hz, {x.size} muestras)", "",
              "| Filtro | " + " | ".join(measures(x, fs).keys()) + " |",
              "|---|" + "---:|" * len(measures(x, fs))]
        ref = None
        for label, ops in FILTERS:
            try:
                y, _ = T.apply_operations(xp, fs, ops, "mV")
            except T.TransformError as e:
                L.append(f"| {label} | no aplicable: {e} |")
                continue
            m = measures(y[pad:pad + x.size], fs)
            ref = ref or m
            cells = []
            for k, v in m.items():
                if label == "sin filtro" or not np.isfinite(v) or not np.isfinite(ref[k]):
                    cells.append(f"{v:.4g}")
                elif "(ms)" in k:
                    cells.append(f"{v:.4g} ({v - ref[k]:+.2f})")
                else:
                    rel = (v - ref[k]) / abs(ref[k]) * 100 if ref[k] else float("nan")
                    cells.append(f"{v:.4g} ({rel:+.1f} %)")
            L.append(f"| {label} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["Entre paréntesis: cambio respecto a «sin filtro» (porcentaje, o diferencia en ms para los tiempos). "
          "Ninguna configuración se recomienda como óptima: el filtro adecuado depende de la pregunta y debe "
          "validarse con registros completos.", ""]
    with open(out_md, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "IMPACTO_FILTROS_REAL.md"))
