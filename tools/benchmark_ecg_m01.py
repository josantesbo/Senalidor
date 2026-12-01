"""Benchmark reproducible de la delimitación ECG humana de Señalidor con bases públicas (M01, fase C).

Uso:
    python -I tools/benchmark_ecg_m01.py manifiesto --qtdb CARPETA --ludb CARPETA --salida M01/C_benchmark/manifiesto.json
    python -I tools/benchmark_ecg_m01.py particion --ludb CARPETA --salida docs/PARTICION_LUDB_M01.json
    python -I tools/benchmark_ecg_m01.py evaluar --base ludb|qtdb --carpeta CARPETA --conjunto desarrollo|prueba
           [--final] [--metodos asistido,automatico_clasico] [--procesos N] --salida resultados.json

Bases (no se copian al repositorio; solo sus huellas):
- QT Database 1.0.0 (Laguna P et al., Comput Cardiol 1997;24:673-676), ODC-By 1.0. 105 registros de 15 min, 250 Hz,
  2 derivaciones. Referencia: anotador 1 (.q1c), unas 30 marcas por registro, puestas mirando ambas derivaciones.
  Partición desarrollo/prueba de N05 (`docs/PARTICION_QTDB_N05.json`); su conjunto de prueba YA se evaluó una vez
  en N05, de modo que aquí no es una evaluación «virgen».
- LUDB 1.0.1 (Kalyakulina AI et al., IEEE Access 2020;8:186181-186190), ODC-By 1.0. 200 registros de 10 s de 200
  sujetos distintos, 12 derivaciones, 500 Hz. Referencia: límites y picos de P, QRS y T marcados por cardiólogos en
  cada derivación por separado. Ningún resultado de LUDB se había visto antes de M01.

Unidad de análisis: el sujeto. Los latidos y las derivaciones de un mismo sujeto no son independientes; los
intervalos de confianza se obtienen remuestreando sujetos (bootstrap por conglomerados, semilla fija).

Métodos evaluados (sin ajustar ningún parámetro por registro):
- `asistido`: funciones asistidas por latido (`qrs_assisted`, `t_wave_assisted`, `p_wave_assisted`).
- `automatico_clasico`: lo que hace «Análisis automático»: fiduciales sobre el latido promedio
  (`auto.template_fiducials`, polaridad de P automática, latidos con RR atípico fuera de la plantilla) y traslado a
  cada latido (`propagate_fiducials`, ±5 ms, r ≥ 0,8, referencia de tramo sin forma del preajuste).
- `individual_experimental` (si existe en `efanalyzer.analysis.ecg_individual`): candidata de M01, fase D.

Error = Señalidor − referencia (ms). «No disponible» cuenta en la disponibilidad, nunca como error 0.
No se leen ni se guardan las líneas de comentario de las cabeceras salvo, en LUDB, el ritmo y la presencia de
marcapasos, que se reducen a una clase («sinusal», «fa_aleteo», «marcapasos», «otro») para estratificar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.analysis import ecg_individual as EI  # noqa: E402
import wfdb_lectura as W  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PART_QTDB = os.path.join(REPO, "docs", "PARTICION_QTDB_N05.json")
PART_LUDB = os.path.join(REPO, "docs", "PARTICION_LUDB_M01.json")
LUDB_LEADS = ("i", "ii", "iii", "avr", "avl", "avf", "v1", "v2", "v3", "v4", "v5", "v6")
POINTS = ("P_inicio", "P_pico", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
INTERVALS = ("RR", "PR", "QRS", "QT", "Tp_Te", "TQ")
# Tolerancias 2·σ_CSE (ms), CSE Working Party, tabuladas por Martínez JP et al., IEEE TBME 2004;51:570-581.
CSE_2SD = {"P_inicio": 10.2, "QRS_inicio": 6.5, "QRS_fin": 11.6, "T_fin": 30.6}
MATCH_S = 0.100   # emparejamiento latido anotado ↔ R detectado (como N04/N05)
DETECT_S = 0.150  # tolerancia de detección de QRS (ANSI/AAMI EC57)
SEED = 20261111
N_BOOT = 2000


# ------------------------------------------------------------------ lectura
def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_signals_any(record_path: str) -> tuple[dict, np.ndarray]:
    """Formato 212 (QTDB, lector de N04) o 16 (LUDB: enteros de 16 bits little-endian entrelazados), en mV."""
    h = W.read_header(record_path + ".hea")
    fmts = {s["formato"] for s in h["senales"]}
    if fmts == {"212"}:
        return W.read_signals(record_path)
    if fmts != {"16"}:
        raise ValueError(f"formato no soportado: {fmts}")
    files = {s["archivo"] for s in h["senales"]}
    if len(files) != 1:
        raise ValueError("se esperaba un solo archivo de señal")
    with open(os.path.join(os.path.dirname(record_path), files.pop()), "rb") as fh:
        d = np.frombuffer(fh.read(), dtype="<i2")
    n = h["n_senales"]
    d = d[: (d.size // n) * n].reshape(-1, n).astype(np.float64)
    for j, s in enumerate(h["senales"]):
        d[:, j] = (d[:, j] - s["basal"]) / s["ganancia"]
    return h, d


def ludb_class(hea_path: str) -> str:
    """Clase de ritmo de un registro LUDB a partir de su cabecera (solo se conserva la clase)."""
    txt = open(hea_path, encoding="utf-8", errors="replace").read().lower()
    # estimulación artificial: «… ventricular pacing» (los 10 registros sin eje eléctrico). «Wandering atrial
    # pacemaker» es un marcapasos auricular migratorio (ritmo propio), no un dispositivo. «P-synchrony»: estimulación
    # sincronizada con P (registro 72, sin eje eléctrico como los demás estimulados).
    if "pacing" in txt or "p-synchrony" in txt:
        return "marcapasos"
    rhythm = next((ln for ln in txt.splitlines() if ln.startswith("#rhythm")), "")
    if "fibrillation" in rhythm or "flutter" in rhythm:
        return "fa_aleteo"
    if "sinus" in rhythm:
        return "sinusal"
    return "otro"


def reference_beats(ws: list[dict], fs: float) -> list[dict]:
    """Latidos anotados: QRS con su P (entre el QRS anterior y este) y su T (entre este y el siguiente)."""
    qrs = [w for w in ws if w["tipo"] == "QRS"]
    out = []
    s = lambda v: None if v is None else v / fs  # noqa: E731
    for k, w in enumerate(qrs):
        prev_pk = qrs[k - 1]["pico"] if k > 0 else -np.inf
        next_pk = qrs[k + 1]["pico"] if k + 1 < len(qrs) else np.inf
        ps = [v for v in ws if v["tipo"] == "P" and prev_pk < v["pico"] < w["pico"]]
        ts = [v for v in ws if v["tipo"] == "T" and w["pico"] < v["pico"] < next_pk]
        tw = ts[-1] if ts else None
        out.append({"pico": w["pico"] / fs, "QRS_inicio": s(w["inicio"]), "QRS_fin": s(w["fin"]),
                    "P_inicio": s(ps[-1]["inicio"]) if ps else None, "P_pico": s(ps[-1]["pico"]) if ps else None,
                    "T_pico": s(ts[0]["pico"]) if ts else None, "T_fin": s(tw["fin"]) if tw else None,
                    "anotado_P": bool(ps), "anotado_T": bool(ts)})
    return out


def annotated_span(ws: list[dict], fs: float) -> tuple[float, float] | None:
    pts = [v for w in ws for v in (w["inicio"], w["pico"], w["fin"]) if v is not None]
    return (min(pts) / fs, max(pts) / fs) if pts else None


# ------------------------------------------------------------------ métodos
def method_asistido(x, fs, cfg) -> dict:
    idx = G.detect_r_peaks(x, fs, 0.0, cfg)["indices"]
    return {"R": idx / fs, "latidos": EI.assisted_beats(x, fs, cfg, idx), "copiados": None}


def method_automatico_clasico(x, fs, cfg) -> dict:
    idx = G.detect_r_peaks(x, fs, 0.0, cfg)["indices"]
    beats, copied = EI.template_beats(x, fs, cfg, idx, "auto")
    return {"R": idx / fs, "latidos": beats, "copiados": copied if idx.size >= 3 and any(copied) else None}


def method_individual(x, fs, cfg) -> dict:
    return EI.delineate_beats(x, fs, cfg, strict=False)


def method_individual_estricto(x, fs, cfg) -> dict:
    return EI.delineate_beats(x, fs, cfg, strict=True)


METHODS = {"asistido": method_asistido, "automatico_clasico": method_automatico_clasico,
           "individual_experimental": method_individual, "individual_estricto": method_individual_estricto}


def get_method(name):
    return METHODS[name.partition("@")[0]]


def config_for(name: str) -> G.ECGConfig:
    """M02: «metodo@fin_T» evalúa el método con otro método de fin de T (p. ej. «asistido@area»); sin «@», el
    preajuste humano tal cual. M03: opciones separadas por «+», «clave:valor» con clave fin o pico
    (p. ej. «asistido@pico:prominencia», «asistido@pico:prominencia+fin:tangente»)."""
    opts = name.partition("@")[2]
    kw = {}
    for o in filter(None, opts.split("+")):
        k, sep, v = o.partition(":")
        if not sep:
            kw["t_end_method"] = o
        elif k == "fin":
            kw["t_end_method"] = v
        elif k == "pico":
            kw["t_peak_method"] = v
        else:
            raise ValueError(f"opción de método desconocida: {o}")
    return G.ECGConfig.from_preset("humano", **kw)


# ------------------------------------------------------------------ comparación
def _ivs(b: dict, nxt: dict | None, r: float | None, r_next: float | None) -> dict:
    def d(a, c):
        return None if a is None or c is None else (c - a) * 1000.0
    return {"RR": d(r, r_next), "PR": d(b.get("P_inicio"), b.get("QRS_inicio")),
            "QRS": d(b.get("QRS_inicio"), b.get("QRS_fin")), "QT": d(b.get("QRS_inicio"), b.get("T_fin")),
            "Tp_Te": d(b.get("T_pico"), b.get("T_fin")),
            "TQ": d(b.get("T_fin"), nxt.get("QRS_inicio")) if nxt else None}


def compare_lead(x, fs, ref, span, method, cfg, count_fp: bool = True) -> dict:
    t0 = time.perf_counter()
    out = method(x, fs, cfg)
    secs = time.perf_counter() - t0
    r_t = np.asarray(out["R"], dtype=float)
    # detección de QRS dentro del tramo anotado (los extremos de LUDB no están anotados)
    ref_pk = np.array([rb["pico"] for rb in ref])
    det = {"tp": 0, "fn": 0, "fp": 0}
    if span is not None:
        lo, hi = span[0] - DETECT_S, span[1] + DETECT_S
        r_in = r_t[(r_t >= lo) & (r_t <= hi)]
        used = np.zeros(r_in.size, bool)
        for pk in ref_pk:
            if r_in.size:
                i = int(np.argmin(np.abs(r_in - pk)))
                if abs(r_in[i] - pk) <= DETECT_S and not used[i]:
                    used[i] = True
                    det["tp"] += 1
                    continue
            det["fn"] += 1
        # QTDB (.q1c) anota solo ~30 latidos del tramo: un R correcto sin anotar no es un falso positivo
        det["fp"] = int((~used).sum()) if count_fp else None
    beats = []
    for k, rb in enumerate(ref):
        i = int(np.argmin(np.abs(r_t - rb["pico"]))) if r_t.size else -1
        if i < 0 or abs(r_t[i] - rb["pico"]) > MATCH_S:
            beats.append(None)
            continue
        ours = out["latidos"][i]
        nxt_ref = ref[k + 1] if k + 1 < len(ref) else None
        nxt_ours = None
        if nxt_ref is not None and i + 1 < r_t.size and abs(r_t[i + 1] - nxt_ref["pico"]) <= MATCH_S:
            nxt_ours = out["latidos"][i + 1]
        else:
            nxt_ref = None
        e = {"puntos": {}, "intervalos": {}, "copiado": {}}
        for p in POINTS:
            if rb.get(p) is not None:
                e["puntos"][p] = None if ours.get(p) is None else round((ours[p] - rb[p]) * 1000.0, 3)
        iv_r = _ivs(rb, nxt_ref, rb["pico"], nxt_ref["pico"] if nxt_ref else None)
        iv_o = _ivs(ours, nxt_ours, r_t[i], r_t[i + 1] if nxt_ours is not None else None)
        for name in INTERVALS:
            if iv_r[name] is not None:
                e["intervalos"][name] = None if iv_o[name] is None else round(iv_o[name] - iv_r[name], 3)
        if out.get("copiados") is not None:
            e["copiado"] = out["copiados"][i]
        if out.get("estados") is not None:
            e["estado"] = {k: v[0] for k, v in out["estados"][i].items() if k in rb and rb.get(k) is not None}
        beats.append(e)
    return {"latidos": beats, "deteccion": det, "segundos": secs}


def evaluate_record(job) -> dict:
    base, rec_path, methods, subject, clase = job
    h, x = read_signals_any(rec_path)
    fs = h["fs"]
    cfg = G.ECGConfig.from_preset("humano")
    leads = []
    for j, s in enumerate(h["senales"]):
        name = s["nombre"]
        if base == "ludb":
            ann_path = f"{rec_path}.{name}"
        else:
            ann_path = rec_path + ".q1c"
        if not os.path.exists(ann_path):
            continue
        ws = W.waves(W.read_annotations(ann_path))
        ref = reference_beats(ws, fs)
        span = annotated_span(ws, fs)
        res = {m: compare_lead(x[:, j], fs, ref, span, get_method(m), config_for(m), count_fp=(base == "ludb"))
               for m in methods}
        leads.append({"derivacion": name, "n_anotados": len(ref), "metodos": res})
    return {"registro": os.path.basename(rec_path), "sujeto": subject, "clase": clase, "fs": fs,
            "derivaciones": leads}


# ------------------------------------------------------------------ estadística agrupada
def _pool(results, method, group, key, lead=None, clase=None):
    """Lista (sujeto, error|None) de todos los latidos anotados."""
    out = []
    for rec in results:
        if clase and rec["clase"] != clase:
            continue
        for L in rec["derivaciones"]:
            if lead and L["derivacion"] != lead:
                continue
            for b in L["metodos"][method]["latidos"]:
                if b is None:
                    continue  # latido no emparejado: cuenta en la sensibilidad de detección, no aquí
                if key in b[group]:
                    out.append((rec["sujeto"], b[group][key]))
    return out


def _stats_from(pairs, rng=None, n_boot=N_BOOT) -> dict:
    n_ref = len(pairs)
    if not n_ref:
        return {"n_referencia": 0}
    subj = sorted({s for s, _ in pairs})
    v = np.array([e for _, e in pairs if e is not None], dtype=float)
    out = {"n_referencia": n_ref, "n_sujetos": len(subj), "n_medidos": int(v.size),
           "disponibilidad_pct": 100.0 * v.size / n_ref}
    if v.size:
        out.update(sesgo_media=float(v.mean()), de=float(v.std(ddof=1)) if v.size > 1 else 0.0,
                   mediana=float(np.median(v)), p05=float(np.percentile(v, 5)), p95=float(np.percentile(v, 95)),
                   abs_mediana=float(np.median(np.abs(v))), abs_media=float(np.mean(np.abs(v))),
                   abs_p90=float(np.percentile(np.abs(v), 90)))
        # por sujeto: mediana del error de cada sujeto; resumen = mediana entre sujetos
        by = {}
        for s, e in pairs:
            by.setdefault(s, []).append(e)
        med_s = [float(np.median([e for e in es if e is not None])) for es in by.values()
                 if any(e is not None for e in es)]
        mae_s = [float(np.mean([abs(e) for e in es if e is not None])) for es in by.values()
                 if any(e is not None for e in es)]
        out["sujeto_mediana_de_medianas"] = float(np.median(med_s))
        out["sujeto_mediana_de_mae"] = float(np.median(mae_s))
    if rng is not None and len(subj) >= 5:
        by = {}
        for s, e in pairs:
            by.setdefault(s, []).append(e)
        keys = list(by)
        bias, mae, avail = [], [], []
        for _ in range(n_boot):
            pick = rng.integers(0, len(keys), len(keys))
            vals = [e for i in pick for e in by[keys[i]]]
            got = np.array([e for e in vals if e is not None], dtype=float)
            avail.append(100.0 * got.size / len(vals))
            if got.size:
                bias.append(got.mean())
                mae.append(np.mean(np.abs(got)))
        q = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))] if a else None  # noqa: E731
        out["ic95_bootstrap_sujetos"] = {"sesgo_media": q(bias), "abs_media": q(mae), "disponibilidad_pct": q(avail),
                                         "repeticiones": n_boot, "semilla": SEED}
    return out


def summarize(results, methods) -> dict:
    rng = np.random.default_rng(SEED)
    leads = sorted({L["derivacion"] for r in results for L in r["derivaciones"]})
    clases = sorted({r["clase"] for r in results})
    out = {}
    for m in methods:
        det = {"tp": 0, "fn": 0, "fp": 0}
        secs = 0.0
        for r in results:
            for L in r["derivaciones"]:
                d = L["metodos"][m]["deteccion"]
                for k in det:
                    det[k] = None if (det[k] is None or d[k] is None) else det[k] + d[k]
                secs += L["metodos"][m]["segundos"]
        sm = {"deteccion_QRS": {**det, "sensibilidad_pct": 100.0 * det["tp"] / max(1, det["tp"] + det["fn"]),
                                "vpp_pct": (100.0 * det["tp"] / max(1, det["tp"] + det["fp"])
                                            if det["fp"] is not None else None)},
              "segundos_total": secs, "puntos": {}, "intervalos": {}, "por_derivacion": {}, "por_clase": {}}
        for group, keys in (("puntos", POINTS), ("intervalos", INTERVALS)):
            for key in keys:
                sm[group][key] = _stats_from(_pool(results, m, group, key), rng)
        for lead in leads:
            sm["por_derivacion"][lead] = {key: _stats_from(_pool(results, m, "puntos", key, lead=lead))
                                         for key in POINTS}
        for c in clases:
            sm["por_clase"][c] = {key: _stats_from(_pool(results, m, "puntos", key, clase=c)) for key in POINTS}
            sm["por_clase"][c].update({f"iv_{key}": _stats_from(_pool(results, m, "intervalos", key, clase=c))
                                       for key in INTERVALS})
        # latidos con fiduciales copiados de la plantilla (automático clásico)
        cop = {}
        for r in results:
            for L in r["derivaciones"]:
                for b in L["metodos"][m]["latidos"]:
                    for kind, c in ((b or {}).get("copiado") or {}).items():
                        cop.setdefault(kind, [0, 0])
                        cop[kind][0] += int(c)
                        cop[kind][1] += 1
        sm["copiados_de_plantilla"] = {k: {"copiados": a, "asignados": n, "pct": 100.0 * a / n if n else None}
                                       for k, (a, n) in cop.items()}
        out[m] = sm
    return out


# ------------------------------------------------------------------ comandos
def cmd_manifest(a):
    entries = []
    for base, folder in (("qtdb", a.qtdb), ("ludb", a.ludb)):
        official = {}
        sums = os.path.join(folder, "SHA256SUMS.txt")
        if os.path.exists(sums):
            for ln in open(sums, encoding="utf-8"):
                if ln.strip():
                    hsh, name = ln.split(None, 1)
                    official[name.strip().lstrip("*")] = hsh
        files = []
        for root, _, fnames in os.walk(folder):
            for f in sorted(fnames):
                p = os.path.join(root, f)
                rel = os.path.relpath(p, folder).replace("\\", "/")
                if rel.endswith(".part") or rel == "SHA256SUMS.txt":
                    continue
                if base == "qtdb" and not rel.endswith((".hea", ".dat", ".q1c")) and rel not in ("RECORDS",):
                    continue
                h = sha256(p)
                files.append({"archivo": rel, "sha256": h, "coincide_oficial": (official.get(rel) == h)
                              if rel in official else None})
        entries.append({"base": base, "archivos": len(files),
                        "no_coinciden": [f["archivo"] for f in files if f["coincide_oficial"] is False],
                        "sin_huella_oficial": sum(f["coincide_oficial"] is None for f in files), "detalle": files})
    meta = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "senalidor": __version__,
            "bases": {"qtdb": {"version": "1.0.0", "url": "https://physionet.org/content/qtdb/1.0.0/",
                               "licencia": "ODC-By 1.0", "cita": "Laguna P et al. Comput Cardiol 1997;24:673-676; "
                               "Goldberger AL et al. Circulation 2000;101:e215-e220", "fs_hz": 250,
                               "unidades": "mV (ganancia de la cabecera)", "referencia": "anotador 1 (.q1c)"},
                      "ludb": {"version": "1.0.1", "url": "https://physionet.org/content/ludb/1.0.1/",
                               "licencia": "ODC-By 1.0", "cita": "Kalyakulina AI et al. IEEE Access 2020;8:186181-186190;"
                               " Goldberger AL et al. Circulation 2000;101:e215-e220", "fs_hz": 500,
                               "unidades": "mV (ganancia de la cabecera)",
                               "referencia": "límites y picos por derivación (archivos .i … .v6)"}},
            "huellas": entries}
    os.makedirs(os.path.dirname(os.path.abspath(a.salida)), exist_ok=True)
    json.dump(meta, open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for e in entries:
        print(e["base"], e["archivos"], "archivos;", len(e["no_coinciden"]), "no coinciden;",
              e["sin_huella_oficial"], "sin huella oficial")


def cmd_partition(a):
    recs = [r.strip() for r in open(os.path.join(a.ludb, "RECORDS")) if r.strip()]
    cls = {r: ludb_class(os.path.join(a.ludb, r + ".hea")) for r in recs}
    rng = np.random.default_rng(SEED)
    dev, test = [], []
    for c in sorted(set(cls.values())):
        group = sorted((r for r in recs if cls[r] == c), key=lambda r: int(r.split("/")[-1]))
        perm = rng.permutation(len(group))
        n_test = int(round(0.5 * len(group)))
        for k, i in enumerate(perm):
            (test if k < n_test else dev).append(group[i])
    part = {"base": "LUDB 1.0.1", "semilla": SEED, "fraccion_prueba": 0.5,
            "criterio": "Un registro = un sujeto (200 sujetos distintos según la documentación de LUDB). Partición por "
                        "sujeto, estratificada por clase de ritmo (sinusal, fa_aleteo, marcapasos, otro), fijada el "
                        f"{time.strftime('%Y-%m-%d')} ANTES de ejecutar ningún método sobre LUDB. Todas las "
                        "derivaciones de un sujeto quedan en el mismo conjunto. El conjunto de prueba solo se evalúa "
                        "con --final, una vez, con los métodos ya congelados.",
            "clases": {r.split("/")[-1]: cls[r] for r in recs},
            "desarrollo": sorted((r.split("/")[-1] for r in dev), key=int),
            "prueba": sorted((r.split("/")[-1] for r in test), key=int)}
    json.dump(part, open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("desarrollo", len(part["desarrollo"]), "prueba", len(part["prueba"]),
          {c: sum(v == c for v in cls.values()) for c in set(cls.values())})


def cmd_evaluate(a):
    methods = [m.strip() for m in a.metodos.split(",") if m.strip()]
    if a.conjunto == "prueba" and not a.final:
        raise SystemExit("el conjunto de prueba solo se evalúa con --final")
    if a.base == "ludb":
        part = json.load(open(PART_LUDB, encoding="utf-8"))
        cls = part["clases"]
        names = part[a.conjunto] if a.conjunto != "todos" else part["desarrollo"] + part["prueba"]
        jobs = [("ludb", os.path.join(a.carpeta, "data", n), methods, f"ludb-{n}", cls[n]) for n in names]
    else:
        part = json.load(open(PART_QTDB, encoding="utf-8"))
        names = part[a.conjunto] if a.conjunto != "todos" else part["desarrollo"] + part["prueba"]
        # unidad de agrupación de N05: grupos de registros que pueden ser del mismo paciente
        grp = {}
        for g, members in (part.get("grupos_multiples") or {}).items():
            for mbr in members:
                grp[mbr] = g
        origin = part.get("origen") or {}
        jobs = [("qtdb", os.path.join(a.carpeta, n), methods, f"qtdb-{grp.get(n, n)}", origin.get(n, "qtdb"))
                for n in names]
    if a.max:
        jobs = jobs[: a.max]
    t0 = time.time()
    if a.procesos > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=a.procesos) as ex:
            results = list(ex.map(evaluate_record, jobs, chunksize=2))
    else:
        results = [evaluate_record(j) for j in jobs]
    secs = time.time() - t0
    summ = summarize(results, methods)
    from efanalyzer.buildinfo import build_record
    meta = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "senalidor": __version__,
            "compilacion": build_record().get("commit"), "base": a.base, "conjunto": a.conjunto,
            "final": bool(a.final), "metodos": methods, "registros": len(results), "segundos_pared": secs,
            "procesos": a.procesos, "python": platform.python_version(), "numpy": np.__version__,
            "particion_sha256": sha256(PART_LUDB if a.base == "ludb" else PART_QTDB),
            "emparejamiento_ms": MATCH_S * 1000, "deteccion_ms": DETECT_S * 1000, "semilla": SEED}
    json.dump({"meta": meta, "resumen": summ, "registros": results if a.detalle else None},
              open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(results)} registros en {secs:.0f} s -> {a.salida}")


def _f(v, d=1):
    return "—" if v is None else f"{v:.{d}f}"


def _ci(st, key):
    ci = (st.get("ic95_bootstrap_sujetos") or {}).get(key)
    return f"[{ci[0]:.1f}, {ci[1]:.1f}]" if ci else "—"


def report_tables(res: dict, title: str) -> list[str]:
    """Tablas Markdown de un resultado de `evaluar` (un archivo JSON)."""
    meta, summ = res["meta"], res["resumen"]
    L = [f"### {title}", "",
         f"Señalidor {meta['senalidor']} (commit `{str(meta.get('compilacion'))[:8]}`), {meta['fecha']}; "
         f"{meta['registros']} registros; conjunto «{meta['conjunto']}»{' (evaluación final)' if meta['final'] else ''}; "
         f"partición SHA-256 `{meta['particion_sha256'][:16]}…`; {meta['segundos_pared']:.0f} s con "
         f"{meta['procesos']} proceso(s).", ""]
    for m, s in summ.items():
        dq = s["deteccion_QRS"]
        vpp = "no evaluable (anotación parcial)" if dq.get("vpp_pct") is None else f"{dq['vpp_pct']:.2f} %"
        L += [f"**Método `{m}`** · detección de QRS: sensibilidad {dq['sensibilidad_pct']:.2f} % "
              f"({dq['tp']}/{dq['tp'] + dq['fn']}), VPP {vpp}"
              + (f", {dq['fp']} detecciones sin anotación" if dq.get("fp") is not None else "")
              + f" · tiempo de cálculo {s['segundos_total']:.1f} s.", "",
              "| Variable | n ref. | sujetos | Disponib. % [IC95] | Sesgo ms [IC95] | DE | error abs. mediana | error abs. p90 | "
              "error abs. medio por sujeto (mediana) | 2·σ_CSE |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for group in ("puntos", "intervalos"):
            for k, st in s[group].items():
                if not st.get("n_referencia"):
                    continue
                L.append(f"| {k} | {st['n_referencia']} | {st['n_sujetos']} | {_f(st['disponibilidad_pct'])} "
                         f"{_ci(st, 'disponibilidad_pct')} | {_f(st.get('sesgo_media'))} {_ci(st, 'sesgo_media')} | "
                         f"{_f(st.get('de'))} | {_f(st.get('abs_mediana'))} | {_f(st.get('abs_p90'))} | "
                         f"{_f(st.get('sujeto_mediana_de_mae'))} | {_f(CSE_2SD.get(k))} |")
        cop = s.get("copiados_de_plantilla") or {}
        if cop:
            L += ["", "Fiduciales trasladados sin ajuste al latido (copiados de la plantilla): "
                  + ", ".join(f"{k} {v['pct']:.0f} %" for k, v in cop.items() if v.get("pct") is not None) + "."]
        if len(s.get("por_clase") or {}) > 1:
            L += ["", "| Clase | sujetos | P_inicio disp. % / error abs. med. | QRS_inicio | QRS_fin | T_fin |", "|---|---|---|---|---|---|"]
            for c, d in s["por_clase"].items():
                cells = [f"{_f(d[k].get('disponibilidad_pct'))} / {_f(d[k].get('abs_mediana'))}" for k in
                         ("P_inicio", "QRS_inicio", "QRS_fin", "T_fin")]
                L.append(f"| {c} | {d['QRS_inicio'].get('n_sujetos', 0)} | " + " | ".join(cells) + " |")
        if len(s.get("por_derivacion") or {}) > 2:
            L += ["", "| Derivación | P_inicio disp. % / error abs. med. | QRS_inicio | QRS_fin | T_fin |", "|---|---|---|---|---|"]
            for lead, d in s["por_derivacion"].items():
                cells = [f"{_f(d[k].get('disponibilidad_pct'))} / {_f(d[k].get('abs_mediana'))}" for k in
                         ("P_inicio", "QRS_inicio", "QRS_fin", "T_fin")]
                L.append(f"| {lead} | " + " | ".join(cells) + " |")
        L.append("")
    return L


def cmd_report(a):
    out = []
    for path in a.entradas:
        res = json.load(open(path, encoding="utf-8"))
        out += report_tables(res, os.path.basename(path))
    text = "\n".join(out) + "\n"
    if a.salida:
        open(a.salida, "w", encoding="utf-8").write(text)
    else:
        sys.stdout.write(text)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("informe")
    r.add_argument("entradas", nargs="+")
    r.add_argument("--salida")
    m = sub.add_parser("manifiesto")
    m.add_argument("--qtdb", required=True)
    m.add_argument("--ludb", required=True)
    m.add_argument("--salida", required=True)
    p = sub.add_parser("particion")
    p.add_argument("--ludb", required=True)
    p.add_argument("--salida", default=PART_LUDB)
    e = sub.add_parser("evaluar")
    e.add_argument("--base", choices=("ludb", "qtdb"), required=True)
    e.add_argument("--carpeta", required=True)
    e.add_argument("--conjunto", choices=("desarrollo", "prueba", "todos"), default="desarrollo")
    e.add_argument("--final", action="store_true")
    e.add_argument("--metodos", default="asistido,automatico_clasico")
    e.add_argument("--procesos", type=int, default=1)
    e.add_argument("--max", type=int, default=0)
    e.add_argument("--detalle", action="store_true", help="guarda los errores por latido")
    e.add_argument("--salida", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "evaluar" and a.conjunto == "todos" and not a.final:
        raise SystemExit("«todos» incluye el conjunto de prueba: exige --final")
    {"manifiesto": cmd_manifest, "particion": cmd_partition, "evaluar": cmd_evaluate, "informe": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
