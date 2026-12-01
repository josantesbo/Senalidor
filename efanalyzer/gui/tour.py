"""1.1.1: recorridos guiados con recuadros flotantes sobre la ventana principal.

Cada paso oscurece la ventana, deja visible (y utilizable) la parte de la que habla y muestra una tarjeta con la
explicación y los botones Anterior, Siguiente y Terminar. La zona resaltada recibe los clics: la persona puede hacer
el paso mientras lee. Los recorridos solo explican; no cambian datos ni resultados (como mucho cambian el espacio de
trabajo visible).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from . import theme


@dataclass
class TourStep:
    title: str
    text: str
    target: Callable[[], QtWidgets.QWidget | None] | None = None  # None: tarjeta centrada, sin resaltar nada
    before: Callable[[], None] | None = None  # p. ej. abrir el espacio de trabajo del paso


def _action_widget(toolbar: QtWidgets.QToolBar, action: QtGui.QAction) -> QtWidgets.QWidget | None:
    """Botón de una acción en la barra; si quedó en el desbordamiento («»»), la barra entera."""
    w = toolbar.widgetForAction(action)
    if w is not None and w.isVisible():
        return w
    return toolbar if toolbar.isVisible() else None


def _visible(w: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    return w if (w is not None and w.isVisible() and w.width() > 0 and w.height() > 0) else None


def tours(win) -> dict[str, tuple[str, list[TourStep]]]:
    """Recorridos disponibles: clave → (título, pasos). `win` es la ventana principal."""
    tb, nav = win.toolbar, win.nav

    def ws(key):
        return lambda: win.set_workspace(key)

    def nav_btn(key):
        return lambda: _action_widget(nav, win.ws_actions[key])

    def act(a):
        return lambda: _action_widget(tb, a)

    general = [
        TourStep("Bienvenido a Señalidor",
                 "Este recorrido muestra en un minuto dónde está cada cosa. Use <b>Siguiente</b> (o la flecha →) para "
                 "avanzar y <b>Terminar</b> (o Esc) para salir cuando quiera.<br><br>La parte resaltada en cada paso "
                 "se puede usar: si quiere, haga el paso mientras lee."),
        TourStep("Espacios de trabajo",
                 "La barra de la izquierda cambia de tarea: <b>Datos</b> (proyecto e importación), <b>Señal</b>, "
                 "<b>ECG</b>, <b>Presión</b>, <b>Evocados</b>, <b>Resultados</b>, <b>Estadística</b> (pruebas entre grupos y "
                 "gráficas con asteriscos), <b>Exportación</b> y <b>Ayuda</b>. También con Ctrl+1 … Ctrl+0.", lambda: _visible(nav)),
        TourStep("1 · Importar un registro",
                 "Abre un archivo de texto exportado de LabChart (TXT o CSV) o un XLSX. Atajo: Ctrl+I.",
                 act(win.a_import_tb)),
        TourStep("Registro activo",
                 "Si el proyecto tiene varios registros, aquí elige cuál ve y analiza.", lambda: _visible(win.rec_combo)),
        TourStep("2 · Analizar todo",
                 "Hace el análisis automático del registro (ECG, evocados, calidad) en un paso y deja la lista de lo "
                 "que hay que revisar. «Automática» no significa validada: revise siempre.", act(win.a_auto_tb)),
        TourStep("La gráfica",
                 "Rueda del ratón: acercar o alejar. Arrastrar: desplazar. F: ver todo; Y: ajustar la escala vertical. "
                 "Los marcadores se arrastran para corregirlos y con clic derecho se confirman o eliminan.",
                 lambda: _visible(win.view), ws("exploracion")),
        TourStep("3 · Añadir marcadores",
                 "Pulse la <b>flecha ▾</b> de este botón y elija el tipo: R, P_inicio, P_fin, <b>QRS_inicio</b>, "
                 "<b>QRS_fin</b>, T_pico, T_fin, evento, nota… El botón queda activo y muestra el tipo elegido; cada "
                 "clic en el trazo añade un marcador de ese tipo. Púlselo otra vez para dejar de añadir.<br>"
                 "Lo mismo está en el menú <b>Editar › Añadir marcador</b>.", act(win.a_marker)),
        TourStep("Panel de análisis",
                 "Ajustes del espacio en el que está (por ejemplo, la especie y el método del ECG) y el botón para "
                 "calcular.", lambda: _visible(win.dock_an)),
        TourStep("Resultados",
                 "Tablas de mediciones, bitácora y avisos. Un clic en una fila lleva la gráfica a ese latido o evento. "
                 "Los colores indican el estado: automática, corregida a mano o pendiente de revisión.",
                 lambda: _visible(win.dock_res)),
        TourStep("4 · Guardar y exportar",
                 "<b>Guardar</b> (Ctrl+S) guarda el proyecto para seguir después. <b>Exportar</b> (Ctrl+E) crea las "
                 "tablas, informes y figuras para usar fuera de Señalidor. Son cosas distintas: exportar no guarda.",
                 act(win.a_save_tb)),
        TourStep("¿Dudas?",
                 "En <b>Ayuda</b> están la guía paso a paso con imágenes, el manual completo y estos recorridos. "
                 "F1 abre el manual en cualquier momento.", nav_btn("ayuda")),
    ]

    ecg = [
        TourStep("ECG: analizar y corregir marcadores",
                 "Este recorrido sigue el trabajo habitual con un ECG: importar, analizar, revisar latidos y corregir "
                 "o añadir marcadores (R, P, QRS y T).", None, ws("ecg")),
        TourStep("1 · Importe el registro",
                 "Si aún no hay registro, use Importar (Ctrl+I). Señalidor pregunta o deduce la especie; compruébela "
                 "en la barra que hay encima de la gráfica.", act(win.a_import_tb)),
        TourStep("2 · Panel ECG",
                 "Elija el canal, la especie y el método. El botón de cálculo del panel analiza solo el ECG; "
                 "«Analizar todo» de la barra hace el análisis completo.", lambda: _visible(win.dock_an), ws("ecg")),
        TourStep("3 · Tabla de latidos",
                 "Cada fila es un latido con RR, FC, PR, QRS, QT… Un clic en una fila lleva la gráfica a ese latido y "
                 "muestra su ficha. «REQ» o amarillo: pendiente de revisión.", lambda: _visible(win.tbl_ecg)),
        TourStep("4 · Revise sobre la onda",
                 "Los marcadores del latido elegido llevan su rótulo (Pon, QRSon, R, QRSoff, Tpk…). Arrástrelos para "
                 "moverlos; clic derecho sobre uno para confirmarlo o eliminarlo. Los resultados se recalculan solos.",
                 lambda: _visible(win.view)),
        TourStep("5 · Añada los que falten",
                 "Pulse la <b>flecha ▾</b> del botón «Marcador» y elija el tipo (por ejemplo <b>QRS_inicio</b> o "
                 "<b>QRS_fin</b>). Luego haga clic sobre el trazo en el punto exacto: el marcador se ajusta a la "
                 "muestra más cercana. Vuelva a pulsar el botón para terminar de añadir.", act(win.a_marker)),
        TourStep("6 · Deshacer",
                 "Ctrl+Z deshace la última corrección (mover, añadir o eliminar un marcador). La descripción emergente "
                 "del botón dice qué se va a deshacer.", act(win.a_undo)),
        TourStep("7 · Recorra lo pendiente",
                 "Ctrl+→ y Ctrl+← saltan entre latidos con RR atípico. La bandeja de revisión (Ctrl+Shift+D, menú "
                 "Análisis) recorre todo lo pendiente.", lambda: _visible(win.menuBar())),
        TourStep("8 · Guarde",
                 "Guarde el proyecto (Ctrl+S) para conservar las correcciones. Para tablas e informes use Exportar.",
                 act(win.a_save_tb)),
    ]

    exportar = [
        TourStep("Exportar resultados",
                 "Para llevarse los resultados a Excel, a un informe o a una figura.", None, ws("informes")),
        TourStep("Botón Exportar",
                 "Abre el asistente: elija qué exportar (tablas XLSX/CSV, informe HTML o PDF, figuras). Atajo Ctrl+E.",
                 act(win.a_export_tb)),
        TourStep("Más opciones",
                 "El menú <b>Archivo</b> tiene el resto: informe integrado del estudio, paquete para publicación, "
                 "texto tipo LabChart, marcadores en CSV y figuras.", lambda: _visible(win.menuBar())),
        TourStep("Recuerde",
                 "Exportar no guarda el proyecto. Si cerró sin guardar, las correcciones se pierden aunque haya "
                 "exportado. Guarde con Ctrl+S.", act(win.a_save_tb)),
    ]
    sp = win.stats_page

    def stats_tab(i):
        return lambda: (win.set_workspace("estadistica"), sp.tabs.setCurrentIndex(i))

    estadistica = [
        TourStep("Estadística entre grupos",
                 "Compare grupos como en GraphPad Prism: t de Student, ANOVA, pruebas no paramétricas, comparaciones "
                 "múltiples y gráficas con los asteriscos de significancia.", None, stats_tab(0)),
        TourStep("1 · Los datos",
                 "<b>Una columna por grupo</b> y un animal por celda. Escriba, pegue desde Excel con Ctrl+V (si la "
                 "primera fila son nombres, se usan como grupos) o doble clic en el encabezado para renombrar.",
                 lambda: _visible(sp.table)),
        TourStep("2 · Traer de Señalidor",
                 "Toma una medida de los resultados (por ejemplo QT o FC) con <b>una media por animal</b> y los "
                 "grupos de Datos › Experimento. Así el n es el número de animales, no de latidos.",
                 lambda: _visible(sp.b_gather)),
        TourStep("3 · Diseño y prueba",
                 "<b>Independientes</b>: animales distintos en cada grupo. <b>Pareados</b>: el mismo animal en cada "
                 "fila (antes y después, semanas). Con la prueba en <b>Automática</b> el programa elige según la "
                 "normalidad y las varianzas, y explica por qué.", lambda: _visible(sp.design.parentWidget())),
        TourStep("4 · Analizar",
                 "Muestra la prueba, el valor p, las comparaciones múltiples, los descriptivos, los supuestos y un "
                 "texto para métodos.", lambda: _visible(sp.b_run)),
        TourStep("5 · La gráfica",
                 "Barras, puntos o cajas; media ± EEM, DE o IC 95 %; corchetes con * ** *** **** o «ns» (o el valor "
                 "p). Exporte a PNG o TIFF de 300–600 ppp, SVG o PDF, o cópiela para pegarla en Word.",
                 lambda: _visible(sp.chart), stats_tab(1)),
    ]
    return {
        "general": ("Recorrido general de la pantalla", general),
        "ecg": ("ECG: analizar y corregir marcadores", ecg),
        "exportar": ("Exportar resultados", exportar),
        "estadistica": ("Estadística: comparar grupos y graficar", estadistica),
    }


class TourOverlay(QtWidgets.QWidget):
    """Capa sobre la ventana principal con un hueco en la zona del paso y una tarjeta flotante."""

    finished = QtCore.Signal()
    PAD = 6

    def __init__(self, win: QtWidgets.QMainWindow, steps: list[TourStep], title: str = ""):
        super().__init__(win)
        self.win, self.steps, self.title, self.i = win, steps, title, 0
        self._hole = QtCore.QRect()
        self.setObjectName("tour_overlay")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        t = theme.current()
        self.card = QtWidgets.QFrame(self)
        self.card.setObjectName("tour_card")
        self.card.setStyleSheet(
            f"QFrame#tour_card{{background:{t['base']};border:2px solid {t['highlight']};border-radius:10px;}}"
            f"QLabel{{color:{t['text']};background:transparent;border:none;}}")
        lay = QtWidgets.QVBoxLayout(self.card)
        lay.setContentsMargins(16, 12, 16, 12)
        self.lbl_count = QtWidgets.QLabel()
        self.lbl_count.setStyleSheet(f"color:{t['muted']};font-size:8pt;")
        self.lbl_title = QtWidgets.QLabel()
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet(f"font-size:12pt;font-weight:600;color:{t['highlight']};")
        self.lbl_text = QtWidgets.QLabel()
        self.lbl_text.setWordWrap(True)
        self.lbl_text.setTextFormat(QtCore.Qt.TextFormat.RichText)
        lay.addWidget(self.lbl_count)
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_text)
        row = QtWidgets.QHBoxLayout()
        self.b_end = QtWidgets.QPushButton("Terminar")
        self.b_prev = QtWidgets.QPushButton("← Anterior")
        self.b_next = QtWidgets.QPushButton("Siguiente →")
        self.b_next.setObjectName("primario")
        self.b_next.setDefault(True)
        row.addWidget(self.b_end)
        row.addStretch(1)
        row.addWidget(self.b_prev)
        row.addWidget(self.b_next)
        lay.addLayout(row)
        self.card.setFixedWidth(380)
        self.b_end.clicked.connect(self.close)
        self.b_prev.clicked.connect(self.prev)
        self.b_next.clicked.connect(self.next)
        win.installEventFilter(self)
        # Esc, ← y → antes que los atajos de la ventana (← y → desplazan la gráfica) y que sus filtros de eventos
        QtWidgets.QApplication.instance().installEventFilter(self)
        self.setGeometry(win.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(0)

    # --- navegación
    def go(self, i: int):
        self.i = max(0, min(i, len(self.steps) - 1))
        st = self.steps[self.i]
        if st.before is not None:
            try:
                st.before()
            except Exception:  # noqa: BLE001 — un paso que no puede preparar su vista sigue explicándose
                pass
        self.lbl_count.setText(f"{self.title} · paso {self.i + 1} de {len(self.steps)}" if self.title
                               else f"Paso {self.i + 1} de {len(self.steps)}")
        self.lbl_title.setText(st.title)
        self.lbl_text.setText(st.text)
        self.b_prev.setEnabled(self.i > 0)
        last = self.i == len(self.steps) - 1
        self.b_next.setText("Terminar ✓" if last else "Siguiente →")
        QtWidgets.QApplication.processEvents()  # que el cambio de espacio coloque los paneles antes de medir
        self._layout()

    def next(self):
        if self.i >= len(self.steps) - 1:
            self.close()
        else:
            self.go(self.i + 1)

    def prev(self):
        self.go(self.i - 1)

    def current_target(self) -> QtWidgets.QWidget | None:
        st = self.steps[self.i]
        if st.target is None:
            return None
        try:
            w = st.target()
        except Exception:  # noqa: BLE001
            return None
        return w if (w is not None and w.isVisible()) else None

    # --- geometría
    def _layout(self):
        self.setGeometry(self.win.rect())
        w = self.current_target()
        if w is None:
            self._hole = QtCore.QRect()
        else:
            top_left = w.mapTo(self.win, QtCore.QPoint(0, 0))
            self._hole = QtCore.QRect(top_left, w.size()).adjusted(-self.PAD, -self.PAD, self.PAD, self.PAD) \
                .intersected(self.rect())
        # el hueco deja pasar los clics a lo resaltado: la persona puede hacer el paso mientras lee
        region = QtGui.QRegion(self.rect())
        if not self._hole.isEmpty():
            region = region.subtracted(QtGui.QRegion(self._hole))
        self.setMask(region)
        self.card.adjustSize()
        self.card.move(self._card_pos())
        self.card.raise_()
        self.update()

    def _card_pos(self) -> QtCore.QPoint:
        cw, ch = self.card.width(), self.card.height()
        r, h, m = self.rect(), self._hole, 14
        if h.isEmpty():
            return QtCore.QPoint((r.width() - cw) // 2, (r.height() - ch) // 2)
        cands = [
            QtCore.QPoint(h.left(), h.bottom() + m),  # debajo
            QtCore.QPoint(h.left(), h.top() - ch - m),  # encima
            QtCore.QPoint(h.right() + m, h.top()),  # a la derecha
            QtCore.QPoint(h.left() - cw - m, h.top()),  # a la izquierda
        ]
        for p in cands:
            p = QtCore.QPoint(min(max(p.x(), 8), r.width() - cw - 8), min(max(p.y(), 8), r.height() - ch - 8))
            if not QtCore.QRect(p, QtCore.QSize(cw, ch)).intersects(h):
                return p
        # zona resaltada enorme (p. ej. la gráfica): tarjeta en una esquina dentro de ella
        return QtCore.QPoint(max(8, h.right() - cw - 16), max(8, h.top() + 16))

    def hole(self) -> QtCore.QRect:
        return QtCore.QRect(self._hole)

    # --- dibujo y eventos
    def paintEvent(self, ev):  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(10, 20, 30, 120))
        if not self._hole.isEmpty():
            pen = QtGui.QPen(QtGui.QColor(theme.current()["highlight"]), 3)
            p.setPen(pen)
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QtCore.QRectF(self._hole).adjusted(-2, -2, 2, 2), 6, 6)
        p.end()

    _KEYS = (QtCore.Qt.Key.Key_Escape, QtCore.Qt.Key.Key_Right, QtCore.Qt.Key.Key_Left)

    def eventFilter(self, obj, ev):  # noqa: N802
        et = ev.type()
        if obj is self.win and et in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.LayoutRequest):
            QtCore.QTimer.singleShot(0, self._relayout_safe)
            return False
        if et in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.ShortcutOverride) and ev.key() in self._KEYS                 and ev.modifiers() == QtCore.Qt.KeyboardModifier.NoModifier and self._owns_keyboard(obj):
            if et == QtCore.QEvent.Type.ShortcutOverride:
                ev.accept()  # que no se disparen los atajos de la ventana
            else:
                self.keyPressEvent(ev)
            return True
        return False

    def _owns_keyboard(self, obj) -> bool:
        """Solo con la ventana principal activa y sin diálogos ni menús abiertos encima."""
        if not self.isVisible() or QtWidgets.QApplication.activeModalWidget() is not None                 or QtWidgets.QApplication.activePopupWidget() is not None:
            return False
        return isinstance(obj, QtWidgets.QWidget) and obj.window() is self.win

    def _relayout_safe(self):
        try:
            self._layout()
        except RuntimeError:  # la capa ya se cerró
            pass

    def mousePressEvent(self, ev):  # noqa: N802
        ev.accept()  # fuera del hueco y de la tarjeta no se hace nada (evita cambios sin querer)

    def keyPressEvent(self, ev):  # noqa: N802
        k = ev.key()
        if k == QtCore.Qt.Key.Key_Escape:
            self.close()
        elif k in (QtCore.Qt.Key.Key_Right, QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter,
                   QtCore.Qt.Key.Key_Space):
            self.next()
        elif k == QtCore.Qt.Key.Key_Left:
            self.prev()
        else:
            super().keyPressEvent(ev)

    def closeEvent(self, ev):  # noqa: N802
        try:
            self.win.removeEventFilter(self)
            QtWidgets.QApplication.instance().removeEventFilter(self)
        except RuntimeError:
            pass
        self.finished.emit()
        super().closeEvent(ev)
