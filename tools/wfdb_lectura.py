"""Lector mínimo de registros WFDB (PhysioNet) para las herramientas de validación (N04).

Solo lo necesario para la QT Database: cabecera (.hea), señales en formato 212 y anotaciones en formato MIT
(.q1c, .atr…). No forma parte del programa: lo usa tools/validar_qtdb.py. Sin dependencias fuera de NumPy.

Formato 212: cada 3 bytes guardan dos muestras de 12 bits en complemento a dos; las muestras de las señales van
entrelazadas (una trama = una muestra de cada señal).
Anotaciones MIT: palabras de 16 bits little-endian; 6 bits de código (A) y 10 de intervalo (I) en muestras.
Códigos especiales: 59 SKIP (intervalo de 32 bits en las dos palabras siguientes, palabra alta primero),
60 NUM, 61 SUB, 62 CHN (modifican la anotación anterior), 63 AUX (I bytes de texto, rellenos a par). A = 0 e
I = 0 terminan el archivo.
"""
from __future__ import annotations

import os
import re

import numpy as np

# códigos de anotación de PhysioNet (ecgcodes.h)
WFON, WFOFF, PWAVE, TWAVE, UWAVE = 39, 40, 24, 27, 29
# códigos de latido (QRS): normal, bloqueos, aberrante, extrasístoles, fusiones, escapes, marcapasos, desconocido…
BEAT = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 25, 34, 35, 37, 38, 41}
NON_BEAT = {0, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 27, 28, 29, 30, 31, 32, 33, 36, 39, 40, 42, 43, 44, 45,
            46, 47, 48, 49}
SYMBOL = {1: "N", WFON: "(", WFOFF: ")", PWAVE: "p", TWAVE: "t", UWAVE: "u"}


def read_header(path: str) -> dict:
    """Cabecera .hea: fs, número de muestras y, por señal, archivo, formato, ganancia, basal y nombre.
    Las líneas de comentario (#) no se devuelven: pueden contener datos clínicos del sujeto."""
    with open(path, encoding="latin-1") as fh:
        lines = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    rec = lines[0].split()
    nsig = int(rec[1])
    fs = float(rec[2].split("/")[0])
    nsamp = int(rec[3]) if len(rec) > 3 else None
    sigs = []
    for ln in lines[1:1 + nsig]:
        p = ln.split()
        m = re.match(r"([-\d.eE+]+)(?:\(([-\d]+)\))?", p[2]) if len(p) > 2 else None
        gain = float(m.group(1)) if m and float(m.group(1)) != 0 else 200.0
        adczero = int(p[4]) if len(p) > 4 else 0
        baseline = int(m.group(2)) if m and m.group(2) is not None else adczero
        sigs.append({"archivo": p[0], "formato": p[1], "ganancia": gain, "basal": baseline,
                     "nombre": " ".join(p[8:]) if len(p) > 8 else f"señal {len(sigs)}"})
    return {"fs": fs, "n_senales": nsig, "n_muestras": nsamp, "senales": sigs}


def decode_212(raw: bytes, nsig: int) -> np.ndarray:
    """Bytes en formato 212 → matriz (muestras × señales) de enteros."""
    b = np.frombuffer(raw[: len(raw) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
    s0 = b[:, 0] | ((b[:, 1] & 0x0F) << 8)
    s1 = b[:, 2] | ((b[:, 1] & 0xF0) << 4)
    v = np.empty(b.shape[0] * 2, dtype=np.int32)
    v[0::2], v[1::2] = s0, s1
    v[v > 2047] -= 4096
    n = v.size // nsig * nsig
    return v[:n].reshape(-1, nsig)


def encode_212(d: np.ndarray) -> bytes:
    """Inversa de decode_212 (para pruebas)."""
    v = np.asarray(d, dtype=np.int32).ravel()
    if v.size % 2:
        v = np.append(v, 0)
    v = v & 0xFFF
    a, c = v[0::2], v[1::2]
    out = np.empty((a.size, 3), dtype=np.uint8)
    out[:, 0] = a & 0xFF
    out[:, 1] = ((a >> 8) & 0x0F) | (((c >> 8) & 0x0F) << 4)
    out[:, 2] = c & 0xFF
    return out.tobytes()


def read_signals(record_path: str) -> tuple[dict, np.ndarray]:
    """(cabecera, señales en mV como matriz muestras × señales). record_path sin extensión."""
    h = read_header(record_path + ".hea")
    fmts = {s["formato"] for s in h["senales"]}
    if fmts not in ({"212"}, {"16"}):  # S100: también formato 16 (enteros de 16 bits intercalados, little endian)
        raise ValueError(f"Formato WFDB no admitido por este lector: {sorted(fmts)}")
    with open(os.path.join(os.path.dirname(record_path), h["senales"][0]["archivo"]), "rb") as fh:
        raw = fh.read()
    if fmts == {"212"}:
        d = decode_212(raw, h["n_senales"])
    else:
        v = np.frombuffer(raw[: len(raw) // (2 * h["n_senales"]) * 2 * h["n_senales"]], dtype="<i2")
        d = v.reshape(-1, h["n_senales"]).astype(np.int64)
    if h["n_muestras"]:
        d = d[: h["n_muestras"]]
    x = np.empty(d.shape, dtype=np.float64)
    for j, s in enumerate(h["senales"]):
        x[:, j] = (d[:, j] - s["basal"]) / s["ganancia"]
    return h, x


def decode_annotations(raw: bytes) -> list[tuple[int, int]]:
    """Bytes de un archivo de anotaciones MIT → lista de (muestra, código)."""
    w = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<u2")
    out, t, i = [], 0, 0
    while i < w.size:
        a, n = int(w[i]) >> 10, int(w[i]) & 0x3FF
        i += 1
        if a == 0 and n == 0:
            break
        if a == 59:  # SKIP: 32 bits, palabra alta primero
            if i + 1 >= w.size:
                break
            val = (int(w[i]) << 16) | int(w[i + 1])
            if val >= 1 << 31:
                val -= 1 << 32
            t += val
            i += 2
        elif a in (60, 61, 62):
            continue
        elif a == 63:
            i += (n + 1) // 2
        else:
            t += n
            out.append((t, a))
    return out


def encode_annotations(items: list[tuple[int, int]]) -> bytes:
    """Inversa de decode_annotations (para pruebas): intervalos < 1024 directos; mayores con SKIP."""
    words, t = [], 0
    for s, a in items:
        d = s - t
        if d > 1023 or d < 0:
            words += [59 << 10, (d >> 16) & 0xFFFF, d & 0xFFFF]
            d = 0
        words.append((a << 10) | d)
        t = s
    words.append(0)
    return np.asarray(words, dtype="<u2").tobytes()


def read_annotations(path: str) -> list[tuple[int, int]]:
    with open(path, "rb") as fh:
        return decode_annotations(fh.read())


def waves(annotations: list[tuple[int, int]]) -> list[dict]:
    """Agrupa «( pico )» en ondas: {tipo: 'P'|'QRS'|'T', 'pico', 'inicio' (o None), 'fin' (o None)} en muestras."""
    out = []
    for k, (s, a) in enumerate(annotations):
        if a == PWAVE:
            kind = "P"
        elif a == TWAVE:
            kind = "T"
        elif a in BEAT:
            kind = "QRS"
        else:
            continue
        on = annotations[k - 1][0] if k > 0 and annotations[k - 1][1] == WFON else None
        off = annotations[k + 1][0] if k + 1 < len(annotations) and annotations[k + 1][1] == WFOFF else None
        out.append({"tipo": kind, "pico": s, "inicio": on, "fin": off})
    return out
