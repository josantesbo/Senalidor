"""Compara dos evaluaciones de la QT Database (JSON de validar_qtdb.py) latido a latido (N05).

Uso: python -I tools/comparar_qtdb.py antes.json despues.json [--md salida.md] [--titulo "…"]

Por punto e intervalo, y por derivación: disponibilidad, media ± DE, mediana y p90 del |error|, % de errores
groseros (|error| > 50 ms) y, sobre los latidos medidos por las dos versiones, la diferencia de la media del
|error| (después − antes) con IC 95 % por bootstrap de registros (2000 remuestreos; la unidad es el registro,
no el latido, porque los latidos de un registro no son independientes).
"""
from __future__ import annotations

import json
import sys

import numpy as np

KEYS = (("puntos", "P_inicio"), ("puntos", "QRS_inicio"), ("puntos", "QRS_fin"), ("puntos", "T_pico"),
        ("puntos", "T_fin"), ("intervalos", "PR"), ("intervalos", "QRS"), ("intervalos", "QT"), ("intervalos", "TQ"))
CSE_2SD = {"P_inicio": 10.2, "QRS_inicio": 6.5, "QRS_fin": 11.6, "T_fin": 30.6}


def collect(d, lead, group, key):
    """{registro: [(índice de latido, error o None)]} para los latidos con referencia."""
    out = {}
    for r in d["registros"]:
        lat = r["derivaciones"][lead]["latidos"] if lead < len(r["derivaciones"]) else []
        rows = []
        for k, b in enumerate(lat):
            if b is not None and key in b[group]:
                rows.append((k, b[group][key]))
        out[r["registro"]] = rows
    return out


def stats(by_rec):
    allv = [e for rows in by_rec.values() for _, e in rows]
    v = np.array([e for e in allv if e is not None], float)
    n = len(allv)
    if not v.size:
        return {"n_ref": n, "disp": 0.0}
    return {"n_ref": n, "disp": 100.0 * v.size / n, "media": v.mean(), "de": v.std(ddof=1),
            "mad": float(np.median(np.abs(v))), "p90": float(np.percentile(np.abs(v), 90)),
            "gruesos": 100.0 * float(np.mean(np.abs(v) > 50))}


def paired(a, b, rng, nboot=2000):
    recs, da, db = [], [], []
    for r in a:
        ea = dict(a[r]); eb = dict(b.get(r, []))
        both = [k for k in ea if ea[k] is not None and eb.get(k) is not None]
        if both:
            recs.append(r)
            da.append(np.abs([ea[k] for k in both]))
            db.append(np.abs([eb[k] for k in both]))
    if not recs:
        return None
    def diff(ix):
        x = np.concatenate([db[i] for i in ix]); y = np.concatenate([da[i] for i in ix])
        return x.mean() - y.mean()
    idx = np.arange(len(recs))
    point = diff(idx)
    boots = [diff(rng.choice(idx, idx.size)) for _ in range(nboot)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    n = int(sum(x.size for x in da))
    return {"n": n, "registros": len(recs), "dif": point, "ic": (lo, hi)}


def f(v, d=1):
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{d}f}"


def main(argv):
    a = json.load(open(argv[0], encoding="utf-8"))
    b = json.load(open(argv[1], encoding="utf-8"))
    md = argv[argv.index("--md") + 1] if "--md" in argv else None
    title = argv[argv.index("--titulo") + 1] if "--titulo" in argv else "Comparación"
    rng = np.random.default_rng(20261106)
    L = [f"## {title}", ""]
    res = {}
    for lead in (0, 1):
        L += [f"### Derivación {lead + 1}", "",
              "| Medida | Versión | Disponibilidad | Media ± DE (ms) | |e| mediana / p90 (ms) | |e| > 50 ms | DE ≤ 2·σ_CSE |",
              "|---|---|---|---|---|---|---|"]
        dif_rows = []
        for group, key in KEYS:
            ca, cb = collect(a, lead, group, key), collect(b, lead, group, key)
            for name, c in (("antes", ca), ("después", cb)):
                s = stats(c)
                res[(lead, key, name)] = s
                tol = CSE_2SD.get(key)
                ok = "—" if tol is None or "de" not in s else ("sí" if s["de"] <= tol else "no")
                L.append(f"| {key} | {name} | {f(s['disp'])} % | {f(s.get('media'))} ± {f(s.get('de'))} | "
                         f"{f(s.get('mad'))} / {f(s.get('p90'))} | {f(s.get('gruesos'))} % | {ok} |")
            p = paired(ca, cb, rng)
            if p:
                res[(lead, key, "pareado")] = p
                dif_rows.append(f"| {key} | {p['n']} ({p['registros']} reg.) | {f(p['dif'])} | {f(p['ic'][0])} a {f(p['ic'][1])} |")
        L += ["", "Latidos medidos por las dos versiones: diferencia de la media del |error| (después − antes; negativo = mejora).", "",
              "| Medida | Latidos (registros) | Diferencia (ms) | IC 95 % (bootstrap de registros) |", "|---|---|---|---|"]
        L += dif_rows + [""]
    text = "\n".join(L) + "\n"
    if md:
        with open(md, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
