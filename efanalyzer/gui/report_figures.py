"""E101 (E3): figuras del informe integrado, dibujadas con QPainter (sin dependencias nuevas). Solo leen datos."""
from __future__ import annotations

import math

import numpy as np

from ..analysis.representative import minmax_envelope

INK, MUTED, GRID, TRACE, BAND, BAD = "#12303f", "#55666f", "#dfe6ea", "#0f6b78", "#bfe3e4", "#f6d9d5"
MARK = {"R": "#b3261e", "P_inicio": "#6a4fb3", "P_fin": "#6a4fb3", "QRS_inicio": "#a15c00", "QRS_fin": "#a15c00",
        "T_pico": "#1b6e3c", "T_fin": "#1b6e3c"}
LABEL = {"P_inicio": "P ini", "P_fin": "P fin", "QRS_inicio": "QRS ini", "QRS_fin": "QRS fin", "T_pico": "T pico",
         "T_fin": "T fin"}


def nice_ticks(a: float, b: float, n: int = 6) -> list[float]:
    if not (math.isfinite(a) and math.isfinite(b)) or b <= a:
        return [a] if math.isfinite(a) else []
    raw = (b - a) / max(n, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), 10 * mag)
    first = math.ceil(a / step)
    return [k * step for k in range(first, math.floor(b / step) + 1)]


def _fmt(v: float) -> str:
    return f"{v:.4g}" if v != 0 else "0"


class _Axes:
    def __init__(self, w, h, x0, x1, y0, y1, title, xlabel, ylabel, svg_path=None, xticks=None):
        from PySide6 import QtCore, QtGui
        self.QtCore, self.QtGui = QtCore, QtGui
        self.xticks = xticks  # [(posición, rótulo)] para ejes de categorías
        self.img = None
        if svg_path:
            from PySide6 import QtSvg
            self.device = QtSvg.QSvgGenerator()
            self.device.setFileName(svg_path)
            self.device.setSize(QtCore.QSize(w, h))
            self.device.setViewBox(QtCore.QRect(0, 0, w, h))
            self.device.setTitle("Figura de Señalidor")
            self.p = QtGui.QPainter(self.device)
            self.p.fillRect(QtCore.QRectF(0, 0, w, h), QtGui.QColor("#ffffff"))
        else:
            self.img = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32)
            self.img.fill(QtGui.QColor("#ffffff"))
            self.p = QtGui.QPainter(self.img)
        self.p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.l, self.r, self.t, self.b = 92, 22, 46, 58
        self.w, self.h = w - self.l - self.r, h - self.t - self.b
        if y1 <= y0:
            y0, y1 = y0 - 1.0, y1 + 1.0
        pad = (y1 - y0) * 0.06
        self.x0, self.x1, self.y0, self.y1 = x0, x1 if x1 > x0 else x0 + 1.0, y0 - pad, y1 + pad
        self._frame(title, xlabel, ylabel)

    def X(self, v):
        return self.l + (v - self.x0) / (self.x1 - self.x0) * self.w

    def Y(self, v):
        return self.t + (self.y1 - v) / (self.y1 - self.y0) * self.h

    def font(self, px, bold=False):
        f = self.QtGui.QFont("Segoe UI")
        f.setPixelSize(px)
        f.setBold(bold)
        self.p.setFont(f)

    def pen(self, color, width=1.0):
        self.p.setPen(self.QtGui.QPen(self.QtGui.QColor(color), width))

    def _frame(self, title, xlabel, ylabel):
        Q = self.QtCore
        self.font(19, True)
        self.pen(INK)
        self.p.drawText(Q.QRectF(self.l, 6, self.w, 32), Q.Qt.AlignmentFlag.AlignVCenter, title)
        self.font(14)
        for v in nice_ticks(self.y0, self.y1):
            y = self.Y(v)
            self.pen(GRID)
            self.p.drawLine(Q.QPointF(self.l, y), Q.QPointF(self.l + self.w, y))
            self.pen(MUTED)
            self.p.drawText(Q.QRectF(0, y - 11, self.l - 8, 22),
                            Q.Qt.AlignmentFlag.AlignRight | Q.Qt.AlignmentFlag.AlignVCenter, _fmt(v))
        for v, lab in (self.xticks or [(v, _fmt(v)) for v in nice_ticks(self.x0, self.x1, 10)]):
            x = self.X(v)
            self.pen(GRID)
            self.p.drawLine(Q.QPointF(x, self.t), Q.QPointF(x, self.t + self.h))
            self.pen(MUTED)
            self.p.drawText(Q.QRectF(x - 90, self.t + self.h + 4, 180, 22), Q.Qt.AlignmentFlag.AlignHCenter, lab)
        self.pen(INK)
        self.p.drawRect(Q.QRectF(self.l, self.t, self.w, self.h))
        self.p.drawText(Q.QRectF(self.l, self.t + self.h + 28, self.w, 24), Q.Qt.AlignmentFlag.AlignHCenter, xlabel)
        self.p.save()
        self.p.translate(16, self.t + self.h / 2)
        self.p.rotate(-90)
        self.p.drawText(Q.QRectF(-self.h / 2, -12, self.h, 24), Q.Qt.AlignmentFlag.AlignHCenter, ylabel)
        self.p.restore()

    def clip(self):
        self.p.setClipRect(self.QtCore.QRectF(self.l, self.t, self.w, self.h))

    def png(self) -> bytes:
        self.p.end()
        if self.img is None:  # figura vectorial: ya quedó en su archivo
            return b""
        Q = self.QtCore
        ba = Q.QByteArray()
        buf = Q.QBuffer(ba)
        buf.open(Q.QIODevice.OpenModeFlag.WriteOnly)
        self.img.save(buf, "PNG")
        buf.close()
        return bytes(ba)


def signal_figure(y, fs: float, t0: float, title: str, unit: str, start_s=None, end_s=None, bad=(), ticks=(),
                  width: int = 1500, height: int = 380, svg_path: str | None = None) -> bytes:
    """Señal con envolvente mínimo-máximo por columna: se ven todos los picos aunque el registro sea largo.
    bad: [(t_a, t_b)] tramos de mala calidad. ticks: [(t, tipo)] marcadores."""
    from PySide6 import QtCore, QtGui
    n = np.size(y)
    a = 0 if start_s is None else max(int((start_s - t0) * fs), 0)
    b = n if end_s is None else min(int(math.ceil((end_s - t0) * fs)), n)
    seg = np.asarray(y[a:b], dtype=np.float64)
    ta, tb = t0 + a / fs, t0 + b / fs
    fin = seg[np.isfinite(seg)]
    ax = _Axes(width, height, ta, tb, float(fin.min()) if fin.size else 0.0, float(fin.max()) if fin.size else 1.0,
               title, "Tiempo (s)", f"Amplitud ({unit})" if unit else "Amplitud", svg_path)
    ax.clip()
    for ba, bb in bad:
        if bb > ta and ba < tb:
            x0, x1 = ax.X(max(ba, ta)), ax.X(min(bb, tb))
            ax.p.fillRect(QtCore.QRectF(x0, ax.t, max(x1 - x0, 1.0), ax.h), QtGui.QColor(BAD))
    columns = int(ax.w)
    ax.pen(TRACE, 1.2)
    if seg.size <= columns * 2:
        tt = ta + np.arange(seg.size) / fs
        last = None
        for t, v in zip(tt, seg):
            pt = None if not np.isfinite(v) else QtCore.QPointF(ax.X(t), ax.Y(v))
            if pt is not None and last is not None:
                ax.p.drawLine(last, pt)
            last = pt
    elif seg.size:
        _, lo, hi = minmax_envelope(seg, columns)
        for i in range(columns):
            if np.isfinite(lo[i]):
                x = ax.l + i + 0.5
                ax.p.drawLine(QtCore.QPointF(x, ax.Y(lo[i])), QtCore.QPointF(x, ax.Y(hi[i]) - 0.01))
    for t, kind in ticks:
        if ta <= t <= tb:
            ax.pen(MARK.get(kind, MUTED), 1.0)
            x = ax.X(t)
            ax.p.drawLine(QtCore.QPointF(x, ax.t), QtCore.QPointF(x, ax.t + 9))
    return ax.png()


def tachogram_figure(d: dict, title: str, width: int = 1400, height: int = 460, svg_path: str | None = None) -> bytes:
    from PySide6 import QtCore, QtGui
    t, rr, nn = d["t_s"], d["rr_ms"], d["nn"]
    ax = _Axes(width, height, float(t.min()) if t.size else 0.0, float(t.max()) if t.size else 1.0,
               float(rr.min()) if rr.size else 0.0, float(rr.max()) if rr.size else 1.0, title, "Tiempo (s)",
               "Intervalo RR (ms)", svg_path)
    ax.clip()
    ax.pen(TRACE, 1.4)
    for a, b, ka, kb in zip(zip(t, rr), zip(t[1:], rr[1:]), nn, nn[1:]):
        if ka and kb:
            ax.p.drawLine(QtCore.QPointF(ax.X(a[0]), ax.Y(a[1])), QtCore.QPointF(ax.X(b[0]), ax.Y(b[1])))
    ax.pen(MARK["R"], 1.6)
    for x, y, k in zip(t, rr, nn):
        if not k:
            px, py = ax.X(x), ax.Y(y)
            ax.p.drawLine(QtCore.QPointF(px - 4, py - 4), QtCore.QPointF(px + 4, py + 4))
            ax.p.drawLine(QtCore.QPointF(px - 4, py + 4), QtCore.QPointF(px + 4, py - 4))
    return ax.png()


def poincare_figure(d: dict, title: str, size: int = 720, svg_path: str | None = None) -> bytes:
    from PySide6 import QtCore, QtGui
    x, y = d["x"], d["y"]
    lo = float(min(x.min(), y.min())) if x.size else 0.0
    hi = float(max(x.max(), y.max())) if x.size else 1.0
    ax = _Axes(size, size, lo - 0.02 * (hi - lo + 1), hi + 0.02 * (hi - lo + 1), lo, hi, title, "NN i (ms)",
               "NN i+1 (ms)", svg_path)
    ax.clip()
    ax.pen(GRID, 1.0)
    ax.p.drawLine(QtCore.QPointF(ax.X(ax.x0), ax.Y(ax.x0)), QtCore.QPointF(ax.X(ax.x1), ax.Y(ax.x1)))
    ax.p.setPen(QtCore.Qt.PenStyle.NoPen)
    ax.p.setBrush(QtGui.QColor(15, 107, 120, 120))
    for a, b in zip(x, y):
        ax.p.drawEllipse(QtCore.QPointF(ax.X(a), ax.Y(b)), 2.6, 2.6)
    return ax.png()


def groups_figure(groups: list[dict], title: str, ylabel: str, width: int = 1100, height: int = 560,
                  svg_path: str | None = None) -> bytes:
    """Un punto por sujeto, mediana (línea gruesa) y rango intercuartílico (caja). n bajo cada grupo."""
    from PySide6 import QtCore, QtGui
    vals = [v for g in groups for v in g["sujetos"].values()]
    ticks = [(i + 1, f"{g['grupo']} (n = {g['n_sujetos']})") for i, g in enumerate(groups)]
    ax = _Axes(width, height, 0.4, len(groups) + 0.6, min(vals) if vals else 0.0, max(vals) if vals else 1.0, title,
               "Grupo (n = sujetos)", ylabel, svg_path, xticks=ticks)
    ax.clip()
    for i, g in enumerate(groups, 1):
        ax.p.setPen(QtGui.QPen(QtGui.QColor(INK), 1.2))
        ax.p.setBrush(QtGui.QColor(BAND))
        ax.p.drawRect(QtCore.QRectF(ax.X(i - 0.22), ax.Y(g["q3"]), ax.X(i + 0.22) - ax.X(i - 0.22),
                                    ax.Y(g["q1"]) - ax.Y(g["q3"])))
        ax.pen(INK, 3.0)
        ax.p.drawLine(QtCore.QPointF(ax.X(i - 0.25), ax.Y(g["mediana"])), QtCore.QPointF(ax.X(i + 0.25), ax.Y(g["mediana"])))
        ax.p.setPen(QtCore.Qt.PenStyle.NoPen)
        ax.p.setBrush(QtGui.QColor(TRACE))
        sv = sorted(g["sujetos"].values())
        for k, v in enumerate(sv):
            off = (k - (len(sv) - 1) / 2) * min(0.3 / max(len(sv), 1), 0.06)  # desplazamiento fijo, reproducible
            ax.p.drawEllipse(QtCore.QPointF(ax.X(i + off), ax.Y(v)), 5.0, 5.0)
    return ax.png()


def template_figure(rep: dict, title: str, unit: str, width: int = 1000, height: int = 480,
                    svg_path: str | None = None) -> bytes:
    from PySide6 import QtCore, QtGui
    t, y = rep["t_ms"], rep["y"]
    lo, hi = rep.get("p25"), rep.get("p75")
    vals = np.concatenate([y] + ([lo, hi] if lo is not None else []))
    ax = _Axes(width, height, float(t[0]), float(t[-1]), float(vals.min()), float(vals.max()), title,
               "Tiempo respecto a la referencia (ms)", f"Amplitud ({unit})" if unit else "Amplitud", svg_path)
    ax.clip()
    if lo is not None:
        poly = QtGui.QPolygonF([QtCore.QPointF(ax.X(a), ax.Y(b)) for a, b in zip(t, hi)]
                               + [QtCore.QPointF(ax.X(a), ax.Y(b)) for a, b in zip(t[::-1], lo[::-1])])
        ax.p.setPen(QtCore.Qt.PenStyle.NoPen)
        ax.p.setBrush(QtGui.QColor(BAND))
        ax.p.drawPolygon(poly)
        ax.p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    ax.pen(TRACE, 2.2)
    ax.p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(ax.X(a), ax.Y(b)) for a, b in zip(t, y)]))
    ax.font(13)
    for k, (kind, f) in enumerate(sorted((rep.get("fiduciales") or {}).items(), key=lambda kv: kv[1]["ms"])):
        x = ax.X(f["ms"])
        ax.pen(MARK.get(kind, MUTED), 1.2)
        ax.p.drawLine(QtCore.QPointF(x, ax.t), QtCore.QPointF(x, ax.t + ax.h))
        ax.p.drawText(QtCore.QRectF(x + 3, ax.t + 3 + (k % 3) * 16, 80, 16), LABEL.get(kind, kind))
    return ax.png()
