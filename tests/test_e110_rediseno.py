"""E110 (rediseño): estado por registro en el árbol, etiquetas de la barra de contexto y tarjetas de medias.

Solo presentación: ninguna prueba cambia ni recalcula mediciones. Datos SINTÉTICOS.
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_estado_de_registro_sin_qt():
    from efanalyzer.core.active_results import record_status
    pend = {"QRS": {"valor": 20.0, "estado": "pendiente_revision"}}
    ok = {"QRS": {"valor": 20.0, "estado": "detectado_automaticamente"}}
    res = {"ecg_por_registro": {"a|x": {"recording_id": "a", "filas": [pend, pend, ok]},
                                "b|x": {"recording_id": "b", "filas": [ok]},
                                "c|x": {"recording_id": "c", "filas": [ok],
                                        "advertencias": ["REQUIERE REVISIÓN: latidos incoherentes"]}},
           "presion_por_senal": {"b|p": {"recording_id": "b"}, "d|p": {"recording_id": "d"}}}
    assert record_status(res, "a") == ("2 por revisar", "aviso")
    assert record_status(res, "b") == ("sin pendientes", "ok")
    assert record_status(res, "c") == ("requiere revisión", "aviso")
    assert record_status(res, "d") == ("presión calculada", "info")
    assert record_status(res, "z") == ("sin analizar", "info")
    assert record_status({}, "a") == ("sin analizar", "info")


def test_etiquetas_de_la_barra():
    from efanalyzer.gui.context_bar import ContextBar
    assert ContextBar.chip_text("Calidad", "Aceptable (100 % utilizable)") == "Calidad: Aceptable"
    assert ContextBar.chip_text("Latidos", "113 (n con valor: QRS 113)") == "113 latidos"
    assert ContextBar.chip_text("Pendientes", "5 latidos") == "5 por revisar"
    assert ContextBar.chip_text("Especie", "rata (del registro)") == "rata"


@pytest.fixture
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_arbol_y_tarjetas_en_la_ventana(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=12.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    w = MainWindow()
    w.resize(1600, 1000)
    w.show()
    try:
        w.add_recordings(I.import_file(str(src)))
        app.processEvents()
        assert w.tree.isHeaderHidden()
        rec_item = w.tree.topLevelItem(0).child(0)
        assert "sin analizar" in rec_item.text(1) and "1000 Hz" in rec_item.toolTip(0)
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        g.detect()
        w.check_stale()
        app.processEvents()
        assert "por revisar" in rec_item.text(1) or "sin pendientes" in rec_item.text(1)
        # tarjetas: mismas medias que el resumen guardado, con un decimal
        s = w.project.results["ecg"]["resumen"]
        assert f"{s['rr_media_ms']:.1f} ms" in w.tiles_ecg.text()
        assert "RR medio" in w.sum_ecg.toolTip()
        # en el espacio Resultados (tabla alta) caben a la vez tarjetas y tabla
        w.set_workspace("resultados")
        w.res_tabs.setCurrentIndex(1)
        for _ in range(6):
            app.processEvents()
        assert w.tiles_ecg.isVisible() and not w.compact_areas["ecg"].is_compact()
    finally:
        w.project.dirty = False
        w.close()


def test_espacio_presion_enfoca_su_canal(app, tmp_path, monkeypatch):
    """Fase C: en el espacio Presión la gráfica muestra solo el canal elegido (se puede desactivar) y al salir vuelven
    todos; por debajo del 80 % de pulsos válidos el panel lo avisa. Ningún resultado cambia."""
    import numpy as np
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.gui.pressure_panel import MIN_VALID_PCT
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=6.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=3)
    t = np.arange(e.size) / 1000.0
    p = 95 + 18 * (1 + np.sin(2 * np.pi * 5.5 * t - np.pi / 2))
    f = tmp_path / "SINTETICO_P.txt"
    write_labchart_txt(str(f), t, {"ECG": e, "Presion": p}, {"ECG": "mV", "Presion": "mmHg"}, 1000.0)
    w = MainWindow()
    w.resize(1600, 1000)
    w.show()
    try:
        rec = I.import_file(str(f))[0]
        w.add_recordings([rec])
        w.rec_id = rec.id
        w.refresh_all(reset_view=True)
        pkey = f"orig:{rec.channels[1].id}"
        w.set_workspace("ecg")
        assert len(w.view.traces) == 2
        w.set_workspace("presion")
        w.pressure.sig.setCurrentIndex(w.pressure.sig.findData(pkey))
        w.pressure.only_channel.setChecked(True)
        app.processEvents()
        assert [tr.key for tr in w.view.traces] == [pkey]
        res = w.pressure.analyze(key=pkey, species="rata", ptype="arterial")
        assert res["resumen"]["n_validos"] > 0
        w.context_bar.refresh()
        bar = w.context_bar.text()
        assert "pulsos&nbsp;válidos" in bar and "Canal&nbsp;ECG" not in bar and "latidos" not in bar
        w.pressure.only_channel.setChecked(False)
        assert len(w.view.traces) == 2
        w.pressure.only_channel.setChecked(True)
        w.set_workspace("ecg")
        assert len(w.view.traces) == 2
        assert "Canal&nbsp;ECG" in w.context_bar.text()
        # aviso del criterio de pulsos válidos (solo presentación)
        bad = {"resumen": {"n_validos": 7, "n_pulsos": 10, "pct_validos": 70.0, "tipo_presion": "arterial"}}
        w.pressure.show_summary(bad)
        assert f"{MIN_VALID_PCT} %" in w.pressure.summary.text()
        w.pressure.show_summary(res)
        assert (f"{MIN_VALID_PCT} %" in w.pressure.summary.text()) == (res["resumen"]["pct_validos"] < MIN_VALID_PCT)
    finally:
        w.project.dirty = False
        w.close()


def test_ficha_del_latido_y_rotulos_solo_en_el_elegido(app, tmp_path, monkeypatch):
    """Fase B (2): la ficha muestra las medidas del latido elegido; los fiduciales y las R solo se rotulan en él y
    las medidas del ECG no se escriben sobre el trazo. Los valores son los mismos de la tabla."""
    import pyqtgraph as pg
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.analysis import review as RV
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=4.0, hr_bpm=360.0, species="rata", noise_sd=0.003, seed=2)
    src = tmp_path / "SINTETICO_R.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    w = MainWindow()
    w.resize(1600, 1000)
    w.show()
    try:
        rec = I.import_file(str(src))[0]
        rec.experiment.update(especie="rata")
        w.add_recordings([rec])
        w.rec_id = rec.id
        w.refresh_all(reset_view=True)
        w.auto_analyze(show=False, ask_species=False)
        app.processEvents()
        card = w.ecg.beat_card
        assert card.row is None and not card.b_rev.isEnabled()
        res = w.active_result("ecg")
        i = 5
        w.view.set_x_range(res["filas"][i]["t_R"]["valor"] - 0.3, res["filas"][i]["t_R"]["valor"] + 0.3)
        w.res_tabs.setCurrentIndex(1)
        w.tbl_ecg.selectRow(i)
        w._on_result_row("ecg", i)
        app.processEvents()
        assert card.row == i and f"Latido {i + 1}" in card.title.text()
        rr = res["filas"][i]["RR"]["valor"]
        assert card.values["RR"].text() == f"{rr:.1f} ms".replace(".", ",")
        # rótulos: solo los marcadores de latido dentro de la ventana del elegido
        a, b = w.selected_ecg_beat_window()
        beat = {"R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin"}
        info = [(w.view._marker_time[m], k, s) for m, (k, _c, _l, _o, s) in w.view._marker_info.items() if k in beat]
        assert any(s for _t, _k, s in info), "el latido elegido lleva rótulos"
        assert all(s == (a <= tt <= b) for tt, _k, s in info)
        # medidas del ECG: líneas sobre el trazo, sin texto
        if w.a_overlay.isChecked():
            assert not any(isinstance(it, pg.TextItem) for it in w.view._overlay_items)
        # marcar revisado desde la ficha
        card.b_rev.click()
        app.processEvents()
        assert w.active_result("ecg")["filas"][i].get("estado_revision") == RV.REVISADO or \
            "revisado" in card.title.text()
    finally:
        w.project.dirty = False
        w.close()
