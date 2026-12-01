"""M02 (A3): bandeja de revisión con todas las incidencias, filtros, orden de prioridad y carga incremental.

El análisis automático guarda **todas** las incidencias en `rep["revisar"]`; esta bandeja solo decide cuántas filas
pinta a la vez (`PAGE` por paso, más al desplazarse o con «Cargar más»). Filtrar u ordenar actúa sobre la lista
completa, no sobre lo ya pintado. Nada aquí cambia una medición ni un marcador.
"""
from __future__ import annotations

from PySide6 import QtCore

PAGE = 300  # filas que se pintan por paso (límite de representación, no de detección ni de almacenamiento)

# Orden de prioridad documentado (menor = antes). Dentro de un mismo rango: magnitud descendente y después tiempo.
_RANKS = (
    ("especie no confirmada", 0, "especie"),
    ("discrepancia entre la medida del latido", 1, "discrepancia latido–plantilla"),
    ("sin medida propia del latido", 1, "discrepancia latido–plantilla"),
    ("posición de R", 2, "posición de R"),
    ("posible solapamiento entre un R", 2, "asociación R–T"),
    ("onda P ambigua", 3, "onda P ambigua"),
    ("RR atípico", 3, "RR atípico"),
    ("latido poco parecido", 3, "morfología del latido"),
    ("evento con", 4, "evento"),
    ("evento detectado", 4, "evento"),
    ("calidad:", 5, "calidad de señal"),
)
SORT_MODES = ("prioridad", "tiempo", "canal", "categoria")


def category_of(item: dict) -> tuple[int, str]:
    """(rango, categoría legible) de una incidencia según el texto de su tipo."""
    tipo = str(item.get("tipo", ""))
    for prefix, rank, name in _RANKS:
        if tipo.startswith(prefix):
            return rank, name
    return 6, "otros"


def _t(item) -> float:
    t = item.get("t")
    return float("inf") if t is None else float(t)


def sort_key(item: dict, mode: str = "prioridad"):
    rank, cat = category_of(item)
    mag = float(item.get("magnitud_ms") or 0.0)
    if mode == "tiempo":
        return (_t(item), rank)
    if mode == "canal":
        return (str(item.get("canal") or ""), _t(item))
    if mode == "categoria":
        return (cat, -mag, _t(item))
    return (rank, -mag, _t(item))


class ReviewTrayModel(QtCore.QAbstractTableModel):
    """Modelo de tabla sobre la lista completa de incidencias. `visible_count()` filas pintadas de `filtered_count()`
    que cumplen el filtro, de `total()` incidencias guardadas."""

    HEAD = ("Prioridad", "Categoría", "Qué", "Canal", "Tiempo (s)", "Magnitud (ms)")

    def __init__(self, items: list[dict], page: int = PAGE, parent=None):
        super().__init__(parent)
        self._items = list(items)
        self._page = max(1, int(page))
        self._text = ""
        self._channel = None
        self._category = None
        self._mode = "prioridad"
        self._order: list[int] = []
        self._shown = 0
        self._rebuild()

    # --- consulta ---
    def total(self) -> int:
        return len(self._items)

    def filtered_count(self) -> int:
        return len(self._order)

    def visible_count(self) -> int:
        return self._shown

    def item_at(self, row: int) -> dict:
        return self._items[self._order[row]]

    def channels(self) -> list[str]:
        return sorted({str(i.get("canal") or "") for i in self._items})

    def categories(self) -> list[str]:
        return sorted({category_of(i)[1] for i in self._items})

    def counts_by_category(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for i in self._items:
            c = category_of(i)[1]
            out[c] = out.get(c, 0) + 1
        return out

    # --- filtros y orden (sobre la lista completa) ---
    def set_filter(self, text: str | None = None, channel: str | None = ..., category: str | None = ...):
        if text is not None:
            self._text = text.strip().lower()
        if channel is not ...:
            self._channel = channel or None
        if category is not ...:
            self._category = category or None
        self._rebuild()

    def set_sort_mode(self, mode: str):
        if mode not in SORT_MODES:
            raise ValueError(f"orden desconocido: {mode!r}")
        self._mode = mode
        self._rebuild()

    def _match(self, it: dict) -> bool:
        if self._channel is not None and str(it.get("canal") or "") != self._channel:
            return False
        if self._category is not None and category_of(it)[1] != self._category:
            return False
        return not self._text or self._text in str(it.get("tipo", "")).lower()

    def _rebuild(self):
        self.beginResetModel()
        idx = [k for k, it in enumerate(self._items) if self._match(it)]
        idx.sort(key=lambda k: sort_key(self._items[k], self._mode))
        self._order = idx
        self._shown = min(self._page, len(idx))
        self.endResetModel()

    # --- carga incremental ---
    def canFetchMore(self, parent=QtCore.QModelIndex()):
        return not parent.isValid() and self._shown < len(self._order)

    def fetchMore(self, parent=QtCore.QModelIndex()):
        if parent.isValid():
            return
        n = min(self._page, len(self._order) - self._shown)
        if n <= 0:
            return
        self.beginInsertRows(QtCore.QModelIndex(), self._shown, self._shown + n - 1)
        self._shown += n
        self.endInsertRows()

    def fetch_all(self):
        if self._shown < len(self._order):
            self.beginInsertRows(QtCore.QModelIndex(), self._shown, len(self._order) - 1)
            self._shown = len(self._order)
            self.endInsertRows()

    # --- Qt ---
    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else self._shown

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.HEAD)

    def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if role == QtCore.Qt.ItemDataRole.DisplayRole and orientation == QtCore.Qt.Orientation.Horizontal:
            return self.HEAD[section]
        if role == QtCore.Qt.ItemDataRole.DisplayRole and orientation == QtCore.Qt.Orientation.Vertical:
            return str(section + 1)
        return None

    def data(self, index, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= self._shown:
            return None
        it = self.item_at(index.row())
        col = index.column()
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            rank, cat = category_of(it)
            if col == 0:
                return str(rank)
            if col == 1:
                return cat
            if col == 2:
                return str(it.get("tipo", ""))
            if col == 3:
                return str(it.get("canal") or "")
            if col == 4:
                return "" if it.get("t") is None else f"{float(it['t']):.4f}"
            if col == 5:
                m = it.get("magnitud_ms")
                return "" if m is None else f"{float(m):.0f}"
        if role == QtCore.Qt.ItemDataRole.ToolTipRole and col == 2:
            return str(it.get("tipo", ""))
        return None
