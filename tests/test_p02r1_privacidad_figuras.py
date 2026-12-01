"""P02-R1: privacidad de las salidas compartibles (PRIV-1) y figuras del registro activo en informes (UX-FIG).

PRIV-1 (P02): el informe completo (HTML/PDF), los metadatos de XLSX/CSV/texto y la hoja de procedencia escribían la
ruta absoluta del archivo de origen y del proyecto, que revela el nombre de la cuenta de Windows y carpetas
personales. Aquí los archivos sintéticos se guardan en una carpeta con nombres de fantasía («usuario_ficticio_qz»,
«CARPETA_PRIVADA_ZX») y se busca cualquier rastro de esa carpeta en TODAS las salidas (texto, metadatos del PDF,
partes XML del XLSX, incluidas hojas ocultas y propiedades). El nombre del archivo, el SHA-256 y el `registro_id`
sí deben constar (procedencia científica). Los valores medidos no cambian.

UX-FIG (P02): las figuras representativas del informe completo solo se dibujaban si el último cálculo de todo el
proyecto era del registro activo. Con dos registros del MISMO nombre y distinto id, la figura debe ser la del
registro y canal activos, decirlo (nombre, id y canal) y no aparecer nunca de un registro sin cálculo o excluido.

Plataforma Qt «windows» (como test_r1_a_pdf_alcance): con «offscreen» el PDF no tendría texto y la prueba de fuga no
demostraría nada. Debe ejecutarse en su propio proceso. Solo datos SINTÉTICOS generados aquí.
"""
import html as H
import json
import os
import re
import zipfile

os.environ["QT_QPA_PLATFORM"] = "windows"  # antes de crear la QApplication

import pytest  # noqa: E402

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt  # noqa: E402

FAKE_USER, FAKE_DIR = "usuario_ficticio_qz", "CARPETA_PRIVADA_ZX"


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtGui, QtWidgets
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert QtGui.QGuiApplication.platformName() == "windows", "necesita la plataforma Qt «windows» (PDF con texto)"
    return a


@pytest.fixture
def dialogs(monkeypatch):
    from PySide6 import QtWidgets
    MB = QtWidgets.QMessageBox
    seen = []

    def fake(kind, ret):
        def f(*a, **k):
            seen.append((kind, " ".join(str(x) for x in a[1:3])))
            return ret
        return f
    monkeypatch.setattr(MB, "information", staticmethod(fake("information", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "warning", staticmethod(fake("warning", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "critical", staticmethod(fake("critical", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "question", staticmethod(fake("question", MB.StandardButton.Yes)))
    # el diálogo de alcance es un QMessageBox con exec(): se acepta sin mostrarlo
    monkeypatch.setattr("efanalyzer.gui.results_export.ResultsExportMixin.confirm_export_scope",
                        lambda self, what: True, raising=False)
    return seen


@pytest.fixture
def win(app, tmp_path, monkeypatch, dialogs):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    if not hasattr(type(w), "confirm_export_scope") or True:
        monkeypatch.setattr(w, "confirm_export_scope", lambda what: True)
    yield w
    w.project.dirty = False
    w.close()


def _private_dir(tmp_path):
    d = tmp_path / "Users" / FAKE_USER / "Documents" / FAKE_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write(folder, tag, hr, seed, dur=8.0):
    fs = 1000.0
    _, e, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr, species="rata", noise_sd=0.005, seed=seed)
    import numpy as np
    t = np.arange(e.size) / fs
    p = folder / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    return str(p)


def _add(win, path, name=None, especie="rata"):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment["especie"] = especie
        if name:
            r.name = name
    win.add_recordings(recs)
    return recs[0].id


def _activate(win, rid):
    win.rec_id = rid
    win.refresh_all(reset_view=True)


def _compute(win, rid):
    _activate(win, rid)
    win.ecg.detect()
    win.ecg.compute(silent=True)


# ---------------------------------------------------------------- lectura completa de cada salida
def _pdf_all(path):
    from PySide6.QtPdf import QPdfDocument
    d = QPdfDocument()
    d.load(path)
    pages = [d.getAllText(i).text() for i in range(d.pageCount())]
    meta = [str(d.metaData(f)) for f in (QPdfDocument.MetaDataField.Title, QPdfDocument.MetaDataField.Subject,
                                         QPdfDocument.MetaDataField.Author, QPdfDocument.MetaDataField.Keywords,
                                         QPdfDocument.MetaDataField.Creator, QPdfDocument.MetaDataField.Producer)]
    d.close()
    txt = "\n".join(pages)
    # E110: antes > 150 caracteres; desde que los marcadores ECG solo se rotulan en el latido elegido, una figura
    # tiene menos rótulos. Lo que importa es que el texto sea extraíble: se exigen los rótulos de los ejes.
    assert len(txt) > 150 or (len(txt) > 100 and "Tie" in txt), \
        f"PDF sin texto extraíble ({path}): la prueba de fuga no demostraría nada"
    raw = open(path, "rb").read().decode("latin-1")
    return txt + "\n" + "\n".join(meta) + "\n" + raw


def _all_text(path):
    """Todo el contenido legible de una salida: XLSX = todas las partes XML (hojas ocultas, propiedades)."""
    low = path.lower()
    if low.endswith(".xlsx"):
        with zipfile.ZipFile(path) as z:
            return "\n".join(H.unescape(z.read(n).decode("utf-8", "replace")) for n in z.namelist()
                             if n.endswith((".xml", ".rels")))
    if low.endswith(".pdf"):
        return _pdf_all(path)
    if low.endswith(".png"):
        return ""
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            s = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return H.unescape(s)


def _needles(tmp_path, folder):
    out = {FAKE_USER, FAKE_DIR}
    for base in (str(folder), str(tmp_path)):
        out |= {base, base.replace("\\", "/"), base.replace("\\", "\\\\"), json.dumps(base)[1:-1]}
    user = os.environ.get("USERNAME") or ""
    if len(user) >= 3:
        out |= {f"\\{user}\\", f"/{user}/", f"\\\\{user}\\\\"}
    return out


def _leaks(path, needles):
    txt = _all_text(path)
    return sorted({n for n in needles if n and n in txt})


def _setup_two(win, tmp_path, same_name=True):
    folder = _private_dir(tmp_path)
    a = _add(win, _write(folder, "AAQX", 300, 1), name="RATA_01" if same_name else None)
    b = _add(win, _write(folder, "BBZW", 420, 2), name="RATA_01" if same_name else None)
    _compute(win, a)
    _compute(win, b)
    win.project.path = str(folder / "proyecto_privado.efproj")
    assert win.save_project()
    return folder, a, b


# ---------------------------------------------------------------- PRIV-1
def test_salidas_compartibles_sin_rutas_locales(win, tmp_path):
    folder, a, b = _setup_two(win, tmp_path, same_name=False)
    _activate(win, a)
    out = tmp_path / "salidas"
    out.mkdir()
    files = []
    for anon in (False, True):
        tag = "seud" if anon else "claro"
        for ext in ("html", "pdf"):
            files.append(win.export_report(str(out / f"completo_{tag}.{ext}"), anonymize=anon))
            files.append(win.export_report(str(out / f"breve_{tag}.{ext}"), anonymize=anon, modality="breve"))
        tabs = win.measurement_tables()
        files += win.write_measurements(str(out / f"mediciones_{tag}.xlsx"), dict(tabs), anonymize=anon)
        files += win.write_measurements(str(out / f"mediciones_{tag}.csv"), dict(tabs), anonymize=anon)
        pkg = win.export_publication_package(str(out / f"paquete_{tag}"), anonymize=anon)
        files += [os.path.join(pkg["carpeta"], f) for f in pkg["archivos"]]
    from efanalyzer.gui.export_dialog import run_text_export
    files += run_text_export(win, str(out / "texto"), {"contenido": ["mediciones", "metadatos"], "perfil": "csv",
                                                        "intervalo": "todo", "cifras": 6})
    files = [f for f in files if f]
    assert len(files) >= 20, files
    needles = _needles(tmp_path, folder)
    leaks = {os.path.relpath(f, out): lk for f in files if (lk := _leaks(f, needles))}
    assert not leaks, f"rutas o nombre de cuenta en salidas compartibles: {leaks}"


def test_informe_completo_conserva_procedencia_cientifica(win, tmp_path):
    """Sin ruta, pero con nombre de archivo, SHA-256 e id de cada registro (trazabilidad hacia el proyecto)."""
    folder, a, b = _setup_two(win, tmp_path, same_name=True)
    _activate(win, a)
    p = win.export_report(str(tmp_path / "completo.html"), anonymize=False)
    txt = open(p, encoding="utf-8").read()
    for rid in (a, b):
        rec = win.project.recording(rid)
        assert rec.source.sha256 in txt
        assert rid in txt, "el informe completo debe identificar cada registro por su id"
        assert os.path.basename(rec.source.path) in txt
    assert "proyecto_privado.efproj" in txt
    # la ruta completa sigue disponible para el propietario en el proyecto (custodia interna)
    assert win.project.recording(a).source.path.startswith(str(folder))


def test_metadatos_xlsx_sin_ruta_y_valores_identicos(win, tmp_path):
    """Las tablas de mediciones no cambian; solo los campos de procedencia pierden la carpeta."""
    import openpyxl
    folder, a, b = _setup_two(win, tmp_path, same_name=False)
    _activate(win, a)
    meta = win._export_meta()
    assert "\\" not in str(meta.get("proyecto_archivo")) and "/" not in str(meta.get("proyecto_archivo"))
    win.set_recording_in_outputs(b, False)
    meta1 = win._export_meta()
    assert meta1["archivo_origen"] == os.path.basename(win.project.recording(a).source.path)
    assert meta1["registro_id"] == a and meta1["sha256_origen"] == win.project.recording(a).source.sha256
    win.set_recording_in_outputs(b, True)
    p = win.write_measurements(str(tmp_path / "m.xlsx"), dict(win.measurement_tables()))[0]
    wb = openpyxl.load_workbook(p, read_only=True)
    ws = wb["ecg"] if "ecg" in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    head = list(rows[0])
    i_id = head.index("registro_id")
    ids = [r[i_id] for r in rows[1:] if r[i_id]]
    per = {r["recording_id"]: len(r["filas"]) for r in win.project.results["ecg_por_registro"].values()}
    assert {k: ids.count(k) for k in set(ids)} == per


# ---------------------------------------------------------------- UX-FIG
def _figs(txt):
    return re.findall(r'<img alt="evento"[^>]*>\s*<p><small>(.*?)</small></p>', txt, flags=re.S)


def test_figura_representativa_del_registro_activo_con_mismo_nombre(win, tmp_path):
    folder, a, b = _setup_two(win, tmp_path, same_name=True)  # último cálculo: B
    assert win.project.results["ecg"]["recording_id"] == b
    _activate(win, a)
    txt = open(win.export_report(str(tmp_path / "a.html"), anonymize=False), encoding="utf-8").read()
    caps = _figs(txt)
    assert len(caps) == 1, f"falta la figura del registro activo A: {caps}"
    assert a in caps[0] and b not in caps[0], caps[0]
    assert "ECG" in caps[0]
    # la figura de la vista dice de qué registro es
    assert re.search(r"<h2>Figura</h2>.*?" + re.escape(a), txt, flags=re.S), "la figura de la vista no identifica el registro"
    _activate(win, b)
    txt = open(win.export_report(str(tmp_path / "b.html"), anonymize=False), encoding="utf-8").read()
    caps = _figs(txt)
    assert len(caps) == 1 and b in caps[0] and a not in caps[0], caps


def test_sin_figura_si_el_activo_no_tiene_calculo_y_se_indica(win, tmp_path):
    folder = _private_dir(tmp_path)
    a = _add(win, _write(folder, "AAQX", 300, 1), name="RATA_01")
    b = _add(win, _write(folder, "BBZW", 420, 2), name="RATA_01")
    _compute(win, a)
    _activate(win, b)  # B sin calcular: no puede heredar la figura de A
    txt = open(win.export_report(str(tmp_path / "b.html"), anonymize=False), encoding="utf-8").read()
    assert _figs(txt) == []
    assert "sin figura representativa" in txt.lower()


def test_sin_figura_de_registro_excluido_aunque_este_activo(win, tmp_path):
    folder, a, b = _setup_two(win, tmp_path, same_name=True)
    _activate(win, b)
    win.set_recording_in_outputs(b, False)
    txt = open(win.export_report(str(tmp_path / "x.html"), anonymize=False), encoding="utf-8").read()
    assert _figs(txt) == [] and b not in txt.split("Bitácora")[0]
    assert "<h2>Figura</h2>" not in txt


def test_figura_del_activo_en_pdf_y_seudonimizado(win, tmp_path):
    folder, a, b = _setup_two(win, tmp_path, same_name=False)
    _activate(win, a)
    pdf = win.export_report(str(tmp_path / "a.pdf"), anonymize=False)
    raw = open(pdf, "rb").read()
    assert len(re.findall(rb"/Subtype\s*/Image", raw)) >= 2, "el PDF completo debe llevar la figura y el latido"
    txt = open(win.export_report(str(tmp_path / "a_seud.html"), anonymize=True), encoding="utf-8").read()
    caps = _figs(txt)
    assert len(caps) == 1 and "REG-" in caps[0] and a in caps[0], caps
    assert win.project.recording(a).name not in caps[0]


def test_seudonimizado_con_mismo_nombre_distingue_por_id(win, tmp_path):
    """Dos registros homónimos reciben el mismo código REG-xx; el id (que las tablas seudonimizadas ya conservan)
    los distingue en la tabla de procedencia y en los pies de figura. El nombre del archivo tampoco aparece."""
    folder, a, b = _setup_two(win, tmp_path, same_name=True)
    _activate(win, b)
    txt = open(win.export_report(str(tmp_path / "s.html"), anonymize=True), encoding="utf-8").read()
    assert a in txt and b in txt
    assert "RATA_01" not in txt and "SINTETICO_AAQX" not in txt and "proyecto_privado" not in txt
    caps = _figs(txt)
    assert len(caps) == 1 and b in caps[0] and a not in caps[0]


# ---------------------------------------------------------------- lectura con metadatos inesperados
def test_metadatos_inesperados_y_filas_corruptas_no_filtran_rutas(win, tmp_path):
    """Líneas de cabecera desconocidas con rutas personales y filas no numéricas: el importador las anota como
    avisos (con el texto de la línea); esos avisos llegan al informe y a la hoja de procedencia sin la carpeta.

    Límite documentado (P02-R1, ledger n.º 9): una línea de dos campos en la cabecera se interpreta como fila de
    títulos y su texto pasa a ser el nombre del canal; los nombres de canal se exportan tal cual (el aviso de la
    exportación pide revisarlos). Por eso las líneas inesperadas van aquí dentro de la zona de datos, donde el
    importador las ignora y las anota como aviso."""
    folder = _private_dir(tmp_path)
    src = _write(folder, "CORR", 300, 4)
    lines = open(src, encoding="utf-8").read().splitlines()
    i = next(k for k, ln in enumerate(lines) if ln[:1].isdigit())
    sep = "\\"
    bad = ["Origen del equipo:\t" + sep.join(["C:", "Users", FAKE_USER, FAKE_DIR, "Paciente_FICTICIO_0042.adicht"]),
           "Exportado por:\t" + sep * 2 + sep.join(["SERVIDOR_FICTICIO", FAKE_DIR, "x"])]
    lines = lines[:i + 50] + bad + ["abc\tdef"] + lines[i + 50:]
    p = folder / "SINTETICO_CORR_meta.txt"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rid = _add(win, str(p))
    rec = win.project.recording(rid)
    assert any(FAKE_DIR in w for w in rec.source.warnings), rec.source.warnings  # el aviso existe (uso local)
    _compute(win, rid)
    out = tmp_path / "out"
    out.mkdir()
    files = [win.export_report(str(out / "c.html"), anonymize=False), win.export_report(str(out / "c.pdf"),
                                                                                          anonymize=False)]
    files += win.write_measurements(str(out / "m.xlsx"), dict(win.measurement_tables()))
    needles = _needles(tmp_path, folder) | {"SERVIDOR_FICTICIO"}
    leaks = {os.path.basename(f): lk for f in files if (lk := _leaks(f, needles))}
    assert not leaks, leaks
    txt = open(files[0], encoding="utf-8").read()
    # el importador recorta el texto del aviso a 80 caracteres: queda el principio del nombre, sin carpeta
    assert "]Paciente_FICT" in txt, "el aviso conserva el nombre del archivo, sin su carpeta"
    assert "[carpeta local omitida]" in txt
