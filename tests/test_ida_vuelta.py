"""Exportación tipo LabChart y comparación de ida y vuelta (SINTÉTICO)."""
import numpy as np

from efanalyzer.io import export as X
from efanalyzer.io import importers as I
from efanalyzer.io.roundtrip import compare_recordings, report_markdown


def _export(tmp_path, name="a.txt", scale=1.0, decimals=None, drop=False, comments=None):
    fs, n = 2000.0, 4000
    t = np.arange(n) / fs
    cols = {"EF": np.sin(2 * np.pi * 7 * t) * 1.5, "ECG": np.cos(2 * np.pi * 3 * t) * 0.2 + 0.01 * t}
    cols = {k: v * scale for k, v in cols.items()}
    if decimals is not None:
        cols = {k: np.round(v, decimals) for k, v in cols.items()}
    if drop:
        cols.pop("ECG")
    p = str(tmp_path / name)
    X.export_labchart_txt(p, 0.0, fs, cols, {"EF": "mV", "ECG": "mV"}, comments=comments)
    return p, I.import_file(p)[0]


def test_ida_y_vuelta_identica(tmp_path):
    _, a = _export(tmp_path, comments=[(0.5, "fármaco")])
    _, b = _export(tmp_path, "b.txt", comments=[(0.5, "fármaco")])
    rep = compare_recordings(a, b)
    assert rep["coinciden"], rep
    assert rep["comentarios"] == {"exportados": 1, "reimportados": 1}
    assert "coinciden" in report_markdown(rep, "a", "b")


def test_redondeo_dentro_del_paso_de_exportacion(tmp_path):
    _, a = _export(tmp_path, decimals=4)
    _, b = _export(tmp_path, "b.txt", decimals=4)
    assert compare_recordings(a, b)["coinciden"]


def test_detecta_diferencias(tmp_path):
    _, a = _export(tmp_path)
    _, b = _export(tmp_path, "b.txt", scale=-1.0)
    rep = compare_recordings(a, b)
    assert not rep["coinciden"] and any("polaridad" in p for p in rep["problemas"])
    _, c = _export(tmp_path, "c.txt", scale=1.001)
    rep = compare_recordings(a, c)
    assert not rep["coinciden"] and any("error máximo" in p for p in rep["problemas"])
    _, d = _export(tmp_path, "d.txt", drop=True)
    rep = compare_recordings(a, d)
    assert any("falta el canal «ECG»" in p for p in rep["problemas"])
    _, e = _export(tmp_path, "e.txt", comments=[(0.7, "otro")])
    assert compare_recordings(a, e)["avisos"]
