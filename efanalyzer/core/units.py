"""Unidades físicas: análisis dimensional y conversión para presentar valores.

Una unidad se descompone en un factor respecto al SI y unas dimensiones (exponentes de V, A, s).
Solo se convierte entre unidades de las mismas dimensiones: mV/s (derivada) nunca se trata como amplitud,
ni mV·ms (integral) como tiempo. Las unidades que el programa no reconoce (lpm, %, mmHg, «u.a.»…) se dejan
tal cual: no se inventan factores de conversión.

Convertir para mostrar no cambia los datos: devuelve un número nuevo con su unidad.
"""
from __future__ import annotations

import math
import re

PREFIX = {"G": 1e9, "M": 1e6, "k": 1e3, "": 1.0, "c": 1e-2, "m": 1e-3, "µ": 1e-6, "μ": 1e-6, "u": 1e-6,
          "n": 1e-9, "p": 1e-12}
# unidad base → (factor SI, dimensiones)
BASE = {
    "V": (1.0, {"V": 1}),
    "A": (1.0, {"A": 1}),
    "s": (1.0, {"s": 1}),
    "Hz": (1.0, {"s": -1}),
}
SPECIAL = {
    "min": (60.0, {"s": 1}),
    "h": (3600.0, {"s": 1}),
    "1": (1.0, {}),
}

# clases de magnitud que el usuario elige ver en otra unidad
CLASSES = {
    "amplitud": {"V": 1},
    "duracion": {"s": 1},
    "derivada": {"V": 1, "s": -1},
    "integral": {"V": 1, "s": 1},
    "frecuencia": {"s": -1},
}
CLASS_LABEL = {"amplitud": "Amplitud", "duracion": "Tiempo (duraciones, latencias)", "derivada": "Derivada (pendiente)",
               "integral": "Integral y área", "frecuencia": "Frecuencia"}
CHOICES = {
    "amplitud": ("V", "mV", "µV"),
    "duracion": ("s", "ms", "µs"),
    "derivada": ("V/s", "mV/s", "mV/ms", "µV/ms"),
    "integral": ("V·s", "mV·s", "mV·ms", "µV·ms"),
    "frecuencia": ("Hz", "kHz"),
}


class UnitError(ValueError):
    pass


def _norm(u: str) -> str:
    u = (u or "").strip().replace("μ", "µ").replace("*", "·").replace("⋅", "·").replace(" ", "")
    return u


def _token(tok: str) -> tuple[float, dict]:
    if tok in SPECIAL:
        return SPECIAL[tok]
    m = re.fullmatch(r"([A-Za-zµ]*?)(Hz|V|A|s)(\^?(-?\d+))?", tok)
    if not m or m.group(1) not in PREFIX:
        raise UnitError(f"unidad no reconocida: {tok!r}")
    f, dims = BASE[m.group(2)]
    p = int(m.group(4)) if m.group(4) else 1
    f = (PREFIX[m.group(1)] * f) ** p
    return f, {k: v * p for k, v in dims.items()}


def parse(unit: str) -> tuple[float, dict]:
    """(factor SI, dimensiones). «mV/ms» → (1.0, {V: 1, s: -1}). Lanza UnitError si no se reconoce."""
    u = _norm(unit)
    if not u:
        raise UnitError("sin unidad")
    num, *den = u.split("/")
    if len(den) > 1:
        raise UnitError(f"unidad ambigua: {unit!r}")
    factor, dims = 1.0, {}
    for part, sign in ((num, 1), *((d, -1) for d in den)):
        for tok in part.split("·"):
            if not tok:
                raise UnitError(f"unidad no reconocida: {unit!r}")
            f, d = _token(tok)
            factor *= f ** sign
            for k, v in d.items():
                dims[k] = dims.get(k, 0) + sign * v
    return factor, {k: v for k, v in dims.items() if v}


def known(unit: str) -> bool:
    try:
        parse(unit)
        return True
    except UnitError:
        return False


def dimension_class(unit: str) -> str | None:
    try:
        _, d = parse(unit)
    except UnitError:
        return None
    return next((c for c, dd in CLASSES.items() if dd == d), None)


def factor(src: str, dst: str) -> float:
    """Factor f tal que valor_en_dst = f · valor_en_src. Error si las dimensiones difieren."""
    if _norm(src) == _norm(dst):
        return 1.0
    fs, ds = parse(src)
    fd, dd = parse(dst)
    if ds != dd:
        raise UnitError(f"dimensiones distintas: {src} y {dst}")
    return fs / fd


def convert(value, src: str, dst: str):
    if value is None:
        return None
    return value * factor(src, dst)


def to_display(value, unit: str, prefs: dict, key: str | None = None):
    """Convierte (valor, unidad) a la unidad preferida de su clase, si la hay y es compatible.
    Los tiempos absolutos (claves que empiezan por «t_») se dejan en su unidad."""
    if value is None or not prefs or (key and key.startswith("t_")):
        return value, unit
    c = dimension_class(unit)
    dst = prefs.get(c) if c else None
    if not dst or _norm(dst) == _norm(unit):
        return value, unit
    try:
        return convert(value, unit, dst), dst
    except UnitError:
        return value, unit


def fmt(value, unit: str = "", sig: int = 4) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    return f"{value:.{sig}g} {unit}".strip()


def derivative_unit(unit: str, time_unit: str = "s") -> str:
    return f"{unit}/{time_unit}" if unit else f"1/{time_unit}"


def integral_unit(unit: str, time_unit: str = "s") -> str:
    return f"{unit}·{time_unit}" if unit else time_unit
