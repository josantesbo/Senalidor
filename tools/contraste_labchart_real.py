"""Contraste de la aplicación con exportaciones REALES de LabChart y con las hojas Excel del laboratorio.

Uso: python tools/contraste_labchart_real.py CARPETA_CON_TXT_Y_XLSX [SALIDA.md]

- No modifica los archivos; trabaja sobre copias de trabajo ya extraídas.
- Empareja exportaciones de un mismo registro SOLO por metadatos: intervalo de muestreo,
  fecha/hora de ExcelDateTime (±1 s) y solapamiento temporal. El nombre del archivo no se usa.
- Los TXT duplicados (mismo SHA-256) se cuentan una vez.
- Clasificación: «concordante dentro de la resolución de exportación», «discrepante»,
  «no comparable» (falta información) o «coincidencia sin correspondencia confirmada».
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import sys
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis.compare import compare_signals  # noqa: E402
from efanalyzer.dsp.transforms import integral, lsq_slope  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402

UNIT_KIND = {"mV": "senal", "mV/s": "derivada", "mV.s": "integral", "mV·s": "integral"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def load_exports(folder):
    out, seen = [], {}
    for p in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        h = sha256(p)
        name = os.path.basename(p)
        if h in seen:
            seen[h]["duplicados"].append(name)
            continue
        raw = I.read_table(p)
        meta = raw.metadata
        unit = (meta.get("Range") or [""])[0].split()[-1] if meta.get("Range") else ""
        edt = (meta.get("ExcelDateTime") or ["", ""])
        try:
            when = datetime.strptime(edt[1], "%d/%m/%Y %H:%M:%S.%f")
        except (ValueError, IndexError):
            when = None
        stem = os.path.splitext(name)[0]
        b = raw.blocks[0].data
        dt = float(meta["Interval"][0].split()[0])
        e = {"archivo": name, "sha256": h, "duplicados": [], "titulo": stem, "canal": meta["ChannelTitle"][0],
             "unidad": unit, "tipo": UNIT_KIND.get(unit, "desconocido"), "dt": dt, "fecha": when,
             "k": np.round(b[:, 0] / dt).astype(np.int64), "t": b[:, 0], "y": b[:, 1],
             "comentarios": [c[1] for c in raw.blocks[0].comments], "decimales": decimals(p)}
        seen[h] = e
        out.append(e)
    return out


def decimals(path):
    """Número de decimales de los valores exportados (2.ª columna)."""
    d = 0
    num = re.compile(r"^-?\d+(\.\d+)?$")
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            parts = ln.strip().split("\t")
            # solo filas de datos: tiempo y valor numéricos simples (la cabecera tiene «Clave=»)
            if len(parts) >= 2 and num.match(parts[0]) and num.match(parts[1]) and "." in parts[1]:
                d = max(d, len(parts[1].split(".")[1]))
    return d


def group_records(exports):
    groups = []
    for e in exports:
        for g in groups:
            r = g[0]
            # solo metadatos: el nombre del archivo NO interviene en el emparejamiento
            same = (abs(r["dt"] - e["dt"]) < 1e-12 and r["fecha"] and e["fecha"]
                    and abs((r["fecha"] - e["fecha"]).total_seconds()) <= 1.0
                    and min(r["k"][-1], e["k"][-1]) > max(r["k"][0], e["k"][0]))
            if same:
                g.append(e)
                break
        else:
            groups.append([e])
    for g in groups:  # título del grupo = prefijo común de los nombres (solo para mostrar y cruzar con Excel)
        names = [e["titulo"] for e in g]
        pre = os.path.commonprefix(names)
        if len(names) > 1 and any(len(n) > len(pre) and n[len(pre)] != " " for n in names):
            pre = pre[: pre.rfind(" ")] if " " in pre else pre  # no cortar a mitad de palabra
        pre = pre.rstrip(" _-.(")
        for e in g:
            e["grupo"] = pre or g[0]["grupo"]
    return groups


def common(a, b):
    ka = dict(zip(a["k"], a["y"]))
    kb = dict(zip(b["k"], b["y"]))
    ks = sorted(set(ka) & set(kb))
    return ks, np.array([ka[k] for k in ks]), np.array([kb[k] for k in ks])


def derivative_contrast(sig, der):
    """Derivada de LabChart vs pendiente LSQ (ventanas 3–11) del canal de señal exportado."""
    rows = []
    q = 10.0 ** (-sig["decimales"])
    for w in (3, 5, 7, 9, 11):
        d = lsq_slope(sig["y"], 1 / sig["dt"], w)
        h = w // 2
        mine = {k: v for k, v in zip(sig["k"][h:-h], d[h:-h])}  # solo puntos con ventana completa
        ks = sorted(set(mine) & set(der["k"]))
        ref = dict(zip(der["k"], der["y"]))
        a = np.array([ref[k] for k in ks])
        b = np.array([mine[k] for k in ks])
        m = compare_signals(a, b, max_lag=3)
        bound = q / 2 * (sum(abs(j) for j in range(-h, h + 1)) / sum(j * j for j in range(-h, h + 1))) / sig["dt"]
        bound += 10.0 ** (-der["decimales"]) / 2
        rows.append({"ventana": w, "n": len(ks), "r": m["correlacion"], "desfase": m["desfase_muestras"],
                     "rms": m["error_rms"], "max_abs": m["error_max_abs"], "cota_redondeo": bound,
                     "max_ref": float(a.max()), "max_calc": float(b.max()),
                     "estado": "concordante dentro de la resolución de exportación"
                     if m["error_max_abs"] <= bound and m["desfase_muestras"] == 0 else "discrepante"})
    return rows


def integral_contrast(sig, itg):
    """Integral de LabChart vs Σ x·dt (rectángulo) y trapecio, alineando en la 1.ª muestra común.

    Si el canal integral vuelve a 0 en un cruce por cero ascendente de la señal, se compara desde ahí
    con reinicio por ciclo. Se compara el INCREMENTO desde la muestra de alineación (el valor absoluto
    acumulado antes de la exportación es desconocido)."""
    ks, x, g = common(sig, itg)
    fs = 1 / sig["dt"]
    resets = [i for i in range(1, len(ks)) if g[i] == 0.0 and x[i] > 0 >= x[i - 1]]
    start = resets[0] if resets else 0
    xs, gs = x[start:], g[start:]
    out = []
    for rule in ("rectangulo", "trapecio"):
        mode = "cada_ciclo" if resets else "ninguno"
        y = integral(xs, fs, rule=rule, reset=mode)
        if resets:
            calc, ref = y, gs
        else:
            calc, ref = y - y[0], gs - gs[0]
        err = np.abs(calc - ref)
        q = 10.0 ** (-itg["decimales"])
        bound = q if not resets else q / 2  # incremento: dos redondeos; con reinicio, uno
        bound += len(xs) * (10.0 ** (-sig["decimales"]) / 2) * sig["dt"]
        out.append({"regla": rule, "reinicio_detectado": bool(resets), "n": len(xs), "max_abs": float(err.max()),
                    "cota_redondeo": bound, "ref_rango": float(ref.max() - ref.min()),
                    "estado": "concordante dentro de la resolución de exportación" if err.max() <= bound
                    else "discrepante"})
    return out


# ------------------------------------------------------------------ Excel
COLS = {"amplitud": "CDE", "duracion": "HIJ", "vel_despolarizacion": "MNO", "vel_repolarizacion": "RST",
        "area": "WXY"}


def excel_references(folder):
    import openpyxl
    refs = []
    for p in sorted(glob.glob(os.path.join(folder, "*.xlsx"))):
        wb = openpyxl.load_workbook(p, data_only=True)
        for ws in wb.worksheets:
            volt = None
            for r in range(1, ws.max_row + 1):
                c, d, e = (ws[f"{col}{r}"].value for col in "CDE")
                if c == 1 and d == 2 and e == 3:  # fila de encabezado de un bloque
                    volt = None
                    for col in "AB":
                        v = ws[f"{col}{r}"].value
                        if isinstance(v, (int, float)):
                            volt = float(v)
                        elif isinstance(v, str) and re.match(r"^\s*\d+(\.\d+)?\s*[vV]\s*$", v):
                            volt = float(re.sub(r"[^\d.]", "", v))
                    continue
                a = ws[f"A{r}"].value
                if not isinstance(a, str) or not a.strip():
                    continue
                vals = {}
                for k, cols in COLS.items():
                    vv = [ws[f"{col}{r}"].value for col in cols]
                    if all(isinstance(v, (int, float)) for v in vv):
                        vals[k] = [float(v) for v in vv]
                if vals:
                    refs.append({"libro": os.path.basename(p), "hoja": ws.title, "fila": r, "registro": a.strip(),
                                 "voltaje": volt, "filtro": ws[f"B{r}"].value, **vals})
    return refs


def candidate_measures(group):
    sig = next((e for e in group if e["tipo"] == "senal"), None)
    der = next((e for e in group if e["tipo"] == "derivada"), None)
    c = {}
    if sig is not None:
        y = sig["y"]
        c["amplitud: máx − mín de la selección exportada"] = float(y.max() - y.min())
        c["amplitud: máx − primer valor"] = float(y.max() - y[0])
        c["área: Σ x·dt de la selección (Integral)"] = float(y.sum() * sig["dt"])
        c["área: relativa al mínimo"] = float((y - y.min()).sum() * sig["dt"])
        c["área: relativa al inicio"] = float((y - y[0]).sum() * sig["dt"])
        lin = np.linspace(y[0], y[-1], y.size)
        c["área: relativa a recta entre extremos"] = float((y - lin).sum() * sig["dt"])
        d = lsq_slope(y, 1 / sig["dt"], 3)[1:-1]
        c["vel. despolarización: máx. pendiente LSQ-3 (app)"] = float(d.max())
        c["vel. repolarización: mín. pendiente LSQ-3 (app)"] = float(d.min())
    if der is not None:
        c["vel. despolarización: máx. canal derivada LabChart"] = float(der["y"].max())
        c["vel. repolarización: mín. canal derivada LabChart"] = float(der["y"].min())
    return sig, c


def kind_of(label):
    return ("amplitud" if label.startswith("amplitud") else "area" if label.startswith("área")
            else "vel_despolarizacion" if "despolarización" in label else "vel_repolarizacion")


CRITERIA = [
    ("basal = media de los primeros 1 ms; duración |x−b| > 3·DE", dict(base_ms=1.0, method="umbral_de", k=3)),
    ("basal = media de los primeros 2 ms; duración |x−b| > 3·DE", dict(base_ms=2.0, method="umbral_de", k=3)),
    ("basal = media de los primeros 2 ms; duración |x−b| > 5·DE", dict(base_ms=2.0, method="umbral_de", k=5)),
    ("basal = primeros 2 ms; duración |x−b| > 10 % del pico", dict(base_ms=2.0, method="porcentaje_pico", pct=10)),
    ("basal = primeros 2 ms; duración |x−b| > 50 % del pico", dict(base_ms=2.0, method="porcentaje_pico", pct=50)),
    ("sin basal; ventana completa", dict(base_ms=0.0, method="ventana")),
]


def criteria_table(groups):
    from efanalyzer.analysis import evoked as E
    L = []
    for g in groups:
        sig = next((e for e in g if e["tipo"] == "senal"), None)
        if sig is None:
            continue
        fs = 1 / sig["dt"]
        t0 = float(sig["t"][0])
        dur_ms = (sig["y"].size - 1) * sig["dt"] * 1000
        L += [f"### {g[0]['grupo']} ({sig['archivo']})", "",
              "| Criterio | Basal (mV) | Pico + (mV) | Pico − (mV) | Pico a pico (mV) | Latencia pico + (ms) | "
              "Duración (ms) | Área neta (mV·ms) | Área absoluta (mV·ms) | Vel. despol. (mV/s) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for label, c in CRITERIA:
            # una muestra hacia dentro en cada extremo: la pendiente de 3 puntos necesita vecinos
            cfg = E.EvokedConfig(win_start_ms=sig["dt"] * 1000, win_end_ms=dur_ms - sig["dt"] * 1000,
                                 baseline_mode="region" if c["base_ms"] else "ninguna",
                                 base_region=(t0, t0 + c["base_ms"] / 1000) if c["base_ms"] else None,
                                 duration_method=c["method"], k_sd=c.get("k", 3), pct_peak=c.get("pct", 10),
                                 min_run_ms=0.3)
            r = E.measure_response(sig["y"], fs, t0, t0, cfg, "mV")

            def v(k, f="{:.4g}"):
                m = r.get(k)
                if not isinstance(m, dict) or m.get("valor") is None:
                    return "no disp."
                return f.format(m["valor"]) + ("*" if m.get("estado") == "pendiente_revision" else "")
            L.append(f"| {label} | {v('basal')} | {v('pico_positivo')} | {v('pico_negativo')} | {v('pico_a_pico')} | "
                     f"{v('latencia_pico_positivo')} | {v('duracion_respuesta')} | {v('area_neta')} | "
                     f"{v('area_absoluta')} | {v('velocidad_despolarizacion')} |")
        L += ["", "«*» = pendiente de revisión (por ejemplo, la respuesta sigue por encima del umbral al final del "
              "extracto). «no disp.» = no se cumple el criterio.", ""]
    return L


def main(folder, out_md):
    exports = load_exports(folder)
    groups = group_records(exports)
    refs = excel_references(folder)
    L = ["# Contraste con exportaciones reales de LabChart y hojas del laboratorio", "",
         f"Generado {datetime.now().isoformat(timespec='seconds')} · Señalidor {__version__} · "
         f"`tools/contraste_labchart_real.py`. Los datos experimentales no se incluyen en el repositorio; "
         "se identifican por SHA-256.", "",
         "## 1. Exportaciones TXT", "",
         "| Archivo | Título | Canal | Unidad | Tipo inferido por unidad | dt (s) | Inicio (s) | Muestras | Decimales | "
         "ExcelDateTime | Comentarios | SHA-256 | Duplicados |", "|---|---|---|---|---|---:|---:|---:|---:|---|---|---|---|"]
    for e in exports:
        L.append(f"| {e['archivo']} | {e['titulo']} | {e['canal']} | {e['unidad']} | {e['tipo']} | {e['dt']:g} | "
                 f"{e['t'][0]:.4f} | {e['y'].size} | {e['decimales']} | {e['fecha']} | "
                 f"{'; '.join(e['comentarios']) or '—'} | `{e['sha256'][:12]}…` | {', '.join(e['duplicados']) or '—'} |")
    L += ["", "## 2. Agrupación por registro", "",
          "Criterios (solo metadatos, sin usar el nombre del archivo): mismo intervalo de muestreo, ExcelDateTime a "
          "±1 s y solapamiento temporal. El título mostrado es el prefijo común de los nombres.", ""]
    for g in groups:
        L.append(f"- **{g[0]['grupo']}** ({g[0]['fecha']}): " + ", ".join(f"{e['canal']} [{e['unidad']}]" for e in g))
    L += ["", "## 3. Derivada: canal de LabChart frente a la pendiente por mínimos cuadrados del canal de señal", "",
          "La cota incluye el redondeo de ambas exportaciones. «Desfase» = muestras de desplazamiento con máxima "
          "correlación.", "",
          "| Registro | Ventana | n | r | Desfase | RMS (mV/s) | Máx. error (mV/s) | Cota redondeo | Máx. ref | Máx. calc | "
          "Estado |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    results = {"derivada": {}, "integral": {}, "excel": []}
    for g in groups:
        sig = next((e for e in g if e["tipo"] == "senal"), None)
        der = next((e for e in g if e["tipo"] == "derivada"), None)
        if der is not None and sig is None:
            L.append(f"| {g[0]['grupo']} | — | — | — | — | — | — | — | — | — | no comparable: no hay exportación del "
                     "canal de señal del mismo registro y momento |")
            continue
        if der is None or sig is None:
            continue
        rows = derivative_contrast(sig, der)
        results["derivada"][g[0]["grupo"]] = rows
        for r in rows:
            L.append(f"| {g[0]['grupo']} | {r['ventana']} | {r['n']} | {r['r']:.6f} | {r['desfase']} | {r['rms']:.2f} | "
                     f"{r['max_abs']:.2f} | {r['cota_redondeo']:.2f} | {r['max_ref']:.2f} | {r['max_calc']:.2f} | "
                     f"{r['estado']} |")
    L += ["", "## 4. Integral: canal de LabChart frente a la integral de la app", "",
          "| Registro | Regla | Reinicio por ciclo detectado | n | Máx. error (mV·s) | Cota redondeo | Rango ref | Estado |",
          "|---|---|---|---:|---:|---:|---:|---|"]
    for g in groups:
        sig = next((e for e in g if e["tipo"] == "senal"), None)
        itg = next((e for e in g if e["tipo"] == "integral"), None)
        if itg is not None and sig is None:
            L.append(f"| {g[0]['grupo']} | — | — | — | — | — | — | no comparable: falta el canal de señal |")
            continue
        if itg is None or sig is None:
            continue
        rows = integral_contrast(sig, itg)
        results["integral"][g[0]["grupo"]] = rows
        for r in rows:
            L.append(f"| {g[0]['grupo']} | {r['regla']} | {'sí' if r['reinicio_detectado'] else 'no'} | {r['n']} | "
                     f"{r['max_abs']:.5f} | {r['cota_redondeo']:.5f} | {r['ref_rango']:.4f} | {r['estado']} |")
    L += ["", "## 5. Hojas Excel frente a la selección exportada", "",
          "Las hojas contienen valores tecleados por triplicado (sin fórmulas que enlacen a los datos) y no indican "
          "qué eventos ni qué límites se usaron. Cada TXT contiene un solo evento. Por eso no se puede afirmar "
          "que el evento exportado sea una de las tres réplicas: solo se informa si algún valor coincide dentro "
          "del redondeo, como coincidencia sin correspondencia confirmada.", ""]
    for g in groups:
        sig, cands = candidate_measures(g)
        if not cands:
            continue
        title = g[0]["grupo"]
        comments = sorted({c for e in g for c in e["comentarios"]})
        volt = None
        for c in comments:
            m = re.search(r"(\d+(?:\.\d+)?)\s*v\b", c, re.I)
            if m:
                volt = float(m.group(1))
        # fila Excel aplicable: su nombre es igual al título del grupo o el título empieza por él
        # seguido de un espacio; si varias filas distintas cumplen, se descarta por ambigüedad
        names = {r["registro"].strip() for r in refs}
        cand = sorted({n for n in names if title == n or title.startswith(n + " ")}, key=len)
        basis = "nombre idéntico" if title in cand else ("el nombre del archivo empieza por el de la fila"
                                                          if len(cand) == 1 else "")
        matches = [r for r in refs if r["registro"].strip() == cand[0]] if len(cand) == 1 or title in cand else []
        if len(cand) > 1 and title not in cand:
            basis = f"ambiguo ({len(cand)} filas posibles): no se compara"
        L.append(f"### {title}")
        L.append(f"Comentarios: {', '.join(comments) or '—'} · voltaje identificado en comentario: "
                 f"{volt if volt is not None else 'no'} · filas Excel aplicables: {len(matches)} ({basis or 'ninguna'})")
        if not matches:
            L.append("\nSin fila de Excel aplicable: no comparable.\n")
            continue
        L += ["", "| Medida candidata (app) | Valor | Hoja/fila | Voltaje | Réplicas Excel | Diferencia mínima | Clasificación |",
              "|---|---:|---|---:|---|---:|---|"]
        for label, val in cands.items():
            k = kind_of(label)
            for r in matches:
                if volt is not None and r["voltaje"] is not None and r["voltaje"] != volt:
                    continue
                if k not in r:
                    continue
                reps = r[k]
                diffs = [abs(val - v) for v in reps]
                j = int(np.argmin(diffs))
                tol = 0.01 if k == "amplitud" else (15.625 + 0.01 if k.startswith("vel") else 0.0002)
                cls = ("coincidencia sin correspondencia confirmada (réplica %d)" % (j + 1)) if diffs[j] <= tol \
                    else "sin coincidencia"
                L.append(f"| {label} | {val:.6g} | {r['hoja']}/{r['fila']} | {r['voltaje']} | "
                         f"{', '.join(f'{v:.6g}' for v in reps)} | {diffs[j]:.6g} | {cls} |")
                results["excel"].append({"registro": title, "medida": label, "valor": val, "hoja": r["hoja"],
                                         "fila": r["fila"], "voltaje": r["voltaje"], "replicas": reps,
                                         "dif_min": diffs[j], "clasificacion": cls})
        L.append("\nDuración: no comparable (el criterio de duración usado en la hoja no está documentado).\n")
    L += ["## 6. Medición de la app sobre las respuestas reales con distintos criterios", "",
          "Cada exportación contiene un solo evento y ningún canal de estímulo, así que el «evento» se fija en el "
          "primer instante del extracto y la ventana de respuesta abarca todo el extracto. La basal se toma de "
          "los primeros milisegundos (antes de la deflexión). Sirve para ver cuánto dependen las medidas del "
          "criterio, no para validarlas.", ""]
    L += criteria_table(groups)
    L += ["## 7. Registros de las hojas sin exportación de datos", "",
          f"{len({r['registro'] for r in refs})} registros distintos en las hojas; solo los listados arriba tienen "
          "exportación TXT. Los .adicht no se pudieron leer (ver informe N01-B).", ""]
    with open(out_md, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.splitext(out_md)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1, default=str)
    print("\n".join(L))
    return results


if __name__ == "__main__":
    folder = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "CONTRASTE_LABCHART.md")
    main(folder, out)
