"""Regenera las capturas de docs/img/ con la interfaz real a partir de datos SINTÉTICOS de demostración.

Uso: python tools/capturas_doc.py   (abre ventanas reales unos segundos; no toca la configuración del usuario)
Las capturas muestran funciones que existen en esta versión; ninguna se edita a mano.
"""
import os
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="senalidor_capturas_")  # no tocar la configuración real
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="senalidor_capturas_local_")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

from efanalyzer.analysis import evoked as E  # noqa: E402
from efanalyzer.gui import theme  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

OUT = os.path.join(ROOT, "docs", "img")


def pump(n=12):
    for _ in range(n):
        QtWidgets.QApplication.processEvents()


NEUTRAL = r"D:\Laboratorio\Senalidor"


def _neutral(text: str) -> str:
    """Rutas personales → ruta de ejemplo (la carpeta del proyecto y la del usuario, con / o \\)."""
    for p in (ROOT, os.path.expanduser("~")):
        for v in (p, p.replace("\\", "/")):
            text = text.replace(v, NEUTRAL)
    return text


def sanitize(widget):
    """Quita rutas personales del texto visible antes de capturar (solo la presentación; los datos no cambian)."""
    top = widget.window()
    for w in [top] + top.findChildren(QtWidgets.QWidget):
        if isinstance(w, (QtWidgets.QLabel, QtWidgets.QLineEdit)):
            t = w.text()
            if _neutral(t) != t:
                w.setText(_neutral(t))
        elif isinstance(w, QtWidgets.QTextEdit):
            h = w.toHtml()
            if _neutral(h) != h:
                w.setHtml(_neutral(h))
        elif isinstance(w, QtWidgets.QListWidget):
            for i in range(w.count()):
                it = w.item(i)
                it.setText(_neutral(it.text()))
        elif isinstance(w, QtWidgets.QStatusBar):
            m = w.currentMessage()
            if m and _neutral(m) != m:
                w.showMessage(_neutral(m))


def save(widget, name, w=None, h=None):
    if w and h:
        widget.resize(w, h)
    pump()
    sanitize(widget)
    pump(4)
    widget.grab().save(os.path.join(OUT, name))
    print("captura:", name)


def capturas_n03(win, Project):
    """Revisión de eventos sobre la onda, unidades, multicanal, registros sincronizados y exportación de texto."""
    import numpy as np
    from efanalyzer.gui.export_dialog import TextExportDialog
    from efanalyzer.synthetic.generators import biphasic_train, write_labchart_txt
    win._load(Project(name="Revisión de eventos"))
    win.add_recordings(I.import_file(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_tres_canales.txt")))
    win.auto_analyze(show=False, ask_species=False)
    win.set_workspace("evocados")
    win.res_tabs.setCurrentIndex(0)
    win.tbl_ev.selectRow(1)
    save(win, "23_anotaciones_medicion.png")
    win.open_event_detail()
    save(win._detail, "24_vista_detallada.png", 1100, 680)
    win._detail.close()
    win.set_display_units({"amplitud": "µV", "duracion": "ms"})
    win.set_workspace("resultados")
    win.tbl_ev._bar.search.setText("estímulo")
    save(win, "25_tabla_filtrada_unidades.png")
    win.tbl_ev._bar.reset()
    win.tbl_ev.clear_filters()
    win.set_display_units({})
    # 16 canales sintéticos: cada panel conserva su altura y la vista se desplaza
    tmp = tempfile.mkdtemp(prefix="senalidor_capturas_datos_")
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=4.0, event_times=(0.5, 1.5, 2.5, 3.5), amps_pos=(1, 1, 1, 1),
                                   amps_neg=(-1, -1, -1, -1), noise_sd=0.01)
    rng = np.random.default_rng(16)
    cols = {"Estimulo": stim}
    cols.update({f"EF{k + 1:02d}": y * (0.4 + 0.05 * k) + rng.normal(0, 0.004, y.size) for k in range(15)})
    p16 = os.path.join(tmp, "SINTETICO_16_canales.txt")
    write_labchart_txt(p16, t, cols, {k: ("V" if k == "Estimulo" else "mV") for k in cols}, fs)
    win._load(Project(name="Dieciséis canales"))
    win.add_recordings(I.import_file(p16))
    win.set_workspace("exploracion")
    save(win, "26_dieciseis_canales.png")
    # dos registros con distinta frecuencia, vistos juntos por tiempo
    pa = os.path.join(tmp, "SINTETICO_respuesta_10kHz.txt")
    pb = os.path.join(tmp, "SINTETICO_estimulo_1kHz.txt")
    t1, y1, s1, _ = biphasic_train(fs=10000.0, duration=2.0, event_times=(0.5, 1.5), amps_pos=(1, 1), amps_neg=(-1, -1),
                                   noise_sd=0.01)
    write_labchart_txt(pa, t1, {"Respuesta": y1}, {"Respuesta": "mV"}, 10000.0)
    t2, _, s2, _ = biphasic_train(fs=1000.0, duration=2.0, event_times=(0.5, 1.5), amps_pos=(1, 1), amps_neg=(-1, -1),
                                  noise_sd=0.0)
    write_labchart_txt(pb, t2, {"Estimulo": s2}, {"Estimulo": "V"}, 1000.0)
    win._load(Project(name="Registros sincronizados"))
    win.add_recordings(I.import_file(pa) + I.import_file(pb))
    ra, rb = win.project.recordings
    win.rec_id = ra.id
    win.refresh_all()
    info = QtWidgets.QMessageBox.information
    QtWidgets.QMessageBox.information = lambda *a, **k: None  # el aviso de la base temporal no entra en la captura
    try:
        win.set_synchronized(rb.id, True)
    finally:
        QtWidgets.QMessageBox.information = info
    win.view.set_x_range(0.49, 0.52)
    win.view.auto_y()
    save(win, "27_registros_sincronizados.png")
    d = TextExportDialog(win)
    d.show()
    save(d, "28_exportar_texto.png", 620, 380)
    d.close()


def main():
    os.makedirs(OUT, exist_ok=True)
    pg.setConfigOptions(antialias=False, foreground="k", useOpenGL=False)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    theme.apply(app, "claro")
    app.setWindowIcon(theme.app_icon())
    from efanalyzer.gui.import_dialog import ImportDialog
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.panels import AverageDialog
    from efanalyzer.gui.profiles_qc import ProfilesDialog, QualityDialog, run_quality
    from efanalyzer.gui.tools import SpectrumDialog, TrendDialog

    win = MainWindow()
    win.resize(1440, 880)
    win.show()
    save(win, "01_inicio.png")
    raw = I.read_table(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_tres_canales.txt"))
    d = ImportDialog(raw)
    d.show()
    save(d, "02_importar.png", 1000, 680)
    d.close()
    win.open_project(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_demo.efproj"))
    win.set_workspace("exploracion")
    win.view.set_x_range(1.3, 2.3)
    win.a_cursors.setChecked(True)
    win.view.auto_y()
    save(win, "09_exploracion_cursores.png")
    win.a_cursors.setChecked(False)
    win.set_workspace("evocados")
    win.view.view_all()
    save(win, "03_evocados.png")
    win.view.set_x_range(1.48, 1.53)
    win.view.auto_y()
    win.redraw_markers()
    save(win, "04_evento_ampliado.png")
    win.set_workspace("ecg")
    win.view.set_x_range(1.0, 1.6)
    win.view.auto_y()
    win.redraw_markers()
    save(win, "05_ecg.png")
    # promedio de latidos con fiduciales fijados sobre la plantilla
    from efanalyzer.gui import tools as T
    T.BeatAverageDialog.exec = lambda self: 0
    win.ecg.beat_average()
    dlg = win.ecg._avg_dialog
    for kind in ("P_inicio", "QRS_inicio", "QRS_fin", "T_fin"):
        cb, sp = dlg.fid[kind]
        cb.setChecked(True)
    dlg.show()
    save(dlg, "10_ecg_fiduciales_promedio.png", 1150, 640)
    dlg.close()
    rec = win.current_recording()
    ep = E.epochs(rec.channels[1].data, rec.fs, rec.t0, [m.time for m in win.markers_of_kind("evento")], 10, 20)
    a = AverageDialog(win, ep, win.evoked.config(), "mV", "Respuesta", rec.fs, win)
    a.show()
    a.measure()
    save(a, "06_promedio.png", 900, 640)
    a.close()
    s = SpectrumDialog(win, win)
    s.show()
    save(s, "07_espectro.png", 900, 560)
    s.close()
    t = TrendDialog(win, win)
    t.table.setCurrentIndex(t.table.findData("ecg"))
    t.show()
    save(t, "08_tendencia.png", 900, 520)
    t.close()
    win.set_workspace("procesamiento")
    save(win, "11_procesamiento.png")
    win.set_workspace("resultados")
    save(win, "12_resultados.png")
    win.set_workspace("informes")
    save(win, "13_informes.png")
    pd = ProfilesDialog(win)
    pd.list.setCurrentRow(1)
    pd.show()
    save(pd, "14_perfiles.png", 980, 620)
    pd.close()
    qd = QualityDialog(win, run_quality(win), win.project.results["control_calidad"]["config"])
    qd.show()
    save(qd, "15_control_calidad.png", 1150, 520)
    qd.close()
    ab = win.about(modal=False)
    ab.show()
    save(ab, "16_acerca_de.png", 660, 580)
    ab.close()
    win.a_dark.setChecked(True)
    win.set_workspace("ecg")
    save(win, "17_ecg_tema_oscuro.png")
    win.a_dark.setChecked(False)
    # análisis automático sobre un registro sintético con nombres de canal neutros
    from efanalyzer.gui.automation_dialogs import AutoReportDialog, BatchDialog
    from efanalyzer.core.model import Project
    win._load(Project(name="Demostración automática"))
    win.add_recordings(I.import_file(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_tres_canales.txt")))
    rep = win.auto_analyze(show=False, ask_species=False)
    win.set_workspace("ecg")
    save(win, "18_tras_analisis_automatico.png")
    dlg = AutoReportDialog(win, rep)
    dlg.show()
    save(dlg, "19_informe_automatico.png", 980, 640)
    dlg.close()
    bd = BatchDialog(win)
    # rutas de ejemplo neutras: la captura no debe mostrar carpetas personales (no se ejecuta el lote)
    bd.inputs = [rf"D:\Laboratorio\Experimento_01\{f}" for f in sorted(os.listdir(os.path.join(ROOT, "datos_sinteticos")))
                 if f.lower().endswith((".txt", ".csv"))]
    bd.list.clear()
    bd.list.addItems(bd.inputs)  # no existen: se muestran sin pasar por batch_inputs
    bd.out.setText(r"D:\Laboratorio\Experimento_01\resultados_lote")
    bd.show()
    save(bd, "20_lotes.png", 760, 520)
    bd.close()
    # curva entrada-salida y periodos (ejemplo sintético con comentario «fármaco»)
    from efanalyzer.gui.tools import InputOutputDialog
    win._load(Project(name="Curva y fármaco"))
    win.add_recordings(I.import_file(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_curva_y_farmaco.txt")))
    win.auto_analyze(show=False, ask_species=False)
    io_d = InputOutputDialog(win, win)
    io_d.show()
    save(io_d, "21_curva_entrada_salida.png", 820, 560)
    io_d.close()
    tr = TrendDialog(win, win)
    tr.show()
    save(tr, "22_tendencia_periodos.png", 980, 560)
    tr.close()
    capturas_n03(win, Project)
    win.project.dirty = False
    win.close()
    QtCore.QTimer.singleShot(0, app.quit)


if __name__ == "__main__":
    main()
