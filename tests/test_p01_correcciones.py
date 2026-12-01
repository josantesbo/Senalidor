"""P01-2: defectos observados en los escenarios del piloto (P01/P01-1/escenarios_p01.py), con prueba que falla antes.

D1 (E5): en «Estadísticas» del XLSX y en el CSV de resumen los índices heredados de TODOS los RR salían con la clave
    cruda (`rmssd_ms`, `rr_de_ms`) junto a `RMSSD_ms` de NN, sin rótulo ni entrada en el diccionario.
D2 (E14): exportar a una carpeta sin permiso de escritura colgaba el programa: `tempfile.mkdtemp` reintenta sin fin
    en Windows cuando `os.access` dice (mal) que la carpeta es escribible.
D3 (E15): el detector encuentra «R» en ruido puro (electrodo suelto) y RR, FC y HRV salían sin un aviso específico.
    Control de revisión: coherencia de los latidos con el latido mediano. No cambia ningún valor.
Solo datos SINTÉTICOS.
"""
import csv
import errno
import os
import threading

import numpy as np
import openpyxl
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.synthetic.generators import synthetic_ecg


# ---------------------------------------------------------------- D1
def _summary():
    return {"ECG R1 | ECG [mV] · rmssd_ms": {"media": 31.0, "de": None, "n": None, "n_no_disponible": None,
                                             "unidad": ""},
            "ECG R1 | ECG [mV] · rr_de_ms": {"media": 25.0, "de": None, "n": None, "n_no_disponible": None,
                                             "unidad": ""}}


def test_d1_csv_resumen_rotula_indices_de_todos_los_rr(tmp_path):
    from efanalyzer.io.export import export_measurements
    files = export_measurements(str(tmp_path / "m.csv"), {"ecg": [{"RMSSD_ms": 30.0}]}, {}, _summary())
    res = [f for f in files if f.endswith("_resumen.csv")][0]
    txt = open(res, encoding="utf-8-sig").read()
    assert "RMSSD de todos los RR" in txt and "DE de todos los RR" in txt
    dic = open([f for f in files if f.endswith("_diccionario.csv")][0], encoding="utf-8-sig").read()
    assert "rmssd_ms" in dic and "RMSSD de NN" in dic


def test_d1_xlsx_estadisticas_y_diccionario(tmp_path):
    from efanalyzer.io.export import export_measurements
    p = str(tmp_path / "m.xlsx")
    export_measurements(p, {"ecg": [{"RMSSD_ms": 30.0}]}, {}, _summary(), extras={})
    wb = openpyxl.load_workbook(p, read_only=True)
    est = [r for r in wb["Estadísticas"].iter_rows(values_only=True)]
    assert any("RMSSD de todos los RR" in " ".join(str(c) for c in r if c) for r in est), est
    dic = [r for r in wb["Diccionario"].iter_rows(values_only=True)]
    assert any(r[0] == "rmssd_ms" for r in dic) and any(r[0] == "rr_de_ms" for r in dic)
    wb.close()


# ---------------------------------------------------------------- D2
def test_d2_carpeta_sin_permiso_no_cuelga(tmp_path, monkeypatch):
    """Simula una carpeta que Windows declara escribible pero rechaza crear subcarpetas (System32, recursos de red)."""
    from efanalyzer.io import atomic
    real_mkdir = os.mkdir
    folder = str(tmp_path / "protegida")
    real_mkdir(folder)

    def mkdir(p, *a, **k):
        if os.path.dirname(os.path.abspath(p)) == folder:
            raise PermissionError(errno.EACCES, "Acceso denegado", p)
        return real_mkdir(p, *a, **k)
    monkeypatch.setattr(os, "mkdir", mkdir)
    out = {}

    def run():
        try:
            atomic.atomic_target(os.path.join(folder, "x.xlsx"))
            out["r"] = "creado"
        except Exception as e:  # noqa: BLE001
            out["r"] = e
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(10)
    monkeypatch.setattr(os, "mkdir", real_mkdir)  # libera el hilo si siguiera atrapado en el bucle
    assert not th.is_alive() and "r" in out, "atomic_target se quedó en un bucle sin fin"
    assert isinstance(out["r"], PermissionError) and "permiso" in str(out["r"]).lower()
    th.join(5)


def test_d2_sigue_funcionando_y_limpia(tmp_path):
    from efanalyzer.io import atomic
    with atomic.atomic_target(str(tmp_path / "a.txt")) as t:
        open(t.path, "w").write("x")
        files = t.commit()
    assert files == [str(tmp_path / "a.txt")] and os.listdir(tmp_path) == ["a.txt"]
    with pytest.raises(FileNotFoundError):
        atomic.atomic_target(str(tmp_path / "no_existe" / "a.txt"))


# ---------------------------------------------------------------- D3
@pytest.mark.parametrize("sp,fs", [("rata", 2000.0), ("humano", 2000.0), ("raton", 1000.0), ("humano", 250.0)])
def test_d3_ruido_puro_avisa_revision(sp, fs):
    x = np.random.default_rng(3).normal(0, 0.005, int(20 * fs))
    det = G.detect_r_peaks(x, fs, 0.0, G.ECGConfig(preset=sp))
    assert len(det["indices"]) >= 3  # el detector siempre encuentra picos: por eso hace falta el aviso
    g = G.r_placement_review(x, fs, det["indices"], det["polaridad"])["global"]
    assert any("REQUIERE REVISIÓN" in a and "coherentes" in a for a in g), g


@pytest.mark.parametrize("sp,fs,hr,noise,wander,inv", [
    ("humano", 1000.0, 72.0, 0.01, 0.03, False), ("humano", 500.0, 72.0, 0.03, 0.3, False),
    ("rata", 2000.0, 360.0, 0.01, 0.0, False), ("raton", 1000.0, 600.0, 0.01, 0.0, False),
    ("raton", 200.0, 600.0, 0.01, 0.0, False), ("raton", 1000.0, 600.0, 0.01, 0.0, True)])
def test_d3_ecg_sintetico_no_avisa(sp, fs, hr, noise, wander, inv):
    _, x, _ = synthetic_ecg(fs=fs, duration=30.0, hr_bpm=hr, species=sp, noise_sd=noise, wander_amp=wander,
                            rr_jitter_ms=3.0, seed=4, invert=inv)
    det = G.detect_r_peaks(x, fs, 0.0, G.ECGConfig(preset=sp))
    g = G.r_placement_review(x, fs, det["indices"], det["polaridad"])["global"]
    assert not any("coherentes" in a for a in g), g
    c = G.beat_coherence(x, fs, det["indices"])
    assert c["r_mediana"] > 0.85


def test_d3_coherencia_no_evaluable_con_pocos_latidos():
    assert G.beat_coherence(np.zeros(100), 1000.0, [10, 50])["r_mediana"] is None
    assert G.coherence_warning({"r_mediana": None, "n": 2}) is None


def test_d3_resultado_ecg_lleva_el_aviso_sin_cambiar_valores(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import write_labchart_txt
    p = str(tmp_path / "SINTETICO_ruido.txt")
    write_labchart_txt(p, np.arange(40000) / 2000.0, {"ECG": np.random.default_rng(1).normal(0, 0.005, 40000)},
                       {"ECG": "mV"}, 2000.0)
    w = MainWindow()
    try:
        recs = I.import_file(p)
        recs[0].experiment["especie"] = "rata"
        w.add_recordings(recs)
        # P01: el aviso de coherencia, por sí solo, no cambia ningún valor. S100 añadió el control de calidad de
        # resultados (activado por defecto), que sí retiene los RR sin evidencia; aquí se desactiva para comprobar
        # la intención original de P01 (ledger S100 n.º 37).
        w.set_quality_control(False)
        w.auto_analyze(show=False, ask_species=False)
        r = list(w.project.results["ecg_por_registro"].values())[0]
        assert any("coherentes" in a for a in r.get("advertencias") or [])
        assert any("coherentes" in a for a in r["hrv"].get("advertencias") or [])
        tabs = w.measurement_tables()
        assert "coherentes" in tabs["ecg_hrv"][0]["advertencias_hrv"]
        rep = w.project.results["analisis_automatico"][w.rec_id]
        assert any("coherentes" in a for a in rep.get("avisos") or [])
        # sin el control de S100 no cambia ningún valor: los RR siguen ahí, con su estado
        assert sum(1 for row in r["filas"] if (row.get("RR") or {}).get("valor") is not None) > 10
        # S100 (V-SQA, por defecto): con ruido puro no se entrega ningún RR; cada uno queda NO EVALUABLE y excluido
        # con el motivo del control de calidad, y el aviso de coherencia se conserva
        w.set_quality_control(True)
        w.auto_analyze(show=False, ask_species=False)
        r = list(w.project.results["ecg_por_registro"].values())[0]
        assert any("coherentes" in a for a in r.get("advertencias") or [])
        assert not any((row.get("RR") or {}).get("valor") is not None for row in r["filas"])
        assert any((row.get("RR") or {}).get("estado") == "no_evaluable" and
                   str(row.get("excluido") or "").startswith("control de calidad") for row in r["filas"])
    finally:
        w.project.dirty = False
        w.close()
