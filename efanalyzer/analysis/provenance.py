"""Procedencia de los marcadores ECG y avisos de asociación (P0-02).

Solo describe: no crea, borra ni mueve marcadores y no cambia ningún valor por latido.

Categorías de un marcador fiducial (de `Marker.origin` y la etiqueta que puso el programa al crearlo):
- automatico: creado por un detector (en ECG, los R).
- ajustado: trasladado desde el promedio y ajustado a la forma local del latido (etiqueta «plantilla: ajustado…»).
- copiado: trasladado desde el promedio sin ajuste (etiqueta «plantilla: copiado»).
- asistido_por_latido: delimitación asistida latido a latido (QRS, P o T asistidos; sin etiqueta).
- corregido: creado por el programa y movido después por el revisor.
- manual: puesto o confirmado por el revisor.
- importado: R copiado de otra derivación.
- plantilla_no_registrada: trasladado desde el promedio con una versión anterior a 0.6.0 (etiqueta «plantilla»),
  que no guardaba si se ajustó o se copió. No se infiere.
- no_registrada: cualquier otra combinación (p. ej. etiqueta cambiada por el usuario).
"""
from __future__ import annotations

import numpy as np

CATEGORIES = ("automatico", "ajustado", "copiado", "asistido_por_latido", "corregido", "manual", "importado",
              "plantilla_no_registrada", "no_registrada")
INDIVIDUAL = {"automatico", "ajustado", "asistido_por_latido", "corregido", "manual", "importado"}
UNKNOWN = {"plantilla_no_registrada", "no_registrada"}
MIN_N = 10  # menos latidos individuales: DE y MAD «no estimable»
FIDUCIALS = ("P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
VARIABLES = {  # variable: [(marcador, desplazamiento de latido)]
    "RR": [("R", -1), ("R", 0)],
    "PR_PQ": [("P_inicio", 0), ("QRS_inicio", 0)],
    "QRS": [("QRS_inicio", 0), ("QRS_fin", 0)],
    "QT": [("QRS_inicio", 0), ("T_fin", 0)],
    "Tp_Te": [("T_pico", 0), ("T_fin", 0)],
    "TQ": [("T_fin", 0), ("QRS_inicio", 1)],
    "QTc": [("QRS_inicio", 0), ("T_fin", 0)],  # QT corregido: mismos extremos que QT (el R es automático)
}
# P0-04: procedencia de cada valor, en categorías exclusivas (orden de prioridad) y de cada componente
VALUE_CLASSES = ("localizado_en_el_latido", "trasladado_ajustado", "con_correccion_manual", "con_copiado",
                 "procedencia_desconocida")
COMPONENT_CLASS = {"automatico": "localizado_en_el_latido", "asistido_por_latido": "localizado_en_el_latido",
                   "importado": "localizado_en_el_latido", "ajustado": "trasladado_ajustado",
                   "corregido": "corregido_manual", "manual": "corregido_manual", "copiado": "copiado",
                   "plantilla_no_registrada": "desconocida", "no_registrada": "desconocida"}
COMPONENT_CLASSES = ("localizado_en_el_latido", "trasladado_ajustado", "corregido_manual", "copiado", "desconocida")
OVERLAP_TEXT = "Posible solapamiento entre un R detectado y la onda T anterior. Revisar la señal"
SUBSET_NOTE = ("DE y MAD calculadas solo con los latidos incluidos cuyos marcadores necesarios se situaron latido a "
               "latido (ajustados, asistidos por latido, corregidos o manuales). Describen ese subconjunto "
               "seleccionado; no son una estimación de la variabilidad fisiológica. MAD = mediana de |x − mediana| "
               "(sin factor de escala).")


def marker_category(origin: str, label: str) -> str:
    label = (label or "").strip()
    if origin in ("corregido", "manual", "automatico", "importado"):
        return origin
    if origin == "asistido":
        if label.startswith("plantilla: copiado"):
            return "copiado"
        if label.startswith("plantilla: ajustado"):
            return "ajustado"
        if label == "plantilla":
            return "plantilla_no_registrada"
        if label == "":
            return "asistido_por_latido"
    return "no_registrada"


def overlap_warnings(excluded: list[dict], r_times) -> list[dict]:
    """Aviso por cada fin de T excluido por M02 que queda detrás de un R posterior a su latido.
    excluded: [{id, tipo, t_s, latido_propietario, latido_por_tiempo}] (latidos desde 1)."""
    out = []
    for e in excluded:
        own, at = e["latido_propietario"], e["latido_por_tiempo"]
        if e["tipo"] != "T_fin" or at <= own or own < 1 or own >= len(r_times):
            continue
        t_r = float(r_times[own])  # primer R posterior al del latido propietario
        out.append({"tipo": "posible solapamiento R–T", "latido_propietario": own, "latido_R_interpuesto": own + 1,
                    "t_R_interpuesto_s": t_r, "marcador_id": e["id"], "t_fin_T_s": float(e["t_s"]),
                    "R_entre_latido_y_fin_de_T": at - own,
                    "texto": (f"{OVERLAP_TEXT} (el fin de T del latido {own}, a {e['t_s']:.4f} s, queda detrás del R "
                              f"del latido {own + 1}, a {t_r:.4f} s).")})
    return out


def value_class(used: list[str]) -> str:
    """Clase de un valor según las categorías de sus marcadores: copiado > desconocida > corrección manual >
    trasladado y ajustado > localizado en el latido."""
    if any(u == "copiado" for u in used):
        return "con_copiado"
    if any(u in UNKNOWN for u in used):
        return "procedencia_desconocida"
    if any(u in ("corregido", "manual") for u in used):
        return "con_correccion_manual"
    if any(u == "ajustado" for u in used):
        return "trasladado_ajustado"
    return "localizado_en_el_latido"


def variability_warning(var: str, disp: int, part: dict, comp: dict) -> str:
    """Advertencia metodológica específica de la variable, proporcional (sin umbral). Vacía si ningún valor usa
    marcadores copiados ni de procedencia desconocida. No declara inválidos los valores."""
    out = []
    cop, unk = part.get("con_copiado", 0), part.get("procedencia_desconocida", 0)
    if disp and cop:
        kinds = [k for k, c in comp.items() if c.get("copiado")]
        det = ", ".join(f"{k} en {100.0 * comp[k]['copiado'] / disp:.0f} %" for k in kinds)
        out.append(f"{var}: {100.0 * cop / disp:.0f} % de los valores ({cop}/{disp}) usan una posición copiada del "
                   f"promedio ({det}). El valor de cada latido y la mediana pueden ser adecuados si el promedio lo es; "
                   f"la variación entre latidos de {var} (DE, MAD, curso temporal, diferencias entre periodos) está "
                   "limitada por el método y no debe interpretarse como variabilidad fisiológica individual.")
    if disp and unk:
        out.append(f"{var}: en {100.0 * unk / disp:.0f} % de los valores ({unk}/{disp}) la procedencia del marcador no "
                   "está registrada (versión anterior a 0.6.0 o etiqueta cambiada): no se sabe si se situó latido a "
                   "latido.")
    return " ".join(out)


def _stats(vals):
    v = np.asarray(vals, dtype=float)
    if v.size < MIN_N:
        return None, None
    return float(np.std(v, ddof=1)), float(np.median(np.abs(v - np.median(v))))


def provenance(rows: list[dict], cats: list[dict], r_cats: list[str], excluded: list[dict] | None = None) -> dict:
    """Tablas de procedencia. rows: filas ECG; cats[k] = {marcador: categoría} asignados al latido k;
    r_cats[k] = categoría del R k; excluded: marcadores excluidos por M02."""
    n = len(rows)
    excl = {}
    for e in excluded or []:
        excl[(e["tipo"], e["latido_propietario"] - 1)] = True
    marcadores = []
    for kind in FIDUCIALS:
        c = {k: 0 for k in CATEGORIES}
        ex = aus = 0
        for b in range(n):
            cat = cats[b].get(kind) if b < len(cats) else None
            if cat is not None:
                c[cat] += 1
            elif (kind, b) in excl:
                ex += 1
            else:
                aus += 1
        marcadores.append({"marcador": kind, **c, "excluido": ex, "ausente": aus, "n_latidos": n})
    variables = []
    for var, need in VARIABLES.items():
        disp = ind = cop = unk = corr = 0
        all_vals, ind_vals = [], []
        part = {k: 0 for k in VALUE_CLASSES}
        comp = {kind: {c: 0 for c in COMPONENT_CLASSES} for kind, _ in need if kind != "R"}
        for b, row in enumerate(rows):
            v = (row.get(var) or {}).get("valor")
            if v is None:
                continue
            disp += 1
            used = []
            for kind, off in need:
                j = b + off
                if kind == "R":
                    used.append(r_cats[j] if 0 <= j < len(r_cats) else "no_registrada")
                else:
                    used.append(cats[j].get(kind, "no_registrada") if 0 <= j < len(cats) else "no_registrada")
            included = row.get("excluido") is None
            part[value_class(used)] += 1
            for (kind, _), u in zip(need, used):
                if kind != "R":
                    comp[kind][COMPONENT_CLASS.get(u, "desconocida")] += 1
            if any(u == "copiado" for u in used):
                cop += 1
            elif any(u in UNKNOWN for u in used):
                unk += 1
            else:
                ind += 1
                if included:
                    ind_vals.append(float(v))
            if any(u in ("corregido", "manual") for u in used):
                corr += 1
            if included:
                all_vals.append(float(v))
        de_all = float(np.std(all_vals, ddof=1)) if len(all_vals) > 1 else None
        de_ind, mad_ind = _stats(ind_vals)
        pct = (lambda x: 100.0 * x / disp) if disp else (lambda x: None)
        nota = SUBSET_NOTE
        if len(ind_vals) < MIN_N:
            nota = (f"DE y MAD del subconjunto: no estimable (n = {len(ind_vals)} < {MIN_N} latidos incluidos con "
                    "marcadores situados latido a latido). ") + nota
        adv = variability_warning(var, disp, part, comp)
        variables.append({
            "variable": var, "n_latidos": n, "n_disponibles": disp, "n_ausentes": n - disp,
            "n_individuales": ind, "n_con_copiado": cop, "n_procedencia_no_registrada": unk,
            "n_con_corregido_o_manual": corr,
            "pct_individuales": pct(ind), "pct_con_copiado": pct(cop), "pct_con_corregido_o_manual": pct(corr),
            "de_disponibles_incluidos_ms": de_all, "n_individuales_incluidos": len(ind_vals),
            "de_individuales_ms": de_ind, "mad_individuales_ms": mad_ind, "nota": nota,
            "procedencia_valor": part, "componentes": comp, "advertencia_variabilidad": adv})
    return {"marcadores": marcadores, "variables": variables,
            "definiciones": {"porcentajes": "sobre los valores disponibles de cada variable",
                             "individuales": "todos los marcadores necesarios situados latido a latido",
                             "con_copiado": "al menos un marcador necesario copiado del promedio",
                             "procedencia_no_registrada": "algún marcador sin procedencia registrada y ninguno copiado",
                             "estadisticos": SUBSET_NOTE, "n_minimo": MIN_N}}
