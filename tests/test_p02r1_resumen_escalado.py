"""P02-R1 (R1-150): el resumen de «Resultados ECG» no se recorta en la vista compacta.

Defecto de P02 (ledger n.º 21, captura del instalado al 150 %): cuando el panel «Resultados» es bajo, el diseño
reducía la etiqueta del resumen por debajo de la altura que su texto necesita para su anchura (su mínimo es pequeño
por el ajuste de línea) y conservaba el hueco de la tabla; la 3.ª línea salía cortada. La captura P02 se hizo en este
equipo (escala de Windows 125 %) con QT_SCALE_FACTOR=1,5: 2586×983 px físicos ≈ 1379×524 px lógicos, con el panel
«Resultados» de ≈180 px. Reproducido aquí con esos tamaños lógicos (P02-R1 ledger n.º 14): etiqueta de 37 px para
48 px de texto.

Criterio: o el texto entero cabe en el hueco visible, o el resumen tiene barra de desplazamiento vertical que
permite leerlo entero. Nunca texto cortado sin forma de verlo. Debe ejecutarse en su propio proceso.
"""
import os

os.environ["QT_QPA_PLATFORM"] = "windows"

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt  # noqa: E402

# (ventana, altura del panel «Resultados») en píxeles lógicos. «150_captura_P02» = tamaño de la captura de P02
SIZES = {"100": ((1920, 1000), 260), "125": ((1536, 800), 230), "150_captura_P02": ((1379, 524), 180),
         "175": ((1180, 450), 160), "estrecha": ((1000, 600), 170),
         # panel entre 2 y 3 líneas de resumen: el caso del programa instalado al 150 % (2,5 líneas visibles)
         "150_intermedio": ((1379, 524), 190), "150_intermedio_2": ((1379, 524), 194)}


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtGui, QtWidgets
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert QtGui.QGuiApplication.platformName() == "windows"
    return a


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6 import QtCore, QtWidgets
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setattr(MB, "question", staticmethod(lambda *a, **kw: MB.StandardButton.Yes))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    w.show()
    yield w
    w.project.dirty = False
    w.close()


def _mouse_project(win, tmp_path):
    """Ratón sintético con los parámetros del ejemplo del paquete (`SINTETICO_ECG_raton_600lpm_1000Hz.txt` de
    P01/P01-1/generar_demo_p01.py): el resumen más largo (intervalos sin valores, HRV, variabilidad limitada)."""
    from efanalyzer.io import importers as I
    fs = 1000.0
    _, e, _ = synthetic_ecg(fs=fs, duration=60.0, hr_bpm=600, rr_jitter_ms=3.0, species="raton", noise_sd=0.01,
                            seed=301)
    p = tmp_path / "SINTETICO_RATON_resumen.txt"
    write_labchart_txt(str(p), np.arange(e.size) / fs, {"ECG": e}, {"ECG": "mV"}, fs)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "raton"
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)  # «Analizar todo», como en la captura de P02


def _settle(app, n=6):
    for _ in range(n):
        app.processEvents()


def _size(app, win, escala):
    from PySide6 import QtCore
    (w, h), dock = SIZES[escala]
    win.resize(w, h)
    _settle(app, 3)
    win.resizeDocks([win.dock_res], [dock], QtCore.Qt.Orientation.Vertical)
    _settle(app)


@pytest.mark.parametrize("escala", list(SIZES))
def test_resumen_ecg_entero_o_desplazable(app, win, tmp_path, escala):
    _mouse_project(win, tmp_path)
    win.sum_ecg.toggle.setChecked(True)
    win.res_tabs.setCurrentIndex(1)
    _size(app, win, escala)
    lab = win.sum_ecg
    # E110: las medias pasaron a tarjetas (fila propia); el texto sigue teniendo varias líneas con HRV y avisos
    assert lab.isVisible() and lab.plain_text().count("·") > 8
    need = lab.heightForWidth(lab.width())
    assert need >= 2 * lab.fontMetrics().lineSpacing(), "el resumen de prueba debería ocupar varias líneas"
    # la etiqueta recibe toda la altura que necesita para su anchura (nada cortado dentro de ella)
    assert lab.height() >= need, f"{escala} %: etiqueta de {lab.height()} px para {need} px de texto"
    box = getattr(lab, "_box", None)
    assert box is not None, "el resumen debe estar en su contenedor desplazable (P02-R1)"
    line = lab.fontMetrics().lineSpacing()
    # al menos dos líneas enteras visibles (o todo el texto si es más corto)
    assert box.viewport().height() >= min(need, 2 * line), f"{escala}: se ven {box.viewport().height()} px"
    if box.viewport().height() < need:
        # no cabe entero: debe poder desplazarse hasta el final
        sb = box.verticalScrollBar()
        assert sb.isVisible() and sb.maximum() >= need - box.viewport().height() - 2, escala
        # y se ven líneas ENTERAS: nada de media línea cortada en el borde (instalado al 150/175 %, ledger n.º 27)
        assert box.viewport().height() % line == 0, f"{escala}: {box.viewport().height()} px no son líneas enteras"
        sb.setValue(line + line // 2)  # desplazar a media línea se ajusta a una línea entera
        assert sb.value() % line == 0 or sb.value() == sb.maximum()


@pytest.mark.parametrize("panel", [200, 260])
def test_con_sitio_el_resumen_se_ve_entero_sin_desplazar(app, win, tmp_path, panel):
    """Ventana de la captura de P02 (≈1379×524 lógicos) con el panel «Resultados» a 200 o 260 px: el resumen
    (3 líneas) debe verse entero, sin barra; el hueco de la tabla cede su sitio (muestra el aviso compacto)."""
    from PySide6 import QtCore
    _mouse_project(win, tmp_path)
    win.sum_ecg.toggle.setChecked(True)
    win.res_tabs.setCurrentIndex(1)
    win.resize(1379, 524)
    _settle(app, 3)
    win.resizeDocks([win.dock_res], [panel], QtCore.Qt.Orientation.Vertical)
    _settle(app)
    lab = win.sum_ecg
    need = lab.heightForWidth(lab.width())
    assert lab._box.viewport().height() >= need, f"panel {panel}: se ven {lab._box.viewport().height()} px de {need}"
    assert not lab._box.verticalScrollBar().isVisible()


def test_plegar_oculta_etiqueta_y_hueco(app, win):
    """Un resumen sin avisos se puede plegar; plegado no deja un hueco en blanco. Con aviso se muestra siempre."""
    lab = win.sum_ecg
    lab.setText("Registro: X · Latidos: 10 · RR medio: 800 ms")
    lab.toggle.setChecked(False)
    _settle(app)
    assert lab.isHidden()
    box = getattr(lab, "_box", None)
    assert box is None or box.isHidden(), "el hueco del resumen no debe quedar en blanco al plegarlo"
    lab.setText("⚠ aviso · " + lab.text())
    _settle(app)
    assert not lab.isHidden() and (box is None or not box.isHidden())
    lab.toggle.setChecked(True)
    lab.setText("Registro: X · Latidos: 10")
    _settle(app)
    assert not lab.isHidden() and (box is None or not box.isHidden())
