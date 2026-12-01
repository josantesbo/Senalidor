"""Dibujo de las anotaciones de medición (analysis/overlay.py) sobre un PlotItem de pyqtgraph.

Además del color, cada tipo se distingue por estilo de línea, símbolo y etiqueta (no depender solo del color).
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore

from ..analysis import overlay as O

_LIGHT = {
    "basal": "#546e7a", "amplitud": "#6a1b9a", "duracion": "#2e7d32", "latencia": "#ef6c00",
    "pico_positivo": "#c62828", "pico_negativo": "#1565c0", "area_positiva": "#c62828",
    "area_negativa": "#1565c0", "pendiente_max": "#ad1457", "pendiente_min": "#00838f", "R": "#d81b60",
    "onda_P": "#ef6c00", "onda_QRS": "#00838f", "onda_T": "#5d4037", "int_PR_PQ": "#ef6c00",
    "int_QRS": "#00838f", "int_QT": "#5d4037", "int_Tp_Te": "#6a1b9a", "int_TQ": "#2e7d32",
}
_DARK = {
    "basal": "#b0bec5", "amplitud": "#ce93d8", "duracion": "#a5d6a7", "latencia": "#ffb74d",
    "pico_positivo": "#ef9a9a", "pico_negativo": "#90caf9", "area_positiva": "#ef9a9a",
    "area_negativa": "#90caf9", "pendiente_max": "#f48fb1", "pendiente_min": "#80deea", "R": "#f48fb1",
    "onda_P": "#ffb74d", "onda_QRS": "#80deea", "onda_T": "#d7ccc8", "int_PR_PQ": "#ffb74d",
    "int_QRS": "#80deea", "int_QT": "#d7ccc8", "int_Tp_Te": "#ce93d8", "int_TQ": "#a5d6a7",
}
_STYLE = {"continua": QtCore.Qt.PenStyle.SolidLine, "discontinua": QtCore.Qt.PenStyle.DashLine,
          "punteada": QtCore.Qt.PenStyle.DotLine}
OVERLAY_Z = 30


def color(key: str) -> str:
    from . import theme
    table = _DARK if theme.name() == "oscuro" else _LIGHT
    return table.get(key, "#888888")


def _qcolor(key: str, alpha: int = 255):
    c = pg.mkColor(color(key))
    c.setAlpha(alpha)
    return c


def _text(txt: str, col: str, anchor=(0, 1)):
    from . import theme
    fill = (15, 20, 26, 200) if theme.name() == "oscuro" else (255, 255, 255, 210)
    it = pg.TextItem(txt, color=col, anchor=anchor, fill=pg.mkBrush(*fill))
    it.setZValue(OVERLAY_Z + 2)
    return it


COMPACT_LABELS = {"amplitud", "fases", "duracion", "ecg_intervalos", "ecg_rr", "ecg_tq"}


def draw(plot: pg.PlotItem, prims: list[dict], visible: dict | None = None, labels=True) -> list:
    """Añade las primitivas visibles al gráfico y devuelve los elementos creados (para retirarlos).

    labels: True (todas las etiquetas), False (ninguna) o "compacto" (solo amplitud, fases, duración e
    intervalos: en la vista principal, para no tapar los marcadores)."""
    visible = O.DEFAULT_VISIBLE if visible is None else visible
    items = []
    full = labels is True

    def add(it):
        plot.addItem(it)
        items.append(it)

    for p in prims:
        if not visible.get(p["capa"], True):
            continue
        col = color(p["color"])
        tipo = p["tipo"]
        lab = full or (labels == "compacto" and p["capa"] in COMPACT_LABELS)
        if tipo == "segmento":
            pen = pg.mkPen(col, width=1.8 if p.get("flechas") else 1.2, style=_STYLE.get(p.get("estilo"), _STYLE["continua"]))
            c = pg.PlotDataItem(p["x"], p["y"], pen=pen)
            c.setZValue(OVERLAY_Z)
            add(c)
            if p.get("flechas"):
                (x0, x1), (y0, y1) = p["x"], p["y"]
                vertical = x0 == x1
                for (x, y), ang in (((x0, y0), (90 if y0 > y1 else -90) if vertical else 0),
                                    ((x1, y1), (90 if y1 > y0 else -90) if vertical else 180)):
                    a = pg.ArrowItem(pos=(x, y), angle=ang, headLen=9, tipAngle=35, tailLen=0,
                                     pen=pg.mkPen(col), brush=pg.mkBrush(col))
                    a.setZValue(OVERLAY_Z + 1)
                    add(a)
            if lab and p.get("etiqueta") and p.get("ancla"):
                if p.get("alinear") == "izquierda":
                    anchor = (0, 1.15)
                elif p.get("alinear") == "debajo":
                    anchor = (0.5, -0.1)  # bajo la línea (la llave de duración), lejos de las etiquetas de los picos
                elif p.get("alinear") == "derecha":
                    anchor = (-0.03, 0.5)  # a la derecha del final de la barra, centrada en su altura
                else:
                    anchor = (0, 0.5) if p["x"][0] == p["x"][1] else (0.5, 1.15)
                t = _text(p["etiqueta"], col, anchor=anchor)
                t.setPos(*p["ancla"])
                if p.get("detalle"):
                    t.setToolTip(p["detalle"])
                add(t)
        elif tipo == "punto":
            s = pg.ScatterPlotItem([p["x"]], [p["y"]], symbol=p.get("simbolo", "o"), size=11,
                                   pen=pg.mkPen(col, width=1.2), brush=pg.mkBrush(col))
            s.setZValue(OVERLAY_Z + 1)
            add(s)
        elif tipo == "area":
            x = np.asarray(p["x"])
            y = np.asarray(p["y"], dtype=float)
            base = float(p["y0"])
            clip = np.maximum(y, base) if p["signo"] == "+" else np.minimum(y, base)
            c1 = pg.PlotCurveItem(x, clip, pen=pg.mkPen(None))
            c0 = pg.PlotCurveItem(x, np.full(x.size, base), pen=pg.mkPen(None))
            f = pg.FillBetweenItem(c1, c0, brush=pg.mkBrush(_qcolor(p["color"], 70)))
            f.setZValue(OVERLAY_Z - 5)
            f.setToolTip(p.get("resumen") or p.get("etiqueta", ""))
            add(f)
            if full and p.get("resumen"):
                t = _text(p["resumen"], col, anchor=(0, 0))  # desde el inicio del área, bajo el ancla
                ax, ay = p.get("ancla") or (float(x[-1]), float(np.nanmax(y)))
                t.setPos(ax, ay)
                add(t)
        elif tipo == "banda_x":
            r = pg.LinearRegionItem(values=(p["x0"], p["x1"]), movable=False,
                                    brush=pg.mkBrush(_qcolor(p["color"], 35)), pen=pg.mkPen(None))
            r.setZValue(OVERLAY_Z - 10)
            r.setToolTip(p.get("etiqueta", ""))
            add(r)
            if labels and p.get("etiqueta") and p["capa"] == "ecg_ondas":
                t = _text(p["etiqueta"], col, anchor=(0.5, 0))
                vb = plot.getViewBox()
                y_top = vb.viewRange()[1][1]
                t.setPos((p["x0"] + p["x1"]) / 2, y_top)
                add(t)
    return items


def scale(prims: list[dict], f: float) -> list[dict]:
    """Primitivas con la escala vertical de la traza (unidades de presentación). Las etiquetas ya traen el
    valor convertido; aquí solo cambian las posiciones."""
    out = []
    for p in prims:
        q = dict(p)
        if q["tipo"] == "segmento":
            q["y"] = [v * f for v in q["y"]]
            if q.get("ancla"):
                q["ancla"] = (q["ancla"][0], q["ancla"][1] * f)
        elif q["tipo"] == "punto":
            q["y"] = q["y"] * f
        elif q["tipo"] == "area":
            q["y"] = np.asarray(q["y"]) * f
            q["y0"] = q["y0"] * f
            if q.get("ancla"):
                q["ancla"] = (q["ancla"][0], q["ancla"][1] * f)
        out.append(q)
    return out


def remove(plot: pg.PlotItem, items: list):
    for it in items:
        try:
            plot.removeItem(it)
        except Exception:  # noqa: BLE001 — el gráfico pudo haberse reconstruido
            pass
