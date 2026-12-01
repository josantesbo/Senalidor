"""Traslado de fiduciales desde el latido promedio, evaluado con la QT Database (N05).

Uso: python -I tools/evaluar_traslado_qtdb.py CARPETA_QTDB salida.json [--post FRACCION] [--procesos N] [--conjunto C] [--forma forma|de_plantilla]

Simula el flujo recomendado para ECG humano: el usuario fija los fiduciales una vez sobre el latido promedio y el
programa los traslada a cada latido (`propagate_fiducials`, mismos parámetros que la interfaz: semiventana
0,45·RR mediano, ajuste ±5 ms, r ≥ 0,8). El «usuario» es ideal: coloca cada fiducial de la plantilla en la
mediana (respecto a R) de las marcas del anotador en ese registro. Por eso mide solo el error del traslado latido
a latido, no el de la delimitación asistida ni el de un usuario real. No se ajusta ningún parámetro; se evalúan
los 105 registros.

--post: fracción del RR mediano tras R que cubre la plantilla (por defecto la del perfil humano, 0,65 desde N05;
0,45 reproduce la interfaz de 0.5.0b1).
--conjunto desarrollo|prueba|todos (N06): partición de docs/PARTICION_QTDB_N05.json; «prueba» exige --final.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from efanalyzer.analysis import ecg as G  # noqa: E402
import validar_qtdb as V  # noqa: E402
import wfdb_lectura as W  # noqa: E402

KINDS = ("P_inicio", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")


def template(x, fs, r_times, pre_s, post_s):
    from efanalyzer.analysis.evoked import epochs
    ep = epochs(x, fs, 0.0, list(r_times), pre_s * 1000, post_s * 1000)
    return ep["t_ms"], ep["media"], ep["de"]


def one(job):
    path, post_frac, flat_ref = job
    h, x = W.read_signals(path)
    fs = h["fs"]
    ref = V.reference_beats(W.waves(W.read_annotations(path + ".q1c")), fs)
    cfg = G.ECGConfig.from_preset("humano")
    out = {"registro": os.path.basename(path), "derivaciones": []}
    for j in range(x.shape[1]):
        det = G.detect_r_peaks(x[:, j], fs, 0.0, cfg)
        idx, rt = det["indices"], det["indices"] / fs
        if idx.size < 3:
            out["derivaciones"].append({"errores": {}})
            continue
        rr_med = float(np.median(np.diff(rt)))
        tt, tpl, tsd = template(x[:, j], fs, rt, 0.45 * rr_med, post_frac * rr_med)
        pairs = []  # (latido de referencia, latido detectado)
        for rb in ref:
            i = int(np.argmin(np.abs(rt - rb["pico"])))
            if abs(rt[i] - rb["pico"]) <= 0.100:
                pairs.append((rb, i))
        offsets = {}
        for k in KINDS:
            v = [rb[k] - rt[i] for rb, i in pairs if rb[k] is not None]
            if len(v) >= 3:
                offsets[k] = float(np.median(v)) * 1000.0
        prop = G.propagate_fiducials(x[:, j], fs, 0.0, idx, tt, tpl, offsets, search_ms=5.0, min_r=0.8,
                                     template_sd=tsd, flat_reference=flat_ref)
        errs = {k: [] for k in offsets}
        for rb, i in pairs:
            for k in offsets:
                if rb[k] is None:
                    continue
                t = prop[i][k]["t"]
                errs[k].append(None if t is None else (t - rb[k]) * 1000.0)
        out["derivaciones"].append({"errores": errs, "offsets_ms": offsets})
    return out


def main(argv):
    folder, out_json = argv[0], argv[1]
    post = float(argv[argv.index("--post") + 1]) if "--post" in argv else G.TEMPLATE_WINDOW_FRAC["humano"][1]
    nproc = int(argv[argv.index("--procesos") + 1]) if "--procesos" in argv else 1
    recs = [r.strip() for r in open(os.path.join(folder, "RECORDS")) if r.strip()]
    recs = [r for r in recs if os.path.exists(os.path.join(folder, r + ".q1c"))]
    # N06: --conjunto desarrollo evita volver a usar los registros de prueba de N05 (ya consumidos)
    conjunto = argv[argv.index("--conjunto") + 1] if "--conjunto" in argv else "todos"
    recs = V.select_records(recs, conjunto, "--final" in argv)
    # N06: criterio de «tramo sin forma» del perfil humano; --forma de_plantilla reproduce N05
    flat_ref = argv[argv.index("--forma") + 1] if "--forma" in argv else G.FLAT_REFERENCE["humano"]
    jobs = [(os.path.join(folder, r), post, flat_ref) for r in recs]
    if nproc > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(nproc) as ex:
            res = list(ex.map(one, jobs))
    else:
        res = [one(j) for j in jobs]
    summ = {}
    for lead in (0, 1):
        for k in KINDS:
            v = [e for r in res if lead < len(r["derivaciones"]) for e in r["derivaciones"][lead]["errores"].get(k, [])]
            a = np.array([e for e in v if e is not None], float)
            summ[f"d{lead + 1}_{k}"] = {"n_ref": len(v), "disp_pct": 100.0 * a.size / len(v) if v else None,
                                         "media": float(a.mean()) if a.size else None,
                                         "de": float(a.std(ddof=1)) if a.size > 1 else None,
                                         "mediana_abs": float(np.median(np.abs(a))) if a.size else None,
                                         "p90_abs": float(np.percentile(np.abs(a), 90)) if a.size else None}
    json.dump({"post_frac": post, "conjunto": conjunto, "forma": flat_ref, "resumen": summ, "registros": res},
              open(out_json, "w", encoding="utf-8"))
    for k, s in summ.items():
        print(k, {a: (round(b, 1) if isinstance(b, float) else b) for a, b in s.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
