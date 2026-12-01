"""Resumen por grupo que respeta las medidas repetidas.

Jerarquía: eventos → registro (media de eventos) → animal (media de sus registros) → grupo.
La unidad experimental es el animal: n del grupo = número de animales, no de eventos ni de
registros. Los registros sin «animal_id» se tratan como un animal distinto cada uno y se avisa.
Los valores no disponibles se excluyen y se cuentan.
"""
from __future__ import annotations

import numpy as np


def _mean(v):
    v = [x for x in v if x is not None and np.isfinite(x)]
    return float(np.mean(v)) if v else None


def compare_segments(rows: list[dict], seg_a: tuple, seg_b: tuple, measure_keys, time_key="t_evento_s") -> list[dict]:
    """Compara medidas de eventos de un registro entre dos segmentos de tiempo [inicio, fin] (s).

    Devuelve por medida: media, DE y n de cada segmento y la diferencia B − A (y relativa). No calcula
    valores p: los eventos de un mismo animal no son observaciones independientes; para inferencia hay que
    comparar entre animales (ver summarize_by_group).
    """
    out = []
    for key in measure_keys:
        vals = {"A": [], "B": []}
        unit = ""
        for r in rows:
            t = (r.get(time_key) or {}).get("valor")
            m = r.get(key)
            if t is None or not isinstance(m, dict) or m.get("valor") is None:
                continue
            unit = unit or m.get("unidad", "")
            for name, (a, b) in (("A", seg_a), ("B", seg_b)):
                if min(a, b) <= t <= max(a, b):
                    vals[name].append(m["valor"])
        res = {"medida": key, "unidad": unit}
        for name in ("A", "B"):
            v = vals[name]
            res[f"media_{name}"] = float(np.mean(v)) if v else None
            res[f"de_{name}"] = float(np.std(v, ddof=1)) if len(v) > 1 else None
            res[f"n_eventos_{name}"] = len(v)
        if res["media_A"] is not None and res["media_B"] is not None:
            res["diferencia_B_menos_A"] = res["media_B"] - res["media_A"]
            res["cambio_relativo_pct"] = (res["diferencia_B_menos_A"] / abs(res["media_A"]) * 100
                                          if res["media_A"] else None)
        else:
            res["diferencia_B_menos_A"] = None
            res["cambio_relativo_pct"] = None
        out.append(res)
    return out


def summarize_by_group(per_recording: list[dict], measure_key: str) -> dict:
    """per_recording: [{'registro', 'animal_id', 'grupo', 'filas': [{medida: {...}}]}].

    Devuelve {'por_registro': [...], 'por_animal': [...], 'por_grupo': [...], 'avisos': [...]}.
    """
    warnings = []
    rec_rows = []
    unit = ""
    for r in per_recording:
        vals, n_na = [], 0
        for f in r["filas"]:
            m = f.get(measure_key)
            if isinstance(m, dict):
                unit = unit or m.get("unidad", "")
                if m.get("valor") is None:
                    n_na += 1
                else:
                    vals.append(m["valor"])
        animal = (r.get("animal_id") or "").strip()
        if not animal:
            animal = f"(sin id) {r['registro']}"
            warnings.append(f"El registro «{r['registro']}» no tiene identificador de animal: se cuenta como un "
                            "animal independiente.")
        rec_rows.append({"registro": r["registro"], "animal_id": animal, "grupo": (r.get("grupo") or "").strip()
                         or "(sin grupo)", "media_eventos": _mean(vals), "n_eventos": len(vals),
                         "n_no_disponibles": n_na})
    animals = {}
    for rr in rec_rows:
        animals.setdefault((rr["grupo"], rr["animal_id"]), []).append(rr)
    an_rows = []
    for (g, a), rows in sorted(animals.items()):
        groups_of_animal = {x["grupo"] for x in rec_rows if x["animal_id"] == a}
        if len(groups_of_animal) > 1:
            warnings.append(f"El animal «{a}» aparece en varios grupos: {sorted(groups_of_animal)}.")
        an_rows.append({"grupo": g, "animal_id": a, "media": _mean([x["media_eventos"] for x in rows]),
                        "n_registros": len(rows)})
    groups = {}
    for ar in an_rows:
        groups.setdefault(ar["grupo"], []).append(ar["media"])
    gr_rows = []
    for g, vals in sorted(groups.items()):
        v = [x for x in vals if x is not None]
        gr_rows.append({"grupo": g, "media": float(np.mean(v)) if v else None,
                        "de": float(np.std(v, ddof=1)) if len(v) > 1 else None,
                        "eem": float(np.std(v, ddof=1) / np.sqrt(len(v))) if len(v) > 1 else None,
                        "n_animales": len(v), "unidad": unit})
    return {"medida": measure_key, "unidad": unit, "por_registro": rec_rows, "por_animal": an_rows,
            "por_grupo": gr_rows, "avisos": sorted(set(warnings))}


MIN_N_TEST = 3


def compare_groups(animal_rows: list[dict]) -> dict | None:
    """Comparación entre grupos con el animal como unidad (una media por animal; ver summarize_by_group).

    Dos grupos: t de Welch (no supone varianzas iguales), U de Mann-Whitney y g de Hedges (B − A en DE combinadas;
    A y B en orden alfabético). Más de dos: ANOVA de una vía, Kruskal-Wallis y η². Sin prueba si algún grupo tiene
    menos de MIN_N_TEST animales o si no hay variación. Los registros sin grupo no participan. Es exploratorio: el
    programa compara todo lo que mide, así que hay muchas comparaciones (ver holm)."""
    groups = {}
    for r in animal_rows:
        g = (r.get("grupo") or "").strip()
        if r.get("media") is None or not np.isfinite(r["media"]) or not g or g == "(sin grupo)":
            continue
        groups.setdefault(g, []).append(float(r["media"]))
    names = sorted(groups)
    if len(names) < 2:
        return None
    out = {"grupos": names, "n_animales": {g: len(groups[g]) for g in names},
           "medias": {g: float(np.mean(groups[g])) for g in names}}
    small = [g for g in names if len(groups[g]) < MIN_N_TEST]
    if small:
        out["nota"] = f"sin prueba: menos de {MIN_N_TEST} animales en {', '.join(small)}"
        return out
    vals = [np.asarray(groups[g]) for g in names]
    if all(np.ptp(v) == 0 for v in vals):
        out["nota"] = "sin prueba: no hay variación dentro de los grupos"
        return out
    import warnings
    from scipy import stats
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if len(names) == 2:
            a, b = vals
            t = stats.ttest_ind(b, a, equal_var=False)
            u = stats.mannwhitneyu(b, a, alternative="two-sided")
            na, nb = a.size, b.size
            sp = np.sqrt(((na - 1) * np.var(a, ddof=1) + (nb - 1) * np.var(b, ddof=1)) / (na + nb - 2))
            g = (np.mean(b) - np.mean(a)) / sp * (1.0 - 3.0 / (4.0 * (na + nb) - 9.0)) if sp > 0 else None
            out.update(prueba="t de Welch", estadistico=float(t.statistic), p=float(t.pvalue),
                       p_mann_whitney=float(u.pvalue), g_hedges=None if g is None else float(g),
                       diferencia=float(np.mean(b) - np.mean(a)), comparacion=f"{names[1]} − {names[0]}")
        else:
            f = stats.f_oneway(*vals)
            k = stats.kruskal(*vals)
            allv = np.concatenate(vals)
            ss_b = sum(v.size * (np.mean(v) - np.mean(allv)) ** 2 for v in vals)
            ss_t = float(np.sum((allv - np.mean(allv)) ** 2))
            out.update(prueba="ANOVA de una vía", estadistico=float(f.statistic), p=float(f.pvalue),
                       p_kruskal_wallis=float(k.pvalue), eta2=float(ss_b / ss_t) if ss_t > 0 else None)
    if not np.isfinite(out["p"]):
        out["p"] = None
        out["nota"] = "la prueba no dio un valor p definido"
    return out


def holm(pvalues) -> list:
    """Valores p ajustados por Holm-Bonferroni (None se conserva)."""
    idx = [i for i, p in enumerate(pvalues) if p is not None]
    m = len(idx)
    order = sorted(idx, key=lambda i: pvalues[i])
    adj = [None] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adj[i] = running
    return adj


def compare_to_reference(animal_rows: list[dict], reference: float = 100.0) -> list[dict]:
    """Dentro de cada grupo: ¿el valor por animal (p. ej. % del periodo basal) difiere de la referencia?

    t de Student para una muestra frente a `reference` y rangos con signo de Wilcoxon; cada animal es su propio
    control. Sin prueba con menos de MIN_N_TEST animales o sin variación."""
    groups = {}
    for r in animal_rows:
        g = (r.get("grupo") or "").strip() or "(sin grupo)"
        if r.get("media") is not None and np.isfinite(r["media"]):
            groups.setdefault(g, []).append(float(r["media"]))
    out = []
    import warnings
    from scipy import stats
    for g, v in sorted(groups.items()):
        v = np.asarray(v)
        row = {"grupos": [g], "n_animales": {g: int(v.size)}, "medias": {g: float(np.mean(v))},
               "referencia": reference}
        if v.size < MIN_N_TEST:
            row["nota"] = f"sin prueba: menos de {MIN_N_TEST} animales"
        elif np.ptp(v) == 0:
            row["nota"] = "sin prueba: no hay variación entre animales"
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                t = stats.ttest_1samp(v, reference)
                try:
                    w = stats.wilcoxon(v - reference).pvalue
                except ValueError:
                    w = None
            row.update(prueba=f"t de una muestra frente a {reference:g}", estadistico=float(t.statistic),
                       p=float(t.pvalue) if np.isfinite(t.pvalue) else None,
                       p_wilcoxon=None if w is None else float(w), diferencia=float(np.mean(v) - reference),
                       dz_cohen=float((np.mean(v) - reference) / np.std(v, ddof=1)))
        out.append(row)
    return out
