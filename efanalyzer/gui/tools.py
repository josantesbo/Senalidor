"""Herramientas de inspección: espectro de potencia."""
from __future__ import annotations

import os

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..dsp.transforms import power_spectrum
from ..io.export import write_csv



def _themed_plot():
    """PlotWidget con los colores del tema actual."""
    import pyqtgraph as pg
    from . import theme
    th = theme.current()
    w = pg.PlotWidget(background=th["plot_bg"])
    for ax in ("left", "bottom"):
        w.getAxis(ax).setPen(pg.mkPen(th["plot_fg"]))
        w.getAxis(ax).setTextPen(pg.mkPen(th["plot_fg"]))
    return w

class SpectrumDialog(QtWidgets.QDialog):
    """Densidad espectral de potencia (Welch) del intervalo visible, una región o el registro completo."""

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Espectro de potencia (Welch)")
        self.resize(900, 600)
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QHBoxLayout()
        self.sig = QtWidgets.QComboBox()
        opts = host.channel_options()
        for label, key, _ in opts:
            self.sig.addItem(label, key)
        # empezar por la primera señal fisiológica (no el canal de estímulo)
        first = next((i for i, (_, _, role) in enumerate(opts) if role in ("electrofisiologia", "ecg")), 0)
        self.sig.setCurrentIndex(first)
        form.addWidget(QtWidgets.QLabel("Señal:"))
        form.addWidget(self.sig, 2)
        self.rng = QtWidgets.QComboBox()
        self.rng.addItem("Intervalo visible", "vista")
        self.rng.addItem("Región seleccionada", "region")
        self.rng.addItem("Registro completo", "todo")
        form.addWidget(QtWidgets.QLabel("Intervalo:"))
        form.addWidget(self.rng)
        self.seg = QtWidgets.QDoubleSpinBox()
        self.seg.setRange(0.001, 1e4)
        self.seg.setDecimals(3)
        self.seg.setValue(1.0)
        self.seg.setSuffix(" s")
        self.seg.setToolTip("Longitud del segmento de Welch; resolución ≈ 1/segmento Hz.")
        form.addWidget(QtWidgets.QLabel("Segmento:"))
        form.addWidget(self.seg)
        b = QtWidgets.QPushButton("Calcular")
        b.clicked.connect(self.compute)
        form.addWidget(b)
        lay.addLayout(form)
        self.pw = _themed_plot()
        self.pw.showGrid(x=True, y=True, alpha=0.3)
        self.pw.setLogMode(x=False, y=True)
        self.pw.getAxis("left").enableAutoSIPrefix(False)
        self.pw.setLabel("bottom", "Frecuencia (Hz)")
        lay.addWidget(self.pw, 1)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        row = QtWidgets.QHBoxLayout()
        be = QtWidgets.QPushButton("Exportar (CSV)…")
        be.clicked.connect(self.export)
        bc = QtWidgets.QPushButton("Cerrar")
        bc.clicked.connect(self.accept)
        row.addStretch(1)
        row.addWidget(be)
        row.addWidget(bc)
        lay.addLayout(row)
        self.result = None
        self.compute()

    def _interval(self, rec):
        mode = self.rng.currentData()
        if mode == "vista":
            return self.host.view.x_range()
        if mode == "region":
            r = self.host.selected_region()
            if r is None:
                raise ValueError("No hay región seleccionada.")
            return r.t_start, r.t_end
        return rec.t0, rec.t0 + rec.duration

    def compute(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        try:
            a, b = self._interval(rec)
        except ValueError as e:
            self.info.setText(str(e))
            return
        y, unit, _ = self.host.get_signal(key)
        i0, i1 = rec.index_of_time(a), rec.index_of_time(b) + 1
        seg = y[i0:i1]
        if seg.size < 16:
            self.info.setText("El intervalo tiene muy pocas muestras.")
            return
        f, p = power_spectrum(seg, rec.fs, self.seg.value())
        self.pw.clear()
        ok = f > 0
        self.pw.plot(f[ok], np.maximum(p[ok], 1e-30), pen=pg.mkPen("#1f4e79", width=1.2))
        self.pw.setLabel("left", f"PSD ({unit}²/Hz)" if unit else "PSD (1/Hz)")
        k = int(np.argmax(p[ok])) if ok.any() else 0
        fpk = f[ok][k] if ok.any() else float("nan")
        self.result = (f, p, unit, a, b)
        self.info.setText(
            f"Intervalo [{a:.4f}, {b:.4f}] s · {seg.size:,} muestras · fs = {rec.fs:g} Hz · resolución ≈ "
            f"{f[1] - f[0]:.4g} Hz · máximo en {fpk:.4g} Hz. Welch, ventana Hann, solapamiento 50 %, sin media.")
        self.host.project.add_log("espectro", senal=self.sig.currentText(), inicio=a, fin=b,
                                  segmento_s=self.seg.value())

    def export(self):
        if self.result is None:
            return
        f, p, unit, a, b = self.result
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar espectro", os.path.expanduser("~"),
                                                        "CSV (*.csv)")
        if path:
            write_csv(path, ["frecuencia (Hz)", f"PSD ({unit}²/Hz)"], [[float(x), float(y)] for x, y in zip(f, p)],
                      {"senal": self.sig.currentText(), "intervalo_s": [a, b], "metodo": "Welch, Hann, 50 %"})


STATUS_BRUSH = {"automatica": "#1f4e79", "corregida_manual": "#1e88e5", "pendiente_revision": "#f9a825"}


def trend_sources(host) -> list[tuple[str, list, str]]:
    """Tablas latido a latido o evento a evento del registro activo: [(etiqueta, filas, clave de tiempo)]."""
    res = host.project.results
    rec = host.current_recording()
    rid = rec.id if rec else None
    out = []
    for key, name, tkey in (("evocados_por_senal", "Evocados", "t_evento_s"), ("ecg_por_registro", "ECG", "t_R")):
        for r in (res.get(key) or {}).values():
            if r.get("recording_id") == rid and r.get("filas"):
                out.append((f"{name} · {r.get('senal', '')}", r["filas"], tkey))
    if not out:  # proyectos anteriores: solo la última medición
        if (res.get("evocados") or {}).get("filas"):
            out.append(("Evocados (última señal medida)", res["evocados"]["filas"], "t_evento_s"))
        if (res.get("ecg") or {}).get("filas") and res["ecg"].get("recording_id") == rid:  # P02
            out.append(("ECG (latido a latido)", res["ecg"]["filas"], "t_R"))
    return out


def trend_series(rows: list[dict], key: str, time_key: str):
    """(tiempos, valores, estados) de una medida; omite las no disponibles."""
    t, v, st = [], [], []
    for r in rows:
        m, tm = r.get(key), r.get(time_key)
        if isinstance(m, dict) and isinstance(tm, dict) and m.get("valor") is not None and tm.get("valor") is not None:
            t.append(tm["valor"])
            v.append(m["valor"])
            st.append(m.get("estado", ""))
    return np.asarray(t, dtype=float), np.asarray(v, dtype=float), st


class TrendDialog(QtWidgets.QDialog):
    """Tendencia de una medida a lo largo del registro (evento a evento o latido a latido)."""

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Tendencia de mediciones")
        self.resize(900, 520)
        lay = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.table = QtWidgets.QComboBox()
        self._sources = trend_sources(host)
        for i, (label, _, _) in enumerate(self._sources):
            self.table.addItem(label, i)
        self.table.currentIndexChanged.connect(self._fill_keys)
        self.key = QtWidgets.QComboBox()
        self.key.currentIndexChanged.connect(self.plot)
        row.addWidget(QtWidgets.QLabel("Tabla:"))
        row.addWidget(self.table, 1)
        row.addWidget(QtWidgets.QLabel("Medida:"))
        row.addWidget(self.key, 1)
        lay.addLayout(row)
        self.pw = _themed_plot()
        self.pw.showGrid(x=True, y=True, alpha=0.3)
        self.pw.setLabel("bottom", "Tiempo (s)")
        self.pw.getAxis("left").enableAutoSIPrefix(False)
        lay.addWidget(self.pw, 1)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        lay.addWidget(QtWidgets.QLabel("<small>Azul oscuro: automática · azul: corregida manual · amarillo: pendiente de "
                                       "revisión. Las no disponibles no se dibujan. Clic en un punto: ir a ese "
                                       "momento en el visor.</small>"))
        b = QtWidgets.QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        lay.addWidget(b)
        self._fill_keys()

    def _rows_and_time(self):
        i = self.table.currentData()
        if i is None or i >= len(self._sources):
            return [], "t_evento_s"
        _, rows, tkey = self._sources[i]
        return rows, tkey

    def _fill_keys(self):
        rows, tkey = self._rows_and_time()
        self.key.blockSignals(True)
        self.key.clear()
        keys = []
        for r in rows[:50]:
            for k, v in r.items():
                if isinstance(v, dict) and "valor" in v and k not in keys and k not in (tkey, "n", "n_evento") \
                        and not k.startswith("t_"):
                    keys.append(k)
        for k in keys:
            self.key.addItem(k, k)
        default = "pico_a_pico" if "pico_a_pico" in keys else ("RR" if "RR" in keys else None)
        if default:
            self.key.setCurrentIndex(keys.index(default))
        self.key.blockSignals(False)
        self.plot()

    def plot(self):
        self.pw.clear()
        rows, tkey = self._rows_and_time()
        key = self.key.currentData()
        if not rows or key is None:
            self.info.setText("Sin datos.")
            return
        t, v, st = trend_series(rows, key, tkey)
        unit = next((r[key].get("unidad", "") for r in rows if isinstance(r.get(key), dict)), "")
        self.pw.setLabel("left", f"{key} ({unit})" if unit else key)
        if t.size:
            # valores idénticos salvo ruido de coma flotante: fijar un rango visible razonable
            span = float(np.max(v) - np.min(v))
            mid = float(np.mean(v))
            if span <= 1e-9 * max(abs(mid), 1e-300):
                v = np.full_like(v, mid)
                pad = abs(mid) * 0.05 or 1.0
                self.pw.setYRange(mid - pad, mid + pad)
            else:
                self.pw.enableAutoRange(axis="y")
            self.pw.plot(t, v, pen=pg.mkPen("#9e9e9e", width=1))
            brushes = [pg.mkBrush(STATUS_BRUSH.get(s, "#1f4e79")) for s in st]
            sc = pg.ScatterPlotItem(t, v, size=7, brush=brushes, pen=pg.mkPen(None))
            sc.sigClicked.connect(self._clicked)
            self.pw.addItem(sc)
        per_txt = self._draw_periods(t, v, unit) if t.size else ""
        n_na = sum(1 for r in rows if isinstance(r.get(key), dict) and r[key].get("valor") is None)
        if t.size:
            sdv = float(np.std(v, ddof=1)) if t.size > 1 else None
            if sdv is not None and sdv <= 1e-9 * max(abs(float(np.mean(v))), 1e-300):
                sdv = 0.0
            sd = f"{sdv:.4g}" if sdv is not None else "—"
            self.info.setText(f"n = {t.size} · no disponibles = {n_na} · media = {np.mean(v):.4g} {unit} · DE = "
                              f"{sd} · mín = {np.min(v):.4g} · máx = {np.max(v):.4g}" + per_txt)
        else:
            self.info.setText(f"Todos los valores ({n_na}) están no disponibles.")

    def _draw_periods(self, t, v, unit) -> str:
        """Líneas en los comentarios del registro y media de cada periodo (trazo discontinuo)."""
        rec = self.host.current_recording()
        notes = [(m.time, m.label) for m in self.host.markers_of_kind("nota")]
        if rec is None or not notes:
            return ""
        from ..analysis import series as S
        per = S.periods_from_comments(notes, rec.t0, rec.t0 + rec.duration, min_gap_s=1.0)
        if len(per) < 2:
            return ""
        from . import theme
        fg = theme.current()["plot_fg"]
        for p in per[1:]:
            self.pw.addItem(pg.InfiniteLine(p["inicio_s"], angle=90, pen=pg.mkPen(fg, width=1, style=QtCore.Qt.PenStyle.DashLine),
                                            label=p["etiqueta"], labelOpts={"position": 0.95, "color": fg}))
        rows = S.period_summary(t, {"m": (v, unit)}, per)
        parts = []
        for p, r in zip(per, rows):
            m = r["medidas"]["m"]
            if m["media"] is None:
                continue
            self.pw.plot([p["inicio_s"], p["fin_s"]], [m["media"], m["media"]],
                         pen=pg.mkPen("#c62828", width=2, style=QtCore.Qt.PenStyle.DashLine))
            pct = f" ({m['pct_referencia']:.3g} %)" if m.get("pct_referencia") is not None else ""
            parts.append(f"{p['etiqueta']}: {m['media']:.4g}{pct}")
        return "\nPeriodos (media; % del primero): " + " · ".join(parts) if parts else ""

    def _clicked(self, item, points, *a):
        if not points:
            return
        t = float(points[0].pos().x())
        a0, b0 = self.host.view.x_range()
        h = (b0 - a0) / 2
        self.host.view.set_x_range(t - h, t + h)


class BeatAverageDialog(QtWidgets.QDialog):
    """Latidos alineados en R, plantilla media ± DE y correlación de cada latido con la plantilla."""

    def __init__(self, host, q, unit, signal_label, parent=None, init_offsets=None):
        super().__init__(parent)
        self.setWindowTitle("Promedio de latidos")
        self.resize(1150, 640)
        lay = QtWidgets.QVBoxLayout(self)
        low = [i + 1 for i, r in zip(q["incluidos"], q["r_por_latido"]) if r < 0.9]
        lay.addWidget(QtWidgets.QLabel(
            f"<b>{signal_label}</b> · {q['n']} latidos promediados · excluidos por RR atípico: "
            f"{len(q['excluidos_usuario'])} · por borde: {len(q['excluidos_borde'])} · correlación mediana con la "
            f"plantilla: {q['r_mediana']:.3f}" + (f" · latidos con r &lt; 0,9: {low[:20]}" if low else "")))
        pw = _themed_plot()
        pw.showGrid(x=True, y=True, alpha=0.25)
        pw.setLabel("bottom", "Tiempo desde R (ms)")
        pw.setLabel("left", unit)
        if q["n"] > 1:
            up = pw.plot(q["t_ms"], q["media"] + q["de"], pen=pg.mkPen((198, 40, 40, 0)))
            lo = pw.plot(q["t_ms"], q["media"] - q["de"], pen=pg.mkPen((198, 40, 40, 0)))
            pw.addItem(pg.FillBetweenItem(up, lo, brush=pg.mkBrush(198, 40, 40, 50)))
        pw.plot(q["t_ms"], q["media"], pen=pg.mkPen("#b71c1c", width=2))
        self.q = q
        self.panel = parent if hasattr(parent, "apply_template_fiducials") else None
        self.pw = pw
        body = QtWidgets.QHBoxLayout()
        body.addWidget(pw, 1)
        if self.panel is not None and q["n"] > 1:
            body.addWidget(self._fiducial_box(init_offsets or {}))
        lay.addLayout(body, 1)
        lay.addWidget(QtWidgets.QLabel("<small>Rojo: media ± DE. La correlación mide la semejanza de forma de cada "
                                       "latido con la plantilla; valores bajos señalan latidos a revisar (artefacto, "
                                       "extrasístole o detección errónea). No es un diagnóstico.</small>"))
        b = QtWidgets.QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        lay.addWidget(b)

    # ---- fiduciales fijados sobre el promedio -------------------------------------------
    _FID_COLORS = {"P_inicio": "#1565c0", "P_fin": "#0277bd", "QRS_inicio": "#2e7d32", "QRS_fin": "#558b2f",
                   "T_pico": "#6a1b9a", "T_fin": "#c62828"}
    _FID_STYLE = {"P_inicio": QtCore.Qt.PenStyle.DashLine, "P_fin": QtCore.Qt.PenStyle.DotLine,
                  "QRS_inicio": QtCore.Qt.PenStyle.DashLine, "QRS_fin": QtCore.Qt.PenStyle.DotLine,
                  "T_pico": QtCore.Qt.PenStyle.DashDotLine, "T_fin": QtCore.Qt.PenStyle.DashLine}

    def _fiducial_box(self, init_offsets):
        from ..analysis.ecg import FIDUCIAL_KINDS
        g = QtWidgets.QGroupBox("Fiduciales sobre el promedio")
        g.setToolTip("Coloque cada punto sobre el latido promedio (arrastre la línea o escriba los ms desde R) y "
                     "aplíquelo a todos los latidos. Cada latido se ajusta por correlación local con la plantilla; "
                     "si la forma local no se parece, el punto de ese latido queda sin asignar.")
        f = QtWidgets.QFormLayout(g)
        t = np.asarray(self.q["t_ms"])
        lo, hi = float(t[0]), float(t[-1])
        self.fid = {}
        for kind in FIDUCIAL_KINDS:
            cb = QtWidgets.QCheckBox(kind)
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(2)
            sp.setSuffix(" ms")
            sp.setSingleStep(0.25)
            v = init_offsets.get(kind)
            sp.setValue(float(v) if v is not None else 0.0)
            cb.setChecked(v is not None)
            line = pg.InfiniteLine(pos=sp.value(), angle=90, movable=True, label=kind,
                                   labelOpts={"position": 0.92, "color": self._FID_COLORS[kind]},
                                   pen=pg.mkPen(self._FID_COLORS[kind], width=2, style=self._FID_STYLE[kind]))
            line.setVisible(cb.isChecked())
            self.pw.addItem(line)
            line.sigPositionChanged.connect(lambda ln, s=sp: (s.blockSignals(True), s.setValue(ln.value()),
                                                              s.blockSignals(False)))
            sp.valueChanged.connect(lambda val, ln=line: ln.setValue(val))
            cb.toggled.connect(line.setVisible)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(sp)
            f.addRow(cb, row)
            self.fid[kind] = (cb, sp)
        self.search = QtWidgets.QDoubleSpinBox()
        self.search.setRange(0.0, 50.0)
        self.search.setValue(5.0)
        self.search.setSuffix(" ms")
        self.search.setToolTip("Desplazamiento máximo por latido al ajustar por correlación (0 = copiar la posición).")
        f.addRow("Ajuste por latido ±", self.search)
        self.min_r = QtWidgets.QDoubleSpinBox()
        self.min_r.setRange(0.0, 1.0)
        self.min_r.setDecimals(2)
        self.min_r.setValue(0.80)
        self.min_r.setToolTip("Correlación local mínima con la plantilla; por debajo, el punto de ese latido no se asigna.")
        f.addRow("r mínima:", self.min_r)
        b = QtWidgets.QPushButton("Aplicar a todos los latidos")
        b.clicked.connect(self._apply)
        f.addRow(b)
        self.fid_msg = QtWidgets.QLabel("")
        self.fid_msg.setWordWrap(True)
        f.addRow(self.fid_msg)
        g.setMaximumWidth(330)
        return g

    def offsets(self) -> dict:
        return {k: sp.value() for k, (cb, sp) in self.fid.items() if cb.isChecked()}

    def _apply(self):
        offs = self.offsets()
        if not offs:
            self.fid_msg.setText("Marque al menos un fiducial.")
            return
        summ = self.panel.apply_template_fiducials(self.q, offs, self.search.value(), self.min_r.value())
        if summ:
            self.fid_msg.setText("<small>" + "<br>".join(
                f"{k}: {v['asignados']} asignados, {v['sin_asignar']} sin asignar"
                + (f", {v['sin_refinar']} sin refinar" if v["sin_refinar"] else "")
                for k, v in summ.items()) + "<br>Origen: asistido (pendiente de revisión).</small>")


class InputOutputDialog(QtWidgets.QDialog):
    """Curva entrada-salida del análisis automático: media ± DE por intensidad y ajuste de Boltzmann."""

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Curva entrada-salida")
        self.resize(820, 560)
        lay = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.sig = QtWidgets.QComboBox()
        rec = host.current_recording()
        self._entries = [e for e in (host.project.results.get("series") or {}).values()
                         if e.get("entrada_salida") and (rec is None or e.get("recording_id") in (None, rec.id))]
        for i, e in enumerate(self._entries):
            self.sig.addItem(e.get("senal", ""), i)
        self.sig.currentIndexChanged.connect(self.plot)
        row.addWidget(QtWidgets.QLabel("Señal:"))
        row.addWidget(self.sig, 1)
        lay.addLayout(row)
        self.pw = _themed_plot()
        self.pw.showGrid(x=True, y=True, alpha=0.3)
        self.pw.getAxis("left").enableAutoSIPrefix(False)
        self.pw.getAxis("bottom").enableAutoSIPrefix(False)
        lay.addWidget(self.pw, 1)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.info)
        lay.addWidget(QtWidgets.QLabel("<small>Puntos: media de los eventos de cada intensidad (barras: DE). Curva: ajuste "
                                       "de Boltzmann, solo si R² ≥ 0,9 e I50 cae dentro de las intensidades probadas. "
                                       "Modelo descriptivo; con pocas intensidades I50 y k están mal determinados.</small>"))
        b = QtWidgets.QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        lay.addWidget(b)
        self.plot()

    def plot(self):
        self.pw.clear()
        i = self.sig.currentData()
        if i is None:
            self.info.setText("No hay curvas entrada-salida en este registro (hacen falta al menos dos intensidades de "
                              "estímulo detectadas por el análisis automático).")
            return
        entry = self._entries[i]
        per = entry.get("entrada_salida_por_periodo") or []
        if len(per) > 1:
            return self._plot_periods(per)
        c = entry["entrada_salida"]
        x = np.array([lv["nivel"] for lv in c["niveles"]], dtype=float)
        y = np.array([lv["media"] for lv in c["niveles"]], dtype=float)
        sd = np.array([lv["de"] if lv["de"] is not None else 0.0 for lv in c["niveles"]], dtype=float)
        self.pw.setLabel("bottom", f"Intensidad ({c['unidad_nivel']})")
        self.pw.setLabel("left", f"{c.get('medida', '')} ({c['unidad_medida']})")
        self.pw.addItem(pg.ErrorBarItem(x=x, y=y, top=sd, bottom=sd, beam=0.0, pen=pg.mkPen("#9e9e9e")))
        self.pw.plot(x, y, pen=None, symbol="o", symbolSize=8, symbolBrush="#1f4e79", symbolPen=None)
        fit = c.get("curva_ajustada")
        a = c.get("ajuste") or {}
        lines = []
        if fit:
            self.pw.plot(fit["x"], fit["y"], pen=pg.mkPen("#c62828", width=2))
            u = c["unidad_nivel"]
            lines.append(f"Boltzmann: I50 = {a['I50']['valor']:.4g} {u} · k = {a['k']['valor']:.3g} {u} · "
                         f"mesetas {a['abajo']['valor']:.3g} y {a['arriba']['valor']:.3g} {c['unidad_medida']} · "
                         f"R² = {a['R2']['valor']:.3f}")
        else:
            lines.append("Ajuste no disponible: " + a.get("I50", {}).get("nota", ""))
        u = c.get("umbral")
        if u:
            lines.append(f"Umbral: {u['valor']:.4g} {u['unidad']} ({u['nota']})" if u.get("valor") is not None
                         else f"Umbral no disponible: {u['nota']}")
        lines.append("n por intensidad: " + ", ".join(f"{lv['nivel']:.3g}: {lv['n']}" for lv in c["niveles"]))
        self.info.setText("\n".join(lines))

    COLORS = ("#1f4e79", "#c62828", "#2e7d32", "#6a1b9a", "#ef6c00", "#00838f")

    def _plot_periods(self, curves):
        """Una curva por periodo (delimitado por comentarios), cada una con su color."""
        c0 = curves[0]
        self.pw.setLabel("bottom", f"Intensidad ({c0['unidad_nivel']})")
        self.pw.setLabel("left", f"{c0.get('medida', '')} ({c0['unidad_medida']})")
        self.pw.addLegend(offset=(10, 10))
        lines = []
        for k, c in enumerate(curves):
            col = self.COLORS[k % len(self.COLORS)]
            x = np.array([lv["nivel"] for lv in c["niveles"]], dtype=float)
            y = np.array([lv["media"] for lv in c["niveles"]], dtype=float)
            sd = np.array([lv["de"] if lv["de"] is not None else 0.0 for lv in c["niveles"]], dtype=float)
            self.pw.addItem(pg.ErrorBarItem(x=x, y=y, top=sd, bottom=sd, beam=0.0, pen=pg.mkPen(col)))
            self.pw.plot(x, y, pen=None, symbol="o", symbolSize=8, symbolBrush=col, symbolPen=None, name=c["periodo"])
            a = c.get("ajuste") or {}
            if c.get("curva_ajustada"):
                self.pw.plot(c["curva_ajustada"]["x"], c["curva_ajustada"]["y"], pen=pg.mkPen(col, width=2))
                lines.append(f"{c['periodo']}: I50 = {a['I50']['valor']:.4g} {c['unidad_nivel']} · k = "
                             f"{a['k']['valor']:.3g} · meseta superior {a['arriba']['valor']:.3g} {c['unidad_medida']} · "
                             f"R² = {a['R2']['valor']:.3f}")
            else:
                lines.append(f"{c['periodo']}: ajuste no disponible ({a.get('I50', {}).get('nota', '')})")
        self.info.setText("Una curva por periodo (delimitado por los comentarios del registro).\n" + "\n".join(lines))
