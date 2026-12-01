"""E101 · E3: informe integrado, latido y pulso representativos. Solo datos SINTÉTICOS."""
import base64
import copy
import hashlib
import json
import re

import numpy as np
import pytest

from efanalyzer.analysis import representative as RP
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


def _rows(ts, **kw):
    out = []
    for i, t in enumerate(ts):
        r = {"t_R": {"valor": float(t)}, "RR": {"valor": 180.0, "estado": "automatica"}}
        r.update(kw)
        out.append(r)
    return out


def _ecg(dur=12.0, noise=0.005):
    t, y, truth = synthetic_ecg(fs=1000.0, duration=dur, hr_bpm=330, species="rata", noise_sd=noise, seed=2)
    return y, truth["r_times_s"]


def test_morfologia_mediana_recupera_la_forma_y_lo_declara():
    y, rt = _ecg()
    limpio, _ = _ecg(noise=0.0)
    r = RP.median_beat(y, 1000.0, 0.0, _rows(rt), "rata")
    assert r["tipo"] == "morfologia_mediana" and r["n_usados"] >= 8
    assert "no un latido observado" in r["metodo"]
    c = int(round(rt[len(rt) // 2] * 1000))
    n = r["y"].size // 2
    ref = limpio[c - n:c + n + 1]
    assert np.corrcoef(r["y"], ref)[0, 1] > 0.99
    assert r["t_ms"][np.argmax(r["y"])] == pytest.approx(0.0, abs=1.0)


def test_excluidos_y_atipicos_no_entran():
    y, rt = _ecg()
    rows = _rows(rt)
    rows[3]["excluido"] = {"motivo": "x"}
    rows[4]["RR"] = {"valor": 300.0, "estado": "pendiente_revision"}
    rows[5]["calidad_tramo"] = "No evaluable"
    r = RP.median_beat(y, 1000.0, 0.0, rows, "rata")
    assert r["descartes"]["excluido"] == 1 and r["descartes"]["rr_atipico"] == 1
    assert r["descartes"]["tramo_no_evaluable"] == 1
    assert r["n_usados"] <= len(rt) - 3


def test_pocos_latidos_usa_uno_individual_identificado():
    y, rt = _ecg(dur=1.5)
    r = RP.median_beat(y, 1000.0, 0.0, _rows(rt[:6]), "rata")
    assert r["tipo"] == "latido_individual" and r["n_usados"] == 1 and r["latido_n"] >= 1
    assert "observado" in r["metodo"]


def test_ruido_puro_se_abstiene():
    x = np.random.default_rng(1).normal(0, 1, 12000)
    ts = np.arange(0.2, 11.8, 0.18)
    r = RP.median_beat(x, 1000.0, 0.0, _rows(ts), "rata")
    assert r["tipo"] in ("no_evaluable", "latido_individual")
    assert r["tipo"] != "morfologia_mediana"


def test_fiducial_incoherente_no_se_senala():
    y, rt = _ecg()
    fid = [("T_fin", t + 0.05) for t in rt]
    inc = [("P_inicio", t - (0.01 if i % 2 else 0.07)) for i, t in enumerate(rt)]
    r = RP.median_beat(y, 1000.0, 0.0, _rows(rt), "rata", fid + inc)
    assert r["fiduciales"]["T_fin"]["ms"] == pytest.approx(50.0, abs=0.5)
    assert "P_inicio" not in r["fiduciales"]


def _pulse_rows(feet, ibi=200.0, **kw):
    return [{"n_pulso": {"valor": i + 1}, "t_pie_s": {"valor": float(t)}, "IBI": {"valor": ibi},
             "calidad_pulso": "aceptable", **kw} for i, t in enumerate(feet)]


def test_pulso_mediano_conserva_valores_absolutos():
    fs = 1000.0
    t = np.arange(0, 12, 1 / fs)
    p = 90 + 15 * (1 + np.sin(2 * np.pi * 5 * t - np.pi / 2))
    feet = np.arange(0.2, 11.6, 0.2)
    r = RP.median_pulse(p, fs, 0.0, _pulse_rows(feet))
    assert r["tipo"] == "pulso_mediano"
    assert float(np.max(r["y"])) == pytest.approx(120.0, abs=0.2)
    assert float(np.min(r["y"])) == pytest.approx(90.0, abs=0.2)
    assert "no un pulso observado" in r["metodo"]


def test_pulsos_no_aceptables_se_abstienen():
    feet = np.arange(0.2, 5, 0.2)
    rows = _pulse_rows(feet)
    for r in rows:
        r["calidad_pulso"] = "no evaluable"
    assert RP.median_pulse(np.zeros(6000), 1000.0, 0.0, rows)["tipo"] == "no_evaluable"


def test_envolvente_conserva_un_pico_de_una_muestra():
    x = np.zeros(2_000_000)
    x[1_234_567] = 7.5
    x[777] = -3.25
    _, lo, hi = RP.minmax_envelope(x, 1200)
    assert float(np.nanmax(hi)) == 7.5 and float(np.nanmin(lo)) == -3.25


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setattr(MB, "question", staticmethod(lambda *a, **kw: MB.StandardButton.Yes))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _add(w, tmp_path, tag, seed):
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=12.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=seed)
    t = np.arange(e.size) / 1000.0
    p = 95 + 18 * (1 + np.sin(2 * np.pi * 5.5 * t - np.pi / 2))
    f = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(f), t, {"ECG": e, "Presion": p}, {"ECG": "mV", "Presion": "mmHg"}, 1000.0)
    rec = I.import_file(str(f))[0]
    rec.experiment.update(especie="rata", animal_id=f"RATA_{tag}", grupo="control")
    w.add_recordings([rec])
    w.rec_id = rec.id
    w.refresh_all(reset_view=True)
    w.auto_analyze(show=False, ask_species=False)
    w.pressure.analyze(key=f"orig:{rec.channels[1].id}", species="rata", ptype="arterial")
    return rec


def _sin_fecha(results):
    return hashlib.sha256(json.dumps(results, sort_keys=True, default=str).encode()).hexdigest()


def test_informe_solo_con_los_registros_elegidos(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a, b = _add(win, tmp_path, "AAA", 1), _add(win, tmp_path, "BBB", 2)
    doc, figs, man = IR.build(win.project, IR.IntegratedOptions(recording_ids=[a.id]))
    assert a.id in doc and b.id not in doc and "RATA_BBB" not in doc
    assert [x["registro_id"] for x in man["alcance"]["incluidos"]] == [a.id]
    assert "ECG completo" in doc and "Morfología mediana" in doc
    assert "presión completa" in doc and "Pulso mediano" in doc
    assert len(figs) == man["plan"]["figuras"]
    assert all(png.startswith(b"\x89PNG") for _, png in figs)


def test_todos_los_registros_y_sin_rutas(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a, b = _add(win, tmp_path, "AAA", 1), _add(win, tmp_path, "BBB", 2)
    p = str(tmp_path / "informe.html")
    man = IR.write(win.project, p, IR.IntegratedOptions())
    txt = open(p, encoding="utf-8").read()
    assert a.id in txt and b.id in txt and man["plan"]["registros"] == 2
    visible = re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "", txt)
    assert str(tmp_path) not in visible and "C:\\Users" not in visible and "/Users/" not in visible


def test_el_informe_no_cambia_el_proyecto(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    _add(win, tmp_path, "AAA", 1)
    antes = _sin_fecha(win.project.results)
    mk = [(m.id, m.time, m.origin) for m in win.project.markers]
    n_log = len(win.project.log)
    IR.build(win.project, IR.IntegratedOptions())
    assert _sin_fecha(win.project.results) == antes
    assert [(m.id, m.time, m.origin) for m in win.project.markers] == mk and len(win.project.log) == n_log


def test_valores_del_informe_coinciden_con_resultados(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    doc, _, _ = IR.build(win.project, IR.IntegratedOptions(recording_ids=[a.id]))
    r = next(v for v in win.project.results["ecg_por_registro"].values() if v["recording_id"] == a.id)
    assert f"{r['resumen']['rr_media_ms']:.2f}" in doc
    bp = next(v for v in win.project.results["presion_por_senal"].values() if v["recording_id"] == a.id)
    assert f"{bp['resumen']['PAS_media']:.2f}" in doc and f"{bp['resumen']['PAM_media']:.2f}" in doc


def test_seudonimizado_sin_identificadores_de_sujeto(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    _add(win, tmp_path, "AAA", 1)
    doc, _, _ = IR.build(win.project, IR.IntegratedOptions(anonymize=True))
    assert "RATA_AAA" not in doc and "SINTETICO_AAA" not in doc and "seudonimizado" in doc


def test_correccion_manual_aparece_en_trazabilidad(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    m = next(x for x in win.project.markers if x.recording_id == a.id and x.kind == "R")
    win._on_marker_moved(m.id, m.time + 0.002)
    doc, _, _ = IR.build(win.project, IR.IntegratedOptions())
    assert "marcador movido" in doc and m.id in doc


def test_dialogo_selecciona_y_exporta_lo_elegido(win, tmp_path):
    from efanalyzer.gui.integrated_dialog import IntegratedReportDialog
    a, b = _add(win, tmp_path, "AAA", 1), _add(win, tmp_path, "BBB", 2)
    win.rec_id = a.id
    d = IntegratedReportDialog(win)
    assert "2 registro(s)" in d.summary.text()
    d.select_current()
    assert d.options().recording_ids == [a.id] and "1 registro(s)" in d.summary.text()
    d.select_all(False)
    assert not d.b_export.isEnabled() and d.export(str(tmp_path / "nada.html")) is None
    d.select_all(True)
    d.tree.topLevelItem(1).child(1).setCheckState(0, __import__("PySide6").QtCore.Qt.CheckState.Unchecked)
    o = d.options()
    assert o.recording_ids == [a.id, b.id] and list(o.channels) == [b.id] and len(o.channels[b.id]) == 1
    p = d.export(str(tmp_path / "elegido.html"))
    txt = open(p, encoding="utf-8").read()
    assert a.id in txt and b.id in txt
    assert txt.count("Pulso mediano") >= 1
    assert win.project.log[-1].action == "exportar_informe_integrado"
    assert str(tmp_path) not in str(win.project.log[-1].details)
    assert "Registro 1" in d.preview()
    d.close()


@pytest.mark.parametrize("rw,rh", [(1366, 768), (1920, 1080), (2560, 1440)])
@pytest.mark.parametrize("escala", [1.0, 1.25, 1.5, 1.75, 2.0])
def test_dialogo_cabe_en_pantallas_y_escalas(win, tmp_path, rw, rh, escala):
    """Antes abría con 1080×720 fijo y no cabía, por ejemplo, en 1920×1080 al 150 %."""
    from efanalyzer.gui.integrated_dialog import IntegratedReportDialog
    _add(win, tmp_path, "AAA", 1)
    d = IntegratedReportDialog(win)
    d.show()
    aw, ah = int(rw / escala), int(rh / escala) - 80
    ms = d.minimumSizeHint()
    iw, ih = d.initial_size(aw, int(rh / escala) - 40)
    assert ms.width() <= aw and ms.height() <= ah
    assert iw <= aw and ih <= ah
    d.resize(max(iw, ms.width()), max(ih, ms.height()))
    __import__("PySide6").QtWidgets.QApplication.processEvents()
    for b in (d.b_preview, d.b_export):
        assert b.isVisible() and d.rect().contains(b.mapTo(d, b.rect().bottomRight()))
    d.close()


def test_vista_previa_es_hoja_blanca_con_tema_oscuro(win, tmp_path):
    """Defecto visto en captura real: con el tema oscuro, títulos y celdas salían oscuros sobre fondo oscuro."""
    from PySide6 import QtGui, QtWidgets
    from efanalyzer.gui.integrated_dialog import IntegratedReportDialog
    app = QtWidgets.QApplication.instance()
    previo = app.styleSheet()
    app.setStyleSheet("QWidget { background-color: #202020; color: #eeeeee; }")
    try:
        _add(win, tmp_path, "AAA", 1)
        d = IntegratedReportDialog(win)
        d.show()
        d.preview()
        app.processEvents()
        img = d.browser.viewport().grab().toImage()
        assert QtGui.QColor(img.pixel(img.width() - 3, img.height() - 3)).lightness() > 240
        assert d.browser.lineWrapColumnOrWidth() == 860
        d.close()
    finally:
        app.setStyleSheet(previo)


def test_logotipo_en_portada(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    _add(win, tmp_path, "AAA", 1)
    doc, figs, _ = IR.build(win.project, IR.IntegratedOptions())
    assert doc.count('width="96" height="96"') == 1 and "@@LOGO@@" not in doc
    assert len(figs) == doc.count("<figure>")
    p = str(tmp_path / "con_logo.pdf")
    IR.write(win.project, p, IR.IntegratedOptions())
    assert open(p, "rb").read(5) == b"%PDF-"


def test_periodo_limita_figuras_y_representativo_no_las_tablas(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    completo = IR.plan(win.project, IR.IntegratedOptions(recording_ids=[a.id]))
    o = IR.IntegratedOptions(recording_ids=[a.id], period=(3.0, 8.0))
    doc, _, man = IR.build(win.project, o)
    assert 0 < man["plan"]["observaciones"] < completo["observaciones"]
    assert "Periodo mostrado: 3.000 a 8.000 s" in doc and "registro completo" in doc
    r = next(v for v in win.project.results["ecg_por_registro"].values() if v["recording_id"] == a.id)
    assert f"{r['resumen']['rr_media_ms']:.2f}" in doc
    usados = int(re.search(r"Morfología mediana \((\d+) de (\d+) latidos", doc).group(2))
    assert usados == len(IR._rows_in(r["filas"], "ecg", (3.0, 8.0)))


def test_periodo_fuera_del_registro_no_inventa_contenido(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    o = IR.IntegratedOptions(recording_ids=[a.id], period=(500.0, 600.0))
    doc, figs, man = IR.build(win.project, o)
    assert not figs and man["plan"]["fuera_del_periodo"] == [a.name] and "no se incluye" in doc


def test_anexos_svg_png_xlsx_y_csv_coherentes(win, tmp_path):
    import csv as _csv
    import openpyxl
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    p = str(tmp_path / "estudio.html")
    man = IR.write(win.project, p, IR.IntegratedOptions(recording_ids=[a.id], annexes=True))
    d = tmp_path / man["anexos"]["carpeta"]
    assert len(list((d / "figuras").glob("*.svg"))) == man["figuras"] == len(list((d / "figuras").glob("*.png")))
    svg = next((d / "figuras").glob("*.svg")).read_text(encoding="utf-8")
    assert "<svg" in svg and str(tmp_path) not in svg
    wb = openpyxl.load_workbook(d / "resultados.xlsx")
    head = [c.value for c in wb["RESULTADOS"][1]]
    filas = [dict(zip(head, [c.value for c in row])) for row in wb["RESULTADOS"].iter_rows(min_row=2)]
    r = next(v for v in win.project.results["ecg_por_registro"].values() if v["recording_id"] == a.id)
    assert next(x for x in filas if x["variable"] == "RR medio")["media"] == pytest.approx(r["resumen"]["rr_media_ms"])
    bp = next(v for v in win.project.results["presion_por_senal"].values() if v["recording_id"] == a.id)
    assert next(x for x in filas if x["variable"] == "PAS")["media"] == pytest.approx(bp["resumen"]["PAS_media"])
    assert all(x["registro_id"] == a.id and x["sujeto"] == "RATA_AAA" for x in filas)
    with open(d / "resultados.csv", encoding="utf-8-sig", newline="") as fh:
        assert len(list(_csv.DictReader(fh))) == len(filas)
    # una segunda exportación no sobrescribe los anexos anteriores
    man2 = IR.write(win.project, p, IR.IntegratedOptions(recording_ids=[a.id], annexes=True))
    assert man2["anexos"]["carpeta"] != man["anexos"]["carpeta"]


def test_anexos_seudonimizados_y_sin_formulas(win, tmp_path):
    import openpyxl
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    a.experiment["grupo"] = "=1+1"
    p = str(tmp_path / "seudo.html")
    man = IR.write(win.project, p, IR.IntegratedOptions(recording_ids=[a.id], annexes=True, anonymize=True))
    d = tmp_path / man["anexos"]["carpeta"]
    txt = (d / "resultados.csv").read_text(encoding="utf-8-sig")
    assert "RATA_AAA" not in txt and "SINTETICO_AAA" not in txt and "Sujeto 1" in txt and "'=1+1" in txt
    ws = openpyxl.load_workbook(d / "resultados.xlsx")["RESULTADOS"]
    assert all(c.data_type != "f" for row in ws.iter_rows() for c in row)
    for f in (d / "figuras").glob("*.svg"):
        assert "RATA_AAA" not in f.read_text(encoding="utf-8")


def test_dialogo_periodo_invalido_no_exporta(win, tmp_path):
    from efanalyzer.gui.integrated_dialog import IntegratedReportDialog
    _add(win, tmp_path, "AAA", 1)
    d = IntegratedReportDialog(win)
    d.c_period.setChecked(True)
    d.p_start.setValue(9.0)
    d.p_end.setValue(2.0)
    assert not d.b_export.isEnabled() and d.export(str(tmp_path / "x.html")) is None
    d.p_end.setValue(11.0)
    assert d.b_export.isEnabled() and d.options().period == (9.0, 11.0)
    d.close()


def test_boton_en_el_espacio_de_exportacion(win):
    from PySide6 import QtWidgets
    textos = [b.text() for b in win.findChildren(QtWidgets.QPushButton)]
    assert any("Informe integrado" in t for t in textos)


def test_pdf_se_genera(win, tmp_path):
    from efanalyzer.gui import integrated_report as IR
    a = _add(win, tmp_path, "AAA", 1)
    p = str(tmp_path / "informe.pdf")
    IR.write(win.project, p, IR.IntegratedOptions(recording_ids=[a.id]))
    with open(p, "rb") as fh:
        data = fh.read()
    assert data.startswith(b"%PDF") and len(data) > 20000 and data.count(b"/Subtype /Image") + data.count(
        b"/Subtype/Image") >= 3
