"""S100 (S6): los seis estados canónicos de un resultado.

Señalidor guarda dos capas de estado y no se cambian:
- el estado de cada medida (`analysis/common.py`): automatica, corregida_manual, pendiente_revision, no_disponible y,
  desde 1.0.0, no_evaluable (módulos nuevos: calidad de señal y presión arterial);
- el estado de revisión de cada fila (`analysis/review.py`): detectado, pendiente, corregido, revisado,
  no_identificable, rechazado.

Este módulo las combina en el estado que ve el usuario:

| Estado canónico | Cuándo |
|---|---|
| AUTOMÁTICO | calculada con un criterio definido; nadie la revisó |
| REVISADO | el usuario marcó la fila como revisada (la vio y acepta el valor) |
| CORREGIDO MANUALMENTE | procede de marcadores corregidos o puestos a mano |
| NO EVALUABLE | la señal o la evidencia no bastan para medir (calidad, intervalos insuficientes, fila marcada no identificable) |
| REQUIERE REVISIÓN | se midió con un criterio débil o asistido, o con confianza baja |
| NO DISPONIBLE | no existe por razones estructurales (primer latido, marcador ausente, no aplica a la especie) |

Un valor NO EVALUABLE o NO DISPONIBLE nunca se sustituye por 0. Ninguno de estos estados significa «validado».
"""
from __future__ import annotations

AUTOMATICO = "AUTOMÁTICO"
REVISADO = "REVISADO"
CORREGIDO = "CORREGIDO MANUALMENTE"
NO_EVALUABLE = "NO EVALUABLE"
REQUIERE = "REQUIERE REVISIÓN"
NO_DISPONIBLE = "NO DISPONIBLE"
CANONICAL = (AUTOMATICO, REVISADO, CORREGIDO, NO_EVALUABLE, REQUIERE, NO_DISPONIBLE)

# códigos cortos para tablas estrechas (texto, nunca solo color)
CODES = {AUTOMATICO: "AUT", REVISADO: "REV", CORREGIDO: "COR", NO_EVALUABLE: "N/E", REQUIERE: "REQ",
         NO_DISPONIBLE: "N/D"}
DESCRIPTIONS = {
    AUTOMATICO: "Calculado por el programa con un criterio definido. Nadie lo ha revisado. No significa validado.",
    REVISADO: "El usuario revisó la fila y acepta el valor tal como está.",
    CORREGIDO: "Calculado a partir de marcadores corregidos o colocados a mano.",
    NO_EVALUABLE: "La señal o la evidencia no bastan para medir con confianza. No se entrega un número.",
    REQUIERE: "Medido con un criterio débil o asistido, o con confianza baja: revíselo antes de usarlo.",
    NO_DISPONIBLE: "No existe por una razón estructural (primer latido, marcador ausente, no aplica a la especie).",
}

# estado interno de una medida (common.py) añadido en 1.0.0
NO_EVALUABLE_INTERNO = "no_evaluable"
REVISADO_INTERNO = "revisado"

# motivos de «no disponible» que en realidad dicen que la señal no permitió medir
_NOT_EVALUABLE_HINTS = ("no evaluable", "insuficiente", "ruido", "calidad", "no se pudo", "no se encontr",
                        "sin pares", "incoherente", "no coherente", "amplitud baja", "baja confianza", "saturad",
                        "pérdida de señal", "perdida de senal", "sin qrs", "no identificable")


def is_not_evaluable_reason(note: str | None) -> bool:
    n = (note or "").lower()
    return any(h in n for h in _NOT_EVALUABLE_HINTS)


def measurement_state(m, row_state: str | None = None) -> str | None:
    """Estado canónico de una medida {valor, unidad, estado, nota}; None si `m` no es una medida."""
    if not isinstance(m, dict) or "valor" not in m:
        return None
    st = m.get("estado")
    if st == NO_EVALUABLE_INTERNO:
        return NO_EVALUABLE
    if st == "no_disponible" or m.get("valor") is None:
        return NO_EVALUABLE if is_not_evaluable_reason(m.get("nota")) else NO_DISPONIBLE
    if row_state == "no_identificable":
        return NO_EVALUABLE
    if st == "corregida_manual":
        return CORREGIDO
    if row_state == "revisado" or st == REVISADO_INTERNO:
        return REVISADO
    if st == "pendiente_revision":
        return REQUIERE
    return AUTOMATICO


def row_state(row: dict, keys=None) -> str:
    """Estado canónico de una fila: el más restrictivo de sus medidas (orden de gravedad abajo)."""
    order = (NO_EVALUABLE, REQUIERE, CORREGIDO, REVISADO, AUTOMATICO, NO_DISPONIBLE)
    rs = row.get("estado_revision")
    if row.get("excluido"):
        return "EXCLUIDO"
    found = set()
    for k, v in row.items():
        if keys is not None and k not in keys:
            continue
        s = measurement_state(v, rs)
        if s is not None:
            found.add(s)
    if rs == "no_identificable":
        return NO_EVALUABLE
    if rs == "revisado" and found and found <= {AUTOMATICO, REQUIERE, REVISADO, NO_DISPONIBLE}:
        return REVISADO
    for s in order:
        if s in found and s != NO_DISPONIBLE:
            return s
    return NO_DISPONIBLE if found else AUTOMATICO


def code(state: str | None) -> str:
    return CODES.get(state or "", state or "")


def legend_rows() -> list[tuple[str, str, str]]:
    """(estado, código, descripción) para leyendas de tablas, Excel e informes."""
    return [(s, CODES[s], DESCRIPTIONS[s]) for s in CANONICAL]
