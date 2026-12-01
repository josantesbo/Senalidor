"""Resultados, exportación y plantillas de la ventana principal (mixin)."""
from __future__ import annotations

import json
import os

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..buildinfo import version_label
from ..analysis.nomenclature import display_name
from ..core.model import now_iso
from ..core.compute import describe_operations
from ..io.export import export_channels, export_measurements


def result_label(key: str, r: dict) -> str:
    """Etiqueta legible de un resultado por señal («registro | señal»); compatible con proyectos de N01,
    cuya clave ya era esa etiqueta."""
    if key == "":
        return ""
    return f"{r['registro']} | {r.get('senal', '')}" if "registro" in r else key


_PANEL_OF = {"ecg": "ecg", "evocados": "evoked", "presion": "pressure"}

class ResultsExportMixin:
    """Métodos de MainWindow para mostrar y exportar resultados. Requiere los atributos de MainWindow."""

    # ================================================================ resultados
    def _rec_name(self, rid) -> str:
        try:
            return self.project.recording(rid).name
        except KeyError:
            return "(registro quitado)"

    # ---------------------------------------------------------------- P02: resultado del registro y canal activos
    def active_result(self, kind: str):
        """Resultado («ecg» o «evocados») del registro activo y del canal elegido en su panel; None si no lo hay.
        Nunca el último cálculo de otro registro (defecto de P01). Solo lee."""
        from ..core.active_results import active_result
        rec = self.current_recording()
        # 1.2.1: la presión usaba el canal del panel de evocados y la barra de contexto decía «sin calcular»
        panel = getattr(self, _PANEL_OF.get(kind, "evoked"), None)
        key = label = None
        if panel is not None and panel.sig.count():
            key, label = panel.sig.currentData(), panel.sig.currentText()
        return active_result(self.project.results, kind, rec.id if rec is not None else None, key, label,
                             prefer_last=(kind == "evocados"))

    def _sync_active_results(self):
        """P02: al cambiar de registro o de canal, las tablas muestran el resultado que corresponde (o ninguno), sin
        cambiar de pestaña ni recalcular."""
        if not hasattr(self, "tbl_ecg") or getattr(self, "ecg", None) is None:
            return
        if self.active_result("ecg") is not getattr(self, "_shown_ecg", None):
            self.show_ecg_results(focus=False)
        if self.active_result("evocados") is not getattr(self, "_shown_ev", None):
            self.show_evoked_results(focus=False)
        if hasattr(self, "tbl_bp") and self.active_result("presion") is not getattr(self, "_shown_bp", None):
            self.show_pressure_results(focus=False)
        if getattr(self, "context_bar", None) is not None:
            self.context_bar.refresh()
        if hasattr(self, "refresh_tree_status"):
            self.refresh_tree_status()
        if hasattr(self, "update_beat_card"):
            self.update_beat_card()

    def _no_result_text(self, kind: str) -> str:
        """Resumen cuando el registro/canal activo no tiene resultado: lo dice y dice dónde sí lo hay."""
        import html as _h
        from ..core.active_results import channels_with_results
        rec = self.current_recording()
        # 1.2.1: la presión usaba el canal del panel de evocados y la barra de contexto decía «sin calcular»
        panel = getattr(self, _PANEL_OF.get(kind, "evoked"), None)
        if rec is None or panel is None:
            return ""
        cur = panel.sig.currentText() if panel.sig.count() else "ninguno"
        name = {"ecg": "ECG", "presion": "Presión"}.get(kind, "Evocados")
        txt = (f"Registro: {_h.escape(rec.name)} · Señal: {_h.escape(cur)} · "
               f"<b>{name} sin calcular en este registro y canal</b>")
        chans = [c for c in channels_with_results(self.project.results, kind, rec.id) if c != cur]
        if chans:
            txt += (" · este registro tiene resultados en: " + _h.escape(", ".join(chans))
                    + " (elija ese canal en el panel para verlos)")
        elif kind == "ecg":
            txt += " · en el panel ECG: «Detectar R» y «Calcular RR, FC e intervalos»"
        return txt

    def show_evoked_results(self, focus: bool = True):
        res = self.active_result("evocados")
        self._shown_ev = res
        if not res:
            self.tbl_ev.set_rows([])
            self.sum_ev.setText(self._no_result_text("evocados"))
            return
        keys = ["n_evento", "t_evento_s", "etiqueta_evento", "basal", "pico_positivo", "latencia_pico_positivo", "pico_negativo",
                "latencia_pico_negativo", "pico_a_pico", "duracion_entre_picos", "inicio_respuesta",
                "fin_respuesta", "duracion_respuesta", "duracion_fase_positiva", "duracion_fase_negativa",
                "area_neta", "area_absoluta", "area_positiva", "area_negativa", "relacion_senal_ruido", "velocidad_despolarizacion",
                "velocidad_repolarizacion", "amplitud_max_menos_inicio", "integral_ventana", "integral_rel_minimo",
                "integral_rel_inicio", "integral_rel_linea", "de_basal", "estado_revision", "excluido"]
        self.tbl_ev.set_rows(res["filas"], keys, context={"registro": self._rec_name(res.get("recording_id")),
                                                       "senal": res.get("senal", "")})
        parts = []
        for k, v in res["resumen"].items():
            if v["media"] is not None:
                d = v["de"]
                if d is not None and abs(d) < 1e-9 * max(abs(v["media"]), 1e-300):
                    d = 0.0  # ruido de coma flotante con valores idénticos
                de = f" ± {d:.4g}" if d is not None else ""
                parts.append(f"<b>{display_name(k)}</b>: {v['media']:.4g}{de} {v['unidad']} (n={v['n']}, "
                             f"no disp.={v['n_no_disponible']})")
            else:
                parts.append(f"<b>{display_name(k)}</b>: no disponible")
        self.sum_ev.setText(f"Registro: {self._rec_name(res.get('recording_id'))} · Señal: {res['senal']} · " + " · ".join(parts) + " · <i>media ± DE</i>")
        if focus:
            self.res_tabs.setCurrentIndex(0)
        self.update_overview_ticks()
        self.check_stale()
        self._redraw_current_overlay()  # las anotaciones siguen a la medición nueva

    def show_ecg_results(self, focus: bool = True):
        res = self.active_result("ecg")
        self._shown_ecg = res
        if not res:
            # P02: B sin calcular no conserva la tabla de A; el resumen dice qué registro y canal se ven
            self.tbl_ecg.set_rows([])
            if hasattr(self, "tiles_ecg"):
                self.tiles_ecg.clear()
                self.tiles_ecg.hide()
            self.sum_ecg.setText(self._no_result_text("ecg"))
            self.sum_ecg.setToolTip("")
            self._sum_ecg_base = None
            if hasattr(self, "markers_panel") and self.markers_panel.isVisible():
                self.markers_panel.reload()
            self.update_overview_ticks()
            self.check_stale()
            self._redraw_current_overlay()
            return
        self.tbl_ecg.set_rows(res["filas"], context={"registro": self._rec_name(res.get("recording_id")),
                                                "senal": res.get("senal", ""),
                                                "especie": (res.get("config") or {}).get("preset", "")})
        s = res["resumen"]

        def f(v, unit=""):
            if v is None or (isinstance(v, float) and not np.isfinite(v)):
                return "—"
            s = f"{v:.3f}".rstrip("0").rstrip(".")  # 3 decimales: evita mostrar ruido de coma flotante
            return f"{'0' if s in ('-0', '') else s} {unit}"
        q = res.get("calidad_ecg")
        qtxt = ""
        if q:
            from . import theme as _th
            col = _th.current()["warning"] if q["calidad"] in ("Deficiente", "No evaluable") else _th.current()["text"]
            gate = res.get("control_calidad_ecg") or {}
            extra = (f" · {gate.get('n_valores_retenidos', 0)} valores no evaluables retenidos, "
                     f"{gate.get('n_degradados_a_revision', 0)} a revisión") if gate and (
                gate.get('n_valores_retenidos') or gate.get('n_degradados_a_revision')) else ""
            qtxt = (f"<b style='color:{col}'>CALIDAD: {q['calidad'].upper()}</b> ({q['porcentaje_utilizable']:g} % "
                    f"utilizable; {q['explicacion']}){extra} · ")
        # E110 (rediseño, fase A): las medias van en tarjetas con su n; la línea de texto queda para el contexto y los
        # avisos. Las cifras son las mismas del resumen guardado.
        h = res.get("hrv") or {}
        tiles = [("RR medio", f(s.get("rr_media_ms"), "ms"), f"n = {s.get('n_rr', s.get('n_latidos'))}"),
                 ("FC media", f(s.get("fc_media_lpm"), "lpm"), f"n = {s.get('n_rr', s.get('n_latidos'))}")]
        tiles += [(lab, f(s.get(k + "_media_ms"), "ms"), f"n = {s.get(k + '_n', 0)}") for k, lab in
                  (("QRS", "QRS"), ("PR_PQ", "PR/PQ"), ("QT", "QT"), ("Tp_Te", "Tp–Te"), ("TQ", "TQ"))]
        tiles += [("SDNN", f(h.get("SDNN_ms"), "ms"), f"{h.get('n_NN', 0)} NN"),
                  ("RMSSD (NN)", f(h.get("RMSSD_ms"), "ms"), f"{h.get('n_pares_elegibles', 0)} pares")]
        from . import theme as _t2
        tc = _t2.current()
        def short(v):  # un decimal en la tarjeta; el valor completo sigue en la tabla y en las exportaciones
            parts = v.split(" ")
            try:
                return f"{float(parts[0]):.1f} {' '.join(parts[1:])}".strip()
            except ValueError:
                return v
        cells = "".join(f"<td style='background-color:{tc['base']}; padding:0px 8px;'>"
                        f"<span style='color:{tc['muted']}; font-size:7.5pt'>{a} · {n}</span><br>"
                        f"<b>{short(v)}</b></td>" for a, v, n in tiles)
        tiles_html = (f"<table cellspacing='2' style='background-color:{tc['window']}'>"
                      f"<tr>{cells}</tr></table>")
        txt = qtxt + (f"Registro: {self._rec_name(res.get('recording_id'))} · Señal: {res['senal']} · Latidos: "
                      f"{s.get('n_latidos')}")
        secondary = (f"DE de todos los RR: {f(s.get('rr_de_ms'), 'ms')} · RMSSD de todos los RR: "
                     f"{f(s.get('rmssd_ms'), 'ms')} · RR atípicos: {s.get('n_rr_atipicos', 0)}")
        txt += hrv_summary_text(res.get("hrv"))
        # L01: especie y preajuste del cálculo, y por qué falta un intervalo entero (resultados anteriores: sin dato)
        from ..analysis import availability as AV
        from . import theme
        sp = res.get("especie")
        if sp:
            used = AV.SPECIES_TEXT.get(sp.get("preajuste_usado"), sp.get("preajuste_usado"))
            conf = AV.SPECIES_TEXT.get(sp.get("confirmada"), "no confirmada")
            head = f"Especie: {conf} · Preajuste usado: {used}"
            txt = (f"<b style='color:{theme.current()['warning']}'>⚠ {head}</b> · " if AV.species_warning(sp)
                   else f"{head} · ") + txt
        disp = res.get("disponibilidad") or {}
        empty = [(k, AV.main_reason(d)) for k, d in disp.items() if k != "RR" and d.get("latidos")
                 and not d.get("con_valor")]
        if empty:
            txt += " · <b>Sin valores</b>: " + "; ".join(f"{k}: {why}" for k, why in empty)
        coh = res.get("coherencia") or {}
        bim = [k for k, d in coh.items() if d.get("bimodal")]
        disc = {k: len(d.get("discrepantes", [])) for k, d in coh.items() if d.get("discrepantes")}
        if bim:
            txt += (" · <b>⚠ posiciones en dos grupos: " + ", ".join(bim) +
                    " (revise antes de promediar)</b>")
        if disc:
            txt += " · latidos con fiducial discrepante: " + ", ".join(f"{k} {n}" for k, n in disc.items())
        # P0-02: avisos de asociación y procedencia (solo si el resultado los tiene: 0.6.0 y anteriores no)
        n_ov = len(res.get("avisos_asociacion") or [])
        tip = []
        if n_ov:
            txt += f" · <b>⚠ solapamiento R–T: {n_ov}</b>"
            tip.append(f"Posible solapamiento entre un R detectado y la onda T anterior en {n_ov} latido(s): vea la "
                       "nota de «Tiempo de R» en la tabla y el filtro «Excluidos del cálculo ECG» en Marcadores.")
        prov = {p["variable"]: p for p in (res.get("procedencia") or {}).get("variables", [])}
        lim = [(v, p) for v, p in prov.items() if p.get("n_disponibles") and p.get("n_con_copiado")]
        if lim:  # P0-04: variabilidad limitada por el método, por variable y en proporción
            main = [(v, p) for v, p in lim if v in ("QT", "QRS")] or lim[:1]
            rest = len(lim) - len(main)
            txt += (" · <b>⚠ variabilidad limitada por el método</b>: "
                    + ", ".join(f"{v} {100.0 * p['n_con_copiado'] / p['n_disponibles']:.0f} %" for v, p in main)
                    + (f" y {rest} más" if rest else ""))
        tip += [p["advertencia_variabilidad"] for p in prov.values() if p.get("advertencia_variabilidad")]
        if prov:
            tip.append("Detalle por variable y por componente: tabla exportada «ecg_procedencia».")
        if sp and AV.species_warning(sp):
            tip.insert(0, AV.species_warning(sp))
        # P02: el aviso «REQUIERE REVISIÓN» (latidos incoherentes, posible ruido; D3 de P01) también aquí, no solo en
        # el informe y la HRV. Solo texto: ningún valor cambia
        rev = [a for a in res.get("advertencias") or [] if "REQUIERE REVISIÓN" in a]
        if rev:
            txt = (f"<b style='color:{theme.current()['warning']}'>⚠ REQUIERE REVISIÓN: latidos incoherentes "
                   "(posible ruido o electrodo suelto); no use RR, FC ni HRV sin revisar</b> · " + txt)
            tip = rev + tip
        if hasattr(self, "tiles_ecg"):
            self.tiles_ecg.setText(tiles_html)
            self.tiles_ecg.setToolTip("Medias de los latidos incluidos, con un decimal; n = latidos con valor. "
                                      "Los valores completos están en la tabla y en las exportaciones.")
            self._tiles_fit.apply()
        self.sum_ecg.setText(txt)
        self._sum_ecg_base = txt  # P0-03: check_stale antepone «Resultados pendientes de recalcular»
        means = " · ".join(f"{a}: {short(v)} ({n})" for a, v, n in tiles)  # también si las tarjetas no caben
        self.sum_ecg.setToolTip("\n".join(tip + [means, secondary]))
        if hasattr(self, "markers_panel") and self.markers_panel.isVisible():
            self.markers_panel.reload()  # estado «excluido» del último cálculo (oculto: se recarga al mostrarse)
        if focus:
            self.res_tabs.setCurrentIndex(1)
        self.update_overview_ticks()
        self.check_stale()
        self._redraw_current_overlay()  # las anotaciones siguen a la medición nueva

    def show_region_results(self):
        res = self.project.results.get("regiones")
        self.tbl_reg.set_rows(res["filas"] if res else [])
        if res:
            self.res_tabs.setCurrentIndex(2)

    def _goto_event_row(self, row, col):
        res = self.active_result("evocados")
        if not res or row >= len(res["filas"]):
            return
        t = res["filas"][row]["t_evento_s"]["valor"]
        c = res["config"]
        self.view.set_x_range(t + min(c["base_start_ms"], 0) / 1000 * 1.2, t + c["win_end_ms"] / 1000 * 1.2)
        self.view.auto_y()

    def review_rows(self) -> list[int]:
        """Índices de latidos cuyo RR/FC quedó pendiente de revisión (RR atípico)."""
        res = self.active_result("ecg")
        if not res:
            return []
        out = []
        for i, r in enumerate(res["filas"]):
            if any(isinstance(v, dict) and v.get("estado") == "pendiente_revision" and k in ("RR", "FC")
                   for k, v in r.items()):
                out.append(i)
        return out

    def goto_review(self, direction: int):
        """Salta al siguiente/anterior latido con RR atípico (pendiente de revisión)."""
        res = self.active_result("ecg")
        rows = self.review_rows()
        if not res or not rows:
            self.status("No hay latidos con RR atípico pendientes de revisión. Para revisar los demás marcadores "
                        "y medidas pendientes use la Bandeja de revisión (Análisis, Ctrl+Shift+D).")
            return
        a, b = self.view.x_range()
        c = (a + b) / 2
        times = [res["filas"][i]["t_R"]["valor"] for i in rows]
        if direction > 0:
            cand = [i for i, t in zip(rows, times) if t > c + 1e-9]
            i = cand[0] if cand else rows[0]
        else:
            cand = [i for i, t in zip(rows, times) if t < c - 1e-9]
            i = cand[-1] if cand else rows[-1]
        self._goto_ecg_row(i, 0)
        self.tbl_ecg.selectRow(i)
        self.status(f"Latido {i + 1}: RR atípico ({rows.index(i) + 1} de {len(rows)}).")

    # ---------------------------------------------------------------- S100 (S10): presión arterial
    def _build_pressure_results(self):
        """Pestaña «Resultados presión» (al final: los índices 0–4 de las demás pestañas no cambian)."""
        from .widgets import MeasureTable, TableBar, legend_label
        self.tbl_bp = MeasureTable(name="presion")
        self.tbl_bp.load_hidden()
        self.sum_bp = QtWidgets.QLabel()
        self.sum_bp.setWordWrap(True)
        self.sum_bp.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        lay.addWidget(legend_label())
        lay.addWidget(self.sum_bp)
        lay.addWidget(TableBar(self.tbl_bp))
        lay.addWidget(self.tbl_bp, 1)
        self.res_tabs.insertTab(self.res_tabs.count(), w, "Resultados presión")
        self.tbl_bp.cellDoubleClicked.connect(self._goto_bp_row)

    def show_pressure_results(self, focus: bool = True):
        res = self.active_result("presion")
        self._shown_bp = res
        if not res:
            self.tbl_bp.set_rows([])
            self.sum_bp.setText("Sin presión calculada en este registro y canal. Panel «Presión»: elija el canal y "
                                "pulse «Analizar presión».")
            return
        self.tbl_bp.set_rows(res["filas"], context={"registro": self._rec_name(res.get("recording_id")),
                                                    "senal": res.get("senal", ""), "especie": res.get("especie")})
        self.pressure.show_summary(res)
        self.sum_bp.setText(self.pressure.summary.text())
        if focus:
            self.dock_res.show()
            self.res_tabs.setCurrentWidget(self.tbl_bp.parentWidget())

    def _goto_bp_row(self, row, col):
        res = self.active_result("presion")
        if not res or row >= len(res["filas"]):
            return
        t = res["filas"][row]["t_pie_s"]["valor"]
        ibi = (res.get("resumen") or {}).get("IBI_media") or 1000.0
        self.view.set_x_range(t - 1.0 * ibi / 1000, t + 2.0 * ibi / 1000)
        self.view.auto_y()

    def _goto_ecg_row(self, row, col):
        res = self.active_result("ecg")
        if not res or row >= len(res["filas"]):
            return
        t = res["filas"][row]["t_R"]["valor"]
        rr = res["resumen"].get("rr_media_ms") or 1000
        self.view.set_x_range(t - 1.5 * rr / 1000, t + 1.5 * rr / 1000)
        self.view.auto_y()

    def _refresh_text_tabs(self):
        idx = self.res_tabs.currentIndex()
        if idx == 3:
            lines = [f"{e.time}  {e.action}  {json.dumps(e.details, ensure_ascii=False, default=str)[:400]}"
                     for e in self.project.log[-2000:]]
            self.log_view.setPlainText("\n".join(lines))
        elif idx == 4:
            out = []
            for r in self.project.recordings:
                s = r.source
                out.append(f"■ {r.name}{'  [SINTÉTICO]' if s.synthetic else ''}\n  archivo: {s.path}\n"
                           f"  SHA-256: {s.sha256}\n  tamaño: {s.size_bytes:,} B · formato: {s.format} · "
                           f"bloque: {s.block_index + 1}\n  importado: {s.imported_at}\n  fs: {r.fs:g} Hz · "
                           f"t0: {r.t0:g} s · muestras: {r.n_samples:,}\n  asignación: "
                           f"{json.dumps(s.import_spec, ensure_ascii=False, default=str)}")
                for w in s.warnings:
                    out.append(f"  ⚠ {w}")
                out.append("")
            for d in self.project.derived:
                out.append(f"↳ derivado «{d.name}»: {describe_operations(d)}")
            self.prov_view.setPlainText("\n".join(out) or "Sin registros.")

    # ================================================================ exportación
    def export_view(self):
        """U01 (GA): vista del proyecto para exportar: solo los registros que siguen en el proyecto y no están
        excluidos de informes y exportaciones, con sus resultados (`core/scope.py`). Se crea en cada exportación,
        así que refleja la selección vigente en ese momento.

        S100 (S1): dentro de `exporting(selección)` la vista contiene exactamente los registros y canales elegidos
        en el diálogo de exportación (por identificador interno)."""
        from ..core.scope import scoped_project
        sel = getattr(self, "_export_selection", None)
        if sel is None:
            return scoped_project(self.project)
        return scoped_project(self.project, include=list(sel.recording_ids), channels=sel.channels)

    def export_selection(self):
        """Selección de exportación vigente (resuelta) o None fuera de una exportación guiada."""
        return getattr(self, "_export_selection", None)

    def exporting(self, selection):
        """S100 (S1): contexto en el que todas las salidas usan exactamente `selection` (registros, canales, módulos
        y periodo). La selección se resuelve aquí contra el proyecto y el registro activo; si no se puede (registro
        quitado o excluido), lanza `SelectionError` antes de escribir nada."""
        import contextlib
        from ..core.selection import resolved

        @contextlib.contextmanager
        def ctx():
            rec = self.current_recording()
            sel = resolved(self.project, selection, rec.id if rec is not None else None)
            prev = getattr(self, "_export_selection", None)
            self._export_selection = sel
            try:
                yield sel
            finally:
                self._export_selection = prev
        return ctx()

    def export_basename(self, what: str) -> str:
        """Nombre propuesto para un archivo de salida según lo que se exporta (S100: nunca el del primer archivo
        importado cuando se exporta otro registro)."""
        from ..core.selection import ExportSelection, default_basename, safe_name
        sel = self.export_selection()
        if sel is None:
            ids = [r.id for r in self.export_view().recordings]
            if not ids:
                return f"{safe_name(self.project.name)}_{what}"
            sel = ExportSelection(mode="todos", recording_ids=tuple(ids))
        return default_basename(self.project, sel, what)

    def confirm_export_scope(self, what: str) -> bool:
        """R1: con una persona delante, antes de exportar muestra qué registros y canales entrarán y permite cancelar.
        Solo se pregunta si hay varios registros, alguno excluido o resultados omitidos (con un único registro no hay
        nada que confirmar). Sin pantalla (pruebas, lotes, autoprueba) no pregunta.

        S100: dentro de una exportación guiada el diálogo ya mostró y confirmó el alcance."""
        if self.export_selection() is not None:
            return True
        if not self.interactive():
            return True
        man = self.export_scope()
        if len(self.project.recordings) <= 1 and not man["excluidos_del_informe"] and not man["resultados_omitidos"]:
            return True
        from ..core.scope import scope_summary_text
        text, detail = scope_summary_text(man)
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        box.setWindowTitle(f"Alcance de la exportación: {what}")
        box.setText(text)
        box.setDetailedText(detail)
        ok = box.addButton("Exportar", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancelar", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(ok)
        box.exec()
        accepted = box.clickedButton() is ok
        if not accepted:
            self.status("Exportación cancelada en la confirmación del alcance.", 8000)
        return accepted

    def export_scope(self) -> dict:
        """Conjunto exacto de registros y canales que entrará en la próxima exportación (ids, fs, huellas)."""
        from ..core.scope import manifest_of
        return manifest_of(self.export_view())

    def _export_meta(self):
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        from ..core.scope import manifest_of
        man = manifest_of(P)
        from ..io.shareable import file_label
        # P02-R1 (PRIV-1): solo el nombre del archivo; la carpeta (con la cuenta de Windows) no sale del equipo
        meta = {"proyecto": P.name, "proyecto_archivo": file_label(self.project.path)}
        # U01: los metadatos de un registro solo se escriben si la exportación contiene exactamente ese registro;
        # antes se copiaban los del registro activo aunque la exportación tuviera varios (o lo excluyera)
        if len(P.recordings) == 1:
            rec = P.recordings[0]
            meta.update(registro=rec.name, registro_id=rec.id, archivo_origen=file_label(rec.source.path),
                        sha256_origen=rec.source.sha256, fs_hz=rec.fs,
                        sintetico="SÍ" if rec.source.synthetic else "no")
            meta["metadatos_experimentales"] = {k: v for k, v in rec.experiment.items() if v}
        else:
            meta["registros_incluidos"] = [f"{x['registro']} [{x['registro_id']}]" for x in man["incluidos"]]
            # metadatos de CADA registro incluido, con su id (antes: solo los del registro activo)
            meta["metadatos_experimentales"] = {f"{r.name} [{r.id}]": {k: v for k, v in r.experiment.items() if v}
                                                for r in P.recordings}
        if man["excluidos_del_informe"]:
            # solo el id: el nombre de un registro excluido no debe aparecer en la salida
            meta["registros_excluidos_del_informe"] = [x["registro_id"] for x in man["excluidos_del_informe"]]
        if man["resultados_omitidos"]:
            meta["resultados_omitidos_fuera_de_alcance"] = man["resultados_omitidos"]
        meta["huella_alcance"] = man["huella_alcance"]
        meta["algoritmos"] = f"Señalidor {version_label()}"
        meta["canales_derivados"] = [{"nombre": d.name, "operaciones": describe_operations(d)}
                                     for d in P.derived]
        for k in ("evocados", "ecg", "ecg_deteccion"):
            if k in P.results and "config" in P.results[k]:
                meta[f"config_{k}"] = P.results[k]["config"]
        if self.ecg_results_stale():
            meta["estado_resultados_ecg"] = ("PENDIENTES DE RECALCULAR: los marcadores del ECG cambiaron después del "
                                             "último cálculo; los valores exportados son los del cálculo anterior")
        return meta

    GROUP_MEASURES = ("pico_a_pico", "pico_positivo", "pico_negativo", "duracion_respuesta", "duracion_entre_picos",
                      "velocidad_despolarizacion", "velocidad_repolarizacion", "area_neta", "area_absoluta")

    def group_summary_rows(self):
        """Filas de resumen por grupo (eventos → registro → animal → grupo), una tabla por señal."""
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        from ..analysis.groups import summarize_by_group
        per = P.results.get("evocados_por_senal") or {}
        by_signal = {}
        for key, res in per.items():
            try:
                rec = P.recording(res.get("recording_id"))
            except KeyError:
                continue
            by_signal.setdefault(res.get("senal", ""), []).append(
                {"registro": rec.name, "animal_id": rec.experiment.get("animal_id", ""),
                 "grupo": rec.experiment.get("grupo", ""), "filas": res["filas"]})
        rows, warns = [], []
        for sig, items in by_signal.items():
            for mk in self.GROUP_MEASURES:
                s = summarize_by_group(items, mk)
                warns += s["avisos"]
                for g in s["por_grupo"]:
                    rows.append({"senal": sig, "medida": mk, "grupo": g["grupo"],
                                 "media": {"valor": g["media"], "unidad": g["unidad"], "estado": "automatica"
                                           if g["media"] is not None else "no_disponible",
                                           "nota": "media de medias por animal"},
                                 "de": g["de"], "eem": g["eem"], "n_animales": g["n_animales"],
                                 "n_registros": sum(1 for r in s["por_registro"] if r["grupo"] == g["grupo"])})
        return rows, sorted(set(warns))

    def _export_summary(self) -> dict:
        """Resumen para la hoja «Resumen»: evocados por señal y valores globales de ECG."""
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        res = P.results
        summary = {}
        per = res.get("evocados_por_senal") or ({"": res["evocados"]} if res.get("evocados") else {})
        for sig, r in per.items():
            lab = result_label(sig, r)
            for k, v in r["resumen"].items():
                summary[f"{lab} · {k}" if lab else k] = v
        per_ecg = res.get("ecg_por_registro") or ({"": res["ecg"]} if res.get("ecg") else {})
        for sig, r in per_ecg.items():
            lab = result_label(sig, r)
            for k, v in r["resumen"].items():
                summary[f"ECG {lab} · {k}" if lab else f"ECG · {k}"] = {
                    "media": v, "de": None, "n": None, "n_no_disponible": None, "unidad": ""}
        return summary

    def measurement_tables(self) -> dict:
        """{nombre de tabla: filas} de todas las mediciones del proyecto (con registro, animal y especie)."""
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        tables = {}
        res = P.results
        def ident(r, default):
            # registro, animal y especie de cada fila: varios eventos de un animal no son animales distintos
            try:
                ex = P.recording(r.get("recording_id")).experiment
            except KeyError:
                ex = {}
            # U01: id único del registro (dos registros pueden llamarse igual)
            out = {"registro": r.get("registro", default), "registro_id": r.get("recording_id", ""),
                   "animal": ex.get("animal_id", ""), "especie": ex.get("especie", ""), "senal": r.get("senal", "")}
            if r.get("invalidado"):  # U01: nunca se exporta un resultado invalidado sin decirlo en cada fila
                out["estado_resultado"] = "INVALIDADO: " + r["invalidado"]["motivo"]
            return out
        if res.get("evocados_por_senal"):
            rows = []
            for sig, r in res["evocados_por_senal"].items():
                rows += [{**ident(r, sig), **row} for row in r["filas"]]
            tables["evocados"] = rows
        elif res.get("evocados"):
            tables["evocados"] = res["evocados"]["filas"]
        if res.get("ecg_por_registro"):
            # especie del perfil con que se midió (la de los metadatos va en «especie», si se rellenó)
            tables["ecg"] = [{**ident(r, s), "perfil_especie": (r.get("config") or {}).get("preset", ""), **row}
                             for s, r in res["ecg_por_registro"].items() for row in r["filas"]]
        elif res.get("ecg"):
            tables["ecg"] = res["ecg"]["filas"]
        # P0-02: procedencia por variable y avisos de asociación (resultados de 0.6.0 y anteriores no los tienen)
        per_ecg = res.get("ecg_por_registro") or ({"": res["ecg"]} if res.get("ecg") else {})
        prov = [{**ident(r, s), **_flat_provenance(p)} for s, r in per_ecg.items()
                for p in (r.get("procedencia") or {}).get("variables", [])]
        if prov:
            tables["ecg_procedencia"] = prov
        avisos = [{**ident(r, s), **{k: v for k, v in a.items() if k != "marcador_id"}}
                  for s, r in per_ecg.items() for a in r.get("avisos_asociacion") or []]
        if avisos:
            tables["ecg_avisos_asociacion"] = avisos
        # L01: disponibilidad y estadísticos con su n real, por registro y variable (mismos latidos que el resumen)
        from ..analysis import availability as AV
        disp_rows = []
        for s_key, r in per_ecg.items():
            st = AV.summary_stats(r.get("filas") or [])
            disp = r.get("disponibilidad") or AV.availability(r.get("filas") or [])
            sp = r.get("especie") or {}
            for k in AV.INTERVALS:
                a_, d_ = st[k], disp.get(k) or {}
                disp_rows.append({**ident(r, s_key), "variable": k, "media_ms": a_["media"], "de_ms": a_["de"],
                                  "min_ms": a_["min"], "max_ms": a_["max"], "n_con_valor": a_["n"],
                                  "latidos": d_.get("latidos"), "no_disponibles": d_.get("no_disponibles"),
                                  "pendientes_revision": d_.get("pendientes"), "excluidos": d_.get("excluidos"),
                                  "motivo_principal_no_disponible": AV.main_reason(d_),
                                  "especie_confirmada": sp.get("confirmada") or "no confirmada",
                                  "preajuste_usado": sp.get("preajuste_usado") or (r.get("config") or {}).get("preset"),
                                  "aviso_especie": sp.get("aviso", "")})
        if disp_rows:
            tables["ecg_disponibilidad"] = disp_rows
        # M03: lectura estricta de investigación (solo ECG humano del análisis automático; ver strict_reading.py)
        strict_rows = []
        for s_key, r in per_ecg.items():
            ls = r.get("lectura_estricta") or {}
            for iv, d in (ls.get("intervalos") or {}).items():
                strict_rows.append({**ident(r, s_key), "intervalo": iv, "media_ms": d["media"], "de_ms": d["de"],
                                    "mediana_ms": d["mediana"], "n_estricto": d["n_estricto"],
                                    "n_lectura_normal": d["n_lectura_normal"], "cobertura_pct": d["cobertura_pct"],
                                    "nota": ls.get("nota", "")})
        if strict_rows:
            tables["ecg_lectura_estricta"] = strict_rows
        # U01: HRV temporal por registro (con denominadores y exclusiones) y cada RR con su elegibilidad
        from ..analysis import hrv as HRV
        hrv_rows, rr_rows = [], []
        for s_key, r in per_ecg.items():
            h = r.get("hrv")
            if not h:
                continue
            hrv_rows.append({**ident(r, s_key), **HRV.summary_row(h)})
            rr_rows += [{**ident(r, s_key), "n_RR": it["i"], "t_inicio_s": it["t_inicio_s"],
                         "t_fin_s": it["t_fin_s"], "RR_ms": it["rr_ms"], "es_NN": "sí" if it["nn"] else "no",
                         "causa_exclusion": it["causa"] or "", "mediana_local_ms": it["mediana_local_ms"]}
                        for it in h.get("intervalos") or []]
        if hrv_rows:
            tables["ecg_hrv"] = hrv_rows
            tables["ecg_hrv_intervalos"] = rr_rows
        # S100 (S7): calidad del ECG por registro y canal, y por ventana
        from ..analysis import ecg_quality as EQ
        q_rows, w_rows = [], []
        for s_key, r in per_ecg.items():
            q = r.get("calidad_ecg")
            if not q:
                continue
            idr = ident(r, s_key)
            q_rows.append({**EQ.summary_row(q, idr["registro_id"], idr["registro"], idr["senal"]),
                           "control_aplicado": "sí" if r.get("control_calidad_ecg") else "no",
                           "valores_retenidos": (r.get("control_calidad_ecg") or {}).get("n_valores_retenidos"),
                           "latidos_a_revision": (r.get("control_calidad_ecg") or {}).get("n_degradados_a_revision")})
            w_rows += EQ.window_rows(q, idr["registro_id"], idr["registro"], idr["senal"])
        if q_rows:
            tables["calidad_ecg"] = q_rows
            tables["calidad_ecg_ventanas"] = w_rows
        # S100 (S10): presión arterial, un pulso por fila, y resumen por registro y canal
        from ..analysis import bp as BPM
        bp_rows, bp_sum = [], []
        for s_key, r in (res.get("presion_por_senal") or {}).items():
            idr = ident(r, s_key)
            bp_rows += [{**idr, **row} for row in r.get("filas") or []]
            bp_sum += BPM.summary_rows(r, idr["registro_id"], idr["registro"], idr["senal"])
        if bp_rows:
            tables["presion"] = bp_rows
            tables["presion_resumen"] = bp_sum
        if res.get("regiones"):
            tables["regiones"] = res["regiones"]["filas"]
        cmp_rows = (res.get("comparacion_manual") or {}).get("filas") or []
        if cmp_rows:  # S100 (S11): una fila por registro y parámetro, con diferencias
            from ..analysis.agreement import row_differences
            tables["comparacion_manual"] = [{k: v for k, v in {**r, **row_differences(r)}.items()
                                              if k != "recording_id"} for r in cmp_rows]
        if res.get("comparacion_segmentos"):
            tables["comparacion_segmentos"] = res["comparacion_segmentos"]["filas"]
        if res.get("evocados_promedio"):
            tables["evocados_promedio"] = res["evocados_promedio"]["filas"]
        from .automation import series_tables
        tables.update(series_tables(res))
        return tables

    def export_measurements(self):
        tables = self.measurement_tables()
        if not tables:
            QtWidgets.QMessageBox.information(self, "Exportar", "Aún no hay mediciones.")
            return None
        if not self.confirm_export_scope("mediciones"):
            return None
        default = os.path.join(self._last_dir(), f"{self.export_basename('mediciones')}.xlsx")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar mediciones", default,
                                                        "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return None
        return self.write_measurements(path, tables)

    def write_measurements(self, path: str, tables: dict, anonymize: bool = False) -> list[str] | None:
        """Libro XLSX (con resúmenes y trazabilidad) o un CSV por tabla. Devuelve las rutas escritas.
        anonymize: códigos en lugar de registro, sujeto y proyecto; sin rutas ni notas (io/anonymize.py)."""
        summary = self._export_summary()
        group_rows, group_warn = self.group_summary_rows()
        if group_rows:
            tables["resumen_por_grupo"] = group_rows
        try:
            meta = self._export_meta()
            if group_rows:
                meta["resumen_por_grupo"] = ("eventos → media por registro → media por animal → grupo; "
                                             "n = animales. Avisos: " + ("; ".join(group_warn) or "ninguno"))
            self.status(f"Exportando {sum(len(r) for r in tables.values()):,} filas…", 60000)
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            QtWidgets.QApplication.processEvents()
            try:
                extras = self.export_extras()
                if anonymize:
                    from ..io.anonymize import Anonymizer
                    tables, meta, summary, extras = Anonymizer(self.project.name).apply(tables, meta, summary, extras)
                from ..io.atomic import atomic_target
                with atomic_target(path) as tgt:  # U01: si falla a mitad, el destino no cambia
                    export_measurements(tgt.path, tables, meta, summary, extras)
                    files = tgt.commit()
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Exportar", f"Error al exportar:\n{e}")
            return None
        self.project.add_log("exportar_mediciones", archivos=files, anonimizada=bool(anonymize))
        self.status("Exportado: " + "; ".join(files))
        return files

    def quality_control_enabled(self) -> bool:
        """S100 (S9): control de calidad de resultados ECG (V-SQA). Activado por defecto: cumplió los criterios
        prerregistrados en el corpus sintético de desarrollo y de validación (S100/S7_calidad)."""
        from .main_window import settings
        return str(settings().value("ecg/control_calidad", "true")).lower() in ("true", "1")

    def set_quality_control(self, on: bool):
        from .main_window import settings
        settings().setValue("ecg/control_calidad", "true" if on else "false")
        self.project.add_log("control_calidad_ecg", activado=bool(on))
        self.status("Control de calidad de resultados ECG " + ("activado" if on else "desactivado") +
                    ": se aplica al recalcular (Ctrl+R o «Calcular»).", 10000)

    def export_guided(self):
        """S100 (S2): diálogo «Exportar resultados»: registros (actual, seleccionados o todos), contenido, formatos y
        destino, con el resumen «Se exportarán…» y vista previa."""
        from .export_wizard import open_export_dialog
        return open_export_dialog(self)

    def export_center(self, table: str | None = None):
        """Centro de exportación con vista previa, columnas, alcance, formato y apertura del archivo."""
        from .export_center import open_export_center
        return open_export_center(self, table)

    def export_text(self):
        from .export_dialog import export_text
        return export_text(self)

    def export_extras(self) -> dict:
        """Hojas de trazabilidad del libro XLSX: parámetros, correcciones y procedencia."""
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        from ..analysis.nomenclature import display_name
        res = P.results
        params = []
        for kind, per in (("evocados", res.get("evocados_por_senal") or {}), ("ecg", res.get("ecg_por_registro") or {})):
            for r in per.values():
                for k, v in (r.get("config") or {}).items():
                    params.append([kind, r.get("registro", ""), r.get("senal", ""), k,
                                   v if isinstance(v, (int, float, str)) or v is None else json.dumps(v, default=str)])
        for rep in (res.get("analisis_automatico") or {}).values():
            for i, txt in enumerate(rep.get("pasos") or [], start=1):
                params.append(["análisis automático", rep.get("registro", ""), "", f"paso {i}", txt])
        corr_actions = {"mover_marcador", "corregir_punto_evento", "excluir_fila", "incluir_fila", "estado_revision",
                        "añadir_marcador", "eliminar_marcadores", "confirmar_marcador"}
        # U01: correcciones de registros fuera del alcance (quitados o excluidos) no se exportan
        out_ids = ({e.details.get("recording_id") for e in self.project.log if e.action == "importar_registro"}
                   - {r.id for r in P.recordings} - {None})
        corr = []
        for e in self.project.log:
            if e.action in corr_actions:
                txt = json.dumps(e.details, ensure_ascii=False, default=str)
                if not any(rid in txt for rid in out_ids):
                    corr.append([e.time, e.action, txt])
        from ..io.shareable import file_label, strip_paths
        known = [self.project.path] + [r.source.path for r in P.recordings]
        prov = []
        for r in P.recordings:
            s = r.source
            for k, v in (("archivo", file_label(s.path)), ("SHA-256", s.sha256), ("tamaño (B)", s.size_bytes), ("formato", s.format),
                         ("bloque", s.block_index + 1), ("importado", s.imported_at), ("fs (Hz)", r.fs), ("t0 (s)", r.t0),
                         ("muestras", r.n_samples), ("sintético", "sí" if s.synthetic else "no")):
                prov.append([r.name, k, v])
            for c in r.channels:
                prov.append([r.name, f"canal {c.name}", f"{c.unit}; función {c.role}; SHA-256 {c.sha256}"])
            for k, v in r.experiment.items():
                if v:
                    prov.append([r.name, f"metadato: {k}", strip_paths(v, known) if isinstance(v, str) else v])
            for w in s.warnings:
                prov.append([r.name, "aviso de importación", strip_paths(w, known)])
        for d in P.derived:
            prov.append([self._rec_name(d.recording_id), f"derivado {d.name}", describe_operations(d)])
        # U01: alcance exacto de la exportación (registros, canales, ids y huellas)
        from ..core.scope import manifest_of, manifest_rows
        for rid, name, k, v in manifest_rows(manifest_of(P)):
            prov.append([name or "(alcance)", f"alcance · {k}" + (f" [{rid}]" if rid else ""), v])
        keys = set()
        for per in (res.get("evocados_por_senal") or {}, res.get("ecg_por_registro") or {}):
            for r in per.values():
                for row in r["filas"][:5]:
                    keys.update(row)
        return {"parameters": params, "corrections": corr, "provenance": prov,
                "names": {k: display_name(k) for k in keys | {"registro", "animal", "especie", "perfil_especie", "senal"}}}

    def export_channels(self):
        rec = self.current_recording()
        if rec is None:
            return
        keys = self.visible_keys()
        a, b = self.view.x_range()
        r = QtWidgets.QMessageBox.question(self, "Exportar canales",
                                           f"¿Exportar solo el intervalo visible [{a:.4f}, {b:.4f}] s?\n"
                                           "(No = registro completo)",
                                           QtWidgets.QMessageBox.StandardButton.Yes |
                                           QtWidgets.QMessageBox.StandardButton.No |
                                           QtWidgets.QMessageBox.StandardButton.Cancel)
        if r == QtWidgets.QMessageBox.StandardButton.Cancel:
            return
        i0, i1 = (rec.index_of_time(a), rec.index_of_time(b) + 1) if r == QtWidgets.QMessageBox.StandardButton.Yes \
            else (0, rec.n_samples)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar canales",
                                                        os.path.join(self._last_dir(), f"{rec.name}_canales.csv"),
                                                        "CSV (*.csv)")
        if not path:
            return
        cols, units = {}, {}
        for k in keys:
            y, u, _ = self.get_signal(k)
            lab = self.key_label(k)
            cols[lab] = y[i0:i1]
            units[lab] = u
        export_channels(path, self._time(rec)[i0:i1], cols, units, self._export_meta())
        self.project.add_log("exportar_canales", archivo=path, i0=i0, i1=i1)
        self.status(f"Canales exportados: {path}")

    def show_figures(self):
        """E110: generador de figuras científicas."""
        from .figures_dialog import open_figures
        return open_figures(self)

    def export_markers(self):
        rec = self.current_recording()
        if rec is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar marcadores",
                                                        os.path.join(self._last_dir(), f"{rec.name}_marcadores.csv"),
                                                        "CSV (*.csv)")
        if not path:
            return
        from ..io.export import write_csv
        names = self.channel_names()
        rows = [[m.kind, m.time, m.origin, names.get(m.channel_id, "todos"), m.group, m.label, m.id]
                for m in sorted(self.markers_for_rec(), key=lambda m: m.time)]
        write_csv(path, ["tipo", "tiempo_s", "origen", "canal", "grupo", "etiqueta", "id"], rows, self._export_meta())
        self.project.add_log("exportar_marcadores", archivo=path, n=len(rows))
        self.status(f"{len(rows)} marcadores exportados: {path}")

    # ---------------------------------------------------------------- exclusiones
    def _row_menu(self, kind: str, rows: list, pos):
        """Menú contextual de las tablas de evocados y ECG: excluir o volver a incluir filas."""
        res = self.project.results.get("evocados" if kind == "evocados" else "ecg")
        if not res or not rows:
            return
        from ..analysis import review as RV
        menu = QtWidgets.QMenu(self)
        if len(rows) == 1:
            menu.addAction("Ir al evento y ver la vista detallada (Ctrl+D)",
                           lambda: (self._on_result_row(kind, rows[0]), self.open_event_detail()))
            menu.addSeparator()
        menu.addAction(f"Marcar como revisadas ({len(rows)})", lambda: self.set_review_state(kind, rows, RV.REVISADO))
        menu.addAction("Marcar como no identificables", lambda: self.set_review_state(kind, rows, RV.NO_IDENTIFICABLE))
        menu.addAction("Quitar la marca de revisión", lambda: self.set_review_state(kind, rows, None))
        menu.addSeparator()
        menu.addAction(f"Excluir de los resúmenes ({len(rows)})…", lambda: self.exclude_rows(kind, rows))
        menu.addAction("Volver a incluir", lambda: self.include_rows(kind, rows))
        menu.addSeparator()
        tbl = self.tbl_ev if kind == "evocados" else self.tbl_ecg
        menu.addAction("Copiar (Ctrl+C)", tbl.copy_selection)
        menu.addAction("Exportar la selección…", lambda: self.export_table_selection(kind, rows))
        menu.exec(pos)

    def _excl_target(self, kind):
        from ..analysis import exclusions as X
        res = self.project.results.get("evocados" if kind == "evocados" else "ecg")
        k = X.key(kind, res["recording_id"], res["senal"])
        return res, k, self.project.results.setdefault("exclusiones", {}).setdefault(k, [])

    def exclude_rows(self, kind: str, rows: list, motivo: str | None = None):
        from ..analysis import exclusions as X
        if motivo is None:
            motivo, ok = QtWidgets.QInputDialog.getText(
                self, "Excluir de los resúmenes", "Motivo (queda en el proyecto y en las exportaciones):")
            if not ok:
                return
        if not motivo.strip():
            QtWidgets.QMessageBox.information(self, "Excluir", "Indique un motivo.")
            return
        res, k, excl = self._excl_target(kind)
        tkey, idkey = ("t_evento_s", "evento_id") if kind == "evocados" else ("t_R", None)
        for i in rows:
            r = res["filas"][i]
            excl = X.add(excl, r[tkey]["valor"], motivo, r.get(idkey) if idkey else None, now_iso())
            self.project.add_log("excluir_fila", tipo=kind, clave=k, t=r[tkey]["valor"], motivo=motivo)
        self.project.results["exclusiones"][k] = excl
        self._recompute_after_exclusion(kind)

    def include_rows(self, kind: str, rows: list):
        from ..analysis import exclusions as X
        res, k, excl = self._excl_target(kind)
        tkey, idkey = ("t_evento_s", "evento_id") if kind == "evocados" else ("t_R", None)
        for i in rows:
            r = res["filas"][i]
            excl = X.remove(excl, r[tkey]["valor"], r.get(idkey) if idkey else None)
            self.project.add_log("incluir_fila", tipo=kind, clave=k, t=r[tkey]["valor"])
        self.project.results["exclusiones"][k] = excl
        self._recompute_after_exclusion(kind)

    def _recompute_after_exclusion(self, kind):
        self.project.dirty = True
        if kind == "evocados":
            res = self.active_result("evocados")
            if res is None:
                return
            key = next((k for lab, k, _ in self.channel_options() if lab == res["senal"]), None)
            if key is not None:
                self.evoked._measure_signal(key, res["senal"], True, ask=False)
        else:
            self.ecg.compute(silent=True)
        self._title()

    def panel_states(self) -> dict:
        return {"evocados": self.evoked.get_state(), "ecg": self.ecg.get_state(),
                "regiones": self.regions_panel.get_state()}

    def apply_profile(self, profile: dict):
        """Aplica un perfil: configura los paneles (no cambia los canales elegidos), abre el espacio de trabajo
        del tipo de señal y deja constancia en la bitácora con nombre, versión y huella."""
        from ..analysis import profiles as PR
        p = PR.validate(profile)
        panels = {"evocados": self.evoked, "ecg": self.ecg, "regiones": self.regions_panel}
        for key, st in (p.get("paneles") or {}).items():
            if key in panels:
                panels[key].set_state({k: v for k, v in (st or {}).items() if k not in ("sig", "det_chan")})
        huella = PR.fingerprint({k: v for k, v in p.items() if not k.startswith("_")})
        self.project.results["perfil_activo"] = {"nombre": p["nombre"], "version": p.get("version"),
                                                 "huella": huella, "tipo_senal": p["tipo_senal"],
                                                 # la especie del perfil confirma la de los registros sin especie en
                                                 # sus metadatos (automation.species_of; DEF-N06-02)
                                                 "especie": p.get("especie", "")}
        self.project.add_log("aplicar_perfil", nombre=p["nombre"], version=p.get("version"), huella=huella,
                             origen=(p.get("procedencia") or {}).get("origen"))
        self.project.dirty = True
        self.set_workspace(PR.WORKSPACE_OF.get(p["tipo_senal"], "exploracion")) if self.project.recordings else None
        msg = f"Perfil aplicado: {p['nombre']} (v{p.get('version')})."
        if p.get("filtros"):
            msg += " Filtros recomendados por el perfil (aplíquelos desde Procesamiento): " + ", ".join(
                f.get("tipo", "?") for f in p["filtros"])
        self.status(msg, 15000)
        self._title()

    def show_profiles(self):
        from .profiles_qc import ProfilesDialog
        dlg = ProfilesDialog(self)
        self._profiles_dialog = dlg
        dlg.exec()

    def show_quality(self):
        from .profiles_qc import QualityDialog, run_quality
        findings = run_quality(self)
        dlg = QualityDialog(self, findings, self.project.results["control_calidad"]["config"])
        self._quality_dialog = dlg
        dlg.exec()
        return findings

    def template_state(self) -> dict:
        return {"formato": "efanalyzer-plantilla", "version": 1, "evocados": self.evoked.get_state(),
                "ecg": self.ecg.get_state(), "regiones": self.regions_panel.get_state()}

    def apply_template(self, tpl: dict):
        if tpl.get("formato") != "efanalyzer-plantilla":
            raise ValueError("El archivo no es una plantilla de análisis.")
        # los canales elegidos se refieren a otro proyecto: se conservan los del proyecto actual
        for panel, key in ((self.evoked, "evocados"), (self.ecg, "ecg"), (self.regions_panel, "regiones")):
            st = {k: v for k, v in (tpl.get(key) or {}).items() if k not in ("sig", "det_chan")}
            panel.set_state(st)
        self.project.add_log("aplicar_plantilla", plantilla=tpl)

    def save_template(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar plantilla", os.path.join(
            self._last_dir(), "plantilla_analisis.json"), "Plantilla (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.template_state(), f, ensure_ascii=False, indent=1)
            self.status(f"Plantilla guardada: {path}")

    def load_template(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Cargar plantilla", self._last_dir(),
                                                        "Plantilla (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                self.apply_template(json.load(f))
        except (OSError, ValueError) as e:
            QtWidgets.QMessageBox.warning(self, "Plantilla", f"No se pudo cargar la plantilla:\n{e}")
            return
        self.status(f"Plantilla aplicada: {path} (los canales seleccionados no cambian)")

    def export_brief_report(self, path: str | None = None, anonymize: bool | None = None):
        """M02 (F1): informe breve (una o dos páginas)."""
        return self.export_report(path, anonymize, modality="breve")

    def export_report(self, path: str | None = None, anonymize: bool | None = None, modality: str = "completo"):
        """Informe HTML autocontenido con la figura de la vista actual.

        anonymize (L01): None pregunta en el uso interactivo (por defecto «sí») y no seudonimiza si se da la ruta.
        modality (M02): «completo» (por defecto) o «breve»."""
        if modality not in ("completo", "breve"):
            raise ValueError(f"modalidad de informe desconocida: {modality!r}")
        if not self.confirm_export_scope("informe " + modality):
            return None
        if anonymize is None and not path:
            ans = QtWidgets.QMessageBox.question(
                self, "Exportar informe",
                "¿Seudonimizar el informe? Recomendado si va a compartirse: los nombres de registro, sujeto y proyecto "
                "se sustituyen por códigos y se eliminan rutas y notas libres. Los valores no cambian. No es anónimo: "
                "quien tenga los originales puede reidentificarlo.",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
                | QtWidgets.QMessageBox.StandardButton.Cancel, QtWidgets.QMessageBox.StandardButton.Yes)
            if ans == QtWidgets.QMessageBox.StandardButton.Cancel:
                return None
            anonymize = ans == QtWidgets.QMessageBox.StandardButton.Yes
        anonymize = bool(anonymize)
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Exportar informe", os.path.join(
                    self._last_dir(),
                    f"{self.export_basename('informe_breve' if modality == 'breve' else 'informe')}.html"),
                "HTML (*.html);;PDF (*.pdf)")
            if not path:
                return None
        import tempfile
        from ..io.report import build_brief_report, build_report, report_to_pdf
        png = None
        if self.view.plots:
            tmp = os.path.join(tempfile.gettempdir(), "efanalyzer_figura_informe.png")
            self.view.export_png(tmp)
            with open(tmp, "rb") as f:
                png = f.read()
            os.remove(tmp)
        figs = self.representative_figures() if modality == "completo" else []
        P = self.export_view()  # U01: solo registros incluidos
        cur = self.current_recording()
        if cur is not None and cur.id not in {r.id for r in P.recordings}:
            png, figs = None, []  # la figura de la vista mostraría un registro fuera del alcance del informe
        cap = None
        if png is not None and cur is not None:
            # P02-R1 (UX-FIG): la figura de la vista dice de qué registro es (nombre e id, como las tablas)
            cap = f"Vista del registro «{cur.name}» [{cur.id}] en el momento de exportar."
        html_text = (build_report(P, png, figs, anonymize=anonymize, figure_caption=cap) if modality == "completo"
                     else build_brief_report(P, png, anonymize=anonymize))
        from ..io.atomic import atomic_target
        with atomic_target(path) as tgt:  # U01: escritura atómica
            if path.lower().endswith(".pdf"):
                report_to_pdf(html_text, tgt.path, png, figs)
            else:
                with open(tgt.path, "w", encoding="utf-8") as f:
                    f.write(html_text)
            tgt.commit()
        self.project.add_log("exportar_informe", archivo=path, seudonimizado=anonymize, modalidad=modality)
        self.status(f"Informe exportado: {path}")
        return path

    def export_integrated_report(self):
        """E101: informe integrado (ECG completo, latido y pulso representativos, resultados y trazabilidad)."""
        from .integrated_dialog import open_integrated_report
        return open_integrated_report(self)

    def export_publication_package(self, folder: str | None = None, anonymize: bool = True) -> dict | None:
        """M03 (fase 6): paquete para publicación en una carpeta nueva.

        Figura de la vista actual en SVG y PDF vectoriales y en PNG a 300 y 600 ppp (17 cm de ancho); mediciones en
        XLSX (con diccionario y trazabilidad) y un CSV por tabla; borrador de métodos con los parámetros usados;
        procedencia (versión, commit, configuración, huellas) y SHA256SUMS.txt. Seudonimizado por defecto."""
        import hashlib
        from ..io import publication as PUB
        if not self.confirm_export_scope("paquete para publicación"):
            return None
        if not folder:
            folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta (vacía) para el paquete de publicación",
                                                                self._last_dir())
            if not folder:
                return None
        os.makedirs(folder, exist_ok=True)
        if any(os.scandir(folder)):
            QtWidgets.QMessageBox.warning(self, "Paquete para publicación",
                                          "Elija una carpeta vacía: el paquete no sobrescribe archivos.")
            return None
        files = []
        fig = os.path.join(folder, "figuras")
        os.makedirs(fig)
        P = self.export_view()  # U01: solo registros incluidos
        cur = self.current_recording()
        in_scope = cur is not None and cur.id in {r.id for r in P.recordings}
        if self.view.plots and in_scope:  # U01: sin figura de un registro fuera del alcance
            self.view.export_svg(os.path.join(fig, "figura.svg"))
            self.view.export_pdf(os.path.join(fig, "figura.pdf"))
            self.view.export_png(os.path.join(fig, "figura_300ppp.png"), 2008, 300)
            self.view.export_png(os.path.join(fig, "figura_600ppp.png"), 4016, 600)
        tab = os.path.join(folder, "tablas")
        os.makedirs(tab)
        tables = self.measurement_tables()
        if tables:
            self.write_measurements(os.path.join(tab, "mediciones.xlsx"), dict(tables), anonymize=anonymize)
            self.write_measurements(os.path.join(tab, "mediciones.csv"), dict(tables), anonymize=anonymize)
        an = None
        if anonymize:
            from ..io.anonymize import Anonymizer
            an = Anonymizer(self.project.name)
        methods = PUB.methods_text(P)
        prov = PUB.provenance_json(P, an)
        if an is not None:
            for r in P.recordings:
                an.record(r.name)
                an.path(r.source.path)
            an.path(self.project.path)
            methods, prov = an.text(methods), an.text(prov)
        with open(os.path.join(folder, "metodos_borrador.md"), "w", encoding="utf-8") as fh:
            fh.write(methods)
        with open(os.path.join(folder, "procedencia.json"), "w", encoding="utf-8") as fh:
            fh.write(prov)
        with open(os.path.join(folder, "LEEME.txt"), "w", encoding="utf-8") as fh:
            fh.write("Paquete para publicación generado por Señalidor.\n"
                     "figuras/: SVG y PDF vectoriales (trazados y texto), PNG 300 y 600 ppp (17 cm de ancho).\n"
                     "tablas/: mediciones.xlsx (diccionario, trazabilidad) y un CSV por tabla, con n, ausencias "
                     "(celdas vacías, nunca 0), exclusiones y estado de revisión.\n"
                     "metodos_borrador.md: borrador de métodos con los parámetros usados; revíselo.\n"
                     "procedencia.json: versión, commit, configuración y huellas SHA-256.\n"
                     + ("Seudonimizado: registros y sujetos con códigos; sin rutas ni notas libres. No es anónimo.\n"
                        if anonymize else "SIN seudonimizar.\n"))
        for dp, _, fs in os.walk(folder):
            for f in fs:
                files.append(os.path.join(dp, f))
        lines = []
        for f in sorted(files):
            h = hashlib.sha256(open(f, "rb").read()).hexdigest()
            lines.append(f"{h}  {os.path.relpath(f, folder)}")
        with open(os.path.join(folder, "SHA256SUMS.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        self.project.add_log("exportar_paquete_publicacion", carpeta=folder, seudonimizado=bool(anonymize),
                             archivos=len(files))
        self.status(f"Paquete para publicación: {folder} ({len(files)} archivos)")
        return {"carpeta": folder, "archivos": sorted(os.path.relpath(f, folder) for f in files)}

    LAB_CHOICES = ("pico_a_pico", "pico_positivo", "amplitud_max_menos_inicio", "duracion_respuesta",
                   "duracion_entre_picos", "velocidad_despolarizacion", "velocidad_repolarizacion", "area_neta",
                   "area_absoluta", "integral_ventana", "integral_rel_minimo", "integral_rel_inicio",
                   "integral_rel_linea")

    def export_lab_sheet(self, path: str | None = None, mapping: dict | None = None):
        """Evocados medidos (todas las señales y registros) con la disposición de las hojas del laboratorio."""
        P = self.export_view()  # U01: solo registros incluidos; nunca resultados de registros quitados
        from ..io.export import LAB_SHEET_COLUMNS, export_lab_sheet
        per = P.results.get("evocados_por_senal") or {}
        if not per:
            QtWidgets.QMessageBox.information(self, "Exportar", "Aún no hay evocados medidos.")
            return None
        if not self.confirm_export_scope("hoja del laboratorio"):
            return None
        if mapping is None:
            dlg = QtWidgets.QDialog(self)
            dlg.setWindowTitle("Correspondencia de columnas")
            f = QtWidgets.QFormLayout(dlg)
            f.addRow(QtWidgets.QLabel("Elija qué medida del programa va en cada columna de la hoja. La definición "
                                      "usada en las hojas originales no está documentada; la elección queda "
                                      "escrita en el archivo."))
            combos = {}
            for h, u, default, _ in LAB_SHEET_COLUMNS:
                cb = QtWidgets.QComboBox()
                for k in self.LAB_CHOICES:
                    cb.addItem(k, k)
                cb.setCurrentIndex(max(cb.findData(default), 0))
                f.addRow(f"{h} ({u}):", cb)
                combos[h] = cb
            bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                            QtWidgets.QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            f.addRow(bb)
            if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            mapping = {h: cb.currentData() for h, cb in combos.items()}
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Exportar hoja", os.path.join(self._last_dir(), f"{self.export_basename('hoja')}.xlsx"),
                "Excel (*.xlsx)")
            if not path:
                return None
        records = []
        for key, r in per.items():
            try:
                rec = P.recording(r.get("recording_id"))
                cond = rec.experiment.get("condicion", "")
            except KeyError:
                cond = ""
            # una fila por etiqueta de evento (p. ej. bloques de 20/30/40 V), en orden de aparición
            labels = []
            for fila in r["filas"]:
                lab = fila.get("etiqueta_evento", "") or ""
                if lab not in labels:
                    labels.append(lab)
            for lab in labels:
                filas = [f for f in r["filas"] if (f.get("etiqueta_evento", "") or "") == lab]
                records.append({"registro": result_label(key, r), "condicion": lab or cond, "filas": filas})
        export_lab_sheet(path, records, mapping)
        self.project.add_log("exportar_hoja_laboratorio", archivo=path, correspondencia=mapping)
        self.status(f"Hoja exportada: {path}")
        return path

    def export_labchart_text(self, path: str | None = None, keys: list | None = None, interval: str = "completo",
                             comments: bool = True):
        """Canales del registro actual en formato de texto tipo LabChart 7.

        Sin argumentos abre un diálogo: canales (originales o derivados, visibles o no), intervalo (registro completo,
        vista o región seleccionada) y comentarios. Todos los canales comparten la frecuencia del registro: no se
        remuestrea. La apertura en LabChart no está verificada."""
        rec = self.current_recording()
        if rec is None:
            return None
        if path is None:
            from .export_dialog import LabChartExportDialog
            dlg = LabChartExportDialog(self)
            if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            keys, interval, comments = dlg.options()
            if not keys:
                return None
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Exportar texto tipo LabChart", os.path.join(self._last_dir(), f"{rec.name}_labchart.txt"),
                "Texto (*.txt)")
            if not path:
                return None
        keys = self.visible_keys() if keys is None else list(keys)
        i0, i1 = 0, rec.n_samples
        if interval == "visible":
            a, b = self.view.x_range()
            i0, i1 = rec.index_of_time(a), rec.index_of_time(b) + 1
        elif interval == "region":
            reg = self.selected_region()
            if reg is None:
                QtWidgets.QMessageBox.information(self, "Exportar", "No hay región seleccionada.")
                return None
            i0, i1 = rec.index_of_time(reg.t_start), rec.index_of_time(reg.t_end) + 1
        from ..io.export import export_labchart_txt
        cols, units = {}, {}
        for k in keys:
            y, u, _ = self.get_signal(k)
            kind, ident = k.split(":", 1)
            if kind == "orig":
                lab = rec.channel(ident).name
            else:
                lab = next(d.name for d in self.project.derived if d.id == ident)
            lab = lab.replace("\t", " ")
            while lab in cols:  # nombres repetidos: se numeran para no perder columnas
                lab += "'"
            cols[lab], units[lab] = y[i0:i1], u
        t_start = rec.t0 + i0 / rec.fs
        t_end = rec.t0 + (i1 - 1) / rec.fs
        com = ([(m.time, m.label or m.kind) for m in self.markers_for_rec()
                if m.kind in ("nota", "evento") and t_start <= m.time <= t_end] if comments else [])
        export_labchart_txt(path, t_start, rec.fs, cols, units, com)
        self.project.add_log("exportar_texto_labchart", archivo=path, canales=list(cols), intervalo=interval,
                             muestras=i1 - i0, comentarios=len(com))
        self.status(f"Texto tipo LabChart exportado: {path} ({len(cols)} canales, {i1 - i0:,} muestras; apertura en "
                    "LabChart no verificada)")
        return path

    def export_png(self, size: str | None = None):
        path, flt = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar figura",
                                                          os.path.join(self._last_dir(), "figura.png"),
                                                          "PNG (*.png);;SVG vectorial (*.svg)")
        if path:
            if path.lower().endswith(".svg") or (flt.startswith("SVG") and not path.lower().endswith(".png")):
                if not path.lower().endswith(".svg"):
                    path += ".svg"
                self.view.export_svg(path)
            else:
                labels = [lab for lab, _w, _d in self.FIGURE_SIZES]
                if size is None and self.interactive():  # sin pantalla (pruebas, guiones) no se pregunta
                    size, ok = QtWidgets.QInputDialog.getItem(self, "Resolución de la figura", "Tamaño del PNG:",
                                                              labels, 1, False)
                    if not ok:
                        return None
                _lab, w_px, dpi = next((x for x in self.FIGURE_SIZES if x[0] == size), self.FIGURE_SIZES[0])
                self.view.export_png(path, w_px, dpi)
            self.project.add_log("exportar_figura", archivo=path)
            self.status(f"Figura exportada: {path}")
        return path

    # L01: (etiqueta, ancho en píxeles, ppp escritos en el archivo); 17 cm es el ancho útil de una página carta o A4
    FIGURE_SIZES = (("Pantalla: 1600 px de ancho", 1600, None),
                    ("Publicación: 300 ppp, 17 cm de ancho (2008 px)", 2008, 300),
                    ("Alta: 600 ppp, 17 cm de ancho (4016 px)", 4016, 600))


def hrv_summary_text(h: dict | None) -> str:
    """U01: HRV temporal en la línea de resumen (NN, pares, pNNx con su denominador; «no evaluable» si no hay)."""
    if not h:
        return ""
    from ..analysis.hrv import summary_text
    return " · <b>HRV</b> " + summary_text(h)


def _flat_provenance(p: dict) -> dict:
    """Fila exportable de procedencia: las partes anidadas (clases del valor y componentes) como columnas o texto."""
    out = {k: v for k, v in p.items() if k not in ("procedencia_valor", "componentes")}
    disp = p.get("n_disponibles") or 0
    for k, v in (p.get("procedencia_valor") or {}).items():
        out[f"n_{k}"] = v
    out["componentes"] = "; ".join(
        f"{kind}: " + ", ".join(f"{c} {100.0 * n / disp:.0f} %" for c, n in cl.items() if n)
        for kind, cl in (p.get("componentes") or {}).items()) if disp else ""
    return out
