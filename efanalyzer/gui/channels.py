"""Presentación de canales: color, orden, superposición y canales de otros registros sincronizados por tiempo.

Todo es presentación: los datos, su orden en el registro y su frecuencia no cambian. Se guarda en
project.results["ui_canales"]:
- props: {clave: {"color": "#rrggbb", "orden": n}}
- superpuestos: {clave_origen: clave_destino} (un nivel: el destino no puede estar superpuesto a su vez)
- sincronizados: [id de registro] cuyos canales se dibujan junto al registro activo, cada uno con sus tiempos
"""
from __future__ import annotations

from PySide6 import QtGui, QtWidgets

from ..core.sync import compatible_units, no_cycles, sync_info
from .signal_view import Trace


class ChannelLayoutMixin:
    def ui_channels(self) -> dict:
        ui = self.project.results.setdefault("ui_canales", {})
        ui.setdefault("props", {})
        ui.setdefault("superpuestos", {})
        ui.setdefault("sincronizados", [])
        return ui

    # ------------------------------------------------------------ trazas
    def arrange_traces(self, traces: list[Trace]) -> list[Trace]:
        """Aplica color, orden y superposición guardados."""
        ui = self.ui_channels()
        props, sup = ui["props"], ui["superpuestos"]
        for tr in traces:
            c = props.get(tr.key, {}).get("color")
            if c:
                tr.color = c
        pos = {tr.key: i for i, tr in enumerate(traces)}
        traces = sorted(traces, key=lambda tr: (props.get(tr.key, {}).get("orden", pos[tr.key]), pos[tr.key]))
        by_key = {tr.key: tr for tr in traces}
        out = []
        for tr in traces:
            dst = sup.get(tr.key)
            if dst in by_key and dst != tr.key and dst not in sup:
                # en el eje del canal anfitrión: mismas dimensiones, quizá otro prefijo (µV en un panel de mV)
                from ..core import units as U
                try:
                    f = U.factor(tr.unit, by_key[dst].unit) if tr.unit != by_key[dst].unit else 1.0
                except U.UnitError:
                    f = 1.0
                by_key[dst].extras.append((tr.label, tr.t, tr.y * f if f != 1.0 else tr.y, tr.color))
            else:
                out.append(tr)
        return out

    def scale_traces(self, traces: list[Trace]) -> list[Trace]:
        """Unidades de presentación en los ejes: copia escalada de lo que se dibuja (los datos no cambian)."""
        from ..core import units as U
        prefs = self.display_units()
        if not prefs:
            return traces
        for tr in traces:
            v, dst = U.to_display(1.0, tr.unit, prefs)
            if dst == tr.unit or v == 1.0:
                continue
            tr.y = tr.y * v
            if tr.ref_y is not None:
                tr.ref_y = tr.ref_y * v
            tr.extras = [(lab, tx, yx * v, col) for lab, tx, yx, col in tr.extras]
            tr.label = tr.label.replace(f"({tr.unit})", f"({dst})", 1)
            tr.unit, tr.scale = dst, tr.scale * v
        return traces

    def external_traces(self, rec) -> list[Trace]:
        """Canales de los registros sincronizados (salvo el activo), con su propio eje de tiempo."""
        from . import theme
        out = []
        th = theme.current()
        for rid in list(self.ui_channels()["sincronizados"]):
            if rid == rec.id:
                continue
            try:
                other = self.project.recording(rid)
            except KeyError:
                self.ui_channels()["sincronizados"].remove(rid)
                continue
            t = self._time(other)
            info = sync_info(rec, other)
            mark = "" if info["comparable"] else " ⚠"
            for i, c in enumerate(other.channels):
                key = f"ext:{other.id}:{c.id}"
                if key in self.hidden:
                    continue
                color = self.ui_channels()["props"].get(key, {}).get("color") or th["traces"][(i + 3) % len(th["traces"])]
                out.append(Trace(key, f"«{other.name}» {c.name} ({c.unit}) · {other.fs:g} Hz{mark}", c.unit, t, c.data,
                                 None, f"ext:{c.id}", color))
        return out

    # ------------------------------------------------------------ acciones
    def set_channel_color(self, key: str, color: str | None = None):
        if color is None:
            cur = self.ui_channels()["props"].get(key, {}).get("color")
            c = QtWidgets.QColorDialog.getColor(QtGui.QColor(cur) if cur else QtGui.QColor("#1f4e79"), self,
                                                "Color del canal")
            if not c.isValid():
                return
            color = c.name()
        self.ui_channels()["props"].setdefault(key, {})["color"] = color
        self.project.add_log("color_de_canal", canal=key, color=color)
        self.refresh_view()

    def move_channel(self, key: str, delta: int):
        """Sube (delta < 0) o baja un canal en el orden de presentación."""
        keys = [tr.key for tr in self.view.traces if not tr.key.startswith("ext:")]
        if key not in keys:
            return
        i = keys.index(key)
        j = min(max(i + delta, 0), len(keys) - 1)
        if i == j:
            return
        keys.insert(j, keys.pop(i))
        props = self.ui_channels()["props"]
        for n, k in enumerate(keys):
            props.setdefault(k, {})["orden"] = n
        self.project.add_log("orden_de_canales", orden=keys)
        self.project.dirty = True
        self.refresh_view()

    def reset_channel_layout(self):
        ui = self.ui_channels()
        for p in ui["props"].values():
            p.pop("orden", None)
            p.pop("color", None)
        ui["superpuestos"].clear()
        self.project.add_log("presentacion_de_canales_restablecida")
        self.refresh_view()

    def superpose(self, src: str, dst: str | None) -> bool:
        """Dibuja src dentro del panel de dst (None: deshace). Exige unidades compatibles y un solo nivel."""
        sup = self.ui_channels()["superpuestos"]
        if dst is None:
            sup.pop(src, None)
            self.refresh_view()
            return True
        u_src, u_dst = self._unit_of_key(src), self._unit_of_key(dst)
        if not compatible_units(u_src, u_dst):
            self.status(f"No se superponen: unidades {u_src} y {u_dst} no son de la misma magnitud.")
            return False
        trial = {k: v for k, v in sup.items() if k != src}
        trial[src] = dst
        # un solo nivel: ni el destino puede estar superpuesto, ni el origen puede alojar a otros
        if src == dst or dst in trial or src in (v for k, v in trial.items() if k != src) or not no_cycles(trial):
            self.status("No se superpone: un canal superpuesto no puede alojar otros ni superponerse en uno superpuesto.")
            return False
        sup[src] = dst
        self.project.add_log("superponer_canal", origen=src, destino=dst)
        self.refresh_view()
        return True

    def _unit_of_key(self, key: str) -> str:
        kind, _, ident = key.partition(":")
        rec = self.current_recording()
        if kind == "orig" and rec is not None:
            try:
                return rec.channel(ident).unit
            except KeyError:
                return ""
        if kind == "der":
            d = next((d for d in self.project.derived if d.id == ident), None)
            if d is not None:
                try:
                    return self.cache.get(self.project, d)[1]
                except Exception:  # noqa: BLE001
                    return ""
        return ""

    def set_synchronized(self, rid: str, on: bool):
        ui = self.ui_channels()
        rec = self.current_recording()
        if on and rid not in ui["sincronizados"]:
            ui["sincronizados"].append(rid)
            if rec is not None and rid != rec.id:
                info = sync_info(rec, self.project.recording(rid))
                if info["comparable"] is not True:
                    QtWidgets.QMessageBox.information(
                        self, "Canales sincronizados por tiempo",
                        "Los canales se dibujan con el eje de tiempo de su propio archivo, sin remuestrear.\n\n"
                        f"Aviso: {info['motivo']}.\nNo se calcula ningún desplazamiento a partir de las señales.")
        elif not on and rid in ui["sincronizados"]:
            ui["sincronizados"].remove(rid)
        self.project.add_log("sincronizar_registro", recording_id=rid, mostrar=bool(on))
        self.refresh_view()

    def copy_events_from(self, rid: str, confirm: bool | None = None) -> int:
        """Copia los eventos de otro registro al activo, por tiempo y sin remuestrear (p. ej., el canal de estímulo
        se grabó en otro archivo o a otra frecuencia). Se niega si los tiempos no son comparables; si no se puede
        confirmar, pide conformidad (confirm=True la da por dada)."""
        from ..core.model import Marker, new_id
        rec = self.current_recording()
        if rec is None or rid == rec.id:
            return 0
        other = self.project.recording(rid)
        info = sync_info(rec, other)
        if info["comparable"] is False:
            QtWidgets.QMessageBox.warning(self, "Copiar eventos", f"No se copian: {info['motivo']}.")
            return 0
        if info["comparable"] is None:
            if confirm is None:
                confirm = QtWidgets.QMessageBox.question(
                    self, "Copiar eventos", f"Aviso: {info['motivo']}.\n\n¿Copiar igualmente los eventos usando la "
                    "columna de tiempo de cada archivo?") == QtWidgets.QMessageBox.StandardButton.Yes
            if not confirm:
                return 0
        t_end = rec.t0 + rec.duration
        src = [m for m in self.project.markers_for(rid) if m.kind == "evento"]
        new = [Marker(new_id("mk"), rec.id, m.time, "evento", None, m.label or f"de «{other.name}»", "importado")
               for m in src if rec.t0 <= m.time < t_end]
        if new:
            self.add_markers(new)
        self.project.add_log("copiar_eventos_de_registro", origen=rid, destino=rec.id, n=len(new),
                             fuera_del_registro=len(src) - len(new), base_temporal=info["motivo"])
        self.status(f"{len(new)} eventos copiados de «{other.name}» ({len(src) - len(new)} fuera del registro activo). "
                    f"Base temporal: {info['motivo']}.", 15000)
        return len(new)

    LEADS = ("I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6")

    def lead_of(self, ch_id: str) -> str:
        return self.ui_channels().setdefault("derivaciones", {}).get(ch_id, "")

    def lead_suffix(self, ch_id: str) -> str:
        lead = self.lead_of(ch_id)
        princ = " principal" if self.ecg_principal() == ch_id and lead else ""
        return f" · derivación {lead}{princ}" if lead else ""

    def ecg_principal(self, rec_id: str | None = None) -> str | None:
        return self.ui_channels().setdefault("ecg_principal", {}).get(rec_id or self.rec_id)

    def set_lead(self, ch_id: str, lead: str | None = None, principal: bool | None = None):
        """Nombre de la derivación de un canal de ECG y, si se pide, derivación principal del registro."""
        ui = self.ui_channels()
        if lead is None:
            items = list(self.LEADS) + ["(otra: escriba)", "(ninguna)"]
            cur = self.lead_of(ch_id)
            lead, ok = QtWidgets.QInputDialog.getItem(self, "Derivación de ECG", "Derivación de este canal:", items,
                                                      items.index(cur) if cur in items else 1, True)
            if not ok:
                return
        lead = "" if lead in ("(ninguna)", "(otra: escriba)") else lead.strip()
        ui.setdefault("derivaciones", {})[ch_id] = lead
        if principal is not None:
            pr = ui.setdefault("ecg_principal", {})
            if principal:
                pr[self.rec_id] = ch_id
            elif pr.get(self.rec_id) == ch_id:
                pr.pop(self.rec_id)
        self.project.add_log("derivacion_ecg", canal=ch_id, derivacion=lead, principal=principal)
        self.project.dirty = True
        self.refresh_all()

    def channel_menu_actions(self, menu: QtWidgets.QMenu, key: str):
        """Entradas de presentación en el menú contextual de un canal del árbol."""
        kind, _, cid = key.partition(":")
        rec = self.current_recording()
        if kind == "orig" and rec is not None and any(c.id == cid and c.role == "ecg" for c in rec.channels):
            e = menu.addMenu("Derivación de ECG")
            e.addAction("Nombre de la derivación…", lambda: self.set_lead(cid))
            is_p = self.ecg_principal() == cid
            e.addAction("Quitar como principal" if is_p else "Usar como derivación principal",
                        lambda: self.set_lead(cid, self.lead_of(cid) or "(ninguna)", not is_p))
        p = menu.addMenu("Presentación")
        p.addAction("Color…", lambda: self.set_channel_color(key))
        p.addAction("Subir", lambda: self.move_channel(key, -1))
        p.addAction("Bajar", lambda: self.move_channel(key, +1))
        sup = self.ui_channels()["superpuestos"]
        if key in sup:
            p.addAction("Separar en su propio panel", lambda: self.superpose(key, None))
        else:
            s = p.addMenu("Superponer en el panel de…")
            u = self._unit_of_key(key)
            n = 0
            for tr in self.view.traces:
                if tr.key == key or tr.key in sup or tr.key.startswith("ext:"):
                    continue
                a = s.addAction(tr.label, lambda dst=tr.key: self.superpose(key, dst))
                if not compatible_units(u, tr.unit):
                    a.setEnabled(False)
                    a.setToolTip("Unidad de otra magnitud")
                n += 1
            if not n:
                s.setEnabled(False)
        p.addSeparator()
        p.addAction("Restablecer colores, orden y superposiciones", self.reset_channel_layout)
