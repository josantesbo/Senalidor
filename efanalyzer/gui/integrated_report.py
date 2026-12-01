"""E101 (E3): INFORME INTEGRADO DEL ESTUDIO (petición de Isac).

Reúne, para exactamente los registros y canales elegidos: portada, resumen general, ECG completo, latido representativo,
presión con pulso representativo, resultados y trazabilidad. Lee los resultados ya calculados: no recalcula ni cambia
ningún valor, y solo incluye lo que cada registro tiene realmente.
"""
from __future__ import annotations

import base64
import csv
import html
import math
import os
import shutil
from dataclasses import dataclass

import numpy as np

from .. import APP_NAME, APP_NOTICE
from ..analysis import representative as RP
from ..buildinfo import version_label
from ..core.compute import DerivedCache
from ..core.model import now_iso
from ..core.scope import manifest_of, scoped_project
from . import report_figures as F
from ..io.shareable import strip_paths

MODULES = ("ecg", "presion")
CORRECTED = ("corregido", "manual")
MANUAL_ACTIONS = {"mover_marcador": "marcador movido", "corregir_fiducial_latido": "fiducial corregido",
                  "deshacer": "deshacer", "rehacer": "rehacer", "confirmar_marcador": "marcador confirmado"}
CSS = """body{font-family:'Segoe UI',Arial,sans-serif;color:#12303f;margin:28px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;border-bottom:2px solid #0f6b78;padding-bottom:3px;margin-top:26px}
h3{font-size:16px;margin:16px 0 4px}table{border-collapse:collapse;font-size:12px;margin:6px 0}
th{background:#e6f1f2;text-align:left}th,td{border:1px solid #c8d5da;padding:3px 6px}
.nota{color:#55666f;font-size:12px}.aviso{background:#fff3cd;padding:5px 8px;font-size:12px}
figure{margin:8px 0}figcaption{color:#55666f;font-size:12px}img{max-width:100%}
.pagina{page-break-before:always}"""


@dataclass
class IntegratedOptions:
    recording_ids: list | None = None   # None = todos los incluidos en exportaciones
    channels: dict | None = None        # {registro: claves «orig:…»/«der:…»}; None = todos
    modules: tuple = MODULES
    full_signal: bool = True
    representative: bool = True
    detail_panels: bool = True
    traceability: bool = True
    anonymize: bool = False
    period: tuple | None = None         # (inicio_s, fin_s) sobre el tiempo de cada registro; None = registro completo
    annexes: bool = False               # carpeta con figuras SVG y PNG, y tablas XLSX y CSV


def _span(rec, o) -> tuple | None:
    """Tramo del registro que entra en el informe; None si el periodo no lo toca."""
    a, b = float(rec.t0), float(rec.t0) + float(rec.duration)
    if not o.period:
        return a, b
    a2, b2 = max(a, float(o.period[0])), min(b, float(o.period[1]))
    return (a2, b2) if b2 > a2 else None


def _rows_in(rows, mod: str, span: tuple) -> list:
    key = "t_R" if mod == "ecg" else "t_pie_s"
    return [r for r in rows or [] if (r.get(key) or {}).get("valor") is not None
            and span[0] <= r[key]["valor"] <= span[1]]


def _e(v) -> str:
    return html.escape("" if v is None else str(v))


def _n(v, nd=1) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "N/D"
    return f"{v:.{nd}f}"


def _table(head, rows) -> str:
    out = ["<table><tr>" + "".join(f"<th>{_e(h)}</th>" for h in head) + "</tr>"]
    out += ["<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows]
    return "".join(out) + "</table>"


def _signal(view, cache, rec, res):
    """(datos, unidad) del canal exacto del resultado; None si ya no existe."""
    key = str(res.get("senal_clave") or (f"orig:{res['canal_id']}" if res.get("canal_id") else ""))
    kind, _, cid = key.partition(":")
    if kind == "orig":
        ch = next((c for c in rec.channels if c.id == cid), None)
        return (ch.data, ch.unit) if ch is not None else None
    if kind == "der":
        d = next((d for d in view.derived if d.id == cid and d.recording_id == rec.id), None)
        return cache.get(view, d) if d is not None else None
    return None


def _entries(view, section, rid) -> list[dict]:
    vals = (view.results.get(section) or {}).values()
    return sorted((r for r in vals if isinstance(r, dict) and r.get("recording_id") == rid),
                  key=lambda r: str(r.get("senal")))


def _bad_windows(res) -> list[tuple[float, float]]:
    return [(w["t_inicio_s"], w["t_fin_s"]) for w in (res.get("calidad_ecg") or {}).get("ventanas") or []
            if w.get("calidad") in RP.BAD_SEGMENT]


def _bad_pulses(res) -> list[tuple[float, float]]:
    rows, out = res.get("filas") or [], []
    for i, r in enumerate(rows):
        a = (r.get("t_pie_s") or {}).get("valor")
        if r.get("excluido") and a is not None:
            nxt = (rows[i + 1].get("t_pie_s") or {}).get("valor") if i + 1 < len(rows) else None
            out.append((a, nxt if nxt is not None else a))
    return out


def _detail_windows(rec, rr_s, bad, span=None) -> list[tuple[str, float, float]]:
    """Paneles detallados: inicio, centro y, si existe, el peor tramo. Unos 12 latidos, sin pasar de 10 s."""
    start, end = span if span else (float(rec.t0), float(rec.t0) + float(rec.duration))
    dur = end - start
    length = min(dur, 10.0, max(12.0 * rr_s, 1.0) if rr_s else 10.0)
    if dur <= length * 1.05:
        return []
    out = [("inicio", start, start + length), ("centro", start + (dur - length) / 2, start + (dur + length) / 2)]
    bad = [(max(a, start), min(b, end)) for a, b in bad if b > start and a < end]
    if bad:
        a, b = max(bad, key=lambda w: w[1] - w[0])
        c = (a + b) / 2
        lo = min(max(c - length / 2, start), start + dur - length)
        out.append(("tramo de baja calidad", lo, lo + length))
    return out


def plan(project, options: IntegratedOptions | None = None) -> dict:
    """Resumen previo: lo que se generará, sin dibujar nada."""
    o = options or IntegratedOptions()
    view = scoped_project(project, include=o.recording_ids, channels=o.channels)
    out = {"registros": len(view.recordings), "canales": sum(len(r.channels) for r in view.recordings),
           "modulos": [], "figuras": 0, "observaciones": 0, "no_evaluables": 0, "excluidos": 0, "sin_resultados": [],
           "fuera_del_periodo": [], "por_registro": []}
    for rec in view.recordings:
        n_res = 0
        span = _span(rec, o)
        if span is None:
            out["fuera_del_periodo"].append(rec.name)
            out["por_registro"].append({"registro_id": rec.id, "registro": rec.name, "resultados": 0})
            continue
        for mod, section in (("ecg", "ecg_por_registro"), ("presion", "presion_por_senal")):
            if mod not in o.modules:
                continue
            for r in _entries(view, section, rec.id):
                n_res += 1
                if mod not in out["modulos"]:
                    out["modulos"].append(mod)
                rows = _rows_in(r.get("filas"), mod, span)
                out["observaciones"] += len(rows)
                out["excluidos"] += sum(1 for x in rows if x.get("excluido"))
                key = "RR" if mod == "ecg" else "PAS"
                out["no_evaluables"] += sum(1 for x in rows if not x.get("excluido")
                                            and (x.get(key) or {}).get("estado") == "no_evaluable")
                bad = _bad_windows(r) if mod == "ecg" else _bad_pulses(r)
                rr = ((r.get("resumen") or {}).get("rr_mediana_ms") or 0) / 1000.0 if mod == "ecg" else (
                    (r.get("resumen") or {}).get("IBI_mediana") or 0) / 1000.0
                out["figuras"] += (int(o.full_signal) + int(o.representative)
                                   + (len(_detail_windows(rec, rr, bad, span)) if o.detail_panels and o.full_signal
                                      else 0))
        out["por_registro"].append({"registro_id": rec.id, "registro": rec.name, "resultados": n_res})
        if not n_res:
            out["sin_resultados"].append(rec.name)
    return out


def _ecg_rows(res) -> list[list]:
    return [[a, _n(v, 2), u, n if n is not None else "N/D"] for a, v, u, n in _ecg_items(res)]


def _ecg_items(res) -> list[tuple]:
    s, h = res.get("resumen") or {}, res.get("hrv") or {}
    items = [("RR medio", s.get("rr_media_ms"), "ms", s.get("n_rr")), ("FC media", s.get("fc_media_lpm"), "lpm", s.get("n_rr")),
             ("QRS medio", s.get("QRS_media_ms"), "ms", s.get("QRS_n")),
             ("PR/PQ medio", s.get("PR_PQ_media_ms"), "ms", s.get("PR_PQ_n")),
             ("QT medio", s.get("QT_media_ms"), "ms", s.get("QT_n"))]
    if s.get("QTc_formula") not in (None, "ninguna"):
        items.append((f"QTc ({s['QTc_formula']})", s.get("QTc_media_ms"), "ms", s.get("QTc_n")))
    items += [("SDNN", h.get("SDNN_ms"), "ms", h.get("n_NN")), ("RMSSD (NN)", h.get("RMSSD_ms"), "ms", h.get("n_pares_elegibles"))]
    return items


def _bp_items(res) -> list[tuple]:
    s = res.get("resumen") or {}
    u = s.get("unidad", "")
    return [(lab, s.get(f"{k}_media"), s.get(f"{k}_de"), s.get(f"{k}_mediana"), unit, s.get(f"{k}_n", 0))
            for k, lab, unit in (("PAS", "PAS", u), ("PAD", "PAD", u), ("PAM", "PAM (media temporal del ciclo)", u),
                                 ("PP", "Presión de pulso", u), ("FC_pulso", "Frecuencia de pulso", "lpm"),
                                 ("IBI", "Intervalo entre pulsos", "ms"))]


def _bp_rows(res) -> list[list]:
    return [[a, _n(m, 2), _n(d, 2), _n(md, 2), u, n] for a, m, d, md, u, n in _bp_items(res)]


TABLE_HEAD = ["registro_n", "registro_id", "registro", "especie", "sujeto", "grupo", "condicion", "modulo", "canal",
              "variable", "unidad", "media", "de", "mediana", "n_observaciones", "calidad", "alcance"]


def result_rows(view, o) -> list[list]:
    """Una fila por registro, canal y variable para análisis posterior. El sujeto se conserva: n no son animales.
    Los valores son los del resultado guardado, con todos sus decimales."""
    rows, subjects = [], {}
    for i, rec in enumerate(view.recordings, 1):
        if _span(rec, o) is None:
            continue
        ex = rec.experiment or {}
        name, subj = rec.name, ex.get("animal_id") or ""
        if o.anonymize:
            name = f"Registro {i}"
            subj = subjects.setdefault(subj, f"Sujeto {len(subjects) + 1}") if subj else ""
        base = [i, rec.id, name, ex.get("especie") or "", subj, ex.get("grupo") or "", ex.get("condicion") or ""]
        if "ecg" in o.modules:
            for res in _entries(view, "ecg_por_registro", rec.id):
                cal = (res.get("calidad_ecg") or {}).get("calidad") or "no evaluada"
                rows += [base + ["ECG", res.get("senal"), a, u, v, None, None, n, cal, "registro completo"]
                         for a, v, u, n in _ecg_items(res)]
        if "presion" in o.modules:
            for res in _entries(view, "presion_por_senal", rec.id):
                rows += [base + ["presión", res.get("senal"), a, u, m, d, md, n, "pulsos válidos", "registro completo"]
                         for a, m, d, md, u, n in _bp_items(res)]
    return rows


def _trace_rows(view, rec) -> tuple[list[list], dict]:
    ms = [m for m in view.markers if m.recording_id == rec.id]
    counts = {"automaticos": sum(m.origin == "automatico" for m in ms), "asistidos": sum(m.origin == "asistido" for m in ms),
              "corregidos": sum(m.origin in CORRECTED for m in ms)}
    rows = []
    for e in view.log:
        d = e.details or {}
        if e.action in MANUAL_ACTIONS and d.get("recording_id") == rec.id:
            rows.append([e.time, MANUAL_ACTIONS[e.action], d.get("kind") or d.get("accion") or "", d.get("latido") or "",
                         _n(d.get("de"), 6) if d.get("de") is not None else "",
                         _n(d.get("a"), 6) if d.get("a") is not None else "", d.get("marker_id") or ""])
    return rows, counts


def build(project, options: IntegratedOptions | None = None) -> tuple[str, list, dict]:
    """(HTML autocontenido, [(pie, PNG)], manifiesto). Requiere QGuiApplication para dibujar las figuras."""
    return _build(project, options)[:3]


def _logo_png() -> bytes:
    from PySide6 import QtCore
    from . import theme
    ba = QtCore.QByteArray()
    buf = QtCore.QBuffer(ba)
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    theme.logo_pixmap(192).toImage().save(buf, "PNG")
    buf.close()
    return bytes(ba)


def _build(project, options: IntegratedOptions | None = None) -> tuple:
    o = options or IntegratedOptions()
    view = scoped_project(project, include=o.recording_ids, channels=o.channels)
    cache = DerivedCache()
    figs: list[tuple[str, bytes]] = []
    vectors = []  # (función que escribe el SVG) de cada figura, en el mismo orden
    summary, body = [], []

    def fig(caption, draw):
        figs.append((caption, draw(None)))
        vectors.append(draw)
        return f'<figure><img src="@@FIG{len(figs) - 1}@@"><figcaption>{_e(caption)}</figcaption></figure>'

    def signal(caption, y, rec, title, unit, a, b, bad, ticks=()):
        return fig(caption, lambda p: F.signal_figure(y, rec.fs, rec.t0, title, unit, a, b, bad, ticks, svg_path=p))

    def template(caption, rp, title, unit):
        return fig(caption, lambda p: F.template_figure(rp, title, unit, svg_path=p))

    for i, rec in enumerate(view.recordings, 1):
        ex = rec.experiment or {}
        tag = f"Registro {i}"
        span = _span(rec, o)
        if span is None:
            body.append(f"<h2 class='pagina'>{tag}: {_e(rec.name)}</h2><p class='aviso'>El periodo elegido no coincide "
                        "con este registro: no se incluye ninguna señal ni resultado.</p>")
            summary.append([tag, rec.name, rec.id, ex.get("especie") or "no indicada", ex.get("animal_id") or "no indicado",
                            ex.get("grupo") or "no indicado", f"{rec.duration:.1f}", "fuera del periodo"])
            continue
        sa, sb = span if o.period else (None, None)
        sec = [f"<h2 class='pagina'>{tag}: {_e(rec.name)}</h2>",
               _table(["Identificador", "Especie", "Sujeto", "Grupo", "Condición", "fs (Hz)", "Duración (s)", "Canales"],
                      [[rec.id, ex.get("especie") or "no indicada", ex.get("animal_id") or "no indicado",
                        ex.get("grupo") or "no indicado", ex.get("condicion") or "—", f"{rec.fs:g}",
                        f"{rec.duration:.2f}", ", ".join(f"{c.name} ({c.unit})" for c in rec.channels)]])]
        if rec.source.synthetic:
            sec.append("<p class='aviso'><b>DATOS SINTÉTICOS.</b> No es un registro experimental.</p>")
        if o.period:
            sec.append(f"<p class='aviso'><b>Periodo mostrado: {span[0]:.3f} a {span[1]:.3f} s.</b> Figuras y latido o pulso "
                       "representativo usan ese tramo. Las tablas de resultados son del registro completo.</p>")
        marks = [m for m in view.markers if m.recording_id == rec.id]
        state, n_res = [], 0
        if "ecg" in o.modules:
            for res in _entries(view, "ecg_por_registro", rec.id):
                got = _signal(view, cache, rec, res)
                if got is None:
                    sec.append(f"<p class='aviso'>No se encontró la señal de «{_e(res.get('senal'))}».</p>")
                    continue
                n_res += 1
                y, unit = got
                sec.append(f"<h3>ECG · {_e(res.get('senal'))}</h3>")
                if res.get("invalidado"):
                    sec.append(f"<p class='aviso'><b>Resultado invalidado:</b> {_e(res['invalidado'].get('motivo'))}</p>")
                cal = (res.get("calidad_ecg") or {}).get("calidad") or "no evaluada"
                state.append(f"ECG {cal}")
                sec.append(f"<p class='nota'>Calidad del registro: <b>{_e(cal)}</b>. Fecha de análisis: "
                           f"{_e(res.get('fecha'))}.</p>")
                bad = _bad_windows(res)
                ticks = [(m.time, "R") for m in marks if m.channel_id == res.get("canal_id") and m.kind == "R"]
                if o.full_signal:
                    name = "ECG del periodo" if o.period else "ECG completo"
                    sec.append(signal(f"{tag} · {name} · {res.get('senal')}. Envolvente mínimo-máximo por columna (no "
                                      "se pierden picos). Marcas superiores: R. Fondo rojizo: tramos de baja calidad.",
                                      y, rec, f"{tag} · {name}", unit, sa, sb, bad, ticks))
                    if o.detail_panels:
                        rr = ((res.get("resumen") or {}).get("rr_mediana_ms") or 0) / 1000.0
                        for lab, a, b in _detail_windows(rec, rr, bad, span):
                            sec.append(signal(f"{tag} · detalle ({lab}), {a:.2f} a {b:.2f} s.", y, rec,
                                              f"{tag} · detalle: {lab}", unit, a, b, bad, ticks))
                if o.representative:
                    excl = {e["id"] for e in res.get("marcadores_excluidos") or []}
                    fids = [(m.kind, m.time) for m in marks if m.channel_id == res.get("canal_id")
                            and m.kind in RP.FIDUCIALS and m.id not in excl]
                    rp = RP.median_beat(y, rec.fs, rec.t0, _rows_in(res.get("filas"), "ecg", span),
                                        (res.get("config") or {}).get("preset", "rata"), fids)
                    if rp["tipo"] == "no_evaluable":
                        sec.append(f"<p class='aviso'><b>Latido representativo no evaluable:</b> {_e(rp['motivo'])}</p>")
                    else:
                        name = "Morfología mediana" if rp["tipo"] == "morfologia_mediana" else "Latido individual"
                        sec.append(template(f"{tag} · {name} ({rp['n_usados']} de {rp['n_latidos_totales']} latidos). "
                                            f"{rp['metodo']} Amplitud: {rp['unidad_nota']}."
                                            + (" Banda: percentiles 25 a 75." if "p25" in rp else ""),
                                            rp, f"{tag} · {name}", unit))
                        sec += [f"<p class='aviso'>{_e(a)}</p>" for a in rp.get("avisos") or []]
                sec.append(_table(["Variable", "Valor", "Unidad", "n"], _ecg_rows(res)))
        if "presion" in o.modules:
            for res in _entries(view, "presion_por_senal", rec.id):
                got = _signal(view, cache, rec, res)
                if got is None:
                    sec.append(f"<p class='aviso'>No se encontró la señal de «{_e(res.get('senal'))}».</p>")
                    continue
                n_res += 1
                s = res.get("resumen") or {}
                nu = res.get("unidad") or {}
                factor = nu.get("factor") if nu.get("factor") is not None else 1.0
                y = np.asarray(got[0], dtype=np.float64) * factor + float(nu.get("offset") or 0.0)
                unit = s.get("unidad") or got[1]
                sec.append(f"<h3>Presión · {_e(res.get('senal'))}</h3>")
                if nu.get("nota"):
                    sec.append(f"<p class='nota'>Unidad: {_e(nu['nota'])}.</p>")
                sec.append(f"<p class='nota'>Tipo: {_e(s.get('tipo_presion'))}. Pulsos válidos: {s.get('n_validos', 0)} de "
                           f"{s.get('n_pulsos', 0)} ({_n(s.get('pct_validos'), 0)} %). Requieren revisión: "
                           f"{s.get('n_requieren_revision', 0)}.</p>")
                state.append(f"presión {s.get('n_validos', 0)}/{s.get('n_pulsos', 0)} pulsos")
                sec += [f"<p class='aviso'>{_e(a)}</p>" for a in res.get("avisos") or []]
                bad = _bad_pulses(res)
                if o.full_signal:
                    name = "presión del periodo" if o.period else "presión completa"
                    sec.append(signal(f"{tag} · {name} · {res.get('senal')}. Fondo rojizo: pulsos excluidos.", y, rec,
                                      f"{tag} · {name}", unit, sa, sb, bad))
                    if o.detail_panels:
                        for lab, a, b in _detail_windows(rec, (s.get("IBI_mediana") or 0) / 1000.0, bad, span):
                            sec.append(signal(f"{tag} · presión, detalle ({lab}), {a:.2f} a {b:.2f} s.", y, rec,
                                              f"{tag} · presión: {lab}", unit, a, b, bad))
                if o.representative:
                    rp = RP.median_pulse(y, rec.fs, rec.t0, _rows_in(res.get("filas"), "presion", span))
                    if rp["tipo"] == "no_evaluable":
                        sec.append(f"<p class='aviso'><b>Pulso representativo no evaluable:</b> {_e(rp['motivo'])}</p>")
                    else:
                        name = "Pulso mediano" if rp["tipo"] == "pulso_mediano" else "Pulso individual"
                        sec.append(template(f"{tag} · {name} ({rp['n_usados']} de {rp['n_pulsos_totales']} pulsos). "
                                            f"{rp['metodo']}" + (" Banda: percentiles 25 a 75." if "p25" in rp else ""),
                                            rp, f"{tag} · {name}", unit))
                        sec += [f"<p class='aviso'>{_e(a)}</p>" for a in rp.get("avisos") or []]
                sec.append(_table(["Variable", "Media", "DE", "Mediana", "Unidad", "n"], _bp_rows(res)))
        if not n_res:
            sec.append("<p class='aviso'>Este registro no tiene resultados de los módulos elegidos.</p>")
        if o.traceability:
            rows, c = _trace_rows(view, rec)
            sec.append(f"<h3>Trazabilidad</h3><p class='nota'>Marcadores: {c['automaticos']} automáticos, {c['asistidos']} "
                       f"asistidos, {c['corregidos']} corregidos o manuales.</p>")
            if rows:
                sec.append(_table(["Fecha", "Acción", "Tipo", "Latido", "De (s)", "A (s)", "Marcador"], rows[:200]))
                if len(rows) > 200:
                    sec.append(f"<p class='nota'>Se muestran 200 de {len(rows)} acciones; el resto está en la bitácora.</p>")
        body.append("".join(sec))
        summary.append([tag, rec.name, rec.id, ex.get("especie") or "no indicada", ex.get("animal_id") or "no indicado",
                        ex.get("grupo") or "no indicado", f"{rec.duration:.1f}", "; ".join(state) or "sin resultados"])
    p = plan(project, o)
    subjects = {(r.experiment or {}).get("animal_id") for r in view.recordings if (r.experiment or {}).get("animal_id")}
    logo = _logo_png()
    head = (f'<p><img src="@@LOGO@@" width="96" height="96"></p><h1>Informe integrado del estudio</h1>'
            f"<p><b>{_e(view.name)}</b></p>"
            f"<p class='nota'>{_e(APP_NAME)} {_e(version_label())} · generado {_e(now_iso())}</p>"
            f"<p class='aviso'>{_e(APP_NOTICE)}</p><h2>Resumen general</h2>"
            + _table(["Registros", "Sujetos identificados", "Canales", "Módulos", "Figuras", "Observaciones",
                      "No evaluables", "Excluidas"],
                     [[p["registros"], len(subjects), p["canales"],
                       ", ".join({"ecg": "ECG", "presion": "presión"}[m] for m in p["modulos"]) or "ninguno", len(figs),
                       p["observaciones"], p["no_evaluables"], p["excluidos"]]])
            + "<p class='nota'>Las observaciones son latidos o pulsos, no unidades experimentales: la unidad experimental "
              "es el sujeto o animal.</p>"
            + _table(["", "Registro", "Identificador", "Especie", "Sujeto", "Grupo", "Duración (s)", "Estado"], summary))
    doc = (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Informe integrado</title><style>{CSS}"
           f"</style></head><body>{head}{''.join(body)}</body></html>")
    known = [view.path] + [r.source.path for r in view.recordings]
    doc = strip_paths(doc, known)
    if o.anonymize:
        from ..io.report import _pseudonymize
        doc = _pseudonymize(view, doc)
    for k, (_, png) in enumerate(figs):
        doc = doc.replace(f"@@FIG{k}@@", "data:image/png;base64," + base64.b64encode(png).decode("ascii"))
    doc = doc.replace("@@LOGO@@", "data:image/png;base64," + base64.b64encode(logo).decode("ascii"))
    man = {"plan": p, "alcance": manifest_of(view), "figuras": len(figs)}
    return doc, figs, man, logo, vectors, view


def _unique_dir(path: str) -> str:
    if not os.path.exists(path):
        return path
    k = 2
    while os.path.exists(f"{path}_{k}"):
        k += 1
    return f"{path}_{k}"


def _write_annexes(path: str, view, o, figs, vectors) -> dict:
    """Carpeta junto al informe: figuras PNG y SVG, y la tabla de resultados en XLSX y CSV. Se escribe primero en una
    carpeta temporal: si algo falla no queda una carpeta a medias."""
    import openpyxl
    from ..io.export import safe_text
    stem = os.path.splitext(path)[0]
    final = _unique_dir(stem + "_anexos")
    tmp = final + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "figuras"))
    try:
        for k, ((_, png), draw) in enumerate(zip(figs, vectors), 1):
            base = os.path.join(tmp, "figuras", f"figura_{k:02d}")
            with open(base + ".png", "wb") as fh:
                fh.write(png)
            draw(base + ".svg")
        rows = [[safe_text(c) for c in r] for r in result_rows(view, o)]
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "RESULTADOS"
        ws.append(TABLE_HEAD)
        for r in rows:
            ws.append([float(c) if isinstance(c, np.floating) else c for c in r])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        nota = wb.create_sheet("NOTAS")
        for line in ("Cada fila es una variable de un canal de un registro.",
                     "n_observaciones cuenta latidos, pulsos o pares, no animales: la unidad experimental es el sujeto.",
                     "Los valores son los del resultado guardado y corresponden al registro completo.",
                     "Software de investigación; no es un dispositivo médico ni una herramienta de diagnóstico clínico."):
            nota.append([line])
        wb.save(os.path.join(tmp, "resultados.xlsx"))
        with open(os.path.join(tmp, "resultados.csv"), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(TABLE_HEAD)
            w.writerows(rows)
        os.replace(tmp, final)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"carpeta": os.path.basename(final), "figuras": len(figs), "filas": len(rows)}


def write(project, path: str, options: IntegratedOptions | None = None) -> dict:
    """Escribe el informe (.html o .pdf) de forma atómica, y sus anexos si se piden. Devuelve el manifiesto."""
    from ..io.atomic import atomic_target
    from ..io.report import report_to_pdf
    o = options or IntegratedOptions()
    doc, figs, man, logo, vectors, view = _build(project, o)
    with atomic_target(path) as tgt:
        if path.lower().endswith(".pdf"):
            report_to_pdf(doc, tgt.path, None, figs, image_width=1060, logo_png=logo)
        else:
            with open(tgt.path, "w", encoding="utf-8") as fh:
                fh.write(doc)
        tgt.commit()
    if o.annexes:
        man["anexos"] = _write_annexes(path, view, o, figs, vectors)
    return man
