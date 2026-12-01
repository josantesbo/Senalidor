"""S100 (S11): concordancia entre mediciones manuales y de Señalidor por registro, sujeto, especie y parámetro.

Complementa la comparación latido a latido (validation/concordance.py, P0-02 a P0-05): aquí cada fila es un valor
resumen de un registro (p. ej. «QT medio del registro R3, medido a mano: 61,2 ms; Señalidor: 60,4 ms»).

Reglas:
- diferencia = Señalidor − manual; diferencia absoluta; error porcentual = 100 · diferencia / manual (solo si la
  medida manual no es 0);
- la unidad experimental es el sujeto (animal o persona): si un sujeto tiene varios registros, el sesgo por sujeto
  es la media de sus medias y los límites de acuerdo usan el método de Bland y Altman para medidas repetidas
  (Bland y Altman, J Biopharm Stat 2007;17:571-582; `repeated_measures_loa`); los registros nunca cuentan como
  sujetos independientes;
- con un registro por sujeto: Bland y Altman clásico (Lancet 1986;1:307-310): sesgo, DE de las diferencias, límites
  sesgo ± 1,96·DE, IC 95 % del sesgo (t) y de cada límite (aproximación de Bland y Altman 1999);
- con menos de 5 sujetos los límites se dan como orientativos;
- se calcula por parámetro y especie, nunca mezclando parámetros, especies ni unidades.
"""
from __future__ import annotations

import math

import numpy as np

PARAMETERS = {
    # parámetro: (etiqueta, unidad, clave del resumen de Señalidor y de qué resultado)
    "RR": ("RR medio", "ms", ("ecg", "rr_media_ms")),
    "FC": ("FC media", "lpm", ("ecg", "fc_media_lpm")),
    "PR": ("PR medio", "ms", ("ecg", "PR_PQ_media_ms")),
    "QRS": ("QRS medio", "ms", ("ecg", "QRS_media_ms")),
    "QT": ("QT medio", "ms", ("ecg", "QT_media_ms")),
    "QTc": ("QTc medio", "ms", ("ecg", "QTc_media_ms")),
    "Tp_Te": ("Tp-Te medio", "ms", ("ecg", "Tp_Te_media_ms")),
    "TQ": ("TQ medio", "ms", ("ecg", "TQ_media_ms")),
    "SDNN": ("SDNN", "ms", ("hrv", "SDNN_ms")),
    "RMSSD": ("RMSSD (NN)", "ms", ("hrv", "RMSSD_ms")),
    "PAS": ("PAS media", "mmHg", ("presion", "PAS_media")),
    "PAD": ("PAD media", "mmHg", ("presion", "PAD_media")),
    "PAM": ("PAM media", "mmHg", ("presion", "PAM_media")),
    "FC_pulso": ("FC de pulso media", "lpm", ("presion", "FC_pulso_media")),
}
MIN_SUBJECTS = 5


def program_value(results: dict, rid: str, parameter: str, signal: str | None = None):
    """Valor de Señalidor para un registro y parámetro (del resultado de ese registro; nunca de otro)."""
    if parameter not in PARAMETERS:
        return None
    kind, key = PARAMETERS[parameter][2]
    sec = {"ecg": "ecg_por_registro", "hrv": "ecg_por_registro", "presion": "presion_por_senal"}[kind]
    for r in (results.get(sec) or {}).values():
        if not isinstance(r, dict) or r.get("recording_id") != rid:
            continue
        if signal and r.get("senal") != signal:
            continue
        src = r.get("hrv") if kind == "hrv" else r.get("resumen")
        v = (src or {}).get(key)
        if isinstance(v, (int, float)) and math.isfinite(v):
            return float(v)
    return None


def row_differences(row: dict) -> dict:
    m, p = row.get("manual"), row.get("programa")
    out = {"diferencia": None, "diferencia_abs": None, "error_pct": None}
    if isinstance(m, (int, float)) and isinstance(p, (int, float)):
        d = p - m
        out.update(diferencia=d, diferencia_abs=abs(d), error_pct=(100.0 * d / m) if m != 0 else None)
    return out


def _t975(df: int) -> float:
    from scipy import stats
    return float(stats.t.ppf(0.975, df)) if df > 0 else float("nan")


def agreement(rows: list[dict]) -> list[dict]:
    """Estadística por (parámetro, especie, unidad). rows: registro_id, sujeto, especie, parametro, unidad, manual,
    programa. Devuelve una fila por grupo con n, sesgos, DE, límites, IC y avisos."""
    from ..validation.concordance import repeated_measures_loa
    groups = {}
    for r in rows:
        dd = row_differences(r)
        if dd["diferencia"] is None:
            continue
        k = (r.get("parametro"), (r.get("especie") or "no indicada"), r.get("unidad") or "")
        groups.setdefault(k, []).append({**r, **dd})
    out = []
    for (par, sp, unit), items in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        d = np.array([x["diferencia"] for x in items], dtype=float)
        subj = np.array([str(x.get("sujeto") or x.get("registro_id")) for x in items])
        n_subj = len(set(subj))
        means = {s: float(np.mean(d[subj == s])) for s in set(subj)}
        sm = np.array(list(means.values()))
        res = {"parametro": par, "etiqueta": PARAMETERS.get(par, (par,))[0], "especie": sp, "unidad": unit,
               "n_registros": len(items), "n_sujetos": n_subj, "sesgo_por_registro": float(np.mean(d)),
               "sesgo_por_sujeto": float(np.mean(sm)),
               "media_dif_abs": float(np.mean(np.abs(d))),
               "media_error_pct": (float(np.mean([x["error_pct"] for x in items if x["error_pct"] is not None]))
                                   if any(x["error_pct"] is not None for x in items) else None)}
        warns = []
        if n_subj < len(items):
            loa = repeated_measures_loa(d, subj)
            if loa.get("estimable"):
                res.update(metodo="Bland y Altman 2007, medidas repetidas por sujeto", de=loa["de_total_ms"],
                           loa_inferior=loa["lim_inf_ms"], loa_superior=loa["lim_sup_ms"], ic_sesgo=None)
            else:
                res.update(metodo="Bland y Altman 2007 (no estimable)", de=None, loa_inferior=None, loa_superior=None,
                           ic_sesgo=None)
                warns.append(loa.get("motivo", "límites no estimables"))
            warns.append(f"{len(items)} registros de {n_subj} sujetos: el sesgo por sujeto pesa a cada sujeto igual; "
                         "los registros no se tratan como independientes")
        elif d.size < 2:
            # 1.2.1: con un solo par no hay dispersión; antes salían «nan» en la tabla y el gráfico fallaba
            res.update(metodo="Bland y Altman clásico (un solo par: sin límites)", de=None, loa_inferior=None,
                       loa_superior=None, ic_sesgo=None, ic_loa_inferior=None, ic_loa_superior=None)
            warns.append("un solo par: no hay dispersión, ni límites de acuerdo")
        else:
            sd = float(np.std(d, ddof=1))
            t = _t975(d.size - 1)
            se_b = sd / math.sqrt(d.size) if d.size > 1 else float("nan")
            se_l = math.sqrt(3.0 * sd ** 2 / d.size) if d.size > 1 else float("nan")
            lo, hi = res["sesgo_por_registro"] - 1.96 * sd, res["sesgo_por_registro"] + 1.96 * sd
            res.update(metodo="Bland y Altman clásico (un registro por sujeto)", de=sd, loa_inferior=lo,
                       loa_superior=hi,
                       ic_sesgo=(res["sesgo_por_registro"] - t * se_b, res["sesgo_por_registro"] + t * se_b),
                       ic_loa_inferior=(lo - t * se_l, lo + t * se_l), ic_loa_superior=(hi - t * se_l, hi + t * se_l))
        if n_subj < MIN_SUBJECTS:
            warns.append(f"solo {n_subj} sujeto(s) (< {MIN_SUBJECTS}): límites de acuerdo orientativos")
        res["avisos"] = "; ".join(warns)
        res["pares"] = [{"registro_id": x.get("registro_id"), "sujeto": x.get("sujeto"),
                         "media": (x["manual"] + x["programa"]) / 2.0, "diferencia": x["diferencia"]} for x in items]
        out.append(res)
    return out


CSV_COLUMNS = ("registro_id", "registro", "sujeto", "especie", "parametro", "unidad", "manual", "programa")


def read_manual_csv(path: str) -> list[dict]:
    """CSV con las columnas de CSV_COLUMNS (separador «,» o «;», decimal «.» o «,»). Celdas vacías = sin medir."""
    import csv
    with open(path, encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    sep = ";" if text.count(";") > text.count(",") else ","
    rows = []
    for r in csv.DictReader(text.splitlines(), delimiter=sep):
        row = {k: (r.get(k) or "").strip() for k in CSV_COLUMNS}
        for k in ("manual", "programa"):
            v = row[k].replace(",", ".") if sep == ";" else row[k]
            try:
                row[k] = float(v) if v not in ("", "NM", "nm") else None
            except ValueError:
                row[k] = None
        rows.append(row)
    return rows


def write_template(path: str, rows: list[dict]) -> str:
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLUMNS)
        for r in rows:
            w.writerow(["" if r.get(k) is None else r.get(k) for k in CSV_COLUMNS])
    return path
