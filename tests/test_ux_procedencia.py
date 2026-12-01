"""Interfaz (rama experimental de UX): procedencia del canal ECG, motivos de «no disponible», ayuda de las
mediciones, botones de guardar/exportar y procedencia de los marcadores. Datos SINTÉTICOS.

Solo se comprueban textos, tooltips e iconos: los cálculos y las exportaciones los cubren las pruebas de ECG.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6 import QtCore  # noqa: E402


@pytest.fixture
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_procedencia_canal_motivos_y_ayuda(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 1000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=12.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, fs)
    w = MainWindow()
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        rec = w.current_recording()
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        okey = f"orig:{rec.channels[0].id}"

        # canal original: sin afirmar que la señal no tenga filtros del equipo de adquisición
        g.sig.setCurrentIndex(g.sig.findData(okey))
        assert "Señal original importada" in g.sig_src.text()
        assert "sin transformaciones adicionales de Señalidor" in g.sig_src.text()
        assert "sin filtros" not in g.sig_src.text()

        # canal derivado: advertencia y cadena de operaciones con sus parámetros
        w.create_derived(okey, "notch", {"freq_hz": 60.0, "q": 30.0, "harmonics": 1})
        g.refresh_channels()
        g.sig.setCurrentIndex(g.sig.findData(f"der:{w.project.derived[-1].id}"))
        txt = g.sig_src.text()
        assert "Canal derivado" in txt and "Filtro notch" in txt and "freq_hz = 60" in txt
        assert "notch(" in g.sig_src.toolTip()

        # solo con R: los intervalos no disponibles muestran el motivo registrado por el cálculo
        g.sig.setCurrentIndex(g.sig.findData(okey))
        g.detect()
        rows = w.project.results["ecg"]["filas"]
        m = w.tbl_ecg.model_ if hasattr(w.tbl_ecg, "model_") else w.tbl_ecg.model()
        col = m.keys.index("QT")
        assert rows[0]["QT"]["valor"] is None
        assert m.data(m.index(0, col), QtCore.Qt.ItemDataRole.DisplayRole).startswith("— (falta ")
        assert "falta marcador" in m.data(m.index(0, col), QtCore.Qt.ItemDataRole.ToolTipRole)

        # ayuda de las mediciones en la cabecera de la tabla (la clave exportada no cambia)
        tip = m.headerData(col, QtCore.Qt.Orientation.Horizontal, QtCore.Qt.ItemDataRole.ToolTipRole)
        assert "final de T" in tip and "Clave en exportaciones: QT" in tip
        from PySide6 import QtWidgets
        assert any("Flujo de trabajo" in lb.text() for lb in g.findChildren(QtWidgets.QLabel))
        assert "Especie seleccionada: ECG humano — investigación (adulto)" in g.preset.toolTip()
        assert "Qué mide" in g.help_lbl.text() and "segmento PR" in g.help_lbl.toolTip()

        # guardar y exportar: textos e iconos distintos; siguen llamando a las mismas funciones
        assert w.a_export_tb.text() == "Exportar"
        assert w.a_export_tb.toolTip().startswith("Exportar resultados")
        assert "No guarda el proyecto" in w.a_export_tb.toolTip()
        save_tb = next(a for a in w.findChildren(type(w.a_export_tb)) if a.text() == "Guardar")
        assert save_tb.toolTip().startswith("Guardar proyecto") and "Exportar" in save_tb.toolTip()
        assert save_tb.icon().cacheKey() != w.a_export_tb.icon().cacheKey()
    finally:
        w.project.dirty = False
        w.close()


def test_motivo_breve_y_ayuda():
    from efanalyzer.gui.widgets import ECG_HELP, ecg_help_text, short_reason
    assert short_reason({"nota": "falta marcador: T_fin"}) == "falta T_fin"
    assert short_reason({"nota": "último latido del segmento: no hay QRS siguiente"}) == "último latido"
    assert short_reason({"nota": ""}) == ""
    assert short_reason({"nota": "x" * 80}).endswith("…")
    text = ecg_help_text()
    for k in ("RR:", "QRS:", "QT:", "TQ:", "Tp–Te:", "PR (intervalo):"):
        assert k in text
    assert "No es lo mismo" in ECG_HELP["PR_PQ"]


def test_procedencia_de_marcadores():
    from efanalyzer.gui.signal_view import marker_origin_text as f
    assert f("asistido", "plantilla: copiado").startswith("copiado del latido promedio")
    assert f("asistido", "plantilla: ajustado +1.5 ms, r = 0.950").startswith("ajustado a este latido")
    assert f("corregido") == "corregido manualmente"
    assert f("manual") == "colocado a mano"
    assert "pendiente" in f("automatico")


def test_ventana_cabe_en_1366x768(app, tmp_path, monkeypatch):
    """La página de inicio (oculta) ya no fija el tamaño mínimo de la ventana (antes ≈1319×800 lógicos)."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    try:
        w._set_workspace(False)  # inicio
        app.processEvents()
        assert w.stack.currentIndex() == 0 and w.welcome.isVisible()
        m = w.minimumSizeHint()
        # 1366×768 al 125 % ≈ 1093×614 unidades lógicas, menos la barra de tareas
        assert m.width() <= 1000 and m.height() <= 560, (m.width(), m.height())
    finally:
        w.project.dirty = False
        w.close()


def test_paneles_iniciales_dejan_espacio_a_la_grafica(app, tmp_path, monkeypatch):
    """Sin disposición guardada, en una ventana pequeña los paneles empiezan en su mínimo; la disposición que
    deja el usuario se conserva al cambiar de espacio de trabajo."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from PySide6 import QtCore as C
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=6.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    w = MainWindow()
    w.resize(1093, 576)  # 1366×768 al 125 %, sin la barra de tareas
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        app.processEvents()
        assert w.dock_an.width() <= w.dock_an.minimumWidth() + 20
        assert w.dock_tree.width() <= w.dock_tree.minimumWidth() + 20
        assert w.dock_res.height() <= 240
        # el usuario ensancha el panel de análisis: cambiar de espacio y volver no lo restablece
        w.resizeDocks([w.dock_an], [420], C.Qt.Orientation.Horizontal)
        app.processEvents()
        custom = w.dock_an.width()
        ws = w.workspace
        w.set_workspace("evocados" if ws != "evocados" else "ecg")
        app.processEvents()
        w.set_workspace(ws)
        app.processEvents()
        assert abs(w.dock_an.width() - custom) <= 4
    finally:
        w.project.dirty = False
        w.close()


def test_resumen_plegable_sin_ocultar_avisos(app, tmp_path, monkeypatch):
    """El resumen de la tabla se puede plegar para ver más filas; si contiene avisos se muestra siempre y el texto
    completo queda en el tooltip. «Más filas» abre el espacio «Resultados». Solo presentación."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from PySide6 import QtWidgets
    from efanalyzer.gui.main_window import MainWindow, settings
    w = MainWindow()
    w.show()
    try:
        w._set_workspace(True)
        app.processEvents()
        s = w.sum_ecg
        s.setText("Registro: X · Latidos: 10 · RR medio: 800 ms")
        s.toggle.setChecked(False)
        assert s.isHidden() and "RR medio: 800 ms" in s.toggle.toolTip()
        assert settings().value("resultados/resumen_visible/Resultados ECG") in (False, "false")
        s.setText("Registro: X · <b>⚠ posiciones en dos grupos: QT (revise antes de promediar)</b>")
        assert not s.isHidden() and "⚠" in s.toggle.text()
        s.setText("Registro: X · latidos con fiducial discrepante: T_fin 2")
        assert not s.isHidden()
        s.toggle.setChecked(True)
        s.setText("Registro: X · Latidos: 10")
        assert not s.isHidden()
        more = next(b for b in w.findChildren(QtWidgets.QToolButton) if b.text() == "Más filas")
        more.click()
        app.processEvents()
        assert w.workspace == "resultados"
    finally:
        w.project.dirty = False
        w.close()


def test_aviso_vista_compacta_resultados_ecg(app, tmp_path, monkeypatch):
    """Si en «Resultados ECG» no cabe ni una fila completa, un aviso ocupa el hueco de la tabla y distingue:
    análisis no realizado, análisis sin filas y resultados que no caben. No cambia el tamaño de los paneles
    ni las filas; el enlace usa el botón «Más filas» y lleva al espacio «Resultados». Datos SINTÉTICOS."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from PySide6 import QtWidgets
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=12.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    w = MainWindow()
    w.resize(1092, 582)  # 1366×768 al 125 %, sin la barra de tareas
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        w.set_workspace("ecg")
        app.processEvents()
        area = w.compact_areas["ecg"]
        res_h = w.dock_res.height()

        # sin análisis: si el hueco es muy bajo, el aviso lo dice; nunca habla de resultados que no caben
        area.setFixedHeight(8)
        app.processEvents()
        assert area.is_compact() and "Todavía no se ha realizado el análisis ECG" in area.notice.text()

        # con resultados que no caben: recuento de las filas ya cargadas y acceso a «Más filas»
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        g.detect()
        app.processEvents()
        rows = w.project.results["ecg"]["filas"]
        n = len(rows)
        assert n > 0 and w.tbl_ecg.rowCount() == n
        assert w.dock_res.height() == res_h  # el aviso no cambia la distribución de los paneles
        txt = area.notice.text()
        assert area.is_compact() and "Vista compacta" in txt and f"{n} latidos medidos" in txt
        assert "automáticos sin revisar" in txt and "«Más filas»" in txt
        assert "«Automática» no significa validada" in w.res_tabs.widget(1).findChild(QtWidgets.QLabel).text()
        w.tbl_ecg._bar.search.setText("zzz_sin_coincidencias")
        assert f"se ven 0 de {n}" in area.notice.text()
        w.tbl_ecg._bar.search.setText("")
        before = [dict(r) for r in rows]
        area.notice.linkActivated.emit("mas")  # mismo efecto que el botón «Más filas»
        app.processEvents()
        assert w.workspace == "resultados"
        assert w.project.results["ecg"]["filas"] == before  # solo presentación

        # con hueco suficiente vuelve la tabla
        area.setMinimumHeight(0)
        area.setMaximumHeight(16777215)
        app.processEvents()
        assert not area.is_compact() and area.stack.currentWidget() is w.tbl_ecg

        # análisis realizado sin filas: se distingue de «no realizado»
        w.project.results["ecg"] = dict(w.project.results["ecg"], filas=[])
        w.tbl_ecg.set_rows([])
        assert area.message().count("no produjo resultados") == 1
        w.project.results.pop("ecg")
        assert "Todavía no se ha realizado" in area.message()
    finally:
        w.project.dirty = False
        w.close()


def test_aviso_vista_compacta_evocados_y_regiones(app, tmp_path, monkeypatch):
    """UX7: el aviso de vista compacta también distingue los tres estados en «Resultados evocados» y
    «Mediciones de región». Si la pestaña de región muestra una comparación de segmentos (guardada aparte),
    no debe decir que no hay análisis. Datos SINTÉTICOS; no cambia ningún resultado."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import biphasic_train, write_labchart_txt
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=2.0, event_times=(0.5, 1.5), amps_pos=(1, 1),
                                   amps_neg=(-1, -1), noise_sd=0.005)
    src = tmp_path / "SINTETICO_evo.txt"
    write_labchart_txt(str(src), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, fs)
    w = MainWindow()
    w.resize(1092, 582)
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        app.processEvents()
        ev_area, reg_area = w.compact_areas["evocados"], w.compact_areas["regiones"]
        for a in (ev_area, reg_area):
            a.setFixedHeight(8)

        def show(i):  # el aviso se evalúa en la pestaña visible, como la ve el usuario
            w.res_tabs.setCurrentIndex(i)
            app.processEvents()
        show(0)
        assert ev_area.is_compact() and "Todavía no se ha realizado la medición de evocados" in ev_area.notice.text()
        show(2)
        assert reg_area.is_compact() and "Todavía no se ha realizado la medición de regiones" in reg_area.notice.text()

        rec = w.current_recording()
        ev = w.evoked
        ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
        ev.thr.setValue(2.5)
        ev.detect()
        ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
        ev.measure(False)
        show(0)
        n = len(w.project.results["evocados"]["filas"])
        assert n == 2 and f"{n} eventos medidos" in ev_area.notice.text()

        # comparación de segmentos: filas en la tabla de región, sin results["regiones"]
        w.view.set_x_range(0.0, 1.0)
        w.new_region("analisis")
        w.view.set_x_range(1.0, 2.0)
        w.new_region("analisis")
        a, b = [r.id for r in w.project.regions]
        rows = w.regions_panel.compare_segments(a, b)
        show(2)
        assert rows and "regiones" not in w.project.results
        txt = reg_area.notice.text()
        assert "Todavía no se ha realizado" not in txt and f"{len(rows)} mediciones de región" in txt

        # medición de región propiamente dicha
        w.regions_panel.sig.setCurrentIndex(w.regions_panel.sig.findData(f"orig:{rec.channels[1].id}"))
        w.regions_panel.measure(region_id=a)
        show(2)
        m = len(w.project.results["regiones"]["filas"])
        assert m >= 1 and f"{m} medici" in reg_area.notice.text()
    finally:
        w.project.dirty = False
        w.close()
