"""Rutas de la GUI que pasan por diálogos (aceptación simulada), sin pantalla."""
import os

import numpy as np
import openpyxl
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtWidgets  # noqa: E402

from efanalyzer.dsp.transforms import OPERATIONS  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


@pytest.fixture
def data_file(tmp_path):
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=2.0, event_times=(0.5, 1.5), amps_pos=(1, 1), amps_neg=(-1, -1),
                                   noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=2.0, hr_bpm=300.0)
    p = tmp_path / "SINTETICO_dlg.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    return str(p)


def test_importar_mediante_dialogo(win, data_file, monkeypatch):
    from efanalyzer.gui import import_dialog
    monkeypatch.setattr(import_dialog.ImportDialog, "exec", lambda self: (self._accept(), self.result())[1])
    win.import_file(data_file)
    rec = win.current_recording()
    assert rec is not None and [c.name for c in rec.channels] == ["Estimulo", "Respuesta", "ECG"]
    assert rec.source.synthetic and win.stack.currentIndex() == 1


@pytest.mark.parametrize("kind", sorted(OPERATIONS))
def test_cada_operacion_desde_el_menu(win, data_file, monkeypatch, kind):
    from efanalyzer.gui import widgets
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    if kind == "basal":
        win.view.set_x_range(0.0, 0.4)
        win.new_region("basal")
    # seleccionar el canal en el árbol y aceptar el diálogo con valores por defecto
    item = win.tree.topLevelItem(0).child(0).child(1)
    assert item.data(0, 256) == f"orig:{rec.channels[1].id}"
    win.tree.setCurrentItem(item)
    monkeypatch.setattr(widgets.OperationDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    n0 = len(win.project.derived)
    win.apply_operation(kind)
    assert len(win.project.derived) == n0 + 1
    d = win.project.derived[-1]
    assert d.operations[-1].kind == kind
    y, unit = win.cache.get(win.project, d)
    assert y.shape == rec.channels[1].data.shape and np.isfinite(y).all()
    if kind == "basal":
        p = d.operations[-1].params
        r = win.project.regions[-1]
        assert p["t_start"] == pytest.approx(r.t_start) and p["t_end"] == pytest.approx(r.t_end)


def test_exportar_mediciones_y_canales_con_selector(win, data_file, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    win.ecg.sig.setCurrentIndex(win.ecg.sig.findData(f"orig:{rec.channels[2].id}"))
    win.ecg.detect()
    out = tmp_path / "med.xlsx"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    win.export_measurements()
    wb = openpyxl.load_workbook(out)
    assert {"Resumen del proyecto", "evocados", "ecg", "Estadísticas", "Procedencia"} <= set(wb.sheetnames)
    proc = {r[0]: r[1] for r in wb["Resumen del proyecto"].iter_rows(values_only=True)}
    assert proc["sintetico"] == "SÍ" and "sintéticas" in proc["aviso"]
    csv = tmp_path / "canales.csv"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(csv), ""))
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: QtWidgets.QMessageBox.StandardButton.No)  # registro completo
    win.export_channels()
    txt = open(csv, encoding="utf-8-sig").read().splitlines()
    data_rows = [ln for ln in txt if not ln.startswith("#")]
    assert len(data_rows) == 1 + rec.n_samples
    mk = tmp_path / "marcadores.csv"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(mk), ""))
    win.export_markers()
    assert "pico_positivo" in open(mk, encoding="utf-8-sig").read()
    png = tmp_path / "fig.png"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(png), ""))
    win.export_png()
    assert png.stat().st_size > 1000


def test_guardar_como_y_proyecto_corrupto(win, data_file, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    dest = tmp_path / "nuevo.efproj"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(dest), ""))
    assert win.save_project(as_new=True) and dest.exists() and not win.project.dirty
    bad = tmp_path / "malo.efproj"
    bad.write_bytes(b"no es un zip")
    shown = {}
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical", lambda *a, **k: shown.setdefault("msg", a[2]))
    win.open_project(str(bad))
    assert "No se pudo abrir" in shown["msg"]
    assert win.project.path == str(dest)  # el proyecto abierto no cambió


def test_cambio_de_registro_y_visibilidad(win, data_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    win.add_recordings(I.import_file(data_file))
    r1, r2 = win.project.recordings
    win.rec_combo.setCurrentIndex(win.rec_combo.findData(r1.id))
    assert win.rec_id == r1.id
    item = win.tree.topLevelItem(0).child(0).child(0)
    from PySide6 import QtCore
    item.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
    assert len(win.view.plots) == 2 and f"orig:{r1.channels[0].id}" in win.hidden


def test_guia_en_la_aplicacion(win):
    win.show_guide()
    tb = win._guide.findChild(QtWidgets.QTextBrowser)
    assert "Manual de usuario de Señalidor" in tb.toPlainText() and "Importar un registro" in tb.toPlainText()
    # las capturas se muestran reducidas a 900 px como máximo
    doc = tb.document()
    anchos = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            f = it.fragment().charFormat()
            if f.isImageFormat():
                anchos.append(f.toImageFormat().width())
            it += 1
        block = block.next()
    man = open(os.path.join(ROOT, "docs", "MANUAL_DE_USUARIO.md"), encoding="utf-8").read()
    n_img = man.count("](img/") + man.count("](guias/img/")  # 1.2.0: la sección 11 bis usa las capturas de la guía
    assert len(anchos) == n_img >= 16 and all(w <= 900 for w in anchos) and anchos.count(900) >= 10  # 0 = natural
    win._guide.close()


def test_informe_html(win, tmp_path):
    win.open_project(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_demo.efproj"))
    out = win.export_report(str(tmp_path / "inf.html"))
    txt = open(out, encoding="utf-8").read()
    assert "data:image/png;base64," in txt and "SHA-256" in txt
    assert "pendiente_revision" in txt and "señales sintéticas" in txt
    assert "Evocados" in txt and "ECG" in txt and "Respuesta filtrada" in txt


def test_metadatos_y_resumen_por_grupo(win, data_file, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.io import project_io as P
    for animal in ("A1", "A1", "A2"):
        win.add_recordings(I.import_file(data_file))
        win.edit_experiment(win.rec_id, {"animal_id": animal, "grupo": "SD", "especie": "rata"})
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    assert len(win.run_on_all_recordings("evocados")) == 3
    rows, warns = win.group_summary_rows()
    pp = next(r for r in rows if r["medida"] == "pico_a_pico")
    assert pp["n_animales"] == 2 and pp["n_registros"] == 3 and pp["media"]["valor"] == pytest.approx(2.0, abs=0.05)
    out = tmp_path / "m.xlsx"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    win.export_measurements()
    wb = openpyxl.load_workbook(out)
    assert "resumen_por_grupo" in wb.sheetnames
    proc = {r[0]: r[1] for r in wb["Resumen del proyecto"].iter_rows(values_only=True)}
    assert "rata" in proc["metadatos_experimentales"] and "n = animales" in proc["resumen_por_grupo"]
    path = P.save_project(win.project, str(tmp_path / "meta.efproj"))
    q = P.load_project(path)
    assert q.recordings[0].experiment["animal_id"] == "A1"
    assert q.recordings[0].experiment["tipo_respuesta"] == "no_determinada"


def test_ecg_qtc_y_promedio_de_latidos(win, data_file, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.gui import tools
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[2].id}"))
    g.qtc.setCurrentIndex(g.qtc.findData("Mitchell"))
    g.detect()
    g.qrs()
    g.twave()
    filas = win.project.results["ecg"]["filas"]
    con = [f for f in filas if f.get("QTc", {}).get("valor") is not None]
    assert con and "Mitchell" in con[0]["QTc"]["nota"] and con[0]["QTc"]["estado"] == "pendiente_revision"
    f = con[0]
    assert f["QTc"]["valor"] == pytest.approx(f["QT"]["valor"] / np.sqrt(f["RR"]["valor"] / 100.0))
    monkeypatch.setattr(tools.BeatAverageDialog, "exec", lambda self: 0)
    q = g.beat_average()
    assert q["n"] >= 5 and q["r_mediana"] > 0.9
    assert win.project.results["ecg_promedio"]["n_promediados"] == q["n"]


def test_recalculo_automatico_al_corregir(win, data_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    fila = win.project.results["evocados"]["filas"][0]
    assert fila["relacion_senal_ruido"]["valor"] > 50
    mk = next(m for m in win.project.markers if m.kind == "fin_respuesta" and m.group == fila["evento_id"])
    win._on_marker_moved(mk.id, mk.time + 0.002)  # sin pulsar «Recalcular»
    nueva = win.project.results["evocados"]["filas"][0]
    assert nueva["fin_respuesta"]["estado"] == "corregida_manual"
    assert nueva["duracion_respuesta"]["valor"] == pytest.approx(fila["duracion_respuesta"]["valor"] + 2.0, abs=0.3)
    win.undo()  # un solo paso deshace el movimiento (el recálculo no añade pasos)
    assert next(m for m in win.project.markers if m.id == mk.id).origin == "automatico"


def test_exportar_texto_labchart_ida_y_vuelta_y_pdf(win, data_file, tmp_path):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    d = win.create_derived(f"orig:{rec.channels[1].id}", "derivada", {"method": "minimos_cuadrados", "window": 3,
                                                                      "smooth_ms": 0.0})
    out = win.export_labchart_text(str(tmp_path / "lc.txt"))
    raw = I.read_table(out)
    spec = I.suggest_spec(raw)
    assert spec["fs"] == pytest.approx(rec.fs) and spec["time_column"] == 0
    back = I.build_recordings(raw, spec)[0]
    assert back.t0 == pytest.approx(rec.t0) and back.n_samples == rec.n_samples
    y, _ = win.cache.get(win.project, d)
    # orden visible: Estímulo, Respuesta, Respuesta · derivada, ECG
    assert np.allclose(back.channels[1].data, rec.channels[1].data, rtol=1e-9)
    assert np.allclose(back.channels[2].data, y, rtol=1e-8)
    assert [c.unit for c in back.channels] == ["V", "mV", "mV/s", "mV"]
    assert back.channels[2].name == d.name
    pdf = win.export_report(str(tmp_path / "inf.pdf"))
    data = open(pdf, "rb").read()
    assert data[:5] == b"%PDF-" and len(data) > 20000


def test_limite_de_filas_excel(tmp_path):
    from efanalyzer.io import export as X
    with pytest.raises(ValueError, match="límite de Excel"):
        X.export_measurements(str(tmp_path / "x.xlsx"), {"t": [{"a": 1}] * X.EXCEL_MAX_ROWS}, {})


def test_comparar_segmentos_en_gui(win, data_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    win.view.set_x_range(0.0, 1.0)
    win.new_region("analisis")
    win.view.set_x_range(1.0, 2.0)
    win.new_region("analisis")
    a, b = [r.id for r in win.project.regions]
    rows = win.regions_panel.compare_segments(a, b)
    pp = next(r for r in rows if r["medida"] == "pico_a_pico")
    assert pp["n_eventos_A"] == 1 and pp["n_eventos_B"] == 1
    assert pp["diferencia_B_menos_A"] == pytest.approx(0.0, abs=0.05)


def test_deteccion_sobre_pendiente_sin_estimulo(win, data_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    ev = win.evoked
    # detectar sobre la propia respuesta (sin usar el canal de estímulo): pendiente > 500 mV/s
    # (máxima teórica de la fase positiva: 1 mV / 0,6 ms · e^(−1/2) ≈ 1011 mV/s)
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[1].id}"))
    ev.on_slope.setChecked(True)
    ev.thr.setValue(500.0)
    ev.dead.setValue(20.0)
    ev.detect()
    ts = sorted(m.time for m in win.markers_of_kind("evento"))
    # eventos sintéticos en 0,5 y 1,5 s; el pico positivo está a +4 ms y la subida empieza ~1 ms antes
    assert len(ts) == 2 and all(0.002 < t - e < 0.004 for t, e in zip(ts, (0.5, 1.5)))
    assert win.project.log[-1].details["sobre_pendiente"] is True


def test_exportar_formato_hoja_laboratorio(win, data_file, tmp_path):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    win.edit_experiment(rec.id, {"condicion": "20 V"})
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    mapping = {"amplitud": "pico_a_pico", "duración": "duracion_respuesta",
               "velocidad despolarizacion": "velocidad_despolarizacion",
               "vel repolarizacion": "velocidad_repolarizacion", "área bajo la curva": "area_absoluta"}
    out = win.export_lab_sheet(str(tmp_path / "hoja.xlsx"), mapping)
    ws = openpyxl.load_workbook(out)["mediciones"]
    assert ws["A2"].value == "registro" and ws["C2"].value == "amplitud" and ws["C3"].value == "1"
    filas = win.project.results["evocados"]["filas"]
    assert ws["B4"].value == "20 V"
    assert ws["C4"].value == pytest.approx(filas[0]["pico_a_pico"]["valor"])
    assert ws["F4"].value == pytest.approx(np.mean([f["pico_a_pico"]["valor"] for f in filas[:2]]))  # solo 2 eventos
    assert ws["E4"].value is None  # tercera réplica inexistente: vacía, no 0
    # duración convertida de ms a s
    assert ws["H4"].value == pytest.approx(filas[0]["duracion_respuesta"]["valor"] / 1000)
    corr = {r[0]: r[2] for r in openpyxl.load_workbook(out)["correspondencia"].iter_rows(values_only=True) if r[0]}
    assert corr["área bajo la curva"] == "area_absoluta"


def test_flujo_completo_con_canales_mapeados(win, data_file, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.io import project_io as P
    win.add_recordings(I.import_file(data_file))
    path = str(tmp_path / "grande.efproj")
    win.project.path = path
    assert win.save_project()
    monkeypatch.setenv("EF_MMAP_UMBRAL_MB", "0")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    win.open_project(path)
    rec = win.current_recording()
    assert all(isinstance(c.data, np.memmap) for c in rec.channels)
    d = win.create_derived(f"orig:{rec.channels[1].id}", "pasabanda", {"low_hz": 1.0, "high_hz": 1000.0, "order": 2})
    assert d is not None
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    assert win.project.results["evocados"]["filas"][0]["pico_a_pico"]["valor"] == pytest.approx(2.0, abs=0.05)
    win.ecg.sig.setCurrentIndex(win.ecg.sig.findData(f"orig:{rec.channels[2].id}"))
    win.ecg.detect()
    assert win.project.results["ecg"]["resumen"]["fc_media_lpm"] == pytest.approx(300, abs=3)
    assert win.save_project()  # guardar encima con canales mapeados
    removed, kept = win.clear_cache()
    assert kept >= 1  # los archivos en uso no se borran
    q = P.load_project(path, mmap_threshold=10 ** 15)
    assert len(q.derived) == 1 and q.results["evocados"]["filas"]


def test_etiquetas_de_evento_por_bloque_y_hoja(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import biphasic_train, write_labchart_txt
    fs = 4000.0
    ev_t = (0.5, 1.0, 1.5, 2.5, 3.0, 3.5)
    t, y, stim, _ = biphasic_train(fs=fs, duration=4.0, event_times=ev_t, amps_pos=(1, 1, 1, 2, 2, 2),
                                   amps_neg=(-1, -1, -1, -2, -2, -2), noise_sd=0.005)
    p = tmp_path / "SINTETICO_bloques.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    for (a, b), lab in (((0.2, 1.8), "20 V"), ((2.2, 3.8), "30 V")):
        win.view.set_x_range(a, b)
        win.new_region("analisis")
        win.project.regions[-1].t_start, win.project.regions[-1].t_end = a, b
        assert win.regions_panel.label_events_in_region(lab, win.project.regions[-1].id) == 3
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    filas = win.project.results["evocados"]["filas"]
    assert [f["etiqueta_evento"] for f in filas] == ["20 V"] * 3 + ["30 V"] * 3
    out = win.export_lab_sheet(str(tmp_path / "hoja.xlsx"), {
        "amplitud": "pico_a_pico", "duración": "duracion_respuesta",
        "velocidad despolarizacion": "velocidad_despolarizacion", "vel repolarizacion": "velocidad_repolarizacion",
        "área bajo la curva": "area_neta"})
    ws = openpyxl.load_workbook(out)["mediciones"]
    assert ws["B4"].value == "20 V" and ws["B5"].value == "30 V"
    assert ws["F4"].value == pytest.approx(2.0, abs=0.05) and ws["F5"].value == pytest.approx(4.0, abs=0.05)
    win.undo()  # deshace el paso «medir»
    win.undo()  # deshace el último etiquetado
    assert {m.label for m in win.markers_of_kind("evento") if m.time > 2.0} == {""}


def test_ecg_fiduciales_desde_el_promedio(win, data_file, monkeypatch):
    """N02: fijar fiduciales sobre el promedio y trasladarlos; respeta marcadores del usuario y se deshace en un paso."""
    from efanalyzer.io import importers as I
    from efanalyzer.gui import tools
    from efanalyzer.core.model import Marker, new_id
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    g = win.ecg
    ch = rec.channels[2].id
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{ch}"))
    g.ppol.setCurrentIndex(g.ppol.findData("positiva"))
    assert win.ecg.get_state()["ppol"] == "positiva"
    g.detect()
    rms = g._r_markers(ch)
    # un QRS_inicio manual en el segundo latido: debe respetarse
    manual_t = rms[1].time - 0.0065
    win.add_markers([Marker(new_id("mk"), rec.id, manual_t, "QRS_inicio", ch, "", "manual", rms[1].id)])
    monkeypatch.setattr(tools.BeatAverageDialog, "exec", lambda self: 0)
    g.beat_average()
    dlg = g._avg_dialog
    cb, sp = dlg.fid["QRS_inicio"]
    cb.setChecked(True)
    sp.setValue(-8.0)
    n_undo = len(win._undo)
    dlg._apply()
    assert len(win._undo) == n_undo + 1  # un solo paso de deshacer
    qon = [m for m in win.project.markers if m.kind == "QRS_inicio" and m.channel_id == ch]
    asis = [m for m in qon if m.origin == "asistido"]
    assert any(m.origin == "manual" and m.time == manual_t for m in qon)
    assert len(asis) == len(rms) - 1 - win.project.results["ecg_plantilla_fiduciales"]["resumen"]["QRS_inicio"]["sin_asignar"]
    # N06: la etiqueta dice si se ajustó al latido o se copió la posición de la plantilla
    assert all(m.label.startswith(("plantilla: ajustado", "plantilla: copiado")) and m.group for m in asis)
    res = win.project.results["ecg"]
    assert "QRS_inicio" in res["coherencia"] and not res["coherencia"]["QRS_inicio"]["bimodal"]
    assert "fiduciales_desde_promedio" in [e.action for e in win.project.log]
    win.undo()
    assert not [m for m in win.project.markers if m.kind == "QRS_inicio" and m.origin == "asistido"]


def test_espacios_de_trabajo_e_identidad(win, data_file):
    """N02: espacios de trabajo, iconos por tema y aviso de impacto de filtros."""
    from efanalyzer import APP_NAME, APP_SUBTITLE
    from efanalyzer.io import importers as I
    assert APP_NAME == "Señalidor"
    assert APP_SUBTITLE == "Analizador electrofisiológico desarrollado para el Laboratorio de Farmacia Clínica"
    from efanalyzer.gui import theme
    ic = theme.app_icon()
    assert not ic.isNull() and ic.pixmap(16, 16).width() == 16 and ic.pixmap(256, 256).width() == 256
    assert win.stack.currentIndex() == 0 and win.workspace == "inicio"
    win.add_recordings(I.import_file(data_file))
    assert win.stack.currentIndex() == 1 and win.workspace != "inicio"
    for key, tab in (("ecg", "ECG"), ("evocados", "Evocados"), ("procesamiento", "Procesamiento"),
                     ("informes", "Informes"), ("exploracion", "Marcadores")):
        win.set_workspace(key)
        assert win.ws_actions[key].isChecked()
        assert win.right_tabs.tabText(win.right_tabs.currentIndex()) == tab
    win.set_workspace("resultados")
    assert win.workspace == "resultados"
    win.set_workspace("inicio")
    assert win.stack.currentIndex() == 0
    win._set_workspace(True)  # compatibilidad: vuelve al último espacio con registro
    assert win.workspace == "resultados"
    rec = win.current_recording()
    # un pasa bajos de 20 Hz sobre respuestas rápidas cambia mucho el rango: se registra y se avisa
    d = win.create_derived(f"orig:{rec.channels[1].id}", "pasabanda", {"low_hz": 0.0, "high_hz": 20.0, "order": 4})
    imp = win.project.results["impacto_filtros"][d.id]
    assert imp["cambio_rango_pct"] < -10
    assert "⚠" in win.statusBar().currentMessage()
    win.processing_panel.refresh_channels()
    assert win.processing_panel.list.topLevelItemCount() >= 1
    assert "⚠" in win.processing_panel.list.topLevelItem(0).text(3)
    # cambiar de tema regenera iconos y leyendas sin errores
    win.set_dark_theme(True)
    win.set_dark_theme(False)
    dlg = win.about()
    assert "Señalidor" in dlg.windowTitle()


def test_rehacer_y_nomenclatura(win, data_file):
    """N02: rehacer tras deshacer; nomenclatura morfológica por defecto y del protocolo bajo elección."""
    from efanalyzer.io import importers as I
    from efanalyzer.analysis import nomenclature as N
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    n0 = len(win.project.derived)
    win.create_derived(f"orig:{rec.channels[1].id}", "invertir", {})
    assert len(win.project.derived) == n0 + 1
    win.undo()
    assert len(win.project.derived) == n0 and win.a_redo.isEnabled()
    win.redo()
    assert len(win.project.derived) == n0 + 1 and not win.a_redo.isEnabled()
    win.undo()
    win.create_derived(f"orig:{rec.channels[1].id}", "absoluto", {})  # acción nueva: ya no se puede rehacer
    assert not win.a_redo.isEnabled()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    m = win.tbl_ev.model_
    heads = [m.headerData(i, QtCore.Qt.Orientation.Horizontal) for i in range(m.columnCount())]
    assert N.mode() == "morfologica"
    assert any(h.startswith("Pendiente máx. de ascenso") for h in heads)
    assert not any("despolarización" in h for h in heads)
    win.set_nomenclature("protocolo")
    heads = [m.headerData(i, QtCore.Qt.Orientation.Horizontal) for i in range(m.columnCount())]
    assert any("despolarización (protocolo)" in h for h in heads)
    assert win.project.results["nomenclatura"] == "protocolo"
    win.set_nomenclature("morfologica")


def test_perfiles_y_control_de_calidad_en_gui(win, data_file, monkeypatch, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.analysis import profiles as PR
    from efanalyzer.gui import profiles_qc
    win.add_recordings(I.import_file(data_file))
    ecg = PR.builtin_profiles()[1]
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
    win.apply_profile(ecg)
    assert win.ecg.preset.currentData() == "rata" and win.workspace == "ecg"
    assert win.project.results["perfil_activo"]["nombre"] == ecg["nombre"]
    assert "aplicar_perfil" in [e.action for e in win.project.log]
    monkeypatch.setattr(profiles_qc.ProfilesDialog, "exec", lambda self: 0)
    monkeypatch.setenv("APPDATA", str(tmp_path / "ad"))
    win.show_profiles()
    assert win._profiles_dialog.list.count() >= 3
    monkeypatch.setattr(profiles_qc.QualityDialog, "exec", lambda self: 0)
    findings = win.show_quality()
    assert win.project.results["control_calidad"]["hallazgos"] == findings
    assert any(f["tipo"] == "ruido_alta_frecuencia" for f in findings)
    out = win._quality_dialog.export_csv(str(tmp_path / "qc.csv"))
    assert "criterio" in open(out, encoding="utf-8-sig").read()
    html_path = win.export_report(str(tmp_path / "inf.html"))
    txt = open(html_path, encoding="utf-8").read()
    assert "Métodos y referencias" in txt and ecg["nombre"] in txt and "no un certificado clínico" in txt


def test_autoprueba_del_flujo_completo(win, tmp_path):
    """N02: la autoprueba que se ejecuta dentro del programa empaquetado también pasa desde el código."""
    from efanalyzer.__main__ import self_test
    rep = self_test(win, str(tmp_path / "informe.json"))
    assert rep["ok"], rep["pasos"]
    assert [s["paso"] for s in rep["pasos"]][-1] == "reabrir_proyecto"
    assert "ecg_humano_n05" in [s["paso"] for s in rep["pasos"]]
    assert (tmp_path / "autoprueba.efproj").exists() and (tmp_path / "autoprueba.xlsx").exists()


def test_excluir_filas_de_los_resumenes(win, data_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    ev = win.evoked
    ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
    ev.thr.setValue(2.5)
    ev.detect()
    ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
    ev.measure(False)
    res = win.project.results["evocados"]
    assert res["resumen"]["pico_a_pico"]["n"] == 2
    win.exclude_rows("evocados", [1], "artefacto")
    res = win.project.results["evocados"]
    assert res["n_excluidos"] == 1 and res["resumen"]["pico_a_pico"]["n"] == 1
    assert res["filas"][1]["excluido"] == "artefacto" and len(res["filas"]) == 2  # la fila sigue
    m = win.tbl_ev.model_
    from PySide6 import QtCore as C
    ix = m.index(1, 0)
    assert m.data(ix, C.Qt.ItemDataRole.FontRole).strikeOut()
    win.include_rows("evocados", [1])
    assert win.project.results["evocados"]["resumen"]["pico_a_pico"]["n"] == 2
    acts = [e.action for e in win.project.log]
    assert "excluir_fila" in acts and "incluir_fila" in acts
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[2].id}"))
    g.detect()
    n = win.project.results["ecg"]["resumen"]["n_rr"]
    win.exclude_rows("ecg", [2, 3], "extrasístole")
    s = win.project.results["ecg"]["resumen"]
    assert s["n_excluidos"] == 2 and s["n_rr"] == n - 2


def test_autoguardado_y_recuperacion_en_gui(win, data_file, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.io import project_io as P
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    win.add_recordings(I.import_file(data_file))
    assert win.project.dirty
    path = win._autosave()
    assert path and os.path.exists(path) and P.list_recoveries()
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "g.efproj"), ""))
    assert win.save_project()
    assert P.list_recoveries() == []  # guardar elimina la copia
    rec = win.current_recording()
    win.create_derived(f"orig:{rec.channels[1].id}", "invertir", {})
    rp = win._autosave()
    assert win.open_recovery(rp)
    assert win.project.path == str(tmp_path / "g.efproj") and win.project.dirty
    assert any(d.operations[0].kind == "invertir" for d in win.project.derived)


def test_sin_fugas_de_widgets_al_redibujar():
    """N02: redibujar el visor, cambiar de espacio y de tema no acumula widgets (sesiones largas).

    En un proceso aparte (tests/fugas_widgets.py): en la batería, las ventanas de pruebas anteriores siguen vivas y
    forzar su destrucción a mitad de sesión no es seguro con pyqtgraph."""
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "fugas_widgets.py")],
                         capture_output=True, text=True, timeout=180)
    n0, n1 = map(int, out.stdout.split()[-2:])
    assert n1 == n0 and n0 > 500


def test_proyecto_vacio_tras_uno_con_regiones_e_importar(win, data_file):
    """N02: abrir un proyecto con regiones, pasar a uno vacío e importar no debe fallar al redibujar."""
    from efanalyzer.core.model import Project, Region, new_id
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(data_file))
    rec = win.current_recording()
    win.project.regions.append(Region(new_id("rg"), rec.id, 0.2, 0.4, "basal"))
    win.refresh_all()
    win._load(Project(name="vacío"))
    win.add_recordings(I.import_file(data_file))
    assert win.current_recording() is not None and len(win.view.plots) >= 1
