"""Sistema visual de Señalidor: temas claro y oscuro, colores de estado, logotipo e iconos.

Paleta de marca (S100): tinta #17324d (fondo del símbolo y barra de espacios), señal #3ddbc4 (el latido),
plumilla #f2b541 (punto del logotipo; en la interfaz, solo REQUIERE REVISIÓN) y cuadrícula #f2c4bf (papel
milimetrado de ECG: solo en la cabecera de Datos). En la interfaz, el azul de acento se ajusta en cada tema para mantener contraste de texto
(relación ≥ 4,5:1 con el texto blanco de los botones principales y de la selección).
Los colores de estado mantienen contraste de texto en ambos temas y van siempre acompañados de un
texto o una leyenda: no se usa solo el color para distinguir estados o canales.
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

BRAND = {"tinta": "#17324d", "senal": "#3ddbc4", "plumilla": "#f2b541", "cuadricula": "#f2c4bf",
         "petroleo": "#17324d", "jeringa": "#f2b541"}  # las dos últimas: nombres anteriores

THEMES = {
    # E110 (rediseño integral, 1.1.0): lenguaje minimalista. Superficies blancas sobre un gris casi blanco, líneas
    # finas en lugar de cajas, un solo acento (petróleo del logotipo), selección en tono suave y barra lateral clara.
    # Contraste: texto 15:1, secundario 4,8:1, blanco sobre el acento 6,2:1 (claro) y 4,9:1 (oscuro).
    "claro": {
        "window": "#f6f7f8", "base": "#ffffff", "alt": "#fafbfb", "text": "#1c2328", "muted": "#5f6b74",
        "button": "#ffffff", "border": "#e4e7ea", "border_strong": "#d0d6db", "highlight": "#0f6b78",
        "highlight_text": "#ffffff", "accent_soft": "#e8f2f3", "sel_bg": "#d9ebed", "sel_text": "#0b3a42",
        "accent_hover": "#0b5560",
        "disabled": "#a3abb2", "tooltip": "#ffffff", "nav": "#ffffff", "nav_text": "#5f6b74",
        "paper_bg": "#fffdfc", "paper_minor": "#fbeeec", "paper_major": "#f6d9d5", "paper_trace": "#17324d",
        "nav_active": "#0f6b78",
        "plot_bg": "#ffffff", "plot_fg": "#6a757e", "grid_alpha": 0.10,
        "status": {"corregida_manual": "#e3edfb", "pendiente_revision": "#fdf3d7", "no_disponible": "#f0f1f2"},
        "traces": ["#17324d", "#0f6b78", "#7a4fb3", "#b3446c", "#c0701b", "#3a5fa8", "#6b5448", "#3d8b5a"],
        "derived": "#c0392b", "reference": "#b8bec3", "accent": "#0f6b78", "warning": "#b00020",
        "warn_bg": "#fdf3d7", "warn_fg": "#5a4300", "warn_border": "#ecd28a",
    },
    "oscuro": {
        "window": "#111417", "base": "#171b1f", "alt": "#1b2025", "text": "#e4e8eb", "muted": "#939ea7",
        "button": "#1d2227", "border": "#262c32", "border_strong": "#343c44", "highlight": "#1a7f86",
        "highlight_text": "#ffffff", "accent_soft": "#15302f", "sel_bg": "#173a3c", "sel_text": "#e0f6f4",
        "accent_hover": "#22949c",
        "disabled": "#5f6870", "tooltip": "#1d2227", "nav": "#0d1013", "nav_text": "#939ea7",
        "paper_bg": "#1d1a1f", "paper_minor": "#2c2328", "paper_major": "#4a3338", "paper_trace": "#3ddbc4",
        "nav_active": "#5fd4cc",
        "plot_bg": "#171b1f", "plot_fg": "#8f9aa3", "grid_alpha": 0.10,
        "status": {"corregida_manual": "#1c3352", "pendiente_revision": "#4a3d12", "no_disponible": "#262b30"},
        "traces": ["#8fc1ee", "#5fd4cc", "#c3a3f0", "#f29bb8", "#f2b46a", "#9fb2e6", "#c9b2a6", "#9fd6ac"],
        "derived": "#ff8a80", "reference": "#4f575e", "accent": "#5fd4cc", "warning": "#ff7b7b",
        "warn_bg": "#3b3110", "warn_fg": "#f5e3a3", "warn_border": "#6b5a22",
    },
}
FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"]

_current = "claro"


def current() -> dict:
    return THEMES[_current]


def name() -> str:
    return _current


def _arrow_file(color: str) -> str:
    """Flecha de los desplegables (SVG de una línea) en la carpeta temporal; la hoja de estilos solo admite archivos."""
    import os
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "senalidor_ui")
    p = os.path.join(d, f"flecha_{color.lstrip('#')}.svg")
    try:
        if not os.path.isfile(p):
            os.makedirs(d, exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M2 3.5l3 3 3-3" '
                         f'fill="none" stroke="{color}" stroke-width="1.4" stroke-linecap="round" '
                         'stroke-linejoin="round"/></svg>')
    except OSError:
        return ""
    return p.replace("\\", "/")


def stylesheet(t: dict) -> str:
    """E110 (rediseño integral): una sola hoja coherente. Sin cajas alrededor de cada grupo, pestañas subrayadas,
    controles planos de esquinas redondeadas, tablas sin rejilla pesada y barras de desplazamiento finas."""
    b, bs, soft, acc = t["border"], t["border_strong"], t["accent_soft"], t["highlight"]
    return (
        # --- base
        f"QMainWindow{{background:{t['window']};}}"
        f"QMainWindow::separator{{background:{t['window']};width:6px;height:6px;}}"
        f"QMainWindow::separator:hover{{background:{bs};}}"
        f"QToolTip{{background:{t['tooltip']};color:{t['text']};border:1px solid {bs};padding:5px 8px;"
        "border-radius:6px;}"
        # --- menús
        f"QMenuBar{{background:{t['window']};border:none;padding:2px 4px;}}"
        "QMenuBar::item{padding:4px 9px;border-radius:5px;background:transparent;}"
        f"QMenuBar::item:selected{{background:{soft};}}"
        f"QMenu{{background:{t['base']};border:1px solid {b};padding:5px;border-radius:8px;}}"
        "QMenu::item{padding:6px 26px 6px 22px;border-radius:5px;}"
        f"QMenu::item:selected{{background:{soft};color:{t['text']};}}"
        f"QMenu::item:disabled{{color:{t['disabled']};}}"
        f"QMenu::separator{{height:1px;background:{b};margin:5px 8px;}}"
        # --- barra de herramientas
        f"QToolBar{{background:{t['window']};spacing:4px;padding:4px 8px;border:none;}}"
        f"QToolBar#tb_main{{border-bottom:1px solid {b};}}"
        f"QToolBar::separator{{background:{b};width:1px;margin:6px 6px;}}"
        "QToolButton{padding:4px 8px;border-radius:6px;border:none;background:transparent;}"
        f"QToolButton:hover{{background:{soft};}}"
        f"QToolButton:checked{{background:{soft};color:{acc};}}"
        # --- barra lateral de espacios (clara, con el espacio activo en una píldora de acento)
        # S100: relleno vertical pequeño: con rótulo caben los diez espacios a 125 % en 1920×1080; con menos sitio la
        # barra pasa a solo iconos (MainWindow._fit_nav)
        f"QToolBar#nav{{background:{t['nav']};border:none;border-right:1px solid {b};padding:8px 4px;spacing:2px;}}"
        f"QToolBar#nav QToolButton{{color:{t['nav_text']};padding:4px 2px;margin:0 4px;border-radius:8px;"
        "font-size:8pt;min-width:64px;}"
        f"QToolBar#nav QToolButton:hover{{background:{soft};color:{t['text']};}}"
        f"QToolBar#nav QToolButton:checked{{background:{soft};color:{t['nav_active']};font-weight:600;}}"
        # 1.1.1: el botón de desbordamiento («»») se llama qt_toolbar_ext_button; con el nombre anterior la regla no se
        # aplicaba y en la barra principal quedaba casi invisible (12 px sin fondo)
        f"QToolBar#nav QToolButton#qt_toolbar_ext_button{{background:{bs};min-width:0px;border-radius:4px;}}"
        f"QToolBar#tb_main QToolButton#qt_toolbar_ext_button{{background:{bs};min-width:16px;border-radius:4px;"
        "padding:2px;}"
        # --- paneles acoplables: títulos discretos, sin marco
        f"QDockWidget{{color:{t['muted']};}}"
        f"QDockWidget::title{{background:{t['window']};padding:7px 10px 5px 12px;text-align:left;}}"
        # --- pestañas subrayadas (regla completa: con reglas parciales Qt recortaba el texto)
        f"QTabWidget::pane{{border:none;border-top:1px solid {b};top:-1px;}}"
        "QTabBar{qproperty-drawBase:0;}"
        f"QTabBar::tab{{background:transparent;color:{t['muted']};border:none;border-bottom:2px solid transparent;"
        "padding:6px 12px 5px 12px;margin-right:2px;}"
        f"QTabBar::tab:hover{{color:{t['text']};}}"
        f"QTabBar::tab:selected{{color:{t['text']};border-bottom:2px solid {acc};}}"
        f"QTabBar::tab:disabled{{color:{t['disabled']};}}"
        # --- grupos: título y una línea fina, sin caja
        f"QGroupBox{{font-weight:600;border:none;border-top:1px solid {b};margin-top:16px;padding-top:12px;}}"
        "QGroupBox::title{subcontrol-origin:margin;subcontrol-position:top left;left:0px;padding:0 6px 0 0;}"
        # --- botones
        f"QPushButton{{padding:5px 12px;border-radius:6px;border:1px solid {bs};background:{t['button']};"
        f"color:{t['text']};}}"
        f"QPushButton:hover{{background:{soft};border-color:{acc};}}"
        f"QPushButton:pressed{{background:{t['sel_bg']};}}"
        # E110: foco del teclado visible (el relleno compensa el borde de 2 px para que el botón no salte)
        f"QPushButton:focus{{border:2px solid {acc};padding:4px 11px;}}"
        f"QPushButton:disabled{{color:{t['disabled']};border-color:{b};background:{t['window']};}}"
        f"QPushButton#primario{{background:{acc};color:{t['highlight_text']};border:1px solid {acc};font-weight:600;}}"
        f"QPushButton#primario:hover{{background:{t['accent_hover']};border-color:{t['accent_hover']};}}"
        f"QPushButton#primario:focus{{border:2px solid {t['text']};}}"
        "QPushButton#accion_inicio{text-align:left;padding:10px 14px;font-size:11pt;}"
        # --- campos
        f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit{{background:{t['base']};border:1px solid {bs};"
        "border-radius:6px;padding:2px 6px;min-height:18px;}"
        "QComboBox{padding-right:22px;}"
        "QComboBox::drop-down{subcontrol-origin:padding;subcontrol-position:center right;width:20px;border:none;}"
        f"QComboBox::down-arrow{{image:url({_arrow_file(t['muted'])});width:10px;height:10px;}}"
        f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus{{border:1px solid {acc};}}"
        f"QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled{{color:{t['disabled']};"
        f"background:{t['window']};border-color:{b};}}"
        f"QComboBox QAbstractItemView{{background:{t['base']};border:1px solid {b};selection-background-color:{soft};"
        f"selection-color:{t['text']};outline:0;}}"
        # --- tablas, árbol y listas
        f"QTableView{{background:{t['base']};alternate-background-color:{t['alt']};gridline-color:{b};"
        f"border:1px solid {b};border-radius:8px;selection-background-color:{t['sel_bg']};"
        f"selection-color:{t['sel_text']};}}"
        f"QHeaderView{{background:{t['base']};border:none;}}"
        f"QHeaderView::section{{background:{t['base']};color:{t['muted']};font-weight:600;border:none;"
        f"border-bottom:1px solid {bs};border-right:1px solid {b};padding:4px 6px;}}"
        f"QTableCornerButton::section{{background:{t['base']};border:none;border-bottom:1px solid {bs};}}"
        f"QTreeView, QListView{{background:{t['base']};border:none;selection-background-color:{t['sel_bg']};"
        f"selection-color:{t['sel_text']};outline:0;}}"
        "QTreeView::item, QListView::item{padding:3px 2px;}"
        f"QTreeView::item:hover, QListView::item:hover{{background:{t['alt']};}}"
        f"QTreeView::item:selected, QListView::item:selected{{background:{t['sel_bg']};color:{t['sel_text']};}}"
        # --- barras de desplazamiento finas
        "QScrollBar:vertical{background:transparent;width:11px;margin:0;}"
        "QScrollBar:horizontal{background:transparent;height:11px;margin:0;}"
        f"QScrollBar::handle{{background:{bs};border-radius:4px;margin:2px;}}"
        "QScrollBar::handle:vertical{min-height:28px;}"
        "QScrollBar::handle:horizontal{min-width:28px;}"
        f"QScrollBar::handle:hover{{background:{t['muted']};}}"
        "QScrollBar::add-line, QScrollBar::sub-line{width:0;height:0;border:none;background:none;}"
        "QScrollBar::add-page, QScrollBar::sub-page{background:none;}"
        "QScrollArea{border:none;background:transparent;}"
        # --- barra de estado, avisos y etiquetas
        f"QStatusBar{{background:{t['window']};color:{t['muted']};border-top:1px solid {b};}}"
        "QStatusBar::item{border:none;}"
        f"QLabel#aviso{{background:{t['warn_bg']};color:{t['warn_fg']};border:1px solid {t['warn_border']};"
        "padding:8px 10px;border-radius:8px;}"
        f"QLabel#sutil{{color:{t['muted']};}}"
        "QLabel#barra_contexto{border:none;background:transparent;padding:2px 0;}"
        f"QFrame#tarjeta{{background:{t['base']};border:1px solid {b};border-radius:12px;}}"
        f"QGroupBox#tarjeta_latido{{background:{t['base']};border:1px solid {b};border-radius:10px;margin-top:8px;"
        "padding:6px 6px 6px 6px;}"
        f"QSplitter::handle{{background:{t['window']};}}"
    )


def apply(app: QtWidgets.QApplication, theme: str = "claro"):
    """Aplica el tema a toda la aplicación (paleta Fusion explícita, independiente del modo de Windows)."""
    global _current
    _current = theme if theme in THEMES else "claro"
    t = THEMES[_current]
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Dark if _current == "oscuro"
                                        else QtCore.Qt.ColorScheme.Light)
    except Exception:
        pass
    C, R = QtGui.QColor, QtGui.QPalette.ColorRole
    pal = QtGui.QPalette()
    # E110: la selección (tablas, listas, árbol) usa el tono suave del acento con texto oscuro, no un bloque saturado
    for role, key in ((R.Window, "window"), (R.WindowText, "text"), (R.Base, "base"), (R.AlternateBase, "alt"),
                      (R.Text, "text"), (R.Button, "button"), (R.ButtonText, "text"), (R.ToolTipBase, "tooltip"),
                      (R.ToolTipText, "text"), (R.Highlight, "sel_bg"), (R.HighlightedText, "sel_text"),
                      (R.PlaceholderText, "disabled"), (R.BrightText, "highlight_text"), (R.Link, "accent"),
                      (R.Mid, "border_strong"), (R.Midlight, "border"), (R.Dark, "border_strong")):
        pal.setColor(role, C(t[key]))
    for role in (R.Text, R.ButtonText, R.WindowText):
        pal.setColor(QtGui.QPalette.ColorGroup.Disabled, role, C(t["disabled"]))
    app.setPalette(pal)
    f = QtGui.QFont(app.font())
    f.setFamilies(FONT_FAMILIES)
    app.setFont(f)
    app.setStyleSheet(stylesheet(t))


def status_color(state: str):
    c = current()["status"].get(state)
    return QtGui.QColor(c) if c else None


def _render_svg(path: str, size: int) -> QtGui.QPixmap:
    r = QtSvg.QSvgRenderer(path)
    img = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    return QtGui.QPixmap.fromImage(img)


def logo_pixmap(size: int) -> QtGui.QPixmap:
    """Símbolo de Señalidor; por debajo de 32 px se usa la variante simplificada (legible a 16 px)."""
    from .. import resource_path
    return _render_svg(resource_path("senalidor_pequeno.svg" if size < 32 else "senalidor.svg"), size)


def app_icon() -> QtGui.QIcon:
    icon = QtGui.QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(size))
    return icon


def std_icon(widget: QtWidgets.QWidget, name: str) -> QtGui.QIcon:
    """Icono de línea propio (gui/icons.py) con el color del tema. Se conserva el nombre por compatibilidad."""
    from . import icons
    alias = {"izquierda": "deshacer", "derecha": "exportar"}
    return icons.icon(alias.get(name, name))
