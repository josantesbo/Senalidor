"""1.2.0: datos para la página «Estadística» a partir de los resultados del proyecto.

Jerarquía como en analysis/groups.py: filas (latidos, eventos, ciclos) → registro (media) → animal (media de sus
registros) → valores de la tabla. La unidad experimental es el animal; los latidos o eventos excluidos no cuentan y
los registros sin identificador de animal se tratan como un animal cada uno (con aviso)."""
from __future__ import annotations

import numpy as np

SOURCES = {"ecg": ("ecg_por_registro", "ECG"), "evocados": ("evocados_por_senal", "Evocados"),
           "presion": ("presion_por_senal", "Presión")}

FACTORS = (("grupo", "Grupo experimental"), ("tratamiento", "Tratamiento"), ("condicion", "Condición experimental"),
           ("edad_o_tiempo", "Edad o tiempo experimental"), ("sexo", "Sexo"), ("cepa", "Cepa / línea"),
           ("especie", "Especie"))

_SKIP = {"n", "t_R", "latido_id"}


def _entries(P, source):
    store = (P.results.get(SOURCES[source][0]) or {})
    for res in store.values():
        if not isinstance(res, dict):
            continue
        try:
            rec = P.recording(res.get("recording_id"))
        except KeyError:
            continue
        yield rec, res


def signals(P, source) -> list[str]:
    return sorted({res.get("senal", "") for _, res in _entries(P, source)})


def measures(P, source, signal: str | None = None) -> list[tuple[str, str]]:
    """[(clave, unidad)] de las medidas numéricas presentes en las filas."""
    found = {}
    for _, res in _entries(P, source):
        if signal and res.get("senal") != signal:
            continue
        for row in res.get("filas") or []:
            for k, v in row.items():
                if k in _SKIP or not isinstance(v, dict) or "valor" not in v:
                    continue
                if isinstance(v.get("valor"), (int, float)) and not isinstance(v.get("valor"), bool):
                    found.setdefault(k, v.get("unidad", ""))
    return sorted(found.items())


def gather(P, source: str, signal: str | None, measure: str, factor: str = "grupo", factor2: str | None = None,
           level: str = "animal") -> dict:
    """{'columnas': {nivel: [valores]}} (un factor) o {'largo': [(nivel1, nivel2, valor)]} (dos factores), con
    'unidad', 'avisos' y 'detalle' (una fila por animal o registro con su origen)."""
    avisos, per_rec, unit = [], [], ""
    for rec, res in _entries(P, source):
        if signal and res.get("senal") != signal:
            continue
        vals, n_excl = [], 0
        for row in res.get("filas") or []:
            if row.get("excluido"):
                n_excl += 1
                continue
            m = row.get(measure)
            if isinstance(m, dict) and isinstance(m.get("valor"), (int, float)) and np.isfinite(m["valor"]):
                vals.append(float(m["valor"]))
                unit = unit or m.get("unidad", "")
        if not vals:
            continue
        ex = rec.experiment or {}
        f1 = (ex.get(factor) or "").strip() or "(sin dato)"
        f2 = ((ex.get(factor2) or "").strip() or "(sin dato)") if factor2 else ""
        animal = (ex.get("animal_id") or "").strip()
        if not animal:
            animal = f"(sin id) {rec.name}"
            if level == "animal":
                avisos.append(f"«{rec.name}» no tiene identificador de animal: cuenta como un animal aparte.")
        per_rec.append({"registro": rec.name, "animal": animal, "f1": f1, "f2": f2, "media": float(np.mean(vals)),
                        "n_filas": len(vals), "n_excluidas": n_excl})
    if level == "animal":
        units = {}
        for r in per_rec:
            units.setdefault((r["f1"], r["f2"], r["animal"]), []).append(r)
        detail = [{"factor": f1, "factor2": f2, "animal": a, "valor": float(np.mean([x["media"] for x in rs])),
                   "registros": ", ".join(x["registro"] for x in rs), "n_filas": sum(x["n_filas"] for x in rs)}
                  for (f1, f2, a), rs in sorted(units.items())]
        animals_in = {}
        for d in detail:
            animals_in.setdefault(d["animal"], set()).add((d["factor"], d["factor2"]))
        for a, where in animals_in.items():
            if len(where) > 1 and not factor2:
                avisos.append(f"El animal «{a}» aparece en varios niveles ({', '.join(sorted(w[0] for w in where))}): "
                              "si son el mismo sujeto medido varias veces, el diseño es pareado.")
    else:
        detail = [{"factor": r["f1"], "factor2": r["f2"], "animal": r["animal"], "valor": r["media"],
                   "registros": r["registro"], "n_filas": r["n_filas"]} for r in per_rec]
        if len({r["animal"] for r in per_rec}) < len(per_rec):
            avisos.append("Hay varios registros del mismo animal: con «por registro» no son observaciones "
                          "independientes. Para comparar grupos use «media por animal».")
    out = {"unidad": unit, "avisos": sorted(set(avisos)), "detalle": detail, "medida": measure}
    if factor2:
        out["largo"] = [(d["factor"], d["factor2"], d["valor"]) for d in detail]
    else:
        cols = {}
        for d in detail:
            cols.setdefault(d["factor"], []).append(d["valor"])
        repeated = {}
        for d in detail:
            repeated.setdefault(d["animal"], set()).add(d["factor"])
        if level == "animal" and any(len(v) > 1 for v in repeated.values()):
            # 1.2.1: el mismo animal en varios niveles (diseño pareado): una fila por animal, con huecos donde le
            # falta un nivel. Antes cada columna se llenaba por separado y, si faltaba un animal en un nivel, el
            # análisis pareado emparejaba animales distintos sin avisar.
            animals = sorted(repeated)
            val = {(d["factor"], d["animal"]): d["valor"] for d in detail}
            cols = {f: [val.get((f, a)) for a in animals] for f in cols}
            out["filas_animales"] = animals
            missing = [a for a in animals if len(repeated[a]) < len(cols)]
            if missing:
                out["avisos"].append(f"Animales sin todos los niveles: {', '.join(missing)} (celda vacía; el análisis "
                                     "pareado los excluye).")
        out["columnas"] = cols
    return out
