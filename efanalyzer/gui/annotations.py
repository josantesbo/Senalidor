"""Marcadores, regiones, cursores y herramientas de inspección de la ventana principal (mixin)."""
from __future__ import annotations

from PySide6 import QtWidgets

from ..core.model import Marker, Region, new_id


class AnnotationsMixin:
    """Métodos de MainWindow sobre regiones y marcadores. Requiere los atributos de MainWindow."""

    # ================================================================ regiones y marcadores
    def regions_for_rec(self):
        return self.project.regions_for(self.rec_id) if self.rec_id else []

    def markers_for_rec(self):
        return self.project.markers_for(self.rec_id) if self.rec_id else []

    def markers_of_kind(self, kind):
        return [m for m in self.markers_for_rec() if m.kind == kind]

    def selected_region(self, kind=None):
        rid = self.regions_panel.selected_id()
        regs = self.regions_for_rec()
        if rid:
            r = next((r for r in regs if r.id == rid), None)
            if r is not None and (kind is None or r.kind == kind):
                return r
        cands = [r for r in regs if kind is None or r.kind == kind]
        return cands[-1] if cands else None

    def new_region(self, kind):
        rec = self.current_recording()
        if rec is None:
            return
        a, b = self.view.x_range()
        w = b - a
        c = (a + b) / 2
        r = Region(new_id("rg"), rec.id, c - 0.1 * w, c + 0.1 * w, kind,
                   f"{'basal' if kind == 'basal' else 'región'} {len(self.regions_for_rec()) + 1}")
        self.push_undo("crear región")
        self.project.regions.append(r)
        self.project.add_log("crear_region", region=r.to_dict())
        self.view.add_region(r.id, r.t_start, r.t_end, kind)
        self.regions_panel.reload(select_id=r.id)
        self.right_tabs.setCurrentWidget(self.regions_panel)
        self._title()

    def update_region_view(self, reg):
        self.view.add_region(reg.id, reg.t_start, reg.t_end, reg.kind)
        self._title()

    def delete_region(self, rid):
        self.push_undo("eliminar región")
        self.project.regions = [r for r in self.project.regions if r.id != rid]
        self.project.add_log("eliminar_region", region_id=rid)
        self.view.remove_region(rid)
        self.regions_panel.reload()
        self._title()

    def _on_region_changed(self, rid, a, b):
        self.push_undo("mover región")
        for r in self.project.regions:
            if r.id == rid:
                r.t_start, r.t_end = float(min(a, b)), float(max(a, b))
                self.project.dirty = True
        self.regions_panel.reload(select_id=rid)
        self._title()

    def _region_menu(self, rid, pos):
        reg = next((r for r in self.project.regions if r.id == rid), None)
        if reg is None:
            return
        self.regions_panel.reload(select_id=rid)
        menu = QtWidgets.QMenu(self)
        menu.addAction("Medir esta región", lambda: self.regions_panel.measure(region_id=rid))
        menu.addAction("Medir en todas las señales visibles",
                       lambda: self.regions_panel.measure(all_visible=True, region_id=rid))
        menu.addAction("Listar en la tabla los eventos de esta región",
                       lambda: self.list_events_in_region(reg.t_start, reg.t_end))
        other = "analisis" if reg.kind == "basal" else "basal"
        menu.addAction("Convertir en región " + ("de análisis" if other == "analisis" else "basal"),
                       lambda: self._convert_region(rid, other))
        menu.addAction("Eliminar región", lambda: self.delete_region(rid))
        menu.exec(pos.toPoint() if hasattr(pos, "toPoint") else pos)

    def _convert_region(self, rid, kind):
        self.push_undo("cambiar tipo de región")
        reg = next(r for r in self.project.regions if r.id == rid)
        reg.kind = kind
        self.project.add_log("cambiar_tipo_region", region_id=rid, kind=kind)
        self.view.add_region(reg.id, reg.t_start, reg.t_end, reg.kind)
        self.regions_panel.reload(select_id=rid)

    def add_markers(self, markers):
        if markers:
            self.push_undo("añadir marcadores")
        self.project.markers.extend(markers)
        if markers:
            self.project.dirty = True
        self.redraw_markers()
        self._title()

    ECG_KINDS = ("R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")

    def delete_markers_by_user(self, ids):
        """1.1.1: eliminación hecha por la persona (menú del marcador o Supr en la lista). Como al moverlos, las
        mediciones ECG de su canal se recalculan; antes quedaban «pendientes de recalcular»."""
        ids = set(ids)
        gone = [m for m in self.project.markers if m.id in ids]
        self.remove_markers(lambda m: m.id in ids)
        done = set()
        for m in gone:
            if m.kind in self.ECG_KINDS and (m.recording_id, m.channel_id) not in done:
                done.add((m.recording_id, m.channel_id))
                self._auto_recalculate(m)

    def remove_markers(self, pred):
        rid = self.rec_id
        if any(m.recording_id == rid and pred(m) for m in self.project.markers):
            self.push_undo("eliminar marcadores")
        before = len(self.project.markers)
        self.project.markers = [m for m in self.project.markers if not (m.recording_id == rid and pred(m))]
        if len(self.project.markers) != before:
            self.project.dirty = True
        self.redraw_markers()
        self._title()

    def _on_marker_moved(self, mid, t):
        target = next((x for x in self.project.markers if x.id == mid), None)
        if target is None:
            return
        self.push_marker_undo("mover marcador", target)
        m = target
        old = m.time
        old_origin = m.origin
        m.time = float(t)
        if m.origin in ("automatico", "asistido"):
            m.origin = "corregido"
        # L01: registro, canal, latido (orden de su R) y variables afectadas, para el informe revisado
        from ..analysis.review_trace import AFFECTS
        rs = sorted((r for r in self.project.markers if r.kind == "R" and r.recording_id == m.recording_id
                     and r.channel_id == m.channel_id), key=lambda r: r.time)
        beat = next((j + 1 for j, r in enumerate(rs) if r.id == (m.id if m.kind == "R" else m.group)), None)
        self.project.add_log("mover_marcador", marker_id=mid, kind=m.kind, de=old, a=m.time,
                             recording_id=m.recording_id, canal_id=m.channel_id, latido=beat,
                             origen_anterior=old_origin, variables=list(AFFECTS.get(m.kind, ())))
        self.view.add_marker(m.id, m.time, m.kind, m.channel_id, m.label, m.origin, True)
        self._auto_recalculate(m, report=True)
        # E101: el evocado sustituye marcadores al recalcular; entonces sí hace falta reconstruir la lista
        if not self.markers_panel.update_row(m):
            self.markers_panel.reload()
        self._schedule_stale_check()
        self._title()

    def _auto_recalculate(self, m, report: bool = False, explain: bool = False):
        """Tras corregir un marcador, actualiza las mediciones afectadas (sin otro paso de deshacer).

        1.2.0: report=True dice en la barra de estado el valor medido en su latido; explain=True (al añadirlo)
        explica en un mensaje visible por qué no se pudo medir, una vez por motivo y sesión."""
        self._undo_hold += 1  # el paso «mover marcador» ya guardó el estado previo
        try:
            self._auto_recalculate_inner(m, report, explain)
        finally:
            self._undo_hold -= 1

    def _auto_recalculate_inner(self, m, report=False, explain=False):
        if m.kind in ("pico_positivo", "pico_negativo", "inicio_respuesta", "fin_respuesta"):
            ev = self.evoked
            key = ev.sig.currentData()
            if (ev.auto.isChecked() and key and self.active_result("evocados")
                    and self.get_signal(key)[2] == m.channel_id):
                ev._measure_signal(key, ev.sig.currentText(), True, ask=False)
                self.status("Mediciones de evocados recalculadas con la corrección manual.")
        elif m.kind in ("R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin"):
            self._recalculate_ecg_of(m, report, explain)

    def _ecg_results_of(self, rec_id, ch_id) -> list[dict]:
        out = []
        for res in (self.project.results.get("ecg_por_registro") or {}).values():
            if not isinstance(res, dict) or res.get("recording_id") != rec_id:
                continue
            ch = res.get("canal_id")
            if ch is None and res.get("senal_clave"):  # resultados muy antiguos sin canal guardado
                try:
                    ch = self.get_signal(res["senal_clave"])[2]
                except Exception:  # noqa: BLE001
                    ch = None
            if ch == ch_id:
                out.append(res)
        return out

    def _marker_feedback(self, title: str, text: str):
        QtWidgets.QMessageBox.information(self, title, text)

    def _explain_once(self, reason: str, text: str, explain: bool):
        """Mensaje visible la primera vez por motivo y sesión; después, solo en la barra de estado."""
        seen = self.__dict__.setdefault("_marker_explained", set())
        self.status(text, 15000)
        if explain and reason not in seen:
            seen.add(reason)
            self._marker_feedback("Marcador añadido sin medición", text)

    def _recalculate_ecg_of(self, m, report=False, explain=False):
        """E101: recalcula solo los resultados del registro y canal del marcador, cada uno con sus parámetros.

        Defecto de 1.0.0: se recalculaba el canal elegido en el panel, aunque el marcador fuera de otro, y con los
        parámetros que el panel tuviera en ese momento. El canal corregido quedaba sin actualizar y otro cambiaba.
        1.2.0 (Isac, 1.1.1: «el marcador aparece pero no la medición»): también se recalculan los resultados de
        versiones anteriores, el canal sin cálculo previo se calcula con el panel y, si no se puede medir, se dice."""
        rec = self.current_recording()
        if rec is None or m.recording_id != rec.id:
            return
        if not self.ecg.auto.isChecked():
            self._explain_once("auto", "El marcador se guardó, pero el recálculo automático está desactivado (panel "
                               "ECG › «Recalcular intervalos al corregir un marcador»). Actívelo o pulse "
                               "«Calcular» en el panel ECG.", explain)
            return
        n_r = len(self.ecg._r_markers(m.channel_id))
        if n_r < 2 and m.kind == "R":
            # 1.2.1: marcando los R a mano, el primero no merece el aviso «no hay picos R» (es lo que se está haciendo)
            self.status("R añadido. Con al menos dos R en el canal se miden RR, FC y los intervalos de cada latido.")
            return
        if n_r < 2:
            self._explain_once("sin_r", "El marcador se guardó, pero en este canal no hay picos R, así que todavía no "
                               "hay latidos donde medirlo. Detecte los R (panel ECG › «Detectar R») o márquelos con "
                               "el tipo «R». Después, cada QRS_inicio, QRS_fin, P o T que añada se mide al momento.",
                               explain)
            return
        results = self._ecg_results_of(rec.id, m.channel_id)
        done, pending = 0, 0
        for res in results:
            target = self.ecg.stored_target(res)
            if target is None:
                pending += 1
                continue
            self.ecg.compute(silent=True, target=target)
            done += 1
        if not results:
            target = self.ecg.target_for_channel(m.channel_id)
            if target is not None:
                self.ecg.compute(silent=True, target=target)
                done += 1
        if not done:
            self._explain_once("sin_parametros", "El marcador se guardó, pero el resultado ECG de este canal no se "
                               "pudo recalcular solo. Pulse «Calcular» en el panel ECG para medirlo.", explain)
            return
        if report and m.kind != "R":
            self._report_marker_value(m)

    def _report_marker_value(self, m):
        """Barra de estado: «Latido 12: QRS = 84 ms · QT = N/D (falta T_fin)» y el latido seleccionado en la tabla."""
        import numpy as np

        from ..analysis import ecg as G
        from ..analysis import overlay as O
        rs = self.ecg._r_markers(m.channel_id)
        k = O.beat_index_by_time(m.kind, m.time, np.array([r.time for r in rs]))
        res = next(iter(self._ecg_results_of(m.recording_id, m.channel_id)), None)
        if k is None or res is None:
            return
        rows = res.get("filas") or []
        parts = []
        for name, (a, b, nxt) in G.INTERVALS.items():
            if m.kind not in (a, b):
                continue
            j = k - 1 if (nxt and m.kind == b) else k
            if not 0 <= j < len(rows):
                continue
            v = rows[j].get(name) or {}
            label = name.replace("_PQ", "/PQ").replace("_", " ")
            if v.get("valor") is not None:
                parts.append(f"{label} = {v['valor']:.0f} ms")
            else:
                why = (v.get("nota") or "").replace("falta marcador: ", "falta ")
                parts.append(f"{label} = N/D ({why})" if why else f"{label} = N/D")
        if not parts or not 0 <= k < len(rows):
            if not 0 <= k < len(rows):
                self.status(f"{m.kind} añadido fuera de los latidos detectados (antes del primer R o después del "
                            "último): no entra en ninguna medición.", 12000)
            return
        try:
            t_r = (rows[k].get("t_R") or {}).get("valor")
            if t_r is not None:
                key = next((tr.key for tr in self.view.traces if tr.channel_id == m.channel_id), None)
                self.select_result_at(t_r, key)
        except Exception:  # noqa: BLE001  (la selección es una ayuda; el valor ya está calculado)
            pass
        self.status(f"Latido {k + 1}: " + " · ".join(parts), 15000)

    def _on_plot_clicked(self, t, key):
        if not self.a_marker.isChecked():
            self.select_result_at(t, key)  # gráfica → tabla: selecciona el evento o latido bajo el clic
            return
        rec = self.current_recording()
        if rec is None:
            return
        kind = self.marker_kind.currentData()
        tr = next((tr for tr in self.view.traces if tr.key == key), None)
        if str(key).startswith("ext:"):
            self.status("Los marcadores se añaden sobre los canales del registro activo, no sobre los sincronizados.")
            return
        ch = None if kind in ("evento", "nota") else (tr.channel_id if tr else None)
        label = ""
        if kind == "nota":
            label, ok = QtWidgets.QInputDialog.getText(self, "Nota", "Texto de la nota:")
            if not ok:
                return
        t = rec.t0 + round((t - rec.t0) * rec.fs) / rec.fs  # ajustar a la muestra más cercana
        m = Marker(new_id("mk"), rec.id, float(t), kind, ch, label, "manual")
        self.project.add_log("añadir_marcador", marker=m.to_dict())
        self.add_markers([m])
        # 1.1.1: un marcador ECG añadido a mano entra en las mediciones de su latido al momento, como al moverlo.
        # Antes el resultado quedaba «pendiente de recalcular» hasta recalcular en el panel ECG.
        if kind in self.ECG_KINDS:
            self._auto_recalculate(m, report=True, explain=True)

    def _marker_menu(self, mid, pos):
        m = next((m for m in self.project.markers if m.id == mid), None)
        if m is None:
            return
        menu = QtWidgets.QMenu(self)
        menu.addAction(f"{m.kind} · t = {m.time:.6f} s · {m.origin}").setEnabled(False)
        beat, excl = self.markers_panel.ecg_context()  # P0-02: latido propietario y causa de exclusión
        n_beat = beat.get(m.id if m.kind == "R" else m.group)
        if n_beat:
            menu.addAction(f"Latido {n_beat}" + ("" if m.kind == "R" else " (para el que se creó)")).setEnabled(False)
        if mid in excl:
            menu.addAction("Excluido del cálculo ECG: " + excl[mid]).setEnabled(False)
            menu.addAction("(Arrástrelo antes del R intermedio o elimine ese R y recalcule)").setEnabled(False)
        menu.addAction("Confirmar (marcar como revisado)", lambda: self._confirm_marker(mid))
        menu.addAction("Editar etiqueta…", lambda: self.label_markers([mid]))
        menu.addAction("Eliminar marcador", lambda: self.delete_markers_by_user({mid}))
        menu.exec(pos.toPoint() if hasattr(pos, "toPoint") else pos)

    def label_markers(self, ids, label: str | None = None) -> int:
        """Pone la misma etiqueta (p. ej. «20 V») a varios marcadores; con label=None la pide."""
        ids = set(ids)
        ms = [m for m in self.project.markers if m.id in ids]
        if not ms:
            return 0
        if label is None:
            label, ok = QtWidgets.QInputDialog.getText(self, "Etiqueta", "Etiqueta (por ejemplo, condición o "
                                                       "voltaje de estímulo):", text=ms[0].label)
            if not ok:
                return 0
        self.push_undo("etiquetar marcadores")
        for m in ms:
            m.label = label.strip()
        self.project.add_log("etiquetar_marcadores", n=len(ms), etiqueta=label.strip())
        self.redraw_markers()
        return len(ms)

    def _confirm_marker(self, mid):
        self.push_undo("confirmar marcador")
        for m in self.project.markers:
            if m.id == mid:
                m.origin = "manual"
        self.project.add_log("confirmar_marcador", marker_id=mid)
        self.redraw_markers()

    def _toggle_cursors(self, on):
        self.view.set_cursors(on)
        if not on:
            self.cursor_ab.setText("")

    def _on_cursors(self, ta, tb):
        rec = self.current_recording()
        if rec is None:
            return
        dt = tb - ta
        parts = [f"A = {ta:.6f} s", f"B = {tb:.6f} s", f"Δt = {dt * 1000:.4f} ms"]
        if dt != 0:
            parts.append(f"1/Δt = {1 / abs(dt):.4g} Hz")
        for tr in self.view.traces[:6]:
            va, vb = tr.value_at(ta), tr.value_at(tb)  # cada traza con su propio eje de tiempo
            if va is None or vb is None:
                continue
            parts.append(f"Δ{tr.label.split(' (')[0]} = {vb[1] - va[1]:.5g} {tr.unit}")
        self.cursor_ab.setText("   ".join(parts))

    def show_trend(self):
        from .tools import TrendDialog, trend_sources
        if not trend_sources(self):
            QtWidgets.QMessageBox.information(self, "Tendencia", "Aún no hay mediciones de evocados ni de ECG.")
            return
        TrendDialog(self, self).exec()

    def show_input_output(self):
        from .tools import InputOutputDialog
        self._io_dialog = InputOutputDialog(self, self)
        self._io_dialog.exec()
        return self._io_dialog

    def show_spectrum(self):
        if self.current_recording() is None:
            return
        from .tools import SpectrumDialog
        SpectrumDialog(self, self).exec()

    def goto_time(self):
        rec = self.current_recording()
        if rec is None:
            return
        t, ok = QtWidgets.QInputDialog.getDouble(self, "Ir a tiempo", "Tiempo (s):", rec.t0, rec.t0,
                                                 rec.t0 + rec.duration, 6)
        if ok:
            a, b = self.view.x_range()
            h = (b - a) / 2
            self.view.set_x_range(t - h, t + h)
