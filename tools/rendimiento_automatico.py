"""Tiempo y memoria del análisis automático con un registro SINTÉTICO largo.

Uso: python tools/rendimiento_automatico.py [duracion_s] [fs]
Genera estímulo (pulso cada 2 s), respuesta bifásica y ECG de rata, importa, analiza y mide cada paso.
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="sen_rend_")
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="sen_rend_local_")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

from memoria_importacion import memoria_privada_mb, pico_privada_mb  # noqa: E402


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 3600.0
    fs = float(sys.argv[2]) if len(sys.argv) > 2 else 1000.0
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setApplicationName("rendimiento_automatico")
    from efanalyzer.synthetic.generators import add_gaussian, synthetic_ecg, write_labchart_txt
    n = int(dur * fs)
    t = np.arange(n) / fs
    rng = np.random.default_rng(0)
    stim = np.zeros(n)
    resp = rng.normal(0, 0.01, n)
    events = np.arange(1.0, dur - 1.0, 2.0)
    for te in events:
        i = int(te * fs)
        stim[i:i + 2] = 5.0
        add_gaussian(resp, fs, te + 0.004, 0.0008, 1.0)
        add_gaussian(resp, fs, te + 0.009, 0.0008, -0.8)
    _, ecg, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=330.0, noise_sd=0.01)
    path = os.path.join(tempfile.mkdtemp(prefix="sen_rend_txt_"), "SINTETICO_largo.txt")
    write_labchart_txt(path, t, {"Estimulo": stim, "Respuesta": resp, "ECG": ecg},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs, decimals=5)
    del stim, resp, ecg, t
    size = os.path.getsize(path) / 1e6
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    w = MainWindow()
    m0 = memoria_privada_mb()
    t0 = time.time()
    w.add_recordings(I.import_file(path))
    t_imp = time.time() - t0
    t1 = time.time()
    rep = analyze_recording(w)
    t_auto = time.time() - t1
    ev = rep["evocados"][0] if rep["evocados"] else {}
    e = rep["ecg"][0] if rep["ecg"] else {}
    print(f"duración {dur:g} s a {fs:g} Hz, 3 canales, {size:.0f} MB de texto")
    print(f"importar {t_imp:.1f} s; análisis automático {t_auto:.1f} s")
    print(f"eventos {ev.get('eventos')} (esperados {len(events)}); latidos {e.get('latidos')} (esperados ≈ {int(dur * 330 / 60)})")
    print(f"memoria privada: inicial {m0:.0f} MB, final {memoria_privada_mb():.0f} MB, pico {pico_privada_mb():.0f} MB")
    print("pasos:", *rep["pasos"], sep="\n  ")
    # operaciones de revisión y exportación de N03 sobre el registro largo
    tmp = tempfile.mkdtemp(prefix="sen_rend_out_")
    w.show()

    def timed(label, fn):
        t = time.time()
        r = fn()
        app.processEvents()
        print(f"{label}: {time.time() - t:.2f} s")
        return r
    w.res_tabs.setCurrentIndex(0)
    timed("elegir una fila de evocados (navegar y anotar)", lambda: w.tbl_ev.selectRow(len(w.tbl_ev.rows) // 2))
    timed("vista detallada", w.open_event_detail)
    timed("filtrar la tabla de ECG por estado", lambda: w.tbl_ecg.set_filter_state("pendiente"))
    timed("ordenar la tabla de ECG por RR", lambda: w.tbl_ecg.sortByColumn(w.tbl_ecg.model_.keys.index("RR"),
                                                                            QtCore.Qt.SortOrder.DescendingOrder))
    w.tbl_ecg.clear_filters()
    from efanalyzer.gui.export_dialog import run_text_export
    from efanalyzer.io.export import export_measurements
    res = w.project.results
    tables = {"evocados": [dict(registro="r", **r) for r in res["evocados"]["filas"]],
              "ecg": [dict(registro="r", **r) for r in res["ecg"]["filas"]]}
    timed("libro XLSX con formato", lambda: export_measurements(os.path.join(tmp, "m.xlsx"), tables, {}, None,
                                                                 w.export_extras()))
    timed("señales en texto (tabulado, coma decimal)", lambda: run_text_export(
        w, os.path.join(tmp, "s"), {"contenido": ["senales"], "perfil": "tab_es", "intervalo": "completo", "cifras": 10}))
    print(f"memoria privada pico tras revisar y exportar: {pico_privada_mb():.0f} MB")
    w.project.dirty = False


if __name__ == "__main__":
    main()
