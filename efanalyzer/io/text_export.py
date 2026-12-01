"""Exportaciones de texto con perfiles verificados: separador, separador decimal, codificación y cifras.

Cuatro exportaciones separadas: mediciones, señales, eventos (marcadores con sus tiempos) y metadatos con
parámetros. Las señales se escriben por tramos en un archivo temporal que solo sustituye al destino al terminar
y tras comprobar el número de filas: una cancelación o un error no dejan un archivo truncado con el nombre final.
"""
from __future__ import annotations

import io
import json
import os

import numpy as np

PROFILES = {
    "csv": {"etiqueta": "CSV internacional (coma; punto decimal; UTF-8)", "sep": ",", "decimal": ".",
            "encoding": "utf-8-sig", "ext": ".csv"},
    "csv_es": {"etiqueta": "CSV para Excel en español (punto y coma; coma decimal; UTF-8)", "sep": ";",
               "decimal": ",", "encoding": "utf-8-sig", "ext": ".csv"},
    "tab": {"etiqueta": "Texto tabulado (punto decimal; UTF-8)", "sep": "\t", "decimal": ".", "encoding": "utf-8",
            "ext": ".txt"},
    "tab_es": {"etiqueta": "Texto tabulado (coma decimal; UTF-8)", "sep": "\t", "decimal": ",", "encoding": "utf-8",
               "ext": ".txt"},
    "tab_ansi": {"etiqueta": "Texto tabulado para programas antiguos que no leen UTF-8 (punto decimal; Windows-1252; "
                             "símbolos sin equivalente sustituidos y listados en el archivo)", "sep": "\t",
                 "decimal": ".", "encoding": "cp1252", "ext": ".txt"},
}

# Sustituciones para codificaciones de un byte (N06, DEF-N06-03). Solo símbolos con un equivalente que conserva el
# significado; cada sustitución se lista en la cabecera del archivo. Un carácter que no está aquí y no cabe en la
# codificación detiene la exportación (ExportEncodingError): no se cambia nada en silencio.
SUSTITUCIONES = {
    "−": "-",                    # signo menos → guion-menos
    "∛": "raíz cúbica de ",      # ∛
    "√": "raíz cuadrada de ",    # √
    "≥": ">=", "≤": "<=", "≠": "!=",
    "≈": "aprox. ",              # ≈
    "→": "->", "←": "<-",
    "∩": " intersección ",       # ∩
    "Δ": "Delta ", "δ": "delta ", "σ": "sigma", "π": "pi", "τ": "tau", "α": "alfa",
    "β": "beta", "η": "eta", "ρ": "rho", "∞": "infinito",
    " ": " ", " ": " ", "‑": "-",  # espacios finos y guion sin corte
}


class ExportCancelled(Exception):
    pass


class ExportEncodingError(ValueError):
    """Hay caracteres que la codificación elegida no admite y que no tienen una sustitución definida."""


def encodable_text(values, encoding: str, used: dict | None = None):
    """Devuelve una función que adapta un texto a `encoding` con SUSTITUCIONES y anota en `used` lo sustituido.

    Lanza ExportEncodingError con la lista de caracteres sin equivalente. Para UTF-8 no cambia nada."""
    if encoding.lower().replace("_", "-") in ("utf-8", "utf-8-sig", "utf8"):
        return lambda s: s
    used = used if used is not None else {}
    missing = {}

    def fix(s: str) -> str:
        out = []
        for ch in s:
            try:
                ch.encode(encoding)
                out.append(ch)
            except UnicodeEncodeError:
                if ch in SUSTITUCIONES:
                    used[ch] = SUSTITUCIONES[ch]
                    out.append(SUSTITUCIONES[ch])
                else:
                    missing[ch] = missing.get(ch, 0) + 1
                    out.append(ch)
        return "".join(out)

    for v in values:  # comprobación previa: si algo no cabe, no se escribe nada
        if isinstance(v, str):
            fix(v)
    if missing:
        import unicodedata
        lst = ", ".join(f"«{c}» ({unicodedata.name(c, hex(ord(c)))}, {n} vez/veces)" for c, n in missing.items())
        raise ExportEncodingError(
            f"La codificación {encoding} no admite estos caracteres y no tienen una sustitución definida: {lst}. "
            "Exporte en UTF-8 (perfiles CSV o texto tabulado), que los conserva.")
    return fix


def _texts(header, rows, meta):
    yield from (h for h in header if isinstance(h, str))
    for r in rows:
        yield from (v for v in r if isinstance(v, str))
    for k, v in (meta or {}).items():
        yield k
        yield v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)


def check_profile(p: dict):
    """Un perfil es válido si el separador de campos no coincide con el decimal ni aparece en él."""
    if p["sep"] == p["decimal"]:
        raise ValueError("El separador de campos y el decimal no pueden ser el mismo carácter.")
    if p["sep"] not in (",", ";", "\t") or p["decimal"] not in (".", ","):
        raise ValueError("Separador o decimal no admitido.")
    "x".encode(p["encoding"])


def _num(v, digits: int, dec: str) -> str:
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "1" if v else "0"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        if not np.isfinite(v):
            return "NaN" if np.isnan(v) else ("Inf" if v > 0 else "-Inf")
        s = f"{float(v):.{digits}g}"
        return s.replace(".", dec) if dec != "." else s
    return None


def _cell(v, p: dict, digits: int) -> str:
    s = _num(v, digits, p["decimal"])
    if s is not None:
        return s
    s = str(v)
    if s.startswith(("=", "+", "-", "@")):
        s = "'" + s  # texto, nunca fórmula
    if any(ch in s for ch in (p["sep"], '"', "\n", "\r")):
        s = '"' + s.replace('"', '""') + '"'
    return s


def _line(values, p, digits) -> str:
    return p["sep"].join(_cell(v, p, digits) for v in values) + "\n"


def _adapt(values, fix):
    return [fix(v) if isinstance(v, str) else v for v in values]


def substitution_note(used: dict, literal: bool = False) -> str:
    """Lista de sustituciones. En el archivo (literal=False) el original va por su código y nombre Unicode, porque
    la codificación de destino no puede escribirlo; en pantalla (literal=True) también el propio símbolo."""
    import unicodedata
    return "; ".join((f"«{a}» " if literal else "") + f"U+{ord(a):04X} {unicodedata.name(a, '')} -> «{b.strip()}»"
                     for a, b in sorted(used.items()))


def write_rows(path: str, header: list[str], rows, profile: str | dict = "csv", meta: dict | None = None,
               digits: int = 15, report: dict | None = None) -> int:
    """Escribe una tabla. Con una codificación de un byte, los símbolos sin equivalente se sustituyen según
    SUSTITUCIONES y se listan en la línea «# caracteres_sustituidos»; si alguno no tiene sustitución, lanza
    ExportEncodingError sin dejar archivo. `report`, si se da, recibe {'sustituidos': {carácter: sustituto}}."""
    p = PROFILES[profile] if isinstance(profile, str) else profile
    check_profile(p)
    rows = [list(r) for r in rows]
    used: dict = {}
    fix = encodable_text(_texts(header, rows, meta), p["encoding"], used)
    header = _adapt(header, fix)
    rows = [_adapt(r, fix) for r in rows]
    meta2 = {}
    for k, v in (meta or {}).items():
        meta2[fix(k)] = fix(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))
    if used:
        meta2["caracteres_sustituidos"] = (f"Codificación {p['encoding']}: " + substitution_note(used)
                                           + ". El archivo en UTF-8 conserva los símbolos originales.")
    if report is not None:
        report["sustituidos"] = dict(used)
    tmp = path + ".part"
    n = 0
    try:
        with open(tmp, "w", encoding=p["encoding"], errors="strict", newline="") as f:
            for k, v in meta2.items():
                f.write(_line([f"# {k}", v], p, digits))
            f.write(_line(header, p, digits))
            for r in rows:
                f.write(_line(r, p, digits))
                n += 1
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return n


def write_signals(path: str, t: np.ndarray, columns: dict, units: dict, profile: str | dict = "tab",
                  meta: dict | None = None, digits: int = 10, time_digits: int = 12, progress=None, chunk: int = 50_000,
                  cancel=None) -> int:
    """Tiempo + columnas, por tramos. progress(hechas, total); cancel() → True detiene (ExportCancelled)."""
    p = PROFILES[profile] if isinstance(profile, str) else profile
    check_profile(p)
    names = list(columns)
    n = int(t.size)
    for k in names:
        if np.asarray(columns[k]).size != n:
            raise ValueError(f"El canal «{k}» no tiene la misma longitud que el eje de tiempo.")
    head = ["Tiempo (s)"] + [f"{k} ({units.get(k, '')})".replace(" ()", "") for k in names]
    used: dict = {}
    fix = encodable_text(_texts(head, [], meta), p["encoding"], used)
    meta2 = {fix(k): fix(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))
             for k, v in (meta or {}).items()}
    if used:
        meta2["caracteres_sustituidos"] = (f"Codificación {p['encoding']}: " + substitution_note(used)
                                           + ". El archivo en UTF-8 conserva los símbolos originales.")
    tmp = path + ".part"
    written = 0
    dec = p["decimal"]
    tf, vf = f"%.{time_digits}g", f"%.{digits}g"
    try:
        with open(tmp, "w", encoding=p["encoding"], errors="strict", newline="") as f:
            for k, v in meta2.items():
                f.write(_line([f"# {k}", v], p, digits))
            f.write(_line(_adapt(head, fix), p, digits))
            for a in range(0, n, chunk):
                b = min(a + chunk, n)
                block = np.column_stack([t[a:b]] + [np.asarray(columns[k][a:b], dtype=float) for k in names])
                buf = io.StringIO()
                np.savetxt(buf, block, fmt=[tf] + [vf] * len(names), delimiter=p["sep"])
                s = buf.getvalue().replace("nan", "NaN").replace("inf", "Inf")
                f.write(s.replace(".", dec) if dec != "." else s)
                written += b - a
                if progress is not None:
                    progress(written, n)
                if cancel is not None and cancel():
                    raise ExportCancelled()
        if written != n:
            raise IOError(f"Se escribieron {written} de {n} filas.")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return written


def read_back_rows(path: str, profile: str | dict) -> int:
    """Filas de datos de un archivo escrito con write_signals/write_rows (sin metadatos ni encabezado)."""
    p = PROFILES[profile] if isinstance(profile, str) else profile
    with open(path, encoding=p["encoding"]) as f:
        lines = [ln for ln in f if ln.strip() and not ln.startswith("# ")]
    return max(len(lines) - 1, 0)
