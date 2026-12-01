"""S100 (S2–S4, puertas G2 y G9): exportación guiada y libro Excel científico.

Comprueba con datos SINTÉTICOS: cada salida contiene solo los registros elegidos (por id), el libro tiene las hojas
de la misión con bloque de identificación, encabezado agrupado e inmovilizado, estados en texto, celdas vacías en
lugar de ceros, sin fórmulas y sin rutas locales; los valores coinciden con el cálculo (no se transforman).
"""
import os

import numpy as np
import pytest

from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt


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


def _ecg_file(tmp_path, tag, hr, seed, species="rata", fs=1000.0, dur=6.0):
    _, e, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr, species=species, noise_sd=0.005, seed=seed)
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / fs, {"ECG": e}, {"ECG": "mV"}, fs)
    return str(p)


def _add(win, path, species, name=None):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment["especie"] = species
        r.experiment["animal_id"] = f"ANIMAL_{os.path.basename(path)[:12]}"
        if name:
            r.name = name
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    return recs[0].id


@pytest.fixture
def three(win, tmp_path):
    a = _add(win, _ecg_file(tmp_path, "A", 330, 1), "rata", "RATA_A")
    b = _add(win, _ecg_file(tmp_path, "B", 360, 2), "rata", "RATA_B")
    t, y, stim, _ = biphasic_train(fs=2000.0, duration=4.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1, 1),
                                   amps_neg=(-1, -1, -1), noise_sd=0.005, seed=5)
    p = tmp_path / "SINTETICO_EVO.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, 2000.0)
    c = _add(win, str(p), "rata", "EVOCADO_C")
    return a, b, c


def _all_cells(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                out.append((ws.title, c))
    return wb, out


def test_libro_cientifico_solo_registros_elegidos(win, three, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a, b, c = three
    out = run_export(win, ExportSelection(mode="seleccionados", recording_ids=(a, c)), ["xlsx"],
                     str(tmp_path / "salida"))
    assert not out["errores"], out["errores"]
    assert out["resumen"].startswith("Se exportarán 2 registros")
    path = out["archivos"][0]
    wb, cells = _all_cells(path)
    names = wb.sheetnames
    for s in ("RESUMEN", "REGISTROS", "ECG", "HRV", "EVOCADOS", "METADATOS", "LEYENDA"):
        assert s in names, names
    text = [str(cl.value) for _, cl in cells if cl.value is not None]
    joined = "\n".join(text)
    assert b not in joined and "RATA_B" not in joined, "el registro no elegido no puede aparecer"
    assert a in joined and c in joined
    # sin fórmulas y sin rutas locales
    assert not any(cl.data_type == "f" for _, cl in cells)
    assert str(tmp_path) not in joined and os.path.expanduser("~") not in joined
    assert os.environ.get("USERNAME", "zzzz-nadie") not in joined


def test_hoja_ecg_formato_y_valores(win, three, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a, b, c = three
    win.rec_id = a
    with win.exporting(ExportSelection(mode="actual")):
        ref = win.measurement_tables()["ecg"]
    out = run_export(win, ExportSelection(mode="actual"), ["xlsx"], str(tmp_path / "s2"))
    import openpyxl
    ws = openpyxl.load_workbook(out["archivos"][0])["ECG"]
    # localizar la fila de encabezado (la de «ID del registro» con fondo de encabezado)
    hdr_row = next(r for r in range(1, 40) if ws.cell(r, 1).value == "ID del registro")
    headers = [ws.cell(hdr_row, j).value for j in range(1, ws.max_column + 1)]
    groups = [ws.cell(hdr_row - 1, j).value for j in range(1, ws.max_column + 1)]
    assert "RR (ms)" in headers and "FC (lpm)" in headers and "Tiempo de R (s)" in headers
    assert "Intervalos" in groups and "Identificación" in groups and "Revisión" in groups
    assert ws.freeze_panes is not None and ws.tables
    # bloque de identificación arriba: versión, especie, frecuencia
    top = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(1, hdr_row)}
    assert "Señalidor" in str(top.get("Producto")) and top.get("Especie") == "rata"
    assert top.get("Frecuencia de muestreo") == "1000 Hz"
    jrr, jst = headers.index("RR (ms)") + 1, headers.index("Estado RR") + 1
    data = list(range(hdr_row + 1, hdr_row + 1 + len(ref)))
    for i, r in zip(data, ref):
        v = r["RR"]["valor"]
        cell = ws.cell(i, jrr).value
        if v is None:
            assert cell is None, "sin valor = celda vacía, nunca 0"
            assert ws.cell(i, jst).value in ("N/D", "N/E")
        else:
            assert cell == pytest.approx(v, abs=0, rel=1e-12)  # el mismo número (Excel guarda 15-16 cifras)
            assert ws.cell(i, jrr).number_format == "0.0"
            assert ws.cell(i, jst).value in ("AUT", "REQ", "COR", "REV")


def test_csv_html_senales_labchart_por_registro(win, three, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a, b, c = three
    folder = str(tmp_path / "s3")
    out = run_export(win, ExportSelection(mode="seleccionados", recording_ids=(b,)),
                     ["csv", "html", "senales", "labchart"], folder)
    assert not out["errores"], out["errores"]
    csvs = [f for f in out["archivos"] if f.endswith(".csv") and "_senales" not in os.path.basename(f)]
    assert csvs, out["archivos"]
    for f in csvs:
        txt = open(f, encoding="utf-8-sig").read()
        assert a not in txt and c not in txt
    html = next(f for f in out["archivos"] if f.endswith(".html"))
    h = open(html, encoding="utf-8").read()
    assert b in h and a not in h and "RATA_A" not in h
    sig = [f for f in out["archivos"] if os.path.basename(f).endswith("_senales.csv")]
    lab = [f for f in out["archivos"] if f.endswith("_labchart.txt")]
    assert len(sig) == 1 and len(lab) == 1
    assert os.path.basename(sig[0]).startswith("RATA_B")


def test_periodo_limita_filas_y_senales(win, three, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a, b, c = three
    out = run_export(win, ExportSelection(mode="seleccionados", recording_ids=(a,), period=(1.0, 3.0),
                                          period_label="prueba"), ["xlsx", "senales"], str(tmp_path / "s4"))
    import openpyxl
    ws = openpyxl.load_workbook(next(f for f in out["archivos"] if f.endswith(".xlsx")))["ECG"]
    hdr_row = next(r for r in range(1, 40) if ws.cell(r, 1).value == "ID del registro")
    headers = [ws.cell(hdr_row, j).value for j in range(1, ws.max_column + 1)]
    jt = headers.index("Tiempo de R (s)") + 1
    times = [ws.cell(r, jt).value for r in range(hdr_row + 1, ws.max_row + 1) if ws.cell(r, jt).value is not None
             and isinstance(ws.cell(r, jt).value, float)]
    assert times and all(1.0 <= t <= 3.0 for t in times)
    sig = next(f for f in out["archivos"] if f.endswith("_senales.csv"))
    rows = [ln for ln in open(sig, encoding="utf-8-sig").read().splitlines() if ln and not ln.startswith("#")]
    t_first = float(rows[1].split(",")[0])
    t_last = float(rows[-1].split(",")[0])
    assert 0.999 <= t_first and t_last <= 3.001


def test_seudonimizado(win, three, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    a, b, c = three
    out = run_export(win, ExportSelection(mode="todos"), ["xlsx"], str(tmp_path / "s5"), anonymize=True)
    _, cells = _all_cells(out["archivos"][0])
    joined = "\n".join(str(cl.value) for _, cl in cells if cl.value is not None)
    for n in ("RATA_A", "RATA_B", "EVOCADO_C", "ANIMAL_"):
        assert n not in joined, n
    assert "REG-01" in joined


def test_modulos_no_aplicables_lo_dicen(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.gui.export_engine import run_export
    rid = _add(win, _ecg_file(tmp_path, "SOLO", 330, 9), "rata")
    out = run_export(win, ExportSelection(mode="actual", modules=("ecg", "presion", "evocados")), ["xlsx"],
                     str(tmp_path / "s6"))
    import openpyxl
    wb = openpyxl.load_workbook(out["archivos"][0])
    ws = wb["PRESION_ARTERIAL"]
    vals = [c.value for row in ws.iter_rows() for c in row if c.value]
    assert "NO APLICA" in vals
    assert rid in "\n".join(str(v) for v in [c.value for c in wb["ECG"]["A"] if c.value])
