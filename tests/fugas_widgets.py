"""Mide widgets vivos antes y después de redibujar, cambiar de espacio y de tema (lo usa test_gui_dialogos).

Se ejecuta en un proceso aparte. Imprime «n_inicial n_final».
"""
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from PySide6 import QtCore, QtWidgets  # noqa: E402

app = QtWidgets.QApplication([])
from efanalyzer.gui.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.open_project(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_demo.efproj"))


def n():
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)
    app.processEvents()
    return len(QtWidgets.QApplication.allWidgets())


w.set_dark_theme(True)  # el primer cambio de tema crea una vez el menú de desbordamiento de la barra
w.set_dark_theme(False)
n0 = n()
for k in range(15):
    w.refresh_all(reset_view=bool(k % 2))
    w.set_workspace(("ecg", "evocados", "procesamiento", "resultados", "informes")[k % 5])
w.set_dark_theme(True)
w.set_dark_theme(False)
print(n0, n())
w.project.dirty = False
