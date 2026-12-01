"""M01, fase B: integridad de informes y exportaciones compartibles. Solo datos SINTÉTICOS con nombres ficticios.

B1: cada fila de cada tabla del informe tiene tantas celdas como encabezados (la tabla de procedencia perdía el
SHA-256, la fs y parte de las muestras al seudonimizar: la expresión de rutas se comía el HTML hasta la coma).
B2: el texto describe la exportación como seudonimizada (códigos reversibles para quien tenga la tabla de
correspondencia), no como anónima, y lo que se comparte no lleva nombres, rutas personales ni notas privadas.
"""
import html.parser
import os

import numpy as np
import pytest

from efanalyzer.io.anonymize import AVISO, Anonymizer

FS = 500.0


class _Tables(html.parser.HTMLParser):
    """Cuenta celdas por fila en cada <table> (encabezado = primera fila)."""

    def __init__(self):
        super().__init__()
        self.tables, self._row = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = 0
        elif tag in ("td", "th") and self._row is not None:
            self._row += 1

    def handle_endtag(self, tag):
        if tag == "tr" and self._row is not None and self.tables:
            self.tables[-1].append(self._row)
            self._row = None


def _cell_counts(text):
    p = _Tables()
    p.feed(text)
    return p.tables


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


def _human(path, dur=12.0, seed=3):
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    rng = np.random.default_rng(seed)
    n = int(dur * FS)
    t = np.arange(n) / FS
    y = np.zeros(n)
    tr = 0.4
    while tr < dur - 0.6:
        for dt, sg, a in ((-0.16, 0.02, 0.12), (-0.03, 0.008, -0.15), (0.0, 0.010, 1.0), (0.03, 0.008, -0.25),
                          (0.27, 0.04, 0.3)):
            add_gaussian(y, FS, tr + dt, sg, a)
        tr += 0.85
    y += rng.normal(0, 0.01, n)
    write_labchart_txt(str(path), t, {"Canal 1": y}, {"Canal 1": "mV"}, FS)
    return str(path)


def _load(win, path, species="humano", animal="Sujeto Ficticio Siete", nota="llamar a Ana Ficticia"):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment.update(especie=species, animal_id=animal, notas=nota)
    win.add_recordings(recs)
    win.rec_id = recs[0].id
    win.refresh_all()


# ------------------------------------------------------------------ B1
@pytest.mark.parametrize("folder", ["sin_espacios", "carpeta normal", "Datos,con coma; y punto y coma"])
def test_tablas_del_informe_alineadas_con_y_sin_seudonimizar(win, tmp_path, folder):
    from efanalyzer.io.report import build_report
    d = tmp_path / folder
    d.mkdir()
    _load(win, _human(d / "SINTETICO_Persona_Ficticia.txt"))
    win.auto_analyze(show=False)
    for anon in (False, True):
        text = build_report(win.project, anonymize=anon)
        tables = _cell_counts(text)
        assert tables, "el informe no tiene tablas"
        for k, rows in enumerate(tables):
            assert len(set(rows)) == 1, f"tabla {k} desalineada (anonymize={anon}): celdas por fila {rows}"
    anon_text = build_report(win.project, anonymize=True)
    rec = win.project.recordings[0]
    # la procedencia conserva la huella, la fs y las muestras; solo la ruta se sustituye
    assert rec.source.sha256 in anon_text and f"{rec.n_samples:,}" in anon_text
    assert "[ruta eliminada]" in anon_text


def _qt_tables(html_text):
    """Tablas tal como las maqueta QTextDocument (el documento que report_to_pdf imprime): [[celdas por fila]]."""
    from PySide6 import QtGui
    doc = QtGui.QTextDocument()
    doc.setHtml(html_text)
    out = []
    for fr in doc.rootFrame().childFrames():
        if isinstance(fr, QtGui.QTextTable):
            rows = []
            for r in range(fr.rows()):
                row = []
                for c in range(fr.columns()):
                    cell = fr.cellAt(r, c)
                    cur = cell.firstCursorPosition()
                    cur.setPosition(cell.lastCursorPosition().position(), QtGui.QTextCursor.MoveMode.KeepAnchor)
                    row.append(cur.selectedText())
                rows.append(row)
            out.append(rows)
    return out


def test_pdf_del_informe_seudonimizado_conserva_la_procedencia(win, tmp_path):
    from efanalyzer.io.report import build_report, report_to_pdf
    _load(win, _human(tmp_path / "SINTETICO_Persona_Ficticia.txt"))
    win.auto_analyze(show=False)
    text = build_report(win.project, anonymize=True)
    rec = win.project.recordings[0]
    prov = next(t for t in _qt_tables(text) if t and t[0][:3] == ["Registro", "Archivo", "SHA-256"])
    head, row = prov[0], prov[1]
    cell = dict(zip(head, row))
    assert cell["Registro"] == "REG-01" and cell["Archivo"] == "[ruta eliminada]"
    assert cell["SHA-256"] == rec.source.sha256 and cell["fs (Hz)"] == f"{rec.fs:g}"
    assert cell["Muestras"] == f"{rec.n_samples:,}" and cell["Sintético"] in ("SÍ", "no")
    pdf = report_to_pdf(text, str(tmp_path / "inf.pdf"))
    assert os.path.getsize(pdf) > 1000


# ------------------------------------------------------------------ B2
def test_ruta_con_espacios_se_elimina_entera():
    a = Anonymizer("Proyecto Ficticio")
    a.path(r"C:\Users\Ana Ficticia\Mis estudios\registro uno.txt")
    s = a.text(r"Archivo: C:\Users\Ana Ficticia\Mis estudios\registro uno.txt; fs 1000")
    assert "Ana" not in s and "estudios" not in s and "registro uno" not in s and "fs 1000" in s
    # sin registrar la ruta: la expresión no cruza etiquetas HTML ni comillas
    s = a.text('<td>C:\\datos\\x.txt</td><td><code>abc</code></td>')
    assert s == "<td>[ruta eliminada]</td><td><code>abc</code></td>"


def test_aviso_dice_seudonimizada_y_no_anonima():
    low = AVISO.lower()
    assert "seudonimizada" in low
    assert "no es anónima" in low or "no anónima" in low
    m = Anonymizer("x").meta({"proyecto": "x"})
    assert "seudonimizacion" in m and m["seudonimizacion"] == AVISO


def test_informe_seudonimizado_sin_nombres_rutas_ni_notas(win, tmp_path):
    from efanalyzer.io.report import build_report
    d = tmp_path / "Ana Ficticia" / "estudio privado"
    d.mkdir(parents=True)
    _load(win, _human(d / "SINTETICO_Persona_Ficticia.txt"))
    win.project.name = "Proyecto Persona Ficticia"
    win.auto_analyze(show=False)
    text = build_report(win.project, anonymize=True)
    for secret in ("Persona_Ficticia", "Persona Ficticia", "Sujeto Ficticio Siete", "Ana Ficticia", "estudio privado",
                   "llamar a", str(tmp_path), os.environ.get("USERNAME") or "\x00"):
        assert secret not in text, secret
    assert "seudonimizado" in text.lower()
