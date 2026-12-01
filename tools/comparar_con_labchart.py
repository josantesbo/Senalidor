"""Compara un canal calculado por LabChart (exportado a texto) con la transformación de este programa.

Ejemplos:
  python tools/comparar_con_labchart.py registro.txt --original "Channel 1" --labchart "Channel 3" \
      --op derivada --params "{\"method\": \"central\"}"
  # barrido de un parámetro desconocido (p. ej. ventana de suavizado de SmoothSec):
  python tools/comparar_con_labchart.py registro.txt --original "Channel 1" --labchart "Channel 2" \
      --op suavizado --barrer window_ms=1,2,5,10,20 --params "{\"method\": \"media_movil\"}"

El archivo no se modifica. El resultado se imprime y, con --salida, se escribe en Markdown.
Un buen acuerdo (correlación ≈ 1, error relativo pequeño, desfase 0, pendiente ≈ 1) en un registro
NO prueba equivalencia general; documente el registro y los parámetros usados.
"""
import argparse
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from efanalyzer.analysis.compare import compare_signals  # noqa: E402
from efanalyzer.dsp.transforms import OPERATIONS, apply_operations, default_params  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402


def channel(rec, name):
    for c in rec.channels:
        if c.name == name:
            return c
    raise SystemExit(f"Canal no encontrado: {name!r}. Disponibles: {[c.name for c in rec.channels]}")


def run(path, original, labchart, op, params, sweep=None, max_lag=20, edge_s=0.0, block=0):
    recs = I.import_file(path)
    rec = recs[block]
    src, ref = channel(rec, original), channel(rec, labchart)
    base = default_params(op)
    base.update(params or {})
    edge = int(round(edge_s * rec.fs))
    rows = []
    values = [None]
    pname = None
    if sweep:
        pname, vals = sweep.split("=", 1)
        values = [float(v) for v in vals.split(",")]
    for v in values:
        p = dict(base)
        if pname:
            p[pname] = v
        y, unit = apply_operations(src.data, rec.fs, [(op, p)], src.unit, rec.t0)
        m = compare_signals(ref.data, y, max_lag=max_lag, edge=edge)
        rows.append((p, unit, m))
    return rec, src, ref, rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivo")
    ap.add_argument("--original", required=True)
    ap.add_argument("--labchart", required=True)
    ap.add_argument("--op", required=True, choices=sorted(OPERATIONS))
    ap.add_argument("--params", default="{}")
    ap.add_argument("--barrer", default=None, help="parametro=v1,v2,...")
    ap.add_argument("--max-desfase", type=int, default=20)
    ap.add_argument("--borde-s", type=float, default=0.0, help="segundos a excluir en cada extremo")
    ap.add_argument("--bloque", type=int, default=0)
    ap.add_argument("--salida", default=None, help="archivo Markdown de informe")
    a = ap.parse_args(argv)
    rec, src, ref, rows = run(a.archivo, a.original, a.labchart, a.op, json.loads(a.params), a.barrer,
                              a.max_desfase, a.borde_s, a.bloque)
    lines = ["# Comparación con canal de LabChart", "",
             f"- Archivo: `{a.archivo}` (bloque {a.bloque + 1}, fs = {rec.fs:g} Hz, SHA-256 {rec.source.sha256[:16]}…)",
             f"- Original: {src.name} [{src.unit}] · Referencia LabChart: {ref.name} [{ref.unit}]",
             f"- Operación: {a.op} · borde excluido: {a.borde_s:g} s · desfase máximo buscado: ±{a.max_desfase}", "",
             "| Parámetros | Unidad | r | Error RMS rel. | Error máx. | Desfase (muestras) | Pendiente | Ordenada |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for p, unit, m in rows:
        if "error" in m:
            lines.append(f"| `{json.dumps(p)}` | {unit} | {m['error']} | | | | | |")
            continue
        lines.append(f"| `{json.dumps(p, ensure_ascii=False)}` | {unit} | {m['correlacion']:.6f} | "
                     f"{m['error_rms_relativo']:.3e} | {m['error_max_abs']:.4g} | {m['desfase_muestras']} | "
                     f"{m['pendiente_ajuste']:.6g} | {m['ordenada_ajuste']:.4g} |")
    txt = "\n".join(lines)
    print(txt)
    if a.salida:
        with open(a.salida, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt + "\n")
    return rows


if __name__ == "__main__":
    main()
