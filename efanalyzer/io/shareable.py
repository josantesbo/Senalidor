"""P02-R1 (PRIV-1): representación de rutas en las salidas que pueden salir del equipo.

Defecto de P02: el informe completo (HTML/PDF), los metadatos de XLSX/CSV/texto y la hoja de procedencia escribían
la ruta absoluta del archivo de origen y del proyecto («C:\\Users\\<cuenta>\\…»), que revela el nombre de la cuenta
de Windows y carpetas personales.

Regla: en una salida (informe, tabla, paquete) solo va el **nombre del archivo**, nunca su carpeta. La procedencia
científica se conserva con el nombre, el SHA-256 del archivo y de cada canal y el `registro_id`; la ruta completa
queda en el proyecto (.efproj) y en «Propiedades del registro», dentro del equipo (custodia del propietario).

No es una seudonimización: el nombre del archivo y del registro siguen visibles (para eso está la exportación
seudonimizada, `anonymize.py`). Solo afecta a campos de procedencia o presentación; ningún valor medido.
"""
from __future__ import annotations

import re

UNSAVED = "(sin guardar)"
OMITTED = "[carpeta local omitida]"
# rutas absolutas de Windows (unidad o red) y de tipo Unix bajo carpetas personales; se detiene en separadores de
# texto habituales, como la expresión de anonymize.py. La letra de unidad no puede ir pegada a otra letra o cifra
# («equipo:\t…» no es la unidad «o:»). Admite barras duplicadas (texto repr() de un aviso de importación).
_ABS = re.compile(r"(?:(?:(?<![A-Za-z0-9_])|(?<=\\[tnr]))[A-Za-z]:[\\/]|\\\\+[^\\/\s]+[\\/]|/(?:Users|home)/)"
                  r"[^\s;,\"'|<>]*")


def file_label(path) -> str:
    """Nombre del archivo sin carpeta (admite «\\» y «/» en cualquier sistema). Varios archivos unidos con «; »
    (registros concatenados) se tratan uno a uno."""
    if not path:
        return UNSAVED
    parts = [p.strip() for p in str(path).split("; ")]
    return "; ".join(re.split(r"[\\/]", p)[-1] or p for p in parts)


def strip_paths(text, known=()) -> str:
    """Sustituye en un texto libre cada ruta conocida (aunque tenga espacios) y cualquier otra ruta absoluta por el
    nombre del archivo precedido de «[carpeta local omitida]»."""
    if not isinstance(text, str) or not text:
        return text
    for p in sorted({str(k) for k in known if k}, key=len, reverse=True):
        for v in {p, p.replace("\\", "/"), p.replace("/", "\\")}:
            text = text.replace(v, f"{OMITTED}{file_label(v)}" if "\\" in v or "/" in v else v)
    return _ABS.sub(lambda m: f"{OMITTED}{file_label(m.group(0).rstrip(chr(92) + '/'))}", text)
