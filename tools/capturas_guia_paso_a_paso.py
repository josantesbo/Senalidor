"""1.1.1: capturas reales de la interfaz para docs/guias/GUIA_PASO_A_PASO.md. Datos SINTÉTICOS (ECG humano generado).

Uso: python -I tools/capturas_guia_paso_a_paso.py   (abre la ventana unos segundos; perfil aislado y temporal)
Ninguna captura se edita a mano: los menús abiertos se componen sobre la imagen de la ventana en su posición real.
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ.pop("QT_QPA_PLATFORM", None)
_T = tempfile.mkdtemp(prefix="senalidor_guia_")
os.environ["APPDATA"], os.environ["LOCALAPPDATA"] = os.path.join(_T, "a"), os.path.join(_T, "l")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from capturas_doc import sanitize  # noqa: E402

from efanalyzer.gui import theme  # noqa: E402
from efanalyzer.gui.main_window import MainWindow, settings  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt  # noqa: E402

OUT = os.path.join(ROOT, "docs", "guias", "img")
os.makedirs(OUT, exist_ok=True)
theme.apply(app, "claro")


def pump(n=30):
    for _ in range(n):
        app.processEvents()
        QtCore.QThread.msleep(12)


def save(img: QtGui.QImage | QtGui.QPixmap, name: str):
    img.save(os.path.join(OUT, name + ".png"))
    print("captura", name)


def grab(w, name, menus=()):
    """Imagen de la ventana con los menús abiertos dibujados encima en su sitio."""
    sanitize(w)
    pump()
    pm = w.grab()
    if menus:
        p = QtGui.QPainter(pm)
        origin = w.mapToGlobal(QtCore.QPoint(0, 0))
        for m in menus:
            p.drawPixmap(m.pos() - origin, m.grab())
        p.end()
    save(pm, name)


def crop(w, name, rect: QtCore.QRect, menus=()):
    sanitize(w)
    pump()
    pm = w.grab()
    if menus:
        p = QtGui.QPainter(pm)
        origin = w.mapToGlobal(QtCore.QPoint(0, 0))
        for m in menus:
            p.drawPixmap(m.pos() - origin, m.grab())
        p.end()
    d = pm.devicePixelRatio()  # QPixmap.copy usa píxeles físicos (pantallas al 125 %, 150 %…)
    save(pm.copy(QtCore.QRect(round(rect.x() * d), round(rect.y() * d), round(rect.width() * d),
                              round(rect.height() * d))), name)


settings().setValue("recorrido/ofrecido", True)
w = MainWindow()
w.resize(1440, 860)
w.show()
w.move(20, 20)
pump()
grab(w, "g01_inicio")

# registro sintético de ECG humano (70 lpm)
_, e, _ = synthetic_ecg(fs=1000.0, duration=40.0, hr_bpm=70, rr_jitter_ms=25, species="humano", noise_sd=0.01, seed=7)
t = np.arange(e.size) / 1000.0
f = os.path.join(_T, "SINTETICO_ECG_HUMANO_01.txt")
write_labchart_txt(f, t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
rec = I.import_file(f)[0]
rec.experiment.update(especie="humano", animal_id="Sintético-01", grupo="Demostración")
w.add_recordings([rec])
w.rec_id = rec.id
w.refresh_all(reset_view=True)
w.set_workspace("exploracion")
pump()
grab(w, "g02_registro_importado")

w.auto_analyze(show=False, ask_species=False)
w.project.dirty = False
w.set_workspace("ecg")
pump()
w.tbl_ecg.selectRow(6)
pump()
grab(w, "g03_ecg_analizado")

# menú del botón «Añadir marcador»
tb = w.toolbar
btn = tb.widgetForAction(w.a_marker)
menu = w.marker_kind_menu
menu.popup(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
pump()
grab(w, "g04_menu_tipo_marcador", [menu])
r = QtCore.QRect(btn.mapTo(w, QtCore.QPoint(0, 0)) - QtCore.QPoint(260, 4),
                 QtCore.QSize(menu.width() + 520, menu.height() + btn.height() + 16)).intersected(w.rect())
crop(w, "g04b_menu_tipo_marcador_detalle", r, [menu])
menu.hide()
pump()

# elegir QRS_inicio y añadir uno en un latido (como haría la persona con un clic)
w.a_marker_kinds["QRS_inicio"].trigger()
pump()
key = w.view.traces[0].key
rs = sorted(m.time for m in w.project.markers if m.kind == "R" and m.recording_id == rec.id)
t_r = rs[6]
w.view.set_x_range(t_r - 0.35, t_r + 0.55)
pump()
w._on_plot_clicked(t_r - 0.03, key)
pump()
grab(w, "g05_qrs_inicio_anadido")
w.a_marker.setChecked(False)

# menú Editar › Tipo de marcador
mb = w.menuBar()
edit = w._menu_edit
edit.popup(mb.mapToGlobal(mb.actionGeometry(edit.menuAction()).bottomLeft()))
pump()
sub = w.marker_kind_menu
edit.setActiveAction(w.a_marker)
sub.popup(edit.mapToGlobal(edit.actionGeometry(w.a_marker).topRight()))
pump()
grab(w, "g06_menu_editar_tipo", [edit, sub])
sub.hide()
edit.hide()
pump()

# recorrido guiado (dos pasos)
tour = w.start_tour("ecg")
tour.go(5)
pump()
grab(w, "g07_recorrido_guiado")
tour.go(3)
pump()
grab(w, "g08_recorrido_tabla")
tour.close()
pump()

w.set_workspace("resultados")
pump()
grab(w, "g09_resultados")
w.set_workspace("informes")
pump()
grab(w, "g10_exportacion")
w.set_workspace("ayuda")
pump()
grab(w, "g11_ayuda")

# barra a 1366 px de ancho: el botón con su tipo sigue a la vista
w.set_workspace("ecg")
w.resize(1366, 740)
pump()
tbr = QtCore.QRect(tb.mapTo(w, QtCore.QPoint(0, 0)), tb.size())
crop(w, "g12_barra_1366", tbr)
vis = tb.widgetForAction(w.a_marker).isVisible()
print("1366: botón Añadir marcador visible =", vis)

# 1.2.0: espacio Estadística con valores de ejemplo INVENTADOS (no son del laboratorio)
w.resize(1440, 860)
w.set_workspace("estadistica")
pump()
sp = w.stats_page
sp.table.setCurrentCell(0, 0)
sp.table.paste_text("Control\tTratado A\tTratado B\n62.1\t68.5\t64.0\n58.4\t71.2\t62.2\n60.9\t66.9\t66.8\n"
                    "65.2\t73.4\t61.5\n59.7\t69.8\t65.9\n61.3\t70.1\t63.7\n63.0\t\t67.1\n\t\t60.8\n")
sp.g_y.setText("QT (ms)")
sp.analyze()
pump()
grab(w, "g13_estadistica_resultados")
sp.tabs.setCurrentIndex(1)
pump()
grab(w, "g14_estadistica_grafica")
sp.g_which.setCurrentIndex(sp.g_which.findData("todas"))
sp.export_figure(os.path.join(OUT, "g15_figura_exportada.png"))
sp.g_which.setCurrentIndex(sp.g_which.findData("significativas"))
print("captura g15_figura_exportada")
w.project.dirty = False
w.close()
print("ok")
