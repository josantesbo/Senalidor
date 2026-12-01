"""Concordancia de la delimitación asistida del perfil «ECG humano — investigación» con las anotaciones manuales
de la PhysioNet QT Database (anotador 1, archivos .q1c). N04.

Uso:
    python tools/validar_qtdb.py CARPETA_QTDB docs/VALIDACION_QTDB_HUMANO.md [--json salida.json] [--max N]

CARPETA_QTDB contiene RECORDS y, por registro, .hea, .dat (formato 212) y .q1c, descargados de
https://physionet.org/content/qtdb/1.0.0/ (Open Data Commons Attribution License v1.0).

Qué hace, con los parámetros base del perfil humano y sin ajustes por registro:
1. Detecta R en todo el registro (cada derivación por separado).
2. QRS asistido (inicio y fin), onda T asistida (pico y fin) con esos QRS, inicio de P asistido con esos QRS y el
   fin de T del latido anterior: las mismas funciones que usa el programa.
3. Empareja cada QRS anotado con el R detectado más cercano (≤ 100 ms) y compara inicio y fin del QRS, pico y fin
   de T e inicio de P (error = Señalidor − referencia, ms), y los intervalos QRS, QT, PR y TQ.

Los resultados de una derivación son los de esa derivación. «Mejor derivación» elige, por latido y punto, la de
menor error absoluto: es optimista (necesita conocer la referencia) y se da solo para comparar con la
bibliografía que la usa. No se guardan las líneas de comentario de las cabeceras (edad, sexo, medicación).
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis import ecg as G  # noqa: E402
import wfdb_lectura as W  # noqa: E402

# Tolerancias 2·σ_CSE (ms) de la CSE Working Party, como las tabulan Martínez JP et al., IEEE Trans Biomed Eng
# 2004;51:570-581. Criterio habitual: DE del error del algoritmo ≤ 2·σ_CSE. No hay tolerancia para picos.
CSE_2SD = {"P_inicio": 10.2, "QRS_inicio": 6.5, "QRS_fin": 11.6, "T_fin": 30.6}
POINTS = ("P_inicio", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
INTERVALS = ("QRS", "QT", "PR", "TQ")


def delineate(x: np.ndarray, fs: float, cfg=None) -> dict:
    """Puntos asistidos del perfil humano para una derivación. Devuelve índices de R y, por latido, tiempos (s)."""
    cfg = cfg if cfg is not None else G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(x, fs, 0.0, cfg)
    idx = det["indices"]
    q = G.qrs_assisted(x, fs, 0.0, idx, cfg)
    q_on = [b["QRS_inicio"] for b in q]
    q_off = [b["QRS_fin"] for b in q]
    t = G.t_wave_assisted(x, fs, 0.0, idx, cfg, q_on, q_off)
    prev_tend = [None] + [b["T_fin"] for b in t[:-1]]
    q_on_p = [v if v is not None else (r / fs) for v, r in zip(q_on, idx)]  # P necesita un inicio de QRS
    p = G.p_wave_assisted(x, fs, 0.0, idx, cfg, q_on_p, prev_tend)
    beats = []
    for k in range(idx.size):
        beats.append({"QRS_inicio": q_on[k], "QRS_fin": q_off[k], "T_pico": t[k]["T_pico"], "T_fin": t[k]["T_fin"],
                      "P_inicio": p[k]["P_inicio"] if q_on[k] is not None else None})
    return {"R": idx, "latidos": beats}


def reference_beats(ws: list[dict], fs: float) -> list[dict]:
    """Latidos anotados: QRS con su P (anterior, tras el QRS previo) y su T (posterior, antes del QRS siguiente)."""
    qrs = [w for w in ws if w["tipo"] == "QRS"]
    out = []
    for k, w in enumerate(qrs):
        prev_pk = qrs[k - 1]["pico"] if k > 0 else -np.inf
        next_pk = qrs[k + 1]["pico"] if k + 1 < len(qrs) else np.inf
        ps = [v for v in ws if v["tipo"] == "P" and prev_pk < v["pico"] < w["pico"]]
        ts = [v for v in ws if v["tipo"] == "T" and w["pico"] < v["pico"] < next_pk]
        s = lambda v: None if v is None else v / fs  # noqa: E731
        tw = ts[-1] if ts else None  # con dos picos de T, el fin es el de la última
        out.append({"pico": w["pico"] / fs, "QRS_inicio": s(w["inicio"]), "QRS_fin": s(w["fin"]),
                    "P_inicio": s(ps[-1]["inicio"]) if ps else None,
                    "T_pico": s(ts[0]["pico"]) if ts else None, "T_fin": s(tw["fin"]) if tw else None})
    return out


def _intervals(b: dict, nxt: dict | None) -> dict:
    def d(a, c):
        return None if a is None or c is None else (c - a) * 1000.0
    return {"QRS": d(b["QRS_inicio"], b["QRS_fin"]), "QT": d(b["QRS_inicio"], b["T_fin"]),
            "PR": d(b["P_inicio"], b["QRS_inicio"]), "TQ": d(b["T_fin"], nxt["QRS_inicio"]) if nxt else None}


def compare_record(path: str, cfg=None) -> dict:
    h, x = W.read_signals(path)
    fs = h["fs"]
    ref = reference_beats(W.waves(W.read_annotations(path + ".q1c")), fs)
    leads = []
    for j in range(x.shape[1]):
        dl = delineate(x[:, j], fs, cfg)
        r_t = dl["R"] / fs
        per = []
        for k, rb in enumerate(ref):
            i = int(np.argmin(np.abs(r_t - rb["pico"]))) if r_t.size else -1
            if i < 0 or abs(r_t[i] - rb["pico"]) > 0.100:
                per.append(None)
                continue
            ours = dl["latidos"][i]
            # TQ solo si el QRS anotado siguiente es el latido detectado siguiente
            nxt_ref = ref[k + 1] if k + 1 < len(ref) else None
            nxt_ours = None
            if nxt_ref is not None and i + 1 < r_t.size and abs(r_t[i + 1] - nxt_ref["pico"]) <= 0.100:
                nxt_ours = dl["latidos"][i + 1]
            else:
                nxt_ref = None
            e = {"puntos": {}, "intervalos": {}}
            for p in POINTS:
                if rb[p] is not None:
                    e["puntos"][p] = None if ours[p] is None else (ours[p] - rb[p]) * 1000.0
            iv_r, iv_o = _intervals(rb, nxt_ref), _intervals(ours, nxt_ours)
            for name in INTERVALS:
                if iv_r[name] is not None:
                    e["intervalos"][name] = None if iv_o[name] is None else iv_o[name] - iv_r[name]
            per.append(e)
        leads.append({"derivacion": h["senales"][j]["nombre"], "latidos": per})
    return {"registro": os.path.basename(path), "fs": fs, "n_anotados": len(ref), "derivaciones": leads}


def _stats(errs: list) -> dict:
    n_ref = len(errs)
    v = np.array([e for e in errs if e is not None], dtype=float)
    out = {"n_referencia": n_ref, "n_medidos": int(v.size),
           "disponibilidad_pct": 100.0 * v.size / n_ref if n_ref else None}
    if v.size:
        out.update(media=float(v.mean()), de=float(v.std(ddof=1)) if v.size > 1 else 0.0,
                   mediana_abs=float(np.median(np.abs(v))), p90_abs=float(np.percentile(np.abs(v), 90)))
    return out


def summarize(results: list[dict]) -> dict:
    out = {}
    for mode in ("derivacion_0", "derivacion_1", "mejor_derivacion"):
        pts = {p: [] for p in POINTS}
        ivs = {n: [] for n in INTERVALS}
        found = total = 0
        for rec in results:
            leads = rec["derivaciones"]
            for k in range(rec["n_anotados"]):
                total += 1
                cand = [L["latidos"][k] for L in leads]
                if mode != "mejor_derivacion":
                    j = int(mode[-1])
                    cand = [cand[j]] if j < len(cand) else []
                cand = [c for c in cand if c is not None]
                if not cand:
                    continue
                found += 1
                for group, store in (("puntos", pts), ("intervalos", ivs)):
                    keys = set().union(*(c[group].keys() for c in cand))
                    for key in keys:
                        vals = [c[group].get(key) for c in cand if key in c[group]]
                        got = [v for v in vals if v is not None]
                        store[key].append(min(got, key=abs) if got else None)
        out[mode] = {"latidos_anotados": total, "latidos_detectados": found,
                     "sensibilidad_R_pct": 100.0 * found / total if total else None,
                     "puntos": {p: _stats(v) for p, v in pts.items()},
                     "intervalos": {n: _stats(v) for n, v in ivs.items()}}
    return out


def _f(v, d=1):
    return "—" if v is None else f"{v:.{d}f}"


def write_report(path: str, summ: dict, n_rec: int, seconds: float):
    L = ["# Concordancia con la PhysioNet QT Database (ECG humano)", "",
         "> **Aviso.** Concordancia de la delimitación asistida con las marcas manuales de un anotador sobre una base "
         "pública. Es el nivel «A» de la matriz (concordancia con anotaciones de referencia), no una validación "
         "clínica ni experimental. Solo vale para ECG humano, con estos parámetros y este tipo de registros.", "",
         f"- Señalidor {__version__}; perfil «ECG humano — investigación» con los parámetros base, sin ajustes.",
         "- Base: QT Database 1.0.0 (Laguna P et al., Computers in Cardiology 1997;24:673-676; Goldberger AL et al., "
         f"Circulation 2000;101:e215-e220), {n_rec} registros de 15 min a 250 Hz, 2 derivaciones. Referencia: "
         "anotaciones manuales del anotador 1 (.q1c). Licencia Open Data Commons Attribution 1.0.",
         "- Error = Señalidor − referencia (ms). «Disponibilidad»: puntos de referencia para los que Señalidor dio "
         "un valor (en los demás lo informa como no disponible, que es lo que debe hacer cuando no hay onda clara).",
         "- Tolerancia 2·σ_CSE: límites de la CSE Working Party tal como los tabula Martínez JP et al., IEEE Trans "
         "Biomed Eng 2004;51:570-581. Criterio habitual: DE del error ≤ 2·σ_CSE.",
         f"- Script: `tools/validar_qtdb.py` ({seconds:.0f} s).", ""]
    names = {"derivacion_0": "Derivación 1 de cada registro (sola)", "derivacion_1": "Derivación 2 de cada registro (sola)",
             "mejor_derivacion": "Mejor derivación por latido y punto (optimista; solo para comparar con la bibliografía)"}
    for mode, s in summ.items():
        L += [f"## {names[mode]}", "",
              f"Latidos anotados: {s['latidos_anotados']} · emparejados con un R detectado (≤ 100 ms): "
              f"{s['latidos_detectados']} ({_f(s['sensibilidad_R_pct'])} %).", "",
              "| Punto | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) | 2·σ_CSE (ms) | DE ≤ 2·σ_CSE |",
              "|---|---|---|---|---|---|---|"]
        for p, st in s["puntos"].items():
            tol = CSE_2SD.get(p)
            ok = "—" if tol is None or "de" not in st else ("sí" if st["de"] <= tol else "no")
            L.append(f"| {p} | {st['n_referencia']} | {_f(st['disponibilidad_pct'])} % | "
                     f"{_f(st.get('media'))} ± {_f(st.get('de'))} | {_f(st.get('mediana_abs'))} / {_f(st.get('p90_abs'))} | "
                     f"{_f(tol) if tol else '—'} | {ok} |")
        L += ["", "| Intervalo | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) |", "|---|---|---|---|---|"]
        for n, st in s["intervalos"].items():
            L.append(f"| {n} | {st['n_referencia']} | {_f(st['disponibilidad_pct'])} % | {_f(st.get('media'))} ± "
                     f"{_f(st.get('de'))} | {_f(st.get('mediana_abs'))} / {_f(st.get('p90_abs'))} |")
        L.append("")
    # la interpretación escrita a mano (desde «## Interpretación») se conserva al regenerar las tablas
    keep = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        i = old.find("## Interpretación")
        keep = old[i:] if i >= 0 else ""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n" + keep)


PARTICION = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "PARTICION_QTDB_N05.json")


def select_records(recs: list[str], conjunto: str, final: bool) -> list[str]:
    """«todos» (informe N04), «desarrollo» o «prueba». La prueba exige --final: se evalúa una sola vez (N05)."""
    if conjunto == "todos":
        return recs
    with open(PARTICION, encoding="utf-8") as fh:
        part = json.load(fh)
    if conjunto == "prueba" and not final:
        raise SystemExit("El conjunto de prueba está protegido: use --final solo para la evaluación final.")
    keep = set(part[conjunto])
    return [r for r in recs if r in keep]


def per_record(results: list[dict], mode: str = "derivacion_0") -> list[dict]:
    """Media del error por registro y punto (para buscar registros extremos y comparar por base de origen)."""
    rows = []
    for rec in results:
        row = {"registro": rec["registro"], "fs": rec["fs"], "n": rec["n_anotados"]}
        s = summarize([rec])[mode]
        row["sens_R"] = s["sensibilidad_R_pct"]
        for group in ("puntos", "intervalos"):
            for k, st in s[group].items():
                row[k] = st.get("media")
                row[k + "_mad"] = st.get("mediana_abs")
                row[k + "_disp"] = st.get("disponibilidad_pct")
        rows.append(row)
    return rows


def _run_one(job):
    path, over = job
    try:
        return compare_record(path, G.ECGConfig.from_preset("humano", **over)), None
    except Exception as e:  # noqa: BLE001 — se informa y se sigue
        return None, f"{type(e).__name__}: {e}"


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    folder, out_md = argv[0], argv[1]
    out_json = argv[argv.index("--json") + 1] if "--json" in argv else None
    nmax = int(argv[argv.index("--max") + 1]) if "--max" in argv else None
    conjunto = argv[argv.index("--conjunto") + 1] if "--conjunto" in argv else "todos"
    with open(os.path.join(folder, "RECORDS")) as fh:
        recs = [r.strip() for r in fh if r.strip()]
    recs = [r for r in recs if os.path.exists(os.path.join(folder, r + ".q1c"))]
    recs = select_records(recs, conjunto, "--final" in argv)[:nmax]
    over = json.loads(argv[argv.index("--cfg") + 1]) if "--cfg" in argv else {}
    nproc = int(argv[argv.index("--procesos") + 1]) if "--procesos" in argv else 1
    t0 = time.time()
    results, failed = [], []
    jobs = [(os.path.join(folder, r), over) for r in recs]
    if nproc > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(nproc) as ex:
            outs = list(ex.map(_run_one, jobs))
    else:
        outs = [_run_one(j) for j in jobs]
    for r, (res, err) in zip(recs, outs):
        if err:
            failed.append((r, err))
        else:
            results.append(res)
    summ = summarize(results)
    if out_md != "-":
        write_report(out_md, summ, len(results), time.time() - t0)
    if failed and out_md != "-":
        with open(out_md, "a", encoding="utf-8") as fh:
            fh.write("## Registros no procesados\n\n" + "\n".join(f"- {r}: {e}" for r, e in failed) + "\n")
    if out_json:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump({"conjunto": conjunto, "resumen": summ, "por_registro": per_record(results),
                       "registros": results, "fallidos": failed}, fh, ensure_ascii=False)
    print(json.dumps({m: {"sens": s["sensibilidad_R_pct"],
                          **{p: (round(st.get("media", float("nan")), 1), round(st.get("de", float("nan")), 1),
                                 round(st["disponibilidad_pct"] or 0, 0)) for p, st in s["puntos"].items()}}
                      for m, s in summ.items()}, ensure_ascii=False, indent=1))
    print(f"{len(results)} registros, {len(failed)} fallidos, {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
