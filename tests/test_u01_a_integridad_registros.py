"""U01 (fase 1, puerta GA): un registro quitado del proyecto no debe aparecer en ninguna salida.

Reproduce el informe del laboratorio: con dos registros abiertos, quitar uno y exportar hacía que el informe
siguiera mostrando las mediciones del registro quitado. Solo datos SINTÉTICOS generados aquí, con nombres
ficticios (ALFAQX / BETAZW) que no pueden aparecer por casualidad en el texto del programa.
"""
import os

import openpyxl
import pytest

from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt

GONE = "ALFAQX"   # marcador del registro que se quita
KEPT = "BETAZW"   # marcador del registro que se conserva


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _write(tmp_path, tag, hr, seed):
    fs = 2000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=6.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                   amps_pos=(1, 0.8, 1.2, 1, 1), amps_neg=(-1, -0.8, -1.2, -1, -1),
                                   noise_sd=0.005, seed=seed)
    _, e, _ = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=hr, noise_sd=0.005, seed=seed)
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    return str(p)


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


@pytest.fixture
def two_analyzed(win, tmp_path):
    """Dos registros analizados por completo (evocados + ECG); devuelve (ventana, id quitado, id conservado)."""
    from efanalyzer.io import importers as I
    ids = {}
    for tag, hr, seed, sp in ((GONE, 300.0, 1, "rata"), (KEPT, 420.0, 2, "raton")):
        recs = I.import_file(_write(tmp_path, tag, hr, seed))
        for r in recs:
            r.experiment.update(especie=sp, animal_id=f"ANIMAL-{tag}", notas=f"nota {tag}")
        win.add_recordings(recs)
        ids[tag] = recs[0].id
    for tag in (GONE, KEPT):
        win.rec_id = ids[tag]
        win.refresh_all()
        win.auto_analyze(show=False, ask_species=False)
    res = win.project.results
    regs = {r.get("recording_id") for r in (res.get("ecg_por_registro") or {}).values()}
    assert regs == set(ids.values()), "precondición: los dos registros tienen resultados ECG"
    return win, ids[GONE], ids[KEPT]


def _strings(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)
    elif obj is not None:
        yield str(obj)


def _leaks(obj, needle=GONE):
    return [s for s in _strings(obj) if needle in s]


def _file_text(path):
    if path.lower().endswith(".xlsx"):
        wb = openpyxl.load_workbook(path, read_only=True)
        out = []
        for ws in wb.worksheets:
            out.append(ws.title)
            for row in ws.iter_rows(values_only=True):
                out += [str(c) for c in row if c is not None]
        wb.close()
        return "\n".join(out)
    if path.lower().endswith((".png", ".pdf")):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _report_body(html):
    """Informe sin la bitácora (la bitácora es el historial del proyecto y registra legítimamente la retirada)."""
    i = html.find("<h2>Bitácora")
    return html if i < 0 else html[:i]


def test_quitar_registro_no_deja_resultados_en_el_proyecto(two_analyzed):
    win, gone, kept = two_analyzed
    win.remove_recording(gone)
    res = win.project.results
    assert not _leaks(res, gone), f"resultados del registro quitado: {_leaks(res, gone)[:5]}"
    assert not _leaks(res), f"nombre del registro quitado en resultados: {_leaks(res)[:5]}"
    # lo del registro conservado sigue intacto
    assert any(r.get("recording_id") == kept for r in res["ecg_por_registro"].values())
    assert any(r.get("recording_id") == kept for r in res["evocados_por_senal"].values())


def test_quitar_registro_tablas_resumen_y_trazabilidad(two_analyzed):
    win, gone, kept = two_analyzed
    win.remove_recording(gone)
    tables = win.measurement_tables()
    assert tables.get("ecg") and tables.get("evocados")
    assert not _leaks(tables), _leaks(tables)[:5]
    assert not _leaks(win._export_summary())
    assert not _leaks(win.export_extras()["parameters"])
    assert not _leaks(win.group_summary_rows())
    assert KEPT in "".join(_strings(tables))


def test_quitar_registro_informes_completo_y_breve(two_analyzed):
    from efanalyzer.io.report import build_brief_report, build_report
    win, gone, kept = two_analyzed
    win.remove_recording(gone)
    for anon in (False, True):
        full = build_report(win.project, None, [], anonymize=anon)
        brief = build_brief_report(win.project, None, anonymize=anon)
        assert GONE not in _report_body(full), f"informe completo (seudonimizado={anon})"
        assert GONE not in brief, f"informe breve (seudonimizado={anon})"
        assert gone not in _report_body(full) and gone not in brief
    assert KEPT in build_brief_report(win.project, None, anonymize=False)


def test_quitar_registro_archivos_exportados(two_analyzed, tmp_path):
    win, gone, kept = two_analyzed
    win.remove_recording(gone)
    out = tmp_path / "salidas"
    out.mkdir()
    files = []
    files += win.write_measurements(str(out / "m.xlsx"), win.measurement_tables()) or []
    files += win.write_measurements(str(out / "m.csv"), win.measurement_tables()) or []
    files.append(win.export_report(str(out / "informe.html"), anonymize=False))
    files.append(win.export_brief_report(str(out / "breve.html"), anonymize=False))
    pkg = win.export_publication_package(str(out / "paquete"), anonymize=False)
    files += [os.path.join(pkg["carpeta"], f) for f in pkg["archivos"]]
    files.append(win.export_lab_sheet(str(out / "hoja.xlsx"), mapping={}))
    bad = []
    for f in files:
        txt = _file_text(f)
        if f.endswith("informe.html"):
            txt = _report_body(txt)
        if GONE in txt or gone in txt:
            bad.append(os.path.basename(f))
    assert not bad, f"archivos con el registro quitado: {bad}"


def test_excluir_del_informe_conserva_datos_y_vuelve_a_incluir(two_analyzed, tmp_path):
    win, gone, kept = two_analyzed
    n_res = len(win.project.results["ecg_por_registro"])
    win.set_recording_in_outputs(gone, False)
    # nada se borra: el registro y sus resultados siguen en el proyecto
    assert gone in {r.id for r in win.project.recordings}
    assert len(win.project.results["ecg_por_registro"]) == n_res
    scope = win.export_scope()
    assert [x["registro_id"] for x in scope["incluidos"]] == [kept]
    assert [x["registro_id"] for x in scope["excluidos_del_informe"]] == [gone]
    tables = win.measurement_tables()
    assert not _leaks(tables) and not _leaks(win._export_summary())
    assert not _leaks(win.export_extras()["parameters"])
    from efanalyzer.io.report import build_brief_report, build_report
    v = win.export_view()
    assert GONE not in _report_body(build_report(v, None, [], anonymize=False))
    assert GONE not in build_brief_report(v, None, anonymize=False)
    # en las tablas, el excluido solo figura por su id en la lista de alcance (trazabilidad), nunca su nombre
    # ni filas de mediciones
    out = win.write_measurements(str(tmp_path / "x.csv"), win.measurement_tables())
    assert not [f for f in out if GONE in _file_text(f)]
    for f in out:
        lines = [ln for ln in _file_text(f).splitlines() if gone in ln]
        assert all("excluid" in ln for ln in lines), (os.path.basename(f), lines[:3])
    win.set_recording_in_outputs(gone, True)
    tables = win.measurement_tables()
    assert {r["registro_id"] for r in tables["ecg"]} == {gone, kept}


def test_proyecto_antiguo_con_resultados_huerfanos_no_los_exporta(two_analyzed, tmp_path):
    """Proyecto guardado por M03 tras quitar un registro: los resultados huérfanos siguen en el archivo."""
    from efanalyzer.io.project_io import save_project
    from efanalyzer.io.report import build_brief_report, build_report
    win, gone, kept = two_analyzed
    p = win.project
    # quitar como lo hacía M03 (sin purgar resultados)
    p.recordings = [r for r in p.recordings if r.id != gone]
    p.markers = [m for m in p.markers if m.recording_id != gone]
    p.regions = [r for r in p.regions if r.recording_id != gone]
    p.derived = [d for d in p.derived if d.recording_id != gone]
    path = save_project(p, str(tmp_path / "antiguo.efproj"))
    win.project.dirty = False
    win.open_project(path)
    assert any(gone in k for k in win.project.results["ecg_por_registro"])  # el huérfano sigue en el archivo
    assert not _leaks(win.measurement_tables(), gone)
    assert not _leaks(win._export_summary(), gone)
    assert win.export_scope()["resultados_omitidos"].get("ecg_por_registro") == 1
    assert gone not in build_report(win.export_view(), None, [], anonymize=False)
    assert gone not in build_brief_report(win.export_view(), None, anonymize=False)


def test_guardar_y_reabrir_tras_quitar_sin_huerfanos(two_analyzed, tmp_path):
    from efanalyzer.io.project_io import load_project, save_project
    win, gone, kept = two_analyzed
    win.remove_recording(gone)
    assert GONE not in win.project.name  # el proyecto tomaba el nombre del primer archivo importado
    path = save_project(win.project, str(tmp_path / "tras_quitar.efproj"))
    p2 = load_project(path)
    assert not _leaks(p2.results, gone) and not _leaks(p2.results)
    assert [r.id for r in p2.recordings] == [kept]


def test_nombres_duplicados_se_distinguen_por_id(win, tmp_path):
    from efanalyzer.io import importers as I
    path = _write(tmp_path, "MISMO", 300.0, 3)
    a = I.import_file(path)
    b = I.import_file(path)
    for r in a + b:
        r.experiment.update(especie="rata")
    win.add_recordings(a)
    win.add_recordings(b)
    assert a[0].name == b[0].name and a[0].id != b[0].id
    for r in (a[0], b[0]):
        win.rec_id = r.id
        win.refresh_all()
        win.auto_analyze(show=False, ask_species=False)
    ecg = win.measurement_tables()["ecg"]
    assert {row["registro_id"] for row in ecg} == {a[0].id, b[0].id}
    win.remove_recording(a[0].id)
    ecg = win.measurement_tables()["ecg"]
    assert {row["registro_id"] for row in ecg} == {b[0].id}


def test_control_de_calidad_solo_del_registro_revisado(two_analyzed):
    from efanalyzer.gui.profiles_qc import run_quality
    win, gone, kept = two_analyzed
    win.rec_id = kept
    win.refresh_all()
    findings = run_quality(win)
    assert not [f for f in findings if GONE in str(f)]
    assert win.project.results["control_calidad"]["recording_id"] == kept


def test_regiones_identifican_su_registro(two_analyzed):
    win, gone, kept = two_analyzed
    for rid in (gone, kept):
        win.rec_id = rid
        win.refresh_all()
        win.view.set_x_range(1.0, 2.0)
        win.new_region("analisis")
        win.regions_panel.measure(region_id=win.project.regions[-1].id)
    rows = win.project.results["regiones"]["filas"]
    assert {r["recording_id"] for r in rows} == {gone, kept}
    win.remove_recording(gone)
    assert {r["recording_id"] for r in win.project.results["regiones"]["filas"]} == {kept}
    assert {r["recording_id"] for r in win.measurement_tables()["regiones"]} == {kept}


def test_exportacion_determinista_a_igual_entrada(two_analyzed, tmp_path):
    win, gone, kept = two_analyzed
    a = win.write_measurements(str(tmp_path / "a.csv"), win.measurement_tables())
    b = win.write_measurements(str(tmp_path / "b.csv"), win.measurement_tables())
    checked = 0
    for fa, fb in zip(sorted(a), sorted(b)):
        if fa.endswith(("_ecg.csv", "_evocados.csv", "_ecg_disponibilidad.csv")):
            # 1.2.1: la línea «# fecha» lleva los segundos de la exportación; si las dos exportaciones cruzan un
            # cambio de segundo difiere y la prueba fallaba de forma intermitente. Todo lo demás, byte a byte.
            def _sin_fecha(path):
                return b"\n".join(ln for ln in open(path, "rb").read().split(b"\n") if not ln.startswith(b"# fecha,"))
            assert _sin_fecha(fa) == _sin_fecha(fb), os.path.basename(fa)
            checked += 1
    assert checked >= 2
    assert win.export_scope()["huella_alcance"] == win.export_scope()["huella_alcance"]
