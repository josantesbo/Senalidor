"""Crea datos_sinteticos/SINTETICO_demo.efproj: proyecto de demostración con análisis ya hechos.

Usa la propia GUI sin pantalla, de modo que también sirve como prueba de integración.
Uso: python tools/crear_demo.py
"""
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(errors='replace')

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.io import importers as I  # noqa: E402


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from efanalyzer.gui.main_window import MainWindow
    win = MainWindow()
    src = os.path.join(ROOT, "datos_sinteticos", "SINTETICO_tres_canales.txt")
    win.add_recordings(I.import_file(src))
    win.project.name = "SINTETICO demo"
    rec = win.current_recording()
    stim, resp, ecg = rec.channels
    win.create_derived(f"orig:{resp.id}", "pasabanda", {"low_hz": 1.0, "high_hz": 500.0, "order": 2},
                       "Respuesta filtrada 1–500 Hz")
    win.create_derived(f"orig:{resp.id}", "derivada", {"method": "central", "smooth_ms": 0.25})
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{stim.id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{resp.id}"))
    ev.w0.setValue(1.0)
    ev.w1.setValue(15.0)
    ev.measure(use_corrections=False)
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ecg.id}"))
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.detect()
    g.qrs()
    g.twave()
    g.pwave()
    win.view.set_x_range(1.45, 1.75)
    win.new_region("basal")
    win.view.set_x_range(0.0, 5.0)
    out = os.path.join(ROOT, "datos_sinteticos", "SINTETICO_demo.efproj")
    win.project.path = out
    win.save_project()
    print("Proyecto de demostración:", out)
    win.project.dirty = False
    win.close()
    app.processEvents()


if __name__ == "__main__":
    main()
