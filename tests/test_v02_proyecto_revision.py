"""V02: estado «cambios sin guardar» y navegación Ctrl+← / Ctrl+→. Datos SINTÉTICOS.

A. Un proyecto nuevo y vacío no debe quedar como modificado; los cambios reales sí deben avisar siempre.
B. Ctrl+→ recorre los latidos con RR atípico: su nombre y su ayuda deben decirlo y remitir a la Bandeja de
   revisión para el resto de lo pendiente. Visitar un latido no cambia su estado ni los resultados.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6 import QtCore, QtWidgets  # noqa: E402


@pytest.fixture
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def ecg_file(tmp_path):
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    t, e, _ = synthetic_ecg(fs=1000.0, duration=8.0, hr_bpm=72.0, species="humano", noise_sd=0.002)
    p = tmp_path / "SINTETICO_ecg.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    return str(p)


class Prompts:
    """Sustituye la pregunta «¿Guardar los cambios?» y cuenta cuántas veces se hace."""

    def __init__(self, monkeypatch, answer=QtWidgets.QMessageBox.StandardButton.Cancel):
        self.calls = 0
        self.answer = answer

        def question(*a, **k):
            self.calls += 1
            return self.answer
        monkeypatch.setattr(QtWidgets.QMessageBox, "question", question)


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Proyecto V02", True))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.project.dirty = False
    w.close()


def saved_project(w, ecg_file, tmp_path, monkeypatch, name="SINTETICO_v02.efproj"):
    from efanalyzer.io import importers as I
    path = str(tmp_path / name)
    w.add_recordings(I.import_file(ecg_file))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (path, ""))
    assert w.save_project(as_new=True)
    return path


# ============================================================================ A. cambios sin guardar
def test_ventana_recien_abierta_sin_cambios(win):
    assert not win.project.dirty and "*" not in win.windowTitle()


def test_proyecto_nuevo_vacio_no_queda_modificado(win, ecg_file, tmp_path, monkeypatch):
    """Antes: «Proyecto V02 *» y al abrir otro proyecto preguntaba si guardar el proyecto vacío."""
    path = saved_project(win, ecg_file, tmp_path, monkeypatch)
    win.new_project()
    assert win.project.name == "Proyecto V02" and not win.project.recordings
    assert not win.project.dirty and "*" not in win.windowTitle()
    assert any(e.action == "nuevo_proyecto" for e in win.project.log)  # la bitácora sigue registrándolo
    asked = Prompts(monkeypatch)
    win.open_project(path)
    assert asked.calls == 0 and len(win.project.recordings) == 1


def test_navegacion_y_seleccion_no_modifican(win, ecg_file, tmp_path, monkeypatch):
    path = saved_project(win, ecg_file, tmp_path, monkeypatch)
    win.open_project(path)
    assert not win.project.dirty
    for key in win.ws_actions:
        win.set_workspace(key)
    win.set_workspace("ecg")
    win.view.zoom_x(0.5)
    win.view.view_all()
    for i in range(win.res_tabs.count()):
        win.res_tabs.setCurrentIndex(i)
    for i in range(win.right_tabs.count()):
        win.right_tabs.setCurrentIndex(i)
    win.rec_combo.setCurrentIndex(0)
    win.goto_review(+1)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))  # elegir, sin calcular
    assert not win.project.dirty and "*" not in win.windowTitle()
    asked = Prompts(monkeypatch)
    win.new_project()
    assert asked.calls == 0


@pytest.mark.parametrize("accion", ["importar", "derivado", "analisis", "marcador", "nuevo_con_registro"])
def test_cambios_reales_siempre_avisan(win, ecg_file, tmp_path, monkeypatch, accion):
    """Con cambios reales, abrir otro proyecto, crear uno nuevo o cerrar preguntan; «Cancelar» conserva todo."""
    from efanalyzer.io import importers as I
    path = saved_project(win, ecg_file, tmp_path, monkeypatch)
    win.open_project(path)
    assert not win.project.dirty
    rec = win.current_recording()
    okey = f"orig:{rec.channels[0].id}"
    if accion == "importar":
        win.add_recordings(I.import_file(ecg_file))
    elif accion == "derivado":
        win.create_derived(okey, "notch", {"freq_hz": 60.0, "q": 30.0, "harmonics": 1})
    elif accion == "analisis":
        win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
        win.ecg.detect()
    elif accion == "marcador":
        win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
        win.ecg.detect()
        assert win.save_project()
        assert not win.project.dirty
        m = next(m for m in win.project.markers if m.kind == "R")
        win._on_marker_moved(m.id, m.time + 0.002)
        assert m.origin == "corregido"
    elif accion == "nuevo_con_registro":
        win.new_project()
        assert not win.project.dirty
        win.add_recordings(I.import_file(ecg_file))
    assert win.project.dirty and "*" in win.windowTitle()
    snapshot = (len(win.project.recordings), len(win.project.derived), len(win.project.markers))
    asked = Prompts(monkeypatch)  # el usuario pulsa «Cancelar»
    win.open_project(path)
    win.new_project()
    ev = QtCore.QEvent(QtCore.QEvent.Type.Close)
    from PySide6 import QtGui
    ev = QtGui.QCloseEvent()
    win.closeEvent(ev)
    assert asked.calls == 3 and not ev.isAccepted()
    assert win.project.dirty
    assert (len(win.project.recordings), len(win.project.derived), len(win.project.markers)) == snapshot


def test_guardar_guardar_como_cerrar_y_abrir(win, ecg_file, tmp_path, monkeypatch):
    path = saved_project(win, ecg_file, tmp_path, monkeypatch)
    assert not win.project.dirty and "*" not in win.windowTitle()
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
    win.ecg.detect()
    assert win.project.dirty
    assert win.save_project()  # «Guardar»: misma ruta, sin diálogo
    assert not win.project.dirty and win.project.path == path
    win.ecg.twave()
    other = str(tmp_path / "SINTETICO_v02_copia.efproj")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (other, ""))
    assert win.save_project(as_new=True)  # «Guardar como»
    assert not win.project.dirty and win.project.path == other
    rows = [dict(r) for r in win.project.results["ecg"]["filas"]]
    asked = Prompts(monkeypatch)
    from PySide6 import QtGui
    ev = QtGui.QCloseEvent()
    win.closeEvent(ev)  # sin cambios: cierra sin preguntar
    assert ev.isAccepted() and asked.calls == 0
    win.open_project(path)
    assert not win.project.dirty and "twave" not in str(win.project.log[-1].action)
    win.open_project(other)
    assert not win.project.dirty and win.project.results["ecg"]["filas"] == rows and asked.calls == 0


def test_proyecto_recuperado_sigue_con_cambios_pendientes(win, ecg_file, tmp_path, monkeypatch):
    """Una copia de recuperación contiene trabajo sin guardar: debe abrirse como modificada y avisar."""
    from efanalyzer.io import project_io as P
    saved_project(win, ecg_file, tmp_path, monkeypatch)
    win.ecg.preset.setCurrentIndex(win.ecg.preset.findData("humano"))
    win.ecg.detect()
    n = len(win.project.results["ecg"]["filas"])
    rp = P.autosave(win.project, str(tmp_path / "recuperacion"))
    win.project.dirty = False
    win.new_project()
    assert win.open_recovery(rp)
    assert win.project.dirty and "*" in win.windowTitle()
    assert len(win.project.results["ecg"]["filas"]) == n
    asked = Prompts(monkeypatch)
    win.new_project()
    assert asked.calls == 1 and win.project.dirty


# ============================================================================ B. Ctrl+← / Ctrl+→
def _pausa_file(tmp_path):
    """ECG sintético con un latido quitado: el RR siguiente es ~2× la mediana (un RR atípico)."""
    from efanalyzer.synthetic.generators import add_gaussian, synthetic_ecg, write_labchart_txt
    fs = 2000.0
    t, e, tr = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=300.0, noise_sd=0.005)
    r_del = tr["r_times_s"][10]
    for dt, sg, a in ((-0.035, 0.004, 0.10), (-0.006, 0.0018, -0.12), (0.0, 0.0025, 1.0),
                      (0.006, 0.0018, -0.30), (0.035, 0.007, 0.25)):
        add_gaussian(e, fs, r_del + dt, sg, -a)
    p = tmp_path / "SINTETICO_pausa.txt"
    write_labchart_txt(str(p), t, {"ECG": e}, {"ECG": "mV"}, fs)
    return str(p)


def test_nombres_de_ctrl_flecha_dicen_rr_atipico(win):
    """Antes: el menú decía «Siguiente latido a revisar» y el flujo «Revise los marcadores (Ctrl+→ …)»."""
    acts = {a.shortcut().toString(): a for a in win.findChildren(type(win.a_undo)) if not a.shortcut().isEmpty()}
    nxt, prev = acts["Ctrl+Right"], acts["Ctrl+Left"]
    assert "RR atípico" in nxt.text() and "RR atípico" in prev.text()
    assert "a revisar" not in nxt.text() and "a revisar" not in prev.text()
    assert "Bandeja de revisión" in nxt.toolTip()
    flow = next(lb.text() for lb in win.ecg.findChildren(QtWidgets.QLabel) if "Flujo de trabajo" in lb.text())
    assert "Revise los marcadores (Ctrl+→" not in flow
    assert "RR atípicos (Ctrl+← / Ctrl+→)" in flow and "Bandeja de revisión" in flow
    for b in win.ecg.findChildren(QtWidgets.QPushButton):
        if "RR atípico" in b.text():
            assert "Bandeja de revisión" in b.toolTip()


def test_ctrl_flecha_sin_rr_atipicos_remite_a_la_bandeja(win, ecg_file):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(ecg_file))
    g = win.ecg
    g.preset.setCurrentIndex(g.preset.findData("humano"))
    g.detect()
    g.twave()
    rows = win.project.results["ecg"]["filas"]
    assert win.review_rows() == []
    assert any(r.get("estado_revision") == "pendiente" for r in rows)  # hay otras cosas pendientes
    before = [dict(r) for r in rows]
    win.goto_review(+1)
    msg = win.statusBar().currentMessage()
    assert "No hay latidos con RR atípico" in msg and "Bandeja de revisión" in msg
    assert win.project.results["ecg"]["filas"] == before
    # sin análisis ECG
    win.project.results.pop("ecg")
    win.goto_review(-1)
    assert "Bandeja de revisión" in win.statusBar().currentMessage()


def test_ctrl_flecha_recorre_rr_atipicos_sin_cambiar_estados(win, tmp_path):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(_pausa_file(tmp_path)))
    g = win.ecg
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.detect()
    rr = win.review_rows()
    assert len(rr) == 1
    res = win.project.results["ecg"]
    before = [dict(r) for r in res["filas"]]
    markers = sorted((m.kind, m.time, m.origin) for m in win.project.markers)
    # filtro activo que oculta la fila: se quita para poder mostrarla (comportamiento existente)
    win.tbl_ecg.set_filter_text("zzz_ninguna")
    win.view.set_x_range(0.0, 1.0)
    win.goto_review(+1)
    t_r = res["filas"][rr[0]]["t_R"]["valor"]
    a, b = win.view.x_range()
    assert a < t_r < b                                           # gráfica centrada en el latido
    assert win.tbl_ecg.current_source_row() == rr[0]             # fila seleccionada en la tabla
    msg = win.statusBar().currentMessage()
    assert f"Latido {rr[0] + 1}: RR atípico (1 de 1)" in msg
    win.goto_review(+1)                                          # vuelve al primero (único)
    win.goto_review(-1)
    assert win.tbl_ecg.current_source_row() == rr[0]
    # visitar no revisa ni cambia nada
    assert res["filas"] == before
    assert sorted((m.kind, m.time, m.origin) for m in win.project.markers) == markers
