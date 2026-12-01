"""Mide tiempos de la GUI (sin pantalla) con un registro SINTÉTICO largo ya generado.

Uso: python tools/benchmark_gui.py ruta/SINTETICO_largo_1800s.txt
"""
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(errors='replace')
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.io import importers as I  # noqa: E402


def main():
    app = QtWidgets.QApplication([])
    from efanalyzer.gui.main_window import MainWindow
    win = MainWindow()
    win.show()
    recs = I.import_file(sys.argv[1])
    T = {}
    t0 = time.time(); win.add_recordings(recs); app.processEvents(); T["mostrar_registro"] = time.time() - t0
    rec = win.current_recording()
    ecg_id = rec.channels[1].id
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ecg_id}"))
    t0 = time.time(); g.detect(); app.processEvents(); T["detectar_R+tabla"] = time.time() - t0
    t0 = time.time(); g.qrs(); app.processEvents(); T["qrs+tabla"] = time.time() - t0
    t0 = time.time(); win.view.zoom_x(0.5); win.redraw_markers(); app.processEvents(); T["redibujar_marcadores"] = time.time() - t0
    m = win.markers_of_kind("R")[100]
    t0 = time.time(); win._on_marker_moved(m.id, m.time + 0.001); app.processEvents(); T["mover_marcador"] = time.time() - t0
    t0 = time.time(); win.right_tabs.setCurrentWidget(win.markers_panel); win.markers_panel.reload(); app.processEvents(); T["panel_marcadores"] = time.time() - t0
    print("marcadores:", len(win.project.markers))
    for k, v in T.items():
        print(f"{k:22s} {v:6.2f} s")
    win.project.dirty = False
    win.close()


if __name__ == "__main__":
    main()
