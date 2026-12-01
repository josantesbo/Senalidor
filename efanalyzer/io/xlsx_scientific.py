"""S100 (S3): libro Excel con formato de plantilla científica.

Hojas (solo las que tienen contenido; las de un módulo elegido sin resultados dicen «no aplica» y por qué):
RESUMEN, REGISTROS, ECG, HRV, PRESION_ARTERIAL, EVOCADOS, MULTICANAL, CALIDAD_SEÑAL, ANOTACIONES, METADATOS,
BITACORA y LEYENDA.

Reglas:
- cada hoja de datos empieza con un bloque de identificación (producto y versión, fecha, registros, especie,
  canal, frecuencia de muestreo, método, estado de revisión y advertencias);
- encabezado en dos filas: grupo (Identificación, Detección, Intervalos, HRV, Calidad, Revisión…) y columna con
  su unidad entre paréntesis; encabezado inmovilizado, filtros y columnas de identificación fijas;
- los números se guardan con precisión completa; el formato solo fija los decimales por unidad (ms con 1, s con 3…);
- el estado de cada medida va en texto (AUT, REV, COR, N/E, REQ, N/D) en un bloque aparte; el color es solo un apoyo;
- una medida sin valor queda vacía, nunca 0; ningún texto se escribe como fórmula;
- `registro_id` está en todas las tablas de resultados.

Este módulo no importa Qt: recibe un «paquete» ya filtrado por la selección (ver gui/export_engine.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..analysis import states as ST

INK = "17324D"          # azul tinta de la identidad visual
INK_SOFT = "DCE6EF"
GROUP_FILLS = {"Identificación": "E7ECF2", "Detección": "E3F1EE", "Intervalos": "EAF0FA", "HRV": "F1ECF7",
               "Calidad": "FFF4DC", "Revisión": "F3F3F3", "Presión": "FBEAEA", "Pulso": "FBEFE5",
               "Amplitudes": "EAF0FA", "Latencias y duraciones": "E3F1EE", "Áreas": "F1ECF7",
               "Velocidades": "FFF4DC", "Tiempos": "F3F3F3", "Estado por medición": "F3F3F3",
               "Resultado": "EAF0FA", "Criterio": "F3F3F3", "Valores": "EAF0FA", "Adquisición": "E3F1EE",
               "Procedencia": "F3F3F3"}
STATE_FILLS = {"AUT": None, "REV": "D9EAD3", "COR": "DCE9F7", "N/E": "E6E6E6", "REQ": "FFF0C2", "N/D": "F2F2F2"}
SHEETS = ("RESUMEN", "REGISTROS", "ECG", "HRV", "PRESION_ARTERIAL", "EVOCADOS", "MULTICANAL", "CALIDAD_SEÑAL",
          "ANOTACIONES", "METADATOS", "BITACORA", "LEYENDA")

DISCLAIMER = ("Software de investigación y laboratorio. No es un dispositivo médico ni una herramienta de diagnóstico "
              "clínico. «Automático» no significa validado.")


# ----------------------------------------------------------------------------------------------- columnas
@dataclass
class Col:
    key: str
    header: str
    group: str
    unit: str = ""
    fmt: str | None = None
    width: int | None = None


def number_format(unit: str, key: str = "") -> str:
    """Decimales coherentes por unidad (solo presentación; la celda guarda el número completo)."""
    u = (unit or "").strip()
    if key in ("n", "n_evento", "n_RR", "n_pulso", "latido") or key.startswith("n_"):
        return "0"
    if u == "s" or key.startswith("t_"):
        return "0.000"
    if u in ("ms", "lpm", "%", "mmHg", "pulsos/min"):
        return "0.0"
    if u in ("kPa",):
        return "0.00"
    if u in ("mV", "V", "mV·ms", "mV/ms", "mmHg/s", "mmHg·s"):
        return "0.000" if u not in ("mmHg/s",) else "0"
    if u in ("µV", "uV", "Hz"):
        return "0.0"
    return "0.000"


def _is_measure(v) -> bool:
    return isinstance(v, dict) and "valor" in v


def _clean(v):
    """Valor escribible: números finitos, texto o None (nunca NaN, nunca 0 inventado)."""
    if v is None:
        return None
    if _is_measure(v):
        v = v.get("valor")
        if v is None:
            return None
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, (int,)):
        return int(v)
    try:
        import numpy as np
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.floating):
            v = float(v)
    except Exception:  # noqa: BLE001
        pass
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, str):
        return v
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v)
    return str(v)


# ----------------------------------------------------------------------------------------------- estilos
class _Styles:
    def __init__(self):
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        self.Font, self.PatternFill, self.Alignment = Font, PatternFill, Alignment
        thin = Side(style="thin", color="B7C3D0")
        self.border = Border(bottom=thin)
        self.head_border = Border(bottom=Side(style="medium", color=INK), top=thin)
        self.title = Font(bold=True, size=14, color=INK)
        self.subtitle = Font(bold=True, size=11, color=INK)
        self.meta_key = Font(bold=True, size=9, color="44546A")
        self.meta_val = Font(size=9, color="1F2933")
        self.head = Font(bold=True, color="FFFFFF")
        self.group = Font(bold=True, size=9, color=INK)
        self.note = Font(italic=True, size=9, color="44546A")
        self.warn = Font(bold=True, size=9, color="7A4B00")
        self.head_fill = PatternFill("solid", fgColor=INK)
        self.wrap = Alignment(wrap_text=True, vertical="top")
        self.center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        self._fills = {}

    def fill(self, color):
        if not color:
            return None
        if color not in self._fills:
            self._fills[color] = self.PatternFill("solid", fgColor=color)
        return self._fills[color]


class _Writer:
    """Escribe una hoja con bloque de identificación, encabezado de dos filas y tabla de Excel."""

    def __init__(self, wb, name: str, st: _Styles, tables: set):
        self.ws = wb.create_sheet(name[:31])
        self.st = st
        self.row = 1
        self.tables = tables

    def set(self, r, c, v, font=None, fill=None, fmt=None, align=None):
        cell = self.ws.cell(row=r, column=c)
        v = _clean(v)
        cell.value = v
        if isinstance(v, str):
            cell.data_type = "s"  # nunca fórmula, aunque empiece por «=»
        if font is not None:
            cell.font = font
        if fill is not None:
            cell.fill = fill
        if fmt and isinstance(v, (int, float)):
            cell.number_format = fmt
        if align is not None:
            cell.alignment = align
        return cell

    def title_block(self, title: str, info: list[tuple[str, str]], warnings: list[str] | None = None):
        st = self.st
        self.set(self.row, 1, title, st.title)
        self.ws.row_dimensions[self.row].height = 22
        self.row += 1
        for k, v in info:
            if v in (None, ""):
                continue
            self.set(self.row, 1, k, st.meta_key)
            self.set(self.row, 2, v, st.meta_val)
            self.row += 1
        for w in warnings or []:
            self.set(self.row, 1, "Advertencia", st.warn)
            self.set(self.row, 2, w, st.warn)
            self.row += 1
        self.row += 1

    def note(self, text: str):
        self.set(self.row, 1, text, self.st.note)
        self.row += 1

    def subtitle(self, text: str):
        self.set(self.row, 1, text, self.st.subtitle)
        self.row += 1

    def table(self, cols: list[Col], rows: list[list], name: str, state_cols: dict | None = None,
              freeze: bool = True, freeze_cols: int = 0):
        """Encabezado de grupo + encabezado de columna + filas. `rows`: listas alineadas con `cols`.
        state_cols: {índice de columna: True} para colorear códigos de estado (además del texto)."""
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.table import Table, TableStyleInfo
        st = self.st
        g_row, h_row = self.row, self.row + 1
        # fila de grupos (celdas combinadas por grupo contiguo)
        j = 0
        while j < len(cols):
            k = j
            while k + 1 < len(cols) and cols[k + 1].group == cols[j].group:
                k += 1
            self.set(g_row, j + 1, cols[j].group, st.group, st.fill(GROUP_FILLS.get(cols[j].group, "EEF2F6")),
                     align=st.center)
            for x in range(j + 2, k + 2):
                self.ws.cell(row=g_row, column=x).fill = st.fill(GROUP_FILLS.get(cols[j].group, "EEF2F6"))
            if k > j:
                self.ws.merge_cells(start_row=g_row, start_column=j + 1, end_row=g_row, end_column=k + 1)
            j = k + 1
        seen = {}
        for j, c in enumerate(cols, start=1):
            h = f"{c.header} ({c.unit})" if c.unit else c.header
            # los encabezados de una tabla de Excel deben ser únicos
            if h in seen:
                seen[h] += 1
                h = f"{h} [{seen[h]}]"
            else:
                seen[h] = 1
            self.set(h_row, j, h, st.head, st.head_fill, align=st.center)
            self.ws.cell(row=h_row, column=j).border = st.head_border
        self.ws.row_dimensions[h_row].height = 32
        r = h_row + 1
        fmts = [c.fmt or number_format(c.unit, c.key) for c in cols]
        for vals in rows:
            for j, v in enumerate(vals, start=1):
                cell = self.set(r, j, v, fmt=fmts[j - 1])
                if state_cols and (j - 1) in state_cols and isinstance(cell.value, str):
                    f = st.fill(STATE_FILLS.get(cell.value))
                    if f is not None:
                        cell.fill = f
            r += 1
        last = max(r - 1, h_row + 1)
        if not rows:  # una tabla de Excel necesita al menos una fila de datos
            self.set(h_row + 1, 1, "(sin filas)", st.note)
        ref = f"A{h_row}:{get_column_letter(len(cols))}{last}"
        tname = "T_" + "".join(ch for ch in name if ch.isalnum())[:24]
        base, n = tname, 2
        while tname in self.tables:
            tname = f"{base}{n}"
            n += 1
        self.tables.add(tname)
        t = Table(displayName=tname, ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True, showColumnStripes=False)
        self.ws.add_table(t)
        for j, c in enumerate(cols, start=1):
            w = c.width or max(9, min(42, len(c.header) + (len(c.unit) + 3 if c.unit else 0) + 2))
            cur = self.ws.column_dimensions[get_column_letter(j)].width or 0
            self.ws.column_dimensions[get_column_letter(j)].width = max(cur, w)
        if freeze and self.ws.freeze_panes is None:
            self.ws.freeze_panes = self.ws.cell(row=h_row + 1, column=freeze_cols + 1)
        self.row = last + 2
        return h_row


# ----------------------------------------------------------------------------------------------- catálogos
ECG_MEASURES = (("RR", "RR"), ("FC", "FC"), ("PR_PQ", "PR (PQ)"), ("segmento_PR_PQ", "Segmento PR"), ("QRS", "QRS"),
                ("QT", "QT"), ("QTc", "QTc"), ("Tp_Te", "Tp-Te"), ("TQ", "TQ"))
ECG_DETECTION = (("confianza_latido", "Confianza del latido", ""), ("clase_latido", "Clasificación del latido", ""),
                 ("calidad_tramo", "Calidad del tramo", ""))

EVOKED_GROUPS = (
    ("Amplitudes", ("basal", "de_basal", "pico_positivo", "pico_negativo", "pico_a_pico", "amplitud_max_menos_inicio",
                    "relacion_senal_ruido")),
    ("Latencias y duraciones", ("latencia_pico_positivo", "latencia_pico_negativo", "inicio_respuesta",
                                "fin_respuesta", "duracion_respuesta", "duracion_entre_picos",
                                "duracion_fase_positiva", "duracion_fase_negativa")),
    ("Áreas", ("area_neta", "area_absoluta", "area_positiva", "area_negativa", "integral_ventana",
               "integral_rel_minimo", "integral_rel_inicio", "integral_rel_linea")),
    ("Velocidades", ("velocidad_despolarizacion", "velocidad_repolarizacion")),
    ("Tiempos", ("t_pico_positivo_s", "t_pico_negativo_s", "t_inicio_respuesta_s", "t_fin_respuesta_s",
                 "t_velocidad_despolarizacion_s", "t_velocidad_repolarizacion_s")),
)

BP_GROUPS = (
    ("Presión", (("PAS", "PAS (sistólica)"), ("PAD", "PAD (diastólica)"), ("PAM", "PAM (media)"),
                 ("PP", "Presión de pulso"))),
    ("Pulso", (("IBI", "Intervalo entre pulsos"), ("FC_pulso", "Frecuencia de pulso"),
               ("t_subida", "Tiempo de subida"), ("t_descenso", "Tiempo de descenso"),
               ("dPdt_max", "dP/dt máximo"), ("dPdt_min", "dP/dt mínimo"), ("area", "Área bajo la onda"))),
)


def _unit(rows, key, default=""):
    for r in rows[:200]:
        v = r.get(key)
        if _is_measure(v) and v.get("unidad"):
            return v["unidad"]
    return default


def _ident_cols(rows, extra=()) -> list[Col]:
    cols = [Col("registro_id", "ID del registro", "Identificación", width=16),
            Col("registro", "Registro", "Identificación", width=22)]
    if any(r.get("animal") for r in rows[:500]):
        cols.append(Col("animal", "Animal / sujeto", "Identificación", width=14))
    cols += [Col("especie", "Especie", "Identificación", width=10), Col("senal", "Canal", "Identificación", width=20)]
    cols += list(extra)
    return cols


def _state_block(rows, keys_labels, group="Estado por medición") -> list[Col]:
    return [Col(f"__estado__{k}", f"Estado {lab}", group, fmt="@", width=max(9, len(lab) + 8))
            for k, lab in keys_labels if any(_is_measure(r.get(k)) for r in rows[:500])]


def _observations(row, keys_labels) -> str:
    """Motivo de cada medida que no es AUTOMÁTICO (texto corto para la columna «Observaciones»)."""
    rs = row.get("estado_revision")
    out = []
    for k, lab in keys_labels:
        v = row.get(k)
        s = ST.measurement_state(v, rs)
        if s in (None, ST.AUTOMATICO, ST.REVISADO):
            continue
        note = (v.get("nota") or "").strip()
        out.append(f"{lab}: {s}" + (f" ({note[:90]})" if note else ""))
    if row.get("excluido"):
        out.insert(0, f"Excluido de los resúmenes: {row['excluido']}")
    if row.get("estado_resultado"):
        out.insert(0, str(row["estado_resultado"]))
    return "; ".join(out)


def _row_values(row, cols: list[Col], keys_labels) -> list:
    rs = row.get("estado_revision")
    out = []
    for c in cols:
        if c.key.startswith("__estado__"):
            out.append(ST.code(ST.measurement_state(row.get(c.key[len("__estado__"):]), rs)))
        elif c.key == "__estado_fila__":
            out.append(ST.row_state(row, {k for k, _ in keys_labels}))
        elif c.key == "__obs__":
            out.append(_observations(row, keys_labels))
        elif c.key == "estado_revision":
            from ..analysis.review import LABELS
            out.append(LABELS.get(rs, rs or ""))
        else:
            out.append(row.get(c.key))
    return out


def _review_counts(rows, keys_labels) -> str:
    cnt = {}
    for r in rows:
        s = ST.row_state(r, {k for k, _ in keys_labels})
        cnt[s] = cnt.get(s, 0) + 1
    order = list(ST.CANONICAL) + ["EXCLUIDO"]
    return ", ".join(f"{s}: {cnt[s]}" for s in order if cnt.get(s))


# ----------------------------------------------------------------------------------------------- hojas
def _info(bundle, rows=None, method="") -> list[tuple[str, str]]:
    recs = bundle.get("registros") or []
    if rows:
        rids = list(dict.fromkeys(r.get("registro_id") for r in rows if r.get("registro_id")))
        recs = [x for x in recs if x["registro_id"] in rids] or recs
    reg = "; ".join(f"{x['registro']} [{x['registro_id']}]" for x in recs)
    sp = ", ".join(sorted({x.get("especie") or "no indicada" for x in recs}))
    ch = "; ".join(f"{x['registro_id']}: {x.get('canales', '')}" for x in recs) if len(recs) > 1 else \
        (recs[0].get("canales", "") if recs else "")
    fs = ", ".join(sorted({f"{x['fs_hz']:g} Hz" for x in recs if x.get("fs_hz")}))
    info = [("Producto", f"{bundle.get('producto', 'Señalidor')} {bundle.get('version', '')}".strip()),
            ("Fecha de exportación", bundle.get("fecha", "")),
            ("Alcance", bundle.get("alcance_texto", "")),
            ("Registros", reg), ("Especie", sp), ("Canales", ch), ("Frecuencia de muestreo", fs)]
    if method:
        info.append(("Método", method))
    if bundle.get("periodo"):
        a, b, lab = bundle["periodo"]
        info.append(("Periodo", f"de {a:.3f} a {b:.3f} s" + (f" ({lab})" if lab else "")))
    if bundle.get("seudonimizado"):
        info.append(("Seudonimización", "Nombres de registro, sujeto y proyecto sustituidos por códigos. No es anónimo."))
    return info


def _sheet_resumen(wb, st, T, bundle):
    w = _Writer(wb, "RESUMEN", st, T)
    w.title_block(f"{bundle.get('producto', 'Señalidor')} · Resultados de análisis", _info(bundle),
                  bundle.get("advertencias"))
    w.note(DISCLAIMER)
    w.row += 1
    regs = bundle.get("registros") or []
    w.subtitle("Registros incluidos")
    cols = [Col("registro_id", "ID del registro", "Identificación", width=16),
            Col("registro", "Registro", "Identificación", width=24), Col("especie", "Especie", "Identificación"),
            Col("canales", "Canales", "Identificación", width=30), Col("fs_hz", "Frecuencia", "Identificación", "Hz"),
            Col("duracion_s", "Duración", "Identificación", "s"),
            Col("calidad", "Calidad de señal", "Calidad", width=18),
            Col("estado", "Estado", "Revisión", width=18), Col("advertencias", "Advertencias", "Revisión", width=50)]
    w.table(cols, [[x.get(c.key) for c in cols] for x in regs], "Registros", freeze=False)
    for title, key, tname in (("ECG por registro y canal (medias de los latidos incluidos)", "resumen_ecg", "ResECG"),
                              ("Variabilidad de la frecuencia cardiaca (dominio temporal)", "resumen_hrv", "ResHRV"),
                              ("Presión arterial (medias de los pulsos válidos)", "resumen_presion", "ResPA"),
                              ("Potenciales evocados (medias de los eventos incluidos)", "resumen_evocados", "ResEvo"),
                              ("Calidad de señal", "resumen_calidad", "ResCal")):
        rows = bundle.get(key) or []
        if not rows:
            continue
        w.subtitle(title)
        cols = [Col(k, h, g, u) for k, h, g, u in bundle.get(key + "_columnas") or []]
        w.table(cols, [[r.get(c.key) for c in cols] for r in rows], tname, freeze=False)
    for n in bundle.get("notas_resumen") or []:
        w.note(n)


def _sheet_registros(wb, st, T, bundle):
    w = _Writer(wb, "REGISTROS", st, T)
    w.title_block("Registros y parámetros de adquisición", _info(bundle))
    cols = [Col("registro_id", "ID del registro", "Identificación", width=16),
            Col("registro", "Registro", "Identificación", width=24), Col("alias", "Alias", "Identificación"),
            Col("animal", "Animal / sujeto", "Identificación"), Col("especie", "Especie", "Identificación"),
            Col("sexo", "Sexo", "Identificación"), Col("grupo", "Grupo", "Identificación"),
            Col("condicion", "Condición", "Identificación"),
            Col("fecha_registro", "Fecha y hora del registro", "Adquisición", width=20),
            Col("fs_hz", "Frecuencia de muestreo", "Adquisición", "Hz"),
            Col("duracion_s", "Duración", "Adquisición", "s"), Col("muestras", "Muestras", "Adquisición", fmt="0"),
            Col("canales", "Canales (unidad; función)", "Adquisición", width=40),
            Col("archivo", "Archivo de origen", "Procedencia", width=28),
            Col("sha256_origen", "SHA-256 del archivo", "Procedencia", width=24),
            Col("sintetico", "Sintético", "Procedencia"), Col("estado", "Estado", "Revisión", width=18),
            Col("advertencias", "Advertencias", "Revisión", width=50)]
    w.table(cols, [[x.get(c.key) for c in cols] for x in bundle.get("registros") or []], "Registros2",
            freeze_cols=2)


def _sheet_ecg(wb, st, T, bundle, rows):
    w = _Writer(wb, "ECG", st, T)
    sp = sorted({r.get("perfil_especie") or r.get("especie") or "" for r in rows} - {""})
    method = ("Detección de R: filtro pasa banda, umbral relativo y periodo refractario por especie; intervalos "
              "entre marcadores fiduciales (asistidos o manuales). Perfil: " + (", ".join(sp) or "no indicado"))
    keys_labels = [(k, lab) for k, lab in ECG_MEASURES if any(_is_measure(r.get(k)) for r in rows[:500])]
    w.title_block("ECG · un latido por fila", _info(bundle, rows, method) +
                  [("Estado de revisión", _review_counts(rows, keys_labels))], bundle.get("advertencias_ecg"))
    cols = _ident_cols(rows, [Col("n", "Latido", "Identificación", fmt="0", width=8),
                              Col("t_R", "Tiempo de R", "Identificación", "s", width=11)]
                       + ([Col("latido_id", "ID del latido", "Identificación", fmt="@", width=16)]
                          if any(r.get("latido_id") for r in rows[:5]) else []))
    for k, lab, u in ECG_DETECTION:
        if any(r.get(k) not in (None, "") for r in rows[:500]):
            cols.append(Col(k, lab, "Detección", u, fmt="0.00" if k == "confianza_latido" else "@", width=14))
    for k, lab in keys_labels:
        cols.append(Col(k, lab, "Intervalos", _unit(rows, k)))
    cols += [Col("__estado_fila__", "Estado", "Revisión", fmt="@", width=20),
             Col("estado_revision", "Revisión del usuario", "Revisión", fmt="@", width=16)]
    if any(r.get("marcadores_corregidos") for r in rows[:2000]):
        cols.append(Col("marcadores_corregidos", "Marcadores corregidos", "Revisión", fmt="@"))
    if any(r.get("marcadores_copiados") for r in rows[:2000]):
        cols.append(Col("marcadores_copiados", "Marcadores copiados del promedio", "Revisión", fmt="@"))
    cols.append(Col("__obs__", "Observaciones", "Revisión", fmt="@", width=60))
    sc = _state_block(rows, keys_labels)
    start = len(cols)
    cols += sc
    vals = [_row_values(r, cols, keys_labels) for r in rows]
    w.table(cols, vals, "ECG", state_cols={i: True for i in range(start, len(cols))}, freeze_cols=7)
    # el bloque de estados se puede plegar (esquema de Excel)
    if sc:
        from openpyxl.utils import get_column_letter
        w.ws.column_dimensions.group(get_column_letter(start + 1), get_column_letter(len(cols)), outline_level=1,
                                     hidden=False)
    w.note("Estados: AUT automático · REV revisado · COR corregido manualmente · N/E no evaluable · "
           "REQ requiere revisión · N/D no disponible. Celda vacía = sin valor (nunca 0). Ver LEYENDA.")
    for n in bundle.get("notas_ecg") or []:
        w.note(n)


def _sheet_hrv(wb, st, T, bundle, rows, rr_rows):
    w = _Writer(wb, "HRV", st, T)
    method = ("Dominio temporal sobre intervalos NN (RR elegibles). pNNx = 100 · NNx / pares sucesivos elegibles; "
              "con 0 pares, NO EVALUABLE. LF/HF no se calcula en esta versión.")
    w.title_block("Variabilidad de la frecuencia cardiaca", _info(bundle, rows, method))
    cols = _ident_cols(rows)
    cols += [Col("especie_hrv", "Especie (umbrales)", "Criterio", fmt="@"),
             Col("origen_umbrales", "Origen de los umbrales", "Criterio", fmt="@", width=26),
             Col("n_RR", "RR", "Valores", fmt="0"), Col("n_NN", "NN", "Valores", fmt="0"),
             Col("n_pares_elegibles", "Pares sucesivos", "Valores", fmt="0"),
             Col("AVNN_ms", "NN medio", "HRV", "ms"), Col("FC_media_NN_lpm", "FC media (NN)", "HRV", "lpm"),
             Col("SDNN_ms", "SDNN", "HRV", "ms"), Col("RMSSD_ms", "RMSSD", "HRV", "ms")]
    nnx = []
    for r in rows[:50]:
        for k in r:
            if k.startswith("pNN") and k.endswith("_pct"):
                lab = k[1:-4]  # NN50, NN5…
                if lab not in nnx:
                    nnx.append(lab)
    for lab in nnx:
        cols += [Col(lab, lab, "HRV", fmt="0"), Col(f"p{lab}_denominador", f"p{lab}: denominador", "HRV", fmt="0"),
                 Col(f"p{lab}_pct", f"p{lab}", "HRV", "%"),
                 Col(f"p{lab}_motivo", f"p{lab}: motivo si no evaluable", "Revisión", fmt="@", width=30)]
    cols += [Col("motivos_no_disponible", "Medidas no evaluables y motivo", "Revisión", fmt="@", width=50),
             Col("advertencias_hrv", "Advertencias", "Revisión", fmt="@", width=50)]
    vals = []
    for r in rows:
        line = []
        for c in cols:
            v = r.get(c.key)
            if c.key.endswith("_pct") and v is None:
                v = "NO EVALUABLE"
            line.append(v)
        vals.append(line)
    w.table(cols, vals, "HRV", freeze_cols=5)
    w.note("Cada pNNx se informa con su numerador (NNx), su denominador (pares sucesivos elegibles), el umbral y la "
           "especie. Sin pares elegibles: NO EVALUABLE, nunca 0 %.")
    if rr_rows:
        w.row += 1
        w.subtitle("Intervalos RR y su elegibilidad como NN")
        cols = _ident_cols(rr_rows, [Col("n_RR", "RR n.º", "Identificación", fmt="0")])
        cols += [Col("t_inicio_s", "Inicio", "Valores", "s"), Col("t_fin_s", "Fin", "Valores", "s"),
                 Col("RR_ms", "RR", "Valores", "ms"), Col("mediana_local_ms", "Mediana local", "Valores", "ms"),
                 Col("es_NN", "Es NN", "Criterio", fmt="@"),
                 Col("causa_exclusion", "Causa de exclusión", "Criterio", fmt="@", width=50)]
        w.table(cols, [[r.get(c.key) for c in cols] for r in rr_rows], "HRVRR", freeze=False)


def _measure_sheet(wb, st, T, bundle, name, title, rows, groups, method, tname, extra_ident=(), notes=()):
    """Hoja genérica de mediciones (evocados, presión): identificación, grupos de medidas, estados, observaciones."""
    w = _Writer(wb, name, st, T)
    keys_labels = []
    for g, items in groups:
        for it in items:
            k, lab = (it if isinstance(it, tuple) else (it, None))
            if any(_is_measure(r.get(k)) for r in rows[:500]):
                from ..analysis.nomenclature import display_name
                keys_labels.append((k, lab or display_name(k)))
    w.title_block(title, _info(bundle, rows, method) + [("Estado de revisión", _review_counts(rows, keys_labels))])
    cols = _ident_cols(rows, list(extra_ident))
    for g, items in groups:
        for it in items:
            k = it[0] if isinstance(it, tuple) else it
            lab = dict(keys_labels).get(k)
            if lab:
                cols.append(Col(k, lab, g, _unit(rows, k)))
    cols += [Col("__estado_fila__", "Estado", "Revisión", fmt="@", width=20),
             Col("estado_revision", "Revisión del usuario", "Revisión", fmt="@", width=16),
             Col("__obs__", "Observaciones", "Revisión", fmt="@", width=60)]
    sc = _state_block(rows, keys_labels)
    start = len(cols)
    cols += sc
    w.table(cols, [_row_values(r, cols, keys_labels) for r in rows], tname,
            state_cols={i: True for i in range(start, len(cols))}, freeze_cols=len(_ident_cols(rows, extra_ident)))
    w.note("Estados: AUT automático · REV revisado · COR corregido manualmente · N/E no evaluable · "
           "REQ requiere revisión · N/D no disponible. Celda vacía = sin valor (nunca 0).")
    for n in notes:
        w.note(n)
    return w


def _generic_rows_sheet(w, rows, title, tname):
    """Tabla con todas las claves de las filas (para series, calidad por ventana, anotaciones…)."""
    keys = []
    for r in rows[:2000]:
        for k in r:
            if k not in keys:
                keys.append(k)
    from ..analysis.nomenclature import display_name
    cols = []
    for k in keys:
        grp = "Identificación" if k in ("registro_id", "registro", "animal", "especie", "senal", "canal") else "Valores"
        cols.append(Col(k, display_name(k) if k not in ("registro_id",) else "ID del registro", grp, _unit(rows, k)))
    w.subtitle(title)
    w.table(cols, [[r.get(c.key) for c in cols] for r in rows], tname, freeze=False)


def _not_applicable(wb, st, T, bundle, name, title, why):
    w = _Writer(wb, name, st, T)
    w.title_block(title, _info(bundle))
    w.set(w.row, 1, "NO APLICA", st.subtitle)
    w.set(w.row, 2, why, st.note)


def _sheet_kv(wb, st, T, bundle, name, title, rows, headers, tname, widths=None):
    w = _Writer(wb, name, st, T)
    w.title_block(title, _info(bundle))
    cols = [Col(f"c{i}", h, "Valores" if i else "Identificación", fmt="@", width=(widths or {}).get(i))
            for i, h in enumerate(headers)]
    w.table(cols, [list(r) + [None] * (len(cols) - len(r)) for r in rows], tname, freeze=False)
    return w


def _sheet_leyenda(wb, st, T, bundle):
    w = _Writer(wb, "LEYENDA", st, T)
    w.title_block("Leyenda, unidades y notas metodológicas", [("Producto", f"Señalidor {bundle.get('version', '')}")])
    w.subtitle("Estados de un resultado")
    cols = [Col("e", "Estado", "Resultado", fmt="@", width=24), Col("c", "Código", "Resultado", fmt="@", width=8),
            Col("d", "Significado", "Resultado", fmt="@", width=90)]
    w.table(cols, [list(x) for x in ST.legend_rows()], "Estados", state_cols={1: True}, freeze=False)
    w.subtitle("Unidades")
    cols = [Col("u", "Unidad", "Resultado", fmt="@", width=12), Col("d", "Significado", "Resultado", fmt="@", width=70),
            Col("f", "Decimales mostrados", "Resultado", fmt="@", width=20)]
    units = [("ms", "milisegundos", "1"), ("s", "segundos (tiempo absoluto en el registro)", "3"),
             ("lpm", "latidos por minuto (FC = 60 000 / RR en ms)", "1"), ("%", "porcentaje", "1"),
             ("mV", "milivoltios", "3"), ("mmHg", "milímetros de mercurio (1 kPa = 7,50062 mmHg)", "1"),
             ("mmHg/s", "derivada de la presión", "0"), ("Hz", "hercios", "1")]
    w.table(cols, [list(x) for x in units], "Unidades", freeze=False)
    w.note("Los decimales solo cambian la presentación: cada celda guarda el número completo calculado.")
    for n in bundle.get("notas_metodologicas") or []:
        w.note(n)
    w.note(DISCLAIMER)


def write_scientific_workbook(path: str, bundle: dict) -> str:
    """Escribe el libro y devuelve la ruta. `bundle` lo arma gui/export_engine.py (ya filtrado por la selección)."""
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    st = _Styles()
    T: set = set()
    mods = set(bundle.get("modulos") or ())
    tab = bundle.get("tablas") or {}
    _sheet_resumen(wb, st, T, bundle)
    _sheet_registros(wb, st, T, bundle)
    if "ecg" in mods:
        if tab.get("ecg"):
            _sheet_ecg(wb, st, T, bundle, tab["ecg"])
        else:
            _not_applicable(wb, st, T, bundle, "ECG", "ECG", "Ningún registro seleccionado tiene ECG calculado.")
    if "hrv" in mods:
        if tab.get("ecg_hrv"):
            _sheet_hrv(wb, st, T, bundle, tab["ecg_hrv"], tab.get("ecg_hrv_intervalos") or [])
        else:
            _not_applicable(wb, st, T, bundle, "HRV", "Variabilidad", "No hay HRV calculada en la selección.")
    if "presion" in mods:
        if tab.get("presion"):
            w = _measure_sheet(wb, st, T, bundle, "PRESION_ARTERIAL", "Presión arterial · un pulso por fila",
                               tab["presion"], BP_GROUPS,
                               "Pies de onda por función de suma de pendientes; PAS = máximo y PAD = mínimo de cada "
                               "pulso; PAM = media de la onda en el pulso; PP = PAS − PAD.", "PA",
                               extra_ident=[Col("n_pulso", "Pulso", "Identificación", fmt="0", width=8),
                                            Col("t_pie_s", "Tiempo del pie", "Identificación", "s", width=12)],
                               notes=bundle.get("notas_presion") or ())
            if tab.get("presion_resumen"):
                w.row += 1
                _generic_rows_sheet(w, tab["presion_resumen"], "Resumen por registro y canal", "PARes")
        else:
            _not_applicable(wb, st, T, bundle, "PRESION_ARTERIAL", "Presión arterial",
                            "Ningún registro seleccionado tiene presión arterial analizada.")
    if "evocados" in mods:
        if tab.get("evocados"):
            _measure_sheet(wb, st, T, bundle, "EVOCADOS", "Potenciales evocados · un evento por fila",
                           tab["evocados"], EVOKED_GROUPS,
                           "Basal previa al estímulo; picos, latencias, duraciones y áreas dentro de la ventana de "
                           "respuesta de cada evento.", "EVO",
                           extra_ident=[Col("n_evento", "Evento", "Identificación", fmt="0", width=8),
                                        Col("t_evento_s", "Tiempo del evento", "Identificación", "s", width=12),
                                        Col("etiqueta_evento", "Etiqueta", "Identificación", fmt="@")])
        else:
            _not_applicable(wb, st, T, bundle, "EVOCADOS", "Potenciales evocados",
                            "Ningún registro seleccionado tiene evocados medidos.")
    if "multicanal" in mods:
        multi = {k: v for k, v in tab.items() if k.startswith("serie") or k in ("comparacion_segmentos",
                                                                                  "evocados_promedio")}
        if multi:
            w = _Writer(wb, "MULTICANAL", st, T)
            w.title_block("Multicanal, series y comparaciones", _info(bundle))
            for i, (k, rows) in enumerate(multi.items()):
                _generic_rows_sheet(w, rows, k.replace("_", " "), f"MC{i}")
        else:
            _not_applicable(wb, st, T, bundle, "MULTICANAL", "Multicanal", "No hay series ni comparaciones.")
    if "calidad" in mods:
        q = tab.get("calidad_ecg") or []
        qw = tab.get("calidad_ecg_ventanas") or []
        qc = tab.get("control_calidad") or []
        if q or qw or qc:
            w = _Writer(wb, "CALIDAD_SEÑAL", st, T)
            w.title_block("Calidad de señal", _info(bundle, q or None,
                                                    "Índices por ventana con umbrales explícitos (ver LEYENDA)."))
            if q:
                _generic_rows_sheet(w, q, "Calidad del ECG por registro y canal", "CalReg")
            if qw:
                _generic_rows_sheet(w, qw, "Calidad del ECG por ventana", "CalVen")
            if qc:
                _generic_rows_sheet(w, qc, "Hallazgos del control de calidad de canales", "CalHall")
        else:
            _not_applicable(wb, st, T, bundle, "CALIDAD_SEÑAL", "Calidad de señal",
                            "No hay evaluación de calidad en la selección.")
    if "anotaciones" in mods:
        an = tab.get("anotaciones") or []
        reg = tab.get("regiones") or []
        if an or reg:
            w = _Writer(wb, "ANOTACIONES", st, T)
            w.title_block("Anotaciones: marcadores, comentarios y regiones", _info(bundle))
            if an:
                _generic_rows_sheet(w, an, "Marcadores y comentarios", "Anot")
            if reg:
                _generic_rows_sheet(w, reg, "Mediciones de región", "Regiones")
        else:
            _not_applicable(wb, st, T, bundle, "ANOTACIONES", "Anotaciones", "No hay marcadores ni regiones.")
    if "comparacion" in mods and tab.get("comparacion_manual"):
        w = _Writer(wb, "COMPARACION", st, T)
        w.title_block("Comparación: medición manual frente a Señalidor", _info(bundle) + [
            ("Método", "Diferencia = Señalidor − manual; unidad experimental: el sujeto (Bland y Altman)")])
        _generic_rows_sheet(w, tab["comparacion_manual"], "Pares por registro y parámetro", "Comp")
    _sheet_kv(wb, st, T, bundle, "METADATOS", "Metadatos, parámetros y procedencia",
              bundle.get("metadatos") or [], ["Sección", "Campo", "Valor"], "Meta", {0: 22, 1: 36, 2: 80})
    if bundle.get("bitacora"):
        _sheet_kv(wb, st, T, bundle, "BITACORA", "Bitácora científica (acciones registradas)",
                  bundle["bitacora"], ["Fecha", "Acción", "Registro", "Detalle"], "Bitacora",
                  {0: 24, 1: 26, 2: 18, 3: 90})
    _sheet_leyenda(wb, st, T, bundle)
    props = wb.properties
    props.title = "Señalidor · resultados"
    props.creator = "Señalidor"
    props.lastModifiedBy = "Señalidor"
    wb.save(path)
    return path
