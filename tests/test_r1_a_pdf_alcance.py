"""R1-A: integridad de TODAS las salidas reales (incluido el PDF generado por el motor del programa) con registros
incluidos, excluidos, quitados y proyectos antiguos. Solo datos SINTÉTICOS con marcas ficticias únicas.

Este archivo usa la plataforma Qt «windows»: con «offscreen» (la de las demás pruebas) QTextDocument no tiene fuentes
y el PDF sale sin texto, de modo que una prueba de fuga en él no demostraría nada. Si el PDF no tiene texto extraíble,
las pruebas FALLAN (no se omiten). Debe ejecutarse en su propio proceso (como hace la batería por archivo).

Con R1_EVIDENCIA=<carpeta> se guardan los archivos generados y un recuento por formato.
"""
import json
import os
import re

os.environ["QT_QPA_PLATFORM"] = "windows"  # antes de crear la QApplication (ver docstring)

import openpyxl  # noqa: E402
import pytest  # noqa: E402

from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt  # noqa: E402

GONE, KEPT, KEPT2 = "ALFAQX", "BETAZW", "GAMMAKV"
SPECIES = {GONE: "rata", KEPT: "raton", KEPT2: "rata"}
HR = {GONE: 300.0, KEPT: 450.0, KEPT2: 330.0}


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtGui, QtWidgets
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert QtGui.QGuiApplication.platformName() == "windows", (
        "este archivo necesita la plataforma Qt «windows» para que el PDF tenga texto; ejecútelo en su propio proceso")
    return a


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _write(tmp_path, tag, seed):
    fs = 2000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=6.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                   amps_pos=(1, 0.8, 1.2, 1, 1), amps_neg=(-1, -0.8, -1.2, -1, -1),
                                   noise_sd=0.005, seed=seed)
    _, e, _ = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=HR[tag], noise_sd=0.005, seed=seed)
    p = tmp_path / f"SINTETICO_{tag}.txt"
    # la marca va también en los nombres de los canales
    write_labchart_txt(str(p), t, {"Estimulo": stim, f"Respuesta_{tag}": y, f"ECG_{tag}": e},
                       {"Estimulo": "V", f"Respuesta_{tag}": "mV", f"ECG_{tag}": "mV"}, fs)
    return str(p)


def _setup(win, tmp_path):
    """Tres registros analizados (evocados + ECG + una región con nombre marcado). Activo al final: KEPT."""
    from efanalyzer.io import importers as I
    ids = {}
    for k, tag in enumerate((GONE, KEPT, KEPT2)):
        recs = I.import_file(_write(tmp_path, tag, k + 1))
        for r in recs:
            r.experiment.update(especie=SPECIES[tag], animal_id=f"ANIMAL-{tag}", notas=f"nota libre {tag}")
        win.add_recordings(recs)
        ids[tag] = recs[0].id
    for tag in (GONE, KEPT2, KEPT):
        win.rec_id = ids[tag]
        win.refresh_all()
        win.auto_analyze(show=False, ask_species=False)
        win.view.set_x_range(1.0, 2.0)
        win.new_region("analisis")
        reg = win.project.regions[-1]
        reg.label = f"REG_{tag}"
        win.regions_panel.measure(region_id=reg.id)
    win.rec_id = ids[KEPT]
    win.refresh_all()
    res = win.project.results
    assert {r["recording_id"] for r in res["ecg_por_registro"].values()} == set(ids.values())
    assert {r["recording_id"] for r in res["regiones"]["filas"]} == set(ids.values())
    return ids


def pdf_text(path):
    """Texto de todas las páginas y metadatos del PDF con QtPdf (motor de Qt, sin dependencias nuevas)."""
    from PySide6.QtPdf import QPdfDocument
    d = QPdfDocument()
    d.load(path)
    n = d.pageCount()
    pages = [d.getAllText(i).text() for i in range(n)]
    meta = {f.name: d.metaData(f) for f in (QPdfDocument.MetaDataField.Title, QPdfDocument.MetaDataField.Subject,
                                             QPdfDocument.MetaDataField.Author, QPdfDocument.MetaDataField.Keywords,
                                             QPdfDocument.MetaDataField.Creator)}
    d.close()
    raw = open(path, "rb").read()
    return {"paginas": n, "texto": "\n".join(pages), "metadatos": meta,
            "imagenes": len(re.findall(rb"/Subtype\s*/Image", raw)), "crudo": raw}


def file_text(path):
    if path.lower().endswith(".xlsx"):
        wb = openpyxl.load_workbook(path, read_only=True)
        out = []
        for ws in wb.worksheets:
            out.append(ws.title)
            for row in ws.iter_rows(values_only=True):
                out.append(" | ".join(str(c) for c in row if c is not None))  # una línea por fila
        wb.close()
        return "\n".join(out)
    if path.lower().endswith(".pdf"):
        p = pdf_text(path)
        assert p["paginas"] >= 1, f"PDF sin páginas: {path}"
        minimo = 40 if os.path.basename(path).startswith("figura") else 200
        assert len(p["texto"]) > minimo, f"PDF sin texto extraíble ({path}): no se puede comprobar la fuga"
        return p["texto"] + "\n" + "\n".join(str(v) for v in p["metadatos"].values())
    if path.lower().endswith(".png"):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def export_all(win, folder):
    """Todas las salidas por los caminos reales de la aplicación. Devuelve {nombre: ruta}."""
    folder.mkdir(parents=True)
    out = {}
    for f in win.write_measurements(str(folder / "mediciones.xlsx"), win.measurement_tables()) or []:
        out[os.path.basename(f)] = f
    for f in win.write_measurements(str(folder / "mediciones.csv"), win.measurement_tables()) or []:
        out[os.path.basename(f)] = f
    for name, kw in (("informe.html", {}), ("informe.pdf", {}), ("breve.html", {"modality": "breve"}),
                     ("breve.pdf", {"modality": "breve"})):
        out[name] = win.export_report(str(folder / name), anonymize=False, **kw)
    out["informe_seudonimizado.pdf"] = win.export_report(str(folder / "informe_seudonimizado.pdf"), anonymize=True)
    pkg = win.export_publication_package(str(folder / "paquete"), anonymize=False)
    for f in pkg["archivos"]:
        out["paquete/" + f.replace(os.sep, "/")] = os.path.join(pkg["carpeta"], f)
    out["hoja.xlsx"] = win.export_lab_sheet(str(folder / "hoja.xlsx"), mapping={})
    for k, v in out.items():
        assert v and os.path.isfile(v), f"no se generó {k}"
    return out


def _report_body(t):
    i = t.find("Bitácora")
    return t if i < 0 else t[:i]


def check_outputs(win, out, gone_id, kept_ids, label, allow_id_in_scope=False):
    """0 fugas (marca e id del registro fuera de alcance) y presencia positiva de los registros incluidos."""
    counts = {"archivos": 0, "fugas": [], "sin_positivo": []}
    must_have_kept = ("mediciones.xlsx", "mediciones_ecg.csv", "mediciones_evocados.csv", "informe.html",
                      "informe.pdf", "breve.html", "breve.pdf", "mediciones_ecg_hrv.csv", "mediciones_regiones.csv")
    for name, path in out.items():
        t = file_text(path)
        counts["archivos"] += 1
        if GONE in t:
            counts["fugas"].append((name, "marca"))
        lines = [ln for ln in t.splitlines() if gone_id in ln]
        if lines and not (allow_id_in_scope and all("excluid" in ln for ln in lines)):
            counts["fugas"].append((name, "id"))
        if name in must_have_kept and not all(k in t for k in (KEPT, KEPT2)):
            counts["sin_positivo"].append(name)
    ev = os.environ.get("R1_EVIDENCIA")
    if ev:
        os.makedirs(ev, exist_ok=True)
        with open(os.path.join(ev, f"recuento_{label}.json"), "w", encoding="utf-8") as f:
            json.dump({"escenario": label, **counts, "formatos": sorted(out)}, f, ensure_ascii=False, indent=1)
    assert not counts["fugas"], f"{label}: fugas {counts['fugas']}"
    assert not counts["sin_positivo"], f"{label}: faltan registros incluidos en {counts['sin_positivo']}"
    return counts


def _pdf_checks(out, expect_images):
    for name in ("informe.pdf", "breve.pdf"):
        p = pdf_text(out[name])
        assert p["paginas"] >= 1 and p["crudo"].startswith(b"%PDF")
        assert ("Informe breve" in p["texto"]) if name == "breve.pdf" else ("Bitácora" in p["texto"])
        assert "pNN5" in p["texto"], f"{name}: sin la sección HRV"
        assert GONE not in str(p["metadatos"])
        # Qt dibuja fondos y bordes de las tablas como objetos de imagen: la figura se reconoce comparando con el
        # mismo HTML sin <img> pasado por el mismo motor (línea base), y por las <img> del HTML equivalente
        html_name = name.replace(".pdf", ".html")
        html = open(out[html_name], encoding="utf-8").read()
        base = _pdf_image_baseline(re.sub(r"<img[^>]*>", "", html), out[name])
        n_img_html = len(re.findall(r"<img", html))
        if expect_images:
            assert n_img_html >= 1 and p["imagenes"] > base, f"{name}: sin la figura ({p['imagenes']} vs {base})"
        else:
            assert n_img_html == 0 and p["imagenes"] == base, (
                f"{name}: lleva una figura aunque el registro activo está fuera del alcance")
    seud = pdf_text(out["informe_seudonimizado.pdf"])["texto"]
    # los nombres de registro, sujeto y notas se sustituyen (los nombres de canal no son identificadores)
    for leak in (f"SINTETICO_{KEPT}", f"SINTETICO_{KEPT2}", f"nota libre {KEPT}", "ANIMAL-"):
        assert leak not in seud, f"PDF seudonimizado con «{leak}»"


def _pdf_image_baseline(html_without_img, ref_pdf):
    from efanalyzer.io.report import report_to_pdf
    p = ref_pdf + ".base.pdf"
    report_to_pdf(html_without_img, p)
    n = pdf_text(p)["imagenes"]
    os.remove(p)
    return n


def _plot_labels(win):
    labels = []
    for p in getattr(win.view, "plots", []):
        for side in ("left", "bottom"):
            try:
                labels.append(str(p.getAxis(side).labelText))
            except Exception:  # noqa: BLE001
                pass
    return " ".join(labels)


def _save_evidence(out, label):
    ev = os.environ.get("R1_EVIDENCIA")
    if not ev:
        return
    import shutil
    dst = os.path.join(ev, label)
    os.makedirs(dst, exist_ok=True)
    for name, path in out.items():
        shutil.copy2(path, os.path.join(dst, name.replace("/", "__")))


# ------------------------------------------------------------------ escenarios
def test_excluido_del_informe_todas_las_salidas_y_pdf(win, tmp_path):
    ids = _setup(win, tmp_path)
    win.set_recording_in_outputs(ids[GONE], False)
    assert GONE not in _plot_labels(win)
    out = export_all(win, tmp_path / "salidas")
    check_outputs(win, out, ids[GONE], (ids[KEPT], ids[KEPT2]), "excluido", allow_id_in_scope=True)
    _pdf_checks(out, expect_images=True)
    # la exclusión no borra nada del proyecto
    assert ids[GONE] in {r["recording_id"] for r in win.project.results["ecg_por_registro"].values()}
    assert ids[GONE] in {r["recording_id"] for r in win.project.results["regiones"]["filas"]}
    _save_evidence(out, "excluido")


def test_quitado_del_proyecto_todas_las_salidas_y_pdf(win, tmp_path):
    ids = _setup(win, tmp_path)
    win.remove_recording(ids[GONE])
    assert GONE not in win.project.name
    out = export_all(win, tmp_path / "salidas")
    check_outputs(win, out, ids[GONE], (ids[KEPT], ids[KEPT2]), "quitado")
    _pdf_checks(out, expect_images=True)
    _save_evidence(out, "quitado")


def test_registro_activo_excluido_no_da_figura(win, tmp_path):
    ids = _setup(win, tmp_path)
    win.rec_id = ids[GONE]
    win.refresh_all()
    win.set_recording_in_outputs(ids[GONE], False)
    out = export_all(win, tmp_path / "salidas")
    check_outputs(win, out, ids[GONE], (ids[KEPT], ids[KEPT2]), "activo_excluido", allow_id_in_scope=True)
    _pdf_checks(out, expect_images=False)
    assert not [k for k in out if k.startswith("paquete/figuras/")]


def test_proyecto_antiguo_con_huerfanos_y_reabierto(win, tmp_path):
    """Como guardaba M03 tras quitar un registro (resultados huérfanos y nombre de proyecto heredado)."""
    from efanalyzer.io.project_io import save_project
    ids = _setup(win, tmp_path)
    p = win.project
    p.name = f"SINTETICO_{GONE}"  # nombre heredado del primer archivo, como en el caso de Isac
    p.results.pop("nombre_proyecto_desde_registro", None)  # M03 no guardaba de dónde venía el nombre
    gone_rec = p.recording(ids[GONE])
    p.recordings = [r for r in p.recordings if r.id != ids[GONE]]
    p.markers = [m for m in p.markers if m.recording_id != ids[GONE]]
    p.regions = [r for r in p.regions if r.recording_id != ids[GONE]]
    p.derived = [d for d in p.derived if d.recording_id != ids[GONE]]
    # misma entrada de bitácora que escribía remove_recording de M03 (sin purgar resultados)
    p.add_log("quitar_registro", recording_id=ids[GONE], name=gone_rec.name, source=gone_rec.source.path)
    path = save_project(p, str(tmp_path / "antiguo.efproj"))
    win.project.dirty = False
    win.open_project(path)
    assert any(ids[GONE] in k for k in win.project.results["ecg_por_registro"])  # el huérfano sigue en el archivo
    win.rec_id = ids[KEPT]
    win.refresh_all()
    out = export_all(win, tmp_path / "salidas")
    # R1: el título heredado de un registro quitado tampoco sale (la bitácora de M03 registra su nombre)
    bad = [name for name, f in out.items() if GONE in file_text(f) or ids[GONE] in file_text(f)]
    assert not bad, bad
    assert win.export_scope()["resultados_omitidos"]["ecg_por_registro"] == 1


def test_exclusion_sobrevive_a_guardar_y_reabrir(win, tmp_path):
    ids = _setup(win, tmp_path)
    win.set_recording_in_outputs(ids[GONE], False)
    path = str(tmp_path / "con_exclusion.efproj")
    win.project.path = path
    from efanalyzer.io.project_io import save_project
    save_project(win.project, path)
    win.project.dirty = False
    win.open_project(path)
    from efanalyzer.core.scope import excluded_ids
    assert excluded_ids(win.project.results) == {ids[GONE]}
    win.rec_id = ids[KEPT]
    win.refresh_all()
    out = export_all(win, tmp_path / "salidas")
    check_outputs(win, out, ids[GONE], (ids[KEPT], ids[KEPT2]), "reabierto", allow_id_in_scope=True)
    _pdf_checks(out, expect_images=True)


def test_ocultar_canal_no_cambia_lo_exportado(win, tmp_path):
    ids = _setup(win, tmp_path)
    before = win.measurement_tables()
    rec = win.current_recording()
    for c in rec.channels:
        win.hidden.add(f"orig:{c.id}")
    win.refresh_view()
    after = win.measurement_tables()
    assert {k: len(v) for k, v in before.items()} == {k: len(v) for k, v in after.items()}
    assert ids[KEPT] in {r["registro_id"] for r in after["ecg"]}


def test_pdf_atomico_si_falla_el_motor(win, tmp_path, monkeypatch):
    _setup(win, tmp_path)
    dst = tmp_path / "informe.pdf"
    dst.write_bytes(b"%PDF-anterior")
    import efanalyzer.io.report as R

    def broken(html_text, path, *a, **k):
        with open(path, "wb") as f:
            f.write(b"%PDF-1.4 a medias")
        raise RuntimeError("fallo simulado del motor PDF")
    monkeypatch.setattr(R, "report_to_pdf", broken)
    with pytest.raises(RuntimeError):
        win.export_report(str(dst), anonymize=False)
    assert dst.read_bytes() == b"%PDF-anterior"
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith(".senalidor_tmp")) == []


def test_dialogo_de_alcance_antes_de_exportar(win, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    ids = _setup(win, tmp_path)
    win.set_recording_in_outputs(ids[GONE], False)
    monkeypatch.setattr(type(win), "interactive", lambda self: True)
    seen = {}

    def fake_exec(box, choice):
        seen["texto"], seen["detalle"] = box.text(), box.detailedText()
        btn = [b for b in box.buttons() if b.text() == choice][0]
        btn.click()
        return 0
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", lambda box: fake_exec(box, "Cancelar"))
    dst = tmp_path / "cancelado.pdf"
    assert win.export_report(str(dst), anonymize=False) is None and not dst.exists()
    assert KEPT in seen["texto"] and KEPT2 in seen["texto"] and "Quedan fuera 1" in seen["texto"]
    assert f"ECG_{KEPT}" in seen["detalle"]  # canales del alcance
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", lambda box: fake_exec(box, "Exportar"))
    assert win.export_report(str(dst), anonymize=False) == str(dst) and dst.exists()
    assert win.export_lab_sheet(str(tmp_path / "h.xlsx"), mapping={}) is not None


def test_centro_de_exportacion_seleccion_con_nombres_duplicados(win, tmp_path):
    """Defecto R1: «selección» comparaba por nombre de registro y tiempo; dos importaciones del mismo archivo se
    llaman igual y tienen los mismos tiempos, así que se exportaban filas de los dos registros."""
    from efanalyzer.gui.export_center import ExportCenterDialog
    from efanalyzer.io import importers as I
    path = _write(tmp_path, KEPT, 7)
    a, b = I.import_file(path), I.import_file(path)
    for r in a + b:
        r.experiment.update(especie="raton")
    win.add_recordings(a)
    win.add_recordings(b)
    for r in (a[0], b[0]):
        win.rec_id = r.id
        win.refresh_all()
        win.auto_analyze(show=False, ask_species=False)
    win.tbl_ecg.selectRow(2)
    dlg = ExportCenterDialog(win, "ecg")
    dlg.scope.setCurrentIndex(dlg.scope.findData("seleccion"))
    rows = dlg.selected_rows()
    dlg.close()
    assert rows and {r["registro_id"] for r in rows} == {b[0].id}, {r["registro_id"] for r in rows}


def test_figuras_representativas_no_salen_de_un_registro_excluido(win, tmp_path):
    """El último resultado medido (del que salen las figuras de evento/latido representativo) es del registro que
    luego se excluye; el registro activo está incluido.

    P02-R1 (UX-FIG): hasta P02 la aserción era «0 figuras», porque la figura solo se dibujaba si el último cálculo
    era del registro activo; eso protegía del excluido pero omitía la figura del registro activo e incluido. Ahora la
    figura sale del resultado del registro activo (KEPT): se exige que exista y que ninguna sea del excluido."""
    ids = _setup(win, tmp_path)
    win.rec_id = ids[GONE]
    win.refresh_all()
    win.auto_analyze(show=False, ask_species=False)  # último resultado medido: GONE
    win.rec_id = ids[KEPT]
    win.refresh_all()
    win.set_recording_in_outputs(ids[GONE], False)
    assert win.project.results["ecg"]["recording_id"] == ids[GONE]
    p = win.export_report(str(tmp_path / "informe.html"), anonymize=False)
    html = open(p, encoding="utf-8").read()
    caps = re.findall(r'<img alt="evento"[^>]*>\s*<p><small>(.*?)</small></p>', html, flags=re.S)
    assert caps, "falta la figura representativa del registro activo e incluido"
    assert all(ids[KEPT] in c and ids[GONE] not in c and GONE not in c for c in caps), caps
    assert GONE not in html.split("Bitácora")[0]


def test_centro_de_exportacion_texto_xlsx_con_excluido(win, tmp_path, monkeypatch):
    """Formatos de texto del centro de exportación (CSV, CSV español, tabulado, tabulado Windows-1252) y su XLSX.
    Windows-1252 no admite «Σ» (tablas de evocados): el programa debe negarse con un mensaje y sin archivo."""
    from PySide6 import QtWidgets
    from efanalyzer.gui.export_center import ExportCenterDialog
    msgs = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical", lambda *a, **k: msgs.append(a[2]))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: msgs.append(a[2]))
    ids = _setup(win, tmp_path)
    win.set_recording_in_outputs(ids[GONE], False)
    out = {}
    for table in ("ecg", "evocados", "regiones"):
        dlg = ExportCenterDialog(win, table)
        for fmt in ("csv", "csv_es", "tab", "tab_ansi", "xlsx"):
            dlg.fmt.setCurrentIndex(dlg.fmt.findData(fmt))
            dlg.scope.setCurrentIndex(dlg.scope.findData("todo"))
            target = tmp_path / f"centro_{table}_{fmt}"
            files = dlg.export(str(target))
            if not files:
                assert fmt == "tab_ansi" and msgs and "cp1252" in msgs[-1], (table, fmt, msgs[-1:])
                assert not [p for p in tmp_path.iterdir() if p.name.startswith(target.name)], "archivo a medias"
                continue
            for f in files:
                out[f"{table}_{os.path.basename(f)}"] = f
        dlg.close()
    for name, f in out.items():
        raw = open(f, "rb").read()
        t = file_text(f) if f.endswith(".xlsx") else raw.decode("utf-8", errors="replace") + raw.decode("cp1252", errors="replace")
        assert GONE not in t and not [ln for ln in t.splitlines() if ids[GONE] in ln and "excluid" not in ln], name
        if "ecg" in name and not f.endswith(".xlsx"):
            assert KEPT in t and KEPT2 in t, name
