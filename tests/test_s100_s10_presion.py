"""S100 (S10, puerta G6): presión arterial continua para humano, rata y ratón. Datos SINTÉTICOS con verdad conocida.

Criterios prerregistrados (S100_PLAN.md, V-PA) comprobados aquí en una semilla por especie; la evaluación completa
está en S100/S10_presion/evaluar_presion.py.
"""
import numpy as np
import pytest

from efanalyzer.analysis import bp as BP
from efanalyzer.analysis.ecg_quality import match_beats
from efanalyzer.synthetic import bp_signals as B
from efanalyzer.synthetic.generators import write_labchart_txt

TOL = {"humano": 0.040, "rata": 0.015, "raton": 0.010}


def _errors(g, res):
    fs = g["fs"]
    tr = g["verdad"]["pulsos"]
    tf = np.round(np.array([r["t_pie_s"] for r in tr]) * fs).astype(int)
    rows = res["filas"]
    df = np.round(np.array([r["t_pie_s"]["valor"] for r in rows]) * fs).astype(int)
    pairs, fp, fn = match_beats(df, tf, int(round(TOL[g["verdad"]["especie"]] * fs)))
    err = {k: [] for k in ("PAS", "PAD", "PAM")}
    bad_auto = 0
    for i, j in pairs:
        row = rows[i]
        ok = not row.get("excluido") and row.get("PAS", {}).get("valor") is not None
        if tr[j]["sin_senal"]:
            bad_auto += int(ok and row["PAS"]["estado"] == "automatica")
            continue
        if ok:
            for k in err:
                err[k].append(abs(row[k]["valor"] - tr[j][k]))
    return pairs, fp, fn, {k: float(np.mean(v)) for k, v in err.items() if v}, bad_auto


@pytest.mark.parametrize("species", ["humano", "rata", "raton"])
def test_senal_limpia_y_con_ruido(species):
    for cond, lim in (("limpio", 2.0), ("ruido", 5.0)):
        g = B.generate(cond, species, 4242)
        res = BP.analyze(g["p"], g["fs"], 0.0, "mmHg", BP.BPConfig(species=species))
        pairs, fp, fn, mae, _ = _errors(g, res)
        n_true = len(g["verdad"]["pulsos"])
        assert len(pairs) / n_true >= 0.99 and len(pairs) / max(len(res["filas"]), 1) >= 0.98, (cond, fp, fn)
        assert all(v <= lim for v in mae.values()), (cond, mae)
        if cond == "limpio":
            fc = res["resumen"]["FC_pulso_media"]
            true_fc = np.mean([60000.0 / r["IBI_ms"] for r in g["verdad"]["pulsos"]])
            assert abs(fc - true_fc) / true_fc <= 0.01
            assert res["resumen"]["tipo_presion"] == "arterial"


@pytest.mark.parametrize("cond", ["saturacion", "pulsos_incompletos"])
def test_pulsos_malos_no_se_entregan_como_automaticos(cond):
    g = B.generate(cond, "rata", 4243)
    res = BP.analyze(g["p"], g["fs"], 0.0, "mmHg", BP.BPConfig(species="rata"))
    _, _, _, _, bad_auto = _errors(g, res)
    assert bad_auto == 0
    ne = [r for r in res["filas"] if r.get("excluido")]
    assert ne and all(r["PAS"]["valor"] is None for r in ne)
    # el resumen no usa los pulsos no evaluables
    valid = [r["PAS"]["valor"] for r in res["filas"] if not r.get("excluido") and r["PAS"]["valor"] is not None]
    assert res["resumen"]["PAS_media"] == pytest.approx(np.mean(valid))


def test_unidades():
    g = B.generate("limpio", "humano", 4244, unit="kPa")
    res_kpa = BP.analyze(g["p"], g["fs"], 0.0, "kPa", BP.BPConfig(species="humano"))
    g2 = B.generate("limpio", "humano", 4244)
    res_mm = BP.analyze(g2["p"], g2["fs"], 0.0, "mmHg", BP.BPConfig(species="humano"))
    assert res_kpa["resumen"]["unidad"] == "mmHg"
    assert res_kpa["resumen"]["PAS_media"] == pytest.approx(res_mm["resumen"]["PAS_media"], rel=1e-6)
    # sin unidad: nunca se supone mmHg
    res_nu = BP.analyze(g2["p"], g2["fs"], 0.0, "", BP.BPConfig(species="humano"))
    assert res_nu["resumen"]["estado_unidad"] == "no_determinada"
    assert res_nu["resumen"]["unidad"] != "mmHg"
    assert any(BP.UNDETERMINED in a for a in res_nu["avisos"])
    assert all(r["PAS"]["estado"] != "automatica" for r in res_nu["filas"] if r["PAS"]["valor"] is not None)
    assert res_nu["resumen"]["tipo_presion"] == "no determinado"
    # confirmada por el usuario
    res_c = BP.analyze(g2["p"], g2["fs"], 0.0, "", BP.BPConfig(species="humano", unit_confirmed="mmHg"))
    assert res_c["resumen"]["estado_unidad"] == "determinada"
    assert BP.normalize_unit("cmH2O")["factor"] == pytest.approx(0.735559)


def test_ventricular_y_valores_aislados():
    g = B.generate("ventricular", "rata", 4245)
    res = BP.analyze(g["p"], g["fs"], 0.0, "mmHg", BP.BPConfig(species="rata", pressure_type="arterial"))
    assert res["resumen"]["tipo_presion"] == "ventricular"
    assert any("ventricular" in a for a in res["avisos"])
    steps = np.repeat([120.0, 118.0, 125.0, 121.0], 500)
    iso = BP.analyze(steps, 100.0, 0.0, "mmHg", BP.BPConfig(species="humano", pressure_type="aislados"))
    assert iso["resumen"]["n_lecturas"] == 4 and iso["resumen"]["tipo_presion"] == "aislados"
    assert "PAS" not in iso["filas"][0]


def test_canal_candidato():
    from efanalyzer.core.model import Channel, Recording
    from efanalyzer.synthetic.generators import synthetic_ecg
    g = B.generate("limpio", "rata", 4246, duration=10.0)
    _, e, _ = synthetic_ecg(fs=g["fs"], duration=10.0, hr_bpm=360, species="rata", noise_sd=0.005)
    rec = Recording("rec_0000000001", "R", g["fs"], 0.0, [Channel("ch_ecg", "ECG", "mV", e[: g["p"].size]),
                                                          Channel("ch_bp", "Canal 2", "mmHg", g["p"])])
    c = BP.candidate_channels(rec, "rata")
    assert c[0]["canal_id"] == "ch_bp" and c[0]["puntuacion"] > c[1]["puntuacion"]


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def test_panel_tabla_y_exportacion(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    from efanalyzer.io import importers as I
    g = B.generate("limpio", "rata", 4247, duration=10.0)
    p = tmp_path / "SINTETICO_PA.txt"
    write_labchart_txt(str(p), g["t"], {"Presion arterial": g["p"]}, {"Presion arterial": "mmHg"}, g["fs"])
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "rata"
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    pnl = win.pressure
    best = pnl.suggest()
    assert best and best["canal"].startswith("Presion")
    res = pnl.analyze()
    assert res and res["resumen"]["n_validos"] >= 0.95 * res["resumen"]["n_pulsos"] - 1
    assert win.tbl_bp.rowCount() == len(res["filas"])
    assert win.tbl_bp.model_.keys[:2] == ["n_pulso", "t_pie_s"]
    assert "pulsos válidos" in win.sum_bp.text()
    tables = win.measurement_tables()
    assert tables["presion"][0]["registro_id"] == recs[0].id and tables["presion_resumen"]
    out = run_export(win, ExportSelection(mode="actual"), ["xlsx"], str(tmp_path / "x"))
    import openpyxl
    wb = openpyxl.load_workbook(out["archivos"][0])
    hdr = [c.value for row in wb["PRESION_ARTERIAL"].iter_rows(max_row=40) for c in row if c.value]
    assert "PAS (sistólica) (mmHg)" in hdr and "ID del registro" in hdr
