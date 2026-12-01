"""Capturas de la capacitación L01 con la interfaz real y los ejercicios SINTÉTICOS de tools/l01_ejercicios.py.

Uso: python tools/capturas_l01.py <carpeta_ejercicios> <carpeta_capturas> [ancho alto]
Abre ventanas reales unos segundos (1366×768 por defecto) con una configuración temporal: no toca la del usuario.
Ninguna captura se edita a mano. Imprime la versión y la compilación con que se tomaron.
"""
import os
import sys
import tempfile

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="senalidor_capt_l01_")
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="senalidor_capt_l01_local_")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from PySide6 import QtWidgets  # noqa: E402

EJ, OUT = sys.argv[1], sys.argv[2]
W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1366, 768)
os.makedirs(OUT, exist_ok=True)
app = QtWidgets.QApplication(sys.argv[:1])
from efanalyzer.buildinfo import version_label  # noqa: E402
from efanalyzer.gui import theme  # noqa: E402
from efanalyzer.gui.main_window import MainWindow  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

theme.apply(app, "claro")


def pump(n=25):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    pump()
    path = os.path.join(OUT, name)
    widget.grab().save(path)
    print("captura:", name)
    return path


def window(file, especie):
    w = MainWindow()
    w.resize(W, H)
    w.show()
    pump()
    w.add_recordings(I.import_file(os.path.join(EJ, file)))
    if especie:
        w.edit_experiment(w.current_recording().id, {"especie": especie})
    pump()
    return w


# 1. inicio
w = MainWindow()
w.resize(W, H)
w.show()
shot(w, "01_inicio.png")
w.close()

# 2-5. ECG normal analizado con especie humana
w = window("SINTETICO_E1_ECG_normal.txt", "humano")
shot(w, "02_registro_importado.png")
w.auto_analyze(show=False, ask_species=False)
a, b = 10.0, 14.0
w.view.set_x_range(a, b)
shot(w, "03_ecg_analizado_barra_de_contexto.png")
w.tbl_ecg.set_filter_state("copiados")
shot(w, "04_filtro_marcadores_copiados.png")
w.tbl_ecg.set_filter_state("")
w.project.dirty = False
w.close()

# 6. especie sin confirmar → preajuste de rata
w = window("SINTETICO_E4_especie_sin_confirmar.txt", None)
w.confirm_species_before_auto(choice="Rata")
w.auto_analyze(show=False, ask_species=False)
w.view.set_x_range(10.0, 14.0)
shot(w, "05_preajuste_rata_en_ecg_humano.png")
w.tbl_ecg.set_filter_state("nd:QT")
shot(w, "06_filtro_QT_no_disponible.png")
w.project.dirty = False
w.close()

# 7. pregunta de especie (se muestra el diálogo sin bloquear)
w = window("SINTETICO_E4_especie_sin_confirmar.txt", None)
d = QtWidgets.QInputDialog(w)
d.setWindowTitle("Especie del registro")
d.setLabelText("La especie de este registro no está confirmada.\nEl análisis de ECG usa parámetros distintos para "
               "humano, rata y ratón: con la especie equivocada pueden faltar PR, QT, Tp–Te y TQ.\n\nEspecie:")
d.setComboBoxItems([lab for lab, _ in w.SPECIES_CHOICES])
d.show()
shot(d, "07_pregunta_de_especie.png")
d.close()
w.project.dirty = False
w.close()

# 8-9. artefacto en el TP: R de más y TQ no disponibles
w = window("SINTETICO_E3_TQ_artefacto_en_TP.txt", "humano")
w.auto_analyze(show=False, ask_species=False)
rows = w.project.results["ecg"]["filas"]
k = next((i for i, r in enumerate(rows) if r["TQ"]["valor"] is None), 0)
t = rows[k]["t_R"]["valor"]
w.view.set_x_range(t - 1.5, t + 2.0)
w.tbl_ecg.set_filter_state("nd:TQ")
shot(w, "08_artefacto_TQ_no_disponible.png")
w.markers_panel.filter.setCurrentIndex(w.markers_panel.filter.findData(w.markers_panel.EXCLUDED))
w.dock_an.show()
shot(w, "09_marcadores_excluidos_M02.png")
w.project.dirty = False
w.close()

# 10. acerca de (versión y compilación)
w = MainWindow()
w.resize(W, H)
w.show()
pump()
dlg = w.about(modal=False)
if dlg is not None:
    shot(dlg, "10_acerca_de_version_y_compilacion.png")
    dlg.close()
print("versión de las capturas:", version_label())
w.close()
