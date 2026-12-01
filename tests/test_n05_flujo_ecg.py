"""N05: flujo completo del ECG humano en la interfaz, con datos SINTÉTICOS.

Detectar → QRS, T y P asistidos → corregir un fin de T → marcar revisado y rechazado → guardar → abrir en otra
ventana → exportar CSV y XLSX. Comprueba que las mediciones dependientes (QT, QTc, Tp–Te, TQ) se recalculan, que
los estados sobreviven a guardar y abrir, y que lo exportado es exactamente lo que muestra la tabla.
"""
import csv
import glob
import os

import pytest

pytest.importorskip("PySide6")

from efanalyzer.analysis import review as RV  # noqa: E402


@pytest.fixture
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    return w


def _val(cell):
    return cell.get("valor") if isinstance(cell, dict) else cell


def test_flujo_ecg_humano_corregir_guardar_abrir_exportar(app, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 1000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=12.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    src = tmp_path / "SINTETICO_humano_flujo.txt"
    write_labchart_txt(str(src), t, {"ECG": e}, {"ECG": "mV"}, fs)
    w = _window(app, tmp_path, monkeypatch)
    try:
        w.add_recordings(I.import_file(str(src)))
        rec = w.current_recording()
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
        g.detect()
        g.qrs()
        g.twave()
        g.pwave()
        rows = w.project.results["ecg"]["filas"]
        assert len(rows) >= 12
        k = 4
        before = {c: _val(rows[k][c]) for c in ("QT", "TQ", "QRS")}
        assert before["QT"] is not None and before["TQ"] is not None
        qtc_key = next(c for c in rows[k] if c.startswith("QTc"))
        qtc0 = _val(rows[k][qtc_key])
        assert qtc0 is not None

        # 1. corregir el fin de T: QT, QTc y TQ del mismo latido cambian; QRS no
        pts = w.beat_points(k)
        w.res_tabs.setCurrentIndex(1)
        w.tbl_ecg.selectRow(k)
        w.correct_beat_point(k, "T_fin", pts["T_fin"], pts["T_fin"] + 0.010)
        r = w.project.results["ecg"]["filas"][k]
        assert _val(r["QT"]) == pytest.approx(before["QT"] + 10.0, abs=1.01)
        assert _val(r["TQ"]) == pytest.approx(before["TQ"] - 10.0, abs=1.01)
        assert _val(r["QRS"]) == pytest.approx(before["QRS"])
        assert _val(r[qtc_key]) > qtc0
        assert r["estado_revision"] == RV.CORREGIDO

        # 2. revisado y rechazado
        w.set_review_state("ecg", [1], RV.REVISADO)
        w.exclude_rows("ecg", [7], motivo="artefacto (prueba)")
        rows = w.project.results["ecg"]["filas"]
        states = [x["estado_revision"] for x in rows]
        assert states[1] == RV.REVISADO and states[7] == RV.RECHAZADO and states[k] == RV.CORREGIDO
        assert rows[7]["excluido"]
        table = [(round(_val(x["t_R"]), 6), _val(x["QT"]), _val(x["TQ"]), x["estado_revision"]) for x in rows]

        # 3. guardar
        path = str(tmp_path / "flujo.efproj")
        w.project.path = path
        assert w.save_project()
    finally:
        w.project.dirty = False
        w.close()

    # 4. abrir en una ventana nueva: mismos valores y estados
    w2 = _window(app, tmp_path, monkeypatch)
    try:
        w2.open_project(path)
        rows2 = w2.project.results["ecg"]["filas"]
        table2 = [(round(_val(x["t_R"]), 6), _val(x["QT"]), _val(x["TQ"]), x["estado_revision"]) for x in rows2]
        assert table2 == table
        assert any(m.kind == "T_fin" and m.origin == "corregido" for m in w2.project.markers)
        assert w2.ecg.preset.currentData() == "humano"

        # 5. exportar CSV: una fila por latido, mismos valores y estados que la tabla
        files = w2.write_measurements(str(tmp_path / "med.csv"), w2.measurement_tables())
        assert files
        f = files[0]  # con una sola tabla, el CSV de mediciones es el primero (luego resumen y diccionario)
        assert os.path.basename(f) == "med.csv"
        lines = [x for x in csv.reader(open(f, encoding="utf-8-sig")) if x and not x[0].startswith("#")]
        head, body = lines[0], lines[1:]
        assert len(body) == len(rows2)
        i_qt = next(i for i, h in enumerate(head) if h.split(" ")[0] == "QT")
        i_st = head.index("estado_revision")
        for line, x in zip(body, rows2):
            v = _val(x["QT"])
            if v is None:
                assert line[i_qt] in ("", "NA", "nan")
            else:
                assert float(line[i_qt].replace(",", ".")) == pytest.approx(v, abs=1e-6)
            assert line[i_st] == x["estado_revision"]

        # 6. exportar XLSX: el latido rechazado sigue marcado y el corregido conserva su QT
        import openpyxl
        files = w2.write_measurements(str(tmp_path / "med.xlsx"), w2.measurement_tables())
        wb = openpyxl.load_workbook(files[0], read_only=True)
        found = False
        for ws in wb.worksheets:
            grid = [list(rw) for rw in ws.iter_rows(values_only=True)]
            hi = next((i for i, rw in enumerate(grid) if rw and "Estado de revisión" in rw), None)
            if hi is None or "Intervalo QT (ms)" not in grid[hi]:
                continue
            hdr = grid[hi]
            data = [rw for rw in grid[hi + 1:] if rw and any(c is not None for c in rw)]
            if len(data) != len(rows2):
                continue  # hoja de incluidos o resumen
            found = True
            j_qt = hdr.index("Intervalo QT (ms)")
            j_st = hdr.index("Estado de revisión")
            assert "T_fin" in data[k][hdr.index("Marcadores corregidos")]
            assert data[k][j_qt] == pytest.approx(_val(rows2[k]["QT"]), abs=1e-6)
            assert data[k][j_st] == RV.CORREGIDO and data[7][j_st] == RV.RECHAZADO and data[1][j_st] == RV.REVISADO
        assert found, "no se encontró la hoja de latidos del ECG en el XLSX"
        wb.close()
    finally:
        w2.project.dirty = False
        w2.close()
    for p in glob.glob(str(tmp_path / "*.efproj*")):
        assert os.path.getsize(p) > 0
