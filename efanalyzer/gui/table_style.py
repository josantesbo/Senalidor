"""S100 (S5): tabla de resultados legible. Responde a «¿No hay forma de que la tabla de resultados sea más fácil de
leer?» (Isac).

- Columnas ordenadas y agrupadas: Identificación · Detección · Intervalos · HRV · Calidad · Revisión (ECG), y grupos
  equivalentes para evocados y presión. La fila de grupos se dibuja encima de los nombres de columna.
- Vistas predefinidas (Estándar, Esencial, Intervalos, Detección y calidad, Revisión, Completa) y selector de
  columnas por grupo.
- Columnas de identificación fijas al desplazarse en horizontal.
- Decimales coherentes por unidad (ms con 1, s con 3, lpm con 1, mV con 3…); el dato y lo que se copia conservan la
  precisión completa. El modelo sigue devolviendo el mismo texto (búsqueda y pruebas no cambian): solo cambia cómo
  se pinta la celda.
- Estado de cada medida también en texto (REQ, COR, REV, N/E, N/D), no solo con color; estado de la fila en la
  columna «Estado».
- Ayuda científica por celda: qué es, cómo se calcula, canal, latido, método, estado y motivo.
- Zoom con Ctrl + rueda, Ctrl + «+» / «−» y Ctrl + 0.
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import states as ST

STATE_KEY = "__estado__"   # columna virtual con el estado canónico de la fila

GROUP_ORDER = ("Identificación", "Detección", "Intervalos", "HRV", "Presión", "Pulso", "Amplitudes",
               "Latencias y duraciones", "Áreas", "Velocidades", "Tiempos", "Calidad", "Revisión", "Otros")

ECG_ORDER = (("Identificación", ("n", "t_R")),
             ("Detección", ("RR", "FC", "confianza_latido", "clase_latido")),
             ("Intervalos", ("PR_PQ", "segmento_PR_PQ", "QRS", "QT", "QTc", "Tp_Te", "TQ")),
             ("HRV", ("es_NN",)),
             ("Calidad", ("calidad_tramo",)),
             ("Revisión", (STATE_KEY, "estado_revision", "marcadores_corregidos", "marcadores_copiados",
                           "excluido")))
EVOKED_ORDER = (("Identificación", ("n_evento", "t_evento_s", "etiqueta_evento", "evento_id")),
                ("Amplitudes", ("pico_a_pico", "pico_positivo", "pico_negativo", "amplitud_max_menos_inicio",
                                "basal", "de_basal", "relacion_senal_ruido")),
                ("Latencias y duraciones", ("latencia_pico_positivo", "latencia_pico_negativo", "inicio_respuesta",
                                            "fin_respuesta", "duracion_respuesta", "duracion_entre_picos",
                                            "duracion_fase_positiva", "duracion_fase_negativa")),
                ("Áreas", ("area_neta", "area_absoluta", "area_positiva", "area_negativa", "integral_ventana",
                           "integral_rel_minimo", "integral_rel_inicio", "integral_rel_linea")),
                ("Velocidades", ("velocidad_despolarizacion", "velocidad_repolarizacion")),
                ("Tiempos", ("t_pico_positivo_s", "t_pico_negativo_s", "t_inicio_respuesta_s", "t_fin_respuesta_s",
                             "t_velocidad_despolarizacion_s", "t_velocidad_repolarizacion_s")),
                ("Revisión", (STATE_KEY, "estado_revision", "excluido", "condicion")))
BP_ORDER = (("Identificación", ("n_pulso", "t_pie_s", "t_sistolica_s")),
            ("Presión", ("PAS", "PAD", "PAM", "PP")),
            ("Pulso", ("IBI", "FC_pulso", "t_subida", "t_descenso", "dPdt_max", "dPdt_min", "area")),
            ("Calidad", ("calidad_pulso", "correlacion_plantilla")),
            ("Revisión", (STATE_KEY, "estado_revision", "excluido")))
ORDERS = {"ecg": ECG_ORDER, "evocados": EVOKED_ORDER, "presion": BP_ORDER}

PRESETS = {
    "ecg": {
        "Estándar": ("n", "t_R", "RR", "FC", "confianza_latido", "PR_PQ", "QRS", "QT", "QTc", "Tp_Te", "TQ",
                     "calidad_tramo", STATE_KEY),
        "Esencial": ("n", "t_R", "RR", "FC", "QT", "QTc", STATE_KEY),
        "Intervalos": ("n", "t_R", "PR_PQ", "segmento_PR_PQ", "QRS", "QT", "QTc", "Tp_Te", "TQ", STATE_KEY),
        "Detección y calidad": ("n", "t_R", "RR", "FC", "confianza_latido", "clase_latido", "calidad_tramo", "es_NN",
                                STATE_KEY),
        "Revisión": ("n", "t_R", STATE_KEY, "estado_revision", "marcadores_corregidos", "marcadores_copiados",
                     "excluido"),
    },
    "evocados": {
        "Estándar": ("n_evento", "t_evento_s", "etiqueta_evento", "pico_a_pico", "pico_positivo", "pico_negativo",
                     "latencia_pico_positivo", "latencia_pico_negativo", "duracion_respuesta", "area_neta",
                     "area_absoluta", STATE_KEY),
        "Esencial": ("n_evento", "t_evento_s", "pico_a_pico", "latencia_pico_positivo", "duracion_respuesta",
                     "area_neta", STATE_KEY),
        "Revisión": ("n_evento", "t_evento_s", STATE_KEY, "estado_revision", "excluido"),
    },
    "presion": {
        "Estándar": ("n_pulso", "t_pie_s", "PAS", "PAD", "PAM", "PP", "FC_pulso", "IBI", "calidad_pulso", STATE_KEY),
        "Esencial": ("n_pulso", "t_pie_s", "PAS", "PAD", "PAM", "FC_pulso", STATE_KEY),
        "Forma de onda": ("n_pulso", "t_pie_s", "t_subida", "t_descenso", "dPdt_max", "dPdt_min", "area", STATE_KEY),
    },
}
DEFAULT_PRESET = "Estándar"
COMPLETE = "Completa"
CUSTOM = "Personalizada"

GROUP_COLORS = {
    "claro": {"Identificación": "#e7ecf2", "Detección": "#e2f1ee", "Intervalos": "#e6eefa", "HRV": "#efe9f7",
              "Presión": "#f9e6e6", "Pulso": "#fbeee3", "Amplitudes": "#e6eefa", "Latencias y duraciones": "#e2f1ee",
              "Áreas": "#efe9f7", "Velocidades": "#fdf3dc", "Tiempos": "#eeeeee", "Calidad": "#fdf3dc",
              "Revisión": "#eeeeee", "Otros": "#eeeeee"},
    "oscuro": {"Identificación": "#24303c", "Detección": "#1f3532", "Intervalos": "#22314a", "HRV": "#302a40",
               "Presión": "#3d2626", "Pulso": "#3d2f22", "Amplitudes": "#22314a", "Latencias y duraciones": "#1f3532",
               "Áreas": "#302a40", "Velocidades": "#3a321c", "Tiempos": "#2a2f35", "Calidad": "#3a321c",
               "Revisión": "#2a2f35", "Otros": "#2a2f35"},
}

# E110: línea fina de cada grupo en la cabecera (sustituye a la franja coloreada)
GROUP_LINES = {
    "claro": {"Identificación": "#9fb0bf", "Detección": "#5fa89c", "Intervalos": "#6f94cf", "HRV": "#9c84c9",
              "Presión": "#cf7f7f", "Pulso": "#d29a66", "Amplitudes": "#6f94cf", "Latencias y duraciones": "#5fa89c",
              "Áreas": "#9c84c9", "Velocidades": "#d2b25e", "Tiempos": "#b5bcc2", "Calidad": "#d2b25e",
              "Revisión": "#b5bcc2", "Otros": "#b5bcc2"},
    "oscuro": {"Identificación": "#56677a", "Detección": "#3f8a7f", "Intervalos": "#4f72ac", "HRV": "#7a66a6",
               "Presión": "#a85f5f", "Pulso": "#a87a4c", "Amplitudes": "#4f72ac", "Latencias y duraciones": "#3f8a7f",
               "Áreas": "#7a66a6", "Velocidades": "#a68e46", "Tiempos": "#4a5259", "Calidad": "#a68e46",
               "Revisión": "#4a5259", "Otros": "#4a5259"},
}

# --------------------------------------------------------------------------------------- ayuda científica
METHOD_HELP = {
    "RR": "Tiempo entre el R de este latido y el R del latido anterior (detección automática de R).",
    "FC": "FC = 60 000 / RR (RR en ms). Unidad: latidos por minuto (lpm).",
    "PR_PQ": "Del inicio de P al inicio del QRS, medido entre marcadores fiduciales.",
    "segmento_PR_PQ": "Del final de P al inicio del QRS (no incluye la onda P).",
    "QRS": "Del inicio al final del QRS (criterio de pendiente asistido o marcadores).",
    "QT": "Del inicio del QRS al final de T.",
    "QTc": "QT corregido por la frecuencia con la fórmula del perfil (Fridericia QT / RR^(1/3) en humano por "
           "defecto; desactivado en rata y ratón).",
    "Tp_Te": "Del pico de T al final de T.",
    "TQ": "Del final de T de este latido al inicio del QRS del latido siguiente.",
    "t_R": "Tiempo absoluto del pico R en el registro.",
    "PAS": "Presión sistólica: máximo de la onda entre dos pies consecutivos.",
    "PAD": "Presión diastólica: mínimo de la onda al final del pulso (antes del pie siguiente).",
    "PAM": "Presión arterial media: promedio de la onda dentro del pulso (integral / duración).",
    "PP": "Presión de pulso = PAS − PAD.",
    "IBI": "Intervalo entre los pies de dos pulsos consecutivos.",
    "FC_pulso": "Frecuencia de pulso = 60 000 / intervalo entre pulsos (ms).",
    "t_subida": "Tiempo del pie al pico sistólico.",
    "t_descenso": "Tiempo del pico sistólico al pie siguiente.",
    "dPdt_max": "Pendiente máxima de la subida (derivada de la presión).",
    "dPdt_min": "Pendiente mínima (más negativa) del descenso.",
    "area": "Área bajo la onda sobre la diastólica del pulso.",
    "confianza_latido": "Confianza del latido (0 a 1): combina parecido con la plantilla, calidad del tramo, "
                        "plausibilidad del RR y acuerdo con un segundo detector. Ayuda de revisión, no validación.",
    "calidad_tramo": "Calidad de la ventana que contiene el latido: Buena, Aceptable, Deficiente o No evaluable.",
}


def _method_of(row: dict, key: str) -> str:
    copied = str(row.get("marcadores_copiados") or "")
    corrected = str(row.get("marcadores_corregidos") or "")
    v = row.get(key)
    st = v.get("estado") if isinstance(v, dict) else ""
    if st == "corregida_manual" or (corrected and key not in ("RR", "FC", "t_R")):
        return "corregido a mano (marcadores ajustados por el usuario" + (f": {corrected}" if corrected else "") + ")"
    if copied and key not in ("RR", "FC", "t_R"):
        return f"asistido (marcadores trasladados desde el latido promedio: {copied})"
    if st == "pendiente_revision" and key not in ("RR", "FC"):
        return "asistido (criterio automático débil; requiere revisión)"
    return "automático"


def cell_tooltip(row: dict, key: str, value_text: str, unit: str, context: dict | None = None) -> str:
    """Qué es, cómo se calculó, canal, latido, método, estado y motivo (sección 67 de la misión)."""
    from ..analysis.nomenclature import definition, display_name
    v = row.get(key)
    if not (isinstance(v, dict) and "valor" in v):
        return ""
    state = ST.measurement_state(v, row.get("estado_revision"))
    name = display_name(key)
    head = f"{name} = {value_text} {unit}".rstrip() if v.get("valor") is not None else f"{name}: {state}"
    lines = [head]
    d = definition(key)
    if d:
        lines.append(f"Qué es: {d}")
    if key in METHOD_HELP:
        lines.append(f"Cómo se calcula: {METHOD_HELP[key]}")
    ctx = context or {}
    where = []
    if ctx.get("registro"):
        where.append(f"registro {ctx['registro']}")
    if ctx.get("senal"):
        where.append(f"canal {ctx['senal']}")
    if ctx.get("especie"):
        where.append(f"perfil {ctx['especie']}")
    if where:
        lines.append("Dónde: " + ", ".join(where))
    n = row.get("n") or row.get("n_evento") or row.get("n_pulso")
    n = n.get("valor") if isinstance(n, dict) else n
    t = row.get("t_R") or row.get("t_evento_s") or row.get("t_pie_s")
    t = t.get("valor") if isinstance(t, dict) else t
    if n is not None:
        lines.append(f"Fila: n.º {int(n)}" + (f" (t = {t:.3f} s)" if isinstance(t, (int, float)) else ""))
    lines.append(f"Método: {_method_of(row, key)}")
    lines.append(f"Estado: {state} · {ST.DESCRIPTIONS.get(state, '')}")
    if v.get("nota"):
        lines.append(f"Motivo o nota: {v['nota']}")
    lines.append(f"Clave en exportaciones: {key}")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------- formato
def decimals_for(unit: str, key: str = "") -> int | None:
    """Decimales que se muestran por unidad; None = cifras significativas (unidades sin regla)."""
    u = (unit or "").strip()
    if key in ("n", "n_evento", "n_pulso"):
        return 0
    if u == "s" or key.startswith("t_") and u in ("s", ""):
        return 3
    if u in ("ms", "lpm", "%", "mmHg", "µV", "uV", "µs"):
        return 1
    if u in ("kPa", "Hz"):
        return 2
    if u in ("mV", "V", "mV·ms", "mV/ms", "µV/ms"):
        return 3
    if u in ("mmHg/s",):
        return 0
    if key == "confianza_latido":
        return 2
    return None


def format_value(val, unit: str, key: str = "") -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "sí" if val else "no"
    if not isinstance(val, (int, float)):
        return str(val)
    d = decimals_for(unit, key)
    if d is None:
        return f"{val:.4g}"
    txt = f"{val:.{d}f}"
    if float(txt) == 0.0:
        txt = f"{0.0:.{d}f}"  # nunca «-0.0»
    return txt


def ordered_keys(kind: str, keys: list[str]) -> list[str]:
    """Claves en el orden de sus grupos, con la columna virtual «Estado»; las desconocidas antes de «Revisión»."""
    order = ORDERS.get(kind)
    if not order:
        return list(keys)
    seq = [k for _, ks in order for k in ks]
    present = set(keys) | {STATE_KEY}
    known = [k for k in seq if k in present]
    rest = [k for k in keys if k not in seq]
    rev = [k for k in known if group_of(kind, k) == "Revisión"]
    head = [k for k in known if k not in rev]
    return head + rest + rev


def group_of(kind: str, key: str) -> str:
    for g, ks in ORDERS.get(kind, ()):
        if key in ks:
            return g
    if kind not in ORDERS:
        return ""
    return "Otros"


# --------------------------------------------------------------------------------------- cabecera agrupada
class GroupedHeader(QtWidgets.QHeaderView):
    """Cabecera horizontal con una franja de grupos encima de los nombres de columna."""

    def __init__(self, parent=None, group_of_logical=None):
        super().__init__(QtCore.Qt.Orientation.Horizontal, parent)
        self.group_of_logical = group_of_logical or (lambda j: "")
        self.setSectionsClickable(True)
        self.setHighlightSections(True)
        self.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

    def band(self) -> int:
        has = any(self.group_of_logical(self.logicalIndex(v)) for v in range(min(self.count(), 60)))
        if not has:
            return 0
        f = QtGui.QFont(self.font())
        f.setPointSizeF(max(self.font().pointSizeF() - 1.0, 6.5))
        return QtGui.QFontMetrics(f).height() + 2

    def sizeHint(self):  # noqa: N802 (API de Qt)
        s = super().sizeHint()
        s.setHeight(s.height() + self.band())
        return s

    def paintSection(self, painter, rect, logical):  # noqa: N802 (API de Qt)
        b = self.band()
        painter.save()
        super().paintSection(painter, QtCore.QRect(rect.left(), rect.top() + b, rect.width(), rect.height() - b),
                             logical)
        painter.restore()

    def paintEvent(self, e):  # noqa: N802 (API de Qt)
        super().paintEvent(e)
        b = self.band()
        if not b:
            return
        from . import theme
        tname = theme.name()
        colors = GROUP_COLORS.get(tname, GROUP_COLORS["claro"])
        p = QtGui.QPainter(self.viewport())
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
        fg = QtGui.QColor(theme.current()["text"])
        border = QtGui.QColor(theme.current()["border"])
        f = QtGui.QFont(self.font())
        f.setBold(True)
        f.setPointSizeF(max(self.font().pointSizeF() - 1.0, 6.5))
        p.setFont(f)
        runs = []
        for v in range(self.count()):
            j = self.logicalIndex(v)
            if self.isSectionHidden(j):
                continue
            g = self.group_of_logical(j) or ""
            x = self.sectionViewportPosition(j)
            w = self.sectionSize(j)
            if runs and runs[-1][0] == g and runs[-1][2] == x:
                runs[-1][2] = x + w
            else:
                runs.append([g, x, x + w])
        # E110 (rediseño): franja sin relleno; el grupo se nombra en gris y se marca con una línea fina de su color
        bg = QtGui.QColor(theme.current()["base"])
        muted = QtGui.QColor(theme.current().get("muted", theme.current()["text"]))
        for g, x0, x1 in runs:
            r = QtCore.QRect(x0, 0, x1 - x0, b)
            p.fillRect(r, bg)
            p.fillRect(QtCore.QRect(x0 + 3, b - 2, max(x1 - x0 - 6, 0), 2),
                       QtGui.QColor(GROUP_LINES.get(tname, GROUP_LINES["claro"]).get(g, border.name())))
            if g:
                p.setPen(muted)
                p.drawText(r.adjusted(6, 0, -6, -2), QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(g, QtCore.Qt.TextElideMode.ElideRight, max(r.width() - 12, 0)))
        p.end()


# --------------------------------------------------------------------------------------- celdas
class MeasureDelegate(QtWidgets.QStyledItemDelegate):
    """Pinta valores con decimales por unidad y el código del estado (texto, además del color de fondo)."""

    def __init__(self, table):
        super().__init__(table)
        self.table = table

    def _row_key(self, index):
        t = self.table
        src = t.proxy.mapToSource(index) if index.model() is t.proxy else index
        if not src.isValid() or src.row() >= len(t.model_.rows):
            return None, None
        return t.model_.rows[src.row()], t.model_.keys[src.column()]

    def paint(self, painter, option, index):
        row, key = self._row_key(index)
        v = row.get(key) if row is not None else None
        if row is None or not (isinstance(v, dict) and "valor" in v) and key != STATE_KEY:
            return super().paint(painter, option, index)
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QtWidgets.QApplication.style()
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        rect = opt.rect.adjusted(4, 0, -5, 0)
        selected = bool(opt.state & QtWidgets.QStyle.StateFlag.State_Selected)
        pal = opt.palette
        fg = pal.color(QtGui.QPalette.ColorRole.HighlightedText if selected else QtGui.QPalette.ColorRole.Text)
        muted = QtGui.QColor(fg)
        muted.setAlpha(150)
        painter.save()
        if key == STATE_KEY:
            s = ST.row_state(row)
            painter.setPen(fg)
            painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
                             s.capitalize() if s != "EXCLUIDO" else "Excluido")
            painter.restore()
            return
        state = ST.measurement_state(v, row.get("estado_revision"))
        val, unit = self.table.model_.display_value(row, key)
        if val is None:
            from .widgets import short_reason
            reason = short_reason(v, 28)
            txt = ST.code(state) + (f" · {reason}" if reason else "")
            painter.setPen(muted)
            painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
                             painter.fontMetrics().elidedText(txt, QtCore.Qt.TextElideMode.ElideRight, rect.width()))
            painter.restore()
            return
        txt = format_value(val, unit, key)
        painter.setPen(fg)
        painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter), txt)
        if state not in (ST.AUTOMATICO, None):
            f = QtGui.QFont(opt.font)
            f.setPointSizeF(max(opt.font.pointSizeF() - 2.0, 6.0))
            painter.setFont(f)
            painter.setPen(muted)
            painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
                             ST.code(state))
        painter.restore()


# --------------------------------------------------------------------------------------- columnas fijas
class FrozenColumns(QtCore.QObject):
    """Vista superpuesta que deja fijas las primeras columnas visibles (Identificación) al desplazarse."""

    def __init__(self, table, count_func):
        super().__init__(table)
        self.table = table
        self.count_func = count_func
        v = QtWidgets.QTableView(table)
        self.view = v
        v.setObjectName("columnas_fijas")
        v.setModel(table.model())
        v.setSelectionModel(table.selectionModel())
        v.setItemDelegate(table.itemDelegate())
        v.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        v.verticalHeader().hide()
        v.setHorizontalHeader(GroupedHeader(v, table.horizontalHeader().group_of_logical))
        v.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
        v.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.setVerticalScrollMode(table.verticalScrollMode())
        v.setSelectionBehavior(table.selectionBehavior())
        v.setSelectionMode(table.selectionMode())
        v.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        v.setStyleSheet("QTableView#columnas_fijas{border:none;border-right:2px solid palette(mid);}")
        v.verticalHeader().setDefaultSectionSize(table.verticalHeader().defaultSectionSize())
        table.viewport().stackUnder(v)
        v.verticalScrollBar().valueChanged.connect(table.verticalScrollBar().setValue)
        table.verticalScrollBar().valueChanged.connect(v.verticalScrollBar().setValue)
        table.horizontalHeader().sectionResized.connect(lambda *_: self.refresh())
        table.horizontalHeader().sectionMoved.connect(lambda *_: self.refresh())
        table.horizontalHeader().sortIndicatorChanged.connect(
            lambda c, o: v.horizontalHeader().setSortIndicator(c, o))
        v.horizontalHeader().setSortIndicatorShown(True)
        v.horizontalHeader().sectionClicked.connect(self._sort)
        v.doubleClicked.connect(lambda ix: table.doubleClicked.emit(ix))
        v.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        v.customContextMenuRequested.connect(
            lambda pos: table.customContextMenuRequested.emit(table.viewport().mapFromGlobal(v.viewport().mapToGlobal(pos))))
        v.horizontalHeader().setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        v.horizontalHeader().customContextMenuRequested.connect(
            lambda pos: table.horizontalHeader().customContextMenuRequested.emit(pos))
        self.cols: list[int] = []
        self.refresh()

    def _sort(self, logical):
        h = self.table.horizontalHeader()
        order = QtCore.Qt.SortOrder.DescendingOrder if (h.sortIndicatorSection() == logical and
                                                        h.sortIndicatorOrder() == QtCore.Qt.SortOrder.AscendingOrder) \
            else QtCore.Qt.SortOrder.AscendingOrder
        self.table.sortByColumn(logical, order)

    def refresh(self):
        t, v = self.table, self.view
        n = self.count_func()
        h = t.horizontalHeader()
        cols = []
        for vis in range(h.count()):
            j = h.logicalIndex(vis)
            if not t.isColumnHidden(j):
                if len(cols) < n:
                    cols.append(j)
        self.cols = cols if n > 0 else []
        for j in range(t.model().columnCount()):
            v.setColumnHidden(j, j not in self.cols)
            if j in self.cols:
                v.setColumnWidth(j, t.columnWidth(j))
        # mismo orden visual que la tabla
        vh = v.horizontalHeader()
        for target, j in enumerate(self.cols):
            cur = vh.visualIndex(j)
            if cur != target and cur >= 0:
                vh.moveSection(cur, target)
        v.setVisible(bool(self.cols))
        f = t.font()
        v.setFont(f)
        v.verticalHeader().setDefaultSectionSize(t.verticalHeader().defaultSectionSize())
        self.geometry()

    def geometry(self):
        t, v = self.table, self.view
        if not self.cols:
            return
        w = sum(t.columnWidth(j) for j in self.cols)
        v.horizontalHeader().setFixedHeight(t.horizontalHeader().height())
        v.setGeometry(t.verticalHeader().width() + t.frameWidth(), t.frameWidth(), w + 2,
                      t.viewport().height() + t.horizontalHeader().height())


# --------------------------------------------------------------------------------------- selector de columnas
class ColumnChooser(QtWidgets.QDialog):
    """Columnas visibles por grupo, con casillas."""

    def __init__(self, table, parent=None):
        super().__init__(parent or table)
        self.setWindowTitle("Columnas visibles")
        self.resize(420, 520)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Marque las columnas que quiere ver. Ocultar una columna no borra datos y no "
                                       "cambia lo que se exporta."))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        lay.addWidget(self.tree, 1)
        m = table.model_
        groups = {}
        for j, k in enumerate(m.keys):
            g = group_of(table.kind, k) or "Columnas"
            if g not in groups:
                it = QtWidgets.QTreeWidgetItem([g])
                it.setFlags(it.flags() | QtCore.Qt.ItemFlag.ItemIsAutoTristate | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                self.tree.addTopLevelItem(it)
                groups[g] = it
            c = QtWidgets.QTreeWidgetItem([m.headers[j].replace("\n", " ")])
            c.setData(0, QtCore.Qt.ItemDataRole.UserRole, k)
            c.setFlags(c.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            c.setCheckState(0, QtCore.Qt.CheckState.Unchecked if k in table.hidden_keys
                            else QtCore.Qt.CheckState.Checked)
            groups[g].addChild(c)
        self.tree.expandAll()
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def hidden(self) -> set:
        out = set()
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                c = g.child(j)
                if c.checkState(0) != QtCore.Qt.CheckState.Checked:
                    out.add(c.data(0, QtCore.Qt.ItemDataRole.UserRole))
        return out
