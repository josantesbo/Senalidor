"""Paneles de análisis: evocados, ECG, regiones y marcadores."""
from __future__ import annotations

import copy
import functools

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..analysis import ecg as G
from ..analysis import evoked as E
from ..analysis.common import NO_DISPONIBLE
from ..core.model import MARKER_KINDS, Marker, new_id, now_iso

OVERRIDE_KIND = {"pico_positivo": "t_pos", "pico_negativo": "t_neg", "inicio_respuesta": "t_onset",
                 "fin_respuesta": "t_offset"}
RESULT_TIME_KEY = {"pico_positivo": "t_pico_positivo_s", "pico_negativo": "t_pico_negativo_s",
                   "inicio_respuesta": "t_inicio_respuesta_s", "fin_respuesta": "t_fin_respuesta_s"}



class _MB:
    """QMessageBox que retira temporalmente el cursor de espera de los cálculos en curso."""

    @staticmethod
    def _call(kind, *args, **kw):
        n = 0
        while QtWidgets.QApplication.overrideCursor() is not None:
            QtWidgets.QApplication.restoreOverrideCursor()
            n += 1
        try:
            return getattr(QtWidgets.QMessageBox, kind)(*args, **kw)
        finally:
            for _ in range(n):
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)

    information = staticmethod(lambda *a, **k: _MB._call("information", *a, **k))
    warning = staticmethod(lambda *a, **k: _MB._call("warning", *a, **k))
    question = staticmethod(lambda *a, **k: _MB._call("question", *a, **k))
    critical = staticmethod(lambda *a, **k: _MB._call("critical", *a, **k))


def grouped(label: str):
    """Ejecuta el método como un único paso de deshacer (Qt puede pasar un argumento 'checked' extra),
    mostrando cursor de espera y un mensaje mientras calcula."""
    def deco(fn):
        n = fn.__code__.co_argcount - 1

        @functools.wraps(fn)
        def wrapper(self, *args, **kw):
            self.host.statusBar().showMessage(f"Calculando: {label}…")
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            QtWidgets.QApplication.processEvents()
            try:
                with self.host.undo_group(label):
                    return fn(self, *args[:n], **kw)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return wrapper
    return deco


def _dspin(lo, hi, val, dec=3, suffix=""):
    w = QtWidgets.QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setValue(val)
    if suffix:
        w.setSuffix(" " + suffix)
    return w


def _combo(items):
    w = QtWidgets.QComboBox()
    for label, data in items:
        w.addItem(label, data)
    return w


def _set_combo(w, data):
    i = w.findData(data)
    if i >= 0:
        w.setCurrentIndex(i)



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

class _Base(QtWidgets.QScrollArea):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWidgetResizable(True)
        inner = QtWidgets.QWidget()
        self.lay = QtWidgets.QVBoxLayout(inner)
        self.setWidget(inner)

    STATE: tuple = ()

    def refresh_channels(self):
        pass

    def get_state(self) -> dict:
        """Valores de los controles (para guardarlos en el proyecto)."""
        out = {}
        for name in self.STATE:
            w = getattr(self, name)
            if isinstance(w, QtWidgets.QComboBox):
                out[name] = w.currentData()
            elif isinstance(w, (QtWidgets.QDoubleSpinBox, QtWidgets.QSpinBox)):
                out[name] = w.value()
        return out

    def set_state(self, state: dict):
        for name, v in (state or {}).items():
            w = getattr(self, name, None)
            if isinstance(w, QtWidgets.QComboBox):
                i = w.findData(v)
                if i >= 0:
                    w.setCurrentIndex(i)
            elif isinstance(w, QtWidgets.QDoubleSpinBox) and v is not None:
                w.setValue(float(v))
            elif isinstance(w, QtWidgets.QSpinBox) and v is not None:
                w.setValue(int(v))

    def _fill_signal_combo(self, combo, prefer_role=None):
        cur = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for label, key, role in self.host.channel_options():
            combo.addItem(label, key)
        idx = combo.findData(cur)
        if idx < 0 and prefer_role:
            for i, (label, key, role) in enumerate(self.host.channel_options()):
                if role == prefer_role:
                    idx = i
                    break
        combo.setCurrentIndex(max(idx, 0))
        combo.blockSignals(False)


# =====================================================================
class EvokedPanel(_Base):
    STATE = ("det_chan", "thr", "direction", "dead", "sig", "w0", "w1", "bmode", "b0", "b1", "dmethod", "ksd",
             "pct", "minrun", "noisek", "reject", "slopew")

    def __init__(self, host):
        super().__init__(host)
        L = self.lay
        g1 = QtWidgets.QGroupBox("1. Eventos (estímulos)")
        f1 = QtWidgets.QFormLayout(g1)
        self.det_chan = QtWidgets.QComboBox()
        f1.addRow("Canal de detección:", self.det_chan)
        self.thr = _dspin(-1e9, 1e9, 1.0, 6)
        auto = QtWidgets.QPushButton("Auto (mediana + 5·DE robusta)")
        auto.clicked.connect(self._auto_thr)
        f1.addRow("Umbral:", self.thr)
        f1.addRow("", auto)
        self.direction = _combo([("Cruce ascendente", "subida"), ("Cruce descendente", "bajada"), ("|x| ≥ umbral", "ambas")])
        f1.addRow("Dirección:", self.direction)
        self.dead = _dspin(0.0, 1e6, 10.0, 3, "ms")
        f1.addRow("Tiempo muerto:", self.dead)
        self.only_region = QtWidgets.QCheckBox("Solo dentro de la región seleccionada")
        f1.addRow(self.only_region)
        self.on_slope = QtWidgets.QCheckBox("Detectar sobre la pendiente del canal (unidad/s)")
        self.on_slope.setToolTip("Útil sin canal de estímulo: el umbral se aplica a la pendiente por mínimos "
                                 "cuadrados (ventana de pendiente de la sección 2) del canal de detección.")
        f1.addRow(self.on_slope)
        b = QtWidgets.QPushButton("Detectar eventos")
        b.clicked.connect(self.detect)
        f1.addRow(b)
        bm = QtWidgets.QPushButton("Detectar respuestas por su forma (sin estímulo)…")
        bm.setToolTip("Sobre el canal de detección: tramos que superan k veces el ruido robusto, con oscilaciones "
                      "cercanas unidas en un solo evento, periodo refractario y rechazo de picos aislados y "
                      "saturaciones. Use un canal de respuesta. Los eventos quedan pendientes de revisión.")
        bm.clicked.connect(lambda: self.detect_morphological())
        f1.addRow(bm)
        bn = QtWidgets.QPushButton("Usar comentarios/notas como eventos")
        bn.setToolTip("Crea un evento en el tiempo de cada marcador «nota» (p. ej., comentarios de LabChart).")
        bn.clicked.connect(self.notes_to_events)
        f1.addRow(bn)
        self.ev_info = QtWidgets.QLabel("También puede añadir eventos manualmente (marcador tipo «evento»).")
        self.ev_info.setWordWrap(True)
        f1.addRow(self.ev_info)
        L.addWidget(g1)

        g2 = QtWidgets.QGroupBox("2. Medición de la respuesta")
        f2 = QtWidgets.QFormLayout(g2)
        self.sig = QtWidgets.QComboBox()
        f2.addRow("Señal a medir:", self.sig)
        self.w0 = _dspin(-1e5, 1e5, 1.0, 3, "ms")
        self.w1 = _dspin(-1e5, 1e5, 20.0, 3, "ms")
        f2.addRow("Ventana desde:", self.w0)
        f2.addRow("Ventana hasta:", self.w1)
        self.bmode = _combo([("Pre-evento (relativa)", "pre_evento"), ("Región basal seleccionada", "region"),
                             ("Sin basal", "ninguna")])
        f2.addRow("Línea basal:", self.bmode)
        self.b0 = _dspin(-1e5, 1e5, -10.0, 3, "ms")
        self.b1 = _dspin(-1e5, 1e5, -1.0, 3, "ms")
        f2.addRow("Basal desde:", self.b0)
        f2.addRow("Basal hasta:", self.b1)
        self.dmethod = _combo([("|x−basal| > k·DE basal", "umbral_de"), ("% del pico absoluto", "porcentaje_pico"),
                               ("Ventana completa", "ventana")])
        f2.addRow("Duración de respuesta:", self.dmethod)
        self.ksd = _dspin(0.1, 1000, 3.0, 2)
        f2.addRow("k (DE):", self.ksd)
        self.pct = _dspin(0.1, 100, 10.0, 2, "%")
        f2.addRow("Porcentaje del pico:", self.pct)
        self.minrun = _dspin(0.0, 1e4, 0.5, 3, "ms")
        f2.addRow("Duración mínima sobre umbral:", self.minrun)
        self.noisek = _dspin(0.0, 1000, 5.0, 2)
        f2.addRow("Pico mínimo (·DE basal):", self.noisek)
        self.reject = _dspin(0.0, 1e9, 0.0, 4)
        self.reject.setToolTip("Solo para el promedio: se rechazan las épocas con algún |x − media pre-evento| "
                               "mayor que este valor (0 = no rechazar). Unidad del canal.")
        f2.addRow("Rechazo en promedio (|x| >, 0 = no):", self.reject)
        self.slopew = QtWidgets.QSpinBox()
        self.slopew.setRange(3, 255)
        self.slopew.setSingleStep(2)
        self.slopew.setValue(3)
        self.slopew.setToolTip("Puntos de la pendiente por mínimos cuadrados para las velocidades de "
                               "despolarización/repolarización (impar; LabChart usa 3 por defecto).")
        self.slopew.valueChanged.connect(lambda v: self.slopew.setValue(v + 1) if v % 2 == 0 else None)
        f2.addRow("Ventana de pendiente (puntos):", self.slopew)
        b1 = QtWidgets.QPushButton("Medir eventos")
        b1.setToolTip("Mide de nuevo con criterios automáticos y crea marcadores de picos (descarta correcciones).")
        b1.clicked.connect(lambda: self.measure(use_corrections=False))
        b2 = QtWidgets.QPushButton("Recalcular con correcciones manuales")
        b2.setToolTip("Usa los marcadores de pico/inicio/fin que haya movido o confirmado.")
        b2.clicked.connect(lambda: self.measure(use_corrections=True))
        f2.addRow(b1)
        f2.addRow(b2)
        self.auto = QtWidgets.QCheckBox("Recalcular automáticamente al corregir un marcador")
        self.auto.setChecked(True)
        f2.addRow(self.auto)
        b4 = QtWidgets.QPushButton("Medir en todas las señales de electrofisiología")
        b4.setToolTip("Mide cada canal original con función «Electrofisiología» con la misma configuración.")
        b4.clicked.connect(lambda: self.measure_all())
        f2.addRow(b4)
        b5 = QtWidgets.QPushButton("Detectar y medir en todos los registros")
        b5.setToolTip("Repite detección y medición en cada registro (bloque) del proyecto, buscando los canales "
                      "por nombre. Solo canales originales.")
        b5.clicked.connect(lambda: self.host.run_on_all_recordings("evocados"))
        f2.addRow(b5)
        bx = QtWidgets.QPushButton("Exportar resultados de evocados (Excel, CSV, TXT)…")
        bx.clicked.connect(lambda: self.host.export_center("evocados"))
        f2.addRow(bx)
        b3 = QtWidgets.QPushButton("Superposición y promedio…")
        b3.setToolTip("Superpone las respuestas alineadas a cada evento, calcula media ± DE y mide el promedio.")
        b3.clicked.connect(self.average)
        f2.addRow(b3)
        L.addWidget(g2)
        help_ = QtWidgets.QLabel(
            "<small>Amplitudes respecto a la basal; latencias y duraciones en ms desde el evento; áreas en "
            "unidad·ms. Para corregir: arrastre los marcadores P+ / P− / Ini / Fin y pulse «Recalcular».</small>")
        help_.setWordWrap(True)
        L.addWidget(help_)
        L.addStretch(1)

    def refresh_channels(self):
        self._fill_signal_combo(self.det_chan, "estimulo")
        self._fill_signal_combo(self.sig, "electrofisiologia")
        self._update_info()

    def _update_info(self):
        rec = self.host.current_recording()
        if rec is None:
            return
        n = len(self.host.markers_of_kind("evento"))
        self.ev_info.setText(f"Eventos actuales: {n}. También puede añadirlos manualmente (marcador «evento»).")

    def _auto_thr(self):
        key = self.det_chan.currentData()
        if key is None:
            return
        y, unit, _ = self.host.get_signal(key)
        pol = "negativa" if self.direction.currentData() == "bajada" else "positiva"
        self.thr.setValue(E.auto_threshold(y, 5.0, pol))

    def config(self) -> E.EvokedConfig:
        base_region = None
        if self.bmode.currentData() == "region":
            r = self.host.selected_region("basal")
            if r is None:
                raise ValueError("Seleccione o cree una región basal (panel Regiones).")
            base_region = (r.t_start, r.t_end)
        return E.EvokedConfig(win_start_ms=self.w0.value(), win_end_ms=self.w1.value(),
                              baseline_mode=self.bmode.currentData(), base_start_ms=self.b0.value(),
                              base_end_ms=self.b1.value(), base_region=base_region,
                              duration_method=self.dmethod.currentData(), k_sd=self.ksd.value(),
                              pct_peak=self.pct.value(), min_run_ms=self.minrun.value(), noise_k=self.noisek.value(),
                              slope_window=self.slopew.value())

    @grouped("detectar eventos")
    def detect_morphological(self, cfg=None, key=None, ask: bool = True) -> dict | None:
        """Eventos por la forma de la respuesta (analysis/morph.py). Devuelve el resultado de la detección."""
        from ..analysis import morph as MO
        rec = self.host.current_recording()
        key = key or self.det_chan.currentData()
        if rec is None or key is None:
            return None
        cfg = cfg or MO.MorphConfig()
        if ask:
            k, ok = QtWidgets.QInputDialog.getDouble(
                self, "Detección por forma", "Umbral (veces el ruido robusto del canal):", cfg.k, 2.0, 1000.0, 1)
            if not ok:
                return None
            cfg.k = k
        y, unit, ch_id = self.host.get_signal(key)
        r = MO.detect_responses(y, rec.fs, rec.t0, cfg)
        with self.host.undo_group("detectar respuestas por su forma"):
            self.host.remove_markers(lambda m: m.kind == "evento" and m.origin == "automatico")
            new = [Marker(new_id("mk"), rec.id, float(e["t_s"]), "evento", None, "por forma", "automatico")
                   for e in r["eventos"]]
            self.host.add_markers(new)
        self.host.project.results.setdefault("deteccion_morfologica", {})[rec.id] = {
            "canal": self.host.key_label(key), "parametros": r["parametros"], "version": r["version"],
            "ruido": r["ruido"], "umbral": r["umbral"], "n_eventos": len(r["eventos"]), "rechazados": r["rechazados"],
            "fecha": now_iso()}
        self.host.project.add_log("detectar_por_forma", recording_id=rec.id, canal=self.host.key_label(key),
                                  parametros=r["parametros"], version=r["version"], n=len(new),
                                  rechazados=len(r["rechazados"]))
        self._update_info()
        self.host.status(f"{len(new)} respuestas detectadas por su forma ({len(r['rechazados'])} candidatos "
                         f"rechazados con motivo). Revíselas: sin estímulo no hay referencia temporal.")
        return r

    def detect(self):
        rec = self.host.current_recording()
        key = self.det_chan.currentData()
        if rec is None or key is None:
            return
        y, unit, ch_id = self.host.get_signal(key)
        if self.on_slope.isChecked():
            from ..dsp.transforms import lsq_slope
            y = lsq_slope(y, rec.fs, self.slopew.value())
        ta = tb = None
        if self.only_region.isChecked():
            reg = self.host.selected_region()
            if reg is None:
                _MB.information(self, "Evocados", "No hay región seleccionada.")
                return
            ta, tb = reg.t_start, reg.t_end
        times = E.detect_events(y, rec.fs, rec.t0, self.thr.value(), self.direction.currentData(),
                                self.dead.value() / 1000.0, ta, tb)
        self.host.remove_markers(lambda m: m.kind == "evento" and m.origin == "automatico" and (
            ta is None or ta <= m.time <= tb))
        new = [Marker(new_id("mk"), rec.id, float(t), "evento", None, "", "automatico") for t in times]
        self.host.add_markers(new)
        self.host.project.add_log("detectar_eventos", recording_id=rec.id, canal=self.det_chan.currentText(),
                                  umbral=self.thr.value(), direccion=self.direction.currentData(),
                                  tiempo_muerto_ms=self.dead.value(), n=len(new),
                                  sobre_pendiente=self.on_slope.isChecked(), ventana_pendiente=self.slopew.value())
        self._update_info()
        self.host.status(f"{len(new)} eventos detectados.")

    def average(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        try:
            cfg = self.config()
        except ValueError as e:
            _MB.warning(self, "Evocados", str(e))
            return
        events = sorted(self.host.markers_of_kind("evento"), key=lambda m: m.time)
        if not events:
            _MB.information(self, "Evocados", "No hay eventos.")
            return
        y, unit, _ = self.host.get_signal(key)
        pre = max(-min(cfg.base_start_ms, cfg.win_start_ms, 0.0), 1.0)
        post = max(cfg.win_end_ms, 1.0)
        ep = E.epochs(y, rec.fs, rec.t0, [m.time for m in events], pre, post,
                      self.reject.value() if self.reject.value() > 0 else None)
        if not ep["incluidos"]:
            _MB.information(self, "Evocados", "Ningún evento tiene la ventana completa dentro "
                                                                "del registro.")
            return
        AverageDialog(self.host, ep, cfg, unit, self.sig.currentText(), rec.fs, self).exec()

    @grouped("notas a eventos")
    def notes_to_events(self):
        rec = self.host.current_recording()
        if rec is None:
            return
        notes = self.host.markers_of_kind("nota")
        existing = {round(m.time, 9) for m in self.host.markers_of_kind("evento")}
        new = [Marker(new_id("mk"), rec.id, m.time, "evento", None, m.label, "manual", m.id)
               for m in notes if round(m.time, 9) not in existing]
        self.host.add_markers(new)
        self.host.project.add_log("notas_a_eventos", recording_id=rec.id, n=len(new))
        self._update_info()
        self.host.status(f"{len(new)} eventos creados a partir de notas.")

    @grouped("medir evocados")
    def measure(self, use_corrections: bool):
        key = self.sig.currentData()
        if key is not None:
            self._measure_signal(key, self.sig.currentText(), use_corrections, ask=True)

    @grouped("medir evocados en todas las señales")
    def measure_all(self):
        keys = [(lab, k) for lab, k, role in self.host.channel_options()
                if role == "electrofisiologia" and k.startswith("orig:")]
        if not keys:
            _MB.information(self, "Evocados", "No hay canales originales con función "
                                                                "«Electrofisiología».")
            return
        n_corr = sum(1 for m in self.host.markers_for_rec() if m.kind in OVERRIDE_KIND
                     and m.origin in ("corregido", "manual"))
        if n_corr and _MB.question(
                self, "Evocados", f"Se descartarán {n_corr} correcciones manuales de marcadores. ¿Continuar?"
        ) != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        for lab, k in keys:
            if not self._measure_signal(k, lab, False, ask=False):
                return
        self.host.status(f"Evocados medidos en {len(keys)} señales; la tabla muestra la última. "
                         "Todas se exportan juntas.")

    def _measure_signal(self, key, label, use_corrections: bool, ask: bool = True) -> bool:
        rec = self.host.current_recording()
        if rec is None:
            return False
        try:
            cfg = self.config()
        except ValueError as e:
            _MB.warning(self, "Evocados", str(e))
            return False
        events = sorted(self.host.markers_of_kind("evento"), key=lambda m: m.time)
        if not events:
            _MB.information(self, "Evocados", "No hay eventos. Detéctelos o añádalos manualmente.")
            return False
        y, unit, ch_id = self.host.get_signal(key)
        peak_kinds = set(OVERRIDE_KIND)
        existing = [m for m in self.host.markers_for_rec() if m.kind in peak_kinds and m.channel_id == ch_id]
        overrides = {}
        if use_corrections:
            for m in existing:
                if m.origin in ("corregido", "manual") and m.group:
                    overrides.setdefault(m.group, {})[OVERRIDE_KIND[m.kind]] = m.time
        else:
            n_corr = sum(1 for m in existing if m.origin in ("corregido", "manual"))
            if ask and n_corr and _MB.question(
                    self, "Evocados", f"Se descartarán {n_corr} correcciones manuales de marcadores. ¿Continuar?"
            ) != QtWidgets.QMessageBox.StandardButton.Yes:
                return False
        rows = []
        for k, ev in enumerate(events):
            r = E.measure_response(y, rec.fs, rec.t0, ev.time, cfg, unit, overrides.get(ev.id))
            row = {"n_evento": {"valor": float(k + 1), "unidad": "", "estado": "automatica", "nota": ""}}
            row.update(r)
            row["evento_id"] = ev.id
            row["etiqueta_evento"] = ev.label or ""
            rows.append(row)
        n_ov = E.mark_overlaps(rows, [ev.time for ev in events], cfg)  # M01 (E2): sin límites inventados
        if n_ov:
            self.host.status(f"{n_ov} respuesta(s) superpuesta(s): sin inicio, fin, duración ni áreas; picos pendientes.")
        # marcadores de picos/inicio/fin
        self.host.remove_markers(lambda m: m.kind in peak_kinds and m.channel_id == ch_id and (
            not use_corrections or m.origin in ("automatico",) or m.group not in overrides))
        keep = {(m.group, m.kind) for m in self.host.markers_for_rec() if m.kind in peak_kinds and m.channel_id == ch_id}
        new = []
        for row, ev in zip(rows, events):
            for kind, tkey in RESULT_TIME_KEY.items():
                if (ev.id, kind) in keep:
                    continue
                v = row.get(tkey)
                if v and v.get("valor") is not None:
                    new.append(Marker(new_id("mk"), rec.id, v["valor"], kind, ch_id, "", "automatico", ev.id))
        self.host.add_markers(new)
        from ..analysis import exclusions as X
        excl = self.host.project.results.get("exclusiones", {}).get(X.key("evocados", rec.id, label), [])
        included = X.mark(rows, excl, "t_evento_s", "evento_id")
        from ..analysis import review as RV
        rv = RV.annotate(rows, self.host.project.results.get("revision", {}).get(RV.key("evocados", rec.id, label), []),
                         "t_evento_s", "evento_id")
        summ = E.summarize(included)
        res = {"recording_id": rec.id, "senal": label, "senal_clave": key, "config": cfg.to_dict(),
               "con_correcciones": use_corrections, "fecha": now_iso(), "filas": rows, "resumen": summ,
               "n_excluidos": len(rows) - len(included), "revision": rv}
        self.host.project.results["evocados"] = res
        # clave con el id interno: dos registros con el mismo nombre no deben sobrescribirse
        res["registro"] = rec.name
        self.host.project.results.setdefault("evocados_por_senal", {})[f"{rec.id}|{label}"] = res
        self.host.project.add_log("medir_evocados", recording_id=rec.id, senal=label,
                                  config=cfg.to_dict(), n_eventos=len(rows), correcciones=len(overrides))
        self.host.show_evoked_results()
        return True


# =====================================================================
class ECGPanel(_Base):
    # el preajuste va primero: al cambiarlo se reescriben banda y refractario
    # parámetros de la especie que se muestran y editan: (atributo del panel, clave de ECGConfig, etiqueta,
    # factor de presentación, unidad, mínimo, máximo, decimales)
    SPECIES_PARAMS = (
        ("refine", "refine_s", "Refinamiento de R (semiventana)", 1000.0, "ms", 0.1, 500.0, 2),
        ("qrss", "qrs_search_s", "QRS: ventana de búsqueda", 1000.0, "ms", 1.0, 1000.0, 1),
        ("sus", "sustain_s", "QRS: pendiente baja sostenida", 1000.0, "ms", 0.1, 100.0, 2),
        ("tlp", "t_lowpass_hz", "T: pasa bajos", 1.0, "Hz", 1.0, 2000.0, 1),
        ("twin", "t_window_s", "T: búsqueda máx. tras el QRS", 1000.0, "ms", 5.0, 2000.0, 1),
        ("trr", "t_rr_frac", "T: fracción máx. del RR", 1.0, "", 0.1, 0.95, 2),
        ("psm", "p_smooth_ms", "P: media móvil", 1.0, "ms", 0.1, 100.0, 2),
        ("pwin", "p_window_s", "P: búsqueda antes del QRS", 1000.0, "ms", 5.0, 1000.0, 1),
        ("pguard", "p_guard_s", "P: margen antes del QRS", 1000.0, "ms", 0.1, 200.0, 2),
    )
    SPECIES_LABELS = (("Rata", "rata"), ("Ratón", "raton"), ("ECG humano — investigación (adulto)", "humano"))
    STATE = ("preset", "sig", "low", "high", "refr", "pol", "rel", "outl", "slope", "qtc", "ppol",
             "refine", "qrss", "sus", "tlp", "twin", "trr", "psm", "pwin", "pguard", "fidm", "nnx")
    # U01: umbrales x de NNx/pNNx (ms). «» = los de la especie confirmada; no son normas clínicas universales
    NNX_CHOICES = (("De la especie confirmada (humano 50 y 20; rata 5 y 10; ratón 5 y 6 ms)", ""),
                   ("5 ms", "5"), ("6 ms", "6"), ("10 ms", "10"), ("5 y 10 ms", "5,10"), ("5 y 6 ms", "5,6"),
                   ("20 ms", "20"), ("50 ms", "50"), ("50 y 20 ms", "50,20"))
    FID_METHODS = (("Método base de la especie", ""), ("Tangente de máxima pendiente", "tangente"),
                   ("Trapecio (Vázquez-Seisdedos 2011)", "trapecio"))

    def __init__(self, host):
        super().__init__(host)
        L = self.lay
        # E110 (rediseño, fase B): pasos en lista, con su estado (✓ hecho, ⚠ pendiente) en lugar de un párrafo
        flow = QtWidgets.QLabel()
        flow.setWordWrap(True)
        flow.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.flow = flow
        self.update_steps({})
        L.addWidget(flow)
        # E110 (rediseño, fase B): medidas del latido elegido aquí, no escritas sobre el trazo
        from .beat_card import BeatCard
        self.beat_card = BeatCard(host)
        L.addWidget(self.beat_card)
        gs = QtWidgets.QGroupBox("2. Especie y parámetros base")
        fs_ = QtWidgets.QFormLayout(gs)
        self.preset = _combo(self.SPECIES_LABELS)
        self.preset.setToolTip("Carga los parámetros base de la especie (detección de R, QRS, T y P). Todos se pueden "
                               "ajustar después. Cambiar de especie no modifica los resultados ya calculados: se "
                               "aplica al pulsar «Calcular» o «Detectar R».")
        self.preset.currentIndexChanged.connect(self._apply_preset)
        self.preset.activated.connect(self._species_changed_by_user)
        fs_.addRow("Especie:", self.preset)
        self.adj_lbl = QtWidgets.QLabel()
        self.adj_lbl.setWordWrap(True)
        fs_.addRow(self.adj_lbl)
        self.box_species = QtWidgets.QGroupBox("Ajustar parámetros de la especie")
        self.box_species.setCheckable(True)
        self.box_species.setChecked(False)
        fp = QtWidgets.QFormLayout(self.box_species)
        inner = QtWidgets.QWidget()
        fpi = QtWidgets.QFormLayout(inner)
        fpi.setContentsMargins(0, 0, 0, 0)
        for attr, _k, lab, _f, unit, lo, hi, dec in self.SPECIES_PARAMS:
            w = _dspin(lo, hi, lo, dec, unit)
            w.valueChanged.connect(self._update_adjusted)
            setattr(self, attr, w)
            fpi.addRow(lab + ":", w)
        fp.addRow(inner)
        self.box_species.toggled.connect(inner.setVisible)
        inner.setVisible(False)
        brst = QtWidgets.QPushButton("Restablecer los valores base de la especie")
        brst.clicked.connect(self._apply_preset)
        fpi.addRow(brst)
        fs_.addRow(self.box_species)
        L.addWidget(gs)
        g = QtWidgets.QGroupBox("3. Detección de picos R")
        f = QtWidgets.QFormLayout(g)
        self.sig = QtWidgets.QComboBox()
        f.addRow("Canal ECG:", self.sig)
        self.sig_src = QtWidgets.QLabel()
        self.sig_src.setWordWrap(True)
        self.sig_src.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        f.addRow("Se mide sobre:", self.sig_src)
        self.sig.currentIndexChanged.connect(self._update_source_label)
        self.low = _dspin(0.0, 1e4, 10.0, 2, "Hz")
        self.high = _dspin(0.1, 1e5, 60.0, 2, "Hz")
        f.addRow("Banda de detección, inferior:", self.low)
        f.addRow("Banda de detección, superior:", self.high)
        self.refr = _dspin(1.0, 5000.0, 80.0, 1, "ms")
        f.addRow("Periodo refractario:", self.refr)
        self.pol = _combo([("Automática", "auto"), ("Positiva", "positiva"), ("Negativa", "negativa")])
        f.addRow("Polaridad de R:", self.pol)
        self.rel = _dspin(0.01, 1.0, 0.4, 2)
        f.addRow("Umbral relativo (×p99,5):", self.rel)
        self.outl = _dspin(1.0, 100.0, 20.0, 1, "%")
        f.addRow("RR atípico si difiere >", self.outl)
        b = QtWidgets.QPushButton("Detectar R")
        b.clicked.connect(self.detect)
        f.addRow(b)
        bl = QtWidgets.QPushButton("Usar los R de otra derivación…")
        bl.setToolTip("Copia los picos R de otra derivación de este registro (por ejemplo, la principal) a esta: los "
                      "latidos son los mismos en todas las derivaciones y así los intervalos se miden latido a latido. "
                      "Los fiduciales se buscan después en esta derivación.")
        bl.clicked.connect(lambda: self.use_r_from())
        f.addRow(bl)
        L.addWidget(g)
        g2 = QtWidgets.QGroupBox("3–6. Ondas, intervalos, revisión y exportación")
        f2 = QtWidgets.QFormLayout(g2)
        self.slope = _dspin(0.01, 0.9, 0.10, 2)
        f2.addRow("QRS: fracción de pendiente máx.:", self.slope)
        bq = QtWidgets.QPushButton("QRS asistido (inicio/fin)")
        bq.clicked.connect(self.qrs)
        f2.addRow(bq)
        self.fidm = _combo(self.FID_METHODS)
        self.fidm.setToolTip("Cómo se sitúan el fin de T y el inicio de P. Base: trapecio en humano y tangente en rata "
                             "y ratón. Tangente: cruce con la basal de la tangente de máxima pendiente (marca el fin "
                             "de T antes y el inicio de P después que un anotador humano en la QT Database). "
                             "Trapecio: punto de máxima área del trapecio tras la máxima pendiente. Los proyectos "
                             "guardados antes de 0.6.0 se abren con la tangente para reproducir sus resultados.")
        self.fidm.currentIndexChanged.connect(self._update_adjusted)
        f2.addRow("Fin de T e inicio de P:", self.fidm)
        bt = QtWidgets.QPushButton("Onda T asistida (pico y fin)")
        bt.setToolTip("Pico T = máxima |x − basal| tras el QRS; fin de T según el método elegido arriba. Siempre "
                      "pendiente de revisión; criterio desarrollado para ECG humano y no consensuado en roedores.")
        bt.clicked.connect(self.twave)
        f2.addRow(bt)
        bpw = QtWidgets.QPushButton("Inicio de P asistido")
        bpw.setToolTip("Pico P = máxima |x − basal| antes del QRS; inicio según el método elegido arriba, sobre la "
                       "rama ascendente. Siempre pendiente de revisión. Sin onda P distinguible (|P| < 5·σ del ruido "
                       "o máximo en el borde) → no disponible.")
        bpw.clicked.connect(self.pwave)
        f2.addRow(bpw)
        self.ppol = _combo([("Automática (mayor |deflexión|)", "auto"), ("Positiva", "positiva"),
                            ("Negativa", "negativa")])
        self.ppol.setToolTip("Qué deflexión previa al QRS se toma como onda P. En modo automático el criterio puede "
                             "alternar entre una deflexión positiva y otra negativa según el latido (ocurrió en el ECG "
                             "real de rata evaluado en N02); fijarla es una decisión del usuario.")
        f2.addRow("Polaridad de P:", self.ppol)
        self.qtc = _combo([(("Sin QTc" if k == "ninguna" else f"QTc {k}: {v[0]}"), k)
                           for k, v in G.QTC_FORMULAS.items()])
        self.qtc.setToolTip("La fórmula de corrección depende de la especie y del protocolo; ninguna es universal. "
                            "Cada valor exportado lleva la fórmula, su referencia y la advertencia correspondiente.")
        f2.addRow("Corrección QT:", self.qtc)
        self.nnx = _combo(list(self.NNX_CHOICES))
        self.nnx.setToolTip("NNx = pares de intervalos NN consecutivos cuya diferencia es estrictamente mayor que x ms; "
                            "pNNx = NNx / pares elegibles × 100. Por defecto, x según la especie confirmada (sin "
                            "especie confirmada no se calcula). Los umbrales son de investigación, no normas "
                            "clínicas. Definición completa en el manual (U01).")
        f2.addRow("Umbral NNx/pNNx:", self.nnx)
        bavg = QtWidgets.QPushButton("Promedio de latidos y calidad…")
        bavg.setToolTip("Alinea los latidos en R (excluye los de RR atípico), calcula la plantilla media ± DE y la "
                        "correlación de cada latido con ella.")
        bavg.clicked.connect(self.beat_average)
        f2.addRow(bavg)
        self.auto = QtWidgets.QCheckBox("Recalcular intervalos al corregir un marcador")
        self.auto.setChecked(True)
        f2.addRow(self.auto)
        from .widgets import ecg_help_text
        bi = QtWidgets.QPushButton("Calcular RR, FC e intervalos")
        bi.setToolTip("Calcula, latido a latido:\n" + ecg_help_text())
        bi.clicked.connect(self.compute)
        f2.addRow(bi)
        ball = QtWidgets.QPushButton("Detectar R y calcular en todos los registros")
        ball.setToolTip("Repite la detección de R y el cálculo en cada registro (bloque), buscando el canal por nombre.")
        ball.clicked.connect(lambda: self.host.run_on_all_recordings("ecg"))
        f2.addRow(ball)
        btq = QtWidgets.QPushButton("Ver TQ sobre la onda")
        btq.setToolTip("Selecciona el primer latido con TQ, muestra la capa «Intervalo TQ» y abre la vista "
                       "detallada, donde se arrastran el fin de T y el inicio del QRS siguiente.")
        btq.clicked.connect(lambda: self.host.show_tq())
        f2.addRow(btq)
        bx = QtWidgets.QPushButton("Exportar resultados de ECG (Excel, CSV, TXT)…")
        bx.clicked.connect(lambda: self.host.export_center("ecg"))
        f2.addRow(bx)
        nav = QtWidgets.QHBoxLayout()
        bp = QtWidgets.QPushButton("◀ RR atípico anterior")
        rr_tip = ("Solo latidos con RR atípico; visitarlos no los marca como revisados. El resto de lo pendiente "
                  "se revisa en la Bandeja de revisión (Ctrl+Shift+D).")
        bp.setToolTip(f"Ctrl+←. {rr_tip}")
        bp.clicked.connect(lambda: self.host.goto_review(-1))
        bn = QtWidgets.QPushButton("RR atípico siguiente ▶")
        bn.setToolTip(f"Ctrl+→. {rr_tip}")
        bn.clicked.connect(lambda: self.host.goto_review(+1))
        nav.addWidget(bp)
        nav.addWidget(bn)
        f2.addRow(nav)
        L.addWidget(g2)
        info = QtWidgets.QLabel(
            "<small>R: automático (revíselo). Arrastre un R para corregirlo; clic derecho para eliminarlo; "
            "añada R faltantes con la herramienta Marcador (tipo «R»).<br>QRS asistido: siempre "
            "<i>pendiente de revisión</i>.<br>PR/PQ, QT, Tp–Te y TQ se calculan solo si existen los "
            "marcadores necesarios (P_inicio, QRS_inicio, T_pico, T_fin). Pueden proponerse de forma asistida "
            "(pendiente de revisión) o colocarse a mano. Sin marcador → no disponible.<br>"
            "Marcadores: discontinuo = automático o asistido (pendiente; automático no es validado); continuo = "
            "puesto o corregido a mano. Su tooltip dice si se copió del promedio o se ajustó al latido "
            "(ajustado no garantiza exactitud).</small>")
        info.setWordWrap(True)
        info.setToolTip(ecg_help_text())
        L.addWidget(info)
        self.help_lbl = QtWidgets.QLabel("<small>ⓘ <u>Qué mide cada variable</u> (pase el ratón aquí)</small>")
        self.help_lbl.setToolTip(ecg_help_text())
        L.addWidget(self.help_lbl)
        # listas con textos largos (QTc, método de fin de T): sin esto obligan a desplazar el panel en horizontal
        # en pantallas de 1366 px; al abrirlas se ve el texto completo
        for cb in self.findChildren(QtWidgets.QComboBox):
            cb.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(10)
        # en paneles estrechos, el campo pasa debajo de su etiqueta en lugar de forzar desplazamiento horizontal
        for fl in self.findChildren(QtWidgets.QFormLayout):
            fl.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        # la lista de especie puede quedar estrecha: el nombre completo queda siempre en su tooltip
        base_tip = self.preset.toolTip()

        def _species_tip(*_):
            self.preset.setToolTip(f"Especie seleccionada: {self.preset.currentText()}\n\n{base_tip}")
        self.preset.currentIndexChanged.connect(_species_tip)
        _species_tip()
        L.addStretch(1)
        for w in (self.low, self.high, self.refr):
            w.valueChanged.connect(self._update_adjusted)
        self._apply_preset()

    def refresh_channels(self):
        self._fill_signal_combo(self.sig, "ecg")
        self._update_source_label()

    def _update_source_label(self, *_):
        """Indica si «Canal ECG:» es la señal original o un canal derivado y, si lo es, con qué operaciones.
        Solo informa: no cambia el canal elegido ni el cálculo."""
        key = self.sig.currentData()
        if not key:
            self.sig_src.setText("")
            self.sig_src.setToolTip("")
            return
        kind, cid = str(key).split(":", 1)
        if kind == "orig":
            self.sig_src.setText("<b>Señal original importada</b>, sin transformaciones adicionales de Señalidor.")
            self.sig_src.setToolTip("Las mediciones del panel ECG se calculan sobre el canal tal como se importó. "
                                    "El equipo de adquisición pudo haber filtrado la señal antes de exportarla.")
            return
        d = next((d for d in self.host.project.derived if d.id == cid), None)
        if d is None:
            self.sig_src.setText("<b>Canal derivado</b> (no se encontró su definición).")
            self.sig_src.setToolTip("")
            return
        from ..core.compute import describe_operations
        from ..dsp.transforms import OPERATIONS
        steps = []
        for o in d.operations:
            label = OPERATIONS[o.kind].label if o.kind in OPERATIONS else o.kind
            ps = ", ".join(f"{k} = {v:g}" if isinstance(v, float) else f"{k} = {v}"
                           for k, v in o.params.items() if k != "t0")
            steps.append(f"{label}" + (f" ({ps})" if ps else ""))
        src = self.host.current_recording()
        try:
            src_name = src.channel(d.source_channel_id).name
        except (AttributeError, KeyError):
            src_name = d.source_channel_id
        self.sig_src.setText(
            f"<b>⚠ Canal derivado</b> de «{src_name}»: las mediciones usan la señal transformada.<br>"
            + "<br>".join(f"{i}. {s}" for i, s in enumerate(steps, 1)))
        self.sig_src.setToolTip("Operaciones aplicadas, en orden: " + describe_operations(d))

    def _apply_preset(self):
        """Carga todos los parámetros base de la especie elegida (los ajustes del usuario se pierden)."""
        sp = self.preset.currentData()
        p = G.species_defaults(sp)
        widgets = [self.low, self.high, self.refr] + [getattr(self, a) for a, *_ in self.SPECIES_PARAMS]
        for w in widgets:
            w.blockSignals(True)
        self.low.setValue(p["low_hz"])
        self.high.setValue(p["high_hz"])
        self.refr.setValue(p["refractory_s"] * 1000)
        for attr, k, _lab, fac, *_ in self.SPECIES_PARAMS:
            getattr(self, attr).setValue(p[k] * fac)
        for w in widgets:
            w.blockSignals(False)
        if hasattr(self, "fidm"):
            self.fidm.blockSignals(True)
            self.fidm.setCurrentIndex(0)  # método base de la especie
            self.fidm.blockSignals(False)
        if hasattr(self, "qtc"):
            # corrección QT por defecto de la especie (G.QTC_DEFAULT); se puede cambiar y queda registrada
            i = self.qtc.findData(G.QTC_DEFAULT.get(sp, "ninguna"))
            if i >= 0:
                self.qtc.setCurrentIndex(i)
        self._update_adjusted()

    def _species_changed_by_user(self, *_):
        if (self.host.active_result("ecg") or {}).get("filas"):
            self.host.status("Especie cambiada: parámetros base cargados. Los resultados ya calculados no cambian "
                             "hasta que pulse «Calcular RR, FC e intervalos» o «Detectar R».", 15000)

    def _update_adjusted(self, *_):
        if not hasattr(self, "pguard") or not hasattr(self, "slope"):
            return  # aún construyendo el panel
        cfg = self.config()
        adj = G.adjusted_parameters(cfg)
        sp = self.preset.currentData()
        name = dict((d, l) for l, d in self.SPECIES_LABELS)[sp]
        if cfg.t_method() != G.T_END_METHOD.get(sp, "tangente"):
            adj = dict(adj, **{f"fin de T e inicio de P: {cfg.t_method()} (base: {G.T_END_METHOD.get(sp)})": None})
        if adj:
            self.adj_lbl.setText(f"<small>Base: <b>{name}</b> · <b>{len(adj)} parámetro(s) ajustado(s)</b>: "
                                 + ", ".join(adj) + ". Se registran en el resultado y en la exportación.</small>")
        else:
            self.adj_lbl.setText(f"<small>Base: <b>{name}</b> · valores base sin ajustar. Son valores por defecto "
                                 "del programa, no validados para ninguna preparación.</small>")

    def config(self) -> G.ECGConfig:
        sp = self.preset.currentData()
        p = dict(G.PRESETS[sp])
        p.update(low_hz=self.low.value(), high_hz=self.high.value(), refractory_s=self.refr.value() / 1000)
        extra = {}
        if hasattr(self, "pguard"):
            for attr, k, _lab, fac, *_ in self.SPECIES_PARAMS:
                v = getattr(self, attr).value() / fac
                if k in p:
                    p[k] = v
                else:
                    extra[k] = v
        if hasattr(self, "fidm") and self.fidm.currentData():
            extra["t_end_method"] = extra["p_onset_method"] = self.fidm.currentData()
        return G.ECGConfig(preset=sp, polarity=self.pol.currentData(),
                           rel_threshold=self.rel.value(), rr_outlier_pct=self.outl.value(),
                           slope_frac=self.slope.value(), **p, **extra)

    def set_state(self, state: dict):
        state = dict(state or {})
        if state and "fidm" not in state:
            # proyecto anterior a 0.6.0: se abre con el método de entonces (la tangente) para reproducir sus
            # resultados al recalcular; el usuario puede cambiarlo
            state["fidm"] = "tangente"
        super().set_state(state)

    def species_guard(self, rec, enforce: bool = True, preset: str | None = None) -> str | None:
        """Preajuste del panel frente a la especie confirmada del registro (metadatos o perfil activo; N06, P0).

        enforce=True (acciones que crean marcadores: detectar R, QRS, P, T, plantilla): si no coinciden, carga los
        parámetros base de la especie confirmada y lo registra. enforce=False (recálculo de lo ya marcado): no cambia
        nada, para no alterar resultados guardados, y devuelve el aviso. Sin especie confirmada no hace nada.
        """
        from .automation import species_of
        sp, src = species_of(rec, self.host.project)
        cur = preset or self.preset.currentData()  # E101: al recalcular un resultado guardado, el preajuste de ese resultado
        if rec is None or not sp or sp == cur or self.preset.findData(sp) < 0:
            return None
        if not enforce:
            return (f"El preajuste usado ({cur}) no coincide con la especie confirmada del registro ({sp}, {src}). "
                    "Vuelva a detectar R para usar los parámetros de esa especie.")
        self.preset.setCurrentIndex(self.preset.findData(sp))  # carga los parámetros base de esa especie
        self.host.project.add_log("preajuste_ajustado_a_especie", recording_id=rec.id, antes=cur, despues=sp,
                                  origen=src)
        msg = f"Preajuste cambiado de «{cur}» a «{sp}»: la especie del registro está confirmada ({src})."
        self.host.status(msg, 15000)
        return msg

    @grouped("detectar R")
    def detect(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        y, unit, ch_id = self.host.get_signal(key)
        self.species_guard(rec)
        cfg = self.config()
        try:
            det = G.detect_r_peaks(y, rec.fs, rec.t0, cfg)
        except Exception as e:  # filtros inválidos para esta fs, etc.
            _MB.warning(self, "ECG", str(e))
            return
        # N06: aviso si el R puede estar en S (complejo negativo con onda positiva comparable) o es un QS
        det["advertencias"] = list(det["advertencias"]) + G.r_placement_review(
            y, rec.fs, det["indices"], det["polaridad"])["global"]
        # al redetectar, los fiduciales asistidos de la detección anterior quedan obsoletos
        self.host.remove_markers(lambda m: m.channel_id == ch_id and (
            (m.kind == "R" and m.origin == "automatico") or
            (m.kind in ("P_inicio", "QRS_inicio", "QRS_fin", "T_pico", "T_fin") and m.origin == "asistido")))
        manual = [m.time for m in self.host.markers_of_kind("R") if m.channel_id == ch_id]
        new = []
        for t in det["times"]:
            if manual and np.min(np.abs(np.asarray(manual) - t)) < cfg.refractory_s:
                continue
            new.append(Marker(new_id("mk"), rec.id, float(t), "R", ch_id, "", "automatico"))
        self.host.add_markers(new)
        self.host.project.results["ecg_deteccion"] = {
            "recording_id": rec.id, "senal": self.sig.currentText(), "config": cfg.to_dict(),
            "polaridad": det["polaridad"], "banda_hz": list(det["banda_hz"]), "umbral_filtrada": det["umbral_filtrada"],
            "advertencias": det["advertencias"], "n_R": len(new) + len(manual), "fecha": now_iso()}
        self.host.project.add_log("detectar_R", recording_id=rec.id, senal=self.sig.currentText(),
                                  config=cfg.to_dict(), n=len(new), polaridad=det["polaridad"])
        msg = f"{len(new)} picos R detectados (polaridad {det['polaridad']})."
        if det["advertencias"]:
            msg += " " + " ".join(det["advertencias"])
        self.host.status(msg)
        self.compute(silent=True)

    def use_r_from(self, src_ch_id: str | None = None) -> int:
        """Sustituye los R automáticos de la derivación elegida por los de otra derivación del mismo registro."""
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return 0
        _, _, ch_id = self.host.get_signal(key)
        others = [c for c in rec.channels if c.id != ch_id and self._r_markers(c.id)]
        if src_ch_id is None:
            if not others:
                _MB.information(self, "ECG", "Ninguna otra derivación de este registro tiene picos R.")
                return 0
            names = [f"{c.name}{self.host.lead_suffix(c.id)} ({len(self._r_markers(c.id))} R)" for c in others]
            princ = self.host.ecg_principal()
            cur = next((i for i, c in enumerate(others) if c.id == princ), 0)
            name, ok = QtWidgets.QInputDialog.getItem(self, "Usar los R de otra derivación", "Derivación de origen:",
                                                      names, cur, False)
            if not ok:
                return 0
            src_ch_id = others[names.index(name)].id
        src = self._r_markers(src_ch_id)
        src_name = rec.channel(src_ch_id).name
        with self.host.undo_group("R de otra derivación"):
            self.host.remove_markers(lambda m: m.channel_id == ch_id and (
                (m.kind == "R" and m.origin in ("automatico", "importado")) or
                (m.kind in ("P_inicio", "QRS_inicio", "QRS_fin", "T_pico", "T_fin") and m.origin == "asistido")))
            new = [Marker(new_id("mk"), rec.id, m.time, "R", ch_id, f"de «{src_name}»", "importado") for m in src]
            self.host.add_markers(new)
            self.host.project.add_log("R_de_otra_derivacion", recording_id=rec.id, origen=src_name,
                                      destino=self.sig.currentText(), n=len(new))
        self.host.status(f"{len(new)} R copiados de «{src_name}»: los mismos latidos en esta derivación.")
        self.compute(silent=True)
        return len(new)

    def _r_markers(self, ch_id):
        return sorted([m for m in self.host.markers_of_kind("R") if m.channel_id == ch_id], key=lambda m: m.time)

    @grouped("QRS asistido")
    def qrs(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if not rms:
            _MB.information(self, "ECG", "Primero detecte o marque los picos R.")
            return
        self.species_guard(rec)
        cfg = self.config()
        idx = [rec.index_of_time(m.time) for m in rms]
        res = G.qrs_assisted(y, rec.fs, rec.t0, idx, cfg)
        self.host.remove_markers(lambda m: m.kind in ("QRS_inicio", "QRS_fin") and m.origin == "asistido"
                                 and m.channel_id == ch_id)
        new = []
        n_na = 0
        for m, r in zip(rms, res):
            if r["estado"] == NO_DISPONIBLE:
                n_na += 1
                continue
            new.append(Marker(new_id("mk"), rec.id, r["QRS_inicio"], "QRS_inicio", ch_id, "", "asistido", m.id))
            new.append(Marker(new_id("mk"), rec.id, r["QRS_fin"], "QRS_fin", ch_id, "", "asistido", m.id))
        self.host.add_markers(new)
        self.host.project.add_log("qrs_asistido", recording_id=rec.id, n=len(new) // 2, no_disponibles=n_na,
                                  slope_frac=cfg.slope_frac)
        self.host.status(f"QRS asistido en {len(new) // 2} latidos ({n_na} no disponibles). Requiere revisión.")
        self.compute(silent=True)

    @grouped("inicio de P asistido")
    def pwave(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if not rms:
            _MB.information(self, "ECG", "Primero detecte o marque los picos R.")
            return
        self.species_guard(rec)
        cfg = self.config()
        r_times = np.array([m.time for m in rms])
        q_on = [None] * len(rms)
        prev_t_end = [None] * len(rms)
        for m in self.host.markers_for_rec():
            if m.channel_id != ch_id:
                continue
            if m.kind == "QRS_inicio":
                k = int(np.searchsorted(r_times, m.time, side="left"))  # pertenece al R siguiente
                if 0 <= k < len(rms):
                    q_on[k] = m.time
            elif m.kind == "T_fin":
                k = int(np.searchsorted(r_times, m.time, side="right"))  # limita la búsqueda del latido siguiente
                if 0 <= k < len(rms):
                    prev_t_end[k] = m.time
        have_q = all(v is not None for v in q_on)
        idx = [rec.index_of_time(m.time) for m in rms]
        res = G.p_wave_assisted(y, rec.fs, rec.t0, idx, cfg, q_on if have_q else None, prev_t_end,
                                p_polarity=self.ppol.currentData())
        self.host.remove_markers(lambda m: m.kind == "P_inicio" and m.origin == "asistido" and m.channel_id == ch_id)
        new, n_na = [], 0
        for m, r in zip(rms, res):
            if r["estado"] == NO_DISPONIBLE:
                n_na += 1
                continue
            new.append(Marker(new_id("mk"), rec.id, r["P_inicio"], "P_inicio", ch_id, "", "asistido", m.id))
        self.host.add_markers(new)
        self.host.project.add_log("onda_P_asistida", recording_id=rec.id, n=len(new), no_disponibles=n_na,
                                  qrs_de_marcadores=have_q, preset=cfg.preset, polaridad_P=self.ppol.currentData())
        self.host.status(f"Inicio de P asistido en {len(new)} latidos ({n_na} no disponibles). Requiere revisión.")
        self.compute(silent=True)

    @grouped("onda T asistida")
    def twave(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if not rms:
            _MB.information(self, "ECG", "Primero detecte o marque los picos R.")
            return
        self.species_guard(rec)
        cfg = self.config()
        # usar QRS existentes (de cualquier origen) agrupados por latido, si los hay
        by_group = {}
        for m in self.host.markers_for_rec():
            if m.channel_id == ch_id and m.kind in ("QRS_inicio", "QRS_fin") and m.group:
                by_group.setdefault(m.group, {})[m.kind] = m.time
        have = all(r.id in by_group and len(by_group[r.id]) == 2 for r in rms)
        q_on = [by_group[r.id]["QRS_inicio"] for r in rms] if have else None
        q_off = [by_group[r.id]["QRS_fin"] for r in rms] if have else None
        idx = [rec.index_of_time(m.time) for m in rms]
        res = G.t_wave_assisted(y, rec.fs, rec.t0, idx, cfg, q_on, q_off)
        self.host.remove_markers(lambda m: m.kind in ("T_pico", "T_fin") and m.origin == "asistido"
                                 and m.channel_id == ch_id)
        new, n_na = [], 0
        for m, r in zip(rms, res):
            if r["estado"] == NO_DISPONIBLE:
                n_na += 1
                continue
            new.append(Marker(new_id("mk"), rec.id, r["T_pico"], "T_pico", ch_id, "", "asistido", m.id))
            new.append(Marker(new_id("mk"), rec.id, r["T_fin"], "T_fin", ch_id, "", "asistido", m.id))
        self.host.add_markers(new)
        self.host.project.add_log("onda_T_asistida", recording_id=rec.id, n=len(new) // 2, no_disponibles=n_na,
                                  qrs_de_marcadores=have, preset=cfg.preset)
        self.host.status(f"Onda T asistida en {len(new) // 2} latidos ({n_na} no disponibles). Requiere revisión.")
        self.compute(silent=True)

    def beat_average(self):
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return None
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if len(rms) < 3:
            _MB.information(self, "ECG", "Se necesitan al menos 3 picos R.")
            return None
        rows = (self.host.active_result("ecg") or {}).get("filas", [])
        atyp = [i for i, r in enumerate(rows) if r.get("RR", {}).get("estado") == "pendiente_revision"] \
            if len(rows) == len(rms) else []
        rr_med = float(np.median(np.diff([m.time for m in rms])))
        pre_f, post_f = G.TEMPLATE_WINDOW_FRAC.get(self.preset.currentData(), (0.45, 0.45))
        q = G.beat_quality(y, rec.fs, rec.t0, [m.time for m in rms], pre_f * rr_med, exclude=atyp,
                           post_window_s=post_f * rr_med)
        self.host.project.results["ecg_promedio"] = {
            "recording_id": rec.id, "senal": self.sig.currentText(), "n_promediados": q["n"],
            "excluidos_rr_atipico": [i + 1 for i in q["excluidos_usuario"]],
            "excluidos_borde": [i + 1 for i in q["excluidos_borde"]], "r_mediana": q["r_mediana"],
            "latidos_r_bajo_0_9": [i + 1 for i, r in zip(q["incluidos"], q["r_por_latido"]) if r < 0.9]}
        self.host.project.add_log("promedio_latidos", recording_id=rec.id, n=q["n"], r_mediana=q["r_mediana"])
        # posición inicial de cada fiducial: mediana de los marcadores existentes de este canal, relativa a su R
        # (sin marcadores, el fiducial empieza desmarcado y el usuario lo coloca)
        r_times = np.array([m.time for m in rms])
        offs = {}
        for m in self.host.markers_for_rec():
            if m.channel_id == ch_id and m.kind in G.FIDUCIAL_KINDS:
                k = self._beat_index_of(r_times, m.kind, m.time)
                if 0 <= k < len(r_times):
                    offs.setdefault(m.kind, []).append((m.time - r_times[k]) * 1000.0)
        init = {k: float(np.median(v)) for k, v in offs.items() if v}
        from .tools import BeatAverageDialog
        self._avg_dialog = BeatAverageDialog(self.host, q, unit, self.sig.currentText(), self, init_offsets=init)
        self._avg_dialog.exec()
        return q

    def _beat_index_of(self, r_times, kind, t):
        """Latido al que pertenece un fiducial (misma regla que `compute`)."""
        if kind in ("P_inicio", "P_fin", "QRS_inicio"):
            return int(np.searchsorted(r_times, t, side="left"))
        return int(np.searchsorted(r_times, t, side="right")) - 1

    @grouped("fiduciales desde el promedio")
    def apply_template_fiducials(self, q, offsets, search_ms=5.0, min_r=0.8):
        """Traslada a cada latido los fiduciales fijados sobre el promedio (origen «asistido»).

        Sustituye los marcadores asistidos de esos tipos; no toca los manuales ni los corregidos:
        si un latido ya tiene un marcador del usuario de ese tipo, se respeta.
        """
        rec = self.host.current_recording()
        key = self.sig.currentData()
        if rec is None or key is None:
            return None
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if len(rms) < 2:
            return None
        r_times = np.array([m.time for m in rms])
        idx = [rec.index_of_time(m.time) for m in rms]
        flat_ref = G.FLAT_REFERENCE.get(self.preset.currentData(), "de_plantilla")
        prop = G.propagate_fiducials(y, rec.fs, rec.t0, idx, q["t_ms"], q["media"], offsets,
                                     search_ms=search_ms, min_r=min_r, template_sd=q.get("de"),
                                     flat_reference=flat_ref)
        kinds = set(offsets)
        self.host.remove_markers(lambda m: m.kind in kinds and m.origin == "asistido" and m.channel_id == ch_id)
        user = {(m.kind, self._beat_index_of(r_times, m.kind, m.time))
                for m in self.host.markers_for_rec() if m.channel_id == ch_id and m.kind in kinds}
        # N06: cada marcador dice si se AJUSTÓ a su latido (máximo de correlación) o si se COPIÓ la posición de la
        # plantilla (sin forma que comparar o sin mejora clara); las filas de compute() lo heredan
        new, summ = [], {k: {"asignados": 0, "ajustados": 0, "sin_asignar": 0, "sin_refinar": 0, "respetados": 0}
                         for k in offsets}
        for k, (m, b) in enumerate(zip(rms, prop)):
            for kind in offsets:
                v = b[kind]
                if (kind, k) in user:
                    summ[kind]["respetados"] += 1
                    continue
                if v["t"] is None:
                    summ[kind]["sin_asignar"] += 1
                    continue
                summ[kind]["asignados"] += 1
                copied = "sin refinamiento" in v["nota"]
                if copied:
                    summ[kind]["sin_refinar"] += 1
                else:
                    summ[kind]["ajustados"] += 1
                label = ("plantilla: copiado" if copied else
                         f"plantilla: ajustado {v['desplazamiento_ms']:+.1f} ms, r = {v['r']:.3f}")
                new.append(Marker(new_id("mk"), rec.id, float(v["t"]), kind, ch_id, label, "asistido", m.id))
        self.host.add_markers(new)
        self.host.project.results["ecg_plantilla_fiduciales"] = {
            "recording_id": rec.id, "senal": self.sig.currentText(), "posiciones_ms": dict(offsets),
            "ajuste_ms": search_ms, "r_minima": min_r, "n_latidos_plantilla": q["n"], "resumen": summ,
            "referencia_tramo_sin_forma": flat_ref,
            "fecha": now_iso()}
        self.host.project.add_log("fiduciales_desde_promedio", recording_id=rec.id, posiciones_ms=dict(offsets),
                                  ajuste_ms=search_ms, r_minima=min_r, resumen=summ)
        self.host.status(f"Fiduciales desde el promedio: {len(new)} marcadores asistidos. Requieren revisión.")
        self.compute(silent=True)
        return summ

    def _nnx_thresholds(self):
        txt = self.nnx.currentData() or ""
        return tuple(float(v) for v in txt.split(",") if v.strip()) or None

    def _assess_cached(self, EQ, yy, rec, preset, r_idx):
        """E101: la calidad depende solo de la señal, fs, t0, especie y posiciones de R. Si nada de eso cambió (p. ej.,
        al corregir un fiducial) se reutiliza una copia, con el mismo resultado y sin repetir el cálculo."""
        # la señal se identifica por su memoria: una vista de un archivo mapeado es otro objeto con los mismos datos
        firma = (int(yy.ctypes.data), int(yy.size), int(yy.strides[0]), float(rec.fs), float(rec.t0), preset,
                 r_idx.tobytes())
        cache = self.__dict__.setdefault("_quality_cache", [])
        for k, (arr, f, rep) in enumerate(cache):
            if f == firma:
                cache.append(cache.pop(k))
                return copy.deepcopy(rep)
        rep = EQ.assess(yy, rec.fs, rec.t0, preset, r_idx, shift_cache=self._shift_cache_for(yy, rec.fs, preset))
        cache.append((yy, firma, copy.deepcopy(rep)))
        del cache[:-4]
        return rep

    def _shift_cache_for(self, yy, fs, preset) -> dict:
        """Memoria del desplazamiento por latido de una señal y especie. Guarda `yy` para que su dirección no se reutilice."""
        key = (int(yy.ctypes.data), int(yy.size), int(yy.strides[0]), float(fs), preset)
        caches = self.__dict__.setdefault("_shift_caches", [])
        for k, (arr, f, memo) in enumerate(caches):
            if f == key:
                caches.append(caches.pop(k))
                return memo
        memo = {}
        caches.append((yy, key, memo))
        del caches[:-4]
        return memo

    STEPS = ("Importe el registro (Archivo → «Importar registro…», Ctrl+I)",
             "Elija especie y «Canal ECG:»",
             "«Detectar R» y QRS, onda T e inicio de P asistidos, o «Analizar todo» (Ctrl+R)",
             "Revise los marcadores pendientes con la «Bandeja de revisión» (Ctrl+Shift+D) y los RR atípicos "
             "(Ctrl+← / Ctrl+→)",
             "Consulte la pestaña «Resultados ECG»",
             "«Exportar resultados de ECG…»")

    def update_steps(self, state: dict):
        """E110: estado de cada paso, {n.º: (marca, nota)}; marca «ok» o «aviso». Solo presentación."""
        lines = []
        for i, txt in enumerate(self.STEPS, 1):
            mark, note = state.get(i, (None, ""))
            sym = {"ok": "✓", "aviso": "⚠"}.get(mark, f"{i}.")
            extra = f" <i>({note})</i>" if note else ""
            style = " style='color:#7a7f85'" if mark == "ok" else ""
            lines.append(f"<span{style}>{sym} {txt}{extra}</span>")
        self.flow.setText("<small><b>Flujo de trabajo:</b><br>" + "<br>".join(lines) + "</small>")

    def stored_target(self, res: dict) -> dict | None:
        """E101: lo necesario para recalcular un resultado guardado con SUS parámetros, no con los del panel.
        None si el resultado no los conserva (proyectos antiguos): entonces no se recalcula y queda el aviso."""
        import dataclasses
        try:
            names = {f.name for f in dataclasses.fields(G.ECGConfig)}
            if not res.get("config"):
                return None
            cfg = G.ECGConfig(**{k: v for k, v in (res.get("config") or {}).items() if k in names})
            pol = (res.get("hrv") or {}).get("politica") or {}
            # 1.2.0: los proyectos de 0.6–1.0 guardan la configuración pero no la fórmula QTc ni los umbrales NNx.
            # Antes no se recalculaban (el marcador aparecía sin medición); ahora esos dos se toman del panel.
            # 1.2.1: la fórmula se deduce del propio resultado (cada QTc guardado empieza por su nombre); el panel
            # solo si no se puede saber. Antes se tomaba siempre del panel y los QTc antiguos cambiaban sin aviso.
            qtc = (res.get("resumen") or {}).get("QTc_formula") or _qtc_of_rows(res.get("filas") or [])                 or self.qtc.currentData()
            th = pol["thresholds_ms"] if "thresholds_ms" in pol else self._nnx_thresholds()
            key = res.get("senal_clave") or self._key_for_label(res.get("senal"))
            if key is None:
                return None
            return {"key": key, "label": res["senal"], "cfg": cfg, "qtc": qtc,
                    "nnx": tuple(th) if th is not None else None}
        except (KeyError, TypeError, ValueError):
            return None

    def _key_for_label(self, label):
        for i in range(self.sig.count()):
            if self.sig.itemText(i) == label:
                return self.sig.itemData(i)
        return None

    def target_for_channel(self, ch_id) -> dict | None:
        """1.2.0: parámetros del panel para calcular por primera vez el canal ch_id (señal original si existe)."""
        cur = self.sig.currentData()
        keys = sorted((self.sig.itemData(i) for i in range(self.sig.count())),
                      key=lambda k: (k != cur, not str(k).startswith("orig:")))
        for k in keys:
            try:
                if self.host.get_signal(k)[2] != ch_id:
                    continue
            except Exception:  # noqa: BLE001  (señal derivada que ya no existe)
                continue
            return {"key": k, "label": self.sig.itemText(self.sig.findData(k)), "cfg": self.config(),
                    "qtc": self.qtc.currentData(), "nnx": self._nnx_thresholds()}
        return None

    def compute(self, silent=False, target: dict | None = None):
        """Calcula RR, FC e intervalos. Sin `target`, del canal y con los parámetros del panel (comportamiento de
        siempre). E101: con `target` (ver stored_target) recalcula ese resultado concreto sin leer el panel ni
        cambiar lo que la tabla está mostrando."""
        rec = self.host.current_recording()
        key = target["key"] if target else self.sig.currentData()
        if rec is None or key is None:
            return
        sig_label = target["label"] if target else self.sig.currentText()
        qtc_formula = target["qtc"] if target else self.qtc.currentData()
        y, unit, ch_id = self.host.get_signal(key)
        rms = self._r_markers(ch_id)
        if len(rms) < 2:
            if not silent:
                _MB.information(self, "ECG", "Se necesitan al menos 2 picos R.")
            return
        cfg = target["cfg"] if target else self.config()
        species_warning = self.species_guard(rec, enforce=False, preset=cfg.preset)
        from .automation import species_of
        from ..analysis import ecg_pipeline as EP
        from ..analysis import ecg_quality as EQ
        from ..analysis import exclusions as X
        from ..analysis import review as RV
        P = self.host.project
        sp, sp_src = species_of(rec, P)
        inp = EP.ECGInputs(
            rec=rec, y=y, key=key, sig_label=sig_label, ch_id=ch_id, cfg=cfg, qtc_formula=qtc_formula, r_markers=rms,
            markers=self.host.markers_for_rec(), nnx_thresholds=target["nnx"] if target else self._nnx_thresholds(),
            exclusions=P.results.get("exclusiones", {}).get(X.key("ecg", rec.id, sig_label), []),
            review=P.results.get("revision", {}).get(RV.key("ecg", rec.id, sig_label), []),
            species=sp, species_source=sp_src, species_warning=species_warning,
            quality_enabled=self.host.quality_control_enabled(),
            marker_signature=self.host.ecg_marker_signature(rec.id, ch_id),
            assess=lambda yy, fs, t0, preset, r_idx: self._assess_cached(EQ, yy, rec, preset, r_idx))
        res, bim = EP.compute_ecg(inp)
        rows = res["filas"]
        if bim and not silent:
            _MB.warning(self, "ECG", "Posiciones incoherentes entre latidos (dos grupos separados) en: "
                        + ", ".join(bim) + ".\nEl criterio asistido está tomando rasgos distintos según el latido. "
                        "Revise los marcadores o fíjelos sobre el latido promedio antes de usar estos intervalos.")
        res["registro"] = rec.name
        self.host.project.results.setdefault("ecg_por_registro", {})[f"{rec.id}|{sig_label}"] = res
        self.host.project.add_log("calcular_ecg", recording_id=rec.id, n_latidos=len(rows), senal=sig_label,
                                  **({"origen": "correccion_manual"} if target else {}))
        if target and key != self.sig.currentData():  # E101: otro canal; la tabla visible y «último cálculo» no cambian
            return
        self.host.project.results["ecg"] = res
        self.host.show_ecg_results(focus=not target)
        if not silent:  # respuesta visible al pulsar «Calcular» (antes no cambiaba nada fuera de la tabla)
            self.host.status(f"RR, FC e intervalos calculados en {len(rows)} latidos. Consulte «Resultados ECG»; "
                             "las mediciones asistidas siguen pendientes de revisión.")


def _qtc_of_rows(rows) -> str | None:
    """Fórmula QTc con la que se calculó un resultado antiguo: «ninguna» si sus filas no tienen QTc; si lo tienen, la
    que nombra su nota («Bazett: QTc = …»). None si no se puede saber."""
    if rows and not any("QTc" in r for r in rows):
        return "ninguna"
    for r in rows:
        nota = str((r.get("QTc") or {}).get("nota") or "")
        name = nota.split(":", 1)[0].strip()
        if name in G.QTC_FORMULAS:
            return name
    return None


# =====================================================================
class RegionPanel(_Base):
    STATE = ("sig", "base")

    def __init__(self, host):
        super().__init__(host)
        L = self.lay
        row = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("+ Región de análisis")
        b1.clicked.connect(lambda: self.host.new_region("analisis"))
        b2 = QtWidgets.QPushButton("+ Región basal")
        b2.clicked.connect(lambda: self.host.new_region("basal"))
        row.addWidget(b1)
        row.addWidget(b2)
        L.addLayout(row)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Tipo", "Inicio (s)", "Fin (s)", "Etiqueta"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self._edited)
        L.addWidget(self.table, 1)
        rb = QtWidgets.QHBoxLayout()
        bd = QtWidgets.QPushButton("Eliminar")
        bd.clicked.connect(self._delete)
        bz = QtWidgets.QPushButton("Ir a la región")
        bz.clicked.connect(self._goto)
        rb.addWidget(bz)
        rb.addWidget(bd)
        L.addLayout(rb)
        g = QtWidgets.QGroupBox("Medir región seleccionada")
        f = QtWidgets.QFormLayout(g)
        self.sig = QtWidgets.QComboBox()
        f.addRow("Señal:", self.sig)
        self.base = _combo([("Sin basal", "ninguna"), ("Media de la región basal", "basal")])
        f.addRow("Basal a restar (áreas, RMS):", self.base)
        bm = QtWidgets.QPushButton("Medir")
        bm.clicked.connect(self.measure)
        ba = QtWidgets.QPushButton("Medir en todas las señales visibles")
        ba.clicked.connect(lambda: self.measure(all_visible=True))
        f.addRow(bm)
        f.addRow(ba)
        L.addWidget(g)
        gc = QtWidgets.QGroupBox("Comparar evocados entre dos regiones")
        fc = QtWidgets.QFormLayout(gc)
        self.seg_a, self.seg_b = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        fc.addRow("Segmento A:", self.seg_a)
        fc.addRow("Segmento B:", self.seg_b)
        bl = QtWidgets.QPushButton("Etiquetar eventos dentro de la región seleccionada…")
        bl.setToolTip("Asigna una etiqueta (p. ej. el voltaje de estímulo de ese bloque) a todos los eventos de la "
                      "región; las mediciones y la exportación por hoja la usan para separar condiciones.")
        bl.clicked.connect(lambda: self.label_events_in_region())
        fc.addRow(bl)
        bc = QtWidgets.QPushButton("Comparar (última medición de evocados)")
        bc.setToolTip("Media, DE y n de eventos de cada segmento y diferencia B − A. Sin valores p: los eventos "
                      "de un mismo animal no son independientes.")
        bc.clicked.connect(lambda: self.compare_segments())
        fc.addRow(bc)
        L.addWidget(gc)
        self._ids = []
        self._loading = False

    def refresh_channels(self):
        self._fill_signal_combo(self.sig, "electrofisiologia")
        self.reload()

    def reload(self, select_id=None):
        self._loading = True
        regs = self.host.regions_for_rec()
        for cb in (self.seg_a, self.seg_b):
            cur_seg = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            for r in regs:
                cb.addItem(f"{r.label or r.id} [{r.t_start:.3f}–{r.t_end:.3f} s]", r.id)
            i = cb.findData(cur_seg)
            cb.setCurrentIndex(i if i >= 0 else (1 if cb is self.seg_b and len(regs) > 1 else 0))
            cb.blockSignals(False)
        cur = self.selected_id() if select_id is None else select_id
        self.table.setRowCount(len(regs))
        self._ids = [r.id for r in regs]
        for i, r in enumerate(regs):
            it = QtWidgets.QTableWidgetItem("basal" if r.kind == "basal" else "análisis")
            it.setFlags(it.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(f"{r.t_start:.6f}"))
            self.table.setItem(i, 2, QtWidgets.QTableWidgetItem(f"{r.t_end:.6f}"))
            self.table.setItem(i, 3, QtWidgets.QTableWidgetItem(r.label))
        if cur in self._ids:
            self.table.selectRow(self._ids.index(cur))
        self._loading = False

    def selected_id(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if rows and rows[0].row() < len(self._ids):
            return self._ids[rows[0].row()]
        return None

    def _edited(self, item):
        if self._loading:
            return
        rid = self._ids[item.row()]
        self.host.push_undo("editar región")
        reg = next(r for r in self.host.project.regions if r.id == rid)
        try:
            if item.column() == 1:
                reg.t_start = float(item.text().replace(",", "."))
            elif item.column() == 2:
                reg.t_end = float(item.text().replace(",", "."))
            elif item.column() == 3:
                reg.label = item.text()
        except ValueError:
            pass
        if reg.t_end < reg.t_start:
            reg.t_start, reg.t_end = reg.t_end, reg.t_start
        self.host.project.dirty = True
        self.host.update_region_view(reg)
        self.reload(select_id=rid)

    def _delete(self):
        rid = self.selected_id()
        if rid:
            self.host.delete_region(rid)

    def label_events_in_region(self, label: str | None = None, region_id=None) -> int:
        rid = region_id or self.selected_id()
        reg = next((r for r in self.host.regions_for_rec() if r.id == rid), None)
        if reg is None:
            _MB.information(self, "Etiquetar", "Seleccione una región en la lista.")
            return 0
        ids = [m.id for m in self.host.markers_of_kind("evento") if reg.t_start <= m.time <= reg.t_end]
        if not ids:
            _MB.information(self, "Etiquetar", "No hay eventos dentro de la región.")
            return 0
        n = self.host.label_markers(ids, label)
        self.host.status(f"{n} evento(s) etiquetados. Vuelva a medir para que la etiqueta aparezca en los resultados.")
        return n

    def compare_segments(self, rid_a=None, rid_b=None):
        from ..analysis.groups import compare_segments
        rec = self.host.current_recording()
        res = self.host.active_result("evocados")
        if rec is None or not res or res.get("recording_id") != rec.id:
            _MB.information(self, "Comparar", "Mida antes los evocados de este registro.")
            return None
        rid_a, rid_b = rid_a or self.seg_a.currentData(), rid_b or self.seg_b.currentData()
        regs = {r.id: r for r in self.host.regions_for_rec()}
        if rid_a not in regs or rid_b not in regs or rid_a == rid_b:
            _MB.information(self, "Comparar", "Elija dos regiones distintas.")
            return None
        a, b = regs[rid_a], regs[rid_b]
        rows = compare_segments(res["filas"], (a.t_start, a.t_end), (b.t_start, b.t_end),
                                self.host.GROUP_MEASURES)
        for r in rows:
            r["senal"] = res.get("senal", "")
            r["segmento_A"] = f"{a.label} [{a.t_start:.4f}, {a.t_end:.4f}] s"
            r["segmento_B"] = f"{b.label} [{b.t_start:.4f}, {b.t_end:.4f}] s"
        self.host.project.results["comparacion_segmentos"] = {
            "recording_id": rec.id, "filas": rows,
            "nota": "Descriptivo. Sin valores p: los eventos de un mismo animal no son independientes."}
        self.host.project.add_log("comparar_segmentos", recording_id=rec.id, a=a.to_dict(), b=b.to_dict())
        self.host.tbl_reg.set_rows(rows, ["senal", "medida", "unidad", "n_eventos_A", "media_A", "de_A",
                                          "n_eventos_B", "media_B", "de_B", "diferencia_B_menos_A",
                                          "cambio_relativo_pct"])
        self.host.res_tabs.setCurrentIndex(2)
        self.host.status("Comparación descriptiva de segmentos (sin valores p: eventos no independientes).")
        return rows

    def _goto(self):
        rid = self.selected_id()
        if rid:
            r = next(r for r in self.host.project.regions if r.id == rid)
            pad = (r.t_end - r.t_start) * 0.25
            self.host.view.set_x_range(r.t_start - pad, r.t_end + pad)

    def measure(self, all_visible=False, region_id=None):
        rec = self.host.current_recording()
        rid = region_id or self.selected_id()
        if rec is None or not rid:
            _MB.information(self, "Regiones", "Seleccione una región en la lista.")
            return
        reg = next(r for r in self.host.project.regions if r.id == rid)
        keys = self.host.visible_keys() if all_visible else [self.sig.currentData()]
        rows = self.host.project.results.setdefault("regiones", {"filas": []})["filas"]
        for key in keys:
            y, unit, ch_id = self.host.get_signal(key)
            b = None
            bnote = "ninguna"
            if self.base.currentData() == "basal":
                br = self.host.selected_region("basal")
                if br is None:
                    _MB.warning(self, "Regiones", "No hay región basal.")
                    return
                i0, i1 = rec.index_of_time(br.t_start), rec.index_of_time(br.t_end) + 1
                b = float(np.nanmean(y[i0:i1]))
                bnote = f"media de [{br.t_start:.6f}, {br.t_end:.6f}] s"
            s = E.region_stats(y, rec.fs, rec.t0, reg.t_start, reg.t_end, unit, b)
            if "error" in s:
                _MB.warning(self, "Regiones", s["error"])
                return
            # U01: registro de cada fila (la tabla acumula regiones de todos los registros)
            row = {"registro": rec.name, "recording_id": rec.id, "senal": self.host.key_label(key),
                   "region": reg.label or reg.id, "basal": bnote}
            row.update(s)
            rows.append(row)
        self.host.project.add_log("medir_region", recording_id=rec.id, region=reg.to_dict(), senales=len(keys))
        self.host.show_region_results()


# =====================================================================
class MarkerPanel(_Base):
    def __init__(self, host):
        super().__init__(host)
        L = self.lay
        self.table = QtWidgets.QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Tipo", "Latido", "Estado en ECG", "Tiempo (s)", "Origen", "Canal",
                                              "Grupo"])
        self.table.horizontalHeaderItem(1).setToolTip("Latido para el que se creó el marcador (su R); en los R, su "
                                                      "número de latido. Vacío si no consta.")
        self.table.horizontalHeaderItem(2).setToolTip("«excluido» = no se usa en ningún latido porque otro R queda "
                                                      "entre el marcador y su latido (M02). Pase el cursor para ver "
                                                      "la causa.")
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(self._goto)
        from PySide6 import QtGui
        sc = QtGui.QShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Delete), self.table)
        sc.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        sc.activated.connect(self._delete)
        self.filter = _combo([("Todos", None), ("Excluidos del cálculo ECG", self.EXCLUDED)]
                             + [(k, k) for k in MARKER_KINDS])
        self.filter.currentIndexChanged.connect(self.reload)
        fl = QtWidgets.QHBoxLayout()
        fl.addWidget(QtWidgets.QLabel("Filtrar:"))
        fl.addWidget(self.filter, 1)
        L.addLayout(fl)
        self.count_label = QtWidgets.QLabel("")
        L.addWidget(self.count_label)
        L.addWidget(self.table, 1)
        row = QtWidgets.QHBoxLayout()
        bc = QtWidgets.QPushButton("Confirmar seleccionados")
        bc.setToolTip("Marca como manuales (revisados) los marcadores seleccionados.")
        bc.clicked.connect(self._confirm)
        bd = QtWidgets.QPushButton("Eliminar seleccionados")
        bd.clicked.connect(self._delete)
        row.addWidget(bc)
        row.addWidget(bd)
        L.addLayout(row)
        L.addWidget(QtWidgets.QLabel("<small>Doble clic: ir al marcador. Línea discontinua = automático/asistido; "
                                     "continua = manual o corregido.</small>"))
        self._ids = []

    def refresh_channels(self):
        self.reload()

    def showEvent(self, e):
        super().showEvent(e)
        self.reload()  # el cálculo ECG no recarga la lista mientras está oculta

    EXCLUDED = "__excluidos_ecg__"

    def ecg_context(self) -> tuple[dict, dict]:
        """({id de marcador: número de latido}, {id: causa de exclusión}) del registro actual (P0-02).
        El latido sale del R propietario (`group`) o, en los R, de su orden; la causa, del último cálculo ECG."""
        rec = self.host.current_recording()
        if rec is None:
            return {}, {}
        beat = {}
        by_ch = {}
        for m in self.host.markers_for_rec():
            if m.kind == "R":
                by_ch.setdefault(m.channel_id, []).append(m)
        for rs in by_ch.values():
            for j, r in enumerate(sorted(rs, key=lambda m: m.time)):
                beat[r.id] = j + 1
        res = self.host.active_result("ecg") or {}
        excl = ({e["id"]: e["nota"] for e in res.get("marcadores_excluidos") or []}
                if res.get("recording_id") == rec.id else {})
        return beat, excl

    def reload(self):
        kind = self.filter.currentData()
        beat, excl = self.ecg_context()
        if kind == self.EXCLUDED:
            ms = sorted([m for m in self.host.markers_for_rec() if m.id in excl], key=lambda m: m.time)
        else:
            ms = sorted([m for m in self.host.markers_for_rec() if kind is None or m.kind == kind],
                        key=lambda m: m.time)
        total = len(ms)
        if total > 5000:
            ms = ms[:5000]
        self.count_label.setText(f"{total} marcadores" + (" (se listan los 5000 primeros; use el filtro)"
                                                          if total > 5000 else ""))
        self._ids = [m.id for m in ms]
        self._times = [m.time for m in ms]
        self._excl_ids = set(excl)
        self.table.setRowCount(len(ms))
        names = self.host.channel_names()
        for i, m in enumerate(ms):
            n_beat = beat.get(m.id if m.kind == "R" else m.group)
            state = "excluido" if m.id in excl else ""  # causa en la ayuda emergente
            for j, v in enumerate([m.kind, str(n_beat) if n_beat else "", state, f"{m.time:.6f}", m.origin,
                                   names.get(m.channel_id, "todos"), m.group[-6:]]):
                it = QtWidgets.QTableWidgetItem(v)
                if j == 2 and state:
                    it.setToolTip(excl[m.id])
                self.table.setItem(i, j, it)

    def update_row(self, m) -> bool:
        """E101: actualiza solo la fila de un marcador movido. False si hace falta reconstruir la lista: cambió el
        orden, cambiaron los marcadores excluidos o el marcador no está donde se esperaba."""
        ids, times = getattr(self, "_ids", None), getattr(self, "_times", None)
        if ids is None or times is None or len(ids) != len(times) or self.filter.currentData() == self.EXCLUDED:
            return False
        if m.id not in ids:
            return False
        i = ids.index(m.id)
        if (i > 0 and times[i - 1] > m.time) or (i + 1 < len(times) and times[i + 1] < m.time):
            return False
        res = self.host.active_result("ecg") or {}
        rec = self.host.current_recording()
        excl = ({e["id"] for e in res.get("marcadores_excluidos") or []}
                if rec is not None and res.get("recording_id") == rec.id else set())
        if excl != getattr(self, "_excl_ids", set()):
            return False
        times[i] = m.time
        self.table.setItem(i, 3, QtWidgets.QTableWidgetItem(f"{m.time:.6f}"))
        self.table.setItem(i, 4, QtWidgets.QTableWidgetItem(m.origin))
        return True

    def _selected(self):
        return [self._ids[i.row()] for i in self.table.selectionModel().selectedRows()]

    def _delete(self):
        ids = set(self._selected())
        if ids:
            self.host.delete_markers_by_user(ids)

    @grouped("confirmar marcadores")
    def _confirm(self):
        ids = set(self._selected())
        for m in self.host.project.markers:
            if m.id in ids:
                m.origin = "manual"
        self.host.project.add_log("confirmar_marcadores", n=len(ids))
        self.host.redraw_markers()

    def _goto(self, index):
        mid = self._ids[index.row()]
        m = next(m for m in self.host.project.markers if m.id == mid)
        a, b = self.host.view.x_range()
        h = (b - a) / 2
        self.host.view.set_x_range(m.time - h, m.time + h)


# =====================================================================
class AverageDialog(QtWidgets.QDialog):
    """Superposición de respuestas alineadas y su promedio (media ± DE)."""

    def __init__(self, host, ep, cfg, unit, signal_label, fs, parent=None):
        super().__init__(parent)
        import pyqtgraph as pg
        from .widgets import MeasureTable, legend_label
        self.host, self.ep, self.cfg, self.unit, self.fs = host, ep, cfg, unit, fs
        self.signal_label = signal_label
        self.setWindowTitle("Superposición y promedio de respuestas")
        self.resize(900, 640)
        lay = QtWidgets.QVBoxLayout(self)
        n, n_exc = len(ep["incluidos"]), len(ep["excluidos"])
        lay.addWidget(QtWidgets.QLabel(
            f"<b>{signal_label}</b> · {n} respuestas promediadas" +
            (f" · {n_exc} excluidas (ventana fuera del registro o con NaN)" if n_exc else "") +
            (f" · {len(ep['rechazados'])} rechazadas por amplitud (eventos n.º "
             f"{', '.join(str(k + 1) for k in ep['rechazados'])})" if ep.get("rechazados") else "") +
            " · alineación a la muestra más cercana al evento (desfase ≤ ½ muestra)"))
        pw = _themed_plot()
        pw.showGrid(x=True, y=True, alpha=0.25)
        pw.setLabel("bottom", "Tiempo desde el evento (ms)")
        pw.setLabel("left", unit)
        t = ep["t_ms"]
        mat = ep["matriz"]
        step = max(1, mat.shape[0] // 200)  # dibujar como máximo ~200 trazos
        for row in mat[::step]:
            pw.plot(t, row, pen=pg.mkPen((150, 150, 150, 90), width=1))
        if mat.shape[0] > 1:
            up = pw.plot(t, ep["media"] + ep["de"], pen=pg.mkPen((198, 40, 40, 0)))
            lo = pw.plot(t, ep["media"] - ep["de"], pen=pg.mkPen((198, 40, 40, 0)))
            pw.addItem(pg.FillBetweenItem(up, lo, brush=pg.mkBrush(198, 40, 40, 50)))
        pw.plot(t, ep["media"], pen=pg.mkPen("#b71c1c", width=2), name="media")
        pw.addItem(pg.InfiniteLine(0, angle=90, pen=pg.mkPen("#6a1b9a", style=QtCore.Qt.PenStyle.DashLine)))
        pw.addItem(pg.LinearRegionItem((cfg.win_start_ms, cfg.win_end_ms), movable=False,
                                       brush=pg.mkBrush(21, 101, 192, 25)))
        if cfg.baseline_mode == "pre_evento":
            pw.addItem(pg.LinearRegionItem((cfg.base_start_ms, cfg.base_end_ms), movable=False,
                                           brush=pg.mkBrush(46, 125, 50, 35)))
        lay.addWidget(pw, 1)
        lay.addWidget(QtWidgets.QLabel("<small>Gris: respuestas individuales · rojo: media ± DE · azul: ventana de "
                                       "respuesta · verde: basal pre-evento.</small>"))
        lay.addWidget(legend_label())
        self.table = MeasureTable()
        self.table.setMaximumHeight(90)
        lay.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        bm = QtWidgets.QPushButton("Medir el promedio")
        bm.clicked.connect(self.measure)
        be = QtWidgets.QPushButton("Exportar promedio (CSV)…")
        be.clicked.connect(self.export)
        bc = QtWidgets.QPushButton("Cerrar")
        bc.clicked.connect(self.accept)
        row.addWidget(bm)
        row.addWidget(be)
        row.addStretch(1)
        row.addWidget(bc)
        lay.addLayout(row)

    def measure(self):
        cfg = self.cfg
        if cfg.baseline_mode == "region":
            _MB.information(self, "Promedio", "Con basal por región, el promedio se mide con "
                                                                "basal pre-evento según la ventana indicada.")
            cfg = E.EvokedConfig(**{**cfg.to_dict(), "baseline_mode": "pre_evento", "base_region": None})
        t0 = self.ep["t_ms"][0] / 1000.0
        r = E.measure_response(self.ep["media"], self.fs, t0, 0.0, cfg, self.unit)
        row = {"n_respuestas": {"valor": float(len(self.ep["incluidos"])), "unidad": "", "estado": "automatica",
                                "nota": "media de respuestas alineadas"}}
        row.update({k: v for k, v in r.items() if not k.startswith("t_") or k == "t_evento_s"})
        row.pop("t_evento_s", None)
        self.table.set_rows([row])
        self.host.project.results["evocados_promedio"] = {
            "senal": self.signal_label, "config": cfg.to_dict(), "fecha": now_iso(), "filas": [row],
            # U01: registro del promedio (para no mezclarlo con otro registro al exportar)
            "recording_id": getattr(self.host.current_recording(), "id", None),
            "eventos_incluidos": len(self.ep["incluidos"]), "eventos_excluidos": len(self.ep["excluidos"]),
            "eventos_rechazados_n": [k + 1 for k in self.ep.get("rechazados", [])]}
        self.host.project.add_log("medir_promedio_evocados", senal=self.signal_label,
                                  n=len(self.ep["incluidos"]), config=cfg.to_dict())

    def export(self):
        import os
        from ..io.export import export_channels
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar promedio", os.path.expanduser("~"),
                                                        "CSV (*.csv)")
        if not path:
            return
        cols = {"media": self.ep["media"], "de": self.ep["de"]}
        export_channels(path, self.ep["t_ms"] / 1000.0, cols, {"media": self.unit, "de": self.unit},
                        {"senal": self.signal_label, "n_respuestas": len(self.ep["incluidos"]),
                         "tiempo": "relativo al evento (s)"})
        self.host.status(f"Promedio exportado: {path}")
