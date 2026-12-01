"""Análisis automático de un registro y por lotes.

Usa los mismos métodos de los paneles que el flujo manual, de modo que los resultados automáticos son los
mismos que obtendría el usuario con los mismos parámetros, con los mismos estados (automática, pendiente de
revisión, no disponible). Nunca descarta correcciones ni marcadores manuales. Todo queda en la bitácora y en
`results["analisis_automatico"]`, con la lista de lo que el investigador debe revisar.
"""
from __future__ import annotations

import contextlib

import os
import time

import numpy as np

from ..analysis import auto as A
from ..analysis import ecg as G
from ..core.model import now_iso

SPECIES_PRESET = {"rata": "rata", "rat": "rata", "raton": "raton", "ratón": "raton", "mouse": "raton",
                  "humano": "humano", "human": "humano"}
NAME_KEYWORDS = ("ecg", "ekg", "estim", "stim")
EXTRACT_MAX_S = 0.5  # registros sin eventos de esta duración o menos se tratan como extractos de una respuesta


def _preset_for(rec, default="rata"):
    sp = str((rec.experiment or {}).get("especie", "")).strip().lower()
    return SPECIES_PRESET.get(sp, default)


SPECIES_UNCONFIRMED = "no confirmada"


def species_of(rec, project=None) -> tuple[str | None, str]:
    """Especie confirmada de un registro y de dónde sale: (preajuste, origen).

    Orden: metadatos del registro (lo que el usuario escribió o la tabla de diseño) y, si están vacíos, la especie
    del perfil activo. Sin ninguna de las dos devuelve (None, «no confirmada»): la forma de la señal puede proponer
    un preajuste, pero no confirma la especie (N06: tres ECG humanos recibieron el preajuste de rata).
    """
    sp = _preset_for(rec, "") if rec is not None else ""
    if sp:
        return sp, "metadatos del registro"
    prof = ((getattr(project, "results", None) or {}).get("perfil_activo") or {}) if project is not None else {}
    ps = SPECIES_PRESET.get(str(prof.get("especie", "")).strip().lower(), "")
    if ps:
        return ps, f"perfil «{prof.get('nombre', '')}»"
    return None, SPECIES_UNCONFIRMED


def species_conflict(rec, project=None) -> str | None:
    """Texto del aviso si la especie de los metadatos y la del perfil activo no coinciden."""
    sp = _preset_for(rec, "") if rec is not None else ""
    prof = ((getattr(project, "results", None) or {}).get("perfil_activo") or {}) if project is not None else {}
    ps = SPECIES_PRESET.get(str(prof.get("especie", "")).strip().lower(), "")
    if sp and ps and sp != ps:
        return (f"La especie de los metadatos ({sp}) no coincide con la del perfil «{prof.get('nombre', '')}» ({ps}): "
                f"se usa la de los metadatos.")
    return None


def _label_of(win, key):
    return next((lab for lab, k, _ in win.channel_options() if k == key), key)


BIN_S = 60.0  # curso temporal por minuto
BIN_MIN_DURATION_S = 300.0  # solo en registros de 5 min o más
EVOKED_SERIES = ("pico_a_pico", "pico_positivo", "pico_negativo", "area_neta", "duracion_respuesta",
                 "latencia_pico_positivo")
ECG_SERIES = ("FC", "RR", "QRS", "PR_PQ", "QT", "QTc")


def _val(row, key):
    v = row.get(key)
    v = v.get("valor") if isinstance(v, dict) else None
    return float(v) if v is not None else float("nan")


def _unit(rows, key):
    return next((r[key].get("unidad", "") for r in rows if isinstance(r.get(key), dict)), "")


def baseline_p2p(y, fs: float, t0: float, event_times, w0_ms: float, w1_ms: float, gap_ms: float = 1.0) -> np.ndarray:
    """Pico a pico en un tramo de la misma duración que la ventana [w0, w1] que termina gap_ms antes de cada
    estímulo: lo que mide el pico a pico cuando solo hay ruido. NaN si el tramo sale del registro."""
    y = np.asarray(y)
    n = max(int(round((w1_ms - w0_ms) * fs / 1000.0)), 2)
    out = np.full(len(event_times), np.nan)
    for k, t in enumerate(event_times):
        b = int(round((t - t0 - gap_ms / 1000.0) * fs))
        a = b - n
        if a >= 0 and b <= y.size:
            seg = np.asarray(y[a:b], dtype=np.float64)
            if np.isfinite(seg).any():
                out[k] = float(np.nanmax(seg) - np.nanmin(seg))
    return out


def _series(rows, t_key, metric_keys, comments, t_start, t_end, level_by_label=None, unit_level="", noise=None):
    """Curva entrada-salida (si hay >= 2 intensidades) y resumen por periodos (si hay comentarios) de las filas
    incluidas de una medición."""
    from ..analysis import series as S
    inc = [r for r in rows if not r.get("excluido")]
    out = {}
    if t_key == "t_evento_s" and inc:
        srt = sorted(inc, key=lambda r: _val(r, t_key))
        tr = S.detect_trains([_val(r, t_key) for r in srt])
        if tr:
            out["trenes"] = S.train_summary([_val(r, "pico_a_pico") for r in srt], tr, _unit(inc, "pico_a_pico"))
    if t_end - t_start >= BIN_MIN_DURATION_S and inc:
        bins = S.binned_summary([_val(r, t_key) for r in inc],
                                {k: ([_val(r, k) for r in inc], _unit(inc, k)) for k in metric_keys
                                 if any(isinstance(r.get(k), dict) for r in inc)}, t_start, t_end, BIN_S)
        if t_key == "t_R":
            _add_rmssd(bins, inc)
        out["curso_temporal"] = {"intervalo_s": BIN_S, "intervalos": bins}
    if level_by_label and len(level_by_label) >= 2:
        pairs = [(level_by_label[r.get("etiqueta_evento")], r) for r in inc if r.get("etiqueta_evento") in level_by_label]
        if pairs:
            out["entrada_salida"] = S.input_output_curve(
                [lv for lv, _ in pairs], [_val(r, "pico_a_pico") for _, r in pairs], unit_level,
                _unit(inc, "pico_a_pico"), [_val(r, "relacion_senal_ruido") for _, r in pairs], noise)
            out["entrada_salida"]["medida"] = "pico_a_pico"
    if comments:
        per = S.periods_from_comments(comments, t_start, t_end, min_gap_s=1.0)
        if len(per) >= 2:
            times = [_val(r, t_key) for r in inc]
            metrics = {k: ([_val(r, k) for r in inc], _unit(inc, k)) for k in metric_keys
                       if any(isinstance(r.get(k), dict) for r in inc)}
            out["periodos"] = S.period_summary(times, metrics, per)
            if t_key == "t_R":
                _add_rmssd(out["periodos"], inc)
            if level_by_label and len(level_by_label) >= 2:
                # efecto por intensidad: promediar todas mezcla intensidades sin respuesta (solo ruido)
                out["periodos_por_condicion"] = {}
                for lab in sorted(level_by_label, key=level_by_label.get):
                    sub = [r for r in inc if r.get("etiqueta_evento") == lab]
                    if sub:
                        out["periodos_por_condicion"][lab] = S.period_summary(
                            [_val(r, t_key) for r in sub], {"pico_a_pico": ([_val(r, "pico_a_pico") for r in sub],
                                                                            _unit(sub, "pico_a_pico"))}, per)
                # una curva por periodo: un tratamiento puede desplazar I50 o bajar la meseta
                out["entrada_salida_por_periodo"] = []
                for k, p in enumerate(per):
                    last = k + 1 == len(per)
                    pp = [(level_by_label[r.get("etiqueta_evento")], r) for r in inc
                          if r.get("etiqueta_evento") in level_by_label
                          and p["inicio_s"] <= _val(r, t_key) and (_val(r, t_key) < p["fin_s"] or
                                                                   (last and _val(r, t_key) <= p["fin_s"]))]
                    if pp:
                        c = S.input_output_curve([lv for lv, _ in pp], [_val(r, "pico_a_pico") for _, r in pp],
                                                 unit_level, _unit(inc, "pico_a_pico"),
                                                 [_val(r, "relacion_senal_ruido") for _, r in pp], noise)
                        out["entrada_salida_por_periodo"].append({"periodo": p["etiqueta"], "medida": "pico_a_pico", **c})
                # en una intensidad sin respuesta el pico a pico es ruido: su porcentaje no indica efecto
                resp = {lv["nivel"]: lv.get("responde") for lv in (out.get("entrada_salida") or {}).get("niveles", [])}
                for lab, periods in out["periodos_por_condicion"].items():
                    if resp.get(level_by_label[lab]) is False:
                        for p in periods:
                            m = p["medidas"]["pico_a_pico"]
                            m["sin_respuesta"] = True
                            if m.get("pct_referencia") is not None:
                                m["pct_referencia"] = None
                                m["cambio"] = None
                                m["nota"] = ("sin porcentaje: esta intensidad no da respuesta distinguible del ruido de "
                                             "la basal; el pico a pico mide ruido")
    return out


def _add_rmssd(periods, rows):
    """RMSSD de cada periodo con pares de RR consecutivos dentro del periodo (filas ya sin excluidos; un latido
    excluido corta la serie). % respecto al primer periodo como en las demás medidas."""
    t = np.array([_val(r, "t_R") for r in rows])
    rr = np.array([_val(r, "RR") for r in rows])
    ref = None
    for k, p in enumerate(periods):
        last = k + 1 == len(periods)
        sel = (t >= p["inicio_s"]) & ((t < p["fin_s"]) | (last & (t <= p["fin_s"])))
        idx = np.flatnonzero(sel)
        d = [rr[j] - rr[i] for i, j in zip(idx[:-1], idx[1:])
             if j == i + 1 and np.isfinite(rr[i]) and np.isfinite(rr[j])]
        val = float(np.sqrt(np.mean(np.square(d)))) if d else None
        m = {"n": len(d), "unidad": "ms", "media": val, "de": None, "mediana": None,
             "nota": "RMSSD: raíz de la media de las diferencias al cuadrado entre RR consecutivos del periodo"}
        if k == 0:
            ref = m
        elif ref and ref["n"] >= 3 and ref["media"] and val is not None:
            m["pct_referencia"] = 100.0 * val / ref["media"]
            m["cambio"] = val - ref["media"]
        else:
            m["pct_referencia"] = None
        p["medidas"]["RMSSD"] = m


def _variability_warnings(results: dict, entry: dict) -> dict:
    """{variable: advertencia} de la procedencia del resultado ECG de esa serie (P0-04). Vacío si no hay."""
    if entry.get("tipo") != "ecg":
        return {}
    per = results.get("ecg_por_registro") or {}
    res = per.get(f"{entry.get('recording_id')}|{entry.get('senal')}") or next(
        (r for r in per.values() if r.get("recording_id") == entry.get("recording_id")), None) or {}
    return {p["variable"]: p["advertencia_variabilidad"] for p in (res.get("procedencia") or {}).get("variables", [])
            if p.get("advertencia_variabilidad")}


def series_tables(results: dict) -> dict:
    """Tablas planas para exportar las curvas entrada-salida y los periodos guardados en results["series"]."""
    io_rows, fit_rows, per_rows = [], [], []
    for entry in (results.get("series") or {}).values():
        base = {"registro": entry.get("registro", ""), "senal": entry.get("senal", ""), "tipo": entry.get("tipo", "")}
        warn = _variability_warnings(results, entry)
        curves = ([("(todos)", entry["entrada_salida"])] if entry.get("entrada_salida") else []) + \
            [(c["periodo"], c) for c in entry.get("entrada_salida_por_periodo") or []]
        for periodo, c in curves:
            for lv in c["niveles"]:
                io_rows.append({**base, "periodo": periodo, "medida": c.get("medida", ""), "intensidad": lv["nivel"],
                                "unidad_intensidad": c["unidad_nivel"], "n": lv["n"], "media": lv["media"],
                                "de": lv["de"], "ee": lv["ee"], "unidad": c["unidad_medida"],
                                "sr_mediana": lv.get("sr_mediana"), "responde": lv.get("responde"),
                                "ruido_basal_p95": (c.get("ruido_p95") or {}).get("valor")})
            params = dict(c.get("ajuste") or {})
            if c.get("umbral"):
                params["umbral"] = c["umbral"]
            if c.get("maximo_observado"):
                params["maximo_observado"] = c["maximo_observado"]
            for name, m in params.items():
                fit_rows.append({**base, "periodo": periodo, "modelo": c.get("modelo", ""), "parametro": name,
                                 "valor": m.get("valor"),
                                 "unidad": m.get("unidad", ""), "estado": m.get("estado", ""), "nota": m.get("nota", "")})
        blocks = [("(todas)", entry.get("periodos") or [])] + list((entry.get("periodos_por_condicion") or {}).items())
        for cond, periods in blocks:
            for p in periods:
                for name, m in p["medidas"].items():
                    per_rows.append({**base, "condicion": cond, "periodo": p["periodo"], "inicio_s": p["inicio_s"],
                                     "fin_s": p["fin_s"], "medida": name, "n": m["n"], "media": m["media"],
                                     "de": m["de"], "mediana": m["mediana"], "unidad": m["unidad"],
                                     "pct_referencia": m.get("pct_referencia"), "nota": m.get("nota", ""),
                                     **({"advertencia_variabilidad": warn.get(name, "")} if entry.get("tipo") == "ecg"
                                        else {})})
    tr_rows = []
    for entry in (results.get("series") or {}).values():
        tr = entry.get("trenes")
        if tr:
            for p in tr["posiciones"]:
                tr_rows.append({"registro": entry.get("registro", ""), "senal": entry.get("senal", ""),
                                "pulsos_por_tren": tr["pulsos_por_tren"], "n_trenes": tr["n_trenes"],
                                "intervalo_ms": tr["intervalo_ms"], "posicion": p["posicion"], "n": p["n"],
                                "media": p["media"], "de": p["de"], "unidad": p["unidad"],
                                "relacion_con_p1": p["relacion_con_p1"], "relacion_de": p["relacion_de"]})
    ct_rows = []
    for entry in (results.get("series") or {}).values():
        ct = entry.get("curso_temporal")
        warn = _variability_warnings(results, entry)
        if ct:
            for b in ct["intervalos"]:
                row = {"registro": entry.get("registro", ""), "senal": entry.get("senal", ""), "tipo": entry.get("tipo", ""),
                       "intervalo": b["intervalo"], "inicio_s": b["inicio_s"], "fin_s": b["fin_s"]}
                for name, m in b["medidas"].items():
                    row[f"{name}_media"], row[f"{name}_n"] = m["media"], m["n"]
                    row[f"{name}_unidad"] = m["unidad"]
                if entry.get("tipo") == "ecg":
                    row["advertencia_variabilidad"] = " ".join(warn[k] for k in b["medidas"] if k in warn)
                ct_rows.append(row)
    out = {}
    if ct_rows:
        out["curso_temporal"] = ct_rows
    if tr_rows:
        out["trenes"] = tr_rows
    if io_rows:
        out["entrada_salida"] = io_rows
        out["ajuste_entrada_salida"] = fit_rows
    if per_rows:
        out["periodos"] = per_rows
    return out


class AutoCancelled(Exception):
    """El usuario canceló el análisis automático entre dos pasos."""


@contextlib.contextmanager
def _cancellable(rep: dict):
    """Si se cancela, lo ya medido se conserva y el informe lo dice."""
    try:
        yield
    except AutoCancelled:
        rep["cancelado"] = True
        last = rep["pasos"][-1] if rep["pasos"] else "(ningún paso)"
        rep["avisos"].append(f"Análisis cancelado por el usuario después de: {last}. Lo medido hasta ahí se conserva; "
                             "los pasos siguientes no se hicieron.")


def analyze_recording(win, classify: bool = True, ecg_search_ms: float = 5.0, min_r: float = 0.8,
                      auto_window: bool = True, notch_if_mains: bool = True, morph: bool = True,
                      progress=None) -> dict:
    """Análisis automático completo del registro activo. Devuelve el informe (también en results).

    progress(texto) se llama tras cada paso; si devuelve False, el análisis se detiene ahí (AutoCancelled)."""
    from .profiles_qc import run_quality
    from ..analysis.quality import tipo_texto
    rec = win.current_recording()
    if rec is None:
        raise ValueError("No hay registro activo.")
    t_start = time.time()
    rep = {"registro": rec.name, "recording_id": rec.id, "fecha": now_iso(), "pasos": [], "revisar": [],
           "canales": [], "evocados": [], "ecg": [], "avisos": []}

    def step(txt):
        rep["pasos"].append(txt)
        if progress is not None and progress(txt) is False:
            raise AutoCancelled()

    confirmed, species_src = species_of(rec, win.project)
    preset = confirmed or "rata"  # sin especie confirmada: preferencia histórica del clasificador
    rep["especie"] = {"preajuste": confirmed, "origen": species_src}
    conflict = species_conflict(rec, win.project)
    if conflict:
        rep["avisos"].append(conflict)
    with win.undo_group("análisis automático"), _cancellable(rep):
        # 1. función de cada canal (clasificación conjunta del registro)
        known = [i for i, ch in enumerate(rec.channels) if ch.role == A.STIM and any(k in ch.name.lower() for k in NAME_KEYWORDS)]
        cls = A.classify_recording([np.asarray(ch.data) for ch in rec.channels], rec.fs, preset,
                                   known_stim=known) if classify else []
        for i, ch in enumerate(rec.channels):
            info = {"canal": ch.name, "funcion_importacion": ch.role, "funcion": ch.role, "motivo": "importación"}
            explicit = any(k in ch.name.lower() for k in NAME_KEYWORDS)
            if classify and not explicit:
                c = cls[i]
                info.update(propuesta=c["funcion"], motivo=c["motivo"])
                if c["funcion"] in (A.STIM, A.ECG, A.EF) and c["funcion"] != ch.role:
                    ch.role = c["funcion"]
                    info["funcion"] = c["funcion"]
                    win.project.add_log("funcion_de_canal_automatica", recording_id=rec.id, canal=ch.name,
                                        antes=info["funcion_importacion"], despues=c["funcion"], motivo=c["motivo"])
                if c["funcion"] == A.ECG and c["datos"].get("preajuste"):
                    info["preajuste"] = c["datos"]["preajuste"]
            elif classify and cls and ch.role == A.ECG and cls[i]["funcion"] == A.ECG:
                # el nombre ya dice ECG: la función no cambia, pero el preajuste sale de la forma de la señal
                # (un ECG humano a 72 lpm con el preajuste de rata confundía alguna onda T con R)
                info["preajuste"] = cls[i]["datos"].get("preajuste")
                info["motivo"] = "importación (nombre); preajuste por la forma de la señal"
            rep["canales"].append(info)
        win.refresh_all()
        step("funciones de canal: " + ", ".join(f"{c['canal']} = {c['funcion']}" for c in rep["canales"]))

        # 2. potenciales evocados
        stims = [c for c in rec.channels if c.role == A.STIM]
        efs = [c for c in rec.channels if c.role == A.EF]
        ev = win.evoked
        n_events = 0
        blank_ms = 1.0
        level_by_label = {}
        stim_unit = ""
        period_comments = []
        if efs:
            ev.only_region.setChecked(False)
            ev.on_slope.setChecked(False)
            if stims:
                st = stims[0]
                th = A.stimulus_threshold(st.data, fs=rec.fs)
                if th is None:
                    rep["avisos"].append(f"El canal de estímulo «{st.name}» no tiene pulsos claros: no se detectaron eventos.")
                else:
                    key = f"orig:{st.id}"
                    ev.det_chan.setCurrentIndex(ev.det_chan.findData(key))
                    ev.thr.setValue(th["umbral"])
                    ev.direction.setCurrentIndex(ev.direction.findData(th["direccion"]))
                    ev.detect()
                    events = sorted(win.markers_of_kind("evento"), key=lambda m: m.time)
                    n_events = len(events)
                    step(f"eventos: {n_events} sobre «{st.name}» (umbral {th['umbral']:.4g} {st.unit}: {th['criterio']}, "
                         f"cruce de {th['direccion']})")
                    pl = A._pulse_like(np.asarray(st.data, dtype=np.float64), rec.fs) or {}
                    blank_ms = max(1.0, pl.get("ancho_mediano_ms", 0.5) + 0.5)
                    # condición por amplitud medida del estímulo (solo eventos automáticos sin etiqueta del usuario)
                    amps = A.stimulus_amplitudes(st.data, rec.fs, rec.t0, [m.time for m in events])
                    groups = A.group_amplitudes(amps, 0.05)
                    labelled = 0
                    for g in groups:
                        lab = f"estímulo {g['mediana']:.3g} {st.unit}".strip()
                        for i in g["indices"]:
                            m = events[i]
                            if m.origin == "automatico" and not m.label:
                                m.label = lab
                                labelled += 1
                    rep["condiciones"] = [{"etiqueta": f"estímulo {g['mediana']:.3g} {st.unit}".strip(), "n": g["n"]}
                                          for g in groups]
                    level_by_label = {f"estímulo {g['mediana']:.3g} {st.unit}".strip(): float(g["mediana"])
                                      for g in groups}
                    stim_unit = st.unit
                    # con canal de estímulo, los comentarios no son eventos: delimitan periodos (fármaco, lavado...)
                    period_comments = [(m.time, m.label) for m in win.markers_of_kind("nota")]
                    if labelled:
                        step("condiciones por amplitud del estímulo: " + ", ".join(
                            f"{c['etiqueta']} (n = {c['n']})" for c in rep["condiciones"]))
            elif win.markers_of_kind("nota") and rec.duration > EXTRACT_MAX_S:  # en un extracto el comentario no es un estímulo medible
                ev.notes_to_events()
                n_events = len(win.markers_of_kind("evento"))
                step(f"eventos: {n_events} a partir de los comentarios del registro (no hay canal de estímulo)")
            else:
                n_events = len(win.markers_of_kind("evento"))
                if not n_events and rec.duration > EXTRACT_MAX_S and morph:
                    # sin estímulo, comentarios ni eventos: detección por la forma de la respuesta en el primer canal
                    from ..analysis import morph as MO
                    c0 = efs[0]
                    r = ev.detect_morphological(MO.MorphConfig(), key=f"orig:{c0.id}", ask=False)
                    n_events = len(r["eventos"]) if r else 0
                    if n_events:
                        step(f"eventos: {n_events} por la forma de la respuesta en «{c0.name}» (sin canal de "
                             f"estímulo; umbral {r['parametros']['k']:g} × ruido robusto = {r['umbral']:.4g} "
                             f"{c0.unit}; {len(r['rechazados'])} candidatos rechazados)")
                        rep["avisos"].append(
                            "Eventos detectados por la forma de la respuesta, sin canal de estímulo: pueden incluir "
                            "artefactos u otras deflexiones, y la latencia no se mide desde un estímulo sino desde "
                            f"{r['parametros']['pre_ms']:g} ms antes del inicio detectado. Revise los eventos.")
                        for e in r["eventos"]:
                            rep["revisar"].append({"tipo": "evento detectado por su forma", "canal": c0.name,
                                                   "t": e["t_inicio_s"]})
                    else:
                        rep["avisos"].append("Sin canal de estímulo ni comentarios, y la detección por forma no encontró "
                                             f"respuestas en «{c0.name}»: no se midieron respuestas evocadas.")
                elif not n_events and rec.duration > EXTRACT_MAX_S:
                    rep["avisos"].append("Hay canales de electrofisiología pero no hay canal de estímulo, comentarios ni "
                                         "eventos manuales: no se midieron respuestas evocadas.")
            if n_events:
                ev_times = sorted(m.time for m in win.markers_of_kind("evento"))
                blank = blank_ms
                w_default = (ev.w0.value(), ev.w1.value())
                for c in efs:
                    key = f"orig:{c.id}"
                    label = _label_of(win, key)
                    # la ventana no puede llegar al estímulo siguiente (pares y trenes de pulsos cercanos)
                    isi_ms = 1000.0 * float(np.min(np.diff(ev_times))) if len(ev_times) > 1 else np.inf
                    post = min(50.0, isi_ms - 1.0)
                    win_info = (A.auto_response_window(c.data, rec.fs, rec.t0, ev_times, blank, post_ms=post)
                                if auto_window and post > blank + 1.0 else None)
                    if win_info and post < 50.0:
                        win_info["criterio"] += f"; búsqueda hasta {post:.3g} ms (1 ms antes del estímulo más próximo)"
                    if win_info:
                        ev.w0.setValue(win_info["inicio_ms"])
                        ev.w1.setValue(win_info["fin_ms"])
                    else:
                        ev.w0.setValue(w_default[0])
                        ev.w1.setValue(w_default[1])
                        if auto_window:
                            rep["avisos"].append(f"«{c.name}»: el promedio no muestra una respuesta distinguible del ruido; "
                                                 f"se usa la ventana del panel ({w_default[0]:g} a {w_default[1]:g} ms).")
                    later = []
                    if ev._measure_signal(key, label, True, ask=False):
                        res = win.project.results["evocados"]
                        s = res["resumen"]
                        rows = res["filas"]
                        pend = [r for r in rows if any(isinstance(v, dict) and v.get("estado") == "pendiente_revision"
                                                       for v in r.values())]
                        by_label = {}
                        for r in rows:
                            if r.get("excluido"):
                                continue
                            by_label.setdefault(r.get("etiqueta_evento") or "(sin etiqueta)", []).append(r)
                        por_cond = {}
                        for lab_c, rr in by_label.items():
                            por_cond[lab_c] = {}
                            for m in ("pico_a_pico", "duracion_respuesta", "area_neta", "latencia_pico_positivo"):
                                vals = [x[m]["valor"] for x in rr if isinstance(x.get(m), dict) and x[m]["valor"] is not None]
                                por_cond[lab_c][m] = {"media": float(np.mean(vals)) if vals else None,
                                                      "de": float(np.std(vals, ddof=1)) if len(vals) > 1 else None,
                                                      "n": len(vals), "unidad": next((x[m]["unidad"] for x in rr if
                                                                                      isinstance(x.get(m), dict)), "")}
                        noise = None
                        if len(level_by_label) >= 2:
                            yb, _, _ = win.get_signal(key)
                            noise = baseline_p2p(yb, rec.fs, rec.t0, [_val(r, "t_evento_s") for r in rows],
                                                 ev.w0.value(), ev.w1.value())
                        ser = _series(rows, "t_evento_s", EVOKED_SERIES, period_comments, rec.t0,
                                      rec.t0 + rec.duration, level_by_label, stim_unit, noise)
                        if ser:
                            win.project.results.setdefault("series", {})[f"{rec.id}|{label}"] = {
                                "registro": rec.name, "recording_id": rec.id, "senal": label, "tipo": "evocados",
                                "fecha": now_iso(), **ser}
                        rep["evocados"].append({
                            "senal": label, "eventos": len(rows), "ventana_ms": [ev.w0.value(), ev.w1.value()],
                            "ventana_automatica": win_info,
                            "pico_a_pico": s.get("pico_a_pico"), "duracion_respuesta": s.get("duracion_respuesta"),
                            "area_neta": s.get("area_neta"), "filas_pendientes": len(pend), "por_condicion": por_cond,
                            **ser})
                        if ser.get("entrada_salida"):
                            a = ser["entrada_salida"]["ajuste"]
                            later.append(f"curva entrada-salida «{c.name}»: {len(ser['entrada_salida']['niveles'])} intensidades; "
                                 + (f"I50 = {a['I50']['valor']:.3g} {stim_unit}" if a["I50"]["valor"] is not None
                                    else f"ajuste no disponible ({a['I50']['nota']})"))
                            if ser.get("entrada_salida_por_periodo"):
                                rep["avisos"].append(f"«{c.name}»: hay periodos; la curva entrada-salida global reúne "
                                                     "eventos de todos ellos. Use la de cada periodo para ver el efecto.")
                        if ser.get("trenes"):
                            tr = ser["trenes"]
                            res_tr = (f"P2/P1 = {tr['relacion_pares']['valor']:.3g}" if tr.get("relacion_pares")
                                      else f"cambio del pulso {tr['pulsos_por_tren']} = "
                                           f"{tr['cambio_ultimo_pct']['valor']:+.3g} %" if tr.get("cambio_ultimo_pct") else "")
                            later.append(f"trenes «{c.name}»: {tr['n_trenes']} de {tr['pulsos_por_tren']} pulsos a "
                                         f"{tr['intervalo_ms']:.4g} ms; {res_tr}")
                        if ser.get("curso_temporal"):
                            later.append(f"curso temporal «{c.name}»: {len(ser['curso_temporal']['intervalos'])} "
                                         f"intervalos de {BIN_S:g} s (hoja «curso_temporal» de las mediciones)")
                        if ser.get("periodos"):
                            later.append(f"periodos «{c.name}»: {len(ser['periodos'])} (delimitados por comentarios), "
                                         "% respecto al primero")
                        for r in pend:
                            rep["revisar"].append({"tipo": "evento con medidas pendientes", "canal": c.name,
                                                   "t": r["t_evento_s"]["valor"]})
                        for r in rows:
                            snr = (r.get("relacion_senal_ruido") or {}).get("valor")
                            if snr is not None and snr < 5:
                                rep["revisar"].append({"tipo": "evento con señal/ruido < 5", "canal": c.name,
                                                       "t": r["t_evento_s"]["valor"]})
                    step(f"evocados «{c.name}»: ventana {ev.w0.value():.3g} a {ev.w1.value():.3g} ms "
                         + ("(automática desde el promedio)" if win_info else "(del panel)"))
                    for txt in later:  # resultados derivados de esta medición, después de ella en la lista de pasos
                        step(txt)
                    # interferencia de red clara: medida adicional sobre un canal con notch (el original no cambia y su
                    # medida sigue siendo la principal)
                    from ..analysis.quality import mains_interference
                    mi = mains_interference(c.data, rec.fs) if notch_if_mains else None
                    if mi:
                        dname = f"{c.name} · notch {mi['frecuencia_hz']:g} Hz (automático)"
                        d = next((x for x in win.project.derived if x.recording_id == rec.id and x.name == dname), None)
                        if d is None:  # no duplicar el canal si el análisis automático se repite
                            d = win.create_derived(key, "notch", {"freq_hz": mi["frecuencia_hz"], "q": 30.0,
                                                                  "harmonics": 3}, dname)
                        if d is not None:
                            dkey = f"der:{d.id}"
                            dlabel = _label_of(win, dkey)
                            if ev._measure_signal(dkey, dlabel, True, ask=False):
                                res = win.project.results["evocados"]
                                s2 = res["resumen"]
                                rep["evocados"].append({
                                    "senal": dlabel, "eventos": len(res["filas"]), "ventana_ms": [ev.w0.value(), ev.w1.value()],
                                    "ventana_automatica": win_info, "filtrado": f"notch {mi['frecuencia_hz']:g} Hz y armónicos",
                                    "pico_a_pico": s2.get("pico_a_pico"), "duracion_respuesta": s2.get("duracion_respuesta"),
                                    "area_neta": s2.get("area_neta"), "filas_pendientes": 0, "por_condicion": {}})
                            rep["avisos"].append(
                                f"«{c.name}»: interferencia de red a {mi['frecuencia_hz']:g} Hz (amplitud ≈ {mi['amplitud']:.3g} "
                                f"{c.unit}). Se midió además sobre «{d.name}»; compare ambas medidas antes de elegir.")
                ev.w0.setValue(w_default[0])
                ev.w1.setValue(w_default[1])

        # 2 bis. extractos cortos sin eventos (exportaciones de LabChart de una sola respuesta)
        if efs and not n_events and rec.duration <= EXTRACT_MAX_S:
            from ..analysis import evoked as E
            from ..analysis.common import measure
            rows = []
            for c in efs:
                st = E.region_stats(c.data, rec.fs, rec.t0, rec.t0, rec.t0 + rec.duration, c.unit)
                if "error" in st:
                    continue
                v = np.asarray(c.data, dtype=np.float64)
                fin = v[np.isfinite(v)][-1] if np.isfinite(v).any() else None
                row = {"canal": c.name, **st,
                       "t_maximo_rel": measure((st["t_maximo"]["valor"] - rec.t0) * 1000.0, "ms"),
                       "t_minimo_rel": measure((st["t_minimo"]["valor"] - rec.t0) * 1000.0, "ms"),
                       "valor_final": measure(fin, c.unit, note="último valor del extracto (en un canal integral, "
                                                                "la integral acumulada al final)")}
                rows.append(row)
            if rows:
                win.project.results.setdefault("extractos", {})[rec.id] = {"registro": rec.name, "filas": rows,
                                                                           "fecha": now_iso()}
                rep["extractos"] = [{"canal": r["canal"], "unidad": r["maximo"]["unidad"],
                                     **{k: r[k]["valor"] for k in ("duracion", "maximo", "t_maximo_rel", "minimo",
                                                                   "t_minimo_rel", "pico_a_pico", "area_neta",
                                                                   "valor_final")}} for r in rows]
                step(f"extracto de {rec.duration * 1000:.1f} ms sin estímulo: medidas sobre el extracto completo en "
                     f"{len(rows)} canal(es) (máximo, mínimo, pico a pico, áreas, valor final)")
                rep["avisos"].append("Registro corto sin estímulo: se trató como un extracto de una respuesta. Las medidas "
                                     "son del extracto completo, sin basal; dependen de cómo se seleccionó el extracto.")

        # 3. ECG (con derivación principal elegida: se analiza primero y sus R se usan en las demás derivaciones)
        ecg_chs = [c for c in rec.channels if c.role == A.ECG]
        princ = win.ecg_principal(rec.id) if hasattr(win, "ecg_principal") else None
        if princ not in {c.id for c in ecg_chs}:
            princ = None
        ecg_chs.sort(key=lambda c: c.id != princ)
        for c in ecg_chs:
            g = win.ecg
            key = f"orig:{c.id}"
            pr = next((i.get("preajuste") for i in rep["canales"] if i["canal"] == c.name and i.get("preajuste")), None)
            # especie confirmada (metadatos o perfil) manda; la forma de la señal solo propone si no la hay
            use_preset = confirmed or pr or preset
            # «fidm» explícito: sin él, set_state cree que es un proyecto anterior a 0.6.0 y pone la tangente
            # (DEF-N06-01). Se conserva el método que tenga el panel: base de la especie («»), el del perfil
            # aplicado o el histórico de un proyecto antiguo abierto.
            g.set_state({"preset": use_preset, "fidm": g.fidm.currentData() or ""})
            g.sig.setCurrentIndex(g.sig.findData(key))
            if princ and c.id != princ:
                n_r = g.use_r_from(princ)
                step(f"ECG «{c.name}»: {n_r} R tomados de la derivación principal «{rec.channel(princ).name}»")
            else:
                g.detect()
            rows = (win.project.results.get("ecg") or {}).get("filas", [])
            rms = g._r_markers(c.id)
            cfg_now = g.config()
            info = {"senal": _label_of(win, key), "preajuste": use_preset, "latidos": len(rms),
                    "especie_confirmada": confirmed, "origen_especie": species_src if confirmed else
                    "propuesta por la forma de la señal (no confirmada)",
                    "metodo_fin_T": cfg_now.t_method(), "metodo_inicio_P": cfg_now.p_method()}
            if not confirmed:
                rep["revisar"].append({"tipo": f"especie no confirmada: preajuste «{use_preset}» propuesto por la forma "
                                               "de la señal (escriba la especie en los metadatos o aplique un perfil)",
                                       "canal": c.name, "t": None})
                rep["avisos"].append(f"ECG «{c.name}»: especie no confirmada; el preajuste «{use_preset}» lo propuso la "
                                     "forma de la señal. Confírmela en los metadatos del registro o con un perfil.")
            if len(rms) < 3:
                rep["avisos"].append(f"ECG «{c.name}»: menos de 3 latidos; no se colocaron fiduciales.")
                rep["ecg"].append(info)
                continue
            atyp = [i for i, r in enumerate(rows) if r.get("RR", {}).get("estado") == "pendiente_revision"]
            for i in atyp:
                rep["revisar"].append({"tipo": "RR atípico", "canal": c.name, "t": rows[i]["t_R"]["valor"]})
            y, unit, ch_id = win.get_signal(key)
            idx = [rec.index_of_time(m.time) for m in rms]
            cfg = g.config()
            pol = g.ppol.currentData()
            tf = A.template_fiducials(np.asarray(y), rec.fs, idx, cfg, pol, exclude=atyp)
            info.update(fiduciales_plantilla_ms=tf["offsets_ms"], polaridad_P=pol, notas=tf.get("notas", {}))
            rep["avisos"] += [f"ECG «{c.name}»: {a}" for a in tf["avisos"]]
            if tf.get("notas", {}).get("P_ambigua"):
                alt = {}
                for other in ("positiva", "negativa"):
                    t2 = A.template_fiducials(np.asarray(y), rec.fs, idx, cfg, other, exclude=atyp)
                    o = t2["offsets_ms"]
                    if "P_inicio" in o and "QRS_inicio" in o:
                        alt[other] = {"P_inicio_ms": o["P_inicio"], "PR_ms": o["QRS_inicio"] - o["P_inicio"]}
                info["P_alternativas"] = alt
                rep["revisar"].append({"tipo": "onda P ambigua (decidir polaridad)", "canal": c.name,
                                       "t": float(rms[len(rms) // 2].time)})
            if tf["offsets_ms"]:
                summ = g.apply_template_fiducials(tf["plantilla"], tf["offsets_ms"], ecg_search_ms, min_r)
                info["traslado"] = summ
                for kind, s in (summ or {}).items():
                    if s["sin_asignar"]:
                        rep["avisos"].append(f"ECG «{c.name}»: {kind} sin asignar en {s['sin_asignar']} latido(s) "
                                             "(forma local distinta del promedio).")
            q = tf.get("plantilla") or {}
            for k_i, rv in zip(q.get("incluidos", []), q.get("r_por_latido", [])):
                if np.isfinite(rv) and rv < 0.9 and k_i < len(rms):
                    rep["revisar"].append({"tipo": f"latido poco parecido al promedio (r = {rv:.2f})", "canal": c.name,
                                           "t": float(rms[k_i].time)})
            # N06: posición de R (S o T en lugar de R, R negativa, baja amplitud); solo avisos, no cambia nada
            det_pol = (win.project.results.get("ecg_deteccion") or {}).get("polaridad", "")
            rv_r = G.r_placement_review(np.asarray(y), rec.fs, idx, det_pol, q.get("r_por_latido"), q.get("incluidos"))
            info["revision_R"] = {"global": rv_r["global"], "latidos_con_aviso": len(rv_r["latidos"])}
            for g_txt in rv_r["global"]:
                rep["avisos"].append(f"ECG «{c.name}»: {g_txt}")
                rep["revisar"].append({"tipo": "posición de R: " + g_txt.split(":")[0], "canal": c.name,
                                       "t": float(rms[len(rms) // 2].time)})
            for item in rv_r["latidos"]:
                if item["latido"] < len(rms):
                    for a_txt in item["avisos"]:
                        rep["revisar"].append({"tipo": a_txt.split(" (")[0], "canal": c.name,
                                               "t": float(rms[item["latido"]].time)})
            _method_discrepancies(win, rec, c, np.asarray(y), idx, rms, cfg, info, rep)
            res = win.project.results.get("ecg") or {}
            # L01: copia congelada del resultado automático; cada análisis automático añade una, nunca se sobrescribe
            if res.get("filas"):
                from ..analysis import review_trace as RT
                from ..buildinfo import build_record
                win.project.results.setdefault("ecg_automatico_original", {}).setdefault(
                    f"{rec.id}|{res.get('senal', '')}", []).append(RT.snapshot(res, build_record()))
            info["resumen"] = {k: res.get("resumen", {}).get(k) for k in
                               ("n_latidos", "rr_media_ms", "rr_de_ms", "fc_media_lpm", "rmssd_ms", "n_rr_atipicos",
                                "QRS_media_ms", "QRS_n", "PR_PQ_media_ms", "PR_PQ_n", "QT_media_ms", "QT_n",
                                "Tp_Te_media_ms", "Tp_Te_n", "TQ_media_ms", "TQ_n", "TQ_RR_menos_QT_media_ms")}
            # L01 (R02-D3): cada media lleva su n; la especie y el preajuste usados van con el resumen
            info["especie_aviso"] = (res.get("especie") or {}).get("aviso", "")
            notes = [(m.time, m.label) for m in win.markers_of_kind("nota")]
            ser = _series(res.get("filas", []), "t_R", ECG_SERIES, notes, rec.t0, rec.t0 + rec.duration)
            if ser:
                win.project.results.setdefault("series", {})[f"{rec.id}|{info['senal']}"] = {
                    "registro": rec.name, "recording_id": rec.id, "senal": info["senal"], "tipo": "ecg",
                    "fecha": now_iso(), **ser}
                info.update(ser)
                if ser.get("periodos"):
                    step(f"periodos ECG «{c.name}»: {len(ser['periodos'])} (delimitados por comentarios), % respecto al "
                         "primero")
                if ser.get("curso_temporal"):
                    step(f"curso temporal ECG «{c.name}»: {len(ser['curso_temporal']['intervalos'])} intervalos de "
                         f"{BIN_S:g} s (hoja «curso_temporal» de las mediciones)")
            for a in res.get("avisos_asociacion") or []:  # P0-02: navegable desde la lista «revisar»
                rep["revisar"].append({"tipo": "posible solapamiento entre un R detectado y la onda T anterior "
                                               f"(latidos {a['latido_propietario']}–{a['latido_R_interpuesto']})",
                                       "canal": c.name, "t": a["t_R_interpuesto_s"]})
            if res.get("avisos_asociacion"):
                info["avisos_solapamiento_R_T"] = len(res["avisos_asociacion"])
            if (res.get("resumen") or {}).get("advertencia_variabilidad"):  # P0-04
                info["advertencia_variabilidad"] = res["resumen"]["advertencia_variabilidad"]
            bim = [k for k, d in (res.get("coherencia") or {}).items() if d.get("bimodal")]
            if bim:
                rep["avisos"].append(f"ECG «{c.name}»: posiciones en dos grupos tras el traslado: {', '.join(bim)}.")
            rep["ecg"].append(info)
            step(f"ECG «{c.name}»: {len(rms)} R, fiduciales desde el promedio (polaridad de P: {pol})")

        # 4. control de calidad
        findings = run_quality(win)
        n_av = sum(f["nivel"] == "aviso" for f in findings)
        rep["calidad"] = {"avisos": n_av, "total": len(findings)}
        for f in findings:
            if f["nivel"] == "aviso":
                rep["revisar"].append({"tipo": f"calidad: {tipo_texto(f['tipo'])}", "canal": f["canal"],
                                       "t": f["tiempos_s"][0] if f["tiempos_s"] else None})
        step(f"control de calidad: {n_av} aviso(s)")
    rep["segundos"] = round(time.time() - t_start, 2)
    win.project.results.setdefault("analisis_automatico", {})[rec.id] = rep
    win.project.add_log("analisis_automatico", recording_id=rec.id, pasos=rep["pasos"], avisos=len(rep["avisos"]),
                        por_revisar=len(rep["revisar"]))
    win.project.dirty = True
    win.refresh_all()
    return rep


def _io_html(c, num) -> list[str]:
    import html
    if not c:
        return []
    ul, um = html.escape(c["unidad_nivel"] or ""), html.escape(c["unidad_medida"] or "")
    h = [f"<p><b>Curva entrada-salida</b> ({html.escape(c.get('medida', ''))} frente a la intensidad del estímulo)</p>"
         "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Intensidad</th><th>n</th><th>Media</th><th>DE</th>"
         "<th>S/R mediana</th><th>Responde</th></tr>"]
    for lv in c["niveles"]:
        h.append(f"<tr><td>{num(lv['nivel'])} {ul}</td><td>{lv['n']}</td><td>{num(lv['media'])} {um}</td>"
                 f"<td>{num(lv['de'], lv['media'], 3)}</td><td>{num(lv.get('sr_mediana'), sig=3)}</td>"
                 f"<td>{'sí' if lv.get('responde') else 'no'}</td></tr>")
    h.append("</table>")
    a = c.get("ajuste") or {}
    if a.get("I50", {}).get("valor") is not None:
        h.append(f"<p>Boltzmann: I50 = {num(a['I50']['valor'])} {ul}; k = {num(a['k']['valor'], sig=3)} {ul}; "
                 f"meseta inferior {num(a['abajo']['valor'], a['arriba']['valor'])} {um}, superior "
                 f"{num(a['arriba']['valor'])} {um}; R² = {num(a['R2']['valor'], sig=3)}. Modelo descriptivo.</p>")
    else:
        h.append(f"<p>Ajuste de Boltzmann no disponible: {html.escape(a.get('I50', {}).get('nota', ''))}.</p>")
    u = c.get("umbral")
    if u:
        h.append(f"<p>Umbral: {num(u['valor'])} {ul} ({html.escape(u['nota'])}).</p>" if u.get("valor") is not None
                 else f"<p>Umbral no disponible: {html.escape(u['nota'])}.</p>")
    return h


def _periods_html(periods, num) -> list[str]:
    import html
    if not periods:
        return []
    names = list(periods[0]["medidas"])
    h = ["<p><b>Periodos</b> (delimitados por los comentarios del registro; % respecto al primer periodo)</p>"
         "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Periodo</th><th>Desde (s)</th>"
         + "".join(f"<th>{html.escape(n)}</th>" for n in names) + "</tr>"]
    for p in periods:
        cells = []
        for n in names:
            m = p["medidas"][n]
            if m["media"] is None:
                cells.append("<td>—</td>")
                continue
            pct = f" ({num(m['pct_referencia'], sig=3)} %)" if m.get("pct_referencia") is not None else ""
            de = f" ± {num(m['de'], m['media'], 3)}" if m.get("de") is not None else ""
            cells.append(f"<td>{num(m['media'])}{de} {html.escape(m['unidad'] or '')} (n = {m['n']}){pct}</td>")
        h.append(f"<tr><td>{html.escape(p['periodo'])}</td><td>{num(p['inicio_s'], sig=5)}</td>{''.join(cells)}</tr>")
    h.append("</table><p>Media ± DE de los eventos o latidos de cada periodo (descriptivo, sin valores p).</p>")
    return h


def _trains_html(tr, num) -> list[str]:
    import html
    if not tr:
        return []
    kind = "Pares de pulsos" if tr["pulsos_por_tren"] == 2 else "Trenes de estímulos"
    h = [f"<p><b>{kind}</b>: {tr['n_trenes']} de {tr['pulsos_por_tren']} pulsos, intervalo {num(tr['intervalo_ms'])} ms "
         f"({num(tr['frecuencia_hz'], sig=3)} Hz)" + (f"; {tr['trenes_descartados']} grupo(s) con otro número de pulsos "
                                                     "fuera" if tr["trenes_descartados"] else "") + ".</p>",
         "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Pulso</th><th>n</th><th>Pico a pico</th>"
         "<th>P/P1 (media de los trenes)</th></tr>"]
    for p in tr["posiciones"]:
        rel = num(p["relacion_con_p1"], sig=3) + (f" ± {num(p['relacion_de'], sig=2)}" if p.get("relacion_de") else "")
        de = f" ± {num(p['de'], p['media'], 3)}" if p.get("de") is not None else ""
        h.append(f"<tr><td>{p['posicion']}</td><td>{p['n']}</td><td>{num(p['media'])}{de} "
                 f"{html.escape(p['unidad'] or '')}</td><td>{rel}</td></tr>")
    h.append("</table><p>Cada respuesta se divide por la del primer pulso de su tren. Con intervalos cortos la respuesta "
             "siguiente puede empezar sobre la cola de la anterior: la basal se mide justo antes de cada estímulo.</p>")
    return h


def _io_by_period_html(curves, num) -> list[str]:
    import html
    if not curves:
        return []
    h = ["<p><b>Curva entrada-salida por periodo</b></p><table border='1' cellspacing='0' cellpadding='3'><tr>"
         "<th>Periodo</th><th>I50</th><th>k</th><th>Meseta superior</th><th>R²</th><th>Umbral</th></tr>"]
    for c in curves:
        a = c.get("ajuste") or {}
        ul, um = html.escape(c["unidad_nivel"] or ""), html.escape(c["unidad_medida"] or "")
        u = (c.get("umbral") or {}).get("valor")
        if a.get("I50", {}).get("valor") is not None:
            cells = (f"<td>{num(a['I50']['valor'])} {ul}</td><td>{num(a['k']['valor'], sig=3)} {ul}</td>"
                     f"<td>{num(a['arriba']['valor'])} {um}</td><td>{num(a['R2']['valor'], sig=3)}</td>")
        else:
            cells = f"<td colspan='4'>no disponible: {html.escape(a.get('I50', {}).get('nota', ''))}</td>"
        h.append(f"<tr><td>{html.escape(c['periodo'])}</td>{cells}<td>{num(u)} {ul if u is not None else ''}</td></tr>")
    h.append("</table>")
    return h


def _periods_by_condition_html(pc, num) -> list[str]:
    import html
    if not pc:
        return []
    first = next(iter(pc.values()))
    labels = [p["periodo"] for p in first]
    h = ["<p><b>Pico a pico por intensidad y periodo</b> (media; entre paréntesis, % del primer periodo)</p>"
         "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Condición</th>"
         + "".join(f"<th>{html.escape(x)}</th>" for x in labels) + "</tr>"]
    for lab, periods in pc.items():
        cells = []
        for p in periods:
            m = p["medidas"]["pico_a_pico"]
            pct = f" ({num(m['pct_referencia'], sig=3)} %)" if m.get("pct_referencia") is not None else (
                " (sin respuesta)" if m.get("sin_respuesta") else "")
            cells.append(f"<td>{num(m['media'])} {html.escape(m['unidad'] or '')} (n = {m['n']}){pct}</td>"
                         if m["media"] is not None else "<td>—</td>")
        h.append(f"<tr><td>{html.escape(lab)}</td>{''.join(cells)}</tr>")
    h.append("</table><p>«Sin respuesta»: la intensidad no supera el ruido de la basal (ver la curva entrada-salida); "
             "su pico a pico mide ruido y no se da porcentaje.</p>")
    return h


# M02 (A3): ya no hay tope de almacenamiento. Antes (M01) solo se guardaban las 300 mayores por canal; ahora se
# guardan todas y la bandeja de revisión (gui/review_tray.py) las pinta por páginas.


def _method_discrepancies(win, rec, c, y, idx, rms, cfg, info, rep) -> None:
    """M01 (EXP03): latidos cuyo marcador colocado discrepa de la medida individual del latido más de 2·σ_CSE, o
    sin medida individual que lo respalde. Solo ECG humano (validado con LUDB, conjunto de prueba). No cambia ningún
    marcador ni valor: añade motivos a la lista «revisar» y recuentos a la información del canal."""
    from ..analysis import ecg_individual as EI
    if cfg.preset != "humano" or len(rms) < 3:
        info["discrepancias_metodos"] = {"evaluado": False, "motivo": "solo validado en ECG humano"
                                         if cfg.preset != "humano" else "menos de 3 latidos"}
        return
    ind = EI.assisted_beats(y, rec.fs, cfg, np.asarray(idx, dtype=np.int64))
    by_owner = {}
    for m in win.project.markers:
        if m.recording_id == rec.id and m.channel_id == c.id and m.kind in EI.TOLERANCE_MS:
            by_owner.setdefault((m.group, m.kind), m)
    from ..analysis import strict_reading as SR
    counts = {k: {"discrepan": 0, "sin_medida_individual": 0, "coinciden": 0} for k in EI.TOLERANCE_MS}
    items = []
    status = {}  # M03: {t_R: {fiducial: coincide | discrepa | sin_medida}} para la lectura estricta
    for k, r in enumerate(rms):
        diffs, missing = [], []
        st = status.setdefault(float(r.time), {})
        for kind, tol in EI.TOLERANCE_MS.items():
            m = by_owner.get((r.id, kind))
            if m is None:
                continue
            a = ind[k].get(kind) if k < len(ind) else None
            if a is None:
                counts[kind]["sin_medida_individual"] += 1
                missing.append(kind)
                st[kind] = SR.SIN_MEDIDA
                continue
            d = abs((rec.t0 + a) - m.time) * 1000.0
            if d > tol:
                counts[kind]["discrepan"] += 1
                diffs.append((kind, d))
                st[kind] = SR.DISCREPA
            else:
                counts[kind]["coinciden"] += 1
                st[kind] = SR.COINCIDE
        if diffs or missing:
            txt = ("discrepancia entre la medida del latido y la plantilla: "
                   + ", ".join(f"{kd} {d:.0f} ms" for kd, d in diffs) if diffs else "")
            if missing:
                txt += ("; " if txt else "") + "sin medida propia del latido: " + ", ".join(missing)
            items.append((max((d for _, d in diffs), default=0.0), len(missing), float(r.time), txt))
    items.sort(key=lambda t: (-t[0], -t[1]))
    for mag, _, t, txt in items:
        rep["revisar"].append({"tipo": txt, "canal": c.name, "t": t, "magnitud_ms": round(float(mag), 1)})
    res_now = (getattr(win.project, "results", None) or {}).get("ecg") or {}
    if res_now.get("filas"):
        strict = SR.strict_summary(res_now["filas"], status)
        info["lectura_estricta"] = strict
        res_now["lectura_estricta"] = strict  # viaja con el resultado (proyecto, informes); se pierde al recalcular
    info["discrepancias_metodos"] = {"evaluado": True, "latidos_con_discrepancia": len(items),
                                     "en_lista_revisar": len(items), "por_fiducial": counts,
                                     "tolerancias_ms": dict(EI.TOLERANCE_MS)}
    if items:
        rep["avisos"].append(f"ECG «{c.name}»: {len(items)} latido(s) con fiduciales que discrepan de la medida del "
                             "propio latido o sin ella; en LUDB esos fiduciales tienen errores mucho mayores (p. ej. "
                             "fin de T: p90 162 ms frente a 38 ms). Revíselos primero (lista «revisar»).")


def report_html(rep: dict) -> str:
    """Resumen legible del análisis automático de un registro."""
    import html

    def num(x, ref=None, sig=4):
        if x is None or (isinstance(x, float) and not np.isfinite(x)):
            return "—"
        # DE de valores idénticos sale como 1e-13 por redondeo de coma flotante: se muestra 0
        scale = abs(ref) if ref not in (None, 0) else abs(x)
        if scale and abs(x) < 1e-9 * scale:
            x = 0.0
        return f"{x:.{sig}g}"

    def fmt(v, unit="", ref=None):
        if isinstance(v, dict):
            if v.get("media") is None:
                return "—"
            de = f" ± {num(v['de'], v['media'], 3)}" if v.get("de") is not None else ""
            return f"{num(v['media'])}{de} {v.get('unidad', '')} (n = {v.get('n')})"
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return "—"
        return f"{num(v, ref)} {unit}".strip()
    h = [f"<h3>Análisis automático · {html.escape(rep['registro'])}</h3>",
         f"<p>{rep['fecha']} · {rep['segundos']} s. Los valores automáticos y asistidos quedan con su estado; "
         "revise la lista de abajo antes de usar los resultados.</p><p><b>Pasos</b></p><ol>"]
    h += [f"<li>{html.escape(p)}</li>" for p in rep["pasos"]] + ["</ol>"]
    for e in rep["evocados"]:
        w = e.get("ventana_ms") or [None, None]
        wtxt = (f"ventana {w[0]:.3g} a {w[1]:.3g} ms" + (" (automática desde el promedio)" if e.get("ventana_automatica")
                                                       else " (del panel)")) if w[0] is not None else ""
        h.append(f"<p><b>Evocados · {html.escape(e['senal'])}</b>: {e['eventos']} eventos; {wtxt}; pico a pico "
                 f"{html.escape(fmt(e['pico_a_pico']))}; duración {html.escape(fmt(e['duracion_respuesta']))}; "
                 f"área neta {html.escape(fmt(e['area_neta']))}; filas con medidas pendientes: {e['filas_pendientes']}.</p>")
        pc = e.get("por_condicion") or {}
        if len(pc) > 1:
            h.append("<table border='1' cellspacing='0' cellpadding='3'><tr><th>Condición</th><th>Pico a pico</th>"
                     "<th>Duración</th><th>Área neta</th><th>Latencia del pico positivo</th></tr>")
            for lab_c, m in pc.items():
                h.append(f"<tr><td>{html.escape(lab_c)}</td>" + "".join(
                    f"<td>{html.escape(fmt(m[k]))}</td>" for k in
                    ("pico_a_pico", "duracion_respuesta", "area_neta", "latencia_pico_positivo")) + "</tr>")
            h.append("</table><p>Media ± DE de los eventos de cada condición dentro del registro (descriptivo; los "
                     "eventos de un mismo animal no son independientes).</p>")
        h += _io_html(e.get("entrada_salida"), num) + _periods_html(e.get("periodos"), num)
        h += _periods_by_condition_html(e.get("periodos_por_condicion"), num)
        h += _io_by_period_html(e.get("entrada_salida_por_periodo"), num)
        h += _trains_html(e.get("trenes"), num)
    if rep.get("extractos"):
        h.append("<p><b>Extracto completo</b> (sin estímulo; medidas sobre todo el extracto, sin basal)</p>"
                 "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Canal</th><th>Máximo</th><th>t máx (ms)</th>"
                 "<th>Mínimo</th><th>t mín (ms)</th><th>Pico a pico</th><th>Área neta</th><th>Valor final</th></tr>")
        for x in rep["extractos"]:
            u = html.escape(x["unidad"] or "")
            h.append(f"<tr><td>{html.escape(x['canal'])}</td><td>{num(x['maximo'])} {u}</td><td>{num(x['t_maximo_rel'])}</td>"
                     f"<td>{num(x['minimo'])} {u}</td><td>{num(x['t_minimo_rel'])}</td><td>{num(x['pico_a_pico'])} {u}</td>"
                     f"<td>{num(x['area_neta'])} {u}·ms</td><td>{num(x['valor_final'])} {u}</td></tr>")
        h.append("</table>")
    for e in rep["ecg"]:
        s = e.get("resumen") or {}
        h.append(f"<p><b>ECG · {html.escape(e['senal'])}</b> (preajuste {e['preajuste']}): {e['latidos']} latidos; "
                 f"RR {fmt(s.get('rr_media_ms'), 'ms')} (DE {fmt(s.get('rr_de_ms'), 'ms', s.get('rr_media_ms'))}); FC {fmt(s.get('fc_media_lpm'), 'lpm')}; "
                 f"RR atípicos {s.get('n_rr_atipicos', '—')}; QRS {fmt(s.get('QRS_media_ms'), 'ms')}; "
                 f"PR/PQ {fmt(s.get('PR_PQ_media_ms'), 'ms')}; QT {fmt(s.get('QT_media_ms'), 'ms')}. "
                 "Fiduciales asistidos desde el promedio: pendientes de revisión.</p>")
        if e.get("advertencia_variabilidad"):
            h.append("<p><b>⚠ variabilidad limitada por el método.</b> " + html.escape(e["advertencia_variabilidad"])
                     + "</p>")
        from ..analysis.strict_reading import strict_html
        h.append(strict_html(e.get("lectura_estricta"), html.escape))
        for pol, a in (e.get("P_alternativas") or {}).items():
            h.append(f"<p>Si la onda P es la deflexión {pol}: inicio de P a {a['P_inicio_ms']:.1f} ms de R, "
                     f"PR/PQ ≈ {a['PR_ms']:.1f} ms (desde el promedio).</p>")
        h += _periods_html(e.get("periodos"), num)
    if rep["avisos"]:
        h.append("<p><b>Avisos</b></p><ul>" + "".join(f"<li>{html.escape(a)}</li>" for a in rep["avisos"]) + "</ul>")
    h.append(f"<p><b>Para revisar</b>: {len(rep['revisar'])} elemento(s)"
             f"{' (doble clic en la tabla para ir a cada uno)' if rep['revisar'] else ''}.</p>")
    return "\n".join(h)


# ---------------------------------------------------------------- lotes

def batch_inputs(paths) -> list[str]:
    """Archivos de entrada a partir de archivos o carpetas (TXT, CSV, XLSX; sin recursión)."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            for f in sorted(os.listdir(p)):
                if f.lower().endswith((".txt", ".csv", ".xlsx", ".xlsm")):
                    out.append(os.path.join(p, f))
        elif os.path.isfile(p):
            out.append(p)
    return out


def _design_columns():
    from ..core.model import EXPERIMENT_FIELDS
    return [k for k, _ in EXPERIMENT_FIELDS]


def write_design_template(files, path: str) -> str:
    """Plantilla CSV de la tabla de diseño: una fila por archivo y una columna por metadato experimental.
    El investigador la rellena; el programa no deduce nada de los nombres de archivo."""
    import csv
    cols = ["archivo"] + _design_columns()
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(cols)
        for f in batch_inputs(files):
            w.writerow([os.path.basename(f)] + [""] * (len(cols) - 1))
    return path


def read_design(path: str) -> tuple[dict, list[str]]:
    """Lee la tabla de diseño (CSV con ; o , o XLSX). Devuelve ({nombre de archivo: metadatos}, avisos).

    Obligatoria la columna «archivo» (nombre exacto, con o sin extensión). Las columnas reconocidas son las claves
    de los metadatos experimentales (animal_id, grupo, tratamiento…) o sus etiquetas; las demás se ignoran con aviso.
    """
    from ..core.model import EXPERIMENT_FIELDS
    by_label = {lab.strip().lower(): k for k, lab in EXPERIMENT_FIELDS}
    keys = set(_design_columns())
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
        table = [["" if c is None else str(c) for c in row] for row in ws.iter_rows(values_only=True)]
    else:
        import csv
        with open(path, encoding="utf-8-sig", newline="") as fh:
            text = fh.read()
        delim = ";" if text.count(";") >= text.count(",") else ","
        table = list(csv.reader(text.splitlines(), delimiter=delim))
    table = [r for r in table if any(str(c).strip() for c in r)]
    if not table:
        raise ValueError("La tabla de diseño está vacía.")
    head = [str(c).strip() for c in table[0]]
    norm = [h.lower() for h in head]
    if "archivo" not in norm:
        raise ValueError("La tabla de diseño necesita una columna «archivo».")
    i_file = norm.index("archivo")
    cols, avisos = {}, []
    for j, h in enumerate(norm):
        if j == i_file or not h:
            continue
        k = h if h in keys else by_label.get(h)
        if k:
            cols[j] = k
        else:
            avisos.append(f"Columna «{head[j]}» de la tabla de diseño no reconocida: se ignora.")
    out = {}
    for r in table[1:]:
        name = str(r[i_file]).strip() if i_file < len(r) else ""
        if not name:
            continue
        if name in out:
            avisos.append(f"El archivo «{name}» aparece dos veces en la tabla de diseño: se usa la última fila.")
        out[name] = {k: str(r[j]).strip() for j, k in cols.items() if j < len(r) and str(r[j]).strip()}
    return out, avisos


def _design_for(design: dict, path: str) -> dict | None:
    base = os.path.basename(path)
    stem = os.path.splitext(base)[0]
    return design.get(base, design.get(stem))


def _group_summaries(per_rec: list[dict]) -> tuple[list[dict], list[dict], list[dict], list[str]]:
    """Resumen por grupo (n = animales) de cada señal, condición y medida, con la función probada de N01-B, y su
    comparación entre grupos con el animal como unidad (sin corregir; la corrección de Holm se aplica al final)."""
    from ..analysis.groups import compare_groups, summarize_by_group
    measures = {"evocados": ("pico_a_pico", "duracion_respuesta", "area_neta", "latencia_pico_positivo"),
                "ecg": ("RR", "FC", "QRS", "PR_PQ", "QT"),
                "extracto": ("maximo", "minimo", "pico_a_pico", "area_neta", "t_maximo_rel", "valor_final")}
    blocks = {}
    for r in per_rec:
        blocks.setdefault((r["tipo"], r["senal"], r["condicion"]), []).append(r)
    rows, animals, comparisons, avisos = [], [], [], set()
    for (tipo, senal, cond), items in sorted(blocks.items()):
        for mk in measures[tipo]:
            s = summarize_by_group(items, mk)
            avisos.update(s["avisos"])
            for g in s["por_grupo"]:
                rows.append({"tipo": tipo, "senal": senal, "condicion": cond, "medida": mk, **g})
            for a in s["por_animal"]:
                animals.append({"tipo": tipo, "senal": senal, "condicion": cond, "medida": mk, "unidad": s["unidad"], **a})
            c = compare_groups(s["por_animal"])
            if c:
                comparisons.append({"tipo": tipo, "senal": senal, "condicion": cond, "medida": mk, "unidad": s["unidad"],
                                    **c})
    return rows, animals, comparisons, sorted(avisos)


def _period_group_summaries(per_series: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """% del periodo de referencia por grupo (n = animales): cada registro aporta su porcentaje de cada periodo; se
    promedia por animal y después por grupo. Los periodos se emparejan por su orden (1.º, 2.º...), porque el texto de
    los comentarios puede variar entre archivos; la tabla muestra los textos encontrados."""
    from collections import Counter
    from ..analysis.groups import compare_groups, compare_to_reference, summarize_by_group
    blocks = {}
    comparisons = []
    for item in per_series:
        for k, per in enumerate(item["periodos"]):
            for mk, m in per["medidas"].items():
                blocks.setdefault((item["tipo"], item["senal"], mk, k), []).append((item, per["periodo"], m))
    rows, avisos = [], set()
    for (tipo, senal, mk, k), entries in sorted(blocks.items()):
        labels = Counter(lab for _, lab, _ in entries)
        unit = next((m["unidad"] for _, _, m in entries if m.get("unidad")), "")
        for what, key, u in (("pct_referencia", "pct_referencia", "%"), ("media", "media", unit)):
            recs = [{"registro": it["registro"], "animal_id": it.get("animal_id", ""), "grupo": it.get("grupo", ""),
                     "filas": [{what: {"valor": m.get(key), "unidad": u}}]} for it, _, m in entries]
            if what == "pct_referencia" and k == 0:
                continue  # el periodo de referencia es el 100 % por definición
            sm = summarize_by_group(recs, what)
            avisos.update(sm["avisos"])
            for g in sm["por_grupo"]:
                rows.append({"tipo": tipo, "senal": senal, "medida": mk, "periodo_n": k + 1,
                             "periodo": " | ".join(f"{lab} ({c})" if len(labels) > 1 else lab
                                                   for lab, c in labels.most_common()),
                             "valor": "% del periodo 1" if what == "pct_referencia" else "media", "unidad": u, **g})
            if what == "pct_referencia":  # el efecto del tratamiento se compara en % de la basal de cada animal
                c = compare_groups(sm["por_animal"])
                if c:
                    comparisons.append({"tipo": tipo, "senal": senal, "condicion": f"periodo {k + 1} (% del periodo 1)",
                                        "medida": mk, "unidad": "%", **c})
                # dentro de cada grupo: cada animal es su propio control (periodo k frente al 100 % del periodo 1)
                for c in compare_to_reference(sm["por_animal"], 100.0):
                    comparisons.append({"tipo": tipo, "senal": senal,
                                        "condicion": f"periodo {k + 1} frente al periodo 1 (dentro del grupo)",
                                        "medida": mk, "unidad": "%", **c})
    return rows, comparisons, sorted(avisos)


def _with_holm(comparisons: list[dict]) -> list[dict]:
    """Añade p de Holm sobre todas las comparaciones con prueba del lote (exploratorio: muchas medidas)."""
    from ..analysis.groups import holm
    adj = holm([c.get("p") for c in comparisons])
    out = []
    for c, a in zip(comparisons, adj):
        row = {k: v for k, v in c.items() if k not in ("grupos", "n_animales", "medias")}
        row["grupos"] = " | ".join(f"{g} (n = {c['n_animales'][g]}, media {c['medias'][g]:.4g})" for g in c["grupos"])
        row["p_holm"] = a
        row["n_comparaciones"] = sum(x.get("p") is not None for x in comparisons)
        out.append(row)
    return out


BATCH_SPECIES_MODES = ("advertir", "exigir")


def _species_state(reps, mode: str) -> dict:
    """M01 (B3): estado de especie de un archivo del lote. «confirmada» si todos sus ECG tienen especie confirmada
    (metadatos, tabla de diseño o perfil); «no_confirmada» si alguno usó un preajuste propuesto por la forma de la
    señal; «sin_ecg» si no hay ECG. La especie nunca se deduce de la forma: solo se informa qué preajuste se usó."""
    ecg = [e for rep in reps for e in rep.get("ecg", [])]
    if not ecg:
        return {"estado": "sin_ecg", "modo": mode}
    unconf = [e for e in ecg if not e.get("especie_confirmada")]
    st = {"estado": "no_confirmada" if unconf else "confirmada", "modo": mode,
          "preajustes": sorted({str(e.get("preajuste")) for e in ecg}),
          "senales_no_confirmadas": [e.get("senal", "") for e in unconf]}
    if unconf:
        st["texto"] = ("especie no confirmada: preajuste " + ", ".join(sorted({f"«{e.get('preajuste')}»" for e in unconf}))
                       + " propuesto por la forma de la señal" + (" (procesamiento experimental autorizado con el modo "
                                                                  "«advertir»)" if mode == "advertir" else ""))
    return st


def run_batch(paths, out_dir: str, profile: dict | None = None, progress=None, cancel=None,
              design: str | dict | None = None, on_item=None, species_mode: str = "exigir") -> dict:
    """Importa y analiza cada archivo en una ventana de trabajo oculta (el proyecto abierto no se toca).

    Por cada archivo guarda `<nombre>.efproj` y `<nombre>_mediciones.xlsx` en out_dir. Al final escribe
    `lote_resumen.xlsx` (una fila por registro y señal, y la lista de elementos a revisar) e
    `lote_informe.html`. Un archivo que falla se registra y el lote sigue.
    on_item(k, item) se llama al terminar cada archivo (estado, filas medidas, elementos a revisar, avisos, error).
    species_mode: «exigir» (predeterminado desde M02, A2) no guarda ni exporta un archivo con algún ECG sin especie
    confirmada: queda «bloqueado» con el motivo y el lote sigue. «advertir» (modo exploratorio explícito) los analiza
    y lo deja escrito en cada archivo, en el resumen y en el informe. Los archivos sin ECG no se ven afectados.
    """
    if species_mode not in BATCH_SPECIES_MODES:
        raise ValueError(f"modo de especie desconocido: {species_mode!r} (use {', '.join(BATCH_SPECIES_MODES)})")
    from ..core.model import Project
    from ..io import importers as I
    from ..io import project_io as P
    from ..io.export import export_measurements
    from .main_window import MainWindow
    files = batch_inputs(paths)
    os.makedirs(out_dir, exist_ok=True)
    design_avisos = []
    design_path = None
    if isinstance(design, str):
        design_path = os.path.abspath(design)
        design, design_avisos = read_design(design)
    design = design or {}
    worker = _worker_window(MainWindow)
    summary = {"fecha": now_iso(), "salida": os.path.abspath(out_dir), "archivos": [], "filas": [], "revisar": [],
               "perfil": profile["nombre"] if profile else None, "diseno": design_path,
               "avisos_diseno": list(design_avisos), "series": {}, "modo_especie": species_mode}
    per_rec = []
    per_series = []
    try:
        for k, path in enumerate(files):
            if cancel is not None and cancel():
                summary["cancelado"] = True
                break
            if progress is not None:
                progress(k, len(files), os.path.basename(path))
            item = {"archivo": os.path.abspath(path), "ok": False}
            try:
                recs = I.import_file(path)
                stem = os.path.splitext(os.path.basename(path))[0]
                worker._load(Project(name=stem))
                meta = _design_for(design, path) if design else None
                n_rec0, n_ser0 = len(per_rec), len(per_series)
                if design and meta is None:
                    summary["avisos_diseno"].append(f"«{os.path.basename(path)}» no está en la tabla de diseño: se "
                                                    "analizó y exportó, pero no entra en los resúmenes por grupo.")
                for rec in recs:
                    if meta:
                        rec.experiment.update(meta)
                worker.add_recordings(recs)
                if meta:
                    worker.project.add_log("metadatos_desde_tabla_de_diseno", tabla=design_path, metadatos=meta)
                if profile:
                    worker.apply_profile(profile)
                reps = []
                for rec in list(worker.project.recordings):
                    worker.rec_id = rec.id
                    worker.refresh_all()
                    reps.append(analyze_recording(worker))
                item["especie"] = _species_state(reps, species_mode)
                if species_mode == "exigir" and item["especie"]["estado"] == "no_confirmada":
                    item.update(bloqueado=True, error="bloqueado: " + item["especie"]["texto"] + ". Escriba la especie "
                                "en la tabla de diseño o en los metadatos, o aplique un perfil de esa especie.")
                    summary["archivos"].append(item)
                    if on_item is not None:
                        on_item(k, item)
                    continue
                proj = P.save_project(worker.project, os.path.join(out_dir, stem + P.EXT))
                tables = {}
                for key, name in (("evocados_por_senal", "evocados"), ("ecg_por_registro", "ecg"), ("extractos", "extractos")):
                    rows = []
                    for r in (worker.project.results.get(key) or {}).values():
                        for row in r.get("filas", []):
                            rows.append({"registro": r.get("registro", ""), "senal": r.get("senal", ""), **row})
                    if rows:
                        tables[name] = rows
                ser_tables = series_tables(worker.project.results)
                tables.update(ser_tables)
                for name, rows in ser_tables.items():
                    summary["series"].setdefault(name, []).extend({"archivo": stem, **r} for r in rows)
                xlsx = None
                if tables:
                    xlsx = export_measurements(os.path.join(out_dir, stem + "_mediciones.xlsx"), tables,
                                               {"archivo_origen": os.path.abspath(path), "analisis": "automático (lote)"},
                                               None, worker.export_extras())[0]
                item.update(ok=True, proyecto=proj, mediciones=xlsx, registros=len(reps), metadatos=meta or {},
                            filas_medidas=sum(len(tables.get(k, [])) for k in ("evocados", "ecg", "extractos")),
                            revisar=sum(len(r["revisar"]) for r in reps))
                recs_by_id = {r.id: r for r in worker.project.recordings}
                for key, tipo in (("evocados_por_senal", "evocados"), ("ecg_por_registro", "ecg")):
                    for res in (worker.project.results.get(key) or {}).values():
                        rr = recs_by_id.get(res.get("recording_id"))
                        exp = rr.experiment if rr else {}
                        filas = [f for f in res.get("filas", []) if not f.get("excluido")]
                        conds = {"(todas)": filas}
                        if tipo == "evocados":
                            labs = {f.get("etiqueta_evento") or "" for f in filas}
                            if len(labs) > 1:
                                for lab in labs:
                                    conds[lab or "(sin etiqueta)"] = [f for f in filas
                                                                      if (f.get("etiqueta_evento") or "") == lab]
                        for cond, ff in conds.items():
                            per_rec.append({"registro": f"{stem} · {res.get('registro', '')}",
                                            "animal_id": exp.get("animal_id", ""), "grupo": exp.get("grupo", ""),
                                            "tipo": tipo, "senal": res.get("senal", ""), "condicion": cond, "filas": ff})
                # extractos de una respuesta: una fila por canal; la señal es el canal con su unidad, para no mezclar
                # amplitud, derivada e integral exportadas en archivos distintos
                for rid, res in (worker.project.results.get("extractos") or {}).items():
                    rr = recs_by_id.get(rid)
                    exp = rr.experiment if rr else {}
                    for row in res.get("filas", []):
                        unit = (row.get("maximo") or {}).get("unidad", "")
                        per_rec.append({"registro": f"{stem} · {res.get('registro', '')}",
                                        "animal_id": exp.get("animal_id", ""), "grupo": exp.get("grupo", ""),
                                        "tipo": "extracto", "senal": f"{row.get('canal', '')} [{unit}]",
                                        "condicion": "(todas)", "filas": [row]})
                for key_s, entry in (worker.project.results.get("series") or {}).items():
                    if entry.get("periodos"):
                        rr = recs_by_id.get(entry.get("recording_id") or key_s.split("|")[0])
                        exp = rr.experiment if rr else {}
                        per_series.append({"registro": f"{stem} · {entry.get('registro', '')}", "tipo": entry["tipo"],
                                           "senal": entry["senal"], "animal_id": exp.get("animal_id", ""),
                                           "grupo": exp.get("grupo", ""), "periodos": entry["periodos"]})
                if design and meta is None:  # con tabla de diseño, el investigador decide qué entra en los grupos
                    del per_rec[n_rec0:], per_series[n_ser0:]
                for rep in reps:
                    for e in rep["evocados"]:
                        conds = {"(todas)": {m: e.get(m) or {} for m in ("pico_a_pico", "duracion_respuesta", "area_neta")}}
                        if len(e.get("por_condicion") or {}) > 1:
                            conds.update(e["por_condicion"])
                        for lab_c, vals in conds.items():
                            row = {"archivo": stem, "registro": rep["registro"], "tipo": "evocados", "senal": e["senal"],
                                   "condicion": lab_c, "n": e["eventos"] if lab_c == "(todas)" else
                                   (vals.get("pico_a_pico") or {}).get("n"), "pendientes": e["filas_pendientes"],
                                   "ventana_ms": e.get("ventana_ms")}
                            for m in ("pico_a_pico", "duracion_respuesta", "area_neta"):
                                v = vals.get(m) or {}
                                row[f"{m}_media"], row[f"{m}_de"], row[f"{m}_unidad"] = v.get("media"), v.get("de"), v.get("unidad")
                            summary["filas"].append(row)
                    for e in rep["ecg"]:
                        s = e.get("resumen") or {}
                        row = {"archivo": stem, "registro": rep["registro"], "tipo": "ecg", "senal": e["senal"],
                               "n": e["latidos"], "p_ambigua": bool((e.get("notas") or {}).get("P_ambigua"))}
                        row.update({k: v for k, v in s.items()})
                        row["especie_aviso"] = e.get("especie_aviso", "")  # L01
                        summary["filas"].append(row)
                    for x in rep.get("extractos") or []:
                        summary["filas"].append({"archivo": stem, "registro": rep["registro"], "tipo": "extracto",
                                                 "senal": x["canal"], "unidad": x["unidad"],
                                                 **{k: x[k] for k in ("duracion", "maximo", "t_maximo_rel", "minimo",
                                                                      "t_minimo_rel", "pico_a_pico", "area_neta",
                                                                      "valor_final")}})
                    for r in rep["revisar"]:
                        summary["revisar"].append({"archivo": stem, "registro": rep["registro"], **r})
                    item.setdefault("avisos", []).extend(rep["avisos"])
            except Exception as e:  # el lote sigue con el siguiente archivo
                item["error"] = f"{type(e).__name__}: {e}"
            summary["archivos"].append(item)
            if on_item is not None:
                on_item(k, item)
        if progress is not None:
            progress(len(files), len(files), "")
        summary["por_grupo"], summary["por_animal"], comp, summary["avisos_grupos"] = _group_summaries(per_rec)
        summary["periodos_por_grupo"], comp_p, av_p = _period_group_summaries(per_series)
        summary["comparacion_grupos"] = _with_holm(comp + comp_p)
        summary["avisos_grupos"] = sorted(set(summary["avisos_grupos"]) | set(av_p))
        _write_batch_outputs(summary, out_dir)
    finally:
        worker._load(Project(name="lote"))  # libera los datos del último archivo; la ventana se reutiliza
        worker.project.dirty = False
    return summary


_WORKER = None


def _worker_window(cls):
    """Una sola ventana de trabajo oculta por proceso, reutilizada entre lotes. No se destruye durante la sesión:
    pyqtgraph guarda referencias globales a sus vistas y destruir ventanas a mitad de sesión resultó inseguro
    (corrupción de memoria observada al forzar su eliminación en pruebas)."""
    global _WORKER
    if _WORKER is None:
        _WORKER = cls()
        _WORKER.hide()
        _WORKER._autosave_timer.stop()  # la ventana de lotes no hace copias de recuperación
    return _WORKER


def _batch_html(summary: dict, out_dir: str) -> list[str]:
    """Informe del lote: archivos, resumen por grupo, periodos por grupo y curvas entrada-salida."""
    import html
    from ..buildinfo import version_label
    from ..analysis.nomenclature import display_name

    def mname(key):
        return f"<span title='{html.escape(key)}'>{html.escape(display_name(key))}</span>"

    def num(x, sig=4):
        if x is None or (isinstance(x, float) and not np.isfinite(x)):
            return "—"
        return f"{x:.{sig}g}" if isinstance(x, (int, float)) else html.escape(str(x))

    def table(head, rows):
        out = ["<table><tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in head) + "</tr>"]
        out += ["<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows]
        return out + ["</table>"]

    ok = sum(a["ok"] for a in summary["archivos"])
    h = ["<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Lote</title><style>"
         "body{font-family:Segoe UI,Arial,sans-serif;margin:24px;max-width:1200px;color:#1b1b1b;background:#ffffff}"
         "table{border-collapse:collapse;margin:8px 0 20px}th,td{border:1px solid #c8c8c8;padding:3px 8px;"
         "text-align:left;font-size:13px}th{background:#eef2f6}td.n{text-align:right}.err{color:#b00020}"
         "p.nota{color:#555;font-size:13px}</style></head><body>",
         f"<h1>Análisis automático por lotes</h1><p>Señalidor {version_label()} · {summary['fecha']} · {ok} de "
         f"{len(summary['archivos'])} archivos analizados · perfil: {html.escape(summary.get('perfil') or 'configuración actual')}"
         f"{' · tabla de diseño: ' + html.escape(os.path.basename(summary['diseno'])) if summary.get('diseno') else ''}.</p>"
         "<p class='nota'>Software de investigación; no es un resultado clínico. Los valores asistidos están pendientes "
         f"de revisión: {len(summary['revisar'])} elemento(s) en la hoja «revisar» de "
         "<a href='lote_resumen.xlsx'>lote_resumen.xlsx</a>.</p>", "<h2>Archivos</h2>"]
    rows = []
    for a in summary["archivos"]:
        name = html.escape(os.path.basename(a["archivo"]))
        med = a.get("mediciones")
        link = f"<a href='{html.escape(os.path.relpath(med, out_dir))}'>mediciones</a>" if med else "—"
        st = "correcto" if a["ok"] else f"<span class='err'>error: {html.escape(a.get('error', ''))}</span>"
        meta = a.get("metadatos") or {}
        sp = a.get("especie") or {}
        sp_txt = {"confirmada": "confirmada", "sin_ecg": "—"}.get(sp.get("estado"), "")
        if sp.get("estado") == "no_confirmada":
            sp_txt = "<span class='err'>⚠ NO CONFIRMADA</span>"
        rows.append([name, st, html.escape(str(meta.get("animal_id", ""))), html.escape(str(meta.get("grupo", ""))),
                     sp_txt, str(len(a.get("avisos", []))), link])
    n_unconf = sum((a.get("especie") or {}).get("estado") == "no_confirmada" for a in summary["archivos"])
    if n_unconf:
        h.append(f"<p class='err'><b>⚠ {n_unconf} archivo(s) con ECG sin especie confirmada</b> "
                 + ("(bloqueados: no se guardaron ni exportaron)." if summary.get("modo_especie") == "exigir" else
                    "(procesamiento experimental: el preajuste lo propuso la forma de la señal; un ECG humano medido "
                    "con el preajuste de rata deja PR, QT, Tp–Te y TQ sin valor).") + "</p>")
    h += table(["Archivo", "Estado", "Animal", "Grupo", "Especie", "Avisos", "Mediciones"], rows)
    grp = summary.get("por_grupo") or []
    if grp:
        h.append("<h2>Resumen por grupo</h2><p class='nota'>Eventos o latidos → media por registro → media por animal "
                 "→ grupo. n = número de animales. Descriptivo, sin valores p.</p>")
        h += table(["Tipo", "Señal", "Condición", "Medida", "Grupo", "Media", "DE", "EEM", "n animales", "Unidad"],
                   [[r["tipo"], html.escape(r["senal"]), html.escape(str(r["condicion"])), mname(r["medida"]),
                     html.escape(str(r["grupo"])), num(r.get("media")), num(r.get("de"), 3), num(r.get("eem"), 3),
                     str(r.get("n_animales")), html.escape(r.get("unidad") or "")] for r in grp])
    pg = [r for r in summary.get("periodos_por_grupo") or [] if r["valor"].startswith("%")]
    if pg:
        h.append("<h2>Periodos por grupo (% del periodo 1)</h2><p class='nota'>Cada registro aporta su porcentaje; "
                 "media por animal y por grupo (n = animales). Los periodos se emparejan por su orden; la columna "
                 "«Comentarios» muestra los textos encontrados.</p>")
        h += table(["Tipo", "Señal", "Medida", "Periodo", "Comentarios", "Grupo", "Media (%)", "DE", "n animales"],
                   [[r["tipo"], html.escape(r["senal"]), mname(r["medida"]), str(r["periodo_n"]), html.escape(r["periodo"]),
                     html.escape(str(r["grupo"])), num(r.get("media")), num(r.get("de"), 3), str(r.get("n_animales"))]
                    for r in pg])
    comp = summary.get("comparacion_grupos") or []
    if comp:
        h.append("<h2>Comparación entre grupos (exploratoria)</h2><p class='nota'>Unidad: el animal (una media por "
                 "animal). Dos grupos: t de Welch, U de Mann-Whitney y g de Hedges; más de dos: ANOVA de una vía, "
                 "Kruskal-Wallis y η². Periodos dentro de cada grupo (cada animal su propio control): t de una muestra "
                 "del % frente a 100, rangos con signo de Wilcoxon y dz. «p Holm» corrige por todas las comparaciones del lote: el programa compara todo "
                 "lo que mide, así que un p sin corregir pequeño puede ser casual. Sin prueba con menos de 3 animales "
                 "por grupo. No sustituye a un análisis estadístico planificado.</p>")
        rows = []
        for r in comp:
            eff = (f"g = {num(r.get('g_hedges'), 3)}" if r.get("g_hedges") is not None else
                   f"η² = {num(r.get('eta2'), 3)}" if r.get("eta2") is not None else
                   f"dz = {num(r.get('dz_cohen'), 3)}" if r.get("dz_cohen") is not None else "—")
            rows.append([r["tipo"], html.escape(r["senal"]), html.escape(str(r["condicion"])), mname(r["medida"]),
                         html.escape(r["grupos"]), html.escape(r.get("prueba", "—")), num(r.get("p"), 3),
                         num(r.get("p_holm"), 3), eff, html.escape(r.get("nota", ""))])
        h += table(["Tipo", "Señal", "Condición", "Medida", "Grupos", "Prueba", "p", "p Holm", "Efecto", "Nota"], rows)
    fits = (summary.get("series") or {}).get("ajuste_entrada_salida") or []
    if fits:
        by = {}
        for r in fits:
            by.setdefault((r["archivo"], r["senal"], r.get("periodo", "")), {})[r["parametro"]] = r
        h.append("<h2>Curvas entrada-salida</h2><p class='nota'>Ajuste de Boltzmann solo si R² ≥ 0,9 e I50 dentro de "
                 "las intensidades probadas; si no, «—» y el motivo en la hoja «ajuste_entrada_salida».</p>")
        rows = []
        for (arch, sen, per), d in by.items():
            g = lambda k: (d.get(k) or {}).get("valor")  # noqa: E731
            u = (d.get("I50") or {}).get("unidad", "")
            rows.append([html.escape(arch), html.escape(sen), html.escape(per), f"{num(g('I50'))} {html.escape(u)}",
                         num(g("k"), 3), num(g("arriba")), num(g("R2"), 3), f"{num(g('umbral'))} {html.escape(u)}"
                         if g("umbral") is not None else "—"])
        h += table(["Archivo", "Señal", "Periodo", "I50", "k", "Meseta superior", "R²", "Umbral"], rows)
    av = list(summary.get("avisos_diseno") or []) + list(summary.get("avisos_grupos") or [])
    if av:
        h.append("<h2>Avisos</h2><ul>" + "".join(f"<li>{html.escape(a)}</li>" for a in av) + "</ul>")
    h.append("</body></html>")
    return h


def _write_batch_outputs(summary: dict, out_dir: str):
    import json
    import openpyxl
    from ..buildinfo import version_label
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Procedencia"
    for k, v in (("generado_por", f"Señalidor {version_label()}"), ("fecha", summary["fecha"]),
                 ("analisis", "automático por lotes; valores automáticos y asistidos con su estado en cada proyecto"),
                 ("perfil", summary.get("perfil") or "configuración actual de los paneles"),
                 ("aviso", "Software de investigación. Revise la hoja «revisar» antes de usar los resultados.")):
        ws.append([k, v])
    s = wb.create_sheet("archivos")
    s.append(["archivo", "ok", "registros", "proyecto", "mediciones", "error", "avisos", "especie_estado",
              "especie_modo", "preajustes_ecg"])
    for a in summary["archivos"]:
        sp = a.get("especie") or {}
        s.append([a["archivo"], a["ok"], a.get("registros"), a.get("proyecto"), a.get("mediciones"), a.get("error"),
                  " | ".join(a.get("avisos", [])), sp.get("estado"), sp.get("modo"), ", ".join(sp.get("preajustes", []))])
    if summary["filas"]:
        keys = []
        for r in summary["filas"]:
            for k in r:
                if k not in keys:
                    keys.append(k)
        s = wb.create_sheet("resumen")
        s.append(keys)
        for r in summary["filas"]:
            s.append([r.get(k) if not isinstance(r.get(k), (dict, list)) else json.dumps(r.get(k), ensure_ascii=False)
                      for k in keys])
    for name, rows in (("resumen_por_grupo", summary.get("por_grupo") or []),
                       ("por_animal", summary.get("por_animal") or []),
                       ("periodos_por_grupo", summary.get("periodos_por_grupo") or []),
                       ("comparacion_grupos", summary.get("comparacion_grupos") or [])):
        if rows:
            keys = []
            for r in rows:  # las filas pueden tener columnas distintas (dos grupos o más; con o sin prueba)
                keys += [k for k in r if k not in keys]
            s = wb.create_sheet(name)
            s.append(keys)
            for r in rows:
                s.append([r.get(k) for k in keys])
    for name, rows in (summary.get("series") or {}).items():
        if rows:
            keys = []
            for r in rows:
                keys += [k for k in r if k not in keys]
            s = wb.create_sheet(name[:31])
            s.append(keys)
            for r in rows:
                s.append([r.get(k) for k in keys])
    av = list(summary.get("avisos_diseno") or []) + list(summary.get("avisos_grupos") or [])
    if summary.get("por_grupo"):
        av.append("Resumen por grupo: eventos o latidos → media por registro → media por animal → grupo; n = número de "
                  "animales. Descriptivo, sin valores p.")
    if av:
        s = wb.create_sheet("avisos")
        for a in av:
            s.append([a])
    s = wb.create_sheet("revisar")
    s.append(["archivo", "registro", "tipo", "canal", "t_s"])
    for r in summary["revisar"]:
        s.append([r["archivo"], r["registro"], r["tipo"], r.get("canal"), r.get("t")])
    path = os.path.join(out_dir, "lote_resumen.xlsx")
    wb.save(path)
    summary["resumen_xlsx"] = path
    lines = _batch_html(summary, out_dir)
    with open(os.path.join(out_dir, "lote_informe.html"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    summary["informe_html"] = os.path.join(out_dir, "lote_informe.html")
