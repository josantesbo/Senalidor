"""1.2.0: gráficas de grupos al estilo de Prism con QPainter: barras, puntos, cajas; barras de error, puntos
individuales y corchetes con los símbolos de significancia. El mismo dibujo sirve para la pantalla y para exportar
(PNG/TIFF a 300–600 ppp, SVG y PDF), así lo que se ve es lo que se guarda."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import stats as ST

# paleta por defecto: distinguible con daltonismo y en gris (Okabe-Ito sin amarillo), primero el control en gris
PALETTE = ["#9aa0a6", "#d55e00", "#0072b2", "#009e73", "#cc79a7", "#e69f00", "#56b4e9", "#000000"]

KINDS = {"barra": "Barras (media) con puntos", "puntos": "Puntos con media", "caja": "Caja y bigotes (mediana)",
         "barra_sola": "Barras sin puntos"}
ERRORS = {"eem": "Media ± EEM", "de": "Media ± DE", "ic95": "Media con IC 95 %", "ninguno": "Sin barras de error"}


@dataclass
class ChartStyle:
    kind: str = "barra"
    error: str = "eem"
    title: str = ""
    ylabel: str = ""
    xlabel: str = ""
    colors: list = field(default_factory=lambda: list(PALETTE))
    y_from_zero: bool = True
    star_style: str = "gp"
    symbol: str = "*"
    show_ns: bool = False
    which: str = "significativas"  # «todas», «significativas» o «ninguna»
    show_p: bool = False  # escribir el valor p en lugar del símbolo
    width: int = 520  # tamaño lógico (puntos) de la figura exportada
    height: int = 420
    font: str = "Arial"
    font_size: float = 13.0
    legend_note: bool = True  # leyenda de los símbolos al pie

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None):
        names = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in (d or {}).items() if k in names})


@dataclass
class Series:
    label: str
    values: np.ndarray
    color: str
    cluster: int = 0  # posición en el eje (agrupadas: una por nivel del factor de filas)


def _nice_ticks(lo, hi, n=5):
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = math.floor(lo / step) * step
    ticks = []
    v = start
    while True:
        ticks.append(round(v, 10))
        if v >= hi - step * 1e-9:
            break
        v += step
    return ticks, step


def _center_err(v: np.ndarray, error: str, kind: str):
    d = ST.describe(v)
    if kind == "caja":
        return d["mediana"], d["q1"], d["q3"]
    m = d["media"]
    if m is None:
        return None, None, None
    if error == "eem" and d["eem"] is not None:
        return m, m - d["eem"], m + d["eem"]
    if error == "de" and d["de"] is not None:
        return m, m - d["de"], m + d["de"]
    if error == "ic95" and d["ic95_inf"] is not None:
        return m, d["ic95_inf"], d["ic95_sup"]
    return m, m, m


def _jitter(values: np.ndarray, half_width: float, y_to_px) -> list[float]:
    """Desplazamiento horizontal de cada punto para que no se tapen (enjambre simple y determinista)."""
    order = np.argsort(values)
    placed: list[tuple[float, float]] = []
    out = [0.0] * len(values)
    r = 4.5
    for i in order:
        y = y_to_px(values[i])
        for k in range(0, 40):
            dx = ((k + 1) // 2) * r * 1.1 * (1 if k % 2 else -1) if k else 0.0
            if abs(dx) > half_width:
                dx = math.copysign(half_width, dx)
                break
            if all((dx - px) ** 2 + (y - py) ** 2 >= (2 * r) ** 2 * 0.9 for px, py in placed):
                break
        placed.append((dx, y))
        out[i] = dx
    return out


def draw(p: QtGui.QPainter, W: float, H: float, series: list[Series], comps: list[tuple[int, int, float | None]],
         st: ChartStyle, clusters: list[str] | None = None, legend: list[tuple[str, str]] | None = None):
    """Dibuja en un área lógica W×H. comps: [(índice serie a, índice serie b, p)]."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.fillRect(QtCore.QRectF(0, 0, W, H), QtGui.QColor("white"))
    fs = st.font_size

    def font(scale=1.0, bold=False):
        f = QtGui.QFont(st.font)
        f.setPixelSize(max(6, int(round(fs * scale))))
        f.setBold(bold)
        return f

    black = QtGui.QColor("black")
    series = [s for s in series if s.values.size]
    if not series:
        p.setFont(font())
        p.setPen(black)
        p.drawText(QtCore.QRectF(0, 0, W, H), QtCore.Qt.AlignmentFlag.AlignCenter, "Sin datos")
        p.restore()
        return
    # ---------------------------------------------------------------- comparaciones visibles
    shown = []
    for a, b, pv in comps:
        if pv is None or st.which == "ninguna":
            continue
        sig = pv < 0.05
        if st.which == "significativas" and not sig:
            continue
        txt = (("p " + ("< 0.0001" if pv < 0.0001 else f"= {pv:.4f}")) if st.show_p
               else ST.stars(pv, st.star_style, st.symbol or "*", show_ns=True))
        if txt == "ns" and not st.show_ns and st.which != "todas":
            continue
        shown.append((a, b, txt))
    # ---------------------------------------------------------------- escala Y
    tops, bots = [], []
    for s in series:
        c, lo, hi = _center_err(s.values, st.error, st.kind)
        if st.kind in ("barra_sola",):
            tops.append(hi)
            bots.append(lo)
        else:
            tops.append(max(hi, float(s.values.max())))
            bots.append(min(lo, float(s.values.min())))
    ymax, ymin = max(tops), min(bots)
    if st.y_from_zero and st.kind in ("barra", "barra_sola"):
        ymin = min(0.0, ymin)
        ymax = max(0.0, ymax)
    elif st.y_from_zero:
        ymin = min(0.0, ymin)
    span = (ymax - ymin) or abs(ymax) or 1.0
    # corchetes: los más cortos primero; cada uno se apila sobre lo que ya hay en su tramo (horizonte por serie)
    ordered = sorted(shown, key=lambda c: (abs(c[0] - c[1]), min(c[0], c[1])))
    depth = [0] * len(series)
    levels = []
    for a, b, txt in ordered:
        lo_i, hi_i = sorted((a, b))
        lvl = max(depth[lo_i:hi_i + 1])
        levels.append((lo_i, hi_i, txt, lvl))
        for k in range(lo_i, hi_i + 1):
            depth[k] = lvl + 1
    n_levels = max(depth) if levels else 0
    ticks, step = _nice_ticks(ymin, ymax + span * 0.02)
    y_lo, y_hi = ticks[0], ticks[-1]
    # ---------------------------------------------------------------- márgenes
    p.setFont(font())
    fm = QtGui.QFontMetricsF(font())
    tick_txt = [_fmt_tick(t, step) for t in ticks]
    left = 18 + max(fm.horizontalAdvance(t) for t in tick_txt) + 10 + (fs * 1.6 if st.ylabel else 0)
    title_h = fs * 1.9 if st.title else fs * 0.6
    bracket_h = n_levels * fs * 1.9
    legend_h = fs * 1.6 if legend else 0
    note_h = fs * 1.4 if (st.legend_note and shown) else 0
    labels = clusters or [s.label for s in series]
    n_slots = len(labels)
    plot_w_guess = W - left - 16
    slot_w = plot_w_guess / max(1, n_slots)
    rotate = any(fm.horizontalAdvance(t) > slot_w * 0.95 for t in labels)
    bottom = fs * 1.8 + (max(fm.horizontalAdvance(t) for t in labels) * 0.72 if rotate else 0) + \
        (fs * 1.5 if st.xlabel else 0) + legend_h + note_h
    plot = QtCore.QRectF(left, title_h + bracket_h + 6, W - left - 16, H - title_h - bracket_h - 6 - bottom)

    def ypx(v):
        return plot.bottom() - (v - y_lo) / (y_hi - y_lo) * plot.height()

    # ---------------------------------------------------------------- posiciones X
    by_cluster: dict[int, list[int]] = {}
    for i, s in enumerate(series):
        by_cluster.setdefault(s.cluster if clusters else i, []).append(i)
    xs, bar_w = {}, 0.0
    for slot, idx in by_cluster.items():
        cw = plot.width() / n_slots
        inner = cw * 0.8
        w = inner / len(idx)
        bar_w = w * (0.78 if len(idx) == 1 else 0.86)
        for k, i in enumerate(idx):
            xs[i] = plot.left() + cw * slot + cw * 0.1 + w * (k + 0.5)
    if len(series) == 1 or not clusters:
        bar_w = min(bar_w, plot.width() / n_slots * 0.6)
    # ---------------------------------------------------------------- ejes
    pen = QtGui.QPen(black, 1.6)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
    p.setPen(pen)
    p.drawLine(QtCore.QPointF(plot.left(), plot.top()), QtCore.QPointF(plot.left(), plot.bottom()))
    base_y = ypx(max(y_lo, min(0.0, y_hi))) if y_lo <= 0 <= y_hi else plot.bottom()
    p.drawLine(QtCore.QPointF(plot.left(), base_y), QtCore.QPointF(plot.right(), base_y))
    for t, txt in zip(ticks, tick_txt):
        y = ypx(t)
        p.drawLine(QtCore.QPointF(plot.left() - 6, y), QtCore.QPointF(plot.left(), y))
        p.drawText(QtCore.QRectF(0, y - fs, plot.left() - 10, 2 * fs),
                   QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter, txt)
    if st.ylabel:
        p.save()
        p.translate(fs * 0.9, plot.center().y())
        p.rotate(-90)
        p.setFont(font(1.05, True))
        p.drawText(QtCore.QRectF(-plot.height() / 2, -fs, plot.height(), 2 * fs),
                   QtCore.Qt.AlignmentFlag.AlignCenter, st.ylabel)
        p.restore()
    # etiquetas del eje X
    p.setFont(font())
    for slot, idx in by_cluster.items():
        cx = sum(xs[i] for i in idx) / len(idx)
        txt = labels[slot] if slot < len(labels) else ""
        if rotate:
            p.save()
            p.translate(cx, plot.bottom() + 8)
            p.rotate(-45)
            p.drawText(QtCore.QRectF(-fm.horizontalAdvance(txt) - 4, -fs * 0.2, fm.horizontalAdvance(txt) + 4,
                                     fs * 1.4), QtCore.Qt.AlignmentFlag.AlignRight, txt)
            p.restore()
        else:
            p.drawText(QtCore.QRectF(cx - plot.width() / n_slots / 2, plot.bottom() + 6, plot.width() / n_slots,
                                     fs * 1.5), QtCore.Qt.AlignmentFlag.AlignHCenter, txt)
    y_cursor = plot.bottom() + fs * 1.8 + (max(fm.horizontalAdvance(t) for t in labels) * 0.72 if rotate else 0)
    if st.xlabel:
        p.setFont(font(1.05, True))
        p.drawText(QtCore.QRectF(plot.left(), y_cursor, plot.width(), fs * 1.5),
                   QtCore.Qt.AlignmentFlag.AlignHCenter, st.xlabel)
        y_cursor += fs * 1.5
    # ---------------------------------------------------------------- series
    for i, s in enumerate(series):
        col = QtGui.QColor(s.color)
        x = xs[i]
        c, lo, hi = _center_err(s.values, st.error, st.kind)
        if st.kind in ("barra", "barra_sola"):
            fill = QtGui.QColor(col)
            fill.setAlpha(255 if st.kind == "barra_sola" else 110)
            p.setPen(QtGui.QPen(black, 1.4))
            p.setBrush(fill)
            y0 = ypx(max(y_lo, min(0.0, y_hi))) if y_lo <= 0 <= y_hi else plot.bottom()
            p.drawRect(QtCore.QRectF(x - bar_w / 2, min(ypx(c), y0), bar_w, abs(y0 - ypx(c))))
        elif st.kind == "caja":
            d = ST.describe(s.values)
            fill = QtGui.QColor(col)
            fill.setAlpha(120)
            p.setPen(QtGui.QPen(black, 1.4))
            p.setBrush(fill)
            p.drawRect(QtCore.QRectF(x - bar_w / 2, ypx(d["q3"]), bar_w, ypx(d["q1"]) - ypx(d["q3"])))
            p.drawLine(QtCore.QPointF(x - bar_w / 2, ypx(d["mediana"])), QtCore.QPointF(x + bar_w / 2, ypx(d["mediana"])))
            for a_, b_ in ((d["q3"], d["maximo"]), (d["q1"], d["minimo"])):
                p.drawLine(QtCore.QPointF(x, ypx(a_)), QtCore.QPointF(x, ypx(b_)))
                p.drawLine(QtCore.QPointF(x - bar_w / 5, ypx(b_)), QtCore.QPointF(x + bar_w / 5, ypx(b_)))
        if st.kind in ("barra", "puntos", "caja"):
            jit = _jitter(s.values, bar_w * 0.38, ypx)
            p.setPen(QtGui.QPen(black, 0.9))
            p.setBrush(col)
            for v, dx in zip(s.values, jit):
                p.drawEllipse(QtCore.QPointF(x + dx, ypx(v)), 4.2, 4.2)
        if st.kind != "caja" and st.error != "ninguno" and hi is not None and hi != lo:
            p.setPen(QtGui.QPen(black, 1.5))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            cap = bar_w * 0.22
            p.drawLine(QtCore.QPointF(x, ypx(lo)), QtCore.QPointF(x, ypx(hi)))
            for yy in (lo, hi) if st.kind != "barra_sola" else (hi,):
                p.drawLine(QtCore.QPointF(x - cap, ypx(yy)), QtCore.QPointF(x + cap, ypx(yy)))
        if st.kind == "puntos" and c is not None:
            p.setPen(QtGui.QPen(black, 2.0))
            p.drawLine(QtCore.QPointF(x - bar_w * 0.32, ypx(c)), QtCore.QPointF(x + bar_w * 0.32, ypx(c)))
    # ---------------------------------------------------------------- corchetes
    p.setFont(font(1.0, True))
    step_px = fs * 1.9
    sky = [ypx(tops[i]) - fs * 0.5 for i in range(len(series))]  # horizonte: lo más alto ocupado sobre cada serie
    for lo_i, hi_i, txt, _lvl in levels:
        y = min(sky[lo_i:hi_i + 1])
        x0, x1 = xs[lo_i], xs[hi_i]
        p.setPen(QtGui.QPen(black, 1.3))
        tick = fs * 0.4
        p.drawLine(QtCore.QPointF(x0, y + tick), QtCore.QPointF(x0, y))
        p.drawLine(QtCore.QPointF(x0, y), QtCore.QPointF(x1, y))
        p.drawLine(QtCore.QPointF(x1, y), QtCore.QPointF(x1, y + tick))
        p.drawText(QtCore.QRectF(x0 - 40, y - fs * 1.45, x1 - x0 + 80, fs * 1.4),
                   QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignBottom, txt)
        for k in range(lo_i, hi_i + 1):
            sky[k] = y - step_px
    # ---------------------------------------------------------------- título, leyenda y nota
    if st.title:
        p.setFont(font(1.2, True))
        p.setPen(black)
        p.drawText(QtCore.QRectF(0, 2, W, fs * 1.7), QtCore.Qt.AlignmentFlag.AlignHCenter, st.title)
    if legend:
        p.setFont(font(0.9))
        x = plot.left()
        for name, color in legend:
            p.setPen(QtGui.QPen(black, 1))
            p.setBrush(QtGui.QColor(color))
            p.drawRect(QtCore.QRectF(x, y_cursor + fs * 0.35, fs * 0.8, fs * 0.8))
            p.drawText(QtCore.QPointF(x + fs * 1.1, y_cursor + fs * 1.1), name)
            x += fs * 1.6 + QtGui.QFontMetricsF(font(0.9)).horizontalAdvance(name)
        y_cursor += legend_h
    if st.legend_note and shown and not st.show_p:
        p.setFont(font(0.75))
        p.setPen(QtGui.QColor("#333333"))
        p.drawText(QtCore.QRectF(4, y_cursor, W - 8, fs * 1.3), QtCore.Qt.AlignmentFlag.AlignLeft,
                   ST.stars_legend(st.star_style, st.symbol or "*"))
    p.restore()


def _fmt_tick(t, step):
    if step >= 1 and abs(t - round(t)) < 1e-9:
        return f"{int(round(t))}"
    dec = max(0, -int(math.floor(math.log10(step))) + (1 if step * 10 ** -math.floor(math.log10(step)) == 2.5 else 0))
    return f"{t:.{dec}f}"


class ChartWidget(QtWidgets.QWidget):
    """Vista previa: dibuja la figura con su proporción de exportación, escalada al espacio disponible."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 260)
        self.args = None

    def set_chart(self, series, comps, style, clusters=None, legend=None):
        self.args = (series, comps, style, clusters, legend)
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#f3f4f5"))
        if self.args is None:
            p.end()
            return
        st = self.args[2]
        s = min(self.width() / st.width, self.height() / st.height)
        p.translate((self.width() - st.width * s) / 2, (self.height() - st.height * s) / 2)
        p.scale(s, s)
        draw(p, st.width, st.height, *self.args[:2], st, *self.args[3:])
        p.end()


def export(path: str, series, comps, st: ChartStyle, clusters=None, legend=None, dpi: int = 300) -> str:
    """PNG/TIFF/JPG (a `dpi`, tamaño lógico en puntos = 1/72 in), SVG o PDF vectoriales."""
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "svg":
        from PySide6 import QtSvg
        gen = QtSvg.QSvgGenerator()
        gen.setFileName(path)
        gen.setSize(QtCore.QSize(st.width, st.height))
        gen.setViewBox(QtCore.QRect(0, 0, st.width, st.height))
        gen.setTitle(st.title or "Señalidor")
        p = QtGui.QPainter(gen)
        draw(p, st.width, st.height, series, comps, st, clusters, legend)
        p.end()
        return path
    if ext == "pdf":
        w = QtGui.QPdfWriter(path)
        w.setPageSize(QtGui.QPageSize(QtCore.QSizeF(st.width, st.height), QtGui.QPageSize.Unit.Point))
        w.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0))
        w.setResolution(72)
        w.setCreator("Señalidor")
        p = QtGui.QPainter(w)
        draw(p, st.width, st.height, series, comps, st, clusters, legend)
        p.end()
        return path
    scale = dpi / 72.0
    img = QtGui.QImage(int(st.width * scale), int(st.height * scale), QtGui.QImage.Format.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    dpm = int(round(dpi / 0.0254))
    img.setDotsPerMeterX(dpm)
    img.setDotsPerMeterY(dpm)
    p = QtGui.QPainter(img)
    p.scale(scale, scale)
    draw(p, st.width, st.height, series, comps, st, clusters, legend)
    p.end()
    img = img.convertToFormat(QtGui.QImage.Format.Format_RGB32)  # sin canal alfa: fondo blanco, archivo menor
    writer = QtGui.QImageWriter(path)
    if ext in ("tif", "tiff"):
        writer.setCompression(1)  # LZW, sin pérdida (a 300 ppp sin comprimir pasaba de 15 MB)
    if not writer.write(img):
        raise OSError(f"No se pudo guardar la imagen: {path} ({writer.errorString()})")
    return path
