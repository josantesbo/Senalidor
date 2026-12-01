"""Libro XLSX de resultados con formato: encabezados, filtros, paneles inmovilizados, formatos numéricos,
hojas derivadas (por canal, por condición, excluidos, pendientes) y hojas de trazabilidad.

Principios:
- Solo se crean las hojas que tienen contenido.
- Los números se guardan con precisión completa; el formato de celda solo cambia cómo se ven.
- Ningún texto se escribe como fórmula (un comentario que empiece por «=» queda como texto).
- La unidad experimental es el animal: las hojas por canal y por condición resumen eventos de un registro y lo
  dicen; no los presentan como animales independientes.
"""
from __future__ import annotations

import json
import math

import numpy as np

HEADER_FILL = "1F4E79"
HEADER_FONT = "FFFFFF"
STATE_FILL = {"corregida_manual": "E3F2FD", "pendiente_revision": "FFF3CD", "no_disponible": "EEEEEE"}
REVIEW_FILL = {"rechazado": "F4CCCC", "pendiente": "FFF3CD", "corregido": "E3F2FD", "revisado": "D9EAD3",
               "no_identificable": "EEEEEE"}
# medidas que se resumen por canal y por condición (las que existan en la tabla)
SUMMARY_KEYS = ("pico_a_pico", "pico_positivo", "pico_negativo", "latencia_pico_positivo", "latencia_pico_negativo",
                "inicio_respuesta", "duracion_respuesta", "duracion_entre_picos", "area_neta", "area_absoluta",
                "velocidad_despolarizacion", "velocidad_repolarizacion", "RR", "FC", "PR_PQ", "QRS", "QT", "Tp_Te",
                "TQ", "QTc")


def _is_measure(v) -> bool:
    return isinstance(v, dict) and "valor" in v


def _scalar(v):
    """Valor escribible en una celda: números tal cual (NaN/inf → vacío), texto, o JSON."""
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False, default=str)


_STYLE_CACHE: dict = {}


def _fill(color: str):
    from openpyxl.styles import PatternFill
    k = ("fill", color)
    if k not in _STYLE_CACHE:
        _STYLE_CACHE[k] = PatternFill("solid", fgColor=color)
    return _STYLE_CACHE[k]


def _font(bold=True, color=None):
    from openpyxl.styles import Font
    k = ("font", bold, color)
    if k not in _STYLE_CACHE:
        _STYLE_CACHE[k] = Font(bold=bold, color=color) if color else Font(bold=bold)
    return _STYLE_CACHE[k]


class _Sheet:
    """Hoja con escritura segura y formato al cerrar."""

    def __init__(self, wb, title: str):
        self.ws = wb.create_sheet(title[:31])
        self.n_cols = 0
        self.formats: dict[int, str] = {}
        self.widths: dict[int, int] = {}
        self.next = 1

    def row(self, values, fills: dict | None = None, bold: bool = False):
        r = self.next
        self.next += 1
        for j, v in enumerate(values, start=1):
            c = self.ws.cell(row=r, column=j)
            v = _scalar(v)
            c.value = v
            if isinstance(v, str):
                c.data_type = "s"  # nunca fórmula
            if j in self.formats and isinstance(v, float):
                c.number_format = self.formats[j]
            if fills and j in fills and fills[j]:
                c.fill = _fill(fills[j])
            if bold:
                c.font = _font(True)
            if v is not None:
                self.widths[j] = max(self.widths.get(j, 0), min(len(str(v)) if not isinstance(v, float) else 12, 60))
        self.n_cols = max(self.n_cols, len(values))
        return r

    def header(self, names):
        from openpyxl.styles import Alignment
        r = self.row(names)
        for j in range(1, len(names) + 1):
            c = self.ws.cell(row=r, column=j)
            c.font = _font(True, HEADER_FONT)
            c.fill = _fill(HEADER_FILL)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        return r

    def finish(self, header_row: int | None = None, freeze_col: int = 1, filters: bool = True):
        from openpyxl.utils import get_column_letter
        for j, w in self.widths.items():
            self.ws.column_dimensions[get_column_letter(j)].width = max(8, min(w + 2, 62))
        if header_row is not None and self.ws.max_row > header_row:
            self.ws.freeze_panes = self.ws.cell(row=header_row + 1, column=freeze_col + 1)
            if filters and self.n_cols:
                self.ws.auto_filter.ref = (f"A{header_row}:{get_column_letter(self.n_cols)}{self.ws.max_row}")


def _flatten(rows: list[dict]) -> tuple[list[str], list[str], list[tuple]]:
    """Claves en orden y su tipo ('m' medida, 'x' otro)."""
    keys: list[str] = []
    kinds: dict[str, str] = {}
    for r in rows:
        for k, v in r.items():
            if k not in kinds:
                keys.append(k)
                kinds[k] = "m" if _is_measure(v) else "x"
            elif kinds[k] == "x" and _is_measure(v):
                kinds[k] = "m"
    return keys, [kinds[k] for k in keys], []


def _unit_of(rows, k):
    return next((r[k].get("unidad", "") for r in rows if _is_measure(r.get(k))), "")


def _number_format(unit: str, key: str) -> str:
    if key.startswith("t_") or unit == "s":
        return "0.000000"
    return "0.0000##"


def write_measure_sheet(wb, name: str, rows: list[dict], names: dict | None = None, extra_first=()):
    """Una fila por evento o latido: valor, estado y nota de cada medida, en columnas contiguas."""
    names = names or {}
    keys, kinds, _ = _flatten(rows)
    lead = [k for k in extra_first if k in keys]
    keys_o = lead + [k for k in keys if k not in lead]
    kinds_o = [kinds[keys.index(k)] for k in keys_o]
    sh = _Sheet(wb, name)
    head, fmt = [], {}
    for k, kd in zip(keys_o, kinds_o):
        nm = names.get(k, k)
        if kd == "m":
            u = _unit_of(rows, k)
            head += [f"{nm} ({u})" if u else nm, f"{nm} · estado", f"{nm} · nota"]
            fmt[len(head) - 2] = _number_format(u, k)
        else:
            head.append(nm)
    sh.formats = fmt
    hr = sh.header(head)
    for r in rows:
        line, fills = [], {}
        for k, kd in zip(keys_o, kinds_o):
            v = r.get(k)
            if kd == "m":
                if _is_measure(v):
                    line += [v.get("valor"), v.get("estado", ""), v.get("nota", "")]
                    f = STATE_FILL.get(v.get("estado", ""))
                    if f:
                        fills[len(line) - 2] = f
                else:
                    line += [None, "", ""]
            else:
                line.append(v)
                if k == "estado_revision" and v in REVIEW_FILL:
                    fills[len(line)] = REVIEW_FILL[v]
        sh.row(line, fills)
    sh.finish(hr, freeze_col=min(3, len(head)))
    return sh


def _stats(vals):
    v = np.asarray([x for x in vals if x is not None and math.isfinite(x)], dtype=float)
    if v.size == 0:
        return {"n": 0, "media": None, "de": None, "mediana": None, "min": None, "max": None}
    return {"n": int(v.size), "media": float(v.mean()), "de": float(v.std(ddof=1)) if v.size > 1 else None,
            "mediana": float(np.median(v)), "min": float(v.min()), "max": float(v.max())}


def grouped_stats(rows: list[dict], group_keys: tuple, measure_keys=SUMMARY_KEYS) -> list[list]:
    """Estadísticos por grupo con las filas incluidas (no excluidas). Devuelve filas de hoja."""
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("excluido"):
            continue
        g = tuple(str(r.get(k, "") or "") for k in group_keys)
        groups.setdefault(g, []).append(r)
    out = []
    present = [k for k in measure_keys if any(_is_measure(r.get(k)) for r in rows)]
    for g, rs in groups.items():
        for k in present:
            vals = [(r.get(k) or {}).get("valor") for r in rs if _is_measure(r.get(k))]
            st = _stats(vals)
            n_pend = sum(1 for r in rs if _is_measure(r.get(k)) and r[k].get("estado") == "pendiente_revision")
            n_nd = sum(1 for v in vals if v is None)
            out.append(list(g) + [k, _unit_of(rs, k), len(rs), st["n"], n_nd, n_pend, st["media"], st["de"],
                                  st["mediana"], st["min"], st["max"]])
    return out


def write_workbook(path: str, tables: dict[str, list[dict]], meta: dict, summary: dict | None = None,
                   dictionary: list[list] | None = None, parameters: list[list] | None = None,
                   corrections: list[list] | None = None, provenance: list[list] | None = None,
                   names: dict | None = None) -> str:
    import openpyxl
    from .export import EXCEL_MAX_ROWS
    names = names or {}
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    # --- resumen del proyecto
    sh = _Sheet(wb, "Resumen del proyecto")
    sh.header(["Campo", "Valor"])
    for k, v in meta.items():
        sh.row([k, v if isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False, default=str)])
    sh.row([])
    sh.row(["Hoja de mediciones", "Filas"], bold=True)
    for name, rows in tables.items():
        sh.row([f"hoja «{name}»", len(rows)])
        rv: dict[str, int] = {}
        for r in rows:
            s = r.get("estado_revision")
            if s:
                rv[s] = rv.get(s, 0) + 1
        if rv:
            sh.row([f"  {name}: estados de revisión", ", ".join(f"{k} {n}" for k, n in sorted(rv.items()))])
    sh.row([])
    sh.row(["Unidad experimental", "El animal. Varias filas de un mismo registro son eventos repetidos del mismo animal, "
            "no animales independientes; los resúmenes por canal y por condición describen eventos dentro de un "
            "registro. Para comparar grupos use el resumen por grupo (n = animales)."])
    sh.finish()
    # --- mediciones individuales
    lead = ("registro", "animal", "especie", "senal", "n_evento", "n", "t_evento_s", "t_R", "etiqueta_evento",
            "estado_revision", "excluido")
    for name, rows in tables.items():
        if not rows:
            continue
        if len(rows) + 1 > EXCEL_MAX_ROWS:
            raise ValueError(f"La tabla «{name}» tiene {len(rows):,} filas y supera el límite de Excel "
                             f"({EXCEL_MAX_ROWS:,}). Exporte a CSV.")
        write_measure_sheet(wb, name, rows, names, lead)
    # --- por canal y por condición (solo tablas por evento)
    stat_head = ["medida", "unidad", "filas incluidas", "n con valor", "n no disponible", "n pendientes", "media",
                 "DE", "mediana", "mínimo", "máximo"]
    per_chan, per_cond = [], []
    for name, rows in tables.items():
        if name not in ("evocados", "ecg"):
            continue
        per_chan += [[name] + r for r in grouped_stats(rows, ("registro", "animal", "senal"))]
        if any(r.get("etiqueta_evento") for r in rows):
            per_cond += [[name] + r for r in grouped_stats(rows, ("registro", "animal", "senal", "etiqueta_evento"))]
    if per_chan:
        sh = _Sheet(wb, "Por canal")
        sh.formats = {j: "0.0000##" for j in range(9, 14)}
        hr = sh.header(["tabla", "registro", "animal", "señal"] + stat_head)
        for r in per_chan:
            sh.row(r)
        sh.finish(hr, freeze_col=4)
    if per_cond:
        sh = _Sheet(wb, "Por condición")
        sh.formats = {j: "0.0000##" for j in range(10, 15)}
        hr = sh.header(["tabla", "registro", "animal", "señal", "condición"] + stat_head)
        for r in per_cond:
            sh.row(r)
        sh.finish(hr, freeze_col=5)
    # --- estadísticos que ya calculó el programa
    if summary:
        sh = _Sheet(wb, "Estadísticas")
        sh.formats = {2: "0.0000##", 3: "0.0000##"}
        hr = sh.header(["medida", "media", "DE", "n", "n no disponible", "unidad"])
        for k, v in summary.items():
            sh.row([k, v.get("media"), v.get("de"), v.get("n"), v.get("n_no_disponible"), v.get("unidad")])
        sh.finish(hr)
    # --- excluidos y pendientes
    excl = [(n, r) for n, rows in tables.items() for r in rows if r.get("excluido")]
    if excl:
        sh = _Sheet(wb, "Excluidos")
        hr = sh.header(["tabla", "registro", "señal", "n", "tiempo (s)", "motivo"])
        for n, r in excl:
            t = (r.get("t_evento_s") or r.get("t_R") or {}).get("valor")
            k = (r.get("n_evento") or r.get("n") or {}).get("valor")
            sh.row([n, r.get("registro", ""), r.get("senal", ""), k, t, r["excluido"]])
        sh.finish(hr)
    # una fila por evento con medidas pendientes (no una por medida: con miles de latidos asistidos serían
    # cientos de miles de filas); la nota de cada medida está en su hoja
    pend = []
    for n, rows in tables.items():
        for r in rows:
            ks = [k for k, v in r.items() if _is_measure(v) and v.get("estado") == "pendiente_revision"]
            if ks:
                notes = []
                for k in ks:
                    note = r[k].get("nota", "")
                    if note and note not in notes:
                        notes.append(note)
                pend.append((n, r, ks, notes))
    if pend:
        sh = _Sheet(wb, "Pendientes")
        hr = sh.header(["tabla", "registro", "señal", "n", "tiempo (s)", "medidas pendientes", "motivos"])
        for n, r, ks, notes in pend:
            t = (r.get("t_evento_s") or r.get("t_R") or {}).get("valor")
            num = (r.get("n_evento") or r.get("n") or {}).get("valor")
            sh.row([n, r.get("registro", ""), r.get("senal", ""), num, t, ", ".join(names.get(k, k) for k in ks),
                    " | ".join(notes)[:2000]])
        sh.finish(hr)
    # --- trazabilidad
    for title, head, rows in (
            ("Parámetros", ["análisis", "registro", "señal", "parámetro", "valor"], parameters),
            ("Diccionario", ["clave", "nombre morfológico", "nombre del protocolo", "definición operacional"], dictionary),
            ("Correcciones", ["fecha", "acción", "detalle"], corrections),
            ("Procedencia", ["registro", "campo", "valor"], provenance)):
        if rows:
            sh = _Sheet(wb, title)
            hr = sh.header(head)
            for r in rows:
                sh.row(r)
            sh.finish(hr)
    wb.save(path)
    return path
