"""Alineación temporal entre registros para verlos juntos, sin remuestrear ni inventar sincronización.

Cada registro conserva su frecuencia de muestreo y sus muestras; se dibuja con su propio eje de tiempos
(t0 + i/fs). La única pregunta es si esos tiempos son comparables:
- Mismo archivo de origen (bloques distintos de una exportación): no; cada bloque empieza su propio reloj.
- Exportaciones distintas con ExcelDateTime a menos de `max_apart` s: probablemente del mismo registro de
  LabChart; sus columnas de tiempo comparten origen.
- En cualquier otro caso el programa no sabe si los relojes coinciden y lo dice.
No se calcula ningún desplazamiento a partir de la forma de las señales.
"""
from __future__ import annotations


def sync_info(active, other, max_apart: float = 1.0) -> dict:
    """{'comparable': bool|None, 'motivo': str, 'relacion_fs': float}. None = desconocido."""
    from ..io.importers import export_timestamp
    out = {"relacion_fs": other.fs / active.fs}
    if active.id == other.id:
        out.update(comparable=True, motivo="mismo registro")
        return out
    sa, so = active.source, other.source
    if sa.path and sa.path == so.path and sa.sha256 == so.sha256:
        out.update(comparable=False, motivo=f"bloques distintos del mismo archivo (bloque {sa.block_index + 1} y "
                   f"{so.block_index + 1}): cada bloque tiene su propio origen de tiempo")
        return out
    ta, to = export_timestamp(active), export_timestamp(other)
    if ta is not None and to is not None:
        d = abs((ta - to).total_seconds())
        if d <= max_apart:
            out.update(comparable=True, motivo=f"exportaciones hechas con {d:.1f} s de diferencia (ExcelDateTime): "
                       "probablemente del mismo registro; se usa la columna de tiempo de cada archivo")
        else:
            out.update(comparable=False, motivo=f"exportaciones hechas con {d:.0f} s de diferencia: los tiempos "
                       "pueden no corresponder al mismo registro")
        return out
    out.update(comparable=None, motivo="sin fecha de exportación en algún archivo: se usa la columna de tiempo de "
               "cada uno, pero no se puede confirmar que compartan origen")
    return out


def compatible_units(u1: str, u2: str) -> bool:
    """Dos señales se pueden superponer en un mismo eje si su unidad tiene las mismas dimensiones."""
    from . import units as U
    if (u1 or "") == (u2 or ""):
        return True
    try:
        return U.parse(u1)[1] == U.parse(u2)[1]
    except U.UnitError:
        return False


def no_cycles(edges: dict) -> bool:
    """edges = {origen: destino}. Cierto si seguir los destinos nunca vuelve a un nodo ya visitado."""
    for start in edges:
        seen = {start}
        k = edges.get(start)
        while k is not None:
            if k in seen:
                return False
            seen.add(k)
            k = edges.get(k)
    return True
