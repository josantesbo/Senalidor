"""N04: exportación anonimizada y bandeja de revisión (Siguiente/Anterior siguen el filtro). Datos SINTÉTICOS."""
import os

import pytest

from efanalyzer.io.anonymize import Anonymizer


def test_anonimizador_codigos_estables_y_sin_rutas():
    a = Anonymizer("Paciente Juan Perez")
    tables = {"ecg": [{"registro": "JuanPerez_ecg", "animal": "JP-1965", "RR": {"valor": 800.0, "unidad": "ms",
                                                                                "estado": "automatica", "nota": ""}},
                      {"registro": "JuanPerez_ecg", "animal": "JP-1965", "RR": {"valor": 810.0}},
                      {"registro": "MariaLopez_ecg", "animal": "ML", "RR": {"valor": 700.0}}]}
    meta = {"proyecto": "Paciente Juan Perez", "proyecto_archivo": r"C:\Users\x\Paciente Juan Perez.efproj",
            "registro": "JuanPerez_ecg", "archivo_origen": r"C:\datos\JuanPerez_ecg.txt", "fs_hz": 1000.0,
            "metadatos_experimentales": {"animal_id": "JP-1965", "sexo": "M", "notas": "llamar al 555-1234"},
            "config_ecg": {"preset": "humano"}}
    extras = {"provenance": [["JuanPerez_ecg", "archivo", r"C:\datos\JuanPerez_ecg.txt"],
                             ["JuanPerez_ecg", "SHA-256", "abc"], ["OtroSinMedidas", "fs (Hz)", 1000.0],
                             ["JuanPerez_ecg", "metadato: animal_id", "JP-1965"]],
              "parameters": [["ecg", "JuanPerez_ecg", "ECG", "preset", "humano"]],
              "corrections": [["t", "mover_marcador", r'{"archivo": "C:\\datos\\JuanPerez_ecg.txt"}']], "names": {}}
    summary = {"ECG JuanPerez_ecg | ECG · rr_media_ms": {"media": 805.0}}
    t, m, s, e = a.apply(tables, meta, summary, extras)
    rows = t["ecg"]
    assert [r["registro"] for r in rows] == ["REG-01", "REG-01", "REG-02"]
    assert [r["animal"] for r in rows] == ["SUJ-01", "SUJ-01", "SUJ-02"]
    assert rows[0]["RR"] == tables["ecg"][0]["RR"]  # las mediciones no cambian
    assert "proyecto_archivo" not in m and "archivo_origen" not in m and m["proyecto"] == "proyecto"
    assert m["metadatos_experimentales"] == {"sexo": "M"} and "anonimizacion" in m
    blob = repr((t, m, s, e))
    for secret in ("Juan", "Perez", "Maria", "JP-1965", "OtroSinMedidas", "555-1234", r"C:\datos", "C:\\\\datos"):
        assert secret not in blob, secret
    assert any(r[1] == "SHA-256" for r in e["provenance"]) and not any(r[1] == "archivo" for r in e["provenance"])


def test_nombres_cortos_no_se_reemplazan_dentro_de_textos():
    a = Anonymizer()
    t, *_ = a.apply({"x": [{"registro": "1", "nota": "latido 1 de 10"}]}, {})
    assert t["x"][0]["registro"] == "REG-01" and t["x"][0]["nota"] == "latido 1 de 10"


# ------------------------------------------------------------------ interfaz
pytest.importorskip("PySide6")


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.project.dirty = False
    if w._detail is not None:
        w._detail.close()
    w.close()


def _ecg(win, tmp_path, name="SINTETICO_JuanPerez"):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 2000.0
    t, e, _ = synthetic_ecg(fs=fs, duration=4.0, hr_bpm=300.0, noise_sd=0.002, rr_jitter_ms=25.0, seed=3)
    p = tmp_path / f"{name}.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    win.add_recordings(I.import_file(str(p)))
    rec = win.current_recording()
    rec.experiment["animal_id"] = "JP-1965"
    rec.experiment["notas"] = "dato personal"
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    g.qrs()
    g.twave()
    return rec, str(p)


def test_xlsx_anonimizado_sin_identificadores(win, tmp_path):
    import openpyxl
    rec, src = _ecg(win, tmp_path)
    dlg = win.export_center("ecg")
    dlg.anon.setChecked(True)
    f = dlg.export(str(tmp_path / "anon.xlsx"))[0]
    wb = openpyxl.load_workbook(f)
    cells = [str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None]
    blob = "\n".join(cells)
    for secret in ("JuanPerez", "JP-1965", "dato personal", str(tmp_path), os.path.dirname(src)):
        assert secret not in blob, secret
    assert "REG-01" in blob and "SUJ-01" in blob
    assert any(isinstance(c.value, float) for ws in wb.worksheets for row in ws.iter_rows() for c in row)
    # texto anonimizado
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("csv"))
    f = dlg.export(str(tmp_path / "anon.csv"))[0]
    txt = open(f, encoding="utf-8-sig").read()
    assert "JuanPerez" not in txt and str(tmp_path) not in txt and "REG-01" in txt
    # sin anonimizar, el nombre sí sale (el proyecto no se altera)
    dlg.anon.setChecked(False)
    txt = open(dlg.export(str(tmp_path / "claro.csv"))[0], encoding="utf-8-sig").read()
    assert "JuanPerez" in txt
    dlg.close()


def test_bandeja_de_revision_recorre_solo_las_filtradas(win, tmp_path):
    _ecg(win, tmp_path, "SINTETICO_revision")
    assert win.review_doubtful()
    d = win._detail
    vis = win.tbl_ecg.visible_source_rows()
    rows = win.project.results["ecg"]["filas"]
    assert vis and d.row == vis[0]
    if len(vis) > 1:
        d.step(+1)
        assert d.row == vis[1]
    d.step(-1)
    assert d.row == vis[0] and not d.b_prev.isEnabled()
    if len(vis) < len(rows):
        assert "tabla filtrada" in d.head.text()


def test_vista_detallada_sigue_un_filtro_parcial(win, tmp_path):
    _ecg(win, tmp_path, "SINTETICO_filtro")
    win.res_tabs.setCurrentIndex(1)
    win.exclude_rows("ecg", [1, 4], motivo="prueba")
    win.tbl_ecg.set_filter_state("excluidos")
    vis = win.tbl_ecg.visible_source_rows()
    assert vis == [1, 4]
    win.tbl_ecg.selectRow(1)
    win.open_event_detail()
    d = win._detail
    assert d.row == 1 and "1 de 2 en la tabla filtrada" in d.head.text()
    d.step(+1)
    assert d.row == 4 and not d.b_next.isEnabled()
    d.step(-1)
    assert d.row == 1


def test_informe_menciona_tq_y_especie(win, tmp_path):
    from efanalyzer.io.report import build_report
    _ecg(win, tmp_path, "SINTETICO_informe")
    html_text = build_report(win.project)
    assert "TQ = inicio del QRS del latido siguiente" in html_text
    assert "especie «rata»" in html_text and "Framingham" in html_text
