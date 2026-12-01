"""1.1.1: el tipo de marcador siempre se puede elegir (defecto de 1.1.0 visto por Isac) y recorridos guiados.

En 1.1.0 la lista del tipo de marcador era un widget aparte al final de la barra principal; con el rediseño la barra
ya no cabía, la lista pasaba al desbordamiento («»», casi invisible) y no se podía elegir QRS_inicio, QRS_fin, etc.
Datos SINTÉTICOS."""
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from efanalyzer.core.model import MARKER_KINDS  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    # 1.2.0: un marcador ECG en un canal sin R explica en un mensaje por qué no hay medición
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok)
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.resize(1366, 740)
    w.show()
    app.processEvents()
    yield w
    t = getattr(w, "_tour", None)
    if t is not None:
        t.close()
    w.project.dirty = False
    w.close()


def _ecg_rec(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=6.0, hr_bpm=330, species="rata", noise_sd=0.01, seed=3)
    t = np.arange(e.size) / 1000.0
    f = str(tmp_path / "SINTETICO_ECG.txt")
    write_labchart_txt(f, t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(f)[0]
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    return rec


def test_tipo_de_marcador_en_el_menu_del_boton(win):
    menu = win.a_marker.menu()
    assert menu is not None, "el tipo de marcador debe elegirse desde el propio botón «Añadir marcador»"
    kinds = [a.data() for a in menu.actions() if a.data() in MARKER_KINDS]
    assert kinds == list(MARKER_KINDS)
    for k in ("QRS_inicio", "QRS_fin", "P_inicio", "T_fin", "R"):
        assert k in kinds
    acts = win.toolbar.actions()
    # si la barra no cabe, se desbordan antes las herramientas de vista que el marcador
    assert acts.index(win.a_marker) < acts.index(win.a_rect) < acts.index(win.a_cursors)
    btn = win.toolbar.widgetForAction(win.a_marker)
    assert btn.popupMode() == QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup
    # ningún selector suelto en la barra que pueda quedar en el desbordamiento
    assert not any(isinstance(win.toolbar.widgetForAction(a), QtWidgets.QComboBox)
                   and win.toolbar.widgetForAction(a) is win.marker_kind for a in win.toolbar.actions())


def test_tipo_de_marcador_en_el_menu_editar(win):
    edit = win._menu_edit
    subs = [a.menu() for a in edit.actions() if a.menu() is not None]
    assert win.marker_kind_menu in subs
    assert win.a_marker in edit.actions()
    # desde el menú también se activa y desactiva el modo
    win.a_marker_on.setChecked(True)
    assert win.a_marker.isChecked()
    win.a_marker.setChecked(False)
    assert not win.a_marker_on.isChecked()


def test_elegir_tipo_activa_y_anade_ese_tipo(win, tmp_path):
    rec = _ecg_rec(win, tmp_path)
    win.a_marker_kinds["QRS_inicio"].trigger()
    assert win.a_marker.isChecked()
    assert win.marker_kind.currentData() == "QRS_inicio"
    assert "QRS_inicio" in win.toolbar.widgetForAction(win.a_marker).text()
    key = win.view.traces[0].key
    n0 = len(win.project.markers)
    win._on_plot_clicked(rec.t0 + 1.2345, key)
    assert len(win.project.markers) == n0 + 1
    m = win.project.markers[-1]
    assert m.kind == "QRS_inicio" and m.origin == "manual" and m.channel_id is not None
    win.a_marker_kinds["QRS_fin"].trigger()
    win._on_plot_clicked(rec.t0 + 1.30, key)
    assert win.project.markers[-1].kind == "QRS_fin"


def test_deshacer_no_alarga_la_barra(win, tmp_path):
    _ecg_rec(win, tmp_path)
    win.push_undo("mover marcador")
    assert win.a_undo.text().startswith("Deshacer: ")  # el menú Editar sigue diciendo qué se deshace
    assert win.toolbar.widgetForAction(win.a_undo).text() == "Deshacer"


def test_boton_de_desbordamiento_con_estilo(app):
    from efanalyzer.gui import theme
    for name in ("claro", "oscuro"):
        theme.apply(app, name)
        assert "QToolButton#qt_toolbar_ext_button" in app.styleSheet()
        assert "qt_toolbarext_button" not in app.styleSheet()
    theme.apply(app, "claro")


@pytest.mark.parametrize("key", ["general", "ecg", "exportar", "estadistica"])
def test_recorridos_completos(win, tmp_path, app, key):
    _ecg_rec(win, tmp_path)
    tour = win.start_tour(key)
    from efanalyzer.gui.tour import tours
    _, steps = tours(win)[key]
    resaltados = 0
    for i in range(len(steps)):
        app.processEvents()
        assert tour.i == i
        assert tour.lbl_title.text() == steps[i].title
        h = tour.hole()
        if not h.isEmpty():
            resaltados += 1
            card = QtCore.QRect(tour.card.pos(), tour.card.size())
            big = h.width() * h.height() > 0.25 * win.width() * win.height()
            assert big or not card.intersects(h), f"la tarjeta tapa lo resaltado en el paso {i + 1}"
            # lo resaltado recibe los clics: queda fuera de la máscara de la capa
            assert not tour.mask().contains(h.center())
        assert win.rect().contains(QtCore.QRect(tour.card.pos(), tour.card.size()))
        tour.next()
    assert resaltados >= len(steps) // 2
    app.processEvents()
    assert getattr(win, "_tour", None) is None


def test_recorrido_teclado_y_esc(win, app):
    tour = win.start_tour("general")
    QtWidgets.QApplication.sendEvent(tour, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Right,
                                                           QtCore.Qt.KeyboardModifier.NoModifier))
    assert tour.i == 1
    QtWidgets.QApplication.sendEvent(tour, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Left,
                                                           QtCore.Qt.KeyboardModifier.NoModifier))
    assert tour.i == 0
    QtWidgets.QApplication.sendEvent(tour, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Escape,
                                                           QtCore.Qt.KeyboardModifier.NoModifier))
    app.processEvents()
    assert getattr(win, "_tour", None) is None


def test_recorrido_no_cambia_el_proyecto(win, tmp_path, app):
    _ecg_rec(win, tmp_path)
    n = len(win.project.markers)
    log = len(win.project.log) if hasattr(win.project, "log") else None
    tour = win.start_tour("ecg")
    while getattr(win, "_tour", None) is not None:
        tour.next()
        app.processEvents()
    assert len(win.project.markers) == n
    if log is not None:
        assert len(win.project.log) == log


def test_primer_inicio_sin_pantalla_no_abre_recorrido(win):
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    win.offer_first_tour()
    assert getattr(win, "_tour", None) is None


def test_guia_paso_a_paso_en_ayuda():
    from efanalyzer.gui.help_page import GUIDES, docs_dir
    rel = dict((b, a) for a, b in GUIDES)
    assert "guias/GUIA_PASO_A_PASO.md" in rel
    assert GUIDES[0][1] == "guias/GUIA_PASO_A_PASO.md"
    path = os.path.join(docs_dir(), "guias", "GUIA_PASO_A_PASO.md")
    assert os.path.isfile(path)
    txt = open(path, encoding="utf-8").read()
    import re
    for img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", txt):
        assert os.path.isfile(os.path.join(os.path.dirname(path), img)), img
    assert "QRS_inicio" in txt and "Recorrido" in txt


def _human_analyzed(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=40.0, hr_bpm=70, rr_jitter_ms=25, species="humano", noise_sd=0.01,
                            seed=7)
    t = np.arange(e.size) / 1000.0
    f = str(tmp_path / "SINTETICO_ECG_HUMANO.txt")
    write_labchart_txt(f, t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(f)[0]
    rec.experiment.update(especie="humano")
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    return rec


def _ecg_res(win):
    return next(iter((win.project.results.get("ecg_por_registro") or {}).values()))


def test_qrs_fin_anadido_a_mano_entra_en_el_latido(win, tmp_path, app):
    """Caso de Isac: el latido dice «falta QRS_fin»; al añadirlo con un clic el QRS se mide sin recalcular aparte."""
    rec = _human_analyzed(win, tmp_path)
    rows = _ecg_res(win)["filas"]
    i = next(k for k, r in enumerate(rows) if (r.get("QRS") or {}).get("valor") is None
             and "QRS_fin" in str((r.get("QRS") or {}).get("nota")))
    t_r = sorted(m.time for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id)[i]
    key = win.view.traces[0].key
    win.set_marker_kind("QRS_fin", activate=True)
    win._on_plot_clicked(t_r + 0.040, key)
    app.processEvents()
    qrs = _ecg_res(win)["filas"][i]["QRS"]
    assert qrs["valor"] is not None and 60 <= qrs["valor"] <= 110, qrs
    added = win.project.markers[-1]
    assert added.kind == "QRS_fin" and added.origin == "manual"
    # deshacer quita el marcador Y su QRS; rehacer los devuelve (antes el QRS quedaba en la tabla)
    win.undo()
    app.processEvents()
    assert not any(m.id == added.id for m in win.project.markers)
    assert _ecg_res(win)["filas"][i]["QRS"]["valor"] is None
    win.redo()
    app.processEvents()
    assert _ecg_res(win)["filas"][i]["QRS"]["valor"] == pytest.approx(qrs["valor"])
    added = next(m for m in win.project.markers if m.kind == "QRS_fin" and m.origin == "manual")
    # eliminarlo desde el menú del marcador (mismo camino que Supr en la lista) vuelve a dejarlo sin valor
    win.delete_markers_by_user({added.id})
    app.processEvents()
    assert _ecg_res(win)["filas"][i]["QRS"]["valor"] is None
