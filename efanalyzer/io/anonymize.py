"""Exportación seudonimizada (N04; terminología corregida en M01).

Es una SEUDONIMIZACIÓN, no una anonimización: quien conserve la correspondencia entre códigos y nombres (o los
archivos originales) puede reidentificar los registros, y los datos que se conservan pueden ser cuasiidentificadores.

Sustituye los identificadores directos por códigos estables dentro de una exportación: nombre del registro → REG-01…,
identificador del animal o sujeto → SUJ-01…, nombre del proyecto → «proyecto». Quita rutas de archivo y las notas
libres. Las mediciones, unidades, estados y parámetros no cambian.

Se conservan especie, sexo, edad o tiempo experimental, grupo y condición porque son variables del análisis; pueden
ser cuasi-identificadores en estudios pequeños, y el informe de exportación lo advierte. La correspondencia entre
códigos y nombres reales no se escribe en el archivo exportado.
"""
from __future__ import annotations

import re

DROP_META = {"notas", "animal_id"}
DROP_KEYS = {"proyecto_archivo", "archivo_origen"}
# M01 (B1): la ruta termina también en «<» y «>»; dentro del HTML del informe se comía las celdas siguientes hasta
# la primera coma (la tabla de procedencia perdía SHA-256, fs y parte de las muestras)
_PATH = re.compile(r"([A-Za-z]:[\\/]|\\\\|/(?:Users|home)/)[^\s;,\"'|<>]*")

AVISO = ("Exportación seudonimizada (no es anónima): registro, sujeto y proyecto sustituidos por códigos; rutas y "
         "notas libres eliminadas. Quien tenga los archivos originales o la correspondencia de códigos puede "
         "reidentificar los datos. Especie, sexo, edad, grupo y condición se conservan y pueden identificar a alguien "
         "en estudios pequeños. Revise los nombres de canal y las etiquetas antes de compartir.")
NOT_ANONYMOUS = "no: exportación seudonimizada, no anónima (ver «seudonimizacion»)"


class Anonymizer:
    def __init__(self, project_name: str = ""):
        self.records: dict[str, str] = {}
        self.subjects: dict[str, str] = {}
        self.project = project_name or ""
        self.paths: list[str] = []

    def path(self, p) -> None:
        """Registra una ruta conocida (archivo de origen, proyecto) para eliminarla entera aunque tenga espacios:
        la expresión genérica de rutas se detiene en el primer espacio y dejaría a la vista el resto."""
        if not p:
            return
        p = str(p)
        for v in {p, p.replace("\\", "/"), p.replace("/", "\\")}:
            if v not in self.paths:
                self.paths.append(v)

    def record(self, name) -> str:
        if name in (None, ""):
            return ""
        name = str(name)
        if name not in self.records:
            self.records[name] = f"REG-{len(self.records) + 1:02d}"
        return self.records[name]

    def subject(self, name) -> str:
        if name in (None, ""):
            return ""
        name = str(name)
        if name not in self.subjects:
            self.subjects[name] = f"SUJ-{len(self.subjects) + 1:02d}"
        return self.subjects[name]

    # ------------------------------------------------------------ texto libre
    def text(self, s):
        """Reemplaza nombres conocidos (los más largos primero) y rutas dentro de un texto."""
        if not isinstance(s, str) or not s:
            return s
        for p in sorted(self.paths, key=len, reverse=True):
            s = s.replace(p, "[ruta eliminada]")
        s = _PATH.sub("[ruta eliminada]", s)
        # nombres de menos de 3 caracteres no se buscan dentro de textos: «1» sustituiría cualquier dígito
        pairs = [(k, v) for k, v in list(self.records.items()) + list(self.subjects.items()) if len(k) >= 3]
        if self.project:
            pairs.append((self.project, "proyecto"))
        for k, v in sorted(pairs, key=lambda kv: -len(kv[0])):
            s = s.replace(k, v)
        return s

    def value(self, v):
        if isinstance(v, str):
            return self.text(v)
        if isinstance(v, dict):
            return {k: self.value(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self.value(x) for x in v]
        return v

    # ------------------------------------------------------------ partes de una exportación
    def tables(self, tables: dict) -> dict:
        # primero se registran todos los nombres, para que el reemplazo en texto los conozca
        for rows in tables.values():
            for r in rows:
                self.record(r.get("registro"))
                self.subject(r.get("animal"))
        out = {}
        for name, rows in tables.items():
            new = []
            for r in rows:
                q = {}
                for k, v in r.items():
                    if k == "registro":
                        q[k] = self.record(v)
                    elif k == "animal":
                        q[k] = self.subject(v)
                    elif k == "recording_id":
                        continue
                    else:
                        q[k] = self.value(v)
                new.append(q)
            out[name] = new
        return out

    def meta(self, meta: dict) -> dict:
        out = {}
        for k, v in meta.items():
            if k in DROP_KEYS:
                continue
            if k == "proyecto":
                out[k] = "proyecto"
            elif k == "registro":
                out[k] = self.record(v)
            elif k == "metadatos_experimentales" and isinstance(v, dict):
                out[k] = {kk: self.value(vv) for kk, vv in v.items() if kk not in DROP_META}
            else:
                out[k] = self.value(v)
        out["seudonimizacion"] = AVISO
        out["anonimizacion"] = NOT_ANONYMOUS
        return out

    def summary(self, summary: dict | None) -> dict | None:
        if summary is None:
            return None
        return {self.text(k): self.value(v) for k, v in summary.items()}

    def extras(self, extras: dict | None) -> dict | None:
        if extras is None:
            return None
        out = dict(extras)
        prov = []
        for row in extras.get("provenance") or []:
            rec, field, val = row[0], str(row[1]), row[2]
            if field == "archivo" or field.startswith("metadato: notas"):
                continue
            if field.startswith("metadato: animal_id"):
                val = self.subject(val)
            prov.append([self.record(rec), field, self.value(val)])
        out["provenance"] = prov
        out["parameters"] = [[self.value(x) for x in r] for r in extras.get("parameters") or []]
        out["corrections"] = [[self.value(x) for x in r] for r in extras.get("corrections") or []]
        return out

    def apply(self, tables: dict, meta: dict, summary: dict | None = None, extras: dict | None = None):
        """Seudonimiza una exportación completa. Registra antes todos los nombres para reemplazarlos en cualquier texto."""
        for rows in tables.values():
            for r in rows:
                self.record(r.get("registro"))
                self.subject(r.get("animal"))
        for row in (extras or {}).get("provenance") or []:
            self.record(row[0])
            if str(row[1]).startswith("metadato: animal_id"):
                self.subject(row[2])
        self.record(meta.get("registro"))
        for v in ((meta.get("metadatos_experimentales") or {}).get("animal_id"),):
            self.subject(v)
        return self.tables(tables), self.meta(meta), self.summary(summary), self.extras(extras)
