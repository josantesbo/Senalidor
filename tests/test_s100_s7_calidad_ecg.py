"""S100 (S7–S9, puertas G3 y G5): calidad del ECG, confianza por latido y control V-SQA dentro del programa.

Una señal buena se mide igual que en P02-R1; una señal con un tramo perdido no entrega RR de ese tramo (NO
EVALUABLE, excluidos de resúmenes y HRV con su motivo); ruido puro no produce ningún RR «automático». Solo datos
SINTÉTICOS (synthetic/difficult_ecg.py).
"""
import numpy as np
import pytest

from efanalyzer.synthetic import difficult_ecg as D
from efanalyzer.synthetic.generators import write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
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


def _load(win, tmp_path, cond, species="rata", seed=7):
    from efanalyzer.io import importers as I
    rec = D.generate(cond, species, seed, duration=12.0)
    x = np.nan_to_num(rec["x"], nan=0.0) if cond != "parcialmente_perdida" else rec["x"]
    p = tmp_path / f"SINTETICO_{cond}.txt"
    write_labchart_txt(str(p), rec["t"], {"ECG": x}, {"ECG": "mV"}, rec["fs"])
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = species
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData(species))
    win.ecg.detect()
    win.ecg.compute(silent=True)
    return recs[0].id, rec


def _res(win):
    return win.active_result("ecg")


def test_senal_limpia_buena_y_sin_cambios(win, tmp_path):
    _load(win, tmp_path, "limpio")
    res = _res(win)
    q = res["calidad_ecg"]
    assert q["calidad"] in ("Buena", "Aceptable") and q["porcentaje_utilizable"] >= 95
    g = res["control_calidad_ecg"]
    assert g["n_valores_retenidos"] == 0 and g["n_latidos_excluidos_por_calidad"] == 0
    rows = res["filas"]
    assert all("confianza_latido" in r and r["calidad_tramo"] for r in rows)
    # con el control desactivado, los mismos valores y estados de RR
    before = [(r["RR"]["valor"], r["RR"]["estado"]) for r in rows]
    win.set_quality_control(False)
    win.ecg.compute(silent=True)
    after = [(r["RR"]["valor"], r["RR"]["estado"]) for r in _res(win)["filas"]]
    assert before == after
    win.set_quality_control(True)


def test_tramo_perdido_no_entrega_rr(win, tmp_path):
    rid, rec = _load(win, tmp_path, "perdida_senal")
    res = _res(win)
    rows = res["filas"]
    assert res["control_calidad_ecg"]["n_valores_retenidos"] > 0
    lost = rec["verdad"]["sin_senal"]
    fs = rec["fs"]
    n_checked = 0
    for r in rows:
        t = r["t_R"]["valor"]
        i = int(round(t * fs))
        if 0 <= i < lost.size and lost[max(i - 20, 0):i + 20].all():
            n_checked += 1
            assert r["RR"]["valor"] is None and r["RR"]["estado"] == "no_evaluable"
            assert str(r.get("excluido", "")).startswith("control de calidad")
    # el resumen y la HRV no usan los latidos retenidos
    included = [r for r in rows if not r.get("excluido") and r["RR"]["valor"] is not None]
    assert res["resumen"]["rr_media_ms"] == pytest.approx(np.mean([r["RR"]["valor"] for r in included]))
    txt = win.sum_ecg.plain_text() if hasattr(win.sum_ecg, "plain_text") else win.sum_ecg.text()
    assert "CALIDAD:" in txt


def test_ruido_puro_no_da_rr_automatico(win, tmp_path):
    _load(win, tmp_path, "ruido_blanco_extremo")
    res = _res(win)
    assert res["calidad_ecg"]["calidad"] == "No evaluable"
    rows = res["filas"]
    assert not any(r["RR"]["estado"] == "automatica" and r["RR"]["valor"] is not None and not r.get("excluido")
                   for r in rows), "ningún RR de ruido puede entregarse como automático"
    assert any("CALIDAD: NO EVALUABLE" in a for a in res.get("advertencias") or [])


def test_tablas_y_libro_de_calidad(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    rid, _ = _load(win, tmp_path, "perdida_senal")
    tables = win.measurement_tables()
    assert tables["calidad_ecg"][0]["registro_id"] == rid
    assert tables["calidad_ecg"][0]["calidad"] in ("Deficiente", "No evaluable", "Aceptable")
    assert len(tables["calidad_ecg_ventanas"]) >= 2
    out = run_export(win, ExportSelection(mode="actual"), ["xlsx"], str(tmp_path / "x"))
    import openpyxl
    wb = openpyxl.load_workbook(out["archivos"][0])
    vals = [c.value for row in wb["CALIDAD_SEÑAL"].iter_rows() for c in row if c.value]
    assert any(v in ("Deficiente", "No evaluable", "Aceptable") for v in vals)


def test_informe_de_calidad_puro():
    from efanalyzer.analysis import ecg as G
    from efanalyzer.analysis import ecg_quality as Q
    rec = D.generate("limpio", "humano", 11, duration=30.0)
    det = G.detect_r_peaks(rec["x"], rec["fs"], 0.0, G.ECGConfig.from_preset("humano"))
    rep = Q.assess(rec["x"], rec["fs"], 0.0, "humano", det["indices"])
    assert rep["calidad"] == "Buena" and rep["texto"].startswith("CALIDAD: BUENA")
    assert all(b["confianza_clase"] in ("alta", "moderada") for b in rep["latidos"])
    assert rep["config"]["ne_kurtosis"] == 4.5  # umbrales congelados (S100_PLAN y S7_calidad)
    rec2 = D.generate("perdida_senal", "humano", 11, duration=30.0)
    det2 = G.detect_r_peaks(rec2["x"], rec2["fs"], 0.0, G.ECGConfig.from_preset("humano"))
    rep2 = Q.assess(rec2["x"], rec2["fs"], 0.0, "humano", det2["indices"])
    # cada tramo perdido (3,6 s) ocupa menos de la mitad de una ventana de 10 s: ventana Deficiente, no No evaluable
    assert any(w["calidad"] in ("Deficiente", "No evaluable") for w in rep2["ventanas"])
    assert "plan" in rep2["explicacion"] or "pérdida" in rep2["explicacion"]
    assert any(b["sin_senal_alrededor"] for b in rep2["latidos"]) or rep2["n_R"] < len(det["indices"])
