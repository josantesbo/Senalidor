"""S100 (S1, P0, puertas G1 y G2): cada exportación contiene exactamente los registros elegidos, por identificador.

Queja de Isac: con varios registros abiertos no había forma clara de elegir cuál exportar; el nombre propuesto y el
título eran los del primer archivo importado. Defecto hallado en la auditoría de S100: la parte «mediciones» de la
exportación de texto leía `project.results` entero (entraban registros excluidos y resultados huérfanos, sin
`registro_id`). Solo datos SINTÉTICOS generados aquí; nombres ficticios.
"""

import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def dialogs(monkeypatch):
    from PySide6 import QtWidgets
    seen = []
    MB = QtWidgets.QMessageBox

    def fake(kind, ret):
        def f(*a, **k):
            seen.append((kind, " ".join(str(x) for x in a[1:3])))
            return ret
        return f
    monkeypatch.setattr(MB, "information", staticmethod(fake("information", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "warning", staticmethod(fake("warning", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "critical", staticmethod(fake("critical", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "question", staticmethod(fake("question", MB.StandardButton.Yes)))
    return seen


@pytest.fixture
def win(app, tmp_path, monkeypatch, dialogs):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _write(tmp_path, tag, hr, seed, dur=6.0, two_leads=False):
    fs = 1000.0
    _, e, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr, species="rata", noise_sd=0.005, seed=seed)
    chans, units = {"ECG": e}, {"ECG": "mV"}
    if two_leads:
        _, e2, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr * 1.25, species="rata", noise_sd=0.005, seed=seed + 7)
        chans["ECG2"], units["ECG2"] = e2, "mV"
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), np.arange(e.size) / fs, chans, units, fs)
    return str(p)


def _add(win, path, name=None):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment["especie"] = "rata"
        if name:
            r.name = name
    win.add_recordings(recs)
    return recs[0].id


def _compute(win, rid, channel_name=None):
    win.rec_id = rid
    win.refresh_all(reset_view=True)
    if channel_name:
        idx = win.ecg.sig.findText(channel_name, flags=__import__("PySide6").QtCore.Qt.MatchFlag.MatchStartsWith)
        assert idx >= 0, channel_name
        win.ecg.sig.setCurrentIndex(idx)
    win.ecg.detect()
    win.ecg.compute(silent=True)


def _project(win, tmp_path, n=2, same_name=False):
    ids = []
    for i in range(n):
        p = _write(tmp_path, f"R{i}", 300 + 30 * i, seed=10 + i)
        ids.append(_add(win, p, name="RATA_X" if same_name else None))
    for rid in ids:
        _compute(win, rid)
    return ids


def _ids_in_tables(tables):
    out = set()
    for rows in tables.values():
        for r in rows:
            if r.get("registro_id"):
                out.add(r["registro_id"])
    return out


# --------------------------------------------------------------------------- defecto (rojo en P02-R1)
def test_texto_mediciones_respeta_exclusion_y_lleva_registro_id(win, tmp_path):
    """Rojo en P02-R1: la exportación de texto escribía las mediciones del registro excluido."""
    from efanalyzer.gui.export_dialog import run_text_export
    a, b = _project(win, tmp_path, 2)
    win.set_recording_in_outputs(b, False)  # B excluido de informes y exportaciones
    win.rec_id = a
    files = run_text_export(win, str(tmp_path / "salida"), {"contenido": ["mediciones"], "perfil": "csv",
                                                              "intervalo": "completo", "cifras": 10})
    ecg = [f for f in files if f.endswith("_ecg.csv")]
    assert ecg, files
    lines = open(ecg[0], encoding="utf-8-sig").read().splitlines()
    # la cabecera de metadatos («# …») cita el id del excluido a propósito (U01: solo el id, nunca el nombre)
    data = [ln for ln in lines if not ln.startswith("#")]
    name_b = win.project.recording(b).name
    assert not any(b in ln or name_b in ln for ln in data), "el registro excluido no puede aparecer en los datos"
    assert sum(a in ln for ln in data) >= 5, "cada fila debe llevar el identificador del registro"


# --------------------------------------------------------------------------- selección explícita
def test_registro_actual_exporta_solo_ese(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    a, b = _project(win, tmp_path, 2)
    win.rec_id = b
    with win.exporting(ExportSelection(mode="actual")) as sel:
        assert sel.recording_ids == (b,)
        assert [r.id for r in win.export_view().recordings] == [b]
        assert _ids_in_tables(win.measurement_tables()) == {b}
    # fuera del contexto vuelve al alcance general
    assert {r.id for r in win.export_view().recordings} == {a, b}


def test_cinco_registros_homonimos_seleccion_exacta(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    ids = _project(win, tmp_path, 5, same_name=True)
    pick = (ids[1], ids[3])
    win.rec_id = ids[0]
    with win.exporting(ExportSelection(mode="seleccionados", recording_ids=pick)) as sel:
        assert sel.recording_ids == pick
        assert _ids_in_tables(win.measurement_tables()) == set(pick)
        # nombres repetidos: el nombre propuesto lleva el id para no confundir archivos
    with win.exporting(ExportSelection(mode="seleccionados", recording_ids=(ids[2],))):
        base = win.export_basename("mediciones")
        assert ids[2] in base and base.startswith("RATA_X")


def test_todos_excluye_los_excluidos_y_rechaza_seleccionarlos(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection, SelectionError
    ids = _project(win, tmp_path, 3)
    win.set_recording_in_outputs(ids[1], False)
    with win.exporting(ExportSelection(mode="todos")) as sel:
        assert sel.recording_ids == (ids[0], ids[2])
    with pytest.raises(SelectionError):
        with win.exporting(ExportSelection(mode="seleccionados", recording_ids=(ids[1],))):
            pass
    with pytest.raises(SelectionError):
        with win.exporting(ExportSelection(mode="seleccionados", recording_ids=("rec_inexistente",))):
            pass


def test_nombre_propuesto_no_es_el_del_primer_archivo(win, tmp_path):
    """Con dos registros y el segundo activo, el nombre propuesto para exportar el registro actual es el suyo."""
    from efanalyzer.core.selection import ExportSelection
    a, b = _project(win, tmp_path, 2)
    name_b = win.project.recording(b).name
    win.rec_id = b
    with win.exporting(ExportSelection(mode="actual")):
        assert win.export_basename("informe").startswith(name_b)
    with win.exporting(ExportSelection(mode="todos")):
        assert "2_registros" in win.export_basename("informe")


def test_alternancia_a_b_a_y_guardar_reabrir(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.io.project_io import load_project
    a, b = _project(win, tmp_path, 2)
    for rid in (a, b, a):
        win.rec_id = rid
        win.refresh_all()
        with win.exporting(ExportSelection(mode="actual")):
            assert _ids_in_tables(win.measurement_tables()) == {rid}
    path = str(tmp_path / "p.efproj")
    win.project.path = path
    assert win.save_project()
    pr = load_project(path)
    assert [r.id for r in pr.recordings] == [a, b]  # ids estables tras guardar y abrir
    win._load(pr)
    win.rec_id = b
    with win.exporting(ExportSelection(mode="seleccionados", recording_ids=(b,))):
        assert _ids_in_tables(win.measurement_tables()) == {b}


def test_canales_seleccionados(win, tmp_path):
    """Registro con dos derivaciones y ECG calculado en las dos: elegir solo ECG2 deja fuera el resultado de ECG."""
    from efanalyzer.core.selection import ExportSelection
    p = _write(tmp_path, "DOS", 320, seed=3, two_leads=True)
    rid = _add(win, p)
    _compute(win, rid, "ECG2")
    _compute(win, rid, "ECG")
    rec = win.project.recording(rid)
    ch2 = next(c for c in rec.channels if c.name.startswith("ECG2"))
    with win.exporting(ExportSelection(mode="actual", channels={rid: (f"orig:{ch2.id}",)})):
        view = win.export_view()
        assert [c.id for c in view.recordings[0].channels] == [ch2.id]
        per = view.results.get("ecg_por_registro") or {}
        assert per and all(r.get("senal_clave") == f"orig:{ch2.id}" for r in per.values())


def test_resumen_previo():
    from efanalyzer.core.model import Channel, Project, Recording
    from efanalyzer.core.selection import ExportSelection, summary_text
    P = Project()
    for i in range(3):
        P.recordings.append(Recording(f"rec_{i:010d}", f"R{i}", 1000.0, 0.0,
                                      [Channel(f"ch_{i}_{j}", f"C{j}", "mV", np.zeros(10)) for j in range(i + 1)]))
    sel = ExportSelection(mode="seleccionados", recording_ids=tuple(r.id for r in P.recordings))
    txt = summary_text(P, sel, available_modules=("ecg", "hrv", "calidad", "anotaciones"))
    assert txt == "Se exportarán 3 registros, 6 canales y 4 módulos de análisis."
    one = ExportSelection(mode="actual", recording_ids=("rec_0000000000",), modules=("ecg",))
    assert summary_text(P, one) == "Se exportará 1 registro, 1 canal y 1 módulo de análisis."


def test_periodo_filtra_filas():
    from efanalyzer.core.selection import filter_rows_by_period
    rows = [{"t_R_s": {"valor": t, "unidad": "s", "estado": "automatica", "nota": ""}} for t in (0.5, 1.5, 2.5)]
    rows.append({"t_R_s": {"valor": None, "unidad": "s", "estado": "no_disponible", "nota": ""}})
    assert [r["t_R_s"]["valor"] for r in filter_rows_by_period(rows, (1.0, 3.0))] == [1.5, 2.5]
    assert len(filter_rows_by_period(rows, None)) == 4
