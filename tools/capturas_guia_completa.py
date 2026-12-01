"""1.2.0: capturas de la interfaz para docs/guias/GUIA_COMPLETA.md. Datos SINTÉTICOS (carpeta datos_sinteticos y
señales generadas en el momento); valores de comparación inventados.

Uso: python -I tools/capturas_guia_completa.py   (abre la ventana unos segundos; perfil aislado y temporal)
Complementa a tools/capturas_guia_paso_a_paso.py (g01–g15) y tools/capturas_doc.py (docs/img). Ninguna imagen se
edita a mano.
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ.pop("QT_QPA_PLATFORM", None)
_T = tempfile.mkdtemp(prefix="senalidor_guia_completa_")
os.environ["APPDATA"], os.environ["LOCALAPPDATA"] = os.path.join(_T, "a"), os.path.join(_T, "l")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from PySide6 import QtCore, QtWidgets  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from capturas_doc import sanitize  # noqa: E402

from efanalyzer.core.model import Project  # noqa: E402
from efanalyzer.gui import theme  # noqa: E402
from efanalyzer.gui.main_window import MainWindow, settings  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

OUT = os.path.join(ROOT, "docs", "guias", "img")
DS = os.path.join(ROOT, "datos_sinteticos")
theme.apply(app, "claro")
QtWidgets.QMessageBox.information = lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok
QtWidgets.QMessageBox.warning = lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok


def pump(n=30):
    for _ in range(n):
        app.processEvents()
        QtCore.QThread.msleep(12)


def grab(w, name):
    sanitize(w)
    pump()
    w.grab().save(os.path.join(OUT, name + ".png"))
    print("captura", name)


def dialog(d, name, size=None):
    if size:
        d.resize(*size)
    d.show()
    pump(40)
    grab(d, name)
    d.close()
    pump()


def load(win, files, name):
    win._load(Project(name=name))
    for f in files:
        win.add_recordings(I.import_file(os.path.join(DS, f)))
    pump()


settings().setValue("recorrido/ofrecido", True)
w = MainWindow()
w.resize(1440, 860)
w.show()
w.move(20, 20)
pump()

# ---------------------------------------------------------------- metadatos experimentales
from efanalyzer.gui.metadata_dialog import MetadataDialog  # noqa: E402

load(w, ["SINTETICO_ECG_rata_360lpm.txt"], "Guía completa")
rec = w.current_recording()
vals = dict(rec.experiment, especie="rata", animal_id="R01", grupo="Control", sexo="macho", cepa="Wistar",
            edad_o_tiempo="8 semanas", condicion="basal")
dialog(MetadataDialog(rec.name, vals, w), "c01_metadatos", (620, 640))

# ---------------------------------------------------------------- señal: regiones y marcadores
rec.experiment.update(vals)
w.auto_analyze(show=False, ask_species=False)
w.set_workspace("exploracion")
w.view.set_x_range(rec.t0 + 1.0, rec.t0 + 2.0)
w.view.auto_y()
w.new_region("analisis")
pump()
grab(w, "c02_regiones")
w.right_tabs.setCurrentWidget(w.markers_panel)
pump()
grab(w, "c03_panel_marcadores")

# ---------------------------------------------------------------- presión
load(w, ["SINTETICO_presion_rata.txt"], "Guía completa: presión")
w.set_workspace("presion")
w.pressure.suggest()
w.pressure.analyze(species="rata")
w.view.view_all()
rp = w.current_recording()
w.view.set_x_range(rp.t0 + 2.0, rp.t0 + 4.0)
w.view.auto_y()
pump()
grab(w, "c04_presion")

# ---------------------------------------------------------------- multicanal
load(w, ["SINTETICO_tres_canales.txt"], "Guía completa: multicanal")
w.set_workspace("multicanal")
w.view.view_all()
pump()
grab(w, "c05_multicanal")

# ---------------------------------------------------------------- resultados (bitácora)
w.auto_analyze(show=False, ask_species=False)
w.set_workspace("resultados")
w.res_tabs.setCurrentIndex(3)
pump()
grab(w, "c06_resultados_bitacora")

# ---------------------------------------------------------------- comparación (valores manuales inventados)
load(w, ["SINTETICO_ECG_rata_360lpm.txt"] * 6, "Guía completa: comparación")
for k, r in enumerate(w.project.recordings):
    r.name = f"SINTETICO_rata_{k + 1:02d}"
    r.experiment.update(especie="rata", animal_id=f"R{k + 1:02d}")
    w.rec_id = r.id
    w.refresh_all(reset_view=True)
    w.auto_analyze(show=False, ask_species=False)
w.set_workspace("comparacion")
cp = w.comparison
cp.param.setCurrentIndex(cp.param.findData("RR"))
rows = cp.add_rows([r.id for r in w.project.recordings], ["RR"])
for r in rows:
    if r.get("programa") is not None:
        r["manual"] = round(r["programa"] + (1.2, 2.1, 0.4, 1.8, 0.9, 1.5)[rows.index(r)], 1)
cp._set_rows(rows)
cp.compute()
pump()
grab(w, "c07_comparacion")

# ---------------------------------------------------------------- exportación: asistente, informe integrado, figuras
from efanalyzer.gui.export_wizard import ExportDialog  # noqa: E402
from efanalyzer.gui.figures_dialog import FiguresDialog  # noqa: E402
from efanalyzer.gui.integrated_dialog import IntegratedReportDialog  # noqa: E402

w.set_workspace("informes")
pump()
grab(w, "c08_espacio_exportacion")
dialog(ExportDialog(w, w), "c09_exportar_resultados", (980, 720))
dialog(IntegratedReportDialog(w), "c10_informe_integrado", (980, 720))
dialog(FiguresDialog(w), "c11_figuras", (980, 680))

w.project.dirty = False
w.close()
print("ok")
