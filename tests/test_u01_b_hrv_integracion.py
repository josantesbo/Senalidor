"""U01 (GB): HRV y especie dentro del programa (cálculo ECG, cambio de especie, tablas e informes). Solo datos
SINTÉTICOS generados aquí."""
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _load(win, tmp_path, species, hr, name="SINTETICO_hrv"):
    from efanalyzer.io import importers as I
    fs = 2000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=20.0, hr_bpm=hr, rr_jitter_ms=4.0, species=species if species else "rata",
                            noise_sd=0.005, seed=5)
    p = tmp_path / f"{name}.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    recs = I.import_file(str(p))
    recs[0].experiment.update(especie=species or "")
    win.add_recordings(recs)
    return recs[0]


def _ecg(win):
    (r,) = win.project.results["ecg_por_registro"].values()
    return r


def test_rata_nn5_y_nn10_con_denominadores_en_tablas_e_informes(win, tmp_path):
    rec = _load(win, tmp_path, "rata", 350.0)
    win.auto_analyze(show=False, ask_species=False)
    h = _ecg(win)["hrv"]
    assert h["especie"] == "rata" and h["umbrales_ms"] == [5.0, 10.0]
    assert h["n_NN"] > 50 and h["n_pares_elegibles"] > 50
    d5 = h["NNx"]["NN5"]
    assert d5["denominador"] == h["n_pares_elegibles"] and 0 <= d5["pNNx_pct"] <= 100
    assert h["fs_hz"] == rec.fs
    assert "pNN5" in win.sum_ecg.text()
    t = win.measurement_tables()
    (row,) = t["ecg_hrv"]
    assert row["pNN5_denominador"] == h["n_pares_elegibles"] and row["registro_id"] == rec.id
    assert len(t["ecg_hrv_intervalos"]) == h["n_RR"]
    from efanalyzer.io.report import build_brief_report, build_report
    full = build_report(win.export_view(), None, [], anonymize=False)
    assert "Variabilidad de la frecuencia cardiaca" in full and "pNN5" in full
    assert "pNN5" in build_brief_report(win.export_view(), None, anonymize=False)
    out = win.write_measurements(str(tmp_path / "m.xlsx"), t)
    import openpyxl
    wb = openpyxl.load_workbook(out[0], read_only=True)
    assert "ecg_hrv" in wb.sheetnames and "ecg_hrv_intervalos" in wb.sheetnames
    wb.close()


def test_raton_usa_nn5_y_nn6_y_umbral_elegido(win, tmp_path):
    _load(win, tmp_path, "raton", 550.0)
    win.auto_analyze(show=False, ask_species=False)
    assert _ecg(win)["hrv"]["umbrales_ms"] == [5.0, 6.0]
    win.ecg.nnx.setCurrentIndex(win.ecg.nnx.findData("10"))
    win.ecg.compute(silent=True)
    h = _ecg(win)["hrv"]
    assert h["umbrales_ms"] == [10.0] and "usuario" in h["origen_umbrales"]
    assert win.ecg.get_state()["nnx"] == "10"


def test_cambio_de_especie_invalida_sin_reetiquetar_y_recalcular_lo_resuelve(win, tmp_path):
    rec = _load(win, tmp_path, "rata", 350.0)
    win.auto_analyze(show=False, ask_species=False)
    before = dict(_ecg(win)["hrv"]["NNx"])
    win.edit_experiment(rec.id, {"especie": "raton"})
    r = _ecg(win)
    assert r["invalidado"] and "rata" in r["invalidado"]["motivo"] and "raton" in r["invalidado"]["motivo"]
    assert r["hrv"]["NNx"] == before  # los valores no se reetiquetan ni se recalculan en silencio
    assert all(row["estado_resultado"].startswith("INVALIDADO") for row in win.measurement_tables()["ecg"])
    from efanalyzer.io.report import build_brief_report
    assert "INVALIDADOS" in build_brief_report(win.export_view(), None, anonymize=False)
    assert any(e.action == "invalidar_resultados_por_especie" for e in win.project.log)
    win.ecg.compute(silent=True)
    r = _ecg(win)
    assert not r.get("invalidado") and r["hrv"]["especie"] == "raton" and r["hrv"]["umbrales_ms"] == [5.0, 6.0]


def test_sin_especie_confirmada_no_hay_pnnx(win, tmp_path):
    _load(win, tmp_path, None, 350.0)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("rata"))
    win.ecg.detect()
    h = _ecg(win)["hrv"]
    assert h["NNx"] == {} and h["AVNN_ms"] is not None
    assert "especie no confirmada" in win.sum_ecg.text()
