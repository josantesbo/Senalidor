"""Visor interactivo de señales (pyqtgraph).

- Una fila por traza, eje temporal enlazado.
- Submuestreo por picos y recorte a la vista: apto para registros largos.
- Regiones (LinearRegionItem) y marcadores (InfiniteLine) arrastrables,
  sincronizados entre filas.
"""
from __future__ import annotations

import contextlib
import warnings
from dataclasses import dataclass, field

import numpy as np
import pyqtgraph as pg

from PySide6 import QtCore, QtWidgets

MARKER_COLORS = {
    "evento": "#6a1b9a",
    "pico_positivo": "#c62828",
    "pico_negativo": "#1565c0",
    "inicio_respuesta": "#2e7d32",
    "fin_respuesta": "#2e7d32",
    "R": "#d81b60",
    "P_inicio": "#ef6c00",
    "P_fin": "#ef6c00",
    "QRS_inicio": "#00838f",
    "QRS_fin": "#00838f",
    "T_pico": "#5d4037",
    "T_fin": "#5d4037",
    "nota": "#424242",
}
# E110: en un mismo latido los fiduciales están a pocos ms (rata, ratón); cada tipo se rotula a otra altura para
# que no se tapen. Fracción de la altura del panel, de abajo arriba.
LABEL_HEIGHT = {"R": 0.97, "P_inicio": 0.95, "P_fin": 0.90, "QRS_inicio": 0.90, "QRS_fin": 0.83, "T_pico": 0.76,
                "T_fin": 0.66}
# los inicios se rotulan a la izquierda de su línea y el resto a la derecha: QRSon y QRSoff, a 10 ms en rata, ya no
# se pisan
_LEFT_LABEL = frozenset(("P_inicio", "QRS_inicio"))
_RIGHT_LABEL = frozenset(("R", "P_fin", "QRS_fin", "T_pico", "T_fin"))


def _label_side(kind: str) -> dict:
    if kind in _LEFT_LABEL:
        return {"anchors": [(1, 0.5), (1, 0.5)]}
    if kind in _RIGHT_LABEL:
        return {"anchors": [(0, 0.5), (0, 0.5)]}
    return {}
MARKER_SHORT = {
    "evento": "Ev", "P_fin": "Poff", "pico_positivo": "P+", "pico_negativo": "P−", "inicio_respuesta": "Ini",
    "fin_respuesta": "Fin", "R": "R", "P_inicio": "Pon", "QRS_inicio": "QRSon", "QRS_fin": "QRSoff",
    "T_pico": "Tpk", "T_fin": "Tend", "nota": "•",
}
# en el tema oscuro, tonos más claros con el mismo matiz (los marcadores llevan además etiqueta y estilo de
# línea: discontinua = automático o asistido; continua = manual o corregido)
MARKER_COLORS_DARK = {
    "evento": "#ce93d8", "pico_positivo": "#ef9a9a", "pico_negativo": "#90caf9", "inicio_respuesta": "#a5d6a7",
    "fin_respuesta": "#a5d6a7", "R": "#f48fb1", "P_inicio": "#ffb74d", "P_fin": "#ffb74d", "QRS_inicio": "#80deea",
    "QRS_fin": "#80deea", "T_pico": "#d7ccc8", "T_fin": "#d7ccc8", "nota": "#cfd6de",
}


def marker_color(kind: str) -> str:
    from . import theme
    table = MARKER_COLORS_DARK if theme.name() == "oscuro" else MARKER_COLORS
    return table.get(kind, "#cfd6de" if theme.name() == "oscuro" else "#424242")


def marker_origin_text(origin: str, label: str = "") -> str:
    """Procedencia de un marcador en lenguaje llano, a partir de su origen y su etiqueta ya guardados."""
    label = label or ""
    if origin == "asistido" and label.startswith("plantilla: copiado"):
        return "copiado del latido promedio, sin ajuste a este latido (pendiente de revisión)"
    if origin == "asistido" and label.startswith("plantilla: ajustado"):
        return (f"ajustado a este latido desde el latido promedio ({label[len('plantilla: '):]}; "
                "pendiente de revisión)")
    return {
        "automatico": "automático (pendiente de revisión)",
        "asistido": "asistido (pendiente de revisión)",
        "corregido": "corregido manualmente",
        "manual": "colocado a mano",
        "importado": "importado de otra derivación",
    }.get(origin, origin)


def _label_fill():
    from . import theme
    return (15, 20, 26, 190) if theme.name() == "oscuro" else (255, 255, 255, 180)


TRACE_COLORS = ["#1f4e79", "#7b1fa2", "#00695c", "#ad1457", "#e65100", "#283593", "#4e342e", "#2e7d32"]


@dataclass
class Trace:
    key: str  # "orig:<id>" | "der:<id>"
    label: str
    unit: str
    t: np.ndarray
    y: np.ndarray
    ref_y: np.ndarray | None = None  # señal original de referencia (gris)
    channel_id: str = ""  # canal original asociado (para marcadores por canal)
    color: str = "#1f4e79"
    extras: list = field(default_factory=list)  # señales superpuestas: [(etiqueta, t, y, color)]
    scale: float = 1.0  # factor de presentación aplicado a y (unidades de presentación); 1 = unidad original

    def value_at(self, t: float):
        """(índice, valor) de la muestra más cercana a t en el eje de tiempo de esta traza (None si fuera)."""
        if self.t.size == 0:
            return None
        dt = (self.t[-1] - self.t[0]) / max(self.t.size - 1, 1)
        k = int(round((t - self.t[0]) / dt)) if dt > 0 else 0
        if 0 <= k < self.y.size:
            return k, float(self.y[k])
        return None


class _Region(pg.LinearRegionItem):
    rightClicked = QtCore.Signal(object)

    def mouseClickEvent(self, ev):
        if ev.button() == QtCore.Qt.MouseButton.RightButton:
            ev.accept()
            self.rightClicked.emit(ev.screenPos())
        else:
            super().mouseClickEvent(ev)


class _Line(pg.InfiniteLine):
    rightClicked = QtCore.Signal(object)

    def mouseClickEvent(self, ev):
        if ev.button() == QtCore.Qt.MouseButton.RightButton:
            ev.accept()
            self.rightClicked.emit(ev.screenPos())
        else:
            super().mouseClickEvent(ev)


class SignalView(QtWidgets.QWidget):
    regionChanged = QtCore.Signal(str, float, float)
    markerMoved = QtCore.Signal(str, float)
    plotClicked = QtCore.Signal(float, object)  # tiempo, clave de traza
    regionContext = QtCore.Signal(str, object)
    markerContext = QtCore.Signal(str, object)
    cursorText = QtCore.Signal(str)
    xRangeChanged = QtCore.Signal()
    cursorsMoved = QtCore.Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.glw = pg.GraphicsLayoutWidget()
        from . import theme
        self.glw.setBackground(theme.current()["plot_bg"])
        # con muchos canales cada panel conserva una altura mínima y la vista se desplaza en vertical
        self.min_row_height = 90
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.glw)
        # vista general: el registro entero, los eventos coloreados por estado y la ventana actual (arrastrable)
        self.overview_enabled = True
        self.overview = pg.PlotWidget()
        self.overview.setFixedHeight(64)
        self.overview.setBackground(theme.current()["plot_bg"])
        self.overview.hideAxis("left")
        self.overview.getAxis("bottom").enableAutoSIPrefix(False)
        self.overview.setMouseEnabled(x=False, y=False)
        self.overview.setMenuEnabled(False)
        self.overview.hideButtons()
        self.overview.setToolTip("Vista general: arrastre el recuadro o haga clic para ir a otra parte del registro. "
                                 "Marcas: eventos y latidos, coloreados por su estado de revisión.")
        self._ov_curve = self.overview.plot([], [], pen=pg.mkPen(theme.current()["reference"], width=1))
        self._ov_ticks = pg.ScatterPlotItem(size=9, symbol="t", pen=None)
        self.overview.addItem(self._ov_ticks)
        self._ov_region = pg.LinearRegionItem(values=(0, 1), movable=True, brush=pg.mkBrush(21, 101, 192, 50))
        self._ov_region.setZValue(10)
        self.overview.addItem(self._ov_region)
        self._ov_region.sigRegionChangeFinished.connect(self._ov_region_moved)
        self.overview.scene().sigMouseClicked.connect(self._ov_clicked)
        self._ov_sync = False
        self._ov_top = 1.0
        self._ov_ticks_data: list = []
        self.overview.setVisible(False)
        lay.addWidget(self.overview)
        lay.addWidget(self.scroll)
        self.plots: list[pg.PlotItem] = []
        self.traces: list[Trace] = []
        self.curves = []
        self._regions: dict[str, list[_Region]] = {}
        self._region_kind: dict[str, str] = {}
        self._markers: dict[str, list[_Line]] = {}
        self._marker_info: dict[str, tuple] = {}
        self._marker_time: dict[str, float] = {}
        self._syncing = False
        self._cursor_pos: tuple | None = None
        self._cursors: list = []  # [(plot, línea, 0|1)]
        self.show_reference = True
        self._overlay = None  # (clave de traza, primitivas, etiquetas)
        self._overlay_items: list = []
        self._overlay_plot = None
        self.overlay_visible: dict = {}
        self._proxy = pg.SignalProxy(self.glw.scene().sigMouseMoved, rateLimit=30, slot=self._on_mouse_moved)
        self.glw.scene().sigMouseClicked.connect(self._on_click)

    # ------------------------------------------------------------ trazas
    def set_traces(self, traces: list[Trace], keep_range: bool = True):
        old_range = self.plots[0].getViewBox().viewRange()[0] if (keep_range and self.plots) else None
        # sin gráficas (proyecto vacío) una región no tiene elementos dibujados: no hay nada que conservar
        regions = {rid: (items[0].getRegion(), self._region_kind[rid]) for rid, items in self._regions.items() if items}
        markers = {mid: (self._marker_time[mid], self._marker_info[mid]) for mid in self._markers}
        self.glw.clear()
        self.plots, self.curves, self.traces = [], [], list(traces)
        self._regions.clear()
        self._markers.clear()
        self._cursors = []  # glw.clear() ya retiró las líneas; se recrean al final
        for i, tr in enumerate(traces):
            p = self.glw.addPlot(row=i, col=0)
            from . import theme
            th = theme.current()
            self.glw.setBackground(th["plot_bg"])
            p.showGrid(x=True, y=True, alpha=th["grid_alpha"])
            for ax in ("left", "bottom"):
                # E110: línea del eje discreta; el texto en gris medio
                p.getAxis(ax).setPen(pg.mkPen(th.get("border_strong", th["plot_fg"])))
                p.getAxis(ax).setTextPen(pg.mkPen(th["plot_fg"]))
            p.setTitle(f"<b>{tr.label}</b>", size="8pt", color=th["plot_fg"], justify="left")
            p.titleLabel.setMaximumHeight(16)
            p.layout.setRowFixedHeight(0, 16)
            p.setLabel("left", tr.unit or "", **{"color": th["plot_fg"], "font-size": "8pt"})
            p.getAxis("left").setWidth(72)
            p.getAxis("left").enableAutoSIPrefix(False)
            p.setMenuEnabled(True)
            p.setDownsampling(auto=True, mode="peak")
            p.setClipToView(True)
            vb = p.getViewBox()
            vb.setMouseEnabled(x=True, y=True)
            if tr.ref_y is not None and self.show_reference:
                ref = p.plot(tr.t, tr.ref_y, pen=pg.mkPen(th["reference"], width=1), connect="finite", name="original")
                ref.setZValue(-1)
            c = p.plot(tr.t, tr.y, pen=pg.mkPen(tr.color, width=1), connect="finite", name=tr.label)
            self.curves.append(c)
            if tr.extras:
                leg = p.addLegend(offset=(-10, 4), labelTextColor=th["plot_fg"])
                leg.addItem(c, tr.label.split(" (")[0])
                for lab, tx, yx, col in tr.extras:
                    cx = p.plot(tx, yx, pen=pg.mkPen(col, width=1, style=QtCore.Qt.PenStyle.DashLine),
                                connect="finite")
                    leg.addItem(cx, lab.split(" (")[0])
                p.setTitle(tr.label + "  + " + ", ".join(e[0].split(" (")[0] for e in tr.extras), size="8pt",
                           color=th["plot_fg"], justify="left")
            if i > 0:
                p.setXLink(self.plots[0])
            if i < len(traces) - 1:
                p.getAxis("bottom").setStyle(showValues=False)
            else:
                # sin prefijo SI automático: con tiempos absolutos grandes (p. ej. 1310 s) mostraba «ks»
                p.setLabel("bottom", "Tiempo (s)")
                p.getAxis("bottom").enableAutoSIPrefix(False)
            self.plots.append(p)
        self.glw.setMinimumHeight(len(traces) * self.min_row_height if len(traces) > 1 else 0)
        self._update_overview_curve()
        if self.plots:
            self.plots[0].sigXRangeChanged.connect(lambda *a: self.xRangeChanged.emit())
            self.plots[0].sigXRangeChanged.connect(lambda *a: self._ov_follow())
            if old_range is not None:
                self.plots[0].setXRange(*old_range, padding=0)
            else:
                self.view_all()
        for rid, ((a, b), kind) in regions.items():
            self.add_region(rid, a, b, kind)
        if self._cursor_pos is not None:
            self._make_cursors(*self._cursor_pos)
        for mid, (t, info) in markers.items():
            self.add_marker(mid, t, *info)
        self._overlay_items, self._overlay_plot = [], None  # glw.clear() ya los retiró
        self._draw_overlay()

    def view_all(self):
        for p in self.plots:
            p.enableAutoRange(axis="y", enable=True)
        if self.traces and self.traces[0].t.size:
            t = self.traces[0].t
            self.plots[0].setXRange(float(t[0]), float(t[-1]), padding=0.01)

    def auto_y(self):
        for p in self.plots:
            p.enableAutoRange(axis="y", enable=True)

    def zoom_x(self, factor: float):
        if not self.plots:
            return
        a, b = self.plots[0].getViewBox().viewRange()[0]
        c, h = (a + b) / 2, (b - a) / 2 * factor
        self.plots[0].setXRange(c - h, c + h, padding=0)

    def pan_x(self, frac: float):
        if not self.plots:
            return
        a, b = self.plots[0].getViewBox().viewRange()[0]
        d = (b - a) * frac
        self.plots[0].setXRange(a + d, b + d, padding=0)

    def set_x_range(self, a: float, b: float):
        if self.plots:
            self.plots[0].setXRange(a, b, padding=0)

    def x_range(self) -> tuple[float, float]:
        if not self.plots:
            return 0.0, 1.0
        a, b = self.plots[0].getViewBox().viewRange()[0]
        return float(a), float(b)

    def set_rect_zoom(self, on: bool):
        mode = pg.ViewBox.RectMode if on else pg.ViewBox.PanMode
        for p in self.plots:
            p.getViewBox().setMouseMode(mode)

    # ------------------------------------------------------------ regiones
    def add_region(self, rid: str, a: float, b: float, kind: str = "analisis"):
        self.remove_region(rid)
        brush = (46, 125, 50, 45) if kind == "basal" else (21, 101, 192, 40)
        items = []
        for p in self.plots:
            r = _Region(values=(a, b), brush=pg.mkBrush(*brush), movable=True)
            r.setZValue(-10)
            r.sigRegionChanged.connect(lambda it, rid=rid: self._sync_region(rid, it))
            r.sigRegionChangeFinished.connect(lambda it, rid=rid: self.regionChanged.emit(rid, *it.getRegion()))
            r.rightClicked.connect(lambda pos, rid=rid: self.regionContext.emit(rid, pos))
            r.setToolTip("Región basal" if kind == "basal" else "Región de análisis (clic derecho: opciones)")
            p.addItem(r)
            items.append(r)
        if not items:
            return  # sin gráficas: la región se dibujará cuando haya un registro en pantalla
        self._regions[rid] = items
        self._region_kind[rid] = kind

    def _sync_region(self, rid, src):
        if self._syncing:
            return
        self._syncing = True
        try:
            reg = src.getRegion()
            for it in self._regions.get(rid, []):
                if it is not src:
                    it.setRegion(reg)
        finally:
            self._syncing = False

    def remove_region(self, rid: str):
        for it, p in zip(self._regions.pop(rid, []), self.plots):
            p.removeItem(it)
        self._region_kind.pop(rid, None)

    def clear_regions(self):
        for rid in list(self._regions):
            self.remove_region(rid)

    # ------------------------------------------------------------ cursores A/B
    def set_cursors(self, on: bool):
        for p, ln, _ in self._cursors:
            p.removeItem(ln)
        self._cursors = []
        if not on:
            self._cursor_pos = None
            return
        a, b = self.x_range()
        w = b - a
        self._make_cursors(a + w / 3, a + 2 * w / 3)

    def _make_cursors(self, ta, tb):
        self._cursor_pos = (ta, tb)
        for p in self.plots:
            for k, (t, name, color) in enumerate(((ta, "A", "#ef6c00"), (tb, "B", "#00897b"))):
                ln = pg.InfiniteLine(pos=t, angle=90, movable=True,
                                     pen=pg.mkPen(color, width=1.5, style=QtCore.Qt.PenStyle.DotLine),
                                     hoverPen=pg.mkPen(color, width=3), label=name,
                                     labelOpts={"position": 0.05, "color": color, "movable": False})
                ln.setZValue(20)
                ln.sigPositionChanged.connect(lambda it, k=k: self._cursor_moved(k, it))
                p.addItem(ln)
                self._cursors.append((p, ln, k))
        self.cursorsMoved.emit(ta, tb)

    def _cursor_moved(self, k, src):
        if self._syncing:
            return
        self._syncing = True
        try:
            v = float(src.value())
            for _, ln, kk in self._cursors:
                if kk == k and ln is not src:
                    ln.setValue(v)
            a, b = self._cursor_pos
            self._cursor_pos = (v, b) if k == 0 else (a, v)
        finally:
            self._syncing = False
        self.cursorsMoved.emit(*self._cursor_pos)

    def cursor_positions(self):
        return self._cursor_pos

    # ------------------------------------------------------------ marcadores
    def add_marker(self, mid: str, t: float, kind: str, channel_id: str | None, label: str = "",
                   origin: str = "manual", show_label: bool = True):
        self.remove_marker(mid)
        # M03: en la gráfica, los fiduciales llevan su nombre corto; la nota de procedencia («plantilla: ajustado
        # +x ms, r = …») va en el tooltip. Antes se dibujaba entera y las etiquetas se solapaban hasta ser ilegibles.
        # Eventos (condición) y notas conservan su texto.
        if not show_label:
            text = None
        elif kind in ("evento", "nota"):
            text = label or MARKER_SHORT.get(kind, kind)
        else:
            text = MARKER_SHORT.get(kind, kind)
        color = marker_color(kind)
        style = QtCore.Qt.PenStyle.DashLine if origin in ("automatico", "asistido") else QtCore.Qt.PenStyle.SolidLine
        pen = pg.mkPen(color, width=1.2, style=style)
        hover = pg.mkPen(color, width=3)
        items = []
        for p, tr in zip(self.plots, self.traces):
            if channel_id and tr.channel_id and tr.channel_id != channel_id:
                continue
            ln = _Line(pos=t, angle=90, movable=True, pen=pen, hoverPen=hover, label=text,
                       labelOpts={"position": LABEL_HEIGHT.get(kind, 0.92), "color": color, "movable": False,
                                  "fill": _label_fill(), **_label_side(kind)})
            ln.sigPositionChanged.connect(lambda it, mid=mid: self._sync_marker(mid, it))
            ln.sigPositionChangeFinished.connect(lambda it, mid=mid: self.markerMoved.emit(mid, float(it.value())))
            ln.rightClicked.connect(lambda pos, mid=mid: self.markerContext.emit(mid, pos))
            ln.setToolTip(f"{kind}: {marker_origin_text(origin, label)}\nArrastre para corregir; clic derecho: opciones")
            p.addItem(ln)
            items.append((p, ln))
        self._markers[mid] = items
        self._marker_info[mid] = (kind, channel_id, label, origin, show_label)
        self._marker_time[mid] = float(t)

    def sync_markers(self, desired: dict):
        """Actualiza incrementalmente: desired = {id: (t, kind, canal, etiqueta, origen, mostrar_etiqueta)}."""
        for mid in [m for m in self._markers if m not in desired]:
            self.remove_marker(mid)
        for mid, (t, *info) in desired.items():
            if mid in self._markers and self._marker_info.get(mid) == tuple(info):
                if abs(self._marker_time.get(mid, t) - t) > 0:
                    self._syncing = True
                    try:
                        for _, ln in self._markers[mid]:
                            ln.setValue(t)
                    finally:
                        self._syncing = False
                    self._marker_time[mid] = float(t)
                continue
            self.add_marker(mid, t, *info)

    def _sync_marker(self, mid, src):
        if self._syncing:
            return
        self._syncing = True
        try:
            v = src.value()
            for _, it in self._markers.get(mid, []):
                if it is not src:
                    it.setValue(v)
        finally:
            self._syncing = False

    def remove_marker(self, mid: str):
        for p, it in self._markers.pop(mid, []):
            p.removeItem(it)
        self._marker_info.pop(mid, None)
        self._marker_time.pop(mid, None)

    def clear_markers(self):
        for mid in list(self._markers):
            self.remove_marker(mid)

    # ------------------------------------------------------------ vista general
    def _update_overview_curve(self):
        """Envolvente (mínimo y máximo por tramo) de la primera traza, a lo sumo 4000 puntos."""
        if not self.traces or self.traces[0].t.size < 2:
            self.overview.setVisible(False)
            return
        from . import theme
        self.overview.setBackground(theme.current()["plot_bg"])
        self._ov_curve.setPen(pg.mkPen(theme.current()["reference"], width=1))
        tr = self.traces[0]
        n = tr.y.size
        nb = min(2000, n)
        size = n // nb
        y = np.asarray(tr.y[:nb * size], dtype=float).reshape(nb, size)
        t = tr.t[:nb * size].reshape(nb, size)[:, 0]
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            lo, hi = np.nanmin(y, axis=1), np.nanmax(y, axis=1)
        xs = np.repeat(t, 2)
        ys = np.column_stack([lo, hi]).reshape(-1)
        self._ov_curve.setData(xs, ys, connect="finite")
        self.overview.setXRange(float(tr.t[0]), float(tr.t[-1]), padding=0.005)
        finite = ys[np.isfinite(ys)]
        if finite.size:
            a, b = float(finite.min()), float(finite.max())
            h = b - a if b > a else 1.0
            self._ov_top = b + 0.15 * h
            self.overview.setYRange(a, self._ov_top + 0.1 * h, padding=0)
        self.overview.setVisible(self.overview_enabled)
        self._ov_follow()
        self.set_overview_ticks(self._ov_ticks_data)

    def set_overview_ticks(self, ticks: list):
        """ticks = [(t, color)]: un triángulo por evento o latido en la vista general."""
        self._ov_ticks_data = list(ticks)
        if not ticks:
            self._ov_ticks.setData([], [])
            return
        self._ov_ticks.setData([t for t, _ in ticks], [self._ov_top] * len(ticks),
                               brush=[pg.mkBrush(c) for _, c in ticks])

    def _ov_follow(self):
        if not self.plots or self._ov_sync:
            return
        self._ov_sync = True
        try:
            self._ov_region.setRegion(self.x_range())
        finally:
            self._ov_sync = False

    def _ov_region_moved(self, *a):
        if self._ov_sync:
            return
        a, b = self._ov_region.getRegion()
        self._ov_sync = True
        try:
            self.set_x_range(a, b)
        finally:
            self._ov_sync = False

    def _ov_clicked(self, ev):
        if ev.button() != QtCore.Qt.MouseButton.LeftButton or not self.plots:
            return
        vb = self.overview.getPlotItem().getViewBox()
        if not vb.sceneBoundingRect().contains(ev.scenePos()):
            return
        self.center_on(float(vb.mapSceneToView(ev.scenePos()).x()))

    def center_on(self, x: float):
        """Centra la vista en x sin cambiar su anchura (clic en la vista general fuera del recuadro)."""
        a, b = self.x_range()
        if a <= x <= b:
            return
        h = (b - a) / 2
        self.set_x_range(x - h, x + h)

    # ------------------------------------------------------------ anotaciones de medición
    def set_overlay(self, trace_key: str | None, prims: list | None, labels: bool = True):
        """Dibuja las anotaciones de una medición sobre la traza indicada (None: las retira)."""
        self._overlay = (trace_key, prims, labels) if trace_key and prims else None
        self._draw_overlay()

    def set_overlay_visibility(self, visible: dict):
        self.overlay_visible = dict(visible)
        self._draw_overlay()

    def overlay_trace_index(self) -> int | None:
        if not self._overlay:
            return None
        return next((i for i, tr in enumerate(self.traces) if tr.key == self._overlay[0]), None)

    def _draw_overlay(self):
        from . import measure_overlay as MO
        if self._overlay_plot is not None:
            MO.remove(self._overlay_plot, self._overlay_items)
        self._overlay_items, self._overlay_plot = [], None
        i = self.overlay_trace_index()
        if i is None:
            return
        _, prims, labels = self._overlay
        if self.traces[i].scale != 1.0:
            prims = MO.scale(prims, self.traces[i].scale)
        self._overlay_plot = self.plots[i]
        self._overlay_items = MO.draw(self.plots[i], prims, self.overlay_visible or None, labels)

    # ------------------------------------------------------------ ratón
    def _plot_at(self, scene_pos):
        for i, p in enumerate(self.plots):
            if p.sceneBoundingRect().contains(scene_pos) and p.getViewBox().sceneBoundingRect().contains(scene_pos):
                return i, p
        return None, None

    def _on_mouse_moved(self, evt):
        pos = evt[0]
        i, p = self._plot_at(pos)
        if p is None:
            return
        pt = p.getViewBox().mapSceneToView(pos)
        tr = self.traces[i]
        t = pt.x()
        kv = tr.value_at(t)
        if kv is not None:
            k, v = kv
            self.cursorText.emit(f"t = {tr.t[k]:.6f} s   |   {tr.label}: {v:.6g} {tr.unit}   (muestra {k})")
            return
        self.cursorText.emit(f"t = {t:.6f} s")

    def _on_click(self, ev):
        if ev.button() != QtCore.Qt.MouseButton.LeftButton or ev.double():
            return
        i, p = self._plot_at(ev.scenePos())
        if p is None:
            return
        t = float(p.getViewBox().mapSceneToView(ev.scenePos()).x())
        self.plotClicked.emit(t, self.traces[i].key)

    # L01: en las figuras exportadas cada marcador lleva su tipo (no la nota de procedencia) y las etiquetas se
    # escalonan en vertical por tipo para que no se superpongan. La línea, su tiempo y su color no cambian.
    FIGURE_LABEL_POS = {"R": 0.97, "QRS_inicio": 0.90, "QRS_fin": 0.83, "P_inicio": 0.76, "P_fin": 0.69,
                        "T_pico": 0.62, "T_fin": 0.55}

    @contextlib.contextmanager
    def _figure_labels(self):
        saved = []
        for mid, items in self._markers.items():
            kind = self._marker_info.get(mid, ("",))[0]
            for _p, ln in items:
                lab = getattr(ln, "label", None)
                if lab is None:
                    continue
                saved.append((lab, lab.format, lab.orthoPos))
                lab.setFormat(MARKER_SHORT.get(kind, kind))
                lab.setPosition(self.FIGURE_LABEL_POS.get(kind, 0.92))
        try:
            yield
        finally:
            for lab, fmt, pos in saved:
                lab.setFormat(fmt)
                lab.setPosition(pos)

    def export_png(self, path: str, width_px: int = 1600, dpi: float | None = None):
        """PNG de la vista actual. width_px fija el ancho en píxeles: la escena se vuelve a dibujar a ese ancho (no
        se amplía un mapa de bits). dpi (L01) solo escribe la resolución en el archivo (pHYs) para que un procesador
        de textos lo inserte a su tamaño físico. Tiempos y amplitudes no cambian."""
        from pyqtgraph.exporters import ImageExporter
        from PySide6 import QtGui
        ex = ImageExporter(self.glw.scene())
        ex.parameters()["width"] = int(width_px)
        with self._figure_labels():
            ex.export(path)
        if dpi:
            img = QtGui.QImage(path)
            dpm = int(round(float(dpi) / 0.0254))
            img.setDotsPerMeterX(dpm)
            img.setDotsPerMeterY(dpm)
            img.save(path, "PNG")

    def export_svg(self, path: str):
        """SVG vectorial de la vista actual (L01).

        Antes se usaba pyqtgraph.exporters.SVGExporter, que con pyqtgraph 0.14 y PySide6 6.12 fallaba siempre
        («not enough values to unpack» al reinterpretar los trazados de Qt; también en C01). Ahora la escena se dibuja
        con QSvgGenerator: Qt escribe trazados y texto como elementos SVG, sin insertar un mapa de bits. Lo que se ve
        en pantalla (señales, ejes, unidades y marcadores) se exporta sin cambiar tiempos ni amplitudes."""
        from PySide6 import QtCore
        from PySide6.QtSvg import QSvgGenerator
        src, w, h = self._vector_source()
        gen = QSvgGenerator()
        gen.setFileName(path)
        gen.setSize(QtCore.QSize(w, h))
        gen.setViewBox(QtCore.QRect(0, 0, w, h))
        gen.setResolution(int(round(self.glw.logicalDpiX())))  # misma escala que la pantalla (125 % → 120 ppp)
        gen.setTitle("Señalidor: figura")
        gen.setDescription("Figura vectorial exportada desde Señalidor")
        self._render_vector(gen, src, w, h)

    def export_pdf(self, path: str):
        """M03: PDF vectorial de la vista actual, con el mismo dibujo que el SVG (trazados y texto, sin mapas de
        bits). Página del tamaño de la figura a la escala de la pantalla."""
        from PySide6 import QtCore, QtGui
        src, w, h = self._vector_source()
        dpi = max(int(round(self.glw.logicalDpiX())), 72)
        writer = QtGui.QPdfWriter(path)
        writer.setResolution(dpi)
        writer.setTitle("Señalidor: figura")
        writer.setCreator("Señalidor")
        size_mm = QtCore.QSizeF(w / dpi * 25.4, h / dpi * 25.4)
        writer.setPageSize(QtGui.QPageSize(size_mm, QtGui.QPageSize.Unit.Millimeter, "figura"))
        writer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Unit.Millimeter)
        self._render_vector(writer, src, w, h)
        return path

    def _vector_source(self):
        from PySide6 import QtCore
        scene = self.glw.scene()
        src = QtCore.QRectF(self.glw.viewport().rect()) if self.glw.viewport() is not None else scene.sceneRect()
        if src.isEmpty():
            src = scene.itemsBoundingRect()
        return src, max(int(src.width()), 1), max(int(src.height()), 1)

    def _render_vector(self, device, src, w, h):
        from PySide6 import QtCore, QtGui
        scene = self.glw.scene()
        # el SVG no respeta el recorte de cada gráfica: los marcadores fuera del intervalo visible se dibujarían
        # fuera de los ejes. Se ocultan solo durante la exportación y se restauran después.
        a_, b_ = self.x_range()
        hidden = [it for it in scene.items() if isinstance(it, pg.InfiniteLine) and it.isVisible()
                  and abs(it.angle % 180 - 90) < 1e-6 and not (a_ <= it.value() <= b_)]
        for it in hidden:
            it.setVisible(False)
        labels = self._figure_labels()
        labels.__enter__()
        painter = QtGui.QPainter(device)
        # modo exportación de pyqtgraph (como sus propios exportadores): los símbolos de dispersión se dibujan como
        # trazados y no desde su caché de mapas de bits, que acabaría como <image> dentro del SVG
        exp_items = [it for it in scene.items() if hasattr(it, "setExportMode")]
        opts = {"antialias": True, "background": self.glw.backgroundBrush().color(), "painter": painter}
        try:
            for it in exp_items:
                it.setExportMode(True, opts)
            painter.fillRect(QtCore.QRectF(0, 0, w, h), self.glw.backgroundBrush())
            scene.render(painter, QtCore.QRectF(0, 0, w, h), self.glw.mapToScene(src.toRect()).boundingRect())
        finally:
            for it in exp_items:
                it.setExportMode(False)
            painter.end()
            for it in hidden:
                it.setVisible(True)
            labels.__exit__(None, None, None)
