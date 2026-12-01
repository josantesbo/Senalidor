"""Widgets auxiliares: diálogo de parámetros genérico y tabla de mediciones."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis.common import AUTOMATICA, MANUAL, NO_DISPONIBLE, PENDIENTE
from ..dsp.transforms import OPERATIONS

STATUS_COLORS = {
    AUTOMATICA: None,
    MANUAL: QtGui.QColor("#e3f2fd"),
    PENDIENTE: QtGui.QColor("#fff3cd"),
    NO_DISPONIBLE: QtGui.QColor("#eeeeee"),
}
STATUS_LABEL = {AUTOMATICA: "automática", MANUAL: "corregida manual", PENDIENTE: "pendiente de revisión",
                NO_DISPONIBLE: "no disponible"}


class ParamForm(QtWidgets.QWidget):
    """Formulario construido a partir de una lista de transforms.Param."""

    def __init__(self, params, values: dict | None = None, parent=None):
        super().__init__(parent)
        self.params = params
        self.widgets = {}
        form = QtWidgets.QFormLayout(self)
        values = values or {}
        for p in params:
            v = values.get(p.name, p.default)
            if p.kind == "float":
                w = QtWidgets.QDoubleSpinBox()
                w.setDecimals(6)
                w.setRange(p.minimum if p.minimum is not None else -1e12, p.maximum if p.maximum is not None else 1e12)
                w.setValue(float(v))
            elif p.kind == "int":
                w = QtWidgets.QSpinBox()
                w.setRange(int(p.minimum if p.minimum is not None else -10 ** 9),
                           int(p.maximum if p.maximum is not None else 10 ** 9))
                w.setValue(int(v))
            elif p.kind == "bool":
                w = QtWidgets.QCheckBox()
                w.setChecked(bool(v))
            else:
                w = QtWidgets.QComboBox()
                for c in p.choices:
                    w.addItem(str(c), c)
                idx = w.findData(v)
                w.setCurrentIndex(max(idx, 0))
            if p.help:
                w.setToolTip(p.help)
            form.addRow(p.label + ":", w)
            self.widgets[p.name] = (p, w)

    def values(self) -> dict:
        out = {}
        for name, (p, w) in self.widgets.items():
            if p.kind == "float":
                out[name] = float(w.value())
            elif p.kind == "int":
                out[name] = int(w.value())
            elif p.kind == "bool":
                out[name] = bool(w.isChecked())
            else:
                out[name] = w.currentData()
        return out


class OperationDialog(QtWidgets.QDialog):
    def __init__(self, kind: str, source_label: str, values: dict | None = None, parent=None, note: str = ""):
        super().__init__(parent)
        spec = OPERATIONS[kind]
        self.setWindowTitle(spec.label)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(f"<b>{spec.label}</b><br>Canal de origen: {source_label}<br>"
                                       f"<i>{spec.description}</i>"))
        if note:
            n = QtWidgets.QLabel(note)
            n.setWordWrap(True)
            n.setStyleSheet("color:#6d4c41")
            lay.addWidget(n)
        self.form = ParamForm(spec.params, values)
        lay.addWidget(self.form)
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("Nombre del canal derivado (opcional)")
        lay.addWidget(self.name)
        lay.addWidget(QtWidgets.QLabel("<small>Se crea un canal derivado nuevo. El original no se modifica.</small>"))
        b = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                       QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        b.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Crear canal")
        b.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        lay.addWidget(b)


SORT_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
STATE_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2

from .table_style import STATE_KEY  # noqa: E402  (columna virtual con el estado canónico de la fila)


class MeasureModel(QtCore.QAbstractTableModel):
    """Modelo de solo lectura para filas {clave: medida}; escala a decenas de miles de filas.

    `unit_prefs` ({clase: unidad}) cambia solo la presentación (cabecera y celdas); los datos no cambian."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[dict] = []
        self.keys: list[str] = []
        self.headers: list[str] = []
        self.units: list[str] = []
        self.unit_prefs: dict = {}
        self.context: dict = {}  # S100: registro, canal y especie de las filas (ayuda científica por celda)

    def sort_keys(self, col: int) -> list:
        """Claves de ordenación de una columna, calculadas una vez (se invalidan al cambiar las filas)."""
        cache = self.__dict__.setdefault("_sort_cache", {})
        if col not in cache:
            key = self.keys[col]
            out = []
            if key == STATE_KEY:
                from ..analysis.states import row_state
                cache[col] = [row_state(r) for r in self.rows]
                return cache[col]
            numeric = any(isinstance(r.get(key), dict) and "valor" in r.get(key) for r in self.rows[:200])
            for r in self.rows:
                v = r.get(key)
                if numeric:
                    val = v.get("valor") if isinstance(v, dict) else None
                    out.append(-1e308 if val is None else float(val))
                else:
                    out.append("" if v is None else str(v))
            cache[col] = out
        return cache[col]

    def set_rows(self, rows, keys=None):
        self.beginResetModel()
        self.__dict__["_sort_cache"] = {}
        self.rows = rows
        if keys is None:
            keys = []
            for r in rows:
                for k in r:
                    if k not in keys:
                        keys.append(k)
        self.keys = keys
        self._make_headers()
        self.endResetModel()

    def _make_headers(self):
        from ..analysis.nomenclature import display_name
        from ..core import units as U
        self.headers, self.units = [], []
        for k in self.keys:
            unit = next((r[k].get("unidad", "") for r in self.rows[:50] if isinstance(r.get(k), dict)), "")
            unit = U.to_display(1.0, unit, self.unit_prefs, k)[1] if unit else unit
            name = "Estado" if k == STATE_KEY else display_name(k)
            self.units.append(unit)
            self.headers.append(f"{name}\n({unit})" if unit else name)

    def set_unit_prefs(self, prefs: dict):
        self.beginResetModel()
        self.unit_prefs = dict(prefs or {})
        self._make_headers()
        self.endResetModel()

    def display_value(self, row: dict, key: str):
        """(valor, unidad) tal como se presenta."""
        from ..core import units as U
        v = row.get(key)
        if isinstance(v, dict) and "valor" in v:
            return U.to_display(v["valor"], v.get("unidad", ""), self.unit_prefs, key)
        return v, ""

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.keys)

    def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if (role == QtCore.Qt.ItemDataRole.ToolTipRole and orientation == QtCore.Qt.Orientation.Horizontal
                and section < len(self.keys)):
            from ..analysis.nomenclature import definition
            k = self.keys[section]
            if k == STATE_KEY:
                from ..analysis.states import legend_rows
                return ("Estado de la fila: el más restrictivo de sus medidas.\n" +
                        "\n".join(f"{s} ({c}): {d}" for s, c, d in legend_rows()))
            extra = f"{ECG_HELP[k]}\n" if k in ECG_HELP else ""
            from .table_style import METHOD_HELP
            how = f"\nCómo se calcula: {METHOD_HELP[k]}" if k in METHOD_HELP else ""
            return f"{extra}{definition(k)}{how}\nClave en exportaciones: {k}".strip()
        if role != QtCore.Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == QtCore.Qt.Orientation.Horizontal:
            return self.headers[section] if section < len(self.headers) else None
        return str(section + 1)

    def data(self, index, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        key = self.keys[index.column()]
        v = row.get(key)
        is_m = isinstance(v, dict) and "valor" in v
        if role == SORT_ROLE:
            # el valor guardado: las unidades de presentación multiplican por un factor positivo y no cambian el orden
            if is_m:
                val = v["valor"]
                return -1e308 if val is None else val
            return "" if v is None else str(v)
        if role == STATE_ROLE:
            return row.get("estado_revision", "")
        if key == STATE_KEY:
            from ..analysis.states import DESCRIPTIONS, row_state
            if role in (QtCore.Qt.ItemDataRole.DisplayRole, SORT_ROLE):
                return row_state(row)
            if role == QtCore.Qt.ItemDataRole.ToolTipRole:
                st = row_state(row)
                return f"{st}: {DESCRIPTIONS.get(st, 'excluido de los resúmenes')}"
            return None
        if row.get("excluido"):
            # fila excluida de los resúmenes: se ve, pero atenuada y tachada (además de la columna «excluido»)
            if role == QtCore.Qt.ItemDataRole.ForegroundRole:
                return QtGui.QColor("#8a8f96")
            if role == QtCore.Qt.ItemDataRole.FontRole:
                f = QtGui.QFont()
                f.setStrikeOut(key != "excluido")
                f.setItalic(True)
                return f
            if role == QtCore.Qt.ItemDataRole.ToolTipRole:
                return f"Excluido de los resúmenes: {row['excluido']}"
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            if is_m:
                val = self.display_value(row, key)[0]
                if val is None:
                    reason = short_reason(v) if v.get("estado") == "no_disponible" else ""
                    return f"— ({reason})" if reason else "—"
                return f"{val:.6g}" if isinstance(val, float) else str(val)
            if key == "estado_revision":
                from ..analysis.review import LABELS
                return LABELS.get(v, v or "")
            return "" if v is None else str(v)
        if role == QtCore.Qt.ItemDataRole.BackgroundRole and is_m:
            from . import theme
            return theme.status_color(v.get("estado", ""))
        if role == QtCore.Qt.ItemDataRole.ToolTipRole and is_m:
            st = v.get("estado", "")
            tip = STATUS_LABEL.get(st, st)
            base = tip + (f": {v['nota']}" if v.get("nota") else "")
            # S100 (S5): qué es, cómo se calcula, canal, latido, método y estado (sección 67 de la misión)
            from .table_style import cell_tooltip, format_value
            val, unit = self.display_value(row, key)
            sci = cell_tooltip(row, key, format_value(val, unit, key), unit, self.context)
            return f"{base}\n\n{sci}" if sci else base
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            return int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        return None


class _Filter(QtCore.QSortFilterProxyModel):
    """Búsqueda de texto en cualquier columna y filtro por estado de revisión o de medida."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.state = ""  # "" = todos; un estado de revisión; "con_pendientes"; "excluidos"
        self.t_range = None  # (clave de tiempo, a, b): solo filas con ese tiempo dentro de [a, b]
        self.setSortRole(SORT_ROLE)

    def _refilter(self, change):
        if hasattr(self, "beginFilterChange"):  # Qt ≥ 6.9
            self.beginFilterChange()
            change()
            self.endFilterChange(QtCore.QSortFilterProxyModel.Direction.Rows)
        else:
            change()
            self.invalidateFilter()

    def set_text(self, text: str):
        self._refilter(lambda: setattr(self, "text", (text or "").strip().lower()))

    def set_state(self, state: str):
        self._refilter(lambda: setattr(self, "state", state or ""))

    def set_time_range(self, rng):
        self._refilter(lambda: setattr(self, "t_range", rng))

    def lessThan(self, left, right):  # noqa: N802 (API de Qt)
        keys = self.sourceModel().sort_keys(left.column())
        return keys[left.row()] < keys[right.row()]

    def filterAcceptsRow(self, source_row, source_parent):
        m = self.sourceModel()
        row = m.rows[source_row]
        if self.t_range is not None:
            key, a, b = self.t_range
            v = row.get(key)
            t = v.get("valor") if isinstance(v, dict) else v
            if t is None or not (a <= t <= b):
                return False
        if self.state:
            if self.state == "excluidos":
                if not row.get("excluido"):
                    return False
            elif self.state == "con_pendientes":
                if not any(isinstance(v, dict) and v.get("estado") == PENDIENTE for v in row.values()):
                    return False
            elif self.state.startswith("nd:"):  # L01: medición no disponible (todas las ECG o una variable)
                keys = ECG_ND_KEYS if self.state == "nd:*" else (self.state[3:],)
                if not any(isinstance(row.get(k), dict) and "valor" in row[k] and row[k]["valor"] is None
                           for k in keys):
                    return False
            elif self.state == "copiados":  # L01: algún marcador copiado del promedio sin ajuste al latido
                if not row.get("marcadores_copiados"):
                    return False
            elif row.get("estado_revision") != self.state:
                return False
        if self.text:
            for j in range(m.columnCount()):
                txt = m.data(m.index(source_row, j)) or ""
                if self.text in str(txt).lower():
                    return True
            return False
        return True


ECG_ND_KEYS = ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ")


class MeasureTable(QtWidgets.QTableView):
    """Tabla de mediciones: colorea por estado y muestra el criterio como tooltip.

    Ordenar (clic en la cabecera), buscar y filtrar no cambian los datos. Toda la API pública usa índices de
    la lista de filas original (`rows`), no la posición visible."""

    cellDoubleClicked = QtCore.Signal(int, int)
    rowMenuRequested = QtCore.Signal(list, QtCore.QPoint)  # filas seleccionadas, posición global
    currentSourceRowChanged = QtCore.Signal(int)

    def __init__(self, parent=None, name: str = ""):
        super().__init__(parent)
        self.name = name
        from . import table_style as TS
        self.kind = name if name in TS.ORDERS else ""
        self.preset = TS.DEFAULT_PRESET if self.kind else TS.COMPLETE
        self._bar = None  # barra de búsqueda y filtros (TableBar), si la hay
        self.model_ = MeasureModel(self)
        self.proxy = _Filter(self)
        self.proxy.setSourceModel(self.model_)
        # S100 (S5): cabecera con la franja de grupos (Identificación, Detección, Intervalos…)
        self.setHorizontalHeader(TS.GroupedHeader(self, self._group_of_logical))
        self.setModel(self.proxy)
        self.setItemDelegate(TS.MeasureDelegate(self))
        self.setAlternatingRowColors(True)
        self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._zoom = 1.0
        self.horizontalHeader().setSortIndicator(-1, QtCore.Qt.SortOrder.AscendingOrder)
        self.setSortingEnabled(True)  # sin columna de orden: las filas quedan en su orden original
        self.horizontalHeader().setSortIndicatorShown(True)
        self.horizontalHeader().setSectionsMovable(True)
        self.horizontalHeader().setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.horizontalHeader().customContextMenuRequested.connect(self._header_menu)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.verticalHeader().setDefaultSectionSize(20)
        self.doubleClicked.connect(lambda ix: self.cellDoubleClicked.emit(self._src(ix.row()), ix.column()))
        self.selectionModel().currentRowChanged.connect(
            lambda cur, prev: self.currentSourceRowChanged.emit(self._src(cur.row()) if cur.isValid() else -1))
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(
            lambda pos: self.rowMenuRequested.emit(self.selected_rows(), self.viewport().mapToGlobal(pos)))
        self.hidden_keys: set = set()
        a = QtGui.QAction("Copiar", self)
        a.setShortcut(QtGui.QKeySequence.StandardKey.Copy)
        a.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        a.triggered.connect(self.copy_selection)
        self.addAction(a)
        for seq, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1), ("Ctrl+0", 0)):
            z = QtGui.QAction(self)
            z.setShortcut(QtGui.QKeySequence(seq))
            z.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
            z.triggered.connect(lambda _=False, s=step: self.zoom_step(s))
            self.addAction(z)
        self.frozen = TS.FrozenColumns(self, self._frozen_count) if self.kind else None
        self._load_zoom()

    # --- S100 (S5): grupos, columnas fijas, vistas y zoom
    def _group_of_logical(self, j: int) -> str:
        from .table_style import group_of
        if not self.kind or j >= len(self.model_.keys):
            return ""
        return group_of(self.kind, self.model_.keys[j])

    def _frozen_count(self) -> int:
        """Columnas visibles del grupo «Identificación» al principio (las que quedan fijas)."""
        if not self.kind:
            return 0
        h = self.horizontalHeader()
        n = 0
        for vis in range(h.count()):
            j = h.logicalIndex(vis)
            if self.isColumnHidden(j):
                continue
            if self._group_of_logical(j) != "Identificación":
                break
            n += 1
        return min(n, 3)

    def resizeEvent(self, e):  # noqa: N802 (API de Qt)
        super().resizeEvent(e)
        if self.frozen is not None:
            self.frozen.geometry()

    def updateGeometries(self):  # noqa: N802 (API de Qt)
        super().updateGeometries()
        if getattr(self, "frozen", None) is not None:
            self.frozen.geometry()

    def wheelEvent(self, e):  # noqa: N802 (API de Qt)
        if e.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            self.zoom_step(1 if e.angleDelta().y() > 0 else -1)
            e.accept()
            return
        super().wheelEvent(e)

    ZOOMS = (0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75)

    def zoom_step(self, step: int):
        if step == 0:
            z = 1.0
        else:
            cur = min(range(len(self.ZOOMS)), key=lambda i: abs(self.ZOOMS[i] - self._zoom))
            z = self.ZOOMS[max(0, min(len(self.ZOOMS) - 1, cur + step))]
        self.set_zoom(z)
        from .main_window import settings
        settings().setValue("tablas/zoom", z)

    def _load_zoom(self):
        try:
            from .main_window import settings
            z = float(settings().value("tablas/zoom", 1.0) or 1.0)
        except (TypeError, ValueError):
            z = 1.0
        if abs(z - 1.0) > 1e-6:
            self.set_zoom(z)

    def set_zoom(self, z: float):
        self._zoom = z
        f = QtGui.QFont(QtWidgets.QApplication.font())
        f.setPointSizeF(max(f.pointSizeF() * z, 6.0))
        self.setFont(f)
        self.horizontalHeader().setFont(f)
        self.verticalHeader().setDefaultSectionSize(int(QtGui.QFontMetrics(f).height() * 1.35) + 2)
        if self.frozen is not None:
            self.frozen.view.horizontalHeader().setFont(f)
            self.frozen.refresh()

    def presets(self) -> list[str]:
        from . import table_style as TS
        return list(TS.PRESETS.get(self.kind, {})) + [TS.COMPLETE]

    def apply_preset(self, name: str, save: bool = True):
        """Vista predefinida: oculta las columnas que no son de esa vista. «Completa» las muestra todas."""
        from . import table_style as TS
        self.preset = name
        keys = self.model_.keys
        if name == TS.COMPLETE or not self.kind:
            self.hidden_keys = set()
        elif name in TS.PRESETS.get(self.kind, {}):
            keep = set(TS.PRESETS[self.kind][name])
            self.hidden_keys = {k for k in keys if k not in keep}
        self._apply_hidden()
        if save and self.name:
            from .main_window import settings
            settings().setValue(f"tablas/{self.name}/vista", name)
            if name != TS.CUSTOM:
                settings().remove(f"tablas/{self.name}/ocultas")

    def choose_columns(self):
        from . import table_style as TS
        dlg = TS.ColumnChooser(self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.hidden_keys = dlg.hidden()
            self.preset = TS.CUSTOM
            self._apply_hidden()
            if self.name:
                from .main_window import settings
                settings().setValue(f"tablas/{self.name}/vista", TS.CUSTOM)
                settings().setValue(f"tablas/{self.name}/ocultas", ",".join(sorted(self.hidden_keys)))
            if self._bar is not None:
                self._bar.sync_preset()

    # --- correspondencia fila visible ↔ fila de datos
    def _src(self, proxy_row: int) -> int:
        if proxy_row < 0:
            return -1
        return self.proxy.mapToSource(self.proxy.index(proxy_row, 0)).row()

    def _proxy_row(self, source_row: int) -> int:
        ix = self.proxy.mapFromSource(self.model_.index(source_row, 0))
        return ix.row() if ix.isValid() else -1

    def selectRow(self, source_row: int):  # noqa: N802 (API de Qt)
        pr = self._proxy_row(source_row)
        if pr < 0 and (self.proxy.text or self.proxy.state or self.proxy.t_range):
            self.clear_filters()  # la fila pedida estaba oculta por el filtro
            pr = self._proxy_row(source_row)
        if pr >= 0:
            super().selectRow(pr)
            self.scrollTo(self.proxy.index(pr, 0), QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible)

    def current_source_row(self) -> int:
        ix = self.currentIndex()
        return self._src(ix.row()) if ix.isValid() else -1

    def scroll_to_source(self, source_row: int):
        pr = self._proxy_row(source_row)
        if pr >= 0:
            self.scrollTo(self.proxy.index(pr, 0), QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)

    def selected_rows(self) -> list[int]:
        if not self.selectionModel():
            return []
        return sorted({self._src(ix.row()) for ix in self.selectionModel().selectedRows()})

    def visible_source_rows(self) -> list[int]:
        return [self._src(i) for i in range(self.proxy.rowCount())]

    @property
    def rows(self):
        return self.model_.rows

    def rowCount(self) -> int:
        return self.model_.rowCount()

    # --- búsqueda y filtros
    def set_filter_text(self, text: str):
        self.proxy.set_text(text)

    def set_filter_state(self, state: str):
        self.proxy.set_state(state)

    def set_time_range(self, key: str | None, a: float = 0.0, b: float = 0.0):
        self.proxy.set_time_range((key, a, b) if key else None)
        if self._bar is not None:
            self._bar._count()

    def clear_filters(self):
        self.proxy.set_text("")
        self.proxy.set_state("")
        self.proxy.set_time_range(None)
        self.filtersCleared()

    def filtersCleared(self):  # noqa: N802 — la barra de búsqueda se entera por aquí
        if self._bar is not None:
            self._bar.reset()

    def set_unit_prefs(self, prefs: dict):
        self.model_.set_unit_prefs(prefs)
        self._apply_hidden()

    # --- columnas
    def _header_menu(self, pos):
        menu = QtWidgets.QMenu(self)
        if self.kind:
            menu.addSection("Vista")
            for p in self.presets():
                a = menu.addAction(p)
                a.setCheckable(True)
                a.setChecked(p == self.preset)
                a.triggered.connect(lambda _=False, p=p: (self.apply_preset(p), self._bar and self._bar.sync_preset()))
            menu.addAction("Elegir columnas por grupo…", self.choose_columns)
        menu.addSection("Columnas visibles")
        for j, k in enumerate(self.model_.keys):
            a = menu.addAction(self.model_.headers[j].replace("\n", " "))
            a.setCheckable(True)
            a.setChecked(k not in self.hidden_keys)
            a.toggled.connect(lambda on, k=k: self.set_column_visible(k, on))
        menu.addSeparator()
        menu.addAction("Mostrar todas", lambda: [self.set_column_visible(k, True) for k in list(self.hidden_keys)])
        menu.addAction("Orden original de filas", lambda: (self.sortByColumn(-1, QtCore.Qt.SortOrder.AscendingOrder),
                                                            self.proxy.sort(-1)))
        menu.exec(self.horizontalHeader().mapToGlobal(pos))

    def set_column_visible(self, key: str, on: bool):
        (self.hidden_keys.discard if on else self.hidden_keys.add)(key)
        from . import table_style as TS
        self.preset = TS.CUSTOM
        self._apply_hidden()
        if self.name:
            from .main_window import settings
            settings().setValue(f"tablas/{self.name}/ocultas", ",".join(sorted(self.hidden_keys)))
            settings().setValue(f"tablas/{self.name}/vista", TS.CUSTOM)
        if self._bar is not None:
            self._bar.sync_preset()

    def _apply_hidden(self):
        for j, k in enumerate(self.model_.keys):
            self.setColumnHidden(j, k in self.hidden_keys)
        if getattr(self, "frozen", None) is not None:
            self.frozen.refresh()

    def load_hidden(self):
        """Vista guardada; las columnas ocultas a mano de versiones anteriores se conservan como «Personalizada»."""
        if not self.name:
            return
        from . import table_style as TS
        from .main_window import settings
        v = settings().value(f"tablas/{self.name}/ocultas", "")
        self.hidden_keys = {x for x in str(v or "").split(",") if x}
        saved = str(settings().value(f"tablas/{self.name}/vista", "") or "")
        if saved:
            self.preset = saved
        elif self.hidden_keys:
            self.preset = TS.CUSTOM
        else:
            self.preset = TS.DEFAULT_PRESET if self.kind else TS.COMPLETE

    # --- copiar y exportar la selección
    def selection_table(self, rows: list[int] | None = None) -> tuple[list[str], list[list]]:
        """Cabecera y filas (valores tal como se presentan, columnas visibles en su orden actual)."""
        rows = self.selected_rows() if rows is None else rows
        hdr = self.horizontalHeader()
        cols = [hdr.logicalIndex(v) for v in range(hdr.count())]
        cols = [j for j in cols if not self.isColumnHidden(j)]
        head = [self.model_.headers[j].replace("\n", " ") for j in cols]
        out = []
        for i in rows:
            r = self.model_.rows[i]
            line = []
            for j in cols:
                k = self.model_.keys[j]
                v = r.get(k)
                if isinstance(v, dict) and "valor" in v:
                    line.append(self.model_.display_value(r, k)[0])
                else:
                    line.append(self.model_.data(self.model_.index(i, j)))
            out.append(line)
        return head, out

    def copy_selection(self):
        head, rows = self.selection_table()
        if not rows:
            return
        txt = "\t".join(head) + "\n" + "\n".join(
            "\t".join("" if v is None else (repr(v) if isinstance(v, float) else str(v)) for v in r) for r in rows)
        QtWidgets.QApplication.clipboard().setText(txt)

    def set_rows(self, rows: list[dict], keys: list[str] | None = None, context: dict | None = None):
        """context (S100): registro, canal y especie de las filas, para la ayuda científica de cada celda."""
        if self.kind:
            from .table_style import ordered_keys
            if keys is None:
                keys = []
                for r in rows:
                    for k in r:
                        if k not in keys:
                            keys.append(k)
            keys = ordered_keys(self.kind, keys) if rows else keys
        self.model_.context = dict(context or {})
        self.model_.set_rows(rows, keys)
        from . import table_style as TS
        if self.kind and self.preset not in (TS.CUSTOM,):
            # la vista se recalcula con las columnas de estas filas (cambian según el análisis)
            keep = None if self.preset == TS.COMPLETE else set(TS.PRESETS.get(self.kind, {}).get(self.preset, ()))
            if keep is not None:
                self.hidden_keys = {k for k in self.model_.keys if k not in keep}
            else:
                self.hidden_keys = set()
        # ajustar ancho con una muestra de filas (rápido incluso con muchas filas)
        self.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        fm = self.fontMetrics()
        for j, h in enumerate(self.model_.headers):
            w = max(fm.horizontalAdvance(x) for x in h.split("\n")) + 18
            for i in range(min(len(rows), 30)):
                txt = self.model_.data(self.model_.index(i, j)) or ""
                w = max(w, fm.horizontalAdvance(txt) + 14)
            self.setColumnWidth(j, min(w, 260))
        self._apply_hidden()


class TableBar(QtWidgets.QWidget):
    """Barra de búsqueda y filtros de una MeasureTable."""

    FILTERS = (("", "Todas las filas"), ("con_pendientes", "Con medidas pendientes"),
               ("detectado_automaticamente", "Detectadas, sin revisar"), ("pendiente", "Pendientes"),
               ("corregido", "Corregidas"), ("revisado", "Revisadas"), ("no_identificable", "No identificables"),
               ("excluidos", "Rechazadas (excluidas)"),
               # L01: localizar mediciones ausentes y marcadores copiados (solo filas de ECG los tienen)
               ("nd:*", "ECG: alguna medición no disponible"), ("nd:PR_PQ", "ECG: PR/PQ no disponible"),
               ("nd:QT", "ECG: QT no disponible"), ("nd:TQ", "ECG: TQ no disponible"),
               ("copiados", "ECG: marcadores copiados del promedio"))

    def __init__(self, table: MeasureTable, parent=None):
        super().__init__(parent)
        self.table = table
        table._bar = self
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Buscar en la tabla…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(table.set_filter_text)
        self.search.textChanged.connect(lambda t: table.set_time_range(None) if not t else None)
        self.state = QtWidgets.QComboBox()
        for k, lab in self.FILTERS:
            self.state.addItem(lab, k)
        self.state.currentIndexChanged.connect(lambda *_: table.set_filter_state(self.state.currentData()))
        self.state.activated.connect(lambda i: table.set_time_range(None) if i == 0 else None)
        self.state.setToolTip("Filtrar por estado de revisión")
        # L01: los filtros nuevos tienen textos largos; la lista no debe ensanchar la ventana (1366×768 al 125 %)
        self.state.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.state.setMinimumContentsLength(14)  # S100: deja sitio al botón «Vista» (la lista muestra el texto entero)
        self.count = QtWidgets.QLabel()
        for sig in (table.proxy.rowsInserted, table.proxy.rowsRemoved, table.proxy.modelReset,
                    table.proxy.layoutChanged):
            sig.connect(self._count)
        self.warn = QtWidgets.QLabel()
        self.warn.setVisible(False)
        self.warn.setWordWrap(False)
        # S100 (S5): vistas predefinidas y selector de columnas en un solo botón con menú (estrecho: la ventana debe
        # caber en 1366×768 al 125 %)
        self.b_view = QtWidgets.QToolButton()
        self.b_view.setText("Vista")
        self.b_view.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.view_menu = QtWidgets.QMenu(self.b_view)
        self.view_menu.aboutToShow.connect(self._fill_view_menu)
        self.b_view.setMenu(self.view_menu)
        self.b_view.setVisible(bool(table.kind))
        lay.addWidget(self.search, 2)
        lay.addWidget(self.state, 1)
        lay.addWidget(self.b_view)
        lay.addWidget(self.count)
        lay.addWidget(self.warn)
        self.sync_preset()
        self.setToolTip("Clic en una cabecera: ordenar · «Vista»: qué columnas se ven · "
                        "Ctrl + rueda o Ctrl + «+»/«−»: tamaño de letra · Ctrl+C: copiar la selección · "
                        "doble clic: ir al latido o evento · clic derecho en filas: excluir, revisar, exportar")

    def _fill_view_menu(self):
        from . import table_style as TS
        m = self.view_menu
        m.clear()
        m.addSection("Vista de la tabla")
        for p in self.table.presets():
            a = m.addAction(p)
            a.setCheckable(True)
            a.setChecked(p == self.table.preset)
            a.triggered.connect(lambda _=False, p=p: (self.table.apply_preset(p), self.sync_preset()))
        if self.table.preset == TS.CUSTOM:
            a = m.addAction(TS.CUSTOM)
            a.setCheckable(True)
            a.setChecked(True)
        m.addSeparator()
        m.addAction("Elegir columnas por grupo…", self.table.choose_columns)
        m.addSeparator()
        m.addAction("Letra más grande (Ctrl + «+»)", lambda: self.table.zoom_step(1))
        m.addAction("Letra más pequeña (Ctrl + «−»)", lambda: self.table.zoom_step(-1))
        m.addAction("Tamaño normal (Ctrl + 0)", lambda: self.table.zoom_step(0))

    def sync_preset(self):
        self.b_view.setToolTip(f"Vista actual: {self.table.preset}. Elegir qué columnas se ven (no cambia los datos "
                               "ni lo que se exporta) y el tamaño de letra.")

    def set_warning(self, text: str, detail: str = ""):
        """Aviso breve junto a la tabla; la explicación va en la ayuda emergente."""
        from . import theme
        self.warn.setText(f"<span style='color:{theme.current()['warning']}'>⚠ {text}</span>" if text else "")
        self.warn.setToolTip(detail or text)
        self.warn.setVisible(bool(text))

    def _count(self, *a):
        n, m = self.table.proxy.rowCount(), self.table.model_.rowCount()
        rng = self.table.proxy.t_range
        extra = f" (región {rng[1]:.3f}–{rng[2]:.3f} s)" if rng else ""
        self.count.setText((f"{n} de {m}" if n != m else f"{m} filas") + extra)

    def reset(self):
        for w in (self.search, self.state):
            w.blockSignals(True)
        self.search.clear()
        self.state.setCurrentIndex(0)
        for w in (self.search, self.state):
            w.blockSignals(False)
        self._count()


def legend_html() -> str:
    from . import theme
    t = theme.current()
    st, fg = t["status"], t["text"]
    # S100 (S6): los seis estados canónicos con su código de texto (no solo color). E110 (rediseño): una línea corta
    # y discreta; el significado de cada código está en la ayuda emergente (LEGEND_TIP)
    mu = t.get("muted", fg)
    return (f"<span style='color:{mu}'>Estados:</span> AUT · REV · "
            f"<span style='background:{st['corregida_manual']};color:{fg}'>&nbsp;COR&nbsp;</span> "
            f"<span style='background:{st['pendiente_revision']};color:{fg}'>&nbsp;REQ&nbsp;</span> "
            f"<span style='background:{st['no_disponible']};color:{fg}'>&nbsp;N/E · N/D&nbsp;</span>"
            f"<span style='color:{mu}'> · «Automática» no significa validada</span>")


LEGEND_TIP = ("AUT: calculada automáticamente, sin revisar · REV: revisada · COR: corregida a mano · "
              "REQ: requiere revisión · N/E: no evaluable · N/D: no disponible.\n"
              "«Automática» no significa validada. Pase el cursor sobre una celda para ver el criterio.")


# Ayuda contextual de las mediciones de ECG (solo interfaz: no cambia nombres, claves ni exportaciones).
ECG_HELP = {
    "RR": "RR: intervalo entre picos R consecutivos.",
    "QRS": "QRS: duración desde el inicio hasta el final del complejo QRS.",
    "QT": ("QT: intervalo desde el inicio del QRS hasta el final de T. Su exactitud depende de identificar "
           "bien el inicio del QRS y el final de T."),
    "TQ": "TQ: tiempo desde el final de T hasta el inicio del QRS siguiente.",
    "Tp_Te": "Tp–Te: tiempo desde el pico de T seleccionado hasta su final.",
    "PR_PQ": ("PR (intervalo): desde el inicio de P hasta el inicio del QRS; incluye la onda P. No es lo mismo "
              "que el segmento PR (columna «segmento_PR_PQ»), que va desde el final de P hasta el inicio del QRS."),
    "segmento_PR_PQ": ("Segmento PR: desde el final de P hasta el inicio del QRS; no incluye la onda P. "
                       "No es lo mismo que el intervalo PR."),
}


def ecg_help_text() -> str:
    """Las seis mediciones del ECG, una por línea, para tooltips."""
    return "\n".join(ECG_HELP[k] for k in ("RR", "QRS", "QT", "TQ", "Tp_Te", "PR_PQ"))


def short_reason(v: dict, max_len: int = 40) -> str:
    """Motivo breve de una medición no disponible, tomado de la nota que registró el cálculo.

    Solo se acorta el texto de la tabla; el motivo completo sigue en el tooltip y en las exportaciones.
    """
    note = (v.get("nota") or "").strip()
    if not note:
        return ""
    if note.startswith("falta marcador: "):
        note = "falta " + note[len("falta marcador: "):]
    elif note.startswith("último latido del segmento"):
        note = "último latido"
    return note if len(note) <= max_len else note[:max_len - 1].rstrip() + "…"


_LEGENDS: list = []


def legend_label() -> QtWidgets.QLabel:
    """Leyenda de estados con los colores del tema; `refresh_legends` la actualiza al cambiar de tema."""
    lab = QtWidgets.QLabel(legend_html())
    lab.setWordWrap(True)
    lab.setToolTip(LEGEND_TIP)
    f = lab.font()
    f.setPointSizeF(max(f.pointSizeF() - 0.5, 7.0))
    lab.setFont(f)
    _LEGENDS.append(lab)
    return lab


def refresh_legends():
    html = legend_html()
    for lab in list(_LEGENDS):
        try:
            lab.setText(html)
        except RuntimeError:  # widget ya destruido
            _LEGENDS.remove(lab)
