"""Escalabilidad del número de canales: importar, mostrar y análisis automático con 1 a 32 canales SINTÉTICOS.

Uso: python tools/escalabilidad_multicanal.py [duracion_s] [fs_hz] [salida.md]
Mide tiempo de cada paso y memoria máxima del proceso (Windows). Los canales son respuestas evocadas con
ruido distinto y un canal de estímulo; el análisis automático debe clasificar y medir todos.
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="senalidor_escala_")
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="senalidor_escala_local_")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402


def peak_mb() -> float:
    """Memoria máxima del proceso (conjunto de trabajo), en MB. Igual que tools/memoria_importacion.py."""
    sys.path.insert(0, os.path.dirname(__file__))
    try:
        from memoria_importacion import memoria_mb
        return memoria_mb()[1]
    except Exception:  # noqa: BLE001 — fuera de Windows
        return float("nan")


def main():
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
    fs = float(sys.argv[2]) if len(sys.argv) > 2 else 4000.0
    out_md = sys.argv[3] if len(sys.argv) > 3 else None
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setApplicationName("escalabilidad")
    from efanalyzer.gui import automation as AU
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import biphasic_train, write_labchart_txt
    tmp = tempfile.mkdtemp(prefix="senalidor_escala_datos_")
    ev_times = tuple(np.arange(0.5, dur - 0.1, 1.0))
    t, y, stim, _ = biphasic_train(fs=fs, duration=dur, event_times=ev_times, amps_pos=tuple(1.0 for _ in ev_times),
                                   amps_neg=tuple(-1.0 for _ in ev_times), noise_sd=0.005)
    rows = []
    for n in (1, 2, 3, 8, 16, 32):
        rng = np.random.default_rng(n)
        cols, units = {}, {}
        if n >= 2:
            cols["Estimulo"], units["Estimulo"] = stim, "V"
        for k in range(n - len(cols)):
            cols[f"EF{k + 1:02d}"] = y * (0.5 + 0.05 * k) + rng.normal(0, 0.004, y.size)
            units[f"EF{k + 1:02d}"] = "mV"
        path = os.path.join(tmp, f"SINTETICO_{n}canales.txt")
        write_labchart_txt(path, t, cols, units, fs)
        size = os.path.getsize(path) / 2 ** 20
        w = MainWindow()
        w.show()
        t0 = time.perf_counter()
        recs = I.import_file(path)
        t_imp = time.perf_counter() - t0
        t0 = time.perf_counter()
        w.add_recordings(recs)
        app.processEvents()
        t_show = time.perf_counter() - t0
        t0 = time.perf_counter()
        rep = AU.analyze_recording(w)
        app.processEvents()
        t_auto = time.perf_counter() - t0
        n_meas = sum(len(r["filas"]) for r in (w.project.results.get("evocados_por_senal") or {}).values())
        rows.append((n, size, t_imp, t_show, t_auto, n_meas, len(rep["revisar"]), peak_mb()))
        print(f"{n:>2} canales  {size:7.1f} MB  importar {t_imp:6.2f} s  mostrar {t_show:5.2f} s  "
              f"automático {t_auto:6.2f} s  filas medidas {n_meas:5d}  memoria máx. {rows[-1][-1]:6.0f} MB", flush=True)
        w.project.dirty = False
        w.close()
        w.deleteLater()
        app.processEvents()
    if out_md:
        with open(out_md, "w", encoding="utf-8") as f:
            f.write(f"# Escalabilidad del número de canales\n\nDatos SINTÉTICOS: {dur:g} s a {fs:g} Hz, "
                    f"{len(ev_times)} estímulos; un canal de estímulo y el resto respuestas evocadas con ruido.\n"
                    "Equipo: el del desarrollo (Core i5-1335U, 7,7 GB). Memoria = máximo acumulado del proceso.\n\n"
                    "| Canales | TXT (MB) | Importar (s) | Mostrar (s) | Análisis automático (s) | Filas medidas | "
                    "Revisar | Memoria máx. (MB) |\n|---|---|---|---|---|---|---|---|\n")
            for r in rows:
                f.write(f"| {r[0]} | {r[1]:.1f} | {r[2]:.2f} | {r[3]:.2f} | {r[4]:.2f} | {r[5]} | {r[6]} | {r[7]:.0f} |\n")


if __name__ == "__main__":
    main()
