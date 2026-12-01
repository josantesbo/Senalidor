"""S100 (S1): qué se exporta. Alcance explícito por registro, canal, módulo y periodo.

Defecto que corrige (queja de Isac): con varios registros en el proyecto no había forma de elegir cuál exportar. Las
mediciones salían de todos los registros no excluidos y el nombre propuesto para el archivo y el título del informe
eran los del primer archivo importado (el nombre automático del proyecto), así que parecía que se exportaba el
primer registro.

Una `ExportSelection` dice exactamente qué entra en una salida. Se resuelve siempre por el identificador interno del
registro (`rec_…`), nunca por nombre ni por posición. Los registros excluidos de informes y exportaciones no se
pueden seleccionar (contrato de U01): primero hay que incluirlos desde el árbol del proyecto.

Este módulo no importa Qt.
"""
from __future__ import annotations

import dataclasses
import re

MODES = ("actual", "seleccionados", "todos")
MODE_LABELS = {"actual": "Registro actual", "seleccionados": "Registros seleccionados", "todos": "Todos los registros"}

# módulos de análisis que puede contener una salida (las hojas y secciones de cada formato se eligen con esto)
MODULES = ("ecg", "hrv", "calidad", "presion", "evocados", "multicanal", "anotaciones", "comparacion")
MODULE_LABELS = {"ecg": "ECG (latidos e intervalos)", "hrv": "Variabilidad (HRV)", "calidad": "Calidad de señal",
                 "presion": "Presión arterial", "evocados": "Potenciales evocados",
                 "multicanal": "Multicanal y series", "anotaciones": "Anotaciones (marcadores y regiones)",
                 "comparacion": "Comparación manual frente a Señalidor"}


class SelectionError(ValueError):
    """La selección no se puede resolver (registro inexistente, excluido o lista vacía)."""


@dataclasses.dataclass
class ExportSelection:
    mode: str = "todos"
    recording_ids: tuple = ()            # ids elegidos (modo «seleccionados») o resueltos
    channels: dict | None = None          # {registro_id: (clave «orig:…»/«der:…», …)}; None = todos los canales
    modules: tuple | None = None          # subconjunto de MODULES; None = todos los disponibles
    period: tuple | None = None           # (t_inicio_s, t_fin_s) en tiempo absoluto del registro; None = completo
    period_label: str = ""                # p. ej. «región basal»

    def to_dict(self) -> dict:
        d = dataclasses.asdict(self)
        d["recording_ids"] = list(self.recording_ids)
        d["channels"] = None if self.channels is None else {k: list(v) for k, v in self.channels.items()}
        d["modules"] = None if self.modules is None else list(self.modules)
        d["period"] = None if self.period is None else list(self.period)
        return d

    @staticmethod
    def from_dict(d: dict) -> "ExportSelection":
        return ExportSelection(
            mode=d.get("mode", "todos"), recording_ids=tuple(d.get("recording_ids") or ()),
            channels=None if d.get("channels") is None else {k: tuple(v) for k, v in d["channels"].items()},
            modules=None if d.get("modules") is None else tuple(d["modules"]),
            period=None if d.get("period") is None else tuple(d["period"]), period_label=d.get("period_label", ""))


def excluded(project) -> set:
    from .scope import excluded_ids
    return excluded_ids(project.results)


def resolve(project, sel: ExportSelection, active_id: str | None) -> list[str]:
    """Ids de los registros que entran, en el orden del proyecto. Lanza SelectionError si no se puede."""
    if sel.mode not in MODES:
        raise SelectionError(f"modo de exportación desconocido: {sel.mode!r}")
    ids = [r.id for r in project.recordings]
    excl = excluded(project)
    if sel.mode == "todos":
        out = [i for i in ids if i not in excl]
    elif sel.mode == "actual":
        if not active_id:
            raise SelectionError("No hay registro activo.")
        if active_id not in ids:
            raise SelectionError(f"El registro activo [{active_id}] ya no está en el proyecto.")
        if active_id in excl:
            raise SelectionError("El registro activo está excluido de informes y exportaciones. Inclúyalo desde el "
                                 "árbol del proyecto para exportarlo.")
        out = [active_id]
    else:
        chosen = list(dict.fromkeys(sel.recording_ids))
        unknown = [i for i in chosen if i not in ids]
        if unknown:
            raise SelectionError("Registros que ya no están en el proyecto: " + ", ".join(unknown))
        bad = [i for i in chosen if i in excl]
        if bad:
            raise SelectionError("Registros excluidos de informes y exportaciones: " + ", ".join(bad))
        out = [i for i in ids if i in set(chosen)]  # orden del proyecto
    if not out:
        raise SelectionError("No hay ningún registro que exportar con esta selección.")
    return out


def resolved(project, sel: ExportSelection, active_id: str | None) -> ExportSelection:
    """Copia de la selección con `recording_ids` resueltos y los canales limitados a esos registros."""
    ids = resolve(project, sel, active_id)
    ch = None
    if sel.channels is not None:
        ch = {rid: tuple(sel.channels.get(rid, ())) for rid in ids}
    return dataclasses.replace(sel, recording_ids=tuple(ids), channels=ch)


def recording_channel_keys(project, rec) -> list[str]:
    """Claves de todos los canales de un registro: originales y derivados («orig:…», «der:…»)."""
    keys = [f"orig:{c.id}" for c in rec.channels]
    keys += [f"der:{d.id}" for d in project.derived if d.recording_id == rec.id]
    return keys


def counts(project, sel: ExportSelection, available_modules=None) -> dict:
    """Recuento para el resumen previo: registros, canales y módulos de análisis que entrarán."""
    n_ch = 0
    for rid in sel.recording_ids:
        rec = project.recording(rid)
        keys = recording_channel_keys(project, rec)
        if sel.channels is not None:
            keys = [k for k in keys if k in set(sel.channels.get(rid, ()))]
        n_ch += len(keys)
    mods = list(sel.modules) if sel.modules is not None else list(available_modules or MODULES)
    if available_modules is not None:
        mods = [m for m in mods if m in set(available_modules)]
    return {"registros": len(sel.recording_ids), "canales": n_ch, "modulos": len(mods), "lista_modulos": mods}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def summary_text(project, sel: ExportSelection, available_modules=None) -> str:
    """«Se exportarán 3 registros, 7 canales y 4 módulos de análisis.» (más el periodo si lo hay)."""
    c = counts(project, sel, available_modules)
    txt = (f"Se exportará{'n' if c['registros'] != 1 else ''} {_plural(c['registros'], 'registro', 'registros')}, "
           f"{_plural(c['canales'], 'canal', 'canales')} y {_plural(c['modulos'], 'módulo', 'módulos')} de análisis")
    if sel.period is not None:
        a, b = sel.period
        txt += f" (periodo de {a:.3f} a {b:.3f} s" + (f", {sel.period_label}" if sel.period_label else "") + ")"
    return txt + "."


_SAFE = re.compile(r"[^0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ._ -]+")


def safe_name(text: str, max_len: int = 60) -> str:
    """Nombre de archivo sin caracteres reservados de Windows."""
    s = _SAFE.sub("_", str(text or "")).strip(" ._") or "salida"
    return s[:max_len].rstrip(" ._") or "salida"


def default_basename(project, sel: ExportSelection, what: str) -> str:
    """Nombre propuesto para el archivo: el del registro si es uno; si son varios, el proyecto y cuántos son.

    Antes se usaba siempre el nombre del proyecto, que por defecto es el del primer archivo importado."""
    if len(sel.recording_ids) == 1:
        rec = project.recording(sel.recording_ids[0])
        base = f"{safe_name(rec.name)}_{what}"
        # dos registros con el mismo nombre: el id evita confundir los archivos
        if sum(1 for r in project.recordings if r.name == rec.name) > 1:
            base += f"_{rec.id}"
        return base
    return f"{safe_name(project.name)}_{len(sel.recording_ids)}_registros_{what}"


def in_period(t, period) -> bool:
    """¿El tiempo t (s) cae en el periodo? Sin periodo, siempre. Un tiempo ausente nunca cae dentro."""
    if period is None:
        return True
    if t is None:
        return False
    a, b = period
    return a <= float(t) <= b


TIME_KEYS = ("t_R_s", "t_R", "t_evento_s", "t_pie_s", "t_inicio_s", "tiempo_s", "t_s")


def row_time(row: dict):
    """Tiempo de referencia de una fila de resultados (R, evento, pie de pulso…), en s, o None."""
    for k in TIME_KEYS:
        v = row.get(k)
        if isinstance(v, dict):
            v = v.get("valor")
        if isinstance(v, (int, float)):
            return float(v)
    return None


def filter_rows_by_period(rows: list[dict], period) -> list[dict]:
    if period is None:
        return rows
    return [r for r in rows if in_period(row_time(r), period)]
