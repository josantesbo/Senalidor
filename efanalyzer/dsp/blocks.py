"""Cálculo de canales derivados por bloques, de disco a disco.

Para registros que no conviene cargar enteros en memoria (canales mapeados desde la caché), cada
operación de la cadena se aplica por bloques y escribe su resultado en un archivo mapeado:

- Operaciones locales (derivadas, suavizados, escala, inversión, valor absoluto, basal por valor o por
  región): cada bloque se calcula con un margen de muestras vecinas a cada lado igual al radio de la
  operación, y se conserva solo la parte central. Si el margen toca un NaN, se amplía hasta encontrar
  valores finitos, porque la interpolación de NaN usa los vecinos finitos más cercanos. Así cada
  muestra ve exactamente los mismos datos que en el cálculo completo.
- Integral: se arrastra entre bloques el acumulado, la muestra anterior y la fase del reinicio
  (temporizado o por ciclo). La suma es secuencial en ambos casos, de modo que el resultado es
  idéntico bit a bit al de `transforms.integral`, salvo con basal «media», cuya media global se
  obtiene por tramos (diferencias del orden de 1e-16 relativo).
- No se calculan por bloques: filtros de fase cero (pasa banda, notch: dependen de todo el registro en
  ambos sentidos), basal por mediana o por tendencia polinómica. `streamable` lo indica y la cadena
  se calcula en memoria como hasta ahora.
"""
from __future__ import annotations

import os
import shutil
import traceback
import uuid

import numpy as np

from .transforms import OPERATIONS, TransformError, _check

BLOCK = 1 << 20  # muestras por bloque


class BlocksCancelled(Exception):
    pass


def _op(op):
    kind = op.kind if hasattr(op, "kind") else op[0]
    params = dict(op.params if hasattr(op, "params") else op[1])
    return kind, params


def _odd_window(window_ms, fs):
    n = int(round(window_ms * 1e-3 * fs))
    return n + 1 if n % 2 == 0 else n


def _radius(kind: str, params: dict, fs: float) -> int | None:
    """Radio (muestras) de una operación local; None si no es local."""
    if kind in ("invertir", "absoluto", "escala"):
        return 0
    if kind == "basal":
        return 0 if params.get("method", "media_region") in ("valor", "media_region") else None
    if kind == "suavizado":
        n = int(round(params.get("window_ms", 5.0) * 1e-3 * fs))
        if params.get("method", "media_movil") == "media_movil":
            return 0 if n <= 1 else _odd_window(params.get("window_ms", 5.0), fs) // 2
        return _odd_window(params.get("window_ms", 5.0), fs) // 2
    if kind == "derivada":
        method = params.get("method", "central")
        r = int(params.get("window", 3)) // 2 if method == "minimos_cuadrados" else 1
        sm = params.get("smooth_ms", 0.0) or 0.0
        if sm > 0:
            n = int(round(sm * 1e-3 * fs))
            r += 0 if n <= 1 else _odd_window(sm, fs) // 2
        return r
    return None


def streamable(operations, fs: float) -> tuple[bool, str]:
    """¿Se puede calcular la cadena por bloques? Devuelve (sí/no, motivo)."""
    for op in operations:
        kind, params = _op(op)
        if kind not in OPERATIONS:
            return False, f"operación desconocida: {kind}"
        if kind == "integral":
            continue
        if _radius(kind, params, fs) is None:
            if kind in ("pasabanda", "notch"):
                return False, "los filtros de fase cero dependen de todo el registro"
            return False, f"«{OPERATIONS[kind].label}» con estos parámetros necesita todo el registro"
    return True, ""


def _check_space(directory: str, n_bytes: int):
    free = shutil.disk_usage(directory).free
    if free < n_bytes * 1.05 + (64 << 20):
        raise TransformError(f"Espacio insuficiente en {directory}: se necesitan unos "
                             f"{n_bytes / 2 ** 20:.0f} MB y hay {free / 2 ** 20:.0f} MB libres.")


def _new_tmp(directory: str, n: int) -> tuple[str, np.memmap]:
    path = os.path.join(directory, f"blk_{os.getpid()}_{uuid.uuid4().hex}.tmp")
    return path, np.lib.format.open_memmap(path, mode="w+", dtype=np.float64, shape=(n,))


def _halo(x, a: int, b: int, r: int, n: int) -> tuple[int, int]:
    """Límites [ah, bh) del tramo a leer para calcular [a, b) con una operación de radio r.

    Sin NaN basta con r muestras a cada lado. Los NaN se interpolan con los vecinos finitos más
    cercanos, que pueden estar lejos; por eso cada borde del margen debe caer en un tramo de 2r+1
    muestras finitas (o en el extremo del registro). Con eso, todas las muestras de [a, b) ven
    los mismos datos que en el cálculo completo, también en cadenas como suavizado + derivada.
    """
    if r <= 0:
        return a, b
    w = 2 * r + 1
    ah = max(a - r, 0)
    while ah > 0:  # [ah, ah + w) debe ser finito: si no, saltar a la izquierda del primer NaN
        bad = np.flatnonzero(~np.isfinite(np.asarray(x[ah:ah + w])))
        if bad.size == 0:
            break
        ah = max(ah + int(bad[0]) - w, 0)
    bh = min(b + r, n)
    while bh < n:  # [bh − w, bh) debe ser finito: si no, saltar a la derecha del último NaN
        lo = max(bh - w, 0)
        bad = np.flatnonzero(~np.isfinite(np.asarray(x[lo:bh])))
        if bad.size == 0:
            break
        bh = min(lo + int(bad[-1]) + 1 + w, n)
    return ah, bh


def _local_pass(x, out, fs, kind, params, t0, r, block, cancel):
    spec = OPERATIONS[kind]
    n = x.shape[0]
    if kind == "basal":
        params = dict(params)
        params.setdefault("t0", t0)
        if params.get("method", "media_region") == "media_region":
            # la media de la región es global: se calcula una vez con la misma regla de índices
            i0 = int(round((params.get("t_start", 0.0) - params["t0"]) * fs))
            i1 = int(round((params.get("t_end", 0.0) - params["t0"]) * fs))
            i0, i1 = max(min(i0, i1), 0), min(max(i0, i1), n)
            if i1 - i0 < 1:
                raise TransformError("La región basal está vacía o fuera del registro.")
            c = np.nanmean(np.asarray(x[i0:i1], dtype=np.float64))
            for a in range(0, n, block):
                if cancel is not None and cancel.is_set():
                    raise BlocksCancelled()
                b = min(a + block, n)
                out[a:b] = np.asarray(x[a:b], dtype=np.float64) - c
            return
    for a in range(0, n, block):
        if cancel is not None and cancel.is_set():
            raise BlocksCancelled()
        b = min(a + block, n)
        ah, bh = _halo(x, a, b, r, n)
        seg = np.asarray(x[ah:bh], dtype=np.float64)
        y = spec.func(seg, fs, **params)
        out[a:b] = y[a - ah:b - ah]


def _integral_pass(x, out, fs, params, block, cancel):
    """Integral por bloques con estado; reproduce transforms.integral."""
    baseline = params.get("baseline", "ninguna")
    bval = float(params.get("baseline_value", 0.0))
    kind = params.get("kind", "estandar")
    if params.get("rectify", False) and kind == "estandar":
        kind = "absoluto"
    rule = params.get("rule", "trapecio")
    reset = params.get("reset", "auto")
    reset_s = params.get("reset_s", 0.0) or 0.0
    if rule not in ("trapecio", "rectangulo"):
        raise TransformError(f"Regla de integración desconocida: {rule}")
    if kind not in ("estandar", "absoluto", "positivo", "negativo"):
        raise TransformError(f"Tipo de integral desconocido: {kind}")
    if baseline not in ("ninguna", "valor", "media"):
        raise TransformError(f"Opción de basal desconocida: {baseline}")
    if reset == "auto":
        reset = "temporizado" if reset_s > 0 else "ninguno"
    if reset not in ("ninguno", "temporizado", "cada_ciclo"):
        raise TransformError(f"Tipo de reinicio desconocido: {reset}")
    n = x.shape[0]
    dt = 1.0 / fs
    if n < 2:
        out[:] = 0.0
        return
    mean = 0.0
    if baseline == "media":
        s, c = 0.0, 0
        for a in range(0, n, block):
            v = np.asarray(x[a:a + block], dtype=np.float64)
            f = np.isfinite(v)
            s += float(np.sum(v[f]))
            c += int(f.sum())
        mean = s / c if c else np.nan
    seg_len = max(int(round(reset_s * fs)), 1) if reset == "temporizado" else 0
    carry = 0.0         # rectángulo: suma sin dt; trapecio: acumulado con dt
    prev_v = None       # muestra anterior (transformada) para el trapecio
    prev_src = None     # muestra anterior (con basal) para detectar el cruce por cero
    for a in range(0, n, block):
        if cancel is not None and cancel.is_set():
            raise BlocksCancelled()
        b = min(a + block, n)
        src = np.asarray(x[a:b], dtype=np.float64)
        if baseline == "valor":
            src = src - bval
        elif baseline == "media":
            src = src - mean
        if kind == "absoluto":
            v = np.abs(src)
        elif kind == "positivo":
            v = np.where(src > 0, src, 0.0)
        elif kind == "negativo":
            v = np.where(src < 0, src, 0.0)
        else:
            v = src
        m = b - a
        # posiciones locales donde empieza un segmento
        if reset == "temporizado":
            first = (-a) % seg_len
            starts = np.arange(first, m, seg_len)
        elif reset == "cada_ciclo":
            prev = np.r_[prev_src if prev_src is not None else np.nan, src[:-1]]
            starts = np.flatnonzero((src > 0) & (prev <= 0))
            if a == 0:
                starts = np.r_[0, starts[starts > 0]]
        else:
            starts = np.array([0]) if a == 0 else np.array([], dtype=np.int64)
        bounds = np.r_[0, starts, m]
        bounds = np.unique(bounds)
        for p, q in zip(bounds[:-1], bounds[1:]):
            new_seg = (a + p == 0) or (p in starts)
            piece = v[p:q]
            if rule == "rectangulo":
                c0 = 0.0 if new_seg else carry
                acc = np.cumsum(np.r_[c0, piece])[1:]
                out[a + p:a + q] = acc * dt
                carry = float(acc[-1])
            else:
                if new_seg:
                    terms = (piece[1:] + piece[:-1]) * 0.5 * dt
                    acc = np.cumsum(np.r_[0.0, terms])
                    out[a + p:a + q] = acc
                else:
                    pv = np.r_[prev_v, piece]
                    terms = (pv[1:] + pv[:-1]) * 0.5 * dt
                    acc = np.cumsum(np.r_[carry, terms])[1:]
                    out[a + p:a + q] = acc
                carry = float(acc[-1])
            prev_v = float(piece[-1])
        prev_src = float(src[-1])


def apply_operations_blocked(x, fs: float, operations, unit: str, t0: float, out_path: str,
                             block: int = BLOCK, cancel=None, progress=None) -> tuple[np.ndarray, str]:
    """Aplica la cadena por bloques y deja el resultado en `out_path` (.npy). Devuelve (memmap solo
    lectura, unidad). Los intermedios se escriben como *.tmp en la misma carpeta y se borran; si el
    proceso se interrumpe, `prune_cache` los elimina en la siguiente apertura."""
    ok, why = streamable(operations, fs)
    if not ok:
        raise TransformError(f"No se puede calcular por bloques: {why}")
    if not (hasattr(x, "ndim") and x.ndim == 1):
        x = _check(x)
    n = int(x.shape[0])
    directory = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(directory, exist_ok=True)
    ops = [_op(o) for o in operations]
    cur = x
    out = None
    tmp_paths = []
    try:
        for k, (kind, params) in enumerate(ops):
            _check_space(directory, n * 8)
            path, out = _new_tmp(directory, n)
            tmp_paths.append(path)
            if kind == "integral":
                _integral_pass(cur, out, fs, params, block, cancel)
            else:
                _local_pass(cur, out, fs, kind, params, t0, _radius(kind, params, fs), block, cancel)
            out.flush()
            del out
            # Windows no deja borrar un archivo mapeado: soltar el intermedio anterior antes de borrarlo
            cur = None
            if len(tmp_paths) > 1:
                os.remove(tmp_paths.pop(-2))
            cur = np.load(path, mmap_mode="r")
            unit = OPERATIONS[kind].unit_rule(unit)
            if progress is not None:
                progress((k + 1) / max(len(ops), 1))
        if not ops:
            _check_space(directory, n * 8)
            path, out = _new_tmp(directory, n)
            tmp_paths.append(path)
            for a in range(0, n, block):
                out[a:a + block] = np.asarray(x[a:a + block], dtype=np.float64)
            out.flush()
            del out
        final_tmp = tmp_paths[-1]
        cur = None
        os.replace(final_tmp, out_path)
        tmp_paths.pop()
    except BaseException as e:
        # el traceback mantiene vivos los marcos internos y, con ellos, los mapas de los temporales:
        # hay que soltarlos para poder borrar los archivos en Windows
        traceback.clear_frames(e.__traceback__)
        cur = out = None  # noqa: F841
        raise
    finally:
        for p in tmp_paths:
            try:
                os.remove(p)
            except OSError:
                pass
    return np.load(out_path, mmap_mode="r"), unit
