"""Ventana principal."""
from __future__ import annotations

import contextlib
import copy
import json
import os

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_CREDITS, APP_NAME, APP_NOTICE, APP_RELEASE_STATE, APP_SUBTITLE
from ..buildinfo import build_detail_html, version_label
from ..core.compute import DerivedCache, describe_operations
from ..core.model import MARKER_KINDS, DerivedChannel, Operation, Project, new_id
from ..dsp.transforms import OPERATIONS, TransformError
from ..io import importers as I
from ..io import project_io as P
from .annotations import AnnotationsMixin
from .channels import ChannelLayoutMixin
from .event_review import EventReviewMixin
from .import_dialog import ImportDialog
from .panels import ECGPanel, EvokedPanel, MarkerPanel, RegionPanel
from .results_export import ResultsExportMixin
from . import theme
from .signal_view import SignalView, Trace
from .widgets import MeasureTable, OperationDialog, TableBar, legend_label

# E110: marcadores de un latido ECG; se rotulan solo en el latido elegido
_ECG_BEAT_KINDS = frozenset(("R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin"))

FILTER_KINDS = {"pasabanda", "notch", "suavizado", "basal", "escala", "invertir", "absoluto"}
ROLE_SHORT = {"electrofisiologia": "EF", "ecg": "ECG", "estimulo": "Estím.", "otro": ""}


class _MarkerDelta:
    """E101: paso de deshacer de un solo marcador (copia de su estado anterior)."""

    __slots__ = ("marker",)

    def __init__(self, marker):
        self.marker = marker


def split_key(key: str) -> tuple[str, str]:
    """Claves de canal como texto: 'orig:<id>' | 'der:<id>' | 'rec:<id>'."""
    kind, _, ident = str(key).partition(":")
    return kind, ident


AVISO = ("Versión de investigación y laboratorio. Antes de interpretar, mire la calidad de la señal y los valores "
         "marcados REQUIERE REVISIÓN o NO EVALUABLE. Las mediciones están verificadas con señales sintéticas y bases "
         "públicas, no validadas clínicamente; la derivada y la integral concuerdan con LabChart en dos registros "
         "(Ayuda > Limitaciones conocidas).")

# S100 (S12): jerarquía de la misión (sección 36): Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados,
# Comparación, Exportación y Ayuda (Ctrl+1 … Ctrl+0). Las claves internas de los espacios anteriores se conservan
# (proyectos, preferencias y pruebas): «inicio» es Datos, «exploracion» es Señal e «informes» es Exportación.
WORKSPACES = [
    ("inicio", "Datos", "Datos: proyecto, registros e importación"),
    ("exploracion", "Señal", "Señal: canales, filtros, calidad, marcadores y regiones"),
    ("ecg", "ECG", "ECG: R, intervalos, HRV y calidad de señal"),
    ("presion", "Presión", "Presión arterial y pulso"),
    ("evocados", "Evocados", "Potenciales evocados: detección, medición y corrección"),
    ("multicanal", "Multicanal", "Varios canales: orden, superposición, referencia y sincronización"),
    ("resultados", "Resultados", "Tablas de resultados, bitácora y procedencia"),
    ("comparacion", "Comparación", "Medición manual frente a Señalidor (Bland y Altman por sujeto)"),
    # 1.2.0: pruebas estadísticas entre grupos y gráficas con significancia, al estilo de GraphPad Prism
    ("estadistica", "Estadística", "Pruebas entre grupos (t, ANOVA, no paramétricas) y gráficas con significancia"),
    ("informes", "Exportación", "Exportar resultados, informes y figuras"),
    ("ayuda", "Ayuda", "Guías, manual, atajos y actualizaciones"),
]
# espacios que siguen existiendo pero no tienen botón propio en la barra (se abren desde menús)
HIDDEN_WORKSPACES = [("procesamiento", "Procesamiento", "Canales derivados: derivada, integral, filtros, basal")]
# páginas centrales que no son la gráfica
_WS_PAGE = {"inicio": 0, "comparacion": 2, "ayuda": 3, "estadistica": 4}
_WS_SHORTCUT = {k: f"Ctrl+{(i + 1) % 10}" for i, k in enumerate(
    ("inicio", "exploracion", "ecg", "presion", "evocados", "multicanal", "resultados", "comparacion", "informes",
     "ayuda"))}
_WS_SHORTCUT["estadistica"] = "Ctrl+Shift+T"
# pestaña del panel de análisis y de resultados que abre cada espacio
_WS_RIGHT = {"exploracion": "Marcadores", "evocados": "Evocados", "ecg": "ECG", "procesamiento": "Procesamiento",
             "informes": "Informes", "resultados": None, "presion": "Presión", "multicanal": "Multicanal"}
_WS_RES = {"exploracion": 2, "evocados": 0, "ecg": 1, "presion": 5}


def filter_range_change(x_in, y_out, chunk: int = 1 << 20) -> float | None:
    """Cambio porcentual del rango total (máx − mín, sin NaN) de un canal filtrado respecto a su entrada.

    Se usa el rango completo y no percentiles: una respuesta evocada de 1–2 ms ocupa una fracción mínima
    de las muestras y quedaría fuera de cualquier percentil. Devuelve None si la entrada es constante.
    """
    def rng(a):
        lo, hi = np.inf, -np.inf
        for i in range(0, a.shape[0], chunk):
            s = np.asarray(a[i:i + chunk], dtype=np.float64)
            s = s[np.isfinite(s)]
            if s.size:
                lo, hi = min(lo, float(s.min())), max(hi, float(s.max()))
        return hi - lo if hi >= lo else np.nan
    r_in, r_out = rng(x_in), rng(y_out)
    if not np.isfinite(r_in) or r_in <= 0 or not np.isfinite(r_out):
        return None
    return float((r_out / r_in - 1.0) * 100.0)


def fit_to_available(frame: QtCore.QRect, client: QtCore.QSize, avail: QtCore.QRect,
                     minimum: QtCore.QSize) -> tuple[QtCore.QSize, QtCore.QPoint]:
    """Tamaño (sin marco) y posición (del marco) para que la ventana quepa en el área útil de la pantalla.

    El tamaño inicial (1500×920) no cabe en pantallas bajas: en 1920×1080 al 125 % la ventana tapaba con la
    barra de tareas la barra de estado y las últimas filas de resultados. Solo se reduce lo que sobra, sin bajar
    del mínimo de la ventana; si ya cabe, nada cambia."""
    dw = max(0, frame.width() - avail.width())
    dh = max(0, frame.height() - avail.height())
    size = QtCore.QSize(max(minimum.width(), client.width() - dw), max(minimum.height(), client.height() - dh))
    fw = frame.width() - (client.width() - size.width())
    fh = frame.height() - (client.height() - size.height())
    x = max(avail.x(), min(frame.x(), avail.x() + avail.width() - fw))
    y = max(avail.y(), min(frame.y(), avail.y() + avail.height() - fh))
    return size, QtCore.QPoint(x, y)


# 1.1.1: descripción corta de cada tipo de marcador para el menú «Tipo de marcador»
MARKER_KIND_HELP = {
    "evento": "inicio de un evento o estímulo",
    "pico_positivo": "pico positivo de una respuesta",
    "pico_negativo": "pico negativo de una respuesta",
    "inicio_respuesta": "inicio de la respuesta evocada",
    "fin_respuesta": "fin de la respuesta evocada",
    "R": "pico R del QRS",
    "P_inicio": "inicio de la onda P",
    "P_fin": "fin de la onda P",
    "QRS_inicio": "inicio del QRS (onda Q)",
    "QRS_fin": "fin del QRS (punto J)",
    "T_pico": "pico de la onda T",
    "T_fin": "fin de la onda T",
    "nota": "comentario de texto en un instante",
}


def settings() -> QtCore.QSettings:
    base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "efanalyzer")
    os.makedirs(base, exist_ok=True)
    return QtCore.QSettings(os.path.join(base, "efanalyzer.ini"), QtCore.QSettings.Format.IniFormat)


class _TilesFit(QtCore.QObject):
    """E110 (rediseño, fase A): las tarjetas de medias son lo último en recibir sitio. Se muestran solo si, con ellas,
    el resumen de texto (con sus avisos) sigue teniendo su hueco (prueba de P02-R1 a 200 px) y la tabla sigue
    cabiendo con al menos una fila (prueba de UX6b). Ocultas, sus valores siguen en la tabla y en la ayuda emergente
    del resumen."""

    MIN_PANEL = 240

    def __init__(self, panel: QtWidgets.QWidget, tiles: QtWidgets.QLabel):
        super().__init__(panel)
        self.panel, self.tiles, self.area = panel, tiles, None
        panel.installEventFilter(self)

    def watch_area(self, area: "_CompactTableArea"):
        self.area = area
        area.tiles_fit = self

    def eventFilter(self, obj, ev):  # noqa: N802 (API de Qt)
        if ev.type() == QtCore.QEvent.Type.Resize:
            self.apply()
        return False

    def apply(self):
        show = bool(self.tiles.text()) and self.panel.height() >= self.MIN_PANEL
        if show and self.area is not None:
            # altura del hueco de la tabla si las tarjetas no estuvieran, menos lo que ocuparían
            spacing = max(0, self.panel.layout().spacing()) if self.panel.layout() else 0
            cur = self.tiles.height() + spacing if self.tiles.isVisible() else 0
            free = self.area.height() + cur - (self.tiles.sizeHint().height() + spacing)
            show = free >= self.area.row_need()
        if show != self.tiles.isVisible():
            self.tiles.setVisible(show)


class _SummaryLabel(QtWidgets.QLabel):
    """Resumen estadístico de una tabla de resultados que se puede plegar para ver más filas.

    Plegado, el texto completo queda en el tooltip del botón «Resumen». Si el resumen contiene un aviso
    («⚠» o latidos con fiducial discrepante) se muestra siempre. La elección se guarda como preferencia.
    """
    WARN_MARKS = ("⚠", "discrepante")

    def make_toggle(self, name: str) -> QtWidgets.QToolButton:
        self._key = f"resultados/resumen_visible/{name}"
        self.toggle = QtWidgets.QToolButton()
        self.toggle.setCheckable(True)
        saved = settings().value(self._key)
        if saved is None:  # por defecto, plegado solo en pantallas bajas
            scr = QtGui.QGuiApplication.primaryScreen()
            show = scr is None or scr.availableGeometry().height() >= 800
        else:
            show = str(saved).lower() in ("true", "1")
        self.toggle.setChecked(show)
        self.toggle.toggled.connect(self._toggled)
        self._sync()
        return self.toggle

    def _toggled(self, on: bool):
        settings().setValue(self._key, bool(on))
        self._sync()

    def setText(self, text: str):
        super().setText(text)
        self._sync()
        box = getattr(self, "_box", None)
        if box is not None:
            box.fit()

    def plain_text(self) -> str:
        import re
        return re.sub(r"<[^>]+>", "", self.text() or "")

    def has_warning(self) -> bool:
        plain = self.plain_text()
        return any(m in plain for m in self.WARN_MARKS)

    def _sync(self):
        btn = getattr(self, "toggle", None)
        if btn is None:
            return
        plain = self.plain_text()
        warn = self.has_warning()
        visible = btn.isChecked() or warn
        self.setVisible(visible and bool(plain))
        box = getattr(self, "_box", None)
        if box is not None:  # P02-R1: plegado no deja un hueco en blanco
            box.setVisible(visible and bool(plain))
        btn.setText(("Resumen ▾" if visible else "Resumen ▸") + (" ⚠" if warn else ""))
        tip = "Resumen estadístico de la tabla: clic para mostrarlo u ocultarlo y ver más filas."
        if warn:
            tip += " Contiene avisos: se muestra siempre."
        btn.setToolTip(tip + (f"\n\n{plain}" if plain else ""))


class _SummaryBox(QtWidgets.QScrollArea):
    """P02-R1 (R1-150): hueco del resumen con la altura que su texto necesita para la anchura disponible.

    Defecto de P02 (captura del instalado al 150 %): con el panel «Resultados» bajo, el diseño reducía la etiqueta por
    debajo de esa altura (su mínimo es pequeño por el ajuste de línea) y conservaba el hueco de la tabla, de modo que
    la 3.ª línea salía cortada. Aquí la altura preferida es la del texto (como mucho MAX_LINES líneas) y el mínimo dos
    líneas enteras; si el panel no da para todo el texto aparece una barra vertical. Nunca queda texto cortado sin
    forma de leerlo. No cambia el texto ni oculta campos. (Con el tamaño exacto de la captura de P02 no caben a la vez
    leyenda, resumen de 3 líneas, barra y una línea de aviso: se ven 2 líneas y la barra.) Cuando hay barra, el área
    visible es siempre un número entero de líneas (`_snap`).
    """
    MAX_LINES = 6
    STRETCH = 50  # frente a 1 del hueco de la tabla

    def __init__(self, label: _SummaryLabel):
        super().__init__()
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # «Expanding»: si otro elemento es expansivo (el hueco de la tabla), solo los expansivos reciben el sobrante
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
        self._hint = 0
        self.viewport().setAutoFillBackground(False)  # mismo fondo que el panel, en tema claro y oscuro
        label.setAutoFillBackground(False)
        self.setWidget(label)
        label._box = self

    def fit(self):
        lab = self.widget()
        w = self.viewport().width()
        if lab is None or w <= 0:
            return
        need = lab.heightForWidth(w)
        if need <= 0:
            need = lab.sizeHint().height()
        line = lab.fontMetrics().lineSpacing()
        h = max(1, min(need, line * self.MAX_LINES + 4))
        # mínimo y altura preferida: dos líneas enteras; máximo: el texto entero. El espacio sobrante del panel llega
        # antes al resumen por su factor de estiramiento (STRETCH) que al hueco de la tabla
        mn = min(h, 2 * line + 4)
        if mn != self._hint or self.maximumHeight() != h or self.minimumHeight() != mn:
            self._hint = mn
            self.setMinimumHeight(mn)
            self.setMaximumHeight(h)
            self.updateGeometry()
        self._snap(need, line)

    def _snap(self, need: int, line: int):
        """Si el texto no cabe, el área visible muestra un número ENTERO de líneas (el sobrante queda como margen
        inferior) y la barra avanza de línea en línea: nunca media línea cortada en el borde (visto en el programa
        instalado al 150 y 175 %, P02-R1 ledger n.º 27)."""
        extra = 0
        if line > 0 and self.height() < need:
            extra = self.height() - max(1, self.height() // line) * line
        if self.viewportMargins().bottom() != extra:
            self.setViewportMargins(0, 0, 0, extra)
        sb = self.verticalScrollBar()
        if line > 0:
            sb.setSingleStep(line)
            self._line = line
            if not getattr(self, "_snap_connected", False):
                sb.valueChanged.connect(self._snap_value)
                self._snap_connected = True

    def _snap_value(self, v: int):
        ln = getattr(self, "_line", 0)
        sb = self.verticalScrollBar()
        if ln > 0 and v % ln and v != sb.maximum():
            sb.setValue(min(sb.maximum(), round(v / ln) * ln))

    def showEvent(self, e):  # noqa: N802 (API de Qt)
        super().showEvent(e)
        self.fit()

    def sizeHint(self):  # noqa: N802 (API de Qt)
        s = super().sizeHint()
        return QtCore.QSize(s.width(), self._hint or s.height())

    def minimumSizeHint(self):  # noqa: N802
        s = super().minimumSizeHint()
        return QtCore.QSize(s.width(), self.minimumHeight())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class _CompactTableArea(QtWidgets.QWidget):
    """Hueco de una tabla de resultados que, si no cabe ni una fila completa, muestra un aviso en su lugar.

    La tabla y el aviso ocupan el mismo hueco, así que el tamaño de los paneles no cambia. El aviso distingue
    resultados que no caben, análisis sin resultados y análisis no realizado; el recuento sale de las filas ya
    cargadas en la tabla (no se recalcula nada). El enlace del aviso pulsa el botón «Más filas» existente.
    """
    NOUNS = {"ecg": ("latido medido", "latidos medidos", "el análisis ECG"),
             "evocados": ("evento medido", "eventos medidos", "la medición de evocados"),
             "regiones": ("medición de región", "mediciones de región", "la medición de regiones")}
    # (estado, singular, plural): «1 automático sin revisar», «23 pendientes»
    STATE_ORDER = (("detectado_automaticamente", "automático sin revisar", "automáticos sin revisar"),
                   ("pendiente", "pendiente", "pendientes"), ("corregido", "corregido", "corregidos"),
                   ("revisado", "revisado", "revisados"), ("no_identificable", "no identificable", "no identificables"),
                   ("rechazado", "rechazado", "rechazados"))

    def __init__(self, table, kind: str, result, workspace, more_button: QtWidgets.QAbstractButton):
        super().__init__()
        self.table, self.kind, self._result, self._workspace, self.more = table, kind, result, workspace, more_button
        self.notice = QtWidgets.QLabel()
        self.notice.setObjectName(f"compact_{kind}")
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.notice.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop)
        self.notice.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.notice.setMargin(4)
        # sin tamaño mínimo propio: el hueco lo sigue fijando la tabla
        self.notice.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
        self.notice.linkActivated.connect(lambda _href: self.more.click())
        self.stack = QtWidgets.QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(table)
        self.stack.addWidget(self.notice)
        m = table.model_
        for sig in (m.modelReset, m.rowsInserted, m.rowsRemoved, table.proxy.modelReset,
                    table.proxy.rowsInserted, table.proxy.rowsRemoved, table.proxy.layoutChanged):
            sig.connect(self.refresh)
        table.horizontalHeader().sectionResized.connect(self.refresh)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (API de Qt)
        # P02-R1 (R1-150): el aviso con ajuste de línea hacía que el hueco pidiera su altura para la anchura (≈58 px)
        # y se la quitara al resumen; el hueco se adapta al espacio que le queda, no lo reclama
        return False

    def resizeEvent(self, ev):  # noqa: N802 (API de Qt)
        super().resizeEvent(ev)
        self.refresh()
        fit = getattr(self, "tiles_fit", None)
        if fit is not None:
            fit.apply()

    def row_need(self) -> int:
        """Altura que necesita la tabla para mostrar una fila completa (cabecera, fila, marco y barra si hace falta)."""
        t = self.table
        need = t.horizontalHeader().sizeHint().height() + t.verticalHeader().defaultSectionSize() + 2 * t.frameWidth()
        if t.horizontalHeader().length() > self.width() - t.verticalHeader().width() - 2 * t.frameWidth():
            need += t.horizontalScrollBar().sizeHint().height()
        return need

    def fits_one_row(self) -> bool:
        """¿Cabe al menos una fila completa? Depende solo del hueco, no de qué se muestre en él."""
        return self.height() >= self.row_need()

    def message(self) -> str:
        one, many, analysis = self.NOUNS.get(self.kind, self.NOUNS["regiones"])
        res = self._result()
        m, n = self.table.model_.rowCount(), self.table.proxy.rowCount()
        head = "<b>Vista compacta.</b> "
        # la tabla de región también muestra la comparación de segmentos, que se guarda con otra clave:
        # si hay filas cargadas, hay resultados aunque falte la clave
        if not res and m == 0:
            return head + f"Todavía no se ha realizado {analysis}: no hay resultados que mostrar."
        if m == 0:
            return head + f"{analysis[0].upper() + analysis[1:]} se realizó y no produjo resultados (0 filas)."
        txt = head + f"Hay <b>{m} {one if m == 1 else many}</b> que no caben en este panel"
        counts = {}
        for r in self.table.rows:
            s = r.get("estado_revision")
            if s:
                counts[s] = counts.get(s, 0) + 1
        parts = [f"{counts[k]} {one_s if counts[k] == 1 else many_s}" for k, one_s, many_s in self.STATE_ORDER
                 if counts.get(k)]
        if parts:
            txt += " (" + ", ".join(parts) + ")"
        txt += "."
        if n != m:
            txt += f" Con la búsqueda o el filtro actual se ven {n} de {m}."
        if self._workspace() == "resultados":
            txt += " Amplíe el panel o la ventana para verlos."
        else:
            txt += " Están disponibles en el espacio Resultados: pulse <a href='mas'>«Más filas»</a> para consultarlos."
        return txt

    def refresh(self, *_):
        compact = not self.fits_one_row()
        if compact:
            self.notice.setText(self.message())
            self.notice.setToolTip("La tabla no tiene altura para una fila completa. Ningún resultado se ha "
                                   "borrado ni modificado; la leyenda y los avisos de arriba siguen vigentes.")
        target = self.notice if compact else self.table
        if self.stack.currentWidget() is not target:
            self.stack.setCurrentWidget(target)

    def is_compact(self) -> bool:
        return self.stack.currentWidget() is self.notice


class EcgPaperHeader(QtWidgets.QFrame):
    """Cabecera sobre papel milimetrado de ECG (cuadrícula de 1 mm y 5 mm). E101: sin el trazo con plumilla de S100, que
    pertenecía al logotipo sustituido; la marca es solo el logotipo de P02-R1."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("papel_ecg")
        self.setMinimumHeight(150)

    def paintEvent(self, e):  # noqa: N802 (API de Qt)
        t = theme.current()
        p = QtGui.QPainter(self)
        r = self.rect()
        p.fillRect(r, QtGui.QColor(t["paper_bg"]))
        step = 8
        minor, major = QtGui.QPen(QtGui.QColor(t["paper_minor"]), 1), QtGui.QPen(QtGui.QColor(t["paper_major"]), 1)
        for i, x in enumerate(range(0, r.width(), step)):
            p.setPen(major if i % 5 == 0 else minor)
            p.drawLine(x, 0, x, r.height())
        for i, y in enumerate(range(0, r.height(), step)):
            p.setPen(major if i % 5 == 0 else minor)
            p.drawLine(0, y, r.width(), y)
        p.end()
        super().paintEvent(e)


class WelcomePage(QtWidgets.QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        outer = QtWidgets.QVBoxLayout(self)
        outer.addStretch(1)
        box = QtWidgets.QFrame()
        box.setObjectName("tarjeta")
        box.setMaximumWidth(780)
        lay = QtWidgets.QVBoxLayout(box)
        lay.setContentsMargins(28, 24, 28, 22)
        lay.setSpacing(12)
        paper = EcgPaperHeader()
        head = QtWidgets.QHBoxLayout(paper)
        head.setContentsMargins(18, 12, 18, 40)
        self.logo = QtWidgets.QLabel()
        self.logo.setPixmap(theme.logo_pixmap(88))
        self.logo.setFixedSize(92, 92)
        head.addWidget(self.logo)
        t = QtWidgets.QLabel(f"<div style='font-size:26pt;font-weight:600'>{APP_NAME}</div>"
                             f"<div style='font-size:11pt'>{APP_SUBTITLE}</div>")
        t.setTextFormat(QtCore.Qt.TextFormat.RichText)
        ver = QtWidgets.QLabel(f"Versión {version_label()} · {APP_NOTICE}")
        ver.setObjectName("sutil")
        ver.setWordWrap(True)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(t)
        col.addWidget(ver)
        head.addLayout(col, 1)
        lay.addWidget(paper)
        warn = QtWidgets.QLabel(AVISO)
        warn.setObjectName("aviso")
        warn.setWordWrap(True)
        lay.addWidget(warn)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(10)
        actions = [
            ("nuevo", "Nuevo proyecto", "Crear un proyecto vacío", win.new_project),
            ("abrir", "Abrir proyecto…", "Abrir un archivo .efproj", win.open_project),
            ("importar", "Importar registro…", "TXT/CSV (exportación de texto de LabChart) o XLSX", win.import_file),
            ("lote", "Análisis automático por lotes…", "Analiza una carpeta de registros y deja un resumen con lo que "
             "hay que revisar", win.batch_analyze),
            ("sintetico", "Datos sintéticos de demostración…", "Ejemplos con solución conocida, identificados como "
             "sintéticos", win.generate_synthetic),
            ("ayuda", "Recorrido guiado", "Recuadros paso a paso que muestran dónde está cada cosa (también en "
             "Ayuda › Recorridos guiados)", lambda: win.start_tour("general")),
        ]
        self._buttons = []
        for i, (ic, label, tip, fn) in enumerate(actions):
            b = QtWidgets.QPushButton(label)
            b.setObjectName("primario" if i in (2, 3) else "accion_inicio")
            b.setMinimumHeight(48)
            b.setIconSize(QtCore.QSize(22, 22))
            b.setToolTip(tip)
            b.clicked.connect(fn)
            self._buttons.append((b, ic))
            grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addWidget(QtWidgets.QLabel("<b>Proyectos recientes</b>"))
        self.recent = QtWidgets.QListWidget()
        self.recent.setMinimumHeight(120)
        # S100: el aviso de lista vacía (y rutas largas) se ajusta al ancho en vez de salir cortado con barra horizontal
        self.recent.setWordWrap(True)
        self.recent.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        self.recent.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.recent.itemDoubleClicked.connect(lambda it: win.open_project(it.data(QtCore.Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.recent)
        h = QtWidgets.QHBoxLayout()
        h.addStretch(1)
        h.addWidget(box, 3)
        h.addStretch(1)
        outer.addLayout(h)
        outer.addStretch(2)
        self.refresh_icons()
        self.reload()

    def refresh_icons(self):
        from . import icons
        for b, ic in self._buttons:
            col = theme.current()["highlight_text"] if b.objectName() == "primario" else None
            b.setIcon(icons.icon(ic, col))

    def reload(self):
        self.recent.clear()
        for p in self.win.recent_projects():
            it = QtWidgets.QListWidgetItem(f"{os.path.basename(p)}    ·    {os.path.dirname(p)}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, p)
            self.recent.addItem(it)
        if not self.recent.count():  # S100: una lista vacía dice qué hacer
            it = QtWidgets.QListWidgetItem("Aún no hay proyectos recientes. Importe un registro (Ctrl+I) o abra un "
                                           "proyecto (Ctrl+O); los ejemplos sintéticos están en «Datos sintéticos».")
            it.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            self.recent.addItem(it)


def fit_images(doc: QtGui.QTextDocument, base_dir: str, max_width: int) -> int:
    """Reduce las imágenes más anchas que max_width (conservando la proporción). Devuelve cuántas cambió."""
    changed = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            fmt = frag.charFormat()
            if fmt.isImageFormat():
                imf = fmt.toImageFormat()
                img = QtGui.QImage(os.path.join(base_dir, imf.name()))
                if not img.isNull() and img.width() > max_width:
                    imf.setWidth(max_width)
                    imf.setHeight(img.height() * max_width / img.width())
                    changed.append((frag.position(), frag.length(), imf))
            it += 1
        block = block.next()
    for pos, n, imf in changed:
        cur = QtGui.QTextCursor(doc)
        cur.setPosition(pos)
        cur.setPosition(pos + n, QtGui.QTextCursor.KeepAnchor)
        cur.setCharFormat(imf)
    return len(changed)


class MainWindow(EventReviewMixin, ChannelLayoutMixin, ResultsExportMixin, AnnotationsMixin, QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = Project()
        self.cache = DerivedCache()
        self.rec_id: str | None = None
        self.hidden: set = set()
        self._time_cache: dict = {}
        self._undo: list = []
        self._redo: list = []
        self._undo_hold = 0
        self.setWindowTitle(f"{APP_NAME} {version_label()}")
        self.resize(1500, 920)

        self.stack = QtWidgets.QStackedWidget()
        self.welcome = WelcomePage(self)
        self.view = SignalView()
        # La pila toma como mínimo el de su página más grande aunque esté oculta: sin el área desplazable, la
        # página de inicio (≈712×520) impedía reducir la ventana por debajo de ≈1319×800 y no cabía en 1366×768.
        welcome_scroll = QtWidgets.QScrollArea()
        welcome_scroll.setWidgetResizable(True)
        welcome_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        welcome_scroll.setWidget(self.welcome)
        self.stack.addWidget(welcome_scroll)  # índice 0: inicio
        self.stack.addWidget(self.view)  # índice 1: señal
        from .comparison import ComparisonPage
        from .help_page import HelpPage
        self.comparison = ComparisonPage(self)
        self.help_page = HelpPage(self)
        # dentro de áreas desplazables: una página oculta no puede fijar el tamaño mínimo de la ventana (1366×768)
        for page in (self.comparison, self.help_page):
            sc = QtWidgets.QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            sc.setWidget(page)
            self.stack.addWidget(sc)  # índices 2 (comparación) y 3 (ayuda)
        from .stats_page import StatsPage
        self.stats_page = StatsPage(self)
        self.stats_page.setMinimumWidth(1000)
        sc = QtWidgets.QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        sc.setWidget(self.stats_page)
        self.stack.addWidget(sc)  # índice 4: estadística
        # L01: barra de contexto encima de la señal (registro, canal, especie, preajuste, estado, versión)
        from .context_bar import ContextBar
        self.context_bar = ContextBar(self)
        central = QtWidgets.QWidget()
        cl = QtWidgets.QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.context_bar)
        cl.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self._build_docks()
        for sig in (self.ecg.preset.currentIndexChanged, self.ecg.sig.currentIndexChanged):
            sig.connect(lambda *_: self.context_bar.refresh())
        self._init_event_review()
        self._build_actions()
        self._watch_panel_params()
        self._build_status()
        self.view.regionChanged.connect(self._on_region_changed)
        self.view.markerMoved.connect(self._on_marker_moved)
        self.view.plotClicked.connect(self._on_plot_clicked)
        self.view.regionContext.connect(self._region_menu)
        self.view.markerContext.connect(self._marker_menu)
        self.view.cursorText.connect(lambda s: self.cursor_label.setText(s))
        self.view.cursorsMoved.connect(self._on_cursors)
        self._marker_timer = QtCore.QTimer(self)
        self._marker_timer.setSingleShot(True)
        self._marker_timer.setInterval(200)
        self._marker_timer.timeout.connect(lambda: self.redraw_markers(reload_panel=False))
        self.view.xRangeChanged.connect(self._marker_timer.start)
        self._autosave_timer = QtCore.QTimer(self)
        self._autosave_timer.setInterval(int(float(os.environ.get("EF_AUTOGUARDADO_MIN", "5")) * 60_000))
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start()
        self.refresh_icons()
        self._set_workspace(False)

    # ================================================================ construcción
    def _build_docks(self):
        self.tree = QtWidgets.QTreeWidget()
        # E110 (rediseño): sin cabecera (el título del panel ya dice «Proyecto»); el estado del registro va en una
        # segunda columna que nunca se recorta y el nombre cede el sitio
        self.tree.setHeaderLabels(["Proyecto", "Estado"])
        self.tree.setHeaderHidden(True)
        _hh = self.tree.header()
        _hh.setStretchLastSection(False)
        _hh.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        _hh.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemChanged.connect(self._tree_changed)
        self.tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.itemClicked.connect(self._tree_clicked)
        self.dock_tree = QtWidgets.QDockWidget("Proyecto", self)
        self.dock_tree.setObjectName("dock_tree")
        self.dock_tree.setWidget(self.tree)
        self.dock_tree.setMinimumWidth(170)  # con escalado alto la ventana estrecha lo dejaba ilegible
        self.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, self.dock_tree)

        self.evoked = EvokedPanel(self)
        self.ecg = ECGPanel(self)
        self.regions_panel = RegionPanel(self)
        self.markers_panel = MarkerPanel(self)
        from .workspaces import ProcessingPanel, ReportsPanel
        self.processing_panel = ProcessingPanel(self)
        self.reports_panel = ReportsPanel(self)
        # P02: cambiar el canal del panel ECG o de evocados cambia el resultado que se ve (o lo deja vacío)
        self.ecg.sig.currentIndexChanged.connect(lambda *_: self._sync_active_results())
        self.evoked.sig.currentIndexChanged.connect(lambda *_: self._sync_active_results())
        tabs = QtWidgets.QTabWidget()
        from .pressure_panel import PressurePanel
        self.pressure = PressurePanel(self)  # S100 (S10)
        tabs.addTab(self.evoked, "Evocados")
        tabs.addTab(self.ecg, "ECG")
        tabs.addTab(self.pressure, "Presión")
        tabs.addTab(self.regions_panel, "Regiones")
        tabs.addTab(self.markers_panel, "Marcadores")
        tabs.addTab(self.processing_panel, "Procesamiento")
        from .multichannel_panel import MultichannelPanel
        self.multichannel_panel = MultichannelPanel(self)  # S100 (S12)
        tabs.addTab(self.multichannel_panel, "Multicanal")
        tabs.addTab(self.reports_panel, "Informes")
        self.right_tabs = tabs
        self.dock_an = QtWidgets.QDockWidget("Análisis", self)
        self.dock_an.setObjectName("dock_an")
        self.dock_an.setWidget(tabs)
        self.dock_an.setMinimumWidth(330)
        self.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, self.dock_an)

        self.res_tabs = QtWidgets.QTabWidget()
        self.tbl_ev = MeasureTable(name="evocados")
        self.tbl_ecg = MeasureTable(name="ecg")
        self.tbl_reg = MeasureTable(name="regiones")
        for tbl in (self.tbl_ev, self.tbl_ecg, self.tbl_reg):
            tbl.load_hidden()
        self.sum_ev = _SummaryLabel()
        self.sum_ecg = _SummaryLabel()
        self.compact_areas: dict[str, _CompactTableArea] = {}
        for tbl, summ, name in ((self.tbl_ev, self.sum_ev, "Resultados evocados"),
                                (self.tbl_ecg, self.sum_ecg, "Resultados ECG"),
                                (self.tbl_reg, None, "Mediciones de región")):
            w = QtWidgets.QWidget()
            l = QtWidgets.QVBoxLayout(w)
            l.setContentsMargins(2, 2, 2, 2)
            l.setSpacing(2)  # más altura para las filas en pantallas pequeñas
            l.addWidget(legend_label())
            if summ is self.sum_ecg:
                # E110 (rediseño, fase A): medias en tarjetas, en su propia fila; el resumen de texto conserva su hueco
                self.tiles_ecg = QtWidgets.QLabel()
                self.tiles_ecg.setTextFormat(QtCore.Qt.TextFormat.RichText)
                self.tiles_ecg.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
                self.tiles_ecg.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
                self.tiles_ecg.hide()
                l.addWidget(self.tiles_ecg)
                self._tiles_fit = _TilesFit(w, self.tiles_ecg)
            if summ is not None:
                summ.setWordWrap(True)
                summ.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
                l.addWidget(_SummaryBox(summ), _SummaryBox.STRETCH)  # P02-R1 (R1-150): sin recorte en paneles bajos
            bar_row = QtWidgets.QHBoxLayout()
            bar_row.addWidget(TableBar(tbl), 1)
            if summ is not None:
                bar_row.addWidget(summ.make_toggle(name))
            bm = QtWidgets.QToolButton()
            bm.setText("Más filas")
            bm.setToolTip("Abre el espacio de trabajo «Resultados» (barra lateral): la tabla ocupa media ventana y "
                          "se ven más latidos. Para volver, use «Exploración» o «ECG» en la barra lateral. "
                          "No cambia la disposición guardada de los demás espacios.")
            bm.clicked.connect(lambda _=False: self.set_workspace("resultados"))
            bar_row.addWidget(bm)
            bx = QtWidgets.QPushButton("Exportar…")
            bx.setToolTip("Esta tabla con las columnas y filas elegidas (Excel, CSV o TXT), con vista previa. "
                          "Para elegir registros, informes y el libro científico: Archivo > Exportar resultados "
                          "(Ctrl+E)")
            bx.clicked.connect(lambda _=False, n=name: self.export_center(
                {"Resultados evocados": "evocados", "Resultados ECG": "ecg"}.get(n, "regiones")))
            bar_row.addWidget(bx)
            l.addLayout(bar_row)
            kind = {"Resultados evocados": "evocados", "Resultados ECG": "ecg"}.get(name, "regiones")
            area = _CompactTableArea(tbl, kind, lambda k=kind: self.project.results.get(k),
                                     lambda: getattr(self, "workspace", ""), bm)
            self.compact_areas[kind] = area
            if summ is self.sum_ecg:
                self._tiles_fit.watch_area(area)
            # P02-R1 (R1-150): el hueco de la tabla no reclama su altura preferida y su mínimo es una línea del aviso
            # «vista compacta» (no el de la tabla, que sin filas visibles no aporta nada): si falta sitio, el resumen
            # recibe antes su altura. Con sitio de sobra no cambia nada (stretch 1)
            area.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Ignored)
            area.setMinimumHeight(area.notice.fontMetrics().lineSpacing() + 12)
            l.addWidget(area, 1)
            self.res_tabs.addTab(w, name)
        self.tbl_ev.cellDoubleClicked.connect(self._goto_event_row)
        self.tbl_ecg.cellDoubleClicked.connect(self._goto_ecg_row)
        self.tbl_ev.rowMenuRequested.connect(lambda rows, pos: self._row_menu("evocados", rows, pos))
        self.tbl_ecg.rowMenuRequested.connect(lambda rows, pos: self._row_menu("ecg", rows, pos))
        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.res_tabs.addTab(self.log_view, "Bitácora")
        self.prov_view = QtWidgets.QPlainTextEdit()
        self.prov_view.setReadOnly(True)
        self.res_tabs.addTab(self.prov_view, "Procedencia y avisos")
        self._build_pressure_results()  # S100: al final (índices 0–4 sin cambios)
        self.res_tabs.currentChanged.connect(lambda i: self._refresh_text_tabs())
        self.dock_res = QtWidgets.QDockWidget("Resultados", self)
        self.dock_res.setObjectName("dock_res")
        self.dock_res.setWidget(self.res_tabs)
        self.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, self.dock_res)
        self.resizeDocks([self.dock_res], [300], QtCore.Qt.Orientation.Vertical)

    def _act(self, menu, text, fn, shortcut=None, tip=None, checkable=False):
        a = QtGui.QAction(text, self)
        if shortcut:
            a.setShortcut(QtGui.QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(tip)
        a.setCheckable(checkable)
        if checkable:
            a.toggled.connect(fn)
        else:
            a.triggered.connect(lambda checked=False: fn())
        if menu is not None:
            menu.addAction(a)
        return a

    def _build_actions(self):
        mb = self.menuBar()
        m = mb.addMenu("&Archivo")
        self._act(m, "&Nuevo proyecto", self.new_project, "Ctrl+N")
        self._act(m, "&Abrir proyecto…", self.open_project, "Ctrl+O")
        self.a_save = self._act(m, "&Guardar", self.save_project, "Ctrl+S")
        self._act(m, "Guardar &como…", lambda: self.save_project(as_new=True), "Ctrl+Shift+S")
        m.addSeparator()
        self._act(m, "&Importar registro…", self.import_file, "Ctrl+I")
        self._act(m, "Metadatos experimentales del registro…", lambda: self.edit_experiment(self.rec_id))
        self._act(m, "Importar exportaciones de un mismo registro (combinar canales)…", self.import_combined,
                  tip="Varios TXT exportados de LabChart, un canal por archivo, del mismo registro y momento")
        self._act(m, "Generar datos &sintéticos…", self.generate_synthetic)
        m.addSeparator()
        self._act(m, "&Exportar resultados…", self.export_guided, "Ctrl+E",
                  tip="Qué registros (actual, seleccionados o todos), qué contenido y en qué formato: Excel "
                      "científico, CSV, informes HTML y PDF, señales; con resumen y vista previa")
        self._act(m, "Centro de exportación por tabla (columnas y filas)…", self.export_center,
                  tip="Una tabla con las columnas y filas elegidas, en XLSX, CSV o TXT, con vista previa")
        self._act(m, "Exportar &mediciones (XLSX/CSV, todo)…", self.export_measurements, "Ctrl+Shift+E")
        self._act(m, "Exportar &canales visibles (CSV)…", self.export_channels)
        self._act(m, "Exportar marca&dores (CSV)…", self.export_markers)
        self._act(m, "Informe inte&grado del estudio (PDF o HTML)…", self.export_integrated_report,
                  tip="Registros elegidos con ECG completo, latido y pulso representativos, resultados y trazabilidad")
        self._act(m, "Exportar &informe completo (HTML o PDF)…", self.export_report)
        self._act(m, "Exportar &paquete para publicación…", self.export_publication_package,
                  tip="Figuras SVG/PDF vectoriales y PNG 300/600 ppp, tablas XLSX y CSV, métodos y procedencia")
        self._act(m, "Exportar informe &breve (HTML o PDF)…", self.export_brief_report,
                  tip="Una o dos páginas: medias, DE, n real, disponibilidad, figura y advertencias principales")
        self._act(m, "Exportar &texto con perfiles (CSV o tabulado)…", self.export_text,
                  tip="Mediciones, señales, eventos y metadatos; separador, decimal y codificación a elegir")
        self._act(m, "Exportar canales como texto tipo LabChart…", self.export_labchart_text)
        self._act(m, "Exportar evocados con el formato de la hoja del laboratorio (XLSX)…", self.export_lab_sheet)
        self._act(m, "&Generador de figuras científicas…", self.show_figures, "Ctrl+Shift+G",
                  tip="Tacograma, Poincaré y comparación entre grupos con el animal como unidad")
        m.addSeparator()
        self._act(m, "Vaciar caché de datos de proyectos grandes", self.clear_cache)
        self._act(m, "Exportar &figura (PNG o SVG)…", self.export_png)
        m.addSeparator()
        self._act(m, "&Perfiles de análisis…", self.show_profiles, "Ctrl+Shift+P",
                  tip="Perfiles reutilizables: evocados, ECG de rata, exploratorio y los del usuario")
        self._act(m, "Cargar plantilla de análisis (formato anterior)…", self.load_template)
        m.addSeparator()
        self._act(m, "Pantalla de &inicio", lambda: self._set_workspace(False))
        self._act(m, "&Salir", self.close, "Ctrl+Q")

        e = mb.addMenu("&Editar")
        self._menu_edit = e
        self.a_undo = self._act(e, "Deshacer", self.undo, "Ctrl+Z")
        self.a_undo.setEnabled(False)
        self.a_redo = self._act(e, "Rehacer", self.redo)
        self.a_redo.setShortcuts([QtGui.QKeySequence("Ctrl+Y"), QtGui.QKeySequence("Ctrl+Shift+Z")])
        self.a_redo.setEnabled(False)
        e.addSeparator()
        nm = e.addMenu("Nomenclatura de las mediciones")
        grp = QtGui.QActionGroup(self)
        self.a_nom = {}
        for mode, label in (("morfologica", "Morfológica (describe la forma; predeterminada)"),
                            ("protocolo", "Del protocolo del laboratorio (interpretación fisiológica)")):
            a = QtGui.QAction(label, self)
            a.setCheckable(True)
            a.setChecked(mode == "morfologica")
            a.triggered.connect(lambda _=False, m=mode: self.set_nomenclature(m))
            grp.addAction(a)
            nm.addAction(a)
            self.a_nom[mode] = a
        s = mb.addMenu("&Señal")
        self.sig_actions = []
        for kind in ("derivada", "integral", None, "basal", "pasabanda", "notch", "suavizado", None,
                     "invertir", "absoluto", "escala"):
            if kind is None:
                s.addSeparator()
                continue
            self.sig_actions.append(self._act(s, OPERATIONS[kind].label + "…", lambda k=kind: self.apply_operation(k)))
        s.addSeparator()
        self._act(s, "Control de &calidad del registro…", self.show_quality, "Ctrl+K",
                  tip="Saturación, muestras ausentes, saltos, tramos planos, ruido, deriva y medidas de baja confianza")
        self._act(s, "Espectro de potencia…", self.show_spectrum, "Ctrl+P")
        self._act(s, "Tendencia de mediciones…", self.show_trend, "Ctrl+T")
        s.addSeparator()
        a_ref = self._act(s, "Mostrar original de referencia en canales filtrados", self._toggle_ref, checkable=True)
        a_ref.blockSignals(True)
        a_ref.setChecked(True)
        a_ref.blockSignals(False)
        an = mb.addMenu("A&nálisis")
        self.a_auto = self._act(an, "Análisis &automático del registro", self.auto_analyze, "Ctrl+R",
                                tip="Funciones de canal, eventos, evocados, ECG con fiduciales desde el promedio y "
                                    "control de calidad, en un paso; deja la lista de lo que hay que revisar")
        self.a_auto_import = self._act(an, "Analizar automáticamente al importar", self.set_auto_on_import,
                                       checkable=True, tip="Al importar un registro, ejecuta el análisis automático "
                                       "y muestra lo que hay que revisar (se puede cancelar)")
        self.a_auto_import.blockSignals(True)
        self.a_auto_import.setChecked(self.auto_on_import())
        self.a_auto_import.blockSignals(False)
        self._act(an, "Análisis automático por &lotes…", self.batch_analyze, "Ctrl+Shift+R",
                  tip="Analiza una carpeta o varios archivos sin tocar el proyecto abierto")
        self.a_qc = self._act(an, "Control de calidad de resultados ECG (recomendado)", self.set_quality_control,
                              checkable=True,
                              tip="Evalúa la calidad del ECG por ventana y no entrega RR, FC ni intervalos de tramos sin "
                                  "evidencia (NO EVALUABLE); los latidos de confianza baja quedan como REQUIERE REVISIÓN")
        self.a_qc.blockSignals(True)
        self.a_qc.setChecked(self.quality_control_enabled())
        self.a_qc.blockSignals(False)
        an.addSeparator()
        self._act(an, "Bandeja de revisión: eventos y latidos dudosos", self.review_doubtful, "Ctrl+Shift+D",
                  tip="Filtra las filas con medidas pendientes, incompletas o de baja calidad y las recorre en la "
                      "vista detallada (Siguiente/Anterior siguen el filtro)")
        self._act(an, "Ver el último informe automático", self.show_auto_report)
        self._act(an, "Comparar condiciones…", self.compare_conditions,
                  tip="Estadística por condición de los eventos incluidos del registro activo")
        self._act(an, "Curva entrada-salida…", self.show_input_output,
                  tip="Media por intensidad de estímulo y ajuste de Boltzmann (del análisis automático)")
        v = mb.addMenu("&Vista")
        self._act(v, "Ajustar todo", self.view.view_all, "F")
        self._act(v, "Autoescala vertical", self.view.auto_y, "Y")
        self._act(v, "Acercar (tiempo)", lambda: self.view.zoom_x(0.5), "+")
        self._act(v, "Alejar (tiempo)", lambda: self.view.zoom_x(2.0), "-")
        self._act(v, "Desplazar izquierda", lambda: self.view.pan_x(-0.25), "Left")
        self._act(v, "Desplazar derecha", lambda: self.view.pan_x(0.25), "Right")
        self._act(v, "Página siguiente", lambda: self.view.pan_x(1.0), "PgDown")
        self._act(v, "Página anterior", lambda: self.view.pan_x(-1.0), "PgUp")
        rr_tip = ("Recorre solo los latidos ECG con RR atípico (RR/FC pendiente de revisión). Visitar un latido no "
                  "lo marca como revisado. Para el resto de lo pendiente (fiduciales asistidos, eventos evocados) "
                  "use la Bandeja de revisión (Ctrl+Shift+D).")
        self._act(v, "Siguiente RR atípico", lambda: self.goto_review(+1), "Ctrl+Right", tip=rr_tip)
        self._act(v, "RR atípico anterior", lambda: self.goto_review(-1), "Ctrl+Left", tip=rr_tip)
        self._act(v, "Ir a tiempo…", self.goto_time, "Ctrl+G")
        self.a_cursors = self._act(v, "Cursores A/B", self._toggle_cursors, "C", checkable=True,
                                   tip="Dos cursores verticales: Δt, 1/Δt y ΔY de cada canal")
        v.addSeparator()
        self._build_overlay_menu(v)
        self._act(v, "Unidades de presentación…", self.edit_display_units,
                  tip="Unidades en tablas, anotaciones y vista detallada (los datos no cambian)")
        v.addSeparator()
        for d in (self.dock_tree, self.dock_an, self.dock_res):
            v.addAction(d.toggleViewAction())
        v.addSeparator()
        self.a_dark = self._act(v, "Tema oscuro", self.set_dark_theme, checkable=True)
        self.a_dark.blockSignals(True)
        self.a_dark.setChecked(theme.name() == "oscuro")
        self.a_dark.blockSignals(False)
        h = mb.addMenu("A&yuda")
        self._act(h, "Acerca de y limitaciones", self.about)
        self._act(h, "Manual de usuario", self.show_guide, "F1")
        tm = h.addMenu("Recorridos guiados (recuadros paso a paso)")
        for key, label in (("general", "Recorrido general de la pantalla"),
                           ("ecg", "ECG: analizar y corregir marcadores"),
                           ("exportar", "Exportar resultados"),
                           ("estadistica", "Estadística: comparar grupos y graficar")):
            self._act(tm, label, lambda k=key: self.start_tour(k))
        self._act(h, "Atajos y uso del visor", self.help_view)
        h.addSeparator()
        from ..update import trust as _trust
        # P01: sin raíz de confianza en la aplicación no hay servicio; el rótulo no debe sugerir uno activo
        self._act(h, ("Buscar actualizaciones… (experimental)" if _trust.trusted_keys()
                      else "Actualizaciones (desactivadas en esta versión)…"), self.check_updates)

        # barra lateral de espacios de trabajo
        nav = QtWidgets.QToolBar("Espacios de trabajo", self)
        nav.setObjectName("nav")
        nav.setMovable(False)
        nav.setFloatable(False)
        nav.setIconSize(QtCore.QSize(22, 22))
        nav.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        nav.toggleViewAction().setEnabled(False)
        self.addToolBar(QtCore.Qt.ToolBarArea.LeftToolBarArea, nav)
        self.nav = nav
        nav.installEventFilter(self)  # S100: ajuste a la altura disponible (_fit_nav)
        self.ws_group = QtGui.QActionGroup(self)
        self.ws_group.setExclusive(True)
        self.ws_actions = {}
        for i, (key, label, tip) in enumerate(WORKSPACES + HIDDEN_WORKSPACES):
            a = QtGui.QAction(label, self)
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, k=key: self.set_workspace(k))
            self.ws_group.addAction(a)
            if i < len(WORKSPACES):
                # Ctrl+1 … Ctrl+0 se conservan como antes de 1.2.0; Estadística (nueva) usa Ctrl+Shift+T
                seq = _WS_SHORTCUT.get(key)
                a.setToolTip(f"{tip} ({seq})" if seq else tip)
                if seq:
                    a.setShortcut(QtGui.QKeySequence(seq))
                nav.addAction(a)
            else:
                a.setToolTip(tip)
            self.ws_actions[key] = a
        w_menu = mb.addMenu("&Espacios")
        for key, a in self.ws_actions.items():
            w_menu.addAction(a)
        w_menu.addSeparator()
        self._act(w_menu, "Restablecer la disposición de este espacio", self.reset_workspace_layout)

        tb = self.addToolBar("Herramientas")
        self.toolbar = tb
        tb.setObjectName("tb_main")
        tb.setIconSize(QtCore.QSize(18, 18))
        tb.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.a_import_tb = self._act(None, "Importar", self.import_file, tip="Importar registro (Ctrl+I)")
        tb.addAction(self._icon(self.a_import_tb, "importar"))
        self.a_save_tb = self._act(
            None, "Guardar", self.save_project,
            tip="Guardar proyecto (Ctrl+S): guarda el trabajo en Señalidor (señales, marcadores y resultados) para "
                "seguir después. No crea tablas de resultados; para eso use «Exportar» (Ctrl+E).")
        tb.addAction(self._icon(self.a_save_tb, "guardar"))
        # 1.1.1: en la barra el botón dice solo «Deshacer» (qué se deshace va en la descripción emergente). Con el
        # texto completo («Deshacer: mover marcador») la barra crecía al corregir y empujaba fuera de la vista el
        # selector del tipo de marcador.
        self.a_undo.setIconText("Deshacer")
        tb.addAction(self._icon(self.a_undo, "deshacer"))
        tb.addSeparator()
        self.a_auto_tb = self._act(None, "Analizar todo", self.auto_analyze,
                                   tip="Análisis automático del registro (Ctrl+R)")
        tb.addAction(self._icon(self.a_auto_tb, "automatico"))
        self.a_export_tb = self._act(None, "Exportar", self.export_guided,
                                     tip="Exportar resultados (Ctrl+E): elija registros, contenido y formato (Excel "
                                         "científico, CSV, informes HTML o PDF) para usarlos fuera de Señalidor. "
                                         "No guarda el proyecto; para eso use «Guardar» (Ctrl+S).")
        tb.addAction(self._icon(self.a_export_tb, "exportar"))
        tb.addSeparator()
        tb.addWidget(QtWidgets.QLabel(" Registro: "))
        self.rec_combo = QtWidgets.QComboBox()
        self.rec_combo.setMinimumWidth(220)
        self.rec_combo.currentIndexChanged.connect(self._rec_combo_changed)
        tb.addWidget(self.rec_combo)
        tb.addSeparator()
        tb.addAction(self._icon(self._act(None, "Región", lambda: self.new_region("analisis"),
                                          tip="Nueva región de análisis"), "region"))
        tb.addAction(self._icon(self._act(None, "Basal", lambda: self.new_region("basal"),
                                          tip="Nueva región basal"), "basal"))
        self.a_marker = self._act(None, "Añadir marcador", self._on_marker_mode, checkable=True,
                                  tip="Con esta opción activa, un clic en la gráfica añade un marcador del tipo elegido")
        # 1.1.1: el tipo se elige en el menú del propio botón (flecha ▾) y en Editar › Añadir marcador. En 1.1.0 era
        # una lista aparte al final de la barra y, con el rediseño, quedaba oculta en el desbordamiento: no se podía
        # elegir QRS_inicio, QRS_fin, etc. `marker_kind` sigue guardando el tipo elegido (no se muestra).
        self.marker_kind = QtWidgets.QComboBox()
        for k in MARKER_KINDS:
            self.marker_kind.addItem(k, k)
        self.marker_kind_menu = QtWidgets.QMenu("Tipo de marcador", self)
        self.marker_kind_menu.setToolTipsVisible(True)
        # casilla para activar o desactivar el modo desde el menú (Editar › Añadir marcador o la flecha del botón)
        self.a_marker_on = QtGui.QAction("Añadir con clic (activo)", self)
        self.a_marker_on.setCheckable(True)
        self.marker_kind_menu.addAction(self.a_marker_on)
        self.marker_kind_menu.addSeparator()
        grp = QtGui.QActionGroup(self)
        grp.setExclusive(True)
        self.a_marker_kinds = {}
        for k in MARKER_KINDS:
            desc = MARKER_KIND_HELP.get(k, "")
            a = QtGui.QAction(f"{k}  ·  {desc}" if desc else k, self)
            a.setCheckable(True)
            a.setData(k)
            a.triggered.connect(lambda _=False, k=k: self.set_marker_kind(k, activate=True))
            grp.addAction(a)
            self.marker_kind_menu.addAction(a)
            self.a_marker_kinds[k] = a
        self.a_marker.setMenu(self.marker_kind_menu)
        tb.addAction(self._icon(self.a_marker, "marcador"))
        btn = tb.widgetForAction(self.a_marker)
        if isinstance(btn, QtWidgets.QToolButton):
            btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        tb.addSeparator()
        tb.addAction(self._icon(self._act(None, "Ajustar", self.view.view_all, tip="Ver todo el registro (F)"), "ajustar"))
        tb.addAction(self._icon(self._act(None, "Acercar", lambda: self.view.zoom_x(0.5), tip="Acercar en tiempo (+)"), "acercar"))
        tb.addAction(self._icon(self._act(None, "Alejar", lambda: self.view.zoom_x(2.0), tip="Alejar en tiempo (−)"), "alejar"))
        tb.addAction(self._icon(self._act(None, "Y auto", self.view.auto_y, tip="Autoescala vertical (Y)"), "autoy"))
        for a in tb.actions()[-4:]:
            a.setPriority(QtGui.QAction.Priority.LowPriority)  # solo icono (con descripción emergente)
        self.a_rect = self._act(None, "Zoom rectángulo", self.view.set_rect_zoom, checkable=True,
                                tip="Arrastre para ampliar un rectángulo (desactivado = desplazar)")
        tb.addAction(self._icon(self.a_rect, "zoomrect"))
        self.a_rect.setPriority(QtGui.QAction.Priority.LowPriority)
        tb.addAction(self._icon(self.a_cursors, "cursores"))
        # 1.1.1: Región, Basal y el marcador van antes de las herramientas de vista: si la barra no cabe, lo que pasa
        # al desbordamiento («»») son las de zoom (con atajo de teclado), no la anotación. Cursores A/B, solo icono.
        self.a_cursors.setPriority(QtGui.QAction.Priority.LowPriority)
        self.marker_kind.currentIndexChanged.connect(lambda _i: self._sync_marker_kind())
        self._sync_marker_kind()
        self.a_marker.toggled.connect(lambda on: self.a_marker_on.isChecked() != on and self.a_marker_on.setChecked(on))
        self.a_marker_on.toggled.connect(lambda on: self.a_marker.isChecked() != on and self.a_marker.setChecked(on))
        # también en el menú Editar (submenú «Añadir marcador»): siempre accesible aunque la barra no quepa
        self._menu_edit.addSeparator()
        self._menu_edit.addAction(self.a_marker)

    def set_marker_kind(self, kind: str, activate: bool = False):
        """Elige el tipo de marcador que se añade con un clic (y, con `activate`, activa «Añadir marcador»)."""
        i = self.marker_kind.findData(kind)
        if i < 0:
            return
        self.marker_kind.setCurrentIndex(i)
        if activate and not self.a_marker.isChecked():
            self.a_marker.setChecked(True)
        elif activate:
            self._on_marker_mode(True)

    def _sync_marker_kind(self):
        k = self.marker_kind.currentData() or ""
        a = self.a_marker_kinds.get(k)
        if a is not None and not a.isChecked():
            a.setChecked(True)
        self.a_marker.setIconText(f"Marcador: {k}")
        desc = MARKER_KIND_HELP.get(k, "")
        self.a_marker.setToolTip(
            f"Añadir marcador de tipo «{k}»" + (f" ({desc})" if desc else "") + ". Con el botón activo, cada clic en "
            "la gráfica añade uno. La flecha ▾ cambia el tipo (también en Editar › Añadir marcador).")

    def _on_marker_mode(self, on: bool):
        if on:
            k = self.marker_kind.currentData() or ""
            self.status(f"Añadir marcador «{k}»: haga clic sobre el trazo. Para otro tipo, use la flecha ▾ del botón; "
                        "para terminar, vuelva a pulsarlo.")

    def _build_status(self):
        sb = self.statusBar()
        self.cursor_label = QtWidgets.QLabel("")
        sb.addWidget(self.cursor_label, 1)
        self.cursor_ab = QtWidgets.QLabel("")
        self.cursor_ab.setStyleSheet("color:#8a4b00")
        sb.addWidget(self.cursor_ab, 2)
        self.synth_label = QtWidgets.QLabel("")
        sb.addPermanentWidget(self.synth_label)
        self.info_label = QtWidgets.QLabel("")
        sb.addPermanentWidget(self.info_label)

    def _icon(self, action, name: str):
        if not hasattr(self, "_iconed"):
            self._iconed = []
        self._iconed.append((action, name))
        action.setIcon(theme.std_icon(self, name))
        return action

    def refresh_icons(self):
        """Los iconos de línea toman el color del texto del tema: se regeneran al cambiarlo."""
        from . import icons
        for action, name in getattr(self, "_iconed", []):
            action.setIcon(theme.std_icon(self, name))
        for key, a in getattr(self, "ws_actions", {}).items():
            a.setIcon(icons.icon(key, theme.current()["nav_text"], theme.current()["nav_active"]))
        self.welcome.refresh_icons()
        self.welcome.logo.setPixmap(theme.logo_pixmap(88))
        from .widgets import refresh_legends
        refresh_legends()
        self.cursor_ab.setStyleSheet(f"color:{theme.current()['accent']}")

    def set_dark_theme(self, on: bool):
        app = QtWidgets.QApplication.instance()
        theme.apply(app, "oscuro" if on else "claro")
        settings().setValue("tema", theme.name())
        self.refresh_icons()
        self.refresh_all()
        for tbl in (self.tbl_ev, self.tbl_ecg, self.tbl_reg):
            tbl.viewport().update()
        self.status("Tema " + theme.name() + " aplicado.")

    def status(self, msg: str, ms: int = 8000):
        self.statusBar().showMessage(msg, ms)

    def run_busy(self, fn, label: str, *args, cancellable: bool = False):
        """Ejecuta fn(*args) en un hilo, con diálogo de espera; devuelve el resultado o relanza la excepción.

        Solo para funciones puras de lectura/cálculo (no tocan widgets ni el proyecto).
        """
        import threading
        box = {"p": 0.0}
        ev = threading.Event()
        kw = {"progress": lambda f: box.__setitem__("p", f), "cancel": ev} if cancellable else {}

        def work():
            try:
                box["r"] = fn(*args, **kw)
            except BaseException as e:  # se relanza en el hilo principal
                box["e"] = e

        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(0.3)
        if th.is_alive():
            dlg = QtWidgets.QProgressDialog(label, "Cancelar" if cancellable else None, 0,
                                            1000 if cancellable else 0, self)
            if cancellable:
                dlg.canceled.connect(ev.set)
            dlg.setWindowTitle(APP_NAME)
            dlg.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
            dlg.setMinimumDuration(0)
            dlg.show()
            loop = QtCore.QEventLoop()
            timer = QtCore.QTimer()
            def tick():
                if cancellable and not ev.is_set():
                    dlg.setValue(int(box["p"] * 1000))
                if not th.is_alive():
                    loop.quit()
            timer.timeout.connect(tick)
            timer.start(50)
            loop.exec()
            timer.stop()
            dlg.close()
        th.join()
        if "e" in box:
            raise box["e"]
        return box.get("r")

    # ================================================================ estado general
    def _set_workspace(self, on: bool):
        """Compatibilidad: True = último espacio de trabajo con registro (Exploración por defecto); False = Inicio."""
        if on:
            last = getattr(self, "_last_ws", None) or str(settings().value("espacio_ultimo", "exploracion"))
            self.set_workspace(last if last in self.ws_actions and last != "inicio" else "exploracion")
        else:
            self.set_workspace("inicio")

    def set_workspace(self, key: str):
        """Cambia de espacio de trabajo. La disposición de paneles de cada espacio se recuerda como
        preferencia de la aplicación (no se guarda en el proyecto)."""
        if key not in self.ws_actions:
            key = "exploracion"
        prev = getattr(self, "workspace", None)
        if prev and prev not in _WS_PAGE and prev != key and self.isVisible():
            settings().setValue(f"espacio/{prev}", self.saveState())
        self.workspace = key
        self.ws_actions[key].setChecked(True)
        page = _WS_PAGE.get(key, 1)
        on = page == 1
        self.stack.setCurrentIndex(page)
        self.toolbar.setVisible(on)
        if not on:
            for d in (self.dock_tree, self.dock_an, self.dock_res):
                d.setVisible(False)
            if key == "inicio":
                self.welcome.reload()
            elif key == "comparacion":
                self.comparison.reload()
            elif key == "estadistica":
                self.stats_page.reload()
            return
        self._last_ws = key
        settings().setValue("espacio_ultimo", key)
        state = settings().value(f"espacio/{key}")
        restored = False
        if state is not None and self.isVisible():
            try:
                restored = bool(self.restoreState(state))
            except Exception:
                restored = False
        if not restored:
            self.dock_tree.setVisible(True)
            self.dock_an.setVisible(key != "resultados")
            self.dock_res.setVisible(True)
            if key == "resultados":
                self.resizeDocks([self.dock_res], [max(self.height() // 2, 300)], QtCore.Qt.Orientation.Vertical)
            else:
                self._default_dock_sizes()
        self.nav.setVisible(True)
        self.toolbar.setVisible(True)
        tab = _WS_RIGHT.get(key)
        if tab:
            for i in range(self.right_tabs.count()):
                if self.right_tabs.tabText(i) == tab:
                    self.right_tabs.setCurrentIndex(i)
            if not self.dock_an.isVisible():
                self.dock_an.setVisible(True)
        if key in _WS_RES:
            self.res_tabs.setCurrentIndex(_WS_RES[key])
        if key == "procesamiento":
            self.processing_panel.refresh_channels()
        if "presion" in (prev, key) and prev != key and hasattr(self, "view"):
            self.refresh_view()  # E110: el espacio Presión enfoca su canal; al salir vuelven todos
            if hasattr(self, "context_bar"):
                self.context_bar.refresh()  # y la barra pasa a hablar de presión (o vuelve al ECG)
        for area in getattr(self, "compact_areas", {}).values():
            area.refresh()  # el texto del aviso depende del espacio de trabajo

    def _default_dock_sizes(self):
        """Tamaños iniciales de los paneles proporcionales a la ventana, para dejar más espacio a la gráfica en
        pantallas pequeñas. Solo se usa cuando el espacio no tiene disposición guardada (o al restablecerla):
        nunca sobrescribe la distribución del usuario. En 1920×1080 los tamaños son los de antes."""
        W, H = self.width(), self.height()
        tree = int(min(max(0.15 * W, self.dock_tree.minimumWidth()), 256))
        an = int(min(max(0.30 * W, self.dock_an.minimumWidth()), 459))
        # E110 (rediseño): la tabla es el resultado; arranca algo más alta (antes 30 % y como mucho 260 px)
        res = int(min(max(0.34 * H, 150), 300))
        if getattr(self, "workspace", None) == "presion":
            res = int(min(max(0.42 * H, 150), 420))  # E110: la tabla de pulsos es lo que se revisa
        self.resizeDocks([self.dock_tree, self.dock_an], [tree, an], QtCore.Qt.Orientation.Horizontal)
        self.resizeDocks([self.dock_res], [res], QtCore.Qt.Orientation.Vertical)

    def fit_to_screen(self) -> bool:
        """Al abrir el programa: si la ventana no cabe en el área útil de su pantalla (sin la barra de tareas),
        la reduce y la recoloca. No toca una ventana maximizada ni la disposición de los paneles."""
        if self.isMaximized() or self.isFullScreen():
            return False
        scr = self.screen() or QtGui.QGuiApplication.primaryScreen()
        if scr is None:
            return False
        size, pos = fit_to_available(self.frameGeometry(), self.size(), scr.availableGeometry(),
                                     self.minimumSizeHint().expandedTo(self.minimumSize()))
        changed = size != self.size() or pos != self.frameGeometry().topLeft()
        if changed:
            self.resize(size)
            self.move(pos)
        return changed

    def reset_workspace_layout(self):
        key = getattr(self, "workspace", "exploracion")
        settings().remove(f"espacio/{key}")
        self.workspace = None
        self.set_workspace(key)
        self.status("Disposición del espacio restablecida.")

    def _title(self):
        name = self.project.name
        star = " *" if self.project.dirty else ""
        path = f" — {self.project.path}" if self.project.path else ""
        self.setWindowTitle(f"{name}{star}{path} · {APP_NAME} {version_label()}")
        if getattr(self, "context_bar", None) is not None and getattr(self, "ecg", None) is not None:
            self.context_bar.refresh()

    def current_recording(self):
        if self.rec_id is None:
            return None
        try:
            return self.project.recording(self.rec_id)
        except KeyError:
            return None

    def _fit_nav(self):
        """S100 (validación del instalador 1.0.0-rc1): con escalas de Windows altas (125 % en 1366×768, 150 y 175 %
        en 1920×1080) los diez espacios con rótulo no caben y QToolBar escondía los últimos tras un botón de
        desbordamiento casi invisible. Si no caben, la barra pasa a solo iconos; el nombre sigue en la ayuda emergente
        y en el menú «Espacios», y vuelve el rótulo en cuanto hay sitio."""
        nav = getattr(self, "nav", None)
        if nav is None:
            return
        style = QtCore.Qt.ToolButtonStyle
        acts = [a for a in nav.actions() if a.isVisible()]
        if not acts:
            return
        if nav.toolButtonStyle() == style.ToolButtonTextUnderIcon:
            hs = [nav.widgetForAction(a).sizeHint().height() for a in acts if nav.widgetForAction(a) is not None]
            if hs:
                self._nav_full_item_h = max(hs)
        item = getattr(self, "_nav_full_item_h", None)
        if not item:
            return
        lay = nav.layout()
        gap = lay.spacing() if lay is not None else 4
        m = nav.contentsMargins()
        need = len(acts) * (item + max(gap, 0)) + m.top() + m.bottom() + 12
        want = style.ToolButtonTextUnderIcon if need <= nav.height() else style.ToolButtonIconOnly
        if nav.toolButtonStyle() != want:
            nav.setToolButtonStyle(want)

    def eventFilter(self, obj, ev):  # noqa: N802 (API de Qt)
        if obj is getattr(self, "nav", None) and ev.type() == QtCore.QEvent.Type.Resize:
            QtCore.QTimer.singleShot(0, self._fit_nav)
        return super().eventFilter(obj, ev)

    def recent_projects(self) -> list[str]:
        v = settings().value("recientes", [])
        if isinstance(v, str):
            v = [v]
        return [p for p in (v or []) if os.path.isfile(p)][:10]

    def _push_recent(self, path):
        lst = [p for p in self.recent_projects() if os.path.normcase(p) != os.path.normcase(path)]
        settings().setValue("recientes", [path] + lst[:9])

    def _confirm_discard(self) -> bool:
        if not self.project.dirty:
            return True
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME, "El proyecto tiene cambios sin guardar. ¿Guardarlos?",
            QtWidgets.QMessageBox.StandardButton.Save | QtWidgets.QMessageBox.StandardButton.Discard |
            QtWidgets.QMessageBox.StandardButton.Cancel)
        if r == QtWidgets.QMessageBox.StandardButton.Save:
            return self.save_project()
        if r == QtWidgets.QMessageBox.StandardButton.Discard:
            P.discard_recovery(self.project)  # el usuario descarta los cambios: tampoco se ofrecerán al reabrir
            return True
        return False

    # ---------------------------------------------------------------- copia de recuperación
    def _autosave(self):
        if not (self.project.dirty and self.project.recordings):
            return None
        try:
            path = P.autosave(self.project)
        except Exception as e:  # no interrumpe el trabajo; queda constancia en la barra de estado
            self.status(f"No se pudo guardar la copia de recuperación: {e}")
            return None
        self.status("Copia de recuperación guardada (por si el programa se cierra inesperadamente).", 4000)
        return path

    def check_recoveries(self):
        """Al iniciar: ofrece abrir las copias de recuperación de sesiones interrumpidas."""
        import datetime as _dt
        for info in P.list_recoveries():
            when = _dt.datetime.fromtimestamp(info["modificado"]).strftime("%d/%m/%Y %H:%M")
            base = info.get("base") or "(proyecto sin guardar)"
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle("Recuperación")
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setText(f"Se encontró una copia de recuperación del proyecto «{info['nombre']}» ({when}).\n"
                        f"Proyecto: {base}\n\nLa sesión anterior terminó sin guardar los cambios.")
            b_open = box.addButton("Abrir la copia", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            b_del = box.addButton("Descartarla", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Decidir más tarde", QtWidgets.QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is b_open:
                self.open_recovery(info["path"])
                return
            if box.clickedButton() is b_del:
                try:
                    os.remove(info["path"])
                except OSError:
                    pass

    def open_recovery(self, path: str):
        try:
            project = P.load_project(path)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Recuperación", f"No se pudo abrir la copia:\n{e}")
            return False
        self._load(project)
        self._set_workspace(True)
        self._title()
        self.status("Proyecto recuperado: revise los cambios y guárdelo.", 15000)
        return True

    def closeEvent(self, ev):
        if self._confirm_discard():
            ev.accept()
        else:
            ev.ignore()

    # ================================================================ proyecto
    def new_project(self):
        if not self._confirm_discard():
            return
        name, ok = QtWidgets.QInputDialog.getText(self, "Nuevo proyecto", "Nombre del proyecto:",
                                                  text="Proyecto sin título")
        if not ok:
            return
        self._load(Project(name=name.strip() or "Proyecto sin título"))
        self.project.add_log("nuevo_proyecto", name=self.project.name)
        # add_log marca «cambios sin guardar», pero un proyecto recién creado y vacío no tiene trabajo que
        # perder: sin esto, abrir otro proyecto preguntaba si guardarlo. Cualquier acción posterior (importar,
        # analizar, corregir…) vuelve a marcarlo y el aviso sigue protegiendo ese trabajo.
        self.project.dirty = False
        self._set_workspace(True)
        self._title()

    # ---------------------------------------------------------------- deshacer
    def _snapshot(self):
        # Marker y Region solo tienen campos inmutables: basta copiar cada objeto (mucho más rápido que
        # deepcopy con decenas de miles de marcadores). Los derivados contienen dicts: copia profunda.
        return ([copy.copy(m) for m in self.project.markers], [copy.copy(r) for r in self.project.regions],
                copy.deepcopy(self.project.derived))

    def push_undo(self, label: str):
        """Guarda el estado de marcadores, regiones y derivados antes de un cambio."""
        if self._undo_hold:
            return
        self._undo.append((label, self._snapshot()))
        del self._undo[:-30]
        self._redo.clear()  # una acción nueva invalida lo que se podía rehacer
        self._update_undo_actions()

    def _update_undo_actions(self):
        self.a_undo.setEnabled(bool(self._undo))
        self.a_undo.setText(f"Deshacer: {self._undo[-1][0]}" if self._undo else "Deshacer")
        if hasattr(self, "a_redo"):
            self.a_redo.setEnabled(bool(self._redo))
            self.a_redo.setText(f"Rehacer: {self._redo[-1][0]}" if self._redo else "Rehacer")

    def push_marker_undo(self, label: str, marker):
        """E101: deshacer de la corrección de UN marcador. Guarda solo ese marcador (copiar todos tardaba ~0,4 s con
        16 000 marcadores en cada arrastre). Solo para marcadores ECG, cuyo recálculo no crea ni borra marcadores; el
        de evocados los sustituye por otros y necesita la copia completa."""
        if marker.kind not in self.ECG_KINDS:
            self.push_undo(label)
            return
        if self._undo_hold:
            return
        self._undo.append((label, _MarkerDelta(copy.copy(marker))))
        del self._undo[:-30]
        self._redo.clear()
        self._update_undo_actions()

    def _apply_marker_delta(self, delta) -> "_MarkerDelta | None":
        """Devuelve el marcador a su estado guardado, recalcula solo su canal y devuelve el paso inverso."""
        cur = next((m for m in self.project.markers if m.id == delta.marker.id), None)
        if cur is None:
            return None
        inverse = _MarkerDelta(copy.copy(cur))
        for f in ("time", "kind", "channel_id", "label", "origin", "group"):
            setattr(cur, f, getattr(delta.marker, f))
        self.project.dirty = True
        if cur.recording_id != self.rec_id:  # se muestra el registro donde ocurrió el cambio
            self.rec_id = cur.recording_id
            self.refresh_all()
        self._auto_recalculate(cur)
        self.redraw_markers()
        return inverse

    def _undo_redo_step(self, source: list, target: list, verb: str, action: str):
        label, payload = source.pop()
        if isinstance(payload, _MarkerDelta):
            inverse = self._apply_marker_delta(payload)
            if inverse is None:
                self._update_undo_actions()
                self.status(f"No se pudo {action}: el marcador ya no existe.")
                return
            target.append((label, inverse))
            m = payload.marker
            self.project.add_log(action, accion=label, marker_id=m.id, recording_id=m.recording_id,
                                 canal_id=m.channel_id, a=m.time, origen=m.origin)
            self._update_undo_actions()
            self.status(f"{verb}: {label}. Solo cambió ese marcador y las mediciones de su canal.")
            self.check_stale()
            return
        markers, regions, derived = payload
        target.append((label, self._snapshot()))
        self.project.markers, self.project.regions, self.project.derived = markers, regions, derived
        self.cache.invalidate()
        self.project.add_log(action, accion=label)
        n_ecg = self._recalc_stale_ecg()
        self.refresh_all()
        self._update_undo_actions()
        self.status(f"{verb}: {label}. " + ("Se recalcularon las mediciones ECG afectadas." if n_ecg else
                                             "Las tablas de resultados no cambian hasta volver a medir."))
        self.check_stale()

    def _recalc_stale_ecg(self) -> int:
        """1.1.1: al deshacer o rehacer «añadir/eliminar marcadores» (paso de copia completa), recalcula con SUS
        parámetros los resultados ECG del registro visible cuyos marcadores cambiaron, como al mover un marcador.
        Sin esto, deshacer un QRS_fin añadido quitaba el marcador pero dejaba su QRS en la tabla."""
        if not self.ecg.auto.isChecked():
            return 0
        rec = self.current_recording()
        if rec is None:
            return 0
        n = 0
        self._undo_hold += 1
        try:
            for res in list((self.project.results.get("ecg_por_registro") or {}).values()):
                if (not isinstance(res, dict) or res.get("recording_id") != rec.id or "firma_marcadores" not in res
                        or "canal_id" not in res):
                    continue
                if self.ecg_marker_signature(rec.id, res["canal_id"]) == res["firma_marcadores"]:
                    continue
                target = self.ecg.stored_target(res)
                if target is not None:
                    self.ecg.compute(silent=True, target=target)
                    n += 1
        finally:
            self._undo_hold -= 1
        return n

    @contextlib.contextmanager
    def undo_group(self, label: str):
        """Agrupa varias modificaciones en un solo paso de deshacer."""
        self.push_undo(label)
        self._undo_hold += 1
        try:
            yield
        finally:
            self._undo_hold -= 1

    def undo(self):
        if self._undo:
            self._undo_redo_step(self._undo, self._redo, "Deshecho", "deshacer")

    def redo(self):
        if self._redo:
            self._undo_redo_step(self._redo, self._undo, "Rehecho", "rehacer")

    # ---------------------------------------------------------------- análisis automático
    def auto_analyze(self, show: bool = True, ask_species: bool | None = None):
        if self.current_recording() is None:
            QtWidgets.QMessageBox.information(self, "Análisis automático", "Primero importe o abra un registro.")
            return None
        from .automation import analyze_recording
        if ask_species is None:
            ask_species = self.interactive()
        if ask_species and not self.confirm_species_before_auto():
            self.status("Análisis automático cancelado: no se confirmó la especie.", 10000)
            return None
        dlg = QtWidgets.QProgressDialog("Preparando…", "Cancelar", 0, 0, self)
        dlg.setWindowTitle("Análisis automático")
        dlg.setMinimumDuration(400)
        dlg.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        dlg.setMinimumWidth(520)

        def progress(txt):
            dlg.setLabelText("Hecho: " + (txt if len(txt) < 140 else txt[:137] + "…"))
            QtWidgets.QApplication.processEvents()
            return not dlg.wasCanceled()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.status("Análisis automático en curso…")
            QtWidgets.QApplication.processEvents()
            rep = analyze_recording(self, progress=progress)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            dlg.reset()
            dlg.deleteLater()
        if rep.get("cancelado"):
            self.status("Análisis automático cancelado: se conserva lo medido hasta ese paso.", 15000)
        else:
            self.status(f"Análisis automático terminado: {len(rep['revisar'])} elemento(s) para revisar.", 15000)
        if show:
            self.show_auto_report(rep)
        return rep

    def interactive(self) -> bool:
        """L01: True si hay una persona delante: ventana visible en una pantalla real. Sin pantalla (pruebas con
        «offscreen», lotes, autoprueba) las preguntas nuevas no se muestran y se conserva el comportamiento anterior."""
        from PySide6 import QtGui
        return self.isVisible() and QtGui.QGuiApplication.platformName() not in ("offscreen", "minimal")

    SPECIES_CHOICES = (("Humano", "humano"), ("Rata", "rata"), ("Ratón", "raton"),
                       ("Continuar sin confirmar (el programa propondrá un preajuste por la forma)", None))

    def confirm_species_before_auto(self, choice: str | None = None) -> bool:
        """L01: si la especie del registro no está confirmada, la pide antes del análisis automático.

        La respuesta se guarda en los metadatos del registro (queda en la bitácora). «Continuar sin confirmar»
        mantiene el comportamiento anterior y el aviso. Devuelve False si el usuario cancela.
        `choice` (etiqueta de SPECIES_CHOICES) evita el diálogo, para pruebas.
        """
        from .automation import species_of
        rec = self.current_recording()
        if rec is None or species_of(rec, self.project)[0]:
            return True
        labels = [lab for lab, _ in self.SPECIES_CHOICES]
        if choice is None:
            choice, ok = QtWidgets.QInputDialog.getItem(
                self, "Especie del registro",
                "La especie de este registro no está confirmada.\nEl análisis de ECG usa parámetros distintos para "
                "humano, rata y ratón: con la especie equivocada pueden faltar PR, QT, Tp–Te y TQ.\n\n"
                "Especie:", labels, 0, False)
            if not ok:
                return False
        sp = dict(self.SPECIES_CHOICES).get(choice)
        if sp:
            self.edit_experiment(rec.id, {**dict(rec.experiment), "especie": sp})
        else:
            self.project.add_log("analisis_sin_especie_confirmada", recording_id=rec.id)
        return True

    def show_auto_report(self, rep: dict | None = None):
        rec = self.current_recording()
        if rep is None:
            rep = (self.project.results.get("analisis_automatico") or {}).get(rec.id if rec else None)
        if not rep:
            QtWidgets.QMessageBox.information(self, "Análisis automático", "Este registro aún no tiene análisis automático.")
            return None
        from .automation_dialogs import AutoReportDialog
        self._auto_dialog = AutoReportDialog(self, rep)
        self._auto_dialog.exec()
        return self._auto_dialog

    def batch_analyze(self):
        from .automation_dialogs import BatchDialog
        self._batch_dialog = BatchDialog(self)
        self._batch_dialog.exec()
        return self._batch_dialog

    def set_nomenclature(self, mode: str):
        """Nomenclatura de las mediciones: morfológica (por defecto) o la del protocolo del laboratorio."""
        from ..analysis import nomenclature
        nomenclature.set_mode(mode)
        if self.project.results.get("nomenclatura", "morfologica") != mode:
            self.project.results["nomenclatura"] = mode
            self.project.add_log("nomenclatura", modo=mode)
            self.project.dirty = True
        if hasattr(self, "a_nom"):
            for m, a in self.a_nom.items():
                a.blockSignals(True)
                a.setChecked(m == mode)
                a.blockSignals(False)
        self.show_evoked_results()
        self.show_ecg_results()

    def _load(self, project: Project):
        self._undo.clear()
        self._redo.clear()
        if hasattr(self, "a_undo"):
            self._update_undo_actions()
        self.project = project
        from ..analysis import nomenclature
        nomenclature.set_mode(project.results.get("nomenclatura", "morfologica"))
        if hasattr(self, "a_nom"):
            for m, a in self.a_nom.items():
                a.blockSignals(True)
                a.setChecked(m == nomenclature.mode())
                a.blockSignals(False)
        self.cache.invalidate()
        self._time_cache.clear()
        self.hidden = set()
        self.rec_id = project.recordings[0].id if project.recordings else None
        self.refresh_all(reset_view=True)

    def open_project(self, path: str | None = None):
        if not self._confirm_discard():
            return
        if not path:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Abrir proyecto", self._last_dir(),
                                                            "Proyectos (*.efproj)")
            if not path:
                return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            pr = self.run_busy(P.load_project, "Abriendo proyecto y verificando integridad…", path)
        except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.critical(self, "Abrir proyecto", f"No se pudo abrir el proyecto:\n{e}")
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        ui = pr.results.get("ui_paneles", {})
        if ui.get("registro_activo") in {r.id for r in pr.recordings}:
            pr_active = ui["registro_activo"]
        else:
            pr_active = None
        self._load(pr)
        if pr_active and pr_active != self.rec_id:
            self.rec_id = pr_active
            self.refresh_all(reset_view=True)
        self.evoked.set_state(ui.get("evocados"))
        self.ecg.set_state(ui.get("ecg"))
        self.regions_panel.set_state(ui.get("regiones"))
        self._push_recent(pr.path)
        self._remember_dir(path)
        self._set_workspace(True)
        self.show_evoked_results()
        self.show_ecg_results()
        self.show_region_results()
        self._title()
        self.status(f"Proyecto abierto: {path}")
        self._warn_newer_project(pr)

    def _warn_newer_project(self, pr):
        """R1-E: aviso si el proyecto lo guardó una versión posterior (puede contener datos que esta versión no
        interpreta, como exclusiones del informe) o si declara una versión mínima que esta no cumple."""
        import re as _re

        from .. import __version__
        from ..update.client import UpdateRejected
        from ..update.client import version_key as _strict_key

        def version_key(v):
            """S100: también versiones de desarrollo de PEP 440 («0.2.0.dev0», con la que se guardó el proyecto de
            demostración), anteriores a cualquier publicación de su serie. Solo para este aviso: el actualizador sigue
            exigiendo su formato estricto (update/client.version_key)."""
            try:
                return _strict_key(v)
            except UpdateRejected:
                m = _re.fullmatch(r"(\d+)\.(\d+)\.(\d+)\.dev(\d+)", str(v).strip())
                if not m:
                    raise
                return int(m.group(1)), int(m.group(2)), int(m.group(3)), -1, int(m.group(4))
        saved, req = pr.__dict__.get("_guardado_con"), pr.__dict__.get("_requiere") or {}
        msgs = []
        try:
            if saved and version_key(saved) > version_key(__version__):
                msgs.append(f"El proyecto se guardó con Señalidor {saved}, posterior a esta versión ({__version__}). "
                            "Puede contener información que esta versión no interpreta.")
            if req.get("version") and version_key(req["version"]) > version_key(__version__):
                msgs.append(f"El proyecto requiere la versión {req['version']} o posterior: "
                            f"{req.get('motivo', '')}. Esta versión la ignoraría al exportar.")
        except UpdateRejected:
            msgs.append(f"El proyecto se guardó con una versión no reconocida ({saved}).")
        if not msgs:
            return None
        txt = " ".join(msgs)
        from ..core.model import LogEntry, now_iso
        # sin marcar «cambios sin guardar»: solo informa
        self.project.log.append(LogEntry(now_iso(), "aviso_version_proyecto",
                                         {"guardado_con": saved, "requiere": req, "texto": txt}))
        self.status("⚠ " + txt, 20000)
        if self.interactive():
            QtWidgets.QMessageBox.warning(self, "Versión del proyecto", txt + "\n\nTrabaje sobre una copia y "
                                          "exporte con la versión con que se guardó.")
        return txt

    def save_project(self, as_new=False) -> bool:
        path = self.project.path
        if as_new or not path:
            default = os.path.join(self._last_dir(), self.project.name + P.EXT)
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar proyecto", default, "Proyectos (*.efproj)")
            if not path:
                return False
        self.project.results["ui_paneles"] = {"evocados": self.evoked.get_state(), "ecg": self.ecg.get_state(),
                                              "regiones": self.regions_panel.get_state(),
                                              "registro_activo": self.rec_id}
        old_recovery = P.recovery_path(self.project)
        try:
            path = P.save_project(self.project, path)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Guardar", f"No se pudo guardar:\n{e}")
            return False
        for rp in (old_recovery, P.recovery_path(self.project)):  # la copia de recuperación ya no hace falta
            try:
                os.remove(rp)
            except OSError:
                pass
        self._push_recent(path)
        self._remember_dir(path)
        self._title()
        self.status(f"Proyecto guardado: {path}")
        return True

    def _last_dir(self):
        return settings().value("ultima_carpeta", os.path.expanduser("~"))

    def _remember_dir(self, path):
        settings().setValue("ultima_carpeta", os.path.dirname(os.path.abspath(path)))

    # ================================================================ importación
    def import_file(self, path: str | None = None):
        if not path:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Importar registro", self._last_dir(),
                "Registros (*.txt *.csv *.tsv *.dat *.xlsx);;Todos los archivos (*)")
            if not path:
                return
        self._remember_dir(path)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            sheet = None
            if path.lower().endswith((".xlsx", ".xlsm")):
                sheets = I.xlsx_sheets(path)
                if len(sheets) > 1:
                    QtWidgets.QApplication.restoreOverrideCursor()
                    sheet, ok = QtWidgets.QInputDialog.getItem(self, "Importar XLSX", "Hoja:", sheets, 0, False)
                    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
                    if not ok:
                        QtWidgets.QApplication.restoreOverrideCursor()
                        return
            raw = self.run_busy(I.read_table, "Leyendo archivo…", path, sheet, cancellable=True)
        except I.ImportCancelled:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.status("Importación cancelada: el proyecto no cambió.")
            return
        except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, "Importar", f"No se pudo leer el archivo:\n{e}")
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        dlg = ImportDialog(raw, self)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        self.add_recordings(dlg.recordings)
        self._auto_after_import()

    def auto_on_import(self) -> bool:
        return str(settings().value("analisis/al_importar", "true")).lower() in ("true", "1")

    def set_auto_on_import(self, on: bool):
        settings().setValue("analisis/al_importar", bool(on))
        self.status("Análisis automático al importar: " + ("activado" if on else "desactivado") + ".")

    def _auto_after_import(self):
        """Tras importar, analiza el registro si la opción está activa y hay algo que analizar."""
        rec = self.current_recording()
        if rec is None or not self.auto_on_import():
            return None
        if rec.duration < 0.05 or not rec.channels:
            self.status("Registro demasiado corto para el análisis automático; analícelo a mano.")
            return None
        rep = self.auto_analyze(show=False)
        if rep is not None:
            from .automation_dialogs import AutoReportDialog
            self._auto_dialog = AutoReportDialog(self, rep)
            self._auto_dialog.setModal(False)
            self._auto_dialog.show()  # no bloquea: se puede revisar la gráfica con el informe abierto
        return rep

    def clear_cache(self) -> tuple[int, int]:
        """Borra la caché de canales mapeados (se regenera al abrir de nuevo un proyecto grande).
        Los archivos en uso por el proyecto abierto no se pueden borrar y se conservan."""
        d = P.default_cache_dir()
        removed = kept = 0
        if os.path.isdir(d):
            for f in os.listdir(d):
                try:
                    os.remove(os.path.join(d, f))
                    removed += 1
                except OSError:
                    kept += 1
        self.status(f"Caché vaciada: {removed} archivo(s) eliminados; {kept} en uso conservados ({d}).")
        return removed, kept

    def import_combined(self, paths: list[str] | None = None):
        """Importa varias exportaciones (un canal por archivo) y las une alineadas por tiempo."""
        if not paths:
            paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self, "Exportaciones de un mismo registro", self._last_dir(), "Texto (*.txt *.csv);;Todos (*)")
            if not paths:
                return None
        self._remember_dir(paths[0])
        try:
            recs = []
            for p in paths:
                rs = self.run_busy(I.import_file, f"Leyendo {os.path.basename(p)}…", p)
                if len(rs) != 1:
                    raise I.ImportErrorEF(f"{os.path.basename(p)} tiene {len(rs)} bloques; combine bloque a bloque.")
                recs.append(rs[0])
            rec = I.combine_recordings(recs)
        except (I.ImportErrorEF, ValueError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "Combinar exportaciones", f"No se combinaron los archivos:\n{e}")
            return None
        self.add_recordings([rec])
        self.project.add_log("combinar_exportaciones", recording_id=rec.id, archivos=paths)
        return rec

    def add_recordings(self, recs):
        if self.stack.currentIndex() == 0 and not self.project.recordings and not self.project.log:
            self.project.name = recs[0].name
            # U01: el nombre se tomó de este registro; si se quita, el proyecto no debe seguir llamándose así
            self.project.results["nombre_proyecto_desde_registro"] = recs[0].id
        n_com = 0
        for r in recs:
            self.project.add_recording(r)
            cm = self.project.comment_markers(r)
            self.project.markers.extend(cm)
            n_com += len(cm)
        self.rec_id = recs[0].id
        self._set_workspace(True)
        self.refresh_all(reset_view=True)
        warn = sum(len(r.source.warnings) for r in recs)
        self.status(f"Importados {len(recs)} registro(s)." + (f" {n_com} comentario(s) como marcadores de nota."
                                                              if n_com else "")
                    + (f" {warn} aviso(s): vea «Procedencia y avisos»." if warn else ""))
        if warn:
            self.res_tabs.setCurrentIndex(4)

    def generate_synthetic(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta para los datos sintéticos", self._last_dir())
        if not d:
            return
        from ..synthetic.generators import generate_dataset
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            files = generate_dataset(os.path.join(d, "datos_sinteticos"), include_long=False)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        QtWidgets.QMessageBox.information(
            self, "Datos sintéticos",
            f"Se generaron {len(files)} archivos SINTÉTICOS en:\n{os.path.join(d, 'datos_sinteticos')}\n\n"
            "Incluyen SINTETICO_soluciones.json con los valores esperados. No son registros experimentales.")
        self._remember_dir(files[0])

    # ================================================================ canales
    def channel_options(self):
        """[(etiqueta, clave, función)] del registro actual (originales y derivados)."""
        rec = self.current_recording()
        if rec is None:
            return []
        out = []
        for c in rec.channels:
            out.append((f"{c.name} [{c.unit}] (original)", f"orig:{c.id}", c.role))
            for d in self.project.derived_for(rec.id):
                if d.source_channel_id == c.id:
                    try:
                        _, u = self.cache.get(self.project, d)
                    except Exception:
                        u = "?"
                    out.append((f"{d.name} [{u}] (derivado)", f"der:{d.id}", c.role))
        return out

    def channel_names(self) -> dict:
        rec = self.current_recording()
        return {c.id: c.name for c in rec.channels} if rec else {}

    def key_label(self, key) -> str:
        for label, k, _ in self.channel_options():
            if k == key:
                return label
        return str(key)

    def get_signal(self, key):
        """(datos, unidad, id_canal_original) para una clave de canal."""
        rec = self.current_recording()
        kind, cid = split_key(key)
        if kind == "orig":
            ch = rec.channel(cid)
            return ch.data, ch.unit, ch.id
        d = next(d for d in self.project.derived if d.id == cid)
        y, u = self.cache.get(self.project, d)
        return y, u, d.source_channel_id

    def visible_keys(self):
        return [k for _, k, _ in self.channel_options() if k not in self.hidden]

    def _time(self, rec):
        t = self._time_cache.get(rec.id)
        if t is None:
            t = rec.time()
            self._time_cache[rec.id] = t
        return t

    def apply_operation(self, kind: str):
        rec = self.current_recording()
        if rec is None:
            QtWidgets.QMessageBox.information(self, "Señal", "Primero importe un registro.")
            return
        key = self._selected_tree_key()
        if key is None:
            opts = self.channel_options()
            labels = [o[0] for o in opts]
            lab, ok = QtWidgets.QInputDialog.getItem(self, OPERATIONS[kind].label, "Canal de origen:", labels, 0, False)
            if not ok:
                return
            key = opts[labels.index(lab)][1]
        values = {}
        note = ""
        if kind == "basal":
            r = self.selected_region("basal")
            if r is not None:
                values.update(t_start=r.t_start, t_end=r.t_end)
                note = f"Región basal prellenada: [{r.t_start:.6f}, {r.t_end:.6f}] s."
            else:
                note = "Sugerencia: cree una región basal (+ Basal) y se usará para prellenar el intervalo."
        if kind == "pasabanda":
            values.update(high_hz=min(100.0, 0.45 * rec.fs))
        if kind in ("derivada", "integral"):
            note = "No se asume equivalencia con los canales calculados de LabChart."
        dlg = OperationDialog(kind, self.key_label(key), values, self, note)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        self.create_derived(key, kind, dlg.form.values(), dlg.name.text().strip())

    def create_derived(self, key, kind: str, params: dict, name: str = ""):
        """Crea un canal derivado a partir de un original o encadena sobre un derivado."""
        rec = self.current_recording()
        params = dict(params)
        if kind == "basal":
            params["t0"] = rec.t0
        kkind, kid = split_key(key)
        if kkind == "orig":
            src_id, ops, base_name = kid, [], rec.channel(kid).name
        else:
            parent = next(d for d in self.project.derived if d.id == kid)
            src_id, ops, base_name = parent.source_channel_id, list(parent.operations), parent.name
        ops = ops + [Operation(kind, params)]
        name = name or f"{base_name} · {OPERATIONS[kind].label.split(' (')[0].split(' /')[0].lower()}"
        d = DerivedChannel(new_id("dv"), rec.id, src_id, name, ops)
        try:
            y, _ = self.cache.get(self.project, d)
        except (TransformError, ValueError) as e:
            QtWidgets.QMessageBox.warning(self, "Señal", f"No se pudo aplicar la operación:\n{e}")
            return None
        impact = None
        if kind in ("pasabanda", "notch", "suavizado"):
            x_in = rec.channel(kid).data if kkind == "orig" else self.cache.get(self.project, parent)[0]
            impact = filter_range_change(x_in, y)
        self.push_undo(f"crear canal {name}")
        self.project.add_derived(d)
        msg = f"Canal derivado creado: {name}  ({describe_operations(d)})"
        if impact is not None:
            self.project.results.setdefault("impacto_filtros", {})[d.id] = {
                "recording_id": d.recording_id, "canal": name, "operacion": describe_operations(d), "cambio_rango_pct": impact,
                "criterio": "rango total (máx − mín) del canal filtrado frente al de su entrada"}
            self.project.add_log("impacto_filtro", derivado=d.id, canal=name, cambio_rango_pct=impact)
            if abs(impact) > 10.0:
                msg = (f"⚠ El filtro cambia el rango de la señal un {impact:+.1f} %: revise amplitudes, latencias, "
                       f"duraciones y áreas medidas sobre «{name}».")
        self.refresh_all()
        self.status(msg, 15000)
        return d

    def _toggle_ref(self, on):
        self.view.show_reference = on
        self.refresh_view()

    # ================================================================ refresco
    def refresh_all(self, reset_view=False):
        self.rec_combo.blockSignals(True)
        self.rec_combo.clear()
        for r in self.project.recordings:
            self.rec_combo.addItem(r.name, r.id)
        if self.rec_id:
            self.rec_combo.setCurrentIndex(max(self.rec_combo.findData(self.rec_id), 0))
        self.rec_combo.blockSignals(False)
        self._rebuild_tree()
        self.refresh_view(reset=reset_view)
        for p in (self.evoked, self.ecg, self.regions_panel, self.markers_panel, self.processing_panel,
                  self.pressure, self.multichannel_panel):
            p.refresh_channels()
        rec = self.current_recording()
        if rec is not None:
            self.synth_label.setText(f"<b style='color:{theme.current()['warning']}'>DATOS SINTÉTICOS</b>" if rec.source.synthetic else "")
            self.info_label.setText(f"fs = {rec.fs:g} Hz · {rec.n_samples:,} muestras · {rec.duration:.3f} s")
        else:
            self.synth_label.setText("")
            self.info_label.setText("")
        self._refresh_text_tabs()
        self._sync_active_results()  # P02: tablas de resultados del registro y canal activos
        self._title()

    def pressure_focus(self, traces: list) -> list:
        """E110 (rediseño, fase C): en el espacio Presión, la gráfica muestra solo el canal de presión elegido
        (antes el ECG con todos sus rótulos ocupaba la vista). Solo presentación; se desactiva en el panel."""
        if getattr(self, "workspace", None) != "presion" or not hasattr(self, "pressure"):
            return traces
        if not self.pressure.only_channel.isChecked():
            return traces
        key = self.pressure.sig.currentData()
        kept = [tr for tr in traces if tr.key == key]
        return kept or traces

    def refresh_view(self, reset=False):
        rec = self.current_recording()
        if rec is None:
            self.view.set_traces([])
            return
        t = self._time(rec)
        traces = []
        ci = 0
        for c in rec.channels:
            th = theme.current()
            color = th["traces"][ci % len(th["traces"])]
            ci += 1
            short = ROLE_SHORT.get(c.role, "")
            if f"orig:{c.id}" not in self.hidden:
                traces.append(Trace(f"orig:{c.id}", f"{c.name} ({c.unit})" + (f" · {short}" if short else "")
                                    + self.lead_suffix(c.id), c.unit, t, c.data, None, c.id, color))
            for d in self.project.derived_for(rec.id):
                if d.source_channel_id != c.id or f"der:{d.id}" in self.hidden:
                    continue
                try:
                    y, u = self.cache.get(self.project, d)
                except Exception as e:
                    self.status(f"Error en canal derivado {d.name}: {e}")
                    continue
                ref = c.data if all(o.kind in FILTER_KINDS for o in d.operations) else None
                traces.append(Trace(f"der:{d.id}", f"{d.name} ({u})", u, t, y, ref, c.id, th["derived"]))
        traces = self.pressure_focus(traces)
        traces = self.scale_traces(self.arrange_traces(traces) + self.external_traces(rec))
        self.view.set_traces(traces, keep_range=not reset)
        self.view.clear_regions()
        self.view.clear_markers()
        for r in self.project.regions_for(rec.id):
            self.view.add_region(r.id, r.t_start, r.t_end, r.kind)
        self.redraw_markers(reload_panel=False)
        self.update_overview_ticks()
        if reset:
            self.view.view_all()

    def redraw_markers(self, reload_panel=True):
        rec = self.current_recording()
        if rec is None:
            self.view.clear_markers()
            return
        ms = self.project.markers_for(rec.id)
        a, b = self.view.x_range()
        # rendimiento: dibujar solo los marcadores cercanos a la vista, con un máximo
        w = b - a
        near = [m for m in ms if a - 0.5 * w <= m.time <= b + 0.5 * w]
        in_view = sum(1 for m in near if a <= m.time <= b)
        limit = 400
        if len(near) > limit:
            near = [m for m in near if a <= m.time <= b][:limit]
            self.status(f"Hay {in_view} marcadores en la vista; se dibujan {len(near)}. Acerque la vista para "
                        "verlos todos (la lista completa está en el panel Marcadores).")
        show = in_view <= 40  # con muchos marcadores, sin etiquetas (el tipo se ve al pasar el cursor)
        # E110 (rediseño, fase B): los fiduciales del ECG y las R solo se rotulan en el latido elegido; antes se
        # escribían en todos y se tapaban entre sí. El tipo sigue en el tooltip y en el color de la línea.
        win = self.selected_ecg_beat_window() if hasattr(self, "selected_ecg_beat_window") else None

        def labelled(m):
            if m.kind in _ECG_BEAT_KINDS:
                return win is not None and win[0] <= m.time <= win[1]
            return show
        self.view.sync_markers({m.id: (m.time, m.kind, m.channel_id, m.label, m.origin, labelled(m)) for m in near})
        if reload_panel:
            self.markers_panel.reload()
            self.evoked._update_info()
            self._schedule_stale_check()  # P0-03: ¿la tabla ECG quedó desfasada respecto a los marcadores?

    def _rebuild_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        from ..core.scope import excluded_ids
        root = QtWidgets.QTreeWidgetItem([self.project.name])
        root.setFlags(root.flags() & ~QtCore.Qt.ItemFlag.ItemIsUserCheckable)
        self.tree.addTopLevelItem(root)
        for rec in self.project.recordings:
            ri = QtWidgets.QTreeWidgetItem([rec.name])
            ri.setData(0, QtCore.Qt.ItemDataRole.UserRole, f"rec:{rec.id}")
            if rec.source.synthetic:
                ri.setForeground(0, QtGui.QBrush(QtGui.QColor(theme.current()["warning"])))
            root.addChild(ri)
            self._set_record_status(ri, rec, rec.id in excluded_ids(self.project.results))
            for c in rec.channels:
                ci = QtWidgets.QTreeWidgetItem([f"{c.name} [{c.unit}]  · original"])
                ci.setData(0, QtCore.Qt.ItemDataRole.UserRole, f"orig:{c.id}")
                ci.setFlags(ci.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                ci.setCheckState(0, QtCore.Qt.CheckState.Unchecked if f"orig:{c.id}" in self.hidden
                                 else QtCore.Qt.CheckState.Checked)
                ci.setToolTip(0, f"Columna {c.source_column}; función: {c.role}; SHA-256 {c.sha256[:12]}… "
                                 "(solo lectura)")
                ri.addChild(ci)
                ci.setFirstColumnSpanned(True)  # E110: los canales usan también la columna de estado
                for d in self.project.derived_for(rec.id):
                    if d.source_channel_id != c.id:
                        continue
                    di = QtWidgets.QTreeWidgetItem([f"↳ {d.name}"])
                    di.setData(0, QtCore.Qt.ItemDataRole.UserRole, f"der:{d.id}")
                    di.setFlags(di.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                    di.setCheckState(0, QtCore.Qt.CheckState.Unchecked if f"der:{d.id}" in self.hidden
                                     else QtCore.Qt.CheckState.Checked)
                    di.setToolTip(0, describe_operations(d))
                    ci.addChild(di)
                    di.setFirstColumnSpanned(True)
            ri.setExpanded(True)
        root.setFirstColumnSpanned(True)
        root.setExpanded(True)
        self.tree.expandAll()
        self.tree.blockSignals(False)

    def _set_record_status(self, item, rec, excluded: bool):
        """E110 (rediseño, fase B): nombre del registro con su estado corto («sin analizar», «ECG: 12 por revisar»…).
        Frecuencia, duración y origen pasan a la ayuda emergente. Solo lee resultados guardados."""
        from ..core.active_results import record_status
        txt, lvl = record_status(self.project.results, rec.id)
        mark = "⚠ " if lvl == "aviso" else ("✓ " if lvl == "ok" else "")
        item.setText(0, rec.name + (" · fuera de informes" if excluded else ""))
        item.setText(1, f"{mark}{txt}")
        th = theme.current()
        item.setForeground(1, QtGui.QBrush(QtGui.QColor(th["warn_fg"] if lvl == "aviso" else th["muted"])))
        tip = "\n".join(filter(None, [
            rec.name, f"{rec.fs:g} Hz · {rec.duration:.2f} s",
            "Registro SINTÉTICO" if rec.source.synthetic else "",
            f"Estado: {txt}", "Fuera de informes y exportaciones" if excluded else ""]))
        item.setToolTip(0, tip)
        item.setToolTip(1, tip)

    def refresh_tree_status(self):
        """Actualiza solo el texto de estado de cada registro (sin reconstruir el árbol ni tocar las casillas)."""
        from ..core.scope import excluded_ids
        tree = getattr(self, "tree", None)
        if tree is None or tree.topLevelItemCount() == 0:
            return
        root = tree.topLevelItem(0)
        ex = excluded_ids(self.project.results)
        for i in range(root.childCount()):
            it = root.child(i)
            key = it.data(0, QtCore.Qt.ItemDataRole.UserRole) or ""
            rec = self.project.recording(key[4:]) if key.startswith("rec:") else None
            if rec is not None:
                self._set_record_status(it, rec, rec.id in ex)

    def _tree_changed(self, item, col):
        key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if not key or split_key(key)[0] not in ("orig", "der"):
            return
        if item.checkState(0) == QtCore.Qt.CheckState.Checked:
            self.hidden.discard(key)
        else:
            self.hidden.add(key)
        self.refresh_view()

    def edit_experiment(self, rid, values: dict | None = None):
        """Edita los metadatos experimentales de un registro (diálogo si values es None)."""
        if not rid:
            return
        rec = self.project.recording(rid)
        if values is None:
            from .metadata_dialog import MetadataDialog
            dlg = MetadataDialog(rec.name, rec.experiment, self)
            if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            values = dlg.values()
        old = dict(rec.experiment)
        rec.experiment.update(values)
        self.project.add_log("editar_metadatos_experimentales", recording_id=rid, antes=old, despues=dict(rec.experiment))
        # U01 (GB): cambiar la especie invalida los resultados ECG ya calculados con la anterior (no se reetiquetan)
        from ..core.scope import invalidate_species_results
        n = invalidate_species_results(self.project.results, rid, old.get("especie"), rec.experiment.get("especie"))
        if n:
            self.project.add_log("invalidar_resultados_por_especie", recording_id=rid, antes=old.get("especie"),
                                 despues=rec.experiment.get("especie"), resultados=n)
            self.status(f"Especie cambiada: {n} resultado(s) ECG de este registro quedan invalidados hasta recalcular "
                        "(detecte R de nuevo con los parámetros de la nueva especie).", 15000)
        self.refresh_all()

    def remove_recording(self, rid: str):
        """Quita un registro del proyecto (y sus derivados, marcadores y regiones). El archivo de origen no se toca."""
        from ..core.scope import purge_recording
        rec = self.project.recording(rid)
        der_ids = [d.id for d in self.project.derived if d.recording_id == rid]
        self.project.recordings = [r for r in self.project.recordings if r.id != rid]
        self.project.derived = [d for d in self.project.derived if d.recording_id != rid]
        self.project.markers = [m for m in self.project.markers if m.recording_id != rid]
        self.project.regions = [r for r in self.project.regions if r.recording_id != rid]
        # U01 (GA): también sus resultados; antes quedaban en el proyecto y aparecían en informes y exportaciones
        purged = purge_recording(self.project.results, rid, der_ids)
        sync = (self.project.results.get("ui_canales") or {}).get("sincronizados")
        if isinstance(sync, list) and rid in sync:
            sync.remove(rid)  # U01: sin trazas de un registro quitado junto al activo
        self.project.add_log("quitar_registro", recording_id=rid, name=rec.name, source=rec.source.path,
                             resultados_eliminados=purged)
        if (self.project.results.get("nombre_proyecto_desde_registro") == rid and self.project.name == rec.name):
            # U01: el título de informes y exportaciones heredaba el nombre del registro quitado
            nxt = self.project.recordings[0] if self.project.recordings else None
            self.project.name = nxt.name if nxt is not None else "Proyecto sin título"
            self.project.results["nombre_proyecto_desde_registro"] = nxt.id if nxt is not None else None
            self.project.add_log("renombrar_proyecto", motivo="registro de origen del nombre quitado",
                                 nuevo=self.project.name)
        self._undo.clear()
        self.a_undo.setEnabled(False)
        self.a_undo.setText("Deshacer")
        self.cache.invalidate()
        self._time_cache.pop(rid, None)
        if self.rec_id == rid:
            self.rec_id = self.project.recordings[0].id if self.project.recordings else None
        self.refresh_all(reset_view=True)

    def duplicate_recording(self, rid: str) -> str | None:
        """S100 (S15): copia de un registro con identificadores NUEVOS (registro y canales). Los datos son los mismos
        (arreglos de solo lectura compartidos), los metadatos se copian y los resultados no: la copia empieza sin
        análisis, para analizarla con otra configuración sin tocar el original."""
        import dataclasses
        from ..core.model import Channel, new_id
        try:
            src = self.project.recording(rid)
        except KeyError:
            return None
        chans = [Channel(new_id("ch"), c.name, c.unit, c.data, c.role, c.source_column) for c in src.channels]
        n = sum(1 for r in self.project.recordings if r.name.startswith(f"{src.name} (copia"))
        rec = dataclasses.replace(src, id=new_id("rec"), name=f"{src.name} (copia {n + 1})", channels=chans,
                                  experiment=dict(src.experiment or {}),
                                  source=dataclasses.replace(src.source, warnings=list(src.source.warnings),
                                                             metadata=dict(src.source.metadata or {})))
        self.push_undo("Duplicar registro")
        self.project.recordings.append(rec)
        self.project.add_log("duplicar_registro", recording_id=rec.id, origen_id=rid, name=rec.name)
        self.rec_id = rec.id
        self.refresh_all(reset_view=True)
        self.status(f"Registro duplicado: «{rec.name}» [{rec.id}], sin resultados. El original [{rid}] no cambia.")
        return rec.id

    def check_updates(self):
        """U01: comprobación manual de actualizaciones firmadas (desactivada sin configuración autorizada)."""
        from .updates import check_for_updates
        return check_for_updates(self)

    def set_recording_in_outputs(self, rid: str, included: bool):
        """U01 (GA): incluye o excluye un registro de informes y exportaciones sin borrar sus datos ni resultados."""
        from ..core.scope import set_excluded
        if set_excluded(self.project.results, rid, not included):
            self.project.add_log("alcance_exportacion", recording_id=rid, incluido=bool(included))
            self.refresh_all()
            self.status(("Registro incluido en" if included else "Registro excluido de") +
                        " informes y exportaciones. Sus datos y resultados se conservan." +
                        ("" if included else " Ojo: versiones anteriores a 0.9.0a1 ignoran esta exclusión si abren "
                         "el proyecto."), 12000)

    def run_on_all_recordings(self, kind: str):
        """Repite el análisis ('evocados' o 'ecg') en todos los registros, buscando canales por nombre."""
        panel = self.evoked if kind == "evocados" else self.ecg
        rec0 = self.current_recording()
        if rec0 is None:
            return []
        combos = [panel.det_chan, panel.sig] if kind == "evocados" else [panel.sig]
        names = []
        for cb in combos:
            k = cb.currentData()
            if not k or split_key(k)[0] != "orig":
                QtWidgets.QMessageBox.information(self, "Lote", "El análisis en lote solo admite canales originales.")
                return []
            names.append(rec0.channel(split_key(k)[1]).name)
        state = panel.get_state()
        done, skipped = [], []
        with self.undo_group(f"{kind} en todos los registros"):
            for rec in list(self.project.recordings):
                chans = {c.name: c.id for c in rec.channels}
                if any(n not in chans for n in names):
                    skipped.append(rec.name)
                    continue
                self.rec_id = rec.id
                self.refresh_all()
                st = dict(state)
                if kind == "evocados":
                    st.update(det_chan=f"orig:{chans[names[0]]}", sig=f"orig:{chans[names[1]]}")
                else:
                    st.update(sig=f"orig:{chans[names[0]]}")
                panel.set_state(st)
                if kind == "evocados":
                    panel.detect()
                    panel._measure_signal(st["sig"], panel.sig.currentText(), False, ask=False)
                else:
                    panel.detect()
                done.append(rec.name)
        self.rec_id = rec0.id
        self.refresh_all()
        panel.set_state(state)
        self.project.add_log("analisis_en_lote", tipo=kind, registros=done, omitidos=skipped, canales=names)
        msg = f"{kind}: {len(done)} registro(s) analizados."
        if skipped:
            msg += f" Omitidos por no tener los canales {names}: {', '.join(skipped)}."
        self.status(msg, 15000)
        return done

    def _tree_clicked(self, item, col):
        key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if key and split_key(key)[0] == "rec" and split_key(key)[1] != self.rec_id:
            self.rec_id = split_key(key)[1]
            self.refresh_all(reset_view=True)

    def _selected_tree_key(self):
        it = self.tree.currentItem()
        if it is None:
            return None
        key = it.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if key and split_key(key)[0] in ("orig", "der"):
            return key
        return None

    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None:
            return
        key = it.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if key and split_key(key)[0] == "rec":
            rid = split_key(key)[1]
            menu = QtWidgets.QMenu(self)

            def ask_remove():
                if QtWidgets.QMessageBox.question(
                        self, "Quitar registro", "¿Quitar este registro del proyecto, con sus canales derivados, "
                        "marcadores, regiones y todos sus resultados? Dejará de aparecer en informes y "
                        "exportaciones. El archivo original no se modifica. No se puede deshacer.\n\n"
                        "Si solo quiere dejarlo fuera del informe, use «Incluir en informes y exportaciones»."
                ) == QtWidgets.QMessageBox.StandardButton.Yes:
                    self.remove_recording(rid)
            menu.addAction("Metadatos experimentales…", lambda: self.edit_experiment(rid))
            if rid != self.rec_id:
                on = rid in self.ui_channels()["sincronizados"]
                menu.addAction("Dejar de mostrar junto al registro activo" if on else
                               "Mostrar sus canales junto al registro activo (por tiempo, sin remuestrear)",
                               lambda: self.set_synchronized(rid, not on))
                menu.addAction("Copiar sus eventos al registro activo (por tiempo)…", lambda: self.copy_events_from(rid))
            from ..core.scope import excluded_ids
            excl = rid in excluded_ids(self.project.results)
            a_inc = menu.addAction("Incluir en informes y exportaciones")
            a_inc.setCheckable(True)
            a_inc.setChecked(not excl)
            a_inc.setToolTip("Desmarcado: el registro y sus resultados se conservan en el proyecto, pero no entran en "
                             "ningún informe ni exportación. No borra nada.")
            a_inc.triggered.connect(lambda on: self.set_recording_in_outputs(rid, on))
            menu.addAction("Duplicar registro (para analizarlo con otra configuración)",
                           lambda: self.duplicate_recording(rid))
            menu.addAction("Quitar registro del proyecto…", ask_remove)
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if not key or split_key(key)[0] not in ("orig", "der"):
            return
        kkind, kid = split_key(key)
        self.tree.setCurrentItem(it)
        menu = QtWidgets.QMenu(self)
        sub = menu.addMenu("Crear canal derivado")
        for kind in OPERATIONS:
            sub.addAction(OPERATIONS[kind].label + "…", lambda k=kind: self.apply_operation(k))
        self.channel_menu_actions(menu, key)
        if kkind == "der":
            menu.addAction("Renombrar…", lambda: self._rename_derived(kid))
            menu.addAction("Ver operaciones", lambda: self._show_ops(kid))
            menu.addAction("Eliminar canal derivado", lambda: self._delete_derived(kid))
        else:
            menu.addAction("Información del canal", lambda: self._channel_info(kid))
            menu.addAction("Editar nombre, unidad y función…", lambda: self.edit_channel_meta(kid))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _rename_derived(self, did):
        d = next(d for d in self.project.derived if d.id == did)
        name, ok = QtWidgets.QInputDialog.getText(self, "Renombrar", "Nombre:", text=d.name)
        if ok and name.strip():
            d.name = name.strip()
            self.project.add_log("renombrar_derivado", derived_id=did, name=d.name)
            self.refresh_all()

    def _show_ops(self, did):
        d = next(d for d in self.project.derived if d.id == did)
        txt = json.dumps([{"operacion": o.kind, "parametros": o.params} for o in d.operations], indent=1,
                         ensure_ascii=False)
        QtWidgets.QMessageBox.information(self, d.name, f"Origen: {self.channel_names().get(d.source_channel_id)}"
                                                        f"\n\n{txt}")

    def _delete_derived(self, did):
        self.push_undo("eliminar canal derivado")
        self.project.remove_derived(did)
        self.cache.invalidate(did)
        self.refresh_all()

    def edit_channel_meta(self, cid, name=None, unit=None, role=None):
        """Cambia metadatos de un canal original (no sus datos). Sin argumentos abre un diálogo."""
        from ..core.model import ROLES
        from .import_dialog import ROLE_LABELS
        c = self.current_recording().channel(cid)
        if name is None:
            dlg = QtWidgets.QDialog(self)
            dlg.setWindowTitle("Metadatos del canal")
            f = QtWidgets.QFormLayout(dlg)
            e_name, e_unit = QtWidgets.QLineEdit(c.name), QtWidgets.QLineEdit(c.unit)
            e_role = QtWidgets.QComboBox()
            for r in ROLES:
                e_role.addItem(ROLE_LABELS[r], r)
            e_role.setCurrentIndex(ROLES.index(c.role))
            f.addRow("Nombre:", e_name)
            f.addRow("Unidad:", e_unit)
            f.addRow("Función:", e_role)
            f.addRow(QtWidgets.QLabel("<small>Solo cambian los metadatos; los datos originales no se modifican. "
                                      "Cambiar la unidad no reescala los valores.</small>"))
            bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                            QtWidgets.QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            f.addRow(bb)
            if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            name, unit, role = e_name.text().strip() or c.name, e_unit.text().strip(), e_role.currentData()
        old = {"name": c.name, "unit": c.unit, "role": c.role}
        c.name, c.unit, c.role = name, unit, role
        self.cache.invalidate()
        self.project.add_log("editar_metadatos_canal", channel_id=cid, antes=old,
                             despues={"name": name, "unit": unit, "role": role})
        self.refresh_all()

    def _channel_info(self, cid):
        rec = self.current_recording()
        c = rec.channel(cid)
        d = c.data
        ok = np.isfinite(d)
        QtWidgets.QMessageBox.information(
            self, c.name,
            f"Unidad: {c.unit or '(sin unidad)'}\nFunción: {c.role}\nColumna de origen: {c.source_column}\n"
            f"Muestras: {d.size:,}  (NaN: {(~ok).sum():,})\nMín / máx: {np.nanmin(d):.6g} / {np.nanmax(d):.6g}\n"
            f"SHA-256 de los datos: {c.sha256}\nArchivo: {rec.source.path}\nSHA-256 archivo: {rec.source.sha256}")

    def _rec_combo_changed(self, i):
        rid = self.rec_combo.itemData(i)
        if rid and rid != self.rec_id:
            self.rec_id = rid
            self.refresh_all(reset_view=True)

    # ================================================================ ayuda
    def about(self, modal: bool = True):
        import platform
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(f"Acerca de {APP_NAME}")
        dlg.resize(640, 560)
        lay = QtWidgets.QVBoxLayout(dlg)
        head = QtWidgets.QHBoxLayout()
        lg = QtWidgets.QLabel()
        lg.setPixmap(theme.logo_pixmap(72))
        head.addWidget(lg)
        head.addWidget(QtWidgets.QLabel(f"<div style='font-size:18pt;font-weight:600'>{APP_NAME}</div>"
                                        f"<div>{APP_SUBTITLE}</div><div>Versión {version_label()} · {APP_RELEASE_STATE} · Python "
                                        f"{platform.python_version()}</div>"
                                        f"<div><small>{build_detail_html()}</small></div>"), 1)
        lay.addLayout(head)
        txt = QtWidgets.QTextBrowser()
        txt.setOpenExternalLinks(False)
        txt.setHtml(
            f"<p><b>{APP_NOTICE}</b></p><p>{AVISO}</p>"
            "<ul><li>Los datos originales importados son de solo lectura; las transformaciones crean canales "
            "derivados con sus parámetros registrados.</li>"
            "<li>La derivada por mínimos cuadrados (ventana 3) y la integral por rectángulos concuerdan con los "
            "canales calculados de LabChart en dos registros reales; el resto de funciones no se ha contrastado "
            "con una referencia.</li>"
            "<li>QRS, P y T asistidos, RR atípicos y fiduciales trasladados desde el promedio quedan "
            "<i>pendientes de revisión</i>. PR/PQ, QT, Tp–Te y TQ requieren marcadores; sin ellos se informan "
            "como <i>no disponibles</i>. Ninguna corrección de QT es universal.</li>"
            "<li>ECG humano: la delimitación asistida se comparó con las marcas manuales de la PhysioNet QT "
            "Database (concordancia, no validación clínica) y no cumple las tolerancias CSE; revise los marcadores "
            "latido a latido. Rata y ratón no tienen anotaciones de referencia.</li>"
            "<li>El tipo de respuesta evocada no se clasifica: queda «no determinada» salvo que el usuario la "
            "documente.</li>"
            "<li>Los archivos .adicht no se leen: exporte desde LabChart a texto.</li></ul>"
            "<p><b>Créditos.</b><br>" + "<br>".join(f"{k}: {v}" for k, v in APP_CREDITS) +
            "<br><small>Desarrollo asistido por Claude (Anthropic) bajo la dirección del creador. La revisión del "
            "programa no es una validación clínica.</small></p>"
            "<p><b>Identidad.</b> Señalidor es el nombre de trabajo del proyecto. El programa se relaciona con el "
            "Laboratorio de Farmacia Clínica; no declara patrocinio, certificación ni aprobación institucional, y "
            "la atribución legal definitiva está pendiente. Símbolo e iconos: diseño original del proyecto.</p>"
            "<p><b>Bibliotecas de terceros</b> (detalles en LICENCIAS_TERCEROS.md): PySide6 / Qt (LGPL v3), "
            "pyqtgraph (MIT), NumPy (BSD), SciPy (BSD), openpyxl (MIT).</p>")
        lay.addWidget(txt, 1)
        b = QtWidgets.QPushButton("Cerrar")
        b.clicked.connect(dlg.accept)
        lay.addWidget(b, 0, QtCore.Qt.AlignmentFlag.AlignRight)
        if not modal or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return dlg  # capturas y pruebas sin pantalla
        dlg.exec()
        return dlg

    def start_tour(self, key: str = "general"):
        """1.1.1: recorrido guiado con recuadros flotantes (gui/tour.py)."""
        from .tour import TourOverlay, tours
        old = getattr(self, "_tour", None)
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        title, steps = tours(self)[key]
        self._tour = TourOverlay(self, steps, title)
        self._tour.finished.connect(lambda: setattr(self, "_tour", None))
        settings().setValue("recorrido/ofrecido", True)
        return self._tour

    def offer_first_tour(self):
        """La primera vez que se abre esta versión se muestra el recorrido general (se cierra con Esc o Terminar)."""
        st = settings()
        if st.value("recorrido/ofrecido", False, type=bool) or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if QtWidgets.QApplication.activeModalWidget() is not None:  # p. ej. la recuperación de copias: después
            QtCore.QTimer.singleShot(2000, self.offer_first_tour)
            return
        self.start_tour("general")

    def show_guide(self):
        """Muestra docs/MANUAL_DE_USUARIO.md (con sus imágenes) dentro de la aplicación."""
        import sys
        base = getattr(sys, "_MEIPASS", None)  # ejecutable de PyInstaller: recursos junto al programa
        docs = os.path.join(base, "docs") if base else os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "docs"))
        path = os.path.join(docs, "MANUAL_DE_USUARIO.md")
        if not os.path.isfile(path):
            QtWidgets.QMessageBox.information(self, "Manual de usuario", f"No se encontró {path}.")
            return
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Manual de usuario")
        dlg.resize(1000, 800)
        lay = QtWidgets.QVBoxLayout(dlg)
        tb = QtWidgets.QTextBrowser()
        tb.document().setBaseUrl(QtCore.QUrl.fromLocalFile(docs + os.sep))
        with open(path, encoding="utf-8") as f:
            tb.setMarkdown(f.read())
        fit_images(tb.document(), docs, 900)
        lay.addWidget(tb)
        self._guide = dlg  # referencia para que no se libere
        dlg.show()

    def help_view(self):
        QtWidgets.QMessageBox.information(
            self, "Uso del visor",
            "Rueda del ratón: zoom (sobre un eje: solo ese eje).\nArrastrar con botón izquierdo: desplazar "
            "(o ampliar rectángulo si «Zoom rectángulo» está activo).\nBotón derecho sobre el fondo: menú de la "
            "gráfica.\nF: ajustar todo · Y: autoescala vertical · +/−: zoom temporal · ←/→: desplazar · "
            "Ctrl+G: ir a tiempo.\nRegiones: arrastre bordes o el interior; clic derecho para medir.\n"
            "Marcadores: con la flecha ▾ del botón «Marcador» (o Editar › Añadir marcador) elija el tipo; el botón "
            "queda activo y cada clic en la gráfica añade uno. Arrástrelos para corregir; clic derecho para confirmar "
            "o eliminar.\nRecorridos guiados: Ayuda › Recorridos guiados.")
