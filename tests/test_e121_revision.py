"""1.2.1: defectos de 1.2.0 encontrados en la revisión de código y al hacer las capturas de la guía completa.
Cada prueba falla con 1.2.0. Datos SINTÉTICOS o inventados."""
import os
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

from efanalyzer.analysis import stats as ST  # noqa: E402

FLAT = {"A": [1, 1, 1], "B": [2, 2, 2], "C": [3, 3, 3]}


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    seen = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            lambda *a, **k: (seen.append(a[2] if len(a) > 2 else ""),
                                             QtWidgets.QMessageBox.StandardButton.Ok)[1])
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.resize(1366, 740)
    w.show()
    app.processEvents()
    w._seen = seen
    yield w
    w.project.dirty = False
    w.close()


# ---------------------------------------------------------------- 1. grupos sin variación
@pytest.mark.parametrize("test", ["anova1", "anova_welch"])
def test_sin_variacion_da_un_aviso_claro(test):
    with pytest.raises(ValueError, match="variación"):
        ST.analyze_columns(FLAT, test)


def test_sin_variacion_la_automatica_elige_no_parametrica():
    assert ST.recommend(FLAT, False)[0] == "kruskal"
    r = ST.analyze_columns(FLAT, "kruskal")
    assert r.p is not None


def test_sin_variacion_dos_vias_y_pareado():
    rows = [(a, b, 1.0 + i + 2 * j) for i, a in enumerate("xy") for j, b in enumerate("uv") for _ in range(3)]
    with pytest.raises(ValueError, match="variación"):
        ST.anova_twoway(rows)
    with pytest.raises(ValueError, match="idénticas"):
        ST.analyze_columns({"T1": [1, 2, 3], "T2": [2, 3, 4], "T3": [3, 4, 5]}, "anova_mr")


def test_sin_variacion_en_la_pagina_no_rompe(win):
    win.set_workspace("estadistica")
    sp = win.stats_page
    sp.set_columns({k: [str(v) for v in vs] for k, vs in FLAT.items()})
    sp.test.setCurrentIndex(sp.test.findData("anova1"))
    assert sp.analyze() is None and any("variación" in s for s in win._seen)
    sp.test.setCurrentIndex(sp.test.findData("auto"))
    assert sp.analyze().prueba == "kruskal"


# ---------------------------------------------------------------- 2. datos cambiados tras analizar
def test_cambiar_datos_anula_el_analisis(win, app):
    win.set_workspace("estadistica")
    sp = win.stats_page
    sp.set_columns({"Basal": ["1", "2", "3", "4"], "Post": ["2", "3.5", "5", "6.2"]})
    sp.design.setCurrentIndex(sp.design.findData("pareado"))
    assert sp.analyze() is not None
    errors = []
    old = sys.excepthook
    sys.excepthook = lambda *a: errors.append(a)
    try:
        sp.set_columns({"X": ["1", "2"], "Y": ["3", "4"]})
        sp.g_y.setText("nuevo")  # antes: KeyError 'Basal' al redibujar
        app.processEvents()
    finally:
        sys.excepthook = old
    assert not errors
    assert sp.result is None and sp.chart_args()[0] == []
    assert "Analizar" in sp.report.toPlainText()
    assert "resultado" not in win.project.results["estadistica"]


# ---------------------------------------------------------------- 3. pareado con un animal ausente
class _Rec:
    def __init__(self, i, name, animal, level):
        self.id, self.name, self.experiment = i, name, {"animal_id": animal, "condicion": level}


class _P:
    def __init__(self, recs, results):
        self.recordings, self.results = recs, results

    def recording(self, rid):
        return next(r for r in self.recordings if r.id == rid)


def test_traer_pareado_alinea_por_animal():
    from efanalyzer.analysis import stats_data as SD
    spec = [("R1", "sem1", 10.0), ("R2", "sem1", 20.0), ("R3", "sem1", 30.0), ("R2", "sem4", 21.0), ("R3", "sem4", 31.5)]
    recs = [_Rec(f"r{i}", f"reg{i}", a, lv) for i, (a, lv, _) in enumerate(spec)]
    res = {f"k{i}": {"recording_id": f"r{i}", "senal": "ECG", "filas": [{"QT": {"valor": v, "unidad": "ms"}}]}
           for i, (_, _, v) in enumerate(spec)}
    r = SD.gather(_P(recs, {"ecg_por_registro": res}), "ecg", None, "QT", factor="condicion")
    assert r["filas_animales"] == ["R1", "R2", "R3"]
    assert r["columnas"]["sem1"] == [10.0, 20.0, 30.0] and r["columnas"]["sem4"] == [None, 21.0, 31.5]
    t = ST.analyze_columns(r["columnas"], "t_pareada")
    assert t.descriptivos["sem1"]["n"] == 2 and t.extra["diferencia"] == pytest.approx(1.25)
    assert any("R1" in a for a in r["avisos"])


# ---------------------------------------------------------------- 4. comparación con un solo sujeto
def test_comparacion_un_solo_par_sin_nan(win, app):
    from efanalyzer.analysis import agreement as AG
    s = AG.agreement([{"registro": "a", "registro_id": "r1", "sujeto": "S1", "especie": "rata", "parametro": "RR",
                       "unidad": "ms", "manual": 10.0, "programa": 11.0}])[0]
    assert s["de"] is None and s["loa_inferior"] is None and s["loa_superior"] is None
    win.set_workspace("comparacion")
    cp = win.comparison
    cp.stats = [dict(s)]
    cp.res.setRowCount(0)
    cp._plot(0)  # antes: NaN en una línea → error de pyqtgraph al dibujar
    app.processEvents()
    assert cp.plot.backgroundBrush().color().name() != "#000000"


# ---------------------------------------------------------------- 5. barra de contexto de presión
def test_barra_de_presion_tras_analizar(win, app):
    from efanalyzer.gui.context_bar import pressure_items
    from efanalyzer.io import importers as I
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    win.add_recordings(I.import_file(os.path.join(root, "datos_sinteticos", "SINTETICO_presion_rata.txt")))
    win.set_workspace("presion")
    win.pressure.suggest()
    win.pressure.analyze(species="rata")
    app.processEvents()
    items = dict((k, v) for k, v, _ in pressure_items(win, win.current_recording()))
    assert items["Presión"] == "calculada", items
    # lo que se ve: la barra se repinta al terminar el análisis (antes seguía en «sin calcular en este registro»)
    shown = [ln for ln in win.context_bar.toolTip().splitlines() if ln.startswith("Presión:")]
    assert shown == ["Presión: calculada"], shown


# ---------------------------------------------------------------- 6 y 7. marcadores manuales
def _human(win, tmp_path, analyze=True):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=40.0, hr_bpm=70, rr_jitter_ms=25, species="humano", noise_sd=0.01,
                            seed=7)
    f = str(tmp_path / "SINTETICO_ECG_HUMANO.txt")
    write_labchart_txt(f, np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(f)[0]
    rec.experiment.update(especie="humano")
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    if analyze:
        win.auto_analyze(show=False, ask_species=False)
    return rec


def _res(win):
    return next(iter(win.project.results["ecg_por_registro"].values()))


def test_nuevo_manual_manda_sobre_uno_corregido_mas_cercano(win, tmp_path, app):
    rec = _human(win, tmp_path)
    rows = _res(win)["filas"]
    i = next(k for k, r in enumerate(rows) if (r.get("QRS") or {}).get("valor") is not None)
    rs = sorted((m for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id), key=lambda m: m.time)
    fin = next(m for m in win.project.markers if m.kind == "QRS_fin" and rs[i].time < m.time < rs[i + 1].time)
    win._on_marker_moved(fin.id, fin.time + 0.002)  # pasa a «corregido» (manual)
    app.processEvents()
    before = _res(win)["filas"][i]["QRS"]["valor"]
    win.set_marker_kind("QRS_fin", activate=True)
    win._on_plot_clicked(fin.time + 0.015, win.view.traces[0].key)
    app.processEvents()
    assert _res(win)["filas"][i]["QRS"]["valor"] == pytest.approx(before + 15.0, abs=1.5)


def test_primer_r_a_mano_sin_aviso_de_que_faltan_r(win, tmp_path, app):
    rec = _human(win, tmp_path, analyze=False)
    win.project.markers = [m for m in win.project.markers if m.recording_id != rec.id]
    win._seen.clear()
    win.set_marker_kind("R", activate=True)
    win._on_plot_clicked(rec.t0 + 1.0, win.view.traces[0].key)
    app.processEvents()
    assert not win._seen


# ---------------------------------------------------------------- 8. Welch frente al control
def test_welch_frente_al_control(win):
    win.set_workspace("estadistica")
    sp = win.stats_page
    sp.set_columns({"Control": ["10", "10.2", "9.9", "10.1", "10"], "B": ["12", "15", "9", "18", "11"],
                    "C": ["20", "28", "14", "25", "31"]})
    sp.test.setCurrentIndex(sp.test.findData("anova_welch"))
    sp.compare.setCurrentIndex(sp.compare.findData("control"))
    sp.control.setCurrentText("Control")
    r = sp.analyze()
    assert {c.a for c in r.comparaciones} | {c.b for c in r.comparaciones} >= {"Control"}
    assert all("Control" in (c.a, c.b) for c in r.comparaciones) and len(r.comparaciones) == 2


# ---------------------------------------------------------------- 9. QTc de resultados antiguos
def test_qtc_antiguo_se_conserva(win, tmp_path, app):
    _human(win, tmp_path)
    res = _res(win)
    used = res["resumen"]["QTc_formula"]
    res["resumen"].pop("QTc_formula")
    res["hrv"]["politica"].pop("thresholds_ms", None)
    other = next(k for k in ("Bazett", "Fridericia", "Framingham") if k != used)
    win.ecg.qtc.setCurrentIndex(win.ecg.qtc.findData(other))
    assert win.ecg.stored_target(res)["qtc"] == used


# ---------------------------------------------------------------- 10. archivo abierto al exportar
def test_exportar_sobre_archivo_bloqueado_avisa(win, tmp_path, monkeypatch):
    win.set_workspace("estadistica")
    sp = win.stats_page
    sp.set_columns({"A": ["1", "2", "3"], "B": ["4", "5", "7"]})
    sp.analyze()
    import openpyxl

    def boom(*a, **k):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(openpyxl.Workbook, "save", boom)
    win._seen.clear()
    assert sp.export_excel(str(tmp_path / "e.xlsx")) is None
    assert any("ciérrelo" in s for s in win._seen)


# ---------------------------------------------------------------- 11. título del PDF de otra guía
def test_titulo_del_pdf_de_la_guia_completa(tmp_path):
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    out = str(tmp_path / "g.pdf")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([sys.executable, "-I", os.path.join(root, "tools", "guia_a_pdf.py"), out,
                    os.path.join(root, "docs", "guias", "GUIA_COMPLETA.md")], check=True, env=env, capture_output=True)
    raw = open(out, "rb").read()
    assert "Guía completa".encode("utf-16-be") in raw or b"Gu\\355a completa" in raw or "Guía completa".encode() in raw
