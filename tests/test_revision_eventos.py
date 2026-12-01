"""Revisión de eventos en la GUI: anotaciones, tabla ↔ gráfica, vista detallada, estados, tabla filtrable,
unidades de presentación. Sin pantalla, con datos SINTÉTICOS."""
import csv
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.analysis import review as RV  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.project.dirty = False
    if w._detail is not None:
        w._detail.close()
    w.close()


@pytest.fixture
def measured(win, tmp_path):
    fs = 4000.0
    t, y, stim, truth = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 0.8, 1.2),
                                       amps_neg=(-1, -0.8, -1.2), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=3.0, hr_bpm=300.0, noise_sd=0.005)
    p = tmp_path / "SINTETICO_revision.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    stim_id, resp_id, ecg_id = [c.id for c in rec.channels]
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{stim_id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{resp_id}"))
    ev.w0.setValue(1.0)
    ev.w1.setValue(15.0)
    ev.measure(use_corrections=False)
    return rec, resp_id, ecg_id


def test_seleccionar_fila_dibuja_anotaciones_y_navega(win, measured, app):
    rec, resp_id, _ = measured
    res = win.project.results["evocados"]
    assert res["senal_clave"] == f"orig:{resp_id}"
    win.tbl_ev.selectRow(1)
    app.processEvents()
    a, b = win.view.x_range()
    t1 = res["filas"][1]["t_evento_s"]["valor"]
    assert a < t1 < b and b - a < 0.1  # la gráfica fue al evento
    i = win.view.overlay_trace_index()
    assert win.view.traces[i].key == f"orig:{resp_id}"
    assert win.view._overlay_items  # hay anotaciones dibujadas
    # ocultar todas las anotaciones
    win.a_overlay.setChecked(False)
    assert not win.view._overlay_items
    win.a_overlay.setChecked(True)
    assert win.view._overlay_items
    n_all = len(win.view._overlay_items)
    win._clean_layers()
    assert 0 < len(win.view._overlay_items) < n_all


def test_clic_en_la_grafica_selecciona_la_fila(win, measured, app):
    res = win.project.results["evocados"]
    win.view.set_x_range(0.0, 3.0)
    t2 = res["filas"][2]["t_evento_s"]["valor"] + 0.004
    assert win.select_result_at(t2, None)
    assert win.tbl_ev.current_source_row() == 2
    a, b = win.view.x_range()
    assert (a, b) == pytest.approx((0.0, 3.0))  # seleccionar desde la gráfica no mueve la vista
    assert not win.select_result_at(1.0, None)  # lejos de cualquier evento


def test_tabla_ordenada_y_filtrada_conserva_indices(win, measured, app):
    tbl = win.tbl_ev
    col = tbl.model_.keys.index("pico_a_pico")
    tbl.sortByColumn(col, QtCore_desc())
    app.processEvents()
    vis = tbl.visible_source_rows()
    vals = [tbl.rows[i]["pico_a_pico"]["valor"] for i in vis]
    assert vals == sorted(vals, reverse=True)
    tbl.selectRow(1)
    assert tbl.current_source_row() == 1 and tbl.selected_rows() == [1]
    # filtro de texto
    tbl.set_filter_text("no coincide con nada")
    assert tbl.proxy.rowCount() == 0
    tbl.selectRow(2)  # pedir una fila oculta quita los filtros
    assert tbl.proxy.rowCount() == 3 and tbl.current_source_row() == 2
    # ocultar columna y copiar la selección
    tbl.set_column_visible("de_basal", False)
    head, rows = tbl.selection_table([0, 2])
    assert not any("DE" in h and "basal" in h for h in head) and len(rows) == 2
    tbl.copy_selection()
    assert QtWidgets.QApplication.clipboard().text().count("\n") == 1


def QtCore_desc():
    from PySide6 import QtCore
    return QtCore.Qt.SortOrder.DescendingOrder


def test_estados_de_revision_y_exclusion(win, measured):
    res = win.project.results["evocados"]
    assert {r["estado_revision"] for r in res["filas"]} <= {RV.DETECTADO, RV.PENDIENTE}
    win.set_review_state("evocados", [0], RV.REVISADO)
    assert res["filas"][0]["estado_revision"] == RV.REVISADO
    win.set_review_state("evocados", [1], RV.NO_IDENTIFICABLE)
    win.exclude_rows("evocados", [2], motivo="artefacto")
    res = win.project.results["evocados"]  # la exclusión vuelve a medir
    st = [r["estado_revision"] for r in res["filas"]]
    assert st == [RV.REVISADO, RV.NO_IDENTIFICABLE, RV.RECHAZADO]  # las marcas sobreviven a la nueva medición
    # filtro por estado
    win.tbl_ev.set_filter_state(RV.REVISADO)
    assert win.tbl_ev.visible_source_rows() == [0]
    win.tbl_ev.set_filter_state("excluidos")
    assert win.tbl_ev.visible_source_rows() == [2]
    win.tbl_ev.clear_filters()
    win.set_review_state("evocados", [0], None)
    assert win.project.results["evocados"]["filas"][0]["estado_revision"] != RV.REVISADO


def test_vista_detallada_corrige_un_pico_sin_tocar_el_original(win, measured, app):
    rec, resp_id, _ = measured
    original = rec.channel(resp_id).data.copy()
    win.tbl_ev.selectRow(0)
    win.open_event_detail()
    d = win._detail
    assert d is not None and d.row == 0 and d.table.rowCount() > 10
    assert "pico_positivo" in d._lines
    r0 = win.project.results["evocados"]["filas"][0]
    t_new = r0["t_pico_positivo_s"]["valor"] + 0.0005
    win.correct_event_point(0, "pico_positivo", t_new)
    r0 = win.project.results["evocados"]["filas"][0]
    assert r0["pico_positivo"]["estado"] == "corregida_manual"
    assert r0["t_pico_positivo_s"]["valor"] == pytest.approx(t_new, abs=0.5 / rec.fs)
    assert r0["estado_revision"] == RV.CORREGIDO
    assert np.array_equal(rec.channel(resp_id).data, original)
    assert win.tbl_ev.current_source_row() == 0
    d.step(+1)
    assert d.row == 1 and win.tbl_ev.current_source_row() == 1
    # deshacer devuelve la medición sin corrección del marcador
    win.undo()
    mk = [m for m in win.project.markers if m.kind == "pico_positivo" and m.origin in ("corregido", "manual")]
    assert not mk


def test_unidades_de_presentacion(win, measured, app):
    tbl = win.tbl_ev
    j = tbl.model_.keys.index("pico_a_pico")
    v_mv = tbl.rows[0]["pico_a_pico"]["valor"]
    win.set_display_units({"amplitud": "µV", "duracion": "µs", "derivada": "mV/ms"})
    assert "(µV)" in tbl.model_.headers[j]
    txt = tbl.model_.data(tbl.model_.index(0, j))
    assert float(txt) == pytest.approx(v_mv * 1000, rel=1e-5)
    jt = tbl.model_.keys.index("t_evento_s")
    assert "(s)" in tbl.model_.headers[jt]  # tiempos absolutos sin convertir
    assert tbl.rows[0]["pico_a_pico"]["valor"] == v_mv  # el dato no cambia
    jd = tbl.model_.keys.index("velocidad_despolarizacion")
    assert "(mV/ms)" in tbl.model_.headers[jd]
    # las anotaciones también
    win.tbl_ev.selectRow(0)
    got = win.overlay_for("evocados", 0)
    lab = [p for p in got[1] if p["capa"] == "amplitud" and p.get("flechas")][0]["etiqueta"]
    assert "µV" in lab
    win.set_display_units({})
    assert "(mV)" in tbl.model_.headers[j]


def test_exportar_seleccion_con_unidades_y_texto_seguro(win, measured, tmp_path, monkeypatch):
    win.set_display_units({"amplitud": "µV"})
    out = tmp_path / "sel.csv"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    win.project.results["evocados"]["filas"][0]["etiqueta_evento"] = "=HYPERLINK(\"x\")"
    win.export_table_selection("evocados", [0, 1])
    lines = list(csv.reader(open(out, encoding="utf-8-sig")))
    head = next(r for r in lines if not r[0].startswith("#"))
    data = lines[lines.index(head) + 1:]
    assert len(data) == 2
    j = head.index("Amplitud pico a pico (µV)")
    assert float(data[0][j]) == pytest.approx(win.project.results["evocados"]["filas"][0]["pico_a_pico"]["valor"] * 1000)
    jc = head.index("Condición")
    assert data[0][jc] == "'=HYPERLINK(\"x\")"  # texto, no fórmula


def test_ecg_latido_con_anotaciones(win, measured, app):
    rec, _, ecg_id = measured
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ecg_id}"))
    g.detect()
    res = win.project.results["ecg"]
    assert res["senal_clave"] == f"orig:{ecg_id}" and len(res["filas"]) > 5
    win.res_tabs.setCurrentIndex(1)
    win.tbl_ecg.selectRow(3)
    got = win.overlay_for("ecg", 3)
    assert got is not None and any(p["capa"] == "ecg_rr" for p in got[1])
    t3 = res["filas"][3]["t_R"]["valor"]
    win.tbl_ecg.clearSelection()
    win.view.set_x_range(0, 3)
    assert win.select_result_at(t3 + 0.005, None)
    assert win.tbl_ecg.current_source_row() == 3
    win.open_event_detail()
    assert win._detail.kind == "ecg" and win._detail.row == 3


def test_importar_analiza_automaticamente_y_se_puede_desactivar(win, tmp_path, monkeypatch, app):
    from efanalyzer.gui import import_dialog
    monkeypatch.setattr(import_dialog.ImportDialog, "exec", lambda self: (self._accept(), self.result())[1])
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1, 1),
                                   amps_neg=(-1, -1, -1), noise_sd=0.005)
    p = tmp_path / "SINTETICO_importar.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, fs)
    assert win.auto_on_import()  # activado por defecto
    win.import_file(str(p))
    rec = win.current_recording()
    assert rec.id in win.project.results["analisis_automatico"]
    assert len(win.project.results["evocados"]["filas"]) == 3
    assert win._auto_dialog.isVisible() and not win._auto_dialog.isModal()
    win._auto_dialog.close()
    # desactivado: importar no analiza
    win.a_auto_import.setChecked(False)
    assert not win.auto_on_import()
    p2 = tmp_path / "SINTETICO_importar2.txt"
    write_labchart_txt(str(p2), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, fs)
    win.import_file(str(p2))
    assert win.current_recording().id not in win.project.results["analisis_automatico"]


def test_cancelar_el_analisis_conserva_lo_hecho(win, tmp_path, app):
    from efanalyzer.gui import automation as AU
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1, 1),
                                   amps_neg=(-1, -1, -1), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=3.0, hr_bpm=300.0, noise_sd=0.005)
    p = tmp_path / "SINTETICO_cancelar.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    seen = []

    def progress(txt):
        seen.append(txt)
        return not txt.startswith("evocados")  # cancela después de medir los evocados
    rep = AU.analyze_recording(win, progress=progress)
    assert rep["cancelado"] and any("cancelado" in a for a in rep["avisos"])
    assert not rep["ecg"]  # el ECG no se llegó a analizar
    assert len(win.project.results["evocados"]["filas"]) == 3  # lo medido se conserva
    assert win.project.results["analisis_automatico"][win.rec_id] is rep


def test_resumen_de_revision_y_dudosos(win, measured, app):
    rec = measured[0]
    res = win.project.results["evocados"]
    res["filas"][1]["pico_a_pico"] = dict(res["filas"][1]["pico_a_pico"], estado="pendiente_revision")
    win.set_review_state("evocados", [0], RV.REVISADO)
    ov = win.review_overview(rec.id)
    assert ov["eventos"] == 3 and ov["medidos"] == 3 and ov["con_pendientes"] >= 1 and ov["revisados"] == 1
    assert win.review_doubtful()
    assert 1 in win.tbl_ev.visible_source_rows() and 0 not in win.tbl_ev.visible_source_rows()
    assert win._detail is not None and win._detail.row in win.tbl_ev.visible_source_rows()
    from efanalyzer.gui.automation_dialogs import AutoReportDialog
    from efanalyzer.gui import automation as AU
    rep = AU.analyze_recording(win)
    dlg = AutoReportDialog(win, rep)
    assert "Medidos" in dlg.overview.text()
    dlg.close()


def test_exportar_texto_con_perfil_desde_la_interfaz(win, measured, tmp_path, app):
    from efanalyzer.gui.export_dialog import run_text_export
    from efanalyzer.io import text_export as T
    base = str(tmp_path / "salida")
    files = run_text_export(win, base, {"contenido": ["mediciones", "eventos", "metadatos", "senales"],
                                        "perfil": "csv_es", "intervalo": "completo", "cifras": 10})
    names = sorted(os.path.basename(f) for f in files)
    assert names == ["salida_eventos.csv", "salida_evocados.csv", "salida_metadatos.csv", "salida_senales.csv"]
    rec = measured[0]
    assert T.read_back_rows(base + "_senales.csv", "csv_es") == rec.n_samples
    txt = open(base + "_evocados.csv", encoding="utf-8-sig").read()
    assert ";" in txt and "pico_a_pico" in txt and "estado_revision" in txt


def test_unidades_en_los_ejes_y_anotaciones(win, measured, app):
    rec, resp_id, _ = measured
    key = f"orig:{resp_id}"
    raw = rec.channel(resp_id).data
    win.tbl_ev.selectRow(0)
    i = win.view.overlay_trace_index()
    bar0 = [it for it in win.view._overlay_items]
    assert bar0
    win.set_display_units({"amplitud": "µV"})
    tr = next(tr for tr in win.view.traces if tr.key == key)
    assert tr.unit == "µV" and tr.scale == pytest.approx(1000.0) and "(µV)" in tr.label
    assert np.allclose(tr.y, raw * 1000.0) and rec.channel(resp_id).data is raw  # el dato no cambia
    k, v = tr.value_at(1.0)
    assert v == pytest.approx(raw[k] * 1000.0)
    # la barra pico a pico se dibuja en µV, a la altura de la traza escalada
    got = win.overlay_for("evocados", 0)
    from efanalyzer.gui import measure_overlay as MO
    bar = [p for p in MO.scale(got[1], tr.scale) if p["capa"] == "amplitud" and p.get("flechas")][0]
    r0 = win.project.results["evocados"]["filas"][0]
    assert max(bar["y"]) - min(bar["y"]) == pytest.approx(r0["pico_a_pico"]["valor"] * 1000.0)
    assert win.view.overlay_trace_index() == i and win.view._overlay_items
    win.set_display_units({})
    tr = next(tr for tr in win.view.traces if tr.key == key)
    assert tr.unit == "mV" and tr.scale == 1.0 and tr.y is raw


def test_superponer_canal_en_otra_escala_del_mismo_tipo(win, tmp_path, app):
    fs = 2000.0
    t = np.arange(4000) / fs
    p = tmp_path / "SINTETICO_escalas.txt"
    write_labchart_txt(str(p), t, {"A": np.sin(t), "B": 1000.0 * np.sin(t)}, {"A": "mV", "B": "µV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    a, b = [f"orig:{c.id}" for c in rec.channels]
    assert win.superpose(b, a)
    host = next(tr for tr in win.view.traces if tr.key == a)
    assert np.allclose(host.extras[0][2], host.y)  # 1000 µV dibujados como 1 mV


def test_vista_general_y_evento_siguiente(win, measured, app):
    rec = measured[0]
    v = win.view
    assert v.overview.isVisible()
    xs, ys = v._ov_curve.getData()
    assert xs.size <= 4000 and xs[0] == pytest.approx(rec.t0, abs=1e-9)
    # marcas: los tres eventos, coloreados por estado
    win.set_review_state("evocados", [1], RV.REVISADO)
    assert len(v._ov_ticks_data) == 3
    assert v._ov_ticks_data[1][1] == win.REVIEW_COLORS[RV.REVISADO]
    # el recuadro sigue a la vista y moverlo mueve la vista
    v.set_x_range(1.0, 1.2)
    assert v._ov_region.getRegion() == pytest.approx((1.0, 1.2))
    v._ov_region.setRegion((2.0, 2.2))
    v._ov_region_moved()
    assert v.x_range() == pytest.approx((2.0, 2.2))
    v.center_on(0.5)
    a, b = v.x_range()
    assert (a + b) / 2 == pytest.approx(0.5) and b - a == pytest.approx(0.2)
    # evento siguiente / anterior respetan el orden visible
    win.res_tabs.setCurrentIndex(0)
    win.tbl_ev.selectRow(0)
    win.step_event(+1)
    assert win.tbl_ev.current_source_row() == 1
    win.step_event(+1)
    win.step_event(+1)  # no pasa del último
    assert win.tbl_ev.current_source_row() == 2
    win.step_event(-1)
    assert win.tbl_ev.current_source_row() == 1
    win.a_overview.setChecked(False)
    assert not v.overview.isVisible()
    win.refresh_view()
    assert not v.overview.isVisible()
    win.a_overview.setChecked(True)


def test_listar_eventos_de_una_region(win, measured, app):
    assert win.list_events_in_region(1.0, 2.0) == 1
    assert win.tbl_ev.visible_source_rows() == [1]
    assert "región" in win.tbl_ev._bar.count.text()
    win.tbl_ev.selectRow(0)  # pedir una fila fuera del filtro lo quita
    assert len(win.tbl_ev.visible_source_rows()) == 3
    win.list_events_in_region(0.0, 3.0)
    assert len(win.tbl_ev.visible_source_rows()) == 3
    win.list_events_in_region(2.9, 3.0)
    assert win.tbl_ev.visible_source_rows() == []
    win.tbl_ev._bar.state.activated.emit(0)
    assert len(win.tbl_ev.visible_source_rows()) == 3


def test_aviso_de_parametros_cambiados(win, measured, app):
    bar = win.tbl_ev._bar
    assert win.stale_parameters("evocados") == [] and not bar.warn.isVisible()
    win.evoked.w1.setValue(25.0)
    win.check_stale()
    assert win.stale_parameters("evocados") == ["win_end_ms"] and bar.warn.isVisible()
    assert "win_end_ms" in bar.warn.text() and "vuelva a medir" in bar.warn.toolTip()
    win.evoked.measure(use_corrections=False)
    assert not bar.warn.isVisible()
    assert win.project.results["evocados"]["config"]["win_end_ms"] == 25.0


def test_informe_con_evento_representativo(win, measured, tmp_path, app):
    res = win.project.results["evocados"]
    pp = [r["pico_a_pico"]["valor"] for r in res["filas"]]
    i = win.representative_row("evocados")
    assert abs(pp[i] - float(np.median(pp))) == min(abs(v - float(np.median(pp))) for v in pp)
    figs = win.representative_figures()
    assert len(figs) == 1 and figs[0][1][:4] == b"\x89PNG" and "SINTÉTICOS" in figs[0][0]
    out = win.export_report(str(tmp_path / "inf.html"))
    txt = open(out, encoding="utf-8").read()
    assert "Evento representativo" in txt and txt.count("data:image/png;base64,") >= 2
    pdf = win.export_report(str(tmp_path / "inf.pdf"))
    assert os.path.getsize(pdf) > 20_000


def test_corregir_fiducial_de_un_latido_desde_la_vista_detallada(win, measured, app):
    rec, _, ecg_id = measured
    original = rec.channel(ecg_id).data.copy()
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ecg_id}"))
    g.detect()
    g.qrs()
    res = win.project.results["ecg"]
    row = 3
    pts = win.beat_points(row)
    assert "R" in pts and "QRS_inicio" in pts and "QRS_fin" in pts
    qrs0 = res["filas"][row]["QRS"]["valor"]
    win.res_tabs.setCurrentIndex(1)
    win.tbl_ecg.selectRow(row)
    win.open_event_detail()
    assert "QRS_fin" in win._detail._lines
    win.correct_beat_point(row, "QRS_fin", pts["QRS_fin"], pts["QRS_fin"] + 0.004)
    r = win.project.results["ecg"]["filas"][row]
    assert r["QRS"]["valor"] == pytest.approx(qrs0 + 4.0, abs=0.3)
    assert r["estado_revision"] in (RV.CORREGIDO, RV.PENDIENTE)
    assert np.array_equal(rec.channel(ecg_id).data, original)
    win.undo()
    m = [m for m in win.project.markers if m.kind == "QRS_fin" and m.origin == "corregido"]
    assert not m


def test_exportar_tipo_labchart_por_region_y_canales(win, measured, tmp_path, app):
    rec, resp_id, ecg_id = measured
    win.view.set_x_range(1.4, 1.6)
    win.new_region("analisis")
    reg = win.project.regions[-1]
    out = win.export_labchart_text(str(tmp_path / "lc.txt"), keys=[f"orig:{resp_id}", f"orig:{ecg_id}"],
                                   interval="region", comments=True)
    back = I.import_file(out)[0]
    assert [c.name for c in back.channels] == ["Respuesta", "ECG"]
    i0, i1 = rec.index_of_time(reg.t_start), rec.index_of_time(reg.t_end) + 1
    assert back.n_samples == i1 - i0 and back.t0 == pytest.approx(rec.t0 + i0 / rec.fs)
    assert np.allclose(back.channels[0].data, rec.channel(resp_id).data[i0:i1], rtol=1e-9, atol=1e-12)
    # solo los comentarios del intervalo (el evento de 1,5 s)
    com = back.source.metadata.get("comentarios", [])
    assert len(com) == 1 and abs(float(com[0][0]) - 1.5) < 0.01
    from efanalyzer.gui.export_dialog import LabChartExportDialog
    d = LabChartExportDialog(win)
    keys, interval, comments = d.options()
    assert set(keys) == set(win.visible_keys()) and interval == "completo" and comments
    d.close()


def test_comparar_condiciones(win, measured, app):
    res = win.project.results["evocados"]
    for i, lab in enumerate(("10 V", "20 V", "20 V")):
        res["filas"][i]["etiqueta_evento"] = lab
    head, rows = win.condition_table()
    pp = [r for r in rows if r[1] == "Amplitud pico a pico"]
    assert {r[0] for r in pp} == {"10 V", "20 V"}
    r20 = next(r for r in pp if r[0] == "20 V")
    assert r20[head.index("filas incluidas")] == 2
    vals = [res["filas"][i]["pico_a_pico"]["valor"] for i in (1, 2)]
    assert r20[head.index("media")] == pytest.approx(np.mean(vals))
    dlg = win.compare_conditions()
    assert dlg is not None and dlg.isVisible()
    dlg.close()


def test_arrastrar_una_linea_de_la_vista_detallada(win, measured, app):
    win.tbl_ev.selectRow(0)
    win.open_event_detail()
    d = win._detail
    ln = d._lines["pico_positivo"]
    ln.setValue(ln.value() + 0.5)
    ln.sigPositionChangeFinished.emit(ln)  # como al soltar el ratón
    for _ in range(5):
        app.processEvents()
    r0 = win.project.results["evocados"]["filas"][0]
    assert r0["pico_positivo"]["estado"] == "corregida_manual"
    assert d.row == 0 and "pico_positivo" in d._lines and d._lines["pico_positivo"] is not ln


def test_anotaciones_siguen_a_la_remedicion(win, measured, app):
    win.tbl_ev.selectRow(0)
    before = [p for p in win.view._overlay[1] if p["capa"] == "duracion" and p.get("flechas")][0]["x"]
    win.evoked.dmethod.setCurrentIndex(win.evoked.dmethod.findData("ventana"))  # otro criterio de duración
    win.evoked.measure(use_corrections=False)
    after = [p for p in win.view._overlay[1] if p["capa"] == "duracion" and p.get("flechas")][0]["x"]
    assert after != before
