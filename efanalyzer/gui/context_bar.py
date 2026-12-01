"""Barra de contexto (L01): qué registro, canal, especie y preajuste se usan, si el ECG está al día, cuántos
latidos sostienen cada intervalo, qué falta revisar y qué versión se ejecuta.

Solo lee el estado del proyecto y de los paneles. No calcula ni modifica mediciones.
"""
from __future__ import annotations

import html

from PySide6 import QtCore, QtWidgets

from ..analysis import availability as AV
from ..buildinfo import version_label

OK, INFO, WARN = "ok", "info", "aviso"
COMPACT_SKIP = ("Proyecto", "Aviso")  # van en la ayuda emergente, no en la línea visible


def context_items(win) -> list[tuple[str, str, str]]:
    """[(etiqueta, valor, nivel)] para la barra. nivel: «ok», «info» o «aviso»."""
    items = []
    rec = win.current_recording()
    proj = win.project
    items.append(("Proyecto", (proj.name or "sin nombre") + (" (sin guardar)" if proj.dirty else ""), INFO))
    if rec is None:
        items.append(("Registro", "ninguno: importe un registro (Ctrl+I)", WARN))
        items.append(("Versión", version_label(), INFO))
        return items
    items.append(("Registro", rec.name + (" · DATOS SINTÉTICOS" if rec.source.synthetic else ""), INFO))
    if getattr(win, "workspace", None) == "presion" and hasattr(win, "pressure"):
        return items + pressure_items(win, rec)
    ecg = getattr(win, "ecg", None)
    chan = ecg.sig.currentText() if ecg is not None and ecg.sig.count() else ""
    items.append(("Canal ECG", chan or "ninguno", INFO if chan else WARN))
    from .automation import species_of
    sp, src = species_of(rec, proj)
    preset = ecg.preset.currentData() if ecg is not None else None
    if sp is None:
        items.append(("Especie", "no confirmada", WARN))
    else:
        items.append(("Especie", f"{AV.SPECIES_TEXT.get(sp, sp)} ({src})", OK))
    if preset:
        lvl = WARN if (sp and preset != sp) else (WARN if sp is None else OK)
        items.append(("Preajuste ECG", AV.SPECIES_TEXT.get(preset, preset), lvl))
    # P02: el resultado del registro y canal activos (antes, el último cálculo de cualquier registro)
    res = (win.active_result("ecg") if hasattr(win, "active_result") else None) or {}
    if res and res.get("recording_id") == rec.id:
        stale = win.ecg_results_stale() if hasattr(win, "ecg_results_stale") else None
        items.append(("ECG", "pendiente de recalcular" if stale else "al día" if stale is False
                      else "calculado", WARN if stale else OK))
        q = res.get("calidad_ecg")  # S100 (S7): la calidad, visible antes de interpretar los resultados
        if q:
            lvl = WARN if q["calidad"] in ("Deficiente", "No evaluable") else (OK if q["calidad"] == "Buena" else INFO)
            items.append(("Calidad", f"{q['calidad']} ({q['porcentaje_utilizable']:g} % utilizable)", lvl))
        s = res.get("resumen") or {}
        n = s.get("n_latidos")
        parts = [f"{k} {s.get(k + '_n', 0)}" for k in ("QRS", "PR_PQ", "QT", "TQ")]
        items.append(("Latidos", f"{n} (n con valor: " + ", ".join(parts) + ")", INFO))
        disp = res.get("disponibilidad") or AV.availability(res.get("filas") or [])
        pend = sum(1 for r in res.get("filas") or [] if any(
            isinstance(r.get(k), dict) and r[k].get("estado") == "pendiente_revision" for k in AV.INTERVALS))
        nd = [k for k, d in disp.items() if k != "RR" and d.get("latidos") and not d.get("con_valor")]
        items.append(("Pendientes", f"{pend} latidos" + (f" · sin valores: {', '.join(nd)}" if nd else ""),
                      WARN if nd else INFO))
        if any("REQUIERE REVISIÓN" in a for a in res.get("advertencias") or []):  # P02: aviso D3 visible
            items.append(("Revisión", "REQUIERE REVISIÓN: latidos incoherentes (posible ruido)", WARN))
        sp_warn = AV.species_warning(res.get("especie"))
        if sp_warn:
            items.append(("Aviso", sp_warn, WARN))  # solo en la ayuda emergente (COMPACT_SKIP)
    else:
        from ..core.active_results import channels_with_results
        other = [c for c in channels_with_results(proj.results, "ecg", rec.id) if c != chan]
        if other:
            items.append(("ECG", "sin calcular en este canal (calculado en: " + ", ".join(other) + ")", INFO))
        else:
            items.append(("ECG", "sin calcular en este registro", INFO))
    from ..core.active_results import unattributed
    n_orphan = unattributed(proj.results, "ecg", [r.id for r in proj.recordings])
    if n_orphan:
        items.append(("Aviso", f"{n_orphan} resultado(s) ECG sin registro identificable (proyecto antiguo): no se "
                      "muestran en ningún registro; recalcule en el registro que corresponda", WARN))
    items.append(("Versión", version_label(), INFO))
    return items


def pressure_items(win, rec) -> list[tuple[str, str, str]]:
    """E110 (rediseño, fase C): en el espacio Presión la barra habla de presión, no del ECG."""
    from .automation import species_of
    from .pressure_panel import MIN_VALID_PCT
    items = []
    p = win.pressure
    chan = p.sig.currentText() if p.sig.count() else ""
    items.append(("Canal de presión", chan or "ninguno", INFO if chan else WARN))
    sp, src = species_of(rec, win.project)
    items.append(("Especie", "no confirmada", WARN) if sp is None else
                 ("Especie", f"{AV.SPECIES_TEXT.get(sp, sp)} ({src})", OK))
    res = (win.active_result("presion") if hasattr(win, "active_result") else None) or {}
    if res and res.get("recording_id") == rec.id:
        s = res.get("resumen") or {}
        items.append(("Presión", "calculada", OK))
        if s.get("tipo_presion") != "aislados" and s.get("n_pulsos"):
            pct = s.get("pct_validos") or 0.0
            items.append(("Pulsos", f"{s.get('n_validos', 0)} de {s.get('n_pulsos', 0)} válidos ({pct:.0f} %)",
                          WARN if pct < MIN_VALID_PCT else OK))
        if res.get("avisos"):
            items.append(("Revisión", f"{len(res['avisos'])} aviso(s) del análisis", WARN))
    else:
        items.append(("Presión", "sin calcular en este registro", INFO))
    items.append(("Versión", version_label(), INFO))
    return items


class ContextBar(QtWidgets.QLabel):
    """Una línea (con salto si no cabe) con el contexto de trabajo; el detalle va en la ayuda emergente."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("barra_contexto")
        self.setWordWrap(True)
        self.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setMargin(3)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Maximum)

    # la barra nunca debe pedir anchura: ocupa la que deja la gráfica y salta de línea (paneles iniciales en su
    # mínimo a 1366×768 al 125 %, prueba de UX5)
    def sizeHint(self):
        h = super().sizeHint()
        return QtCore.QSize(80, h.height())

    def minimumSizeHint(self):
        h = super().minimumSizeHint()
        return QtCore.QSize(0, h.height())

    # E110 (rediseño, fase A): etiquetas cortas en lugar de un párrafo. El detalle completo sigue en la ayuda emergente
    # y la versión, en el título de la ventana.
    CHIP_SKIP = COMPACT_SKIP + ("Versión",)

    @staticmethod
    def chip_text(lab: str, val: str) -> str:
        if lab == "Registro":
            return val
        if lab == "Latidos":
            return val.split(" (")[0] + " latidos"
        if lab == "Especie":
            return val.split(" (")[0]
        if lab == "Pendientes":
            return val.replace(" latidos", "") + " por revisar"
        if lab == "Calidad":
            return f"Calidad: {val.split(' (')[0]}"
        if lab == "Pulsos":
            return val.replace(" válidos", " pulsos válidos")
        return f"{lab}: {val}"

    def refresh(self):
        from . import theme
        th = theme.current()
        dark = theme.name() == "oscuro"
        colors = {OK: ("#173b34", "#a8eadc") if dark else ("#e2f3ee", "#1d5c47"),
                  INFO: ("#1a242b", th["text"]) if dark else ("#eef3f4", th["text"]),
                  WARN: ("#3a3010", "#e8d48a") if dark else ("#fff4d6", "#7a5b00")}
        try:
            items = context_items(self.win)
        except Exception as e:  # noqa: BLE001 - la barra nunca debe impedir trabajar
            items = [("Contexto", f"no disponible ({type(e).__name__})", WARN)]
        out = []
        for lab, val, lvl in items:
            if lab in self.CHIP_SKIP or (lab == "Preajuste ECG" and lvl == OK):  # coincide con la especie: no se repite
                continue
            bg, fg = colors.get(lvl, colors[INFO])
            # espacios no separables: una etiqueta nunca se parte entre dos líneas
            txt = html.escape(("⚠ " if lvl == WARN else "") + self.chip_text(lab, val)).replace(" ", "&nbsp;")
            weight = "600" if lab == "Registro" or lvl == WARN else "500"
            out.append(f"<span style='background-color:{bg}; color:{fg}; font-weight:{weight}'>&nbsp;{txt}&nbsp;</span>")
        self.setText(" &nbsp;".join(out))
        self.setToolTip("\n".join(f"{lab}: {val}" for lab, val, _ in items))
        ecg = getattr(self.win, "ecg", None)
        if ecg is not None and hasattr(ecg, "update_steps") and getattr(self.win, "workspace", None) != "presion":
            ecg.update_steps(self.steps_state(items))

    @staticmethod
    def steps_state(items) -> dict:
        """E110 (rediseño, fase B): qué pasos del flujo ECG están hechos, a partir de los mismos datos de la barra."""
        d = {lab: (val, lvl) for lab, val, lvl in items}
        st = {}
        if "Registro" in d and d["Registro"][1] != WARN:
            st[1] = (OK, "")
        if "Especie" in d:
            sp_ok = d["Especie"][1] == OK and d.get("Canal ECG", ("", WARN))[1] != WARN
            st[2] = (OK, "") if sp_ok else (WARN, "especie no confirmada" if d["Especie"][1] == WARN else "")
        ecg = d.get("ECG", ("", INFO))
        if ecg[0].startswith(("al día", "calculado")):
            st[3] = (OK, "")
        elif ecg[0].startswith("pendiente"):
            st[3] = (WARN, "pendiente de recalcular")
        if 3 in st and "Pendientes" in d:
            n = d["Pendientes"][0].split(" ")[0]
            st[4] = (OK, "") if n == "0" and "Revisión" not in d else (WARN, f"{n} por revisar")
        return st
