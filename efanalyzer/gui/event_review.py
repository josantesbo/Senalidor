"""Revisión de eventos: anotaciones de medición sobre la onda, vínculo tabla ↔ gráfica, vista detallada del
evento con corrección de puntos, y estados de revisión.

- Al elegir una fila de evocados o ECG, la gráfica va al evento y dibuja cómo se obtuvo cada valor.
- Al hacer clic sobre la gráfica (sin la herramienta de marcadores), se selecciona la fila del evento.
- La vista detallada muestra señal medida, original (si la medida es de un derivado), basal, anotaciones,
  valores con unidad, estado y criterio; permite arrastrar picos y límites y recalcula sin tocar el original.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import overlay as O
from ..analysis import review as RV
from ..analysis.nomenclature import display_name
from ..core.model import Marker, new_id, now_iso

_TIME_KEY = {"evocados": "t_evento_s", "ecg": "t_R"}
_ID_KEY = {"evocados": "evento_id", "ecg": None}
# puntos corregibles en la vista detallada: tipo de marcador → clave de tiempo de la fila
EDITABLE = (("pico_positivo", "t_pico_positivo_s"), ("pico_negativo", "t_pico_negativo_s"),
            ("inicio_respuesta", "t_inicio_respuesta_s"), ("fin_respuesta", "t_fin_respuesta_s"))
DETAIL_KEYS_EV = ("t_evento_s", "basal", "de_basal", "pico_positivo", "latencia_pico_positivo", "pico_negativo",
                  "latencia_pico_negativo", "pico_a_pico", "duracion_entre_picos", "inicio_respuesta", "fin_respuesta",
                  "duracion_respuesta", "duracion_fase_positiva", "duracion_fase_negativa", "area_neta",
                  "area_absoluta", "area_positiva", "area_negativa", "velocidad_despolarizacion",
                  "velocidad_repolarizacion", "relacion_senal_ruido")
NEXT_QRS = "QRS_inicio (siguiente)"
DETAIL_KEYS_ECG = ("t_R", "RR", "FC", "PR_PQ", "segmento_PR_PQ", "QRS", "QT", "QTc", "Tp_Te", "TQ")


def _settings():
    from .main_window import settings
    return settings()


class EventReviewMixin:
    """Mixin de MainWindow (necesita view, tbl_ev, tbl_ecg, project, evoked, ecg)."""

    # ------------------------------------------------------------ preparación
    def _init_event_review(self):
        self._nav_from_plot = False
        self._detail = None
        vis = dict(O.DEFAULT_VISIBLE)
        s = _settings()
        for k in vis:
            v = s.value(f"anotaciones/{k}")
            if v is not None:
                vis[k] = str(v).lower() in ("true", "1")
        self._overlay_on = str(s.value("anotaciones/mostrar", "true")).lower() in ("true", "1")
        self.view.set_overlay_visibility(vis)
        from ..core import units as U
        self._display_units = {}
        for c in U.CLASSES:
            v = s.value(f"unidades/{c}")
            if v and str(v) in U.CHOICES[c]:
                self._display_units[c] = str(v)
        for tbl in (self.tbl_ev, self.tbl_ecg, self.tbl_reg):
            tbl.set_unit_prefs(self._display_units)
        for kind, tbl in (("evocados", self.tbl_ev), ("ecg", self.tbl_ecg)):
            tbl.currentSourceRowChanged.connect(lambda row, kind=kind: self._on_result_row(kind, row))

    def _build_overlay_menu(self, vmenu: QtWidgets.QMenu):
        m = vmenu.addMenu("Anotaciones de medición")
        self.a_overlay = self._act(m, "Mostrar anotaciones del evento seleccionado", self._toggle_overlay, "A",
                                   checkable=True, tip="Dibuja sobre la onda dónde se midió cada valor")
        self.a_overlay.blockSignals(True)
        self.a_overlay.setChecked(self._overlay_on)
        self.a_overlay.blockSignals(False)
        m.addSeparator()
        self.a_layers = {}
        for k, name, _ in O.LAYERS:
            a = self._act(m, name, lambda on, k=k: self._toggle_layer(k, on), checkable=True)
            a.blockSignals(True)
            a.setChecked(self.view.overlay_visible.get(k, True))
            a.blockSignals(False)
            self.a_layers[k] = a
            if k == O.EVOKED_LAYERS[-1][0]:
                m.addSeparator()
        m.addSeparator()
        self._act(m, "Mostrar todas las capas", lambda: self._set_all_layers(True))
        self._act(m, "Visualización limpia (solo picos)", self._clean_layers)
        self._act(vmenu, "Vista detallada del evento…", self.open_event_detail, "Ctrl+D",
                  tip="Evento ampliado con sus medidas, criterio, estado y corrección de puntos")
        self._act(vmenu, "Evento siguiente", lambda: self.step_event(+1), "Alt+Right",
                  tip="Siguiente fila de la tabla de resultados activa (respeta orden y filtros)")
        self._act(vmenu, "Evento anterior", lambda: self.step_event(-1), "Alt+Left")
        self.a_overview = self._act(vmenu, "Vista general del registro", self._toggle_overview, checkable=True,
                                    tip="Franja con el registro entero, los eventos por estado y la ventana actual")
        on = str(_settings().value("vista/general", "true")).lower() in ("true", "1")
        self.a_overview.blockSignals(True)
        self.a_overview.setChecked(on)
        self.a_overview.blockSignals(False)
        self.view.overview_enabled = on

    def _toggle_overlay(self, on: bool):
        self._overlay_on = bool(on)
        _settings().setValue("anotaciones/mostrar", self._overlay_on)
        if not on:
            self.view.set_overlay(None, None)
        else:
            self._redraw_current_overlay()

    def _toggle_overview(self, on: bool):
        self.view.overview_enabled = bool(on)
        self.view.overview.setVisible(bool(on) and bool(self.view.traces))
        _settings().setValue("vista/general", bool(on))

    def _toggle_layer(self, k: str, on: bool):
        vis = dict(self.view.overlay_visible or O.DEFAULT_VISIBLE)
        vis[k] = bool(on)
        _settings().setValue(f"anotaciones/{k}", bool(on))
        self.view.set_overlay_visibility(vis)
        if self._detail is not None:
            self._detail.refresh()

    def _set_all_layers(self, on: bool, only=None):
        for k, a in self.a_layers.items():
            a.setChecked(on if only is None else (k in only))

    def _clean_layers(self):
        self._set_all_layers(False, only=("picos", "ecg_ondas"))

    def show_tq(self) -> int | None:
        """Lleva al primer latido con TQ (o al seleccionado, si lo tiene): capa TQ visible y vista detallada."""
        res = self.active_result("ecg")
        rows = (res or {}).get("filas") or []
        if not rows:
            self.status("Primero detecte R y calcule los intervalos del ECG.")
            return None
        cur = self.tbl_ecg.current_source_row()
        withtq = [i for i, r in enumerate(rows) if (r.get("TQ") or {}).get("valor") is not None]
        if not withtq:
            self.status("Ningún latido tiene TQ: hacen falta el fin de T y el inicio del QRS siguiente "
                        "(onda T y QRS asistidos, o marcadores).", 15000)
            return None
        i = cur if cur in withtq else withtq[0]
        if "ecg_tq" in self.a_layers and not self.a_layers["ecg_tq"].isChecked():
            self.a_layers["ecg_tq"].setChecked(True)
        if not self.a_overlay.isChecked():
            self.a_overlay.setChecked(True)
        self.dock_res.show()
        self.res_tabs.setCurrentIndex(1)
        self.tbl_ecg.selectRow(i)
        self.open_event_detail()
        return i

    # ------------------------------------------------------------ contexto de una fila
    def result_context(self, kind: str):
        """(res, rec, y, clave, unidad, id_canal) de la última medición de ese tipo, si es del registro actual."""
        res = self.active_result(kind)  # P02: del registro y canal activos
        rec = self.current_recording()
        if not res or rec is None or res.get("recording_id") != rec.id:
            return None
        key = res.get("senal_clave")
        opts = {k for _, k, _ in self.channel_options()}
        if key not in opts:
            key = next((k for lab, k, _ in self.channel_options() if lab == res.get("senal")), None)
        if key is None:
            return None
        try:
            y, unit, ch_id = self.get_signal(key)
        except (KeyError, StopIteration):
            return None
        return res, rec, y, key, unit, ch_id

    def overlay_for(self, kind: str, row: int) -> tuple[str, list] | None:
        ctx = self.result_context(kind)
        if ctx is None:
            return None
        res, rec, y, key, unit, ch_id = ctx
        rows = res["filas"]
        if not 0 <= row < len(rows):
            return None
        fmt = self.format_value
        if kind == "evocados":
            names = {k: display_name(k) for k in rows[row]}
            prims = O.evoked_overlay(rows[row], res["config"], y, rec.fs, rec.t0, fmt=fmt, names=names)
        else:
            r_times = [(r.get("t_R") or {}).get("valor") for r in rows]
            fid = O.beat_fiducials([(m.kind, m.time, m.group) for m in self.markers_for_rec() if m.channel_id == ch_id],
                                   [t for t in r_times if t is not None], self._ecg_r_ids(ch_id, r_times))
            prev = r_times[row - 1] if row > 0 else None
            nxt = fid[row + 1].get("QRS_inicio") if row + 1 < len(fid) else None
            prims = O.ecg_overlay(rows[row], fid[row] if row < len(fid) else {}, y, rec.fs, rec.t0,
                                  t_prev_r=prev, fmt=fmt, t_next_qrs_on=nxt)
        return key, prims

    def format_value(self, value, unit: str) -> str:
        """Valor con su unidad, en las unidades de visualización elegidas."""
        from ..core import units as U
        if value is None:
            return "—"
        v, u = U.to_display(value, unit, self.display_units())
        return U.fmt(v, u)

    def display_units(self) -> dict:
        return getattr(self, "_display_units", {}) or {}

    def set_display_units(self, prefs: dict):
        from ..core import units as U
        self._display_units = {c: u for c, u in (prefs or {}).items() if c in U.CHOICES and u in U.CHOICES[c]}
        s = _settings()
        for c in U.CLASSES:
            s.setValue(f"unidades/{c}", self._display_units.get(c, ""))
        for tbl in (self.tbl_ev, self.tbl_ecg, self.tbl_reg):
            tbl.set_unit_prefs(self._display_units)
        self.refresh_view()
        self._redraw_current_overlay()
        if self._detail is not None:
            self._detail.refresh()
        self.project.add_log("unidades_de_presentacion", **{c: u for c, u in self._display_units.items()})

    def edit_display_units(self):
        from ..core import units as U
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Unidades de presentación")
        lay = QtWidgets.QVBoxLayout(dlg)
        lab = QtWidgets.QLabel("Cambian cómo se muestran los valores en tablas, anotaciones y vista detallada, y en las "
                               "exportaciones si se elige allí. Los datos y los cálculos no cambian. Solo se convierten "
                               "valores cuya unidad se reconoce (V, A, s, Hz y sus prefijos); el resto queda igual. "
                               "Los tiempos absolutos (t_…) siguen en segundos.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QtWidgets.QFormLayout()
        combos = {}
        for c in U.CLASSES:
            cb = QtWidgets.QComboBox()
            cb.addItem("(la de la medida)", "")
            for u in U.CHOICES[c]:
                cb.addItem(u, u)
            cb.setCurrentIndex(max(cb.findData(self.display_units().get(c, "")), 0))
            form.addRow(U.CLASS_LABEL[c] + ":", cb)
            combos[c] = cb
        lay.addLayout(form)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.set_display_units({c: cb.currentData() for c, cb in combos.items() if cb.currentData()})
            self.status("Unidades de presentación aplicadas.")

    def export_table_selection(self, kind: str, rows: list[int]):
        """Exporta las filas elegidas tal como se ven (columnas visibles y unidades de presentación)."""
        tbl = {"evocados": self.tbl_ev, "ecg": self.tbl_ecg}.get(kind, self.tbl_reg)
        if not rows:
            return
        from .main_window import settings as _s
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar selección", str(_s().value("ultima_carpeta", "")),
                                                        "CSV (*.csv);;Texto tabulado (*.txt)")
        if not path:
            return
        from ..io.export import write_table
        head, data = tbl.selection_table(rows)
        write_table(path, head, data, meta={"proyecto": self.project.name, "tabla": kind,
                                            "filas": len(data), "unidades_de_presentacion": self.display_units()})
        self.status(f"Selección exportada: {len(data)} filas → {path}")

    # ------------------------------------------------------------ selección
    def _on_result_row(self, kind: str, row: int):
        if row < 0:
            return
        if not self._nav_from_plot:
            if kind == "evocados":
                self._goto_event_row(row, 0)
            else:
                self._goto_ecg_row(row, 0)
        self._overlay_kind_row = (kind, row)
        self._redraw_current_overlay()
        if kind == "ecg":
            self.update_beat_card()
            self.redraw_markers(reload_panel=False)  # E110: rótulos de fiduciales solo en este latido
        if self._detail is not None and self._detail.kind == kind:
            self._detail.show_row(row)

    def selected_ecg_beat_window(self) -> tuple[float, float] | None:
        """E110: intervalo de tiempo del latido ECG elegido (de la mitad del RR anterior a la del siguiente)."""
        kr = getattr(self, "_overlay_kind_row", None)
        if not kr or kr[0] != "ecg":
            return None
        ctx = self.result_context("ecg")
        if ctx is None:
            return None
        rows = ctx[0]["filas"]
        i = kr[1]
        if not 0 <= i < len(rows):
            return None
        tr = [(r.get("t_R") or {}).get("valor") for r in rows]
        t = tr[i]
        if t is None:
            return None
        rr = ((ctx[0].get("resumen") or {}).get("rr_media_ms") or 1000.0) / 1000.0
        prev = tr[i - 1] if i > 0 and tr[i - 1] is not None else t - rr
        nxt = tr[i + 1] if i + 1 < len(tr) and tr[i + 1] is not None else t + rr
        return (t + prev) / 2.0, (t + nxt) / 2.0

    def update_beat_card(self):
        """E110: la ficha del panel ECG sigue al latido elegido; se vacía si ya no corresponde al resultado activo."""
        card = getattr(getattr(self, "ecg", None), "beat_card", None)
        if card is None:
            return
        kr = getattr(self, "_overlay_kind_row", None)
        ctx = self.result_context("ecg")
        if not kr or kr[0] != "ecg" or ctx is None:
            card.clear()
            return
        card.show_row(ctx[0], kr[1])

    def _redraw_current_overlay(self):
        kr = getattr(self, "_overlay_kind_row", None)
        if not self._overlay_on or kr is None:
            self.view.set_overlay(None, None)
            return
        got = self.overlay_for(*kr)
        if got is None:
            self.view.set_overlay(None, None)
            return
        # la vista detallada muestra todas; E110: en ECG las medidas van en la ficha del latido, no sobre el trazo
        self.view.set_overlay(got[0], got[1], labels=False if kr[0] == "ecg" else "compacto")

    def select_result_at(self, t: float, trace_key) -> bool:
        """Clic en la gráfica: selecciona la fila del evento o latido que contiene t (sin mover la vista)."""
        for kind, tbl in (("evocados", self.tbl_ev), ("ecg", self.tbl_ecg)):
            ctx = self.result_context(kind)
            if ctx is None:
                continue
            res = ctx[0]
            rows = res["filas"]
            if kind == "evocados":
                i = O.event_row_at(rows, res["config"], t)
            else:
                rr = (res.get("resumen") or {}).get("rr_media_ms") or 1000.0
                i = O.nearest_row([(r.get("t_R") or {}).get("valor") for r in rows], t, max_dist=0.5 * rr / 1000)
            if i is None:
                continue
            self._nav_from_plot = True
            try:
                self.res_tabs.setCurrentIndex(0 if kind == "evocados" else 1)
                tbl.selectRow(i)
                tbl.scroll_to_source(i)
                self._on_result_row(kind, i)
            finally:
                self._nav_from_plot = False
            name = "Evento" if kind == "evocados" else "Latido"
            self.status(f"{name} {i + 1} seleccionado en la tabla (Ctrl+D: vista detallada).")
            return True
        return False

    def current_result_row(self) -> tuple[str, int] | None:
        kind = "evocados" if self.res_tabs.currentIndex() == 0 else ("ecg" if self.res_tabs.currentIndex() == 1 else None)
        if kind is None:
            kr = getattr(self, "_overlay_kind_row", None)
            return kr
        tbl = self.tbl_ev if kind == "evocados" else self.tbl_ecg
        i = tbl.current_source_row()
        if i >= 0:
            return kind, i
        return getattr(self, "_overlay_kind_row", None)  # el último evento elegido, aunque sea de la otra tabla

    # ------------------------------------------------------------ estados de revisión
    def set_review_state(self, kind: str, rows: list[int], state: str | None):
        ctx = self.result_context(kind)
        if ctx is None or not rows:
            return
        res = ctx[0]
        k = RV.key(kind, res["recording_id"], res["senal"])
        entries = self.project.results.setdefault("revision", {}).setdefault(k, [])
        tkey, idkey = _TIME_KEY[kind], _ID_KEY[kind]
        for i in rows:
            r = res["filas"][i]
            entries = RV.set_state(entries, r[tkey]["valor"], state, r.get(idkey) if idkey else None, now_iso())
            self.project.add_log("estado_revision", tipo=kind, clave=k, t=r[tkey]["valor"], estado=state or "(sin marca)")
        self.project.results["revision"][k] = entries
        res["revision"] = RV.annotate(res["filas"], entries, tkey, idkey)
        for per in ("evocados_por_senal", "ecg_por_registro"):
            for r2 in (self.project.results.get(per) or {}).values():
                if r2 is res:
                    r2["revision"] = res["revision"]
        self.project.dirty = True
        tbl = self.tbl_ev if kind == "evocados" else self.tbl_ecg
        tbl.viewport().update()
        self.update_overview_ticks()
        self._title()
        if kind == "ecg":
            self.update_beat_card()
            if hasattr(self, "refresh_tree_status"):
                self.refresh_tree_status()
        if self._detail is not None:
            self._detail.refresh()

    REVIEW_COLORS = {RV.DETECTADO: "#78909c", RV.PENDIENTE: "#f9a825", RV.CORREGIDO: "#1e88e5",
                     RV.REVISADO: "#43a047", RV.NO_IDENTIFICABLE: "#424242", RV.RECHAZADO: "#e53935"}

    def update_overview_ticks(self):
        """Marcas de la vista general: eventos de evocados por su estado; latidos solo si no están en «detectado»."""
        ticks = []
        for kind in ("evocados", "ecg"):
            ctx = self.result_context(kind)
            if ctx is None:
                continue
            tk = _TIME_KEY[kind]
            for r in ctx[0]["filas"]:
                st = r.get("estado_revision", RV.DETECTADO)
                if kind == "ecg" and st == RV.DETECTADO:
                    continue
                t = (r.get(tk) or {}).get("valor")
                if t is not None:
                    ticks.append((t, self.REVIEW_COLORS.get(st, "#78909c")))
        if not ticks:
            rec = self.current_recording()
            if rec is not None:
                ticks = [(m.time, "#6a1b9a") for m in self.project.markers_for(rec.id) if m.kind == "evento"]
        self.view.set_overview_ticks(ticks)

    @staticmethod
    def _norm_param(v):
        if isinstance(v, (list, tuple)):
            return [EventReviewMixin._norm_param(x) for x in v]
        if isinstance(v, float):
            return round(v, 9)
        return v

    def stale_parameters(self, kind: str) -> list[str]:
        """Parámetros del panel que ya no coinciden con los que se usaron para la tabla de ese tipo."""
        ctx = self.result_context(kind)
        if ctx is None:
            return []
        try:
            cur = (self.evoked.config() if kind == "evocados" else self.ecg.config()).to_dict()
        except ValueError:  # p. ej., basal por región sin región elegida
            return []
        old = ctx[0].get("config") or {}
        return [k for k in cur if k in old and self._norm_param(cur[k]) != self._norm_param(old[k])]

    ECG_KINDS = ("R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
    STALE_TEXT = "Resultados pendientes de recalcular"

    def ecg_marker_signature(self, rec_id, ch_id) -> str:
        """Huella de los marcadores que entran en el cálculo ECG de un canal (id, tipo, tiempo, origen, propietario).
        Solo lee: no cambia el proyecto (P0-03)."""
        from ..analysis.review_trace import marker_signature
        return marker_signature(self.project.markers, rec_id, ch_id)

    def ecg_results_stale(self):
        """True si los marcadores cambiaron después del último cálculo ECG; False si coinciden; None si no hay
        tabla o la tabla es anterior a P0-03 (sin huella): entonces no se afirma nada."""
        res = self.active_result("ecg")
        if not res or "firma_marcadores" not in res or "canal_id" not in res:
            return None
        return self.ecg_marker_signature(res.get("recording_id"), res["canal_id"]) != res["firma_marcadores"]

    def _sum_ecg_stale(self, stale: bool):
        """Repite el aviso al principio del resumen ECG, que se lee mejor que la barra de la tabla."""
        base = getattr(self, "_sum_ecg_base", None)
        if base is None:
            return
        self.sum_ecg.setText((f"<b>⚠ {self.STALE_TEXT}</b> · " if stale else "") + base)

    def _schedule_stale_check(self):
        if getattr(self, "_stale_timer", None) is not None:
            self._stale_timer.start()

    def check_stale(self):
        if getattr(self, "context_bar", None) is not None:
            self.context_bar.refresh()  # L01: el estado «al día / pendiente de recalcular» también va en la barra
        if hasattr(self, "refresh_tree_status"):
            self.refresh_tree_status()  # E110: pendientes por registro en el árbol
        for kind, tbl in (("evocados", self.tbl_ev), ("ecg", self.tbl_ecg)):
            if tbl._bar is None:
                continue
            diff = self.stale_parameters(kind)
            inv = (self.active_result("ecg") or {}).get("invalidado") if kind == "ecg" else None
            if inv:  # U01: especie cambiada después del cálculo
                tbl._bar.set_warning("⚠ Resultados INVALIDADOS: " + inv["motivo"], inv["motivo"])
                self._sum_ecg_stale(True)
                continue
            if kind == "ecg" and self.ecg_results_stale():
                tbl._bar.set_warning(
                    self.STALE_TEXT + (f" · panel ≠ tabla: {', '.join(diff)}" if diff else ""),
                    "Los marcadores del ECG (R o fiduciales) cambiaron después del último cálculo: corrección, "
                    "eliminación, deshacer o rehacer. La tabla muestra los valores calculados con los marcadores "
                    "anteriores; no es una medición revisada. Pulse «Calcular RR, FC e intervalos» en el panel ECG "
                    "para actualizarla.")
                self._sum_ecg_stale(True)
                continue
            if kind == "ecg":
                self._sum_ecg_stale(False)
            tbl._bar.set_warning(
                f"panel ≠ tabla: {', '.join(diff)}" if diff else "",
                "Los parámetros del panel no son los que se usaron en esta tabla. La tabla conserva los suyos (hoja "
                "«Parámetros» al exportar); vuelva a medir si quiere aplicar los del panel. Tras el análisis automático "
                "es normal: cada canal se midió con su propia ventana.")

    def _watch_panel_params(self):
        """Comprueba (con un breve retardo) si la tabla quedó desfasada al cambiar un parámetro del panel."""
        self._stale_timer = QtCore.QTimer(self)
        self._stale_timer.setSingleShot(True)
        self._stale_timer.setInterval(300)
        self._stale_timer.timeout.connect(self.check_stale)
        for panel in (self.evoked, self.ecg):
            for w in panel.findChildren(QtWidgets.QAbstractSpinBox) + panel.findChildren(QtWidgets.QComboBox):
                sig = getattr(w, "valueChanged", None) or getattr(w, "currentIndexChanged", None)
                if sig is not None:
                    sig.connect(lambda *a: self._stale_timer.start())

    def list_events_in_region(self, a: float, b: float) -> int:
        """Filtra la tabla de resultados a los eventos (o latidos) cuyo tiempo cae en [a, b]."""
        n = 0
        for kind, tbl, tab in (("evocados", self.tbl_ev, 0), ("ecg", self.tbl_ecg, 1)):
            if self.result_context(kind) is None:
                continue
            tbl.set_time_range(_TIME_KEY[kind], a, b)
            k = len(tbl.visible_source_rows())
            if k and not n:
                self.res_tabs.setCurrentIndex(tab)
            n += k
        self.dock_res.show()
        self.status(f"{n} eventos o latidos entre {a:.4f} y {b:.4f} s. Quite el filtro con «Todas las filas» o "
                    "borrando la búsqueda.")
        return n

    def step_event(self, d: int):
        """Evento o latido siguiente/anterior en el orden visible de la tabla activa."""
        kind = "ecg" if self.res_tabs.currentIndex() == 1 else "evocados"
        if self.result_context(kind) is None:
            kind = "ecg" if kind == "evocados" else "evocados"
            if self.result_context(kind) is None:
                self.status("No hay eventos medidos en el registro activo.")
                return
        tbl = self.tbl_ev if kind == "evocados" else self.tbl_ecg
        vis = tbl.visible_source_rows()
        if not vis:
            return
        cur = tbl.current_source_row()
        if cur in vis:
            j = min(max(vis.index(cur) + d, 0), len(vis) - 1)
        else:
            j = 0 if d > 0 else len(vis) - 1
        self.res_tabs.setCurrentIndex(0 if kind == "evocados" else 1)
        tbl.selectRow(vis[j])
        name = "Evento" if kind == "evocados" else "Latido"
        self.status(f"{name} {vis[j] + 1} ({j + 1} de {len(vis)} visibles en la tabla).")

    def review_overview(self, rec_id: str | None = None) -> dict:
        """Recuento real (no probabilidades) de lo medido en un registro: por señal y en total."""
        rec_id = rec_id or self.rec_id
        out = {"senales": [], "eventos": 0, "medidos": 0, "con_pendientes": 0, "rechazados": 0, "revisados": 0,
               "no_identificables": 0, "corregidos": 0}
        for kind, per in (("evocados", self.project.results.get("evocados_por_senal") or {}),
                          ("ecg", self.project.results.get("ecg_por_registro") or {})):
            for res in per.values():
                if res.get("recording_id") != rec_id:
                    continue
                rows = res["filas"]
                main = "pico_a_pico" if kind == "evocados" else "RR"
                d = {"tipo": kind, "senal": res.get("senal", ""), "filas": len(rows),
                     "medidos": sum(1 for r in rows if (r.get(main) or {}).get("valor") is not None),
                     "con_pendientes": sum(1 for r in rows if any(isinstance(v, dict) and v.get("estado") ==
                                                                   "pendiente_revision" for v in r.values())),
                     "rechazados": sum(1 for r in rows if r.get("excluido"))}
                for st, k in ((RV.REVISADO, "revisados"), (RV.NO_IDENTIFICABLE, "no_identificables"),
                              (RV.CORREGIDO, "corregidos")):
                    d[k] = sum(1 for r in rows if r.get("estado_revision") == st)
                out["senales"].append(d)
                out["eventos"] += d["filas"]
                for k in ("medidos", "con_pendientes", "rechazados", "revisados", "no_identificables", "corregidos"):
                    out[k] += d[k]
        return out

    def review_doubtful(self):
        """Muestra solo las filas con medidas pendientes y abre la vista detallada en la primera."""
        for kind, tbl, tab in (("evocados", self.tbl_ev, 0), ("ecg", self.tbl_ecg, 1)):
            if tbl._bar is not None:
                tbl._bar.state.setCurrentIndex(tbl._bar.state.findData("con_pendientes"))  # filtra la tabla
            else:
                tbl.set_filter_state("con_pendientes")
            vis = tbl.visible_source_rows()
            if vis and self.result_context(kind) is not None:
                self.res_tabs.setCurrentIndex(tab)
                self.dock_res.show()
                tbl.selectRow(vis[0])
                self.open_event_detail()
                return True
            tbl.clear_filters()
        self.status("No hay eventos ni latidos con medidas pendientes en el registro activo.")
        return False

    def review_summary(self, kind: str) -> dict:
        ctx = self.result_context(kind)
        return dict((ctx[0].get("revision") or {})) if ctx else {}

    # ------------------------------------------------------------ corrección de un punto
    def correct_event_point(self, row: int, marker_kind: str, t: float):
        """Mueve (o crea) el marcador corregido de un punto del evento y vuelve a medir con correcciones."""
        ctx = self.result_context("evocados")
        if ctx is None:
            return
        res, rec, y, key, unit, ch_id = ctx
        r = res["filas"][row]
        ev_id = r.get("evento_id")
        if not ev_id:
            return
        t = rec.t0 + round((t - rec.t0) * rec.fs) / rec.fs
        with self.undo_group("corregir punto del evento"):
            m = next((m for m in self.project.markers if m.recording_id == rec.id and m.kind == marker_kind
                      and m.channel_id == ch_id and m.group == ev_id), None)
            if m is None:
                m = Marker(new_id("mk"), rec.id, float(t), marker_kind, ch_id, "", "manual", ev_id)
                self.add_markers([m])
                old = None
            else:
                old = m.time
                m.time = float(t)
                if m.origin in ("automatico", "asistido"):
                    m.origin = "corregido"
                self.project.dirty = True
            self.project.add_log("corregir_punto_evento", evento_id=ev_id, kind=marker_kind, de=old, a=float(t),
                                 vista="detallada")
            self.evoked._measure_signal(key, res["senal"], True, ask=False)
        self.redraw_markers()
        self.tbl_ev.selectRow(row)
        self._on_result_row("evocados", row)

    # ------------------------------------------------------------ comparar condiciones
    def condition_table(self) -> tuple[list[str], list[list]]:
        """Estadística por condición (etiqueta del evento) de la última medición de evocados del registro activo:
        solo eventos incluidos; describe eventos de un registro, no animales."""
        from ..io.xlsx_export import grouped_stats
        ctx = self.result_context("evocados")
        if ctx is None:
            return [], []
        rows = [dict(r, etiqueta_evento=r.get("etiqueta_evento") or "(sin etiqueta)") for r in ctx[0]["filas"]]
        head = ["condición", "medida", "unidad", "filas incluidas", "n con valor", "n no disponible", "n pendientes",
                "media", "DE", "mediana", "mínimo", "máximo"]
        out = []
        for r in grouped_stats(rows, ("etiqueta_evento",)):
            out.append([r[0], display_name(r[1])] + r[2:])
        return head, out

    def compare_conditions(self):
        head, rows = self.condition_table()
        if not rows:
            QtWidgets.QMessageBox.information(self, "Comparar condiciones",
                                              "No hay mediciones de evocados en el registro activo.")
            return None
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Comparar condiciones")
        dlg.resize(980, 520)
        lay = QtWidgets.QVBoxLayout(dlg)
        n_cond = len({r[0] for r in rows})
        lab = QtWidgets.QLabel(f"{n_cond} condición(es) en «{self.result_context('evocados')[0]['senal']}». Eventos "
                               "incluidos de este registro: son repeticiones en el mismo animal, no animales "
                               "independientes. Para comparar grupos use el análisis por lotes (n = animales).")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        filt = QtWidgets.QComboBox()
        meds = []
        for r in rows:
            if r[1] not in meds:
                meds.append(r[1])
        filt.addItem("Todas las medidas", "")
        for m in meds:
            filt.addItem(m, m)
        lay.addWidget(filt)
        tbl = QtWidgets.QTableWidget(0, len(head))
        tbl.setHorizontalHeaderLabels(head)
        tbl.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        tbl.setSortingEnabled(False)

        def fill():
            sel = filt.currentData()
            data = [r for r in rows if not sel or r[1] == sel]
            tbl.setRowCount(len(data))
            for i, r in enumerate(data):
                for j, v in enumerate(r):
                    txt = "—" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))
                    it = QtWidgets.QTableWidgetItem(txt)
                    if isinstance(v, (int, float)):
                        it.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                    tbl.setItem(i, j, it)
            tbl.resizeColumnsToContents()
        filt.currentIndexChanged.connect(lambda *_: fill())
        idx = filt.findData(display_name("pico_a_pico"))
        filt.setCurrentIndex(max(idx, 0))
        fill()
        lay.addWidget(tbl, 1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        self._cond_dialog = dlg
        dlg.show()
        return dlg

    # ------------------------------------------------------------ figuras para el informe
    def representative_row(self, kind: str) -> int | None:
        """Fila incluida cuya medida principal (pico a pico; RR en ECG) está más cerca de la mediana."""
        ctx = self.result_context(kind)
        if ctx is None:
            return None
        key = "pico_a_pico" if kind == "evocados" else "RR"
        cand = [(i, (r.get(key) or {}).get("valor")) for i, r in enumerate(ctx[0]["filas"]) if not r.get("excluido")]
        cand = [(i, v) for i, v in cand if v is not None]
        if not cand:
            return None
        med = float(np.median([v for _, v in cand]))
        return min(cand, key=lambda c: abs(c[1] - med))[0]

    def representative_figures(self) -> list[tuple[str, bytes]]:
        """[(pie, PNG)] del evento y del latido representativos, dibujados como en la vista detallada.

        P02-R1 (UX-FIG): del resultado del registro y canal ACTIVOS (`result_context`, resuelto por `recording_id` y
        canal), aunque el último cálculo del proyecto sea de otro registro. Antes (regla de P01) solo había figura si
        el último cálculo era del activo, y con varios registros faltaba. Sin resultado propio no hay figura (nunca
        la de otro registro); el pie dice registro, id y canal. Quien llama excluye el registro fuera del informe."""
        out = []
        for kind in ("evocados", "ecg"):
            if self.result_context(kind) is None:
                continue
            i = self.representative_row(kind)
            if i is None:
                continue
            res, rec = self.result_context(kind)[:2]
            dlg = EventDetailDialog(self)
            dlg.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            try:
                dlg.set_kind(kind)
                dlg.show()
                dlg.resize(1000, 560)
                dlg.show_row(i)
                QtWidgets.QApplication.processEvents()
                buf = QtCore.QBuffer()
                buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                dlg.plot.grab().save(buf, "PNG")
                png = bytes(buf.data())
            finally:
                dlg.close()
            name = "Evento" if kind == "evocados" else "Latido"
            measure = "pico a pico" if kind == "evocados" else "RR"
            origin = ("DATOS SINTÉTICOS (ejemplo, no un registro experimental)" if rec.source.synthetic
                      else "datos del registro importado")
            out.append((f"{name} {i + 1} de «{rec.name}» [{rec.id}], señal {res['senal']}: el de {measure} más cercano a la "
                        f"mediana de los incluidos. Anotaciones con los mismos valores de la tabla. {origin}.", png))
        return out

    def _ecg_r_ids(self, ch_id, r_times) -> list:
        """Id del marcador R de cada fila, para respetar el latido propietario de cada fiducial.

        Si los R actuales coinciden con las filas, se usan en el mismo orden que el cálculo (`ECGPanel._r_markers`):
        así dos R en el mismo instante tienen cada uno su id (P0-02). Si no coinciden (tabla anterior a un cambio de
        marcadores), se busca por tiempo, como antes."""
        ts = [t for t in r_times if t is not None]
        rms = self.ecg._r_markers(ch_id)
        if len(rms) == len(ts) and all(abs(m.time - t) <= 1e-9 for m, t in zip(rms, ts)):
            return [m.id for m in rms]
        ids = {round(m.time, 9): m.id for m in self.markers_for_rec() if m.channel_id == ch_id and m.kind == "R"}
        return [ids.get(round(t, 9), "") for t in ts]

    # ------------------------------------------------------------ corrección de un fiducial del ECG
    def beat_points(self, row: int) -> dict:
        """{tipo: tiempo} de R y de los fiduciales asignados a un latido (misma regla que el cálculo)."""
        ctx = self.result_context("ecg")
        if ctx is None:
            return {}
        res, rec, y, key, unit, ch_id = ctx
        r_times = [(r.get("t_R") or {}).get("valor") for r in res["filas"]]
        if not 0 <= row < len(r_times) or r_times[row] is None:
            return {}
        fid = O.beat_fiducials([(m.kind, m.time, m.group) for m in self.markers_for_rec() if m.channel_id == ch_id],
                               [t for t in r_times if t is not None], self._ecg_r_ids(ch_id, r_times))
        out = {"R": r_times[row]}
        if row < len(fid):
            out.update(fid[row])
        if row + 1 < len(fid) and fid[row + 1].get("QRS_inicio") is not None:
            out[NEXT_QRS] = fid[row + 1]["QRS_inicio"]  # extremo final de TQ (pertenece al latido siguiente)
        return out

    def excluded_points(self, row: int) -> list[dict]:
        """Marcadores excluidos por M02 que tocan este latido (es su propietario o el latido al que los lleva su
        tiempo), con su tiempo y origen actuales y la causa del último cálculo. Solo para mostrar (P0-03)."""
        res = self.active_result("ecg") or {}
        cur = {m.id: m for m in self.project.markers}
        out = []
        for e in res.get("marcadores_excluidos") or []:
            if row + 1 not in (e["latido_propietario"], e["latido_por_tiempo"]) or e["id"] not in cur:
                continue
            m = cur[e["id"]]
            out.append({"id": m.id, "tipo": m.kind, "t_s": m.time, "origen": m.origin,
                        "latido_propietario": e["latido_propietario"], "latido_por_tiempo": e["latido_por_tiempo"],
                        "causa": e["nota"]})
        return out

    def correct_beat_point(self, row: int, kind: str, t_old: float, t_new: float):
        """Mueve el marcador R o fiducial de un latido y recalcula los intervalos (sin tocar el original)."""
        ctx = self.result_context("ecg")
        if ctx is None:
            return
        res, rec, y, key, unit, ch_id = ctx
        if kind == NEXT_QRS:
            kind = "QRS_inicio"
        t_new = rec.t0 + round((t_new - rec.t0) * rec.fs) / rec.fs
        tol = 0.5 / rec.fs + 1e-9
        cands = [m for m in self.project.markers if m.recording_id == rec.id and m.kind == kind
                 and m.channel_id == ch_id and abs(m.time - t_old) <= tol]
        if not cands:
            self.status(f"No se encontró el marcador {kind} de este latido.")
            return
        m = min(cands, key=lambda c: abs(c.time - t_old))  # E101: el más cercano, no el primero de la lista
        self.push_marker_undo("corregir fiducial del latido", m)
        old = m.time
        m.time = float(t_new)
        if m.origin in ("automatico", "asistido"):
            m.origin = "corregido"
        self.project.dirty = True
        self.project.add_log("corregir_fiducial_latido", kind=kind, de=old, a=float(t_new), vista="detallada",
                             marker_id=m.id, recording_id=m.recording_id, canal_id=m.channel_id)
        # E101: mismo alcance que al arrastrar. Con el recálculo automático apagado, esta acción explícita sí recalcula
        target = self.ecg.stored_target(res)
        self.ecg.compute(silent=True, target=target) if target else self.ecg.compute(silent=True)
        self.redraw_markers()
        self.tbl_ecg.selectRow(row)
        self._on_result_row("ecg", row)

    # ------------------------------------------------------------ vista detallada
    def open_event_detail(self):
        cur = self.current_result_row()
        if cur is None:
            self.status("Seleccione primero un evento o un latido en la tabla de resultados.")
            return
        if self._detail is None:
            self._detail = EventDetailDialog(self)
            self._detail.finished.connect(lambda *_: setattr(self, "_detail", None))
        self._detail.set_kind(cur[0])
        self._detail.show_row(cur[1])
        self._detail.show()
        self._detail.raise_()


class EventDetailDialog(QtWidgets.QDialog):
    """Ventana redimensionable y no modal con un evento ampliado."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.kind = "evocados"
        self.row = 0
        self._lines = {}
        self._items = []
        self.setWindowTitle("Vista detallada del evento")
        self.setModal(False)
        self.resize(980, 640)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)
        lay = QtWidgets.QVBoxLayout(self)
        self.head = QtWidgets.QLabel()
        self.head.setWordWrap(True)
        self.head.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.head)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        from . import theme
        th = theme.current()
        self.plot = pg.PlotWidget()
        self.plot.setBackground(th["plot_bg"])
        self.plot.showGrid(x=True, y=True, alpha=th["grid_alpha"])
        self.plot.getAxis("bottom").enableAutoSIPrefix(False)
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.plot.setLabel("bottom", "Tiempo desde el evento (ms)")
        split.addWidget(self.plot)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Medida", "Valor", "Estado", "Criterio"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        split.addWidget(self.table)
        split.setSizes([620, 360])
        lay.addWidget(split, 1)
        self.hint = QtWidgets.QLabel()
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        bar = QtWidgets.QHBoxLayout()
        self.b_prev = QtWidgets.QPushButton("◀ Anterior")
        self.b_next = QtWidgets.QPushButton("Siguiente ▶")
        self.b_rev = QtWidgets.QPushButton("Marcar revisado")
        self.b_ni = QtWidgets.QPushButton("No identificable")
        self.b_clear = QtWidgets.QPushButton("Quitar marca")
        self.b_rej = QtWidgets.QPushButton("Rechazar…")
        self.b_inc = QtWidgets.QPushButton("Volver a incluir")
        self.b_close = QtWidgets.QPushButton("Cerrar")
        self.b_prev.setShortcut(QtGui.QKeySequence("PgUp"))
        self.b_next.setShortcut(QtGui.QKeySequence("PgDown"))
        self.b_rev.setShortcut(QtGui.QKeySequence("Ctrl+Return"))
        for b, tip in ((self.b_prev, "Evento anterior (RePág)"), (self.b_next, "Evento siguiente (AvPág)"),
                       (self.b_rev, "Lo revisó y acepta las medidas tal como están (Ctrl+Intro). No significa «validado»."),
                       (self.b_ni, "La respuesta o el latido no se puede identificar"),
                       (self.b_clear, "Retira la marca de revisión del usuario"),
                       (self.b_rej, "Excluye el evento de los resúmenes, con motivo (no se borra)"),
                       (self.b_inc, "Vuelve a contar el evento en los resúmenes")):
            b.setToolTip(tip)
        for b in (self.b_prev, self.b_next):
            bar.addWidget(b)
        bar.addStretch(1)
        for b in (self.b_rev, self.b_ni, self.b_clear, self.b_rej, self.b_inc, self.b_close):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.b_prev.clicked.connect(lambda: self.step(-1))
        self.b_next.clicked.connect(lambda: self.step(+1))
        self.b_rev.clicked.connect(lambda: self.host.set_review_state(self.kind, [self.row], RV.REVISADO))
        self.b_ni.clicked.connect(lambda: self.host.set_review_state(self.kind, [self.row], RV.NO_IDENTIFICABLE))
        self.b_clear.clicked.connect(lambda: self.host.set_review_state(self.kind, [self.row], None))
        self.b_rej.clicked.connect(self._reject)
        self.b_inc.clicked.connect(lambda: (self.host.include_rows(self.kind, [self.row]), self.refresh()))
        self.b_close.clicked.connect(self.close)

    def set_kind(self, kind: str):
        self.kind = kind
        self.plot.setLabel("bottom", "Tiempo desde el evento (ms)" if kind == "evocados" else "Tiempo desde R (ms)")

    def _rows(self):
        ctx = self.host.result_context(self.kind)
        return (ctx, ctx[0]["filas"]) if ctx else (None, [])

    def _visible(self) -> list[int]:
        """Filas en el orden y con el filtro de la tabla de resultados (p. ej. solo las pendientes)."""
        tbl = self.host.tbl_ev if self.kind == "evocados" else self.host.tbl_ecg
        _, rows = self._rows()
        vis = [i for i in tbl.visible_source_rows() if 0 <= i < len(rows)]
        return vis or list(range(len(rows)))

    def step(self, d: int):
        ctx, rows = self._rows()
        if not rows:
            return
        vis = self._visible()
        if self.row in vis:
            i = vis[min(max(vis.index(self.row) + d, 0), len(vis) - 1)]
        else:
            later = [v for v in vis if (v > self.row if d > 0 else v < self.row)]
            i = (later[0] if d > 0 else later[-1]) if later else self.row
        tbl = self.host.tbl_ev if self.kind == "evocados" else self.host.tbl_ecg
        tbl.selectRow(i)  # mueve también la gráfica principal y dibuja sus anotaciones
        self.show_row(i)

    def _reject(self):
        self.host.exclude_rows(self.kind, [self.row])
        self.refresh()

    def refresh(self):
        self.show_row(self.row)

    def show_row(self, row: int):
        self.row = row
        ctx, rows = self._rows()
        self.plot.clear()
        self._lines = {}
        self.table.setRowCount(0)
        if ctx is None or not 0 <= row < len(rows):
            self.head.setText("La medición no corresponde al registro en pantalla o no hay filas.")
            return
        res, rec, y, key, unit, ch_id = ctx
        r = rows[row]
        tkey = _TIME_KEY[self.kind]
        t_ref = r[tkey]["valor"]
        if self.kind == "evocados":
            a, b = O.evoked_window(r, res["config"])
            a, b = a - 0.05 * (b - a), b + 0.6 * (b - a)  # margen derecho para las etiquetas
        else:
            rr = (res.get("resumen") or {}).get("rr_media_ms") or 200.0
            a, b = t_ref - 0.6 * rr / 1000, t_ref + 0.8 * rr / 1000
            nq = self.host.beat_points(row).get(NEXT_QRS)
            if nq is not None and (r.get("TQ") or {}).get("valor") is not None:
                b = max(b, nq + 0.15 * rr / 1000)  # que se vea el extremo final de TQ
        i0, i1 = max(int(np.floor((a - rec.t0) * rec.fs)), 0), min(int(np.ceil((b - rec.t0) * rec.fs)) + 1, y.size)
        t = rec.t0 + np.arange(i0, i1) / rec.fs
        from . import theme
        th = theme.current()
        to_ms = lambda tt: (np.asarray(tt, dtype=float) - t_ref) * 1000.0  # noqa: E731
        from ..core import units as U
        from ..core.sync import compatible_units
        from . import measure_overlay as MO
        f, unit_d = U.to_display(1.0, unit, self.host.display_units())
        # señal original de referencia, solo si es de la misma magnitud que la medida (un filtro, no una derivada)
        orig_ch = rec.channel(ch_id) if key.startswith("der:") else None
        if orig_ch is not None and compatible_units(orig_ch.unit, unit):
            fo = U.factor(orig_ch.unit, unit_d) if orig_ch.unit != unit_d and U.known(orig_ch.unit) else 1.0
            ref = self.plot.plot(to_ms(t), orig_ch.data[i0:i1] * fo, pen=pg.mkPen(th["reference"], width=1),
                                 name=f"original: {orig_ch.name}")
            ref.setZValue(-1)
        self.plot.plot(to_ms(t), y[i0:i1] * f, pen=pg.mkPen(th["traces"][0], width=1.6))
        self.plot.setLabel("left", unit_d)
        got = self.host.overlay_for(self.kind, row)
        if got is not None:
            prims = [self._shift(p, t_ref) for p in (MO.scale(got[1], f) if f != 1.0 else got[1])]
            MO.draw(self.plot.getPlotItem(), prims, self.host.view.overlay_visible or None, labels=True)
        if self.kind == "evocados":
            for mk, tk in EDITABLE:
                v = (r.get(tk) or {}).get("valor")
                if v is None:
                    continue
                from .signal_view import marker_color
                col = marker_color(mk)
                ln = pg.InfiniteLine(pos=(v - t_ref) * 1000.0, angle=90, movable=True,
                                     pen=pg.mkPen(col, width=1, style=QtCore.Qt.PenStyle.DashDotLine),
                                     hoverPen=pg.mkPen(col, width=3))
                ln.setToolTip(f"Arrastre para corregir «{display_name(mk)}». Se recalculan las medidas dependientes; "
                              "el registro original no cambia.")
                # se aplaza: la corrección redibuja el gráfico y destruiría la línea dentro de su propio evento
                ln.sigPositionChangeFinished.connect(
                    lambda it, mk=mk, t_ref=t_ref: self._defer(
                        self.host.correct_event_point, self.row, mk, t_ref + it.value() / 1000.0))
                self.plot.addItem(ln)
                self._lines[mk] = ln
        else:
            from .signal_view import marker_color
            for mk, tf in self.host.beat_points(row).items():
                col = marker_color(mk)
                ln = pg.InfiniteLine(pos=(tf - t_ref) * 1000.0, angle=90, movable=True,
                                     pen=pg.mkPen(col, width=1, style=QtCore.Qt.PenStyle.DashDotLine),
                                     hoverPen=pg.mkPen(col, width=3))
                ln.setToolTip((f"Arrastre para corregir «{mk}» de este latido." if mk != NEXT_QRS else
                               "Inicio del QRS del latido siguiente (extremo final de TQ). Arrastre para corregirlo.")
                              + " Los intervalos se recalculan; el registro original no cambia.")
                ln.sigPositionChangeFinished.connect(
                    lambda it, mk=mk, tf=tf, t_ref=t_ref: self._defer(
                        self.host.correct_beat_point, self.row, mk, tf, t_ref + it.value() / 1000.0))
                self.plot.addItem(ln)
                self._lines[mk] = ln
            # P0-03: marcadores excluidos por M02, solo para ver (no se arrastran ni se reasignan)
            for e in self.host.excluded_points(row):
                ln = pg.InfiniteLine(pos=(e["t_s"] - t_ref) * 1000.0, angle=90, movable=False,
                                     pen=pg.mkPen(th["reference"], width=1, style=QtCore.Qt.PenStyle.DotLine),
                                     label=f"{e['tipo']} excluido", labelOpts={"position": 0.88, "color": th["reference"]})
                ln.setToolTip(f"{e['tipo']} excluido del cálculo · latido propietario {e['latido_propietario']} · "
                              f"t = {e['t_s']:.4f} s · origen {e['origen']}\n{e['causa']}\nNo se usa en ningún latido. "
                              "Para usarlo, arrástrelo en la señal principal antes del R intermedio o elimine ese R y "
                              "recalcule.")
                self.plot.addItem(ln)
                self._lines[f"excluido:{e['id']}"] = ln
        self.plot.setXRange(*to_ms([a, b]), padding=0)
        self.plot.enableAutoRange(axis="y")
        # tabla de medidas
        keys = DETAIL_KEYS_EV if self.kind == "evocados" else DETAIL_KEYS_ECG
        from .widgets import STATUS_LABEL
        for k in keys:
            m = r.get(k)
            if not isinstance(m, dict):
                continue
            i = self.table.rowCount()
            self.table.insertRow(i)
            val = self.host.format_value(m.get("valor"), m.get("unidad", ""))
            for j, txt in enumerate((display_name(k), val, STATUS_LABEL.get(m.get("estado"), m.get("estado", "")),
                                     m.get("nota", ""))):
                it = QtWidgets.QTableWidgetItem(txt)
                if j == 1:
                    it.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                if j == 3:
                    it.setToolTip(txt)
                if j in (1, 2):
                    it.setBackground(theme.status_color(m.get("estado", "")) or QtGui.QBrush())
                self.table.setItem(i, j, it)
        self.table.resizeColumnsToContents()
        st = r.get("estado_revision", RV.DETECTADO)
        name = "Evento" if self.kind == "evocados" else "Latido"
        excl = f" · <b>excluido</b>: {r['excluido']}" if r.get("excluido") else ""
        vis = self._visible()
        pos = (f" · {vis.index(row) + 1} de {len(vis)} en la tabla filtrada"
               if len(vis) < len(rows) and row in vis else "")
        self.head.setText(f"<b>{name} {row + 1} de {len(rows)}</b>{pos} · t = {t_ref:.6f} s · señal: {res['senal']} · "
                          f"registro: {rec.name} · estado de revisión: <b>{RV.LABELS.get(st, st)}</b>{excl}")
        self.hint.setText("<small>Las anotaciones usan las mismas posiciones y valores que la tabla. "
                          + ("Arrastre las líneas de picos, inicio o fin para corregirlos; la medición se repite con "
                             "las correcciones y el original no cambia. " if self.kind == "evocados" else
                             "Arrastre R o los fiduciales de este latido para corregirlos; los intervalos se recalculan "
                             "y el original no cambia. ")
                          + "Capas visibles: menú Vista › Anotaciones de medición.</small>")
        self.b_prev.setEnabled(bool(vis) and row != vis[0])
        self.b_next.setEnabled(bool(vis) and row != vis[-1])

    @staticmethod
    def _defer(fn, *args):
        QtCore.QTimer.singleShot(0, lambda: fn(*args))

    @staticmethod
    def _shift(p: dict, t_ref: float) -> dict:
        """Pasa una primitiva a ms relativos al evento."""
        q = dict(p)
        f = lambda v: (np.asarray(v, dtype=float) - t_ref) * 1000.0  # noqa: E731
        if q["tipo"] in ("segmento",):
            q["x"] = list(f(q["x"]))
            if q.get("ancla"):
                q["ancla"] = (float(f(q["ancla"][0])), q["ancla"][1])
        elif q["tipo"] == "punto":
            q["x"] = float(f(q["x"]))
        elif q["tipo"] == "area":
            q["x"] = f(q["x"])
            if q.get("ancla"):
                q["ancla"] = (float(f(q["ancla"][0])), q["ancla"][1])
        elif q["tipo"] == "banda_x":
            q["x0"], q["x1"] = float(f(q["x0"])), float(f(q["x1"]))
        return q
