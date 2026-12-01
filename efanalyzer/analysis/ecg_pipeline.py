"""E110 (1.1): cálculo de RR, FC, intervalos, QTc, calidad y HRV de un canal, sin interfaz.

Es el cuerpo de `ECGPanel.compute` (1.0.1) movido aquí sin cambiar ninguna fórmula: la interfaz reúne las entradas
(señal, marcadores, parámetros, exclusiones y revisiones) y guarda el resultado. Así el mismo cálculo sirve a la
ventana, a los lotes y a otras plataformas. Control: regresión celda a celda frente a 1.0.0 y P02-R1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from . import ecg as G
from ..core.model import now_iso


@dataclass
class ECGInputs:
    rec: Any                      # Recording (fs, t0, duration, id, index_of_time)
    y: Any                        # señal del canal (original o derivada)
    key: str                      # «orig:…» o «der:…»
    sig_label: str
    ch_id: str                    # canal original de los marcadores
    cfg: G.ECGConfig
    qtc_formula: str
    r_markers: list               # marcadores R del canal, ordenados por tiempo
    markers: list                 # marcadores del registro (se usan los fiduciales de este canal)
    nnx_thresholds: Any = None    # tupla de umbrales NNx o None (los de la especie)
    exclusions: list = field(default_factory=list)
    review: list = field(default_factory=list)
    species: Any = None
    species_source: str = ""
    species_warning: Any = None
    quality_enabled: bool = True
    marker_signature: str = ""
    assess: Callable | None = None  # evaluación de calidad (por defecto ecg_quality.assess); permite reutilizarla


def _quality(inp, yy, r_times, rows):
    """S100 (S7–S9): calidad del ECG por ventana, confianza de cada latido y, si está activado, el control de
    resultados V-SQA. No cambia R ni ninguna fórmula."""
    from . import ecg_quality as EQ
    from . import quality_gate as QG
    rec, cfg = inp.rec, inp.cfg
    try:
        r_idx = np.clip(np.round((np.asarray(r_times) - rec.t0) * rec.fs).astype(np.int64), 0, max(yy.size - 1, 0))
        rep = (inp.assess or (lambda x, fs, t0, sp, idx: EQ.assess(x, fs, t0, sp, idx)))(yy, rec.fs, rec.t0,
                                                                                           cfg.preset, r_idx)
    except Exception as e:  # noqa: BLE001 — la calidad nunca impide ver los resultados
        from ..core.errors import friendly
        friendly(e, "calidad del ECG")
        return None, None
    QG.annotate_rows(rows, rep, rec.fs)
    gate = QG.apply_gate(rows, rep, rec.fs) if inp.quality_enabled else None
    stored = {k: v for k, v in rep.items() if k != "latidos"}
    return stored, gate


def _hrv(inp, y, r_times, rows, species):
    """U01: HRV temporal con NN reales. No cambia RR, FC ni RMSSD de la tabla."""
    from . import hrv as HRV
    rec = inp.rec
    pol = HRV.HRVPolicy(thresholds_ms=inp.nnx_thresholds)
    excl = [i for i, r in enumerate(rows) if r.get("excluido")]
    return HRV.analyze(r_times, fs=rec.fs, species=species, excluded_beats=excl,
                       gaps=HRV.nan_gaps(y, rec.fs, rec.t0), policy=pol, t_start=rec.t0, t_end=rec.t0 + rec.duration)


def compute_ecg(inp: ECGInputs) -> tuple[dict, list]:
    """(resultado, fiduciales con posiciones en dos grupos). Requiere al menos 2 R."""
    rec, y, key, sig_label, ch_id = inp.rec, inp.y, inp.key, inp.sig_label, inp.ch_id
    cfg, qtc_formula, rms, species_warning = inp.cfg, inp.qtc_formula, inp.r_markers, inp.species_warning
    if len(rms) < 2:
        raise ValueError("Se necesitan al menos 2 picos R.")
    rr = G.rr_analysis([m.time for m in rms], cfg)
    r_times = np.array([m.time for m in rms])
    beats = [dict() for _ in rms]
    corrected = [set() for _ in rms]  # tipos de marcador corregidos o puestos a mano en cada latido (N05)
    copied = [set() for _ in rms]  # marcadores con la posición copiada de la plantilla, sin ajuste al latido (N06)
    from . import overlay as O
    r_index = {r.id: j for j, r in enumerate(rms)}
    # M02: un marcador creado para un R que sigue presente y que, por su tiempo, cae en otro latido (hay un R
    # entre él y su latido) no se usa en ninguno; los intervalos que lo necesitan lo explican
    fuera = {}  # (tipo, latido) -> nota
    n_fuera = 0
    from . import provenance as PV
    excluidos = []  # P0-02: marcadores excluidos por M02, para el aviso, la lista de marcadores y la exportación
    cats = [dict() for _ in rms]  # P0-02: procedencia del marcador asignado a cada latido (solo descriptiva)
    for m in inp.markers:
        if m.channel_id != ch_id or m.kind not in ("P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin"):
            continue
        k = O.beat_index_by_time(m.kind, m.time, r_times)  # primer R posterior / último R anterior
        conf = O.owner_conflict(m.kind, m.time, m.group, r_times, r_index)
        if conf is not None:
            own, at = conf
            n_fuera += 1
            lado = "detrás del R siguiente" if at > own else "antes del R anterior"
            txt = (f"{m.kind} del latido {own + 1} queda {lado} (latido {at + 1}): posible R falso o latido "
                   "prematuro; no se usa en ningún latido, revise")
            for j in (own, at):
                fuera[(m.kind, j)] = txt
            excluidos.append({"id": m.id, "tipo": m.kind, "t_s": float(m.time), "origen": m.origin,
                              "latido_propietario": own + 1, "latido_por_tiempo": at + 1, "nota": txt})
            continue
        if 0 <= k < len(beats):
            origin = {"automatico": "automatico", "asistido": "asistido"}.get(m.origin, "manual")
            prev = beats[k].get(m.kind)
            # 1.2.0: el marcador puesto o corregido a mano manda sobre el asistido o automático del mismo latido.
            # Antes ganaba el más cercano al R y la corrección de Isac (QRS_fin más tardío) no cambiaba nada.
            rank_new, rank_prev = origin == "manual", prev is not None and prev[1] == "manual"
            # 1.2.1: entre dos manuales del mismo tipo en el latido manda el último añadido (va después en la lista).
            # Antes ganaba el más cercano al R y un QRS_fin nuevo más tardío no cambiaba nada si ya había otro corregido.
            if (prev is None or rank_new > rank_prev
                    or (rank_new == rank_prev and (rank_new or abs(prev[0] - r_times[k]) > abs(m.time - r_times[k])))):
                beats[k][m.kind] = (m.time, origin)
                cats[k][m.kind] = PV.marker_category(m.origin, m.label)
                if origin == "manual":
                    corrected[k].add(m.kind)
                else:
                    corrected[k].discard(m.kind)
                if origin == "asistido" and (m.label or "").startswith("plantilla: copiado"):
                    copied[k].add(m.kind)
                else:
                    copied[k].discard(m.kind)
    iv = G.intervals_from_fiducials(beats)
    rows = []
    for bi, (b, i, m, corr) in enumerate(zip(rr["latidos"], iv, rms, corrected)):
        row = {"n": {"valor": float(b["n"]), "unidad": "", "estado": "automatica", "nota": ""},
               "t_R": b["t_R_s"], "RR": b["RR"], "FC": b["FC"]}
        # el estado del latido es «corregido» si tiene algún marcador corregido, aunque sus intervalos sigan
        # pendientes porque usan otro marcador asistido sin confirmar
        row["marcadores_corregidos"] = ", ".join(sorted(corr))
        row["marcadores_copiados"] = ", ".join(sorted(copied[bi]))
        row["latido_id"] = m.id  # E110: identificador estable del latido (el de su marcador R), no su posición
        for k_iv, (a_k, b_k, nxt) in G.INTERVALS.items():
            used = {(a_k, bi), (b_k, bi + 1 if nxt else bi)}
            motivo = O.explain_unavailable([(a_k, bi), (b_k, bi + 1 if nxt else bi)], bi, beats, fuera)
            if motivo and isinstance(i.get(k_iv), dict) and i[k_iv].get("valor") is None:
                i[k_iv] = G.unavailable("ms", motivo)
            cp = sorted(kind for kind, j in used if 0 <= j < len(copied) and kind in copied[j])
            if cp and isinstance(i.get(k_iv), dict) and i[k_iv].get("valor") is not None:
                i[k_iv] = dict(i[k_iv], nota=(i[k_iv].get("nota", "") + "; " if i[k_iv].get("nota") else "")
                               + "posición copiada de la plantilla, sin ajuste a este latido: " + ", ".join(cp)
                               + " (valor posible; variación entre latidos limitada por el método)")
        if m.origin == "importado":  # R de otra derivación: detección automática hecha en esa derivación
            row["t_R"] = dict(row["t_R"], nota=f"R {m.label}".strip())
        elif m.origin != "automatico":
            row["t_R"] = dict(row["t_R"], estado="corregida_manual", nota=f"R {m.origin}")
        for k in ("QRS", "PR_PQ", "segmento_PR_PQ", "QT", "Tp_Te", "TQ"):
            row[k] = i[k]
        formula = qtc_formula
        if formula != "ninguna":
            desc, ref, warn = G.QTC_FORMULAS[formula]
            qt, rrm = row["QT"], row["RR"]
            v = G.qtc(qt["valor"], rrm["valor"], formula)
            if v is None:
                row["QTc"] = {"valor": None, "unidad": "ms", "estado": "no_disponible",
                              "nota": f"{formula}: falta QT o RR del latido"}
            else:
                st = "pendiente_revision" if "pendiente_revision" in (qt["estado"], rrm["estado"]) else qt["estado"]
                extra = G.qtc_warnings(formula, cfg.preset, rrm["valor"], rrm["estado"] == "pendiente_revision")
                row["QTc"] = {"valor": float(v), "unidad": "ms", "estado": st,
                              "nota": f"{formula}: {desc}. {ref}. {warn}"
                                      + ("".join(f" Aviso: {w}." for w in extra))}
                if "posición copiada de la plantilla" in (qt.get("nota") or ""):  # P0-04
                    row["QTc"]["nota"] += (" QT con posición copiada de la plantilla: variación entre latidos "
                                           "limitada por el método.")
        rows.append(row)
    summ = dict(rr["resumen"])
    from . import exclusions as X
    excl = inp.exclusions
    included = X.mark(rows, excl, "t_R")
    yy = np.asarray(y)
    # S100 (S7–S9): calidad y control de resultados antes de los resúmenes (un latido retenido por calidad queda
    # excluido de medias, RMSSD y HRV con su motivo, igual que una exclusión del usuario)
    quality, gate = _quality(inp, yy, r_times, rows)
    if gate is not None and gate["n_latidos_excluidos_por_calidad"] + gate["n_valores_retenidos"]:
        included = [r for r in rows if not r.get("excluido")]

    def finite_between(ta, tb):
        a, b = rec.index_of_time(ta), rec.index_of_time(tb) + 1
        return bool(np.isfinite(yy[max(a, 0):max(b, a + 1)]).all())
    G.tq_checks(rows, beats, finite_between)
    from . import review as RV
    rv = RV.annotate(rows, inp.review, "t_R")
    if len(included) < len(rows) or (gate is not None and gate["n_valores_retenidos"]):
        # resumen de RR y FC solo con los latidos incluidos; RMSSD solo con pares consecutivos incluidos
        # (S100: también cuando el control de calidad retuvo algún RR)
        rrv = [r["RR"]["valor"] for r in included if r["RR"]["valor"] is not None]
        inc = [r.get("excluido") is None and r["RR"]["valor"] is not None for r in rows]
        pairs = [(rows[i - 1]["RR"]["valor"], rows[i]["RR"]["valor"]) for i in range(1, len(rows))
                 if inc[i] and inc[i - 1]]
        if rrv:
            summ.update(rr_media_ms=float(np.mean(rrv)), rr_mediana_ms=float(np.median(rrv)),
                        rr_de_ms=float(np.std(rrv, ddof=1)) if len(rrv) > 1 else float("nan"),
                        rr_min_ms=float(np.min(rrv)), rr_max_ms=float(np.max(rrv)),
                        fc_media_lpm=float(60000.0 / np.mean(rrv)), n_rr=len(rrv),
                        rmssd_ms=float(np.sqrt(np.mean([(b - a) ** 2 for a, b in pairs]))) if pairs else float("nan"))
    summ["n_excluidos"] = len(rows) - len(included)
    summ["QTc_formula"] = qtc_formula
    for k in ("QRS", "PR_PQ", "segmento_PR_PQ", "QT", "Tp_Te", "TQ") + (("QTc",) if qtc_formula != "ninguna" else ()):
        vals = (G.tq_summary_values(rows) if k == "TQ" else
                [r[k]["valor"] for r in included if r[k]["valor"] is not None])
        summ[f"{k}_media_ms"] = float(np.mean(vals)) if vals else None
        summ[f"{k}_n"] = len(vals)
        if k == "TQ":
            summ["TQ_mediana_ms"] = float(np.median(vals)) if vals else None
            summ["TQ_de_ms"] = float(np.std(vals, ddof=1)) if len(vals) > 1 else None
    cons = [c for c in G.tq_consistency(beats, r_times) if c["TQ_directo_ms"] is not None]
    if cons:
        summ["TQ_RR_menos_QT_media_ms"] = float(np.mean([c["RR_menos_QT_ms"] for c in cons]))
        summ["TQ_dif_QR_max_abs_ms"] = float(np.max([abs(c["dif_QR_ms"]) for c in cons]))
    summ["TQ_metodo"] = G.TQ_METHOD
    summ["latidos_con_marcadores_copiados"] = int(sum(bool(c) for c in copied))
    summ["marcadores_fuera_de_su_latido"] = n_fuera
    # P0-02: aviso de posible solapamiento R–T (solo informativo: no cambia marcadores, valores ni estados)
    avisos = PV.overlap_warnings(excluidos, r_times)
    for a in avisos:
        row = rows[a["latido_R_interpuesto"] - 1]
        prev_note = row["t_R"].get("nota") or ""
        row["t_R"] = dict(row["t_R"], nota=(prev_note + "; " if prev_note else "") + a["texto"])
    summ["avisos_solapamiento_R_T"] = len(avisos)
    prov = PV.provenance(rows, cats, [PV.marker_category(m.origin, m.label) for m in rms], excluidos)
    summ["advertencia_variabilidad"] = " ".join(p["advertencia_variabilidad"] for p in prov["variables"]
                                                if p["advertencia_variabilidad"])  # P0-04
    adj = G.adjusted_parameters(cfg)
    summ["parametros_ajustados"] = ("; ".join(f"{k}: base {a:g} → usado {b:g}" for k, (a, b) in adj.items())
                                    or "ninguno (valores base de la especie)")
    # coherencia de cada fiducial entre latidos (posición relativa a su R)
    coh = {}
    for kind in G.FIDUCIAL_KINDS:
        offs = [(b[kind][0] - rt) * 1000.0 if kind in b else None for b, rt in zip(beats, r_times)]
        d = G.fiducial_dispersion(offs)
        if d["n"]:
            coh[kind] = d
    res = {"recording_id": rec.id, "senal": sig_label, "senal_clave": key, "config": cfg.to_dict(),
           "fecha": now_iso(), "filas": rows, "resumen": summ, "coherencia": coh, "revision": rv,
           "marcadores_excluidos": excluidos, "avisos_asociacion": avisos, "procedencia": prov,
           "canal_id": ch_id, "firma_marcadores": inp.marker_signature}
    if species_warning:
        res["advertencias"] = [species_warning]
    if quality is not None:
        res["calidad_ecg"] = quality
        if quality["calidad"] in ("Deficiente", "No evaluable"):
            res["advertencias"] = list(res.get("advertencias") or []) + [quality["texto"]]
    if gate is not None:
        res["control_calidad_ecg"] = gate
    # L01: especie y preajuste visibles en el resultado (R02: un ECG humano medido con el preajuste de rata dejó
    # PR, QT, Tp–Te y TQ sin valor y nada en la tabla lo decía). Solo informa: no cambia ningún cálculo.
    from . import availability as AV
    sp, sp_src = inp.species, inp.species_source
    res["especie"] = AV.species_record(sp, sp_src, cfg.preset)
    res["disponibilidad"] = AV.availability(rows)
    res["hrv"] = _hrv(inp, yy, r_times, rows, sp)
    # P01 (D3): latidos incoherentes entre sí (posible ruido): aviso en el resultado y en la HRV; no cambia valores
    r_idx = np.clip(np.round((r_times - rec.t0) * rec.fs).astype(np.int64), 0, max(yy.size - 1, 0))
    res["coherencia_latidos"] = G.beat_coherence(yy, rec.fs, r_idx)
    cw = G.coherence_warning(res["coherencia_latidos"])
    if cw:
        res["advertencias"] = list(res.get("advertencias") or []) + [cw]
        res["hrv"]["advertencias"] = list(res["hrv"].get("advertencias") or []) + [cw]
    bim = [k for k, d in coh.items() if d["bimodal"]]
    return res, bim
