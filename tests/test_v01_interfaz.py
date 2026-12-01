"""V01: defectos de interfaz observados en la pantalla real de Windows (1920×1080 al 125 %). Datos SINTÉTICOS.

Solo presentación: tamaño inicial de la ventana, idioma de los botones estándar de Qt y mensaje al calcular.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6 import QtCore  # noqa: E402


@pytest.fixture
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_ventana_inicial_cabe_en_el_area_util():
    """Medido en pantalla real: marco 1500×874 en (7, 0) y área útil 1536×816 (sobraban 58 px por abajo)."""
    from efanalyzer.gui.main_window import fit_to_available
    R, S, P = QtCore.QRect, QtCore.QSize, QtCore.QPoint
    minimo = S(1000, 560)
    size, pos = fit_to_available(R(7, 0, 1500, 874), S(1500, 844), R(0, 0, 1536, 816), minimo)
    assert size == S(1500, 786) and pos == P(7, 0)
    # 1366×768 al 100 % (barra de tareas de 40 px): ancho y alto
    size, pos = fit_to_available(R(100, 50, 1516, 959), S(1500, 920), R(0, 0, 1366, 728), minimo)
    assert size == S(1350, 689) and pos == P(0, 0)
    assert pos.x() + 1516 - 150 <= 1366 and pos.y() + 959 - 231 <= 728
    # si ya cabe, no cambia nada
    size, pos = fit_to_available(R(10, 10, 1200, 700), S(1200, 670), R(0, 0, 1920, 1040), minimo)
    assert size == S(1200, 670) and pos == P(10, 10)
    # nunca por debajo del mínimo de la ventana
    size, _ = fit_to_available(R(0, 0, 1500, 950), S(1500, 920), R(0, 0, 800, 500), minimo)
    assert size == minimo
    # barra de tareas arriba o a la izquierda: el marco empieza dentro del área útil
    _, pos = fit_to_available(R(0, 0, 1500, 874), S(1500, 844), R(60, 48, 1476, 816), minimo)
    assert pos.x() >= 60 and pos.y() >= 48


def test_fit_to_screen_no_toca_ventana_que_cabe(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    try:
        scr = w.screen().availableGeometry()
        w.resize(min(1000, scr.width() - 50), min(560, scr.height() - 60))
        w.show()
        app.processEvents()
        before = (w.size(), w.frameGeometry().topLeft())
        fg = w.frameGeometry()
        if scr.contains(fg):
            assert w.fit_to_screen() is False
            assert (w.size(), w.frameGeometry().topLeft()) == before
        w.showMaximized()
        app.processEvents()
        assert w.fit_to_screen() is False  # una ventana maximizada no se toca
    finally:
        w.project.dirty = False
        w.close()


def test_botones_estandar_de_qt_en_espanol(app):
    """En Windows los mensajes «¿Guardar los cambios?» mostraban Save / Discard / Cancel."""
    from efanalyzer.__main__ import install_qt_spanish
    tr = install_qt_spanish(app)
    if tr is None:
        pytest.skip("este PySide6 no incluye qtbase_es.qm")
    try:
        t = QtCore.QCoreApplication.translate
        assert t("QPlatformTheme", "Save") == "Guardar"
        assert t("QPlatformTheme", "Discard") == "Descartar"
        assert t("QPlatformTheme", "Cancel") == "Cancelar"
    finally:
        app.removeTranslator(tr)
    assert QtCore.QCoreApplication.translate("QPlatformTheme", "Save") == "Save"  # no afecta a otras pruebas


def test_calcular_intervalos_avisa_en_la_barra_de_estado(app, tmp_path, monkeypatch):
    """«Calcular RR, FC e intervalos» dejaba en la barra de estado el mensaje del paso anterior."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=8.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    w = MainWindow()
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        g.detect()
        rows_before = [dict(r) for r in w.project.results["ecg"]["filas"]]
        w.statusBar().clearMessage()
        g.compute(silent=True)  # llamadas internas: sin mensaje
        assert w.statusBar().currentMessage() == ""
        g.compute()
        msg = w.statusBar().currentMessage()
        n = len(w.project.results["ecg"]["filas"])
        assert f"calculados en {n} latidos" in msg and "pendientes de revisión" in msg
        # solo el mensaje: las filas no cambian (salvo la fecha del cálculo, que no está en las filas)
        assert w.project.results["ecg"]["filas"] == rows_before
    finally:
        w.project.dirty = False
        w.close()


def test_aviso_compacto_concuerda_en_numero(app, tmp_path, monkeypatch):
    """El aviso de vista compacta decía «1 automáticos sin revisar» (visto en pantalla real)."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    try:
        area = w.compact_areas["ecg"]
        rows = [{"estado_revision": "detectado_automaticamente"}] + [{"estado_revision": "pendiente"}] * 23
        w.project.results["ecg"] = {"filas": rows}
        w.tbl_ecg.set_rows(rows)
        msg = area.message()
        assert "1 automático sin revisar" in msg and "23 pendientes" in msg and "automáticos" not in msg
        rows = [{"estado_revision": "pendiente"}, {"estado_revision": "corregido"}, {"estado_revision": "corregido"}]
        w.tbl_ecg.set_rows(rows)
        msg = area.message()
        assert "1 pendiente," in msg and "2 corregidos" in msg
    finally:
        w.project.dirty = False
        w.close()
