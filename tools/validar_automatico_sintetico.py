"""Ejecuta el análisis automático por lotes sobre datos_sinteticos/ y compara cada resultado con la solución
conocida (SINTETICO_soluciones.json). Escribe docs/VALIDACION_AUTOMATICO_SINTETICO.md.

Uso: python tools/validar_automatico_sintetico.py [carpeta_salida]
Comparación: eventos (detectados / esperados, emparejados a ±1 ms), pico positivo, pico negativo y pico a pico por
evento; ECG: R detectados frente a los R del modelo (±2 ms), FC media frente a la nominal.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="sen_val_")
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="sen_val_local_")

import numpy as np  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from efanalyzer import __version__  # noqa: E402
from efanalyzer.gui.automation import run_batch  # noqa: E402
from efanalyzer.io import project_io as P  # noqa: E402


def match(found, truth, tol):
    found = np.asarray(sorted(found))
    pairs, used = [], set()
    for t in truth:
        if found.size == 0:
            continue
        i = int(np.argmin(np.abs(found - t)))
        if abs(found[i] - t) <= tol and i not in used:
            used.add(i)
            pairs.append((t, i))
    return pairs, len(found) - len(used)


FAILS = []


def evo_row(lines, name, rows, ev_truth, primary):
    t_found = [r["t_evento_s"]["valor"] for r in rows]
    pairs, extra = match(t_found, [e["t_evento_s"] for e in ev_truth], 0.001)
    errs = {"pico_positivo": [], "pico_negativo": [], "pico_a_pico": []}
    for tt, i in pairs:
        e = next(x for x in ev_truth if abs(x["t_evento_s"] - tt) < 1e-9)
        for k in errs:
            v = (rows[i].get(k) or {}).get("valor")
            if v is not None and k in e:
                errs[k].append(abs(v - e[k]))
    fmt = lambda v: f"{max(v):.3g}" if v else "—"  # noqa: E731
    lines.append(f"| {name} | {len(pairs)} / {len(ev_truth)} | {extra} | {fmt(errs['pico_positivo'])} | "
                 f"{fmt(errs['pico_negativo'])} | {fmt(errs['pico_a_pico'])} |")
    if primary and (len(pairs) != len(ev_truth) or extra > 0):
        FAILS.append(name)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="sen_val_lote_")
    data = os.path.join(ROOT, "datos_sinteticos")
    sol = json.load(open(os.path.join(data, "SINTETICO_soluciones.json"), encoding="utf-8"))
    s = run_batch([data], out)
    lines = ["# Validación sintética del análisis automático",
             "",
             f"Generado por `tools/validar_automatico_sintetico.py` con Señalidor {__version__}. Lote sin perfil ni tabla "
             "de diseño sobre `datos_sinteticos/`, comparado con `SINTETICO_soluciones.json`. Son señales sintéticas: "
             "demuestran que la cadena automática recupera valores construidos, no que sea válida en registros reales.",
             "",
             "## Evocados",
             "",
             "| Archivo | Eventos detectados / esperados | Falsos | Error máx. pico + | Error máx. pico − | Error máx. pico a pico |",
             "|---|---|---|---|---|---|"]
    ecg_lines = ["", "## ECG", "", "| Archivo | R emparejados / esperados (±2 ms) | R de más | FC media (lpm) | FC nominal |",
                 "|---|---|---|---|---|"]
    curve_lines = ["", "## Curva entrada-salida y periodos", "",
                   "| Archivo | I50 (V) medido / construido | k (V) medido / construido | 2.º periodo, % del 1.º (todas las intensidades) | ídem, intensidad mayor | FC por periodo (lpm) medida / construida |",
                   "|---|---|---|---|---|---|"]
    pair_lines = ["", "## Pares de pulsos", "", "| Archivo | Pares detectados / construidos | Intervalo (ms) medido / construido | P2/P1 medido / construido |",
                  "|---|---|---|---|"]
    fails = 0
    for a in s["archivos"]:
        name = os.path.basename(a["archivo"])
        if not a["ok"]:
            lines.append(f"| {name} | error: {a.get('error')} | | | | |")
            fails += 1
            continue
        truth = sol.get(name)
        if truth is None:
            continue
        p = P.load_project(a["proyecto"])
        ev_truth = truth if isinstance(truth, list) else (truth.get("eventos") if isinstance(truth, dict) else None)
        if ev_truth:
            per = p.results.get("evocados_por_senal") or {}
            if not per:
                lines.append(f"| {name} | sin canal de estímulo ni comentarios: no medible automáticamente (esperado) | | | | |")
                continue
            for res in per.values():
                # la solución describe el canal «Respuesta» (y su derivado con notch); otros canales no tienen solución
                if not res.get("senal", "").startswith(("Respuesta [", "Respuesta · ")):
                    continue
                rows = res["filas"]
                label = name + (" · notch automático" if "notch" in res.get("senal", "") else "")
                evo_row(lines, label, rows, ev_truth, "notch" not in res.get("senal", ""))
        if isinstance(truth, dict) and "pares" in truth:
            ser = p.results.get("series") or {}
            ev = next((e for e in ser.values() if e["tipo"] == "evocados" and e["senal"].startswith("Respuesta")), {})
            tr = ev.get("trenes") or {}
            r21 = (tr.get("relacion_pares") or {}).get("valor")
            pr = truth["pares"]
            pair_lines.append(f"| {name} | {tr.get('n_trenes', '—')} / {pr['n_pares']} | "
                              f"{tr.get('intervalo_ms', float('nan')):.3g} / {pr['intervalo_ms']:g} | "
                              f"{r21 if r21 is None else round(r21, 3)} / {pr['P2_P1']:g} |")
            fails += not (r21 is not None and abs(r21 - pr["P2_P1"]) <= 0.05 and tr.get("n_trenes") == pr["n_pares"])
            continue
        if isinstance(truth, dict) and "curva" in truth:
            ser = p.results.get("series") or {}
            ev = next((e for e in ser.values() if e["tipo"] == "evocados" and e["senal"].startswith("Respuesta")), {})
            ec = next((e for e in ser.values() if e["tipo"] == "ecg"), {})
            fit = (ev.get("entrada_salida") or {}).get("ajuste") or {}
            i50, k = (fit.get("I50") or {}).get("valor"), (fit.get("k") or {}).get("valor")
            per = ev.get("periodos") or []
            pct = per[1]["medidas"]["pico_a_pico"].get("pct_referencia") if len(per) > 1 else None
            top = list((ev.get("periodos_por_condicion") or {}).values())
            pct_top = top[-1][1]["medidas"]["pico_a_pico"].get("pct_referencia") if top and len(top[-1]) > 1 else None
            fc = [x["medidas"]["FC"]["media"] for x in (ec.get("periodos") or [])]
            c, pr = truth["curva"], truth["periodos"]
            f2 = lambda v: f"{v:.3g}" if v is not None else "—"  # noqa: E731
            curve_lines.append(f"| {name} | {f2(i50)} / {c['I50_V']:g} | {f2(k)} / {c['k_V']:g} | {f2(pct)} | {f2(pct_top)} (construido "
                               f"{100 * pr['respuesta_relativa']:g}) | {' → '.join(f2(x) for x in fc)} / "
                               f"{pr['fc_lpm_antes']:g} → {pr['fc_lpm_despues']:g} |")
            ok = (i50 is not None and abs(i50 - c["I50_V"]) <= 0.1 and k is not None and abs(k - c["k_V"]) <= 0.1
                  and pct_top is not None and abs(pct_top - 100 * pr["respuesta_relativa"]) <= 3 and len(fc) == 2
                  and abs(fc[0] - pr["fc_lpm_antes"]) <= 5 and abs(fc[1] - pr["fc_lpm_despues"]) <= 5)
            fails += not ok
            continue
        ecg_truth = truth if isinstance(truth, dict) and "r_times_s" in truth else (
            truth.get("ecg") if isinstance(truth, dict) else None)
        if ecg_truth:
            res = next(iter((p.results.get("ecg_por_registro") or {}).values()), None)
            rows = res["filas"] if res else []
            t0 = p.recordings[0].t0
            t_found = [r["t_R"]["valor"] - t0 for r in rows]
            pairs, extra = match(t_found, ecg_truth["r_times_s"], 0.002)
            hr = (res or {}).get("resumen", {}).get("fc_media_lpm")
            lines_ecg = (f"| {name} | {len(pairs)} / {len(ecg_truth['r_times_s'])} | {extra} | "
                         f"{hr:.1f} | {ecg_truth['hr_nominal_bpm']:g} |" if hr else f"| {name} | sin R | | | |")
            ecg_lines.append(lines_ecg)
            fails += (len(pairs) != len(ecg_truth["r_times_s"])) + (extra > 0)
    lines += ecg_lines + pair_lines + curve_lines + ["", "Sobre todas las intensidades el porcentaje queda por encima del construido: en "
                                        "las intensidades sin respuesta el pico a pico es ruido, que el «fármaco» no "
                                        "reduce. El efecto se lee en cada intensidad (tabla «periodos» por condición)."]
    fails += len(FAILS)
    lines += ["", f"Resultado: {'sin discrepancias' if fails == 0 else f'{fails} discrepancias'} en la detección.",
              "", "Con interferencia de red el programa mide además un canal con notch automático (fila «notch "
              "automático»); el error del original refleja la interferencia de 0,2 mV construida en esa señal.", ""]
    path = os.path.join(ROOT, "docs", "VALIDACION_AUTOMATICO_SINTETICO.md")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print("\n".join(lines))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
