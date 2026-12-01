"""S100 (sección 80, validación del instalador 1.0.0-rc1): la interfaz con escalas de Windows altas.

Defectos vistos en las capturas del programa INSTALADO (1920×1080 a 150 y 175 %, y lo mismo en 1366×768 a 125 %):
1. la barra de los diez espacios con rótulo no cabía: QToolBar escondía los últimos (Comparación, Exportación,
   Ayuda…) tras un botón de desbordamiento casi invisible sobre el fondo oscuro;
2. el aviso de «Proyectos recientes» vacío no se ajustaba al ancho y salía cortado con barra horizontal.
"""
import pytest
from PySide6 import QtCore, QtWidgets


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from efanalyzer.gui.main_window import WORKSPACES, MainWindow
    w = MainWindow()
    w.n_ws = len(WORKSPACES)
    yield w
    w.project.dirty = False
    w.close()


def _settle(w, width, height):
    w.resize(width, height)
    w.show()
    for _ in range(6):
        QtWidgets.QApplication.processEvents()


def _hidden(w):
    """Espacios de la barra que no se ven enteros (ocultos por desbordamiento o cortados)."""
    out = []
    acts = [a for a in w.nav.actions() if a.isVisible()][: w.n_ws]
    for a in acts:
        b = w.nav.widgetForAction(a)
        if b is None or not b.isVisible() or b.geometry().bottom() > w.nav.height():
            out.append(a.text())
    return out


def test_los_diez_espacios_se_ven_aunque_no_quepan_con_rotulo(win):
    # En pantalla real (Segoe UI) cada espacio con rótulo mide unas 74 unidades lógicas: 10 no caben en 1366×768 al
    # 125 % ni en 1920×1080 al 150 o 175 %. En la plataforma «offscreen» la letra es menor, así que la prueba mide lo
    # que necesita la barra con rótulo y elige una altura en la que NO cabe.
    S = QtCore.Qt.ToolButtonStyle
    _settle(win, 1600, 1000)
    acts = [a for a in win.nav.actions() if a.isVisible()][: win.n_ws]
    need = sum(win.nav.widgetForAction(a).sizeHint().height() + 4 for a in acts)
    win.nav.setToolButtonStyle(S.ToolButtonIconOnly)  # solo para medir lo que necesitan los iconos
    need_icons = sum(win.nav.widgetForAction(a).sizeHint().height() + 4 for a in acts)
    win.nav.setToolButtonStyle(S.ToolButtonTextUnderIcon)
    _settle(win, 1600, 1000)
    top = win.nav.geometry().top()
    # en pantalla real: 175 % en 1920×1080 deja ~73 % de lo que pide la barra con rótulo, y los iconos sí caben
    _settle(win, 1093, top + (need + need_icons) // 2 + 30)
    assert win.nav.height() < need  # con rótulo no caben
    assert win.nav.toolButtonStyle() == S.ToolButtonIconOnly
    assert _hidden(win) == []
    # sin rótulo, cada espacio conserva su nombre en la ayuda emergente
    for a in acts:
        assert a.text() and a.toolTip()


def test_con_espacio_suficiente_se_ven_los_rotulos(win):
    _settle(win, 1600, 1000)
    assert _hidden(win) == []
    assert win.nav.toolButtonStyle() == QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon


def test_aviso_de_recientes_vacio_sin_barra_horizontal(win):
    _settle(win, 1093, 576)
    lst = win.welcome.recent
    assert lst.count() == 1 and not (lst.item(0).flags() & QtCore.Qt.ItemFlag.ItemIsEnabled)
    assert lst.horizontalScrollBar().maximum() == 0
