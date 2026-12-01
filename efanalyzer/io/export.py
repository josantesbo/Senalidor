"""Exportación de mediciones y canales (CSV UTF-8 con BOM y XLSX).

Cada medición exporta su valor, unidad y estado; los valores no disponibles se
exportan como celda vacía con estado 'no_disponible', nunca como número.
"""
from __future__ import annotations

import csv
import json
import os

import numpy as np

from ..buildinfo import build_record, version_label
from ..core.model import now_iso


def flatten_rows(rows: list[dict]) -> tuple[list[str], list[list]]:
    """Convierte [{clave: medida|valor}] en encabezado y filas."""
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    header = []
    for k in keys:
        sample = next((r[k] for r in rows if k in r), None)
        if isinstance(sample, dict) and "valor" in sample:
            unit = sample.get("unidad", "")
            header += [f"{k} ({unit})" if unit else k, f"{k} estado", f"{k} nota"]
        else:
            header.append(k)
    out = []
    for r in rows:
        line = []
        for k in keys:
            sample = next((rr[k] for rr in rows if k in rr), None)
            v = r.get(k)
            if isinstance(sample, dict) and "valor" in sample:
                if isinstance(v, dict):
                    line += [v.get("valor"), v.get("estado", ""), v.get("nota", "")]
                else:
                    line += [None, "", ""]
            else:
                line.append(v)
        out.append(line)
    return header, out


def write_csv(path: str, header: list[str], rows: list[list], meta: dict | None = None):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if meta:
            for k, v in meta.items():
                w.writerow([f"# {k}", _text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))])
        w.writerow([_text(h) for h in header])
        for r in rows:
            w.writerow(["" if v is None else (f"{v:.10g}" if isinstance(v, float) else _text(v)) for v in r])


def _text(v):
    """Texto que Excel no interpretará como fórmula (N04: igual que io/text_export.py)."""
    if isinstance(v, str) and v.startswith(("=", "+", "-", "@")):
        return "'" + v
    return v


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_text(v):
    """Texto que una hoja de cálculo no interpretará como fórmula (comentarios, nombres de archivo o etiquetas
    escritos por cualquiera). Los números no se tocan."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def write_table(path: str, header: list[str], rows: list[list], meta: dict | None = None, sep: str | None = None):
    """CSV (coma) o texto tabulado (.txt/.tsv), UTF-8 con BOM. Números con precisión completa (repr)."""
    if sep is None:
        sep = "\t" if os.path.splitext(path)[1].lower() in (".txt", ".tsv") else ","
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=sep)
        for k, v in (meta or {}).items():
            w.writerow([f"# {k}", safe_text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))])
        w.writerow([safe_text(h) for h in header])
        for r in rows:
            w.writerow(["" if v is None else (repr(float(v)) if isinstance(v, (float, np.floating)) else safe_text(v))
                        for v in r])


EXCEL_MAX_ROWS = 1_048_576  # límite de filas por hoja de Excel (incluido el encabezado)


def export_labchart_txt(path: str, t0: float, fs: float, columns: dict, units: dict, comments=None,
                        sig_digits: int = 10, include_time: bool = True):
    """Exporta canales con la estructura de la exportación de texto de LabChart 7
    (Interval=, TimeFormat=, ChannelTitle=, Range=, UnitName=; tiempo + columnas separadas por tabulador;
    comentarios como «#* texto» al final de la fila). Pensado para reabrirse en este programa o en
    LabChart; la importación en LabChart NO se ha verificado. Valores NaN se escriben como «NaN».
    """
    names = list(columns)
    n = len(next(iter(columns.values()))) if columns else 0
    com = {}
    for tc, txt in (comments or []):
        k = int(round((tc - t0) * fs))
        if 0 <= k < n:
            com.setdefault(k, []).append(str(txt))
    fmt = f"{{:.{sig_digits}g}}"
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"Interval=\t{1.0 / fs:.10g} s\n")
        f.write("TimeFormat=\tStartOfBlock\nDateFormat=\t\n")
        f.write("ChannelTitle=\t" + "\t".join(names) + "\n")
        rng = []
        for nm in names:
            col = np.asarray(columns[nm], dtype=float)
            top = float(np.nanmax(np.abs(col))) if np.isfinite(col).any() else 0.0
            rng.append(f"{top:.6g} {units.get(nm, '')}".strip())
        f.write("Range=\t" + "\t".join(rng) + "\n")
        f.write("UnitName=\t" + "\t".join(units.get(nm, "") for nm in names) + "\n")
        cols = [np.asarray(columns[nm], dtype=float) for nm in names]
        for i in range(n):
            vals = ["NaN" if not np.isfinite(c[i]) else fmt.format(c[i]) for c in cols]
            row = ([f"{t0 + i / fs:.10g}"] if include_time else []) + vals
            line = "\t".join(row)
            if i in com:
                line += "\t#* " + "; ".join(com[i])
            f.write(line + "\n")
    return path


LAB_SHEET_COLUMNS = (
    # (encabezado del laboratorio, unidad de la hoja, medida de la app por defecto, factor de conversión)
    ("amplitud", "mV", "pico_a_pico", 1.0),
    ("duración", "segundos", "duracion_respuesta", 1e-3),            # ms → s
    ("velocidad despolarizacion", "mV/s", "velocidad_despolarizacion", 1.0),
    ("vel repolarizacion", "mV/s", "velocidad_repolarizacion", 1.0),
    ("área bajo la curva", "mV*S", "area_neta", 1e-3),               # mV·ms → mV·s
)
UNIT_FACTORS = {("ms", "segundos"): 1e-3, ("mV·ms", "mV*S"): 1e-3, ("mV·s", "mV*S"): 1.0, ("s", "segundos"): 1.0,
                ("mV", "mV"): 1.0, ("mV/s", "mV/s"): 1.0}


def export_lab_sheet(path: str, records: list[dict], mapping: dict | None = None, n_rep: int = 3):
    """Hoja XLSX con la disposición de las hojas del laboratorio: una fila por registro, cada medida con
    n_rep réplicas (los primeros n_rep eventos, o los indicados) y su promedio.

    records: [{'registro', 'condicion', 'filas': [...], 'eventos': [índices opcionales]}].
    mapping: {encabezado: clave de medida de la app}. La correspondencia elegida y las conversiones de
    unidad se escriben en la propia hoja. Valores no disponibles quedan vacíos (nunca 0).
    """
    import openpyxl
    from openpyxl.utils import get_column_letter
    mapping = mapping or {h: k for h, _, k, _ in LAB_SHEET_COLUMNS}
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "mediciones"
    ws.append([f"Generado por Señalidor {version_label()} el {now_iso()}. Disposición equivalente a las hojas del "
               "laboratorio; la correspondencia de columnas está en la hoja «correspondencia». Mediciones no "
               "validadas experimentalmente."])
    head1, head2 = ["registro", "condición"], ["", ""]
    for h, u, _, _ in LAB_SHEET_COLUMNS:
        head1 += [h] + [""] * n_rep + [u]
        head2 += [str(i + 1) for i in range(n_rep)] + ["promedio", ""]
    ws.append(head1)
    ws.append(head2)
    for rec in records:
        filas = rec["filas"]
        idx = rec.get("eventos") or list(range(min(n_rep, len(filas))))
        row = [rec["registro"], rec.get("condicion", "")]
        for h, unit_sheet, _, _ in LAB_SHEET_COLUMNS:
            key = mapping.get(h)
            vals = []
            for i in idx[:n_rep]:
                m = filas[i].get(key) if i < len(filas) else None
                if isinstance(m, dict) and m.get("valor") is not None:
                    f = UNIT_FACTORS.get((m.get("unidad", ""), unit_sheet))
                    vals.append(m["valor"] * f if f is not None else None)
                else:
                    vals.append(None)
            vals += [None] * (n_rep - len(vals))
            ok = [v for v in vals if v is not None]
            row += vals + [float(np.mean(ok)) if ok else None, ""]
        ws.append(row)
    for c in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(c)].width = 12
    m = wb.create_sheet("correspondencia")
    m.append(["columna de la hoja", "unidad de la hoja", "medida de la app", "conversión"])
    for h, u, default, _ in LAB_SHEET_COLUMNS:
        m.append([h, u, mapping.get(h, default), "ms → s (÷1000)" if u == "segundos" else
                  ("mV·ms → mV·s (÷1000)" if u == "mV*S" else "ninguna")])
    m.append([])
    m.append(["Réplicas = primeros eventos medidos de cada registro, salvo que se indiquen otros. Si una "
              "unidad no corresponde, la celda queda vacía."])
    wb.save(path)
    return path


def summary_key(label: str) -> str:
    """Clave de la medida en un rótulo del resumen («ECG R1 | ECG · rmssd_ms (…)» → «rmssd_ms»)."""
    return str(label).rsplit(" · ", 1)[-1].split(" (", 1)[0]


def summary_label(label: str) -> str:
    """P01 (D1): añade el nombre visible a los índices de TODOS los RR del resumen (no son los de NN)."""
    from ..analysis.nomenclature import display_name
    k = summary_key(label)
    name = display_name(k)
    if name == k or "todos los RR" not in name or str(label).endswith(f"({name})"):
        return label
    return f"{label} ({name})"


def export_measurements(path: str, tables: dict[str, list[dict]], meta: dict, summary: dict | None = None,
                        extras: dict | None = None):
    """tables: {nombre_hoja: filas}. CSV → un archivo por tabla; XLSX → libro con formato (io/xlsx_export.py).
    extras (solo XLSX): parameters, corrections, provenance (filas de las hojas de trazabilidad), names."""
    meta = {"generado_por": f"Señalidor {version_label()}", "compilacion": build_record(), "fecha": now_iso(),
            "aviso": ("Software de investigación. La mayoría de las mediciones solo se han verificado con señales "
                      "sintéticas; revise el estado de cada medida. No es un resultado clínico."),
            **meta}
    from ..analysis.nomenclature import dictionary_rows
    all_keys = []
    for rows in tables.values():
        for r in rows[:200]:
            for k in r:
                if k not in all_keys:
                    all_keys.append(k)
    # P01 (D1): las claves del resumen («… · rmssd_ms») también van al diccionario y llevan su nombre visible, para
    # que los índices de TODOS los RR no se confundan con los de NN (RMSSD_ms, SDNN_ms)
    summary = {summary_label(k): v for k, v in summary.items()} if summary else summary
    for k in (summary or {}):
        sk = summary_key(k)
        if sk not in all_keys:
            all_keys.append(sk)
    dic = dictionary_rows(all_keys)
    dic_header = ["clave", "nombre morfológico", "nombre del protocolo", "definición operacional"]
    ext = os.path.splitext(path)[1].lower()
    written = []
    if ext == ".xlsx" and extras is not None:
        from .xlsx_export import write_workbook
        write_workbook(path, tables, meta, summary, dic, extras.get("parameters"), extras.get("corrections"),
                       extras.get("provenance"), extras.get("names"))
        written.append(path)
    elif ext == ".xlsx":
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Procedencia"
        for k, v in meta.items():
            ws.append([k, v if isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False, default=str)])
        for name, rows in tables.items():
            if len(rows) + 1 > EXCEL_MAX_ROWS:
                raise ValueError(f"La tabla «{name}» tiene {len(rows):,} filas y supera el límite de Excel "
                                 f"({EXCEL_MAX_ROWS:,}). Exporte a CSV.")
            h, data = flatten_rows(rows)
            s = wb.create_sheet(name[:31])
            s.append(h)
            for r in data:
                s.append(r)
        if summary:
            s = wb.create_sheet("Resumen")
            s.append(["medida", "media", "de", "n", "n_no_disponible", "unidad"])
            for k, v in summary.items():
                s.append([k, v.get("media"), v.get("de"), v.get("n"), v.get("n_no_disponible"), v.get("unidad")])
        if dic:
            s = wb.create_sheet("Diccionario")
            s.append(dic_header)
            for r in dic:
                s.append(r)
        wb.save(path)
        written.append(path)
    else:
        base = os.path.splitext(path)[0]
        for i, (name, rows) in enumerate(tables.items()):
            p = path if i == 0 else f"{base}_{name}.csv"
            h, data = flatten_rows(rows)
            write_csv(p, h, data, meta)
            written.append(p)
        if summary:
            p = f"{base}_resumen.csv"
            rows = [[k, v.get("media"), v.get("de"), v.get("n"), v.get("n_no_disponible"), v.get("unidad")]
                    for k, v in summary.items()]
            write_csv(p, ["medida", "media", "de", "n", "n_no_disponible", "unidad"], rows, meta)
            written.append(p)
        if dic:
            p = f"{base}_diccionario.csv"
            write_csv(p, dic_header, dic, meta)
            written.append(p)
    return written


def export_channels(path: str, t: np.ndarray, columns: dict[str, np.ndarray], units: dict[str, str], meta: dict):
    header = ["Tiempo (s)"] + [f"{n} ({units.get(n, '')})" for n in columns]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        for k, v in meta.items():
            f.write(f"# {k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)}\n")
        f.write(",".join(header) + "\n")
        mat = np.column_stack([t] + list(columns.values()))
        np.savetxt(f, mat, delimiter=",", fmt="%.10g")
    return path
