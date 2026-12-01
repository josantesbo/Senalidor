"""Importación de TXT/CSV (incluida la exportación de texto de LabChart) y XLSX.

Flujo en dos pasos:
1. `read_table(path)` lee el archivo SIN modificarlo y devuelve una `RawTable`
   con metadatos, nombres de columna, bloques numéricos y advertencias, además de
   una propuesta automática de asignación (`suggest_spec`).
2. `build_recordings(raw, spec)` crea registros inmutables a partir de la
   asignación confirmada o corregida manualmente por el usuario.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field

import numpy as np

from ..core.model import Channel, Recording, SourceInfo, new_id, now_iso, ROLES

NUM_START = re.compile(r"^[\s\"']*[-+]?(\d|\.\d|nan|NaN|inf)")
UNIT_IN_NAME = re.compile(r"^(.*?)[\s]*[\(\[]([^\)\]]+)[\)\]]\s*$")
TIME_NAMES = {"time", "tiempo", "t", "s", "sec", "seconds", "segundos", "time (s)", "tiempo (s)"}


class ImportErrorEF(Exception):
    pass


class ImportCancelled(ImportErrorEF):
    """El usuario canceló la importación; no se creó ningún registro."""


@dataclass
class RawBlock:
    data: np.ndarray  # 2-D (filas, columnas), float64; NaN = vacío/no numérico
    comments: list = field(default_factory=list)  # (fila, texto)
    metadata: dict = field(default_factory=dict)


@dataclass
class RawTable:
    path: str
    format: str
    sha256: str
    size_bytes: int
    delimiter: str | None
    decimal: str
    column_names: list[str]
    metadata: dict
    blocks: list[RawBlock]
    warnings: list[str] = field(default_factory=list)

    @property
    def n_columns(self) -> int:
        return self.blocks[0].data.shape[1] if self.blocks else len(self.column_names)


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CHUNK_ROWS = 200_000  # filas por tramo al convertir texto en números (limita la memoria)


def _detect_encoding(path: str) -> str:
    with open(path, "rb") as f:
        head = f.read(4)
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    try:
        with open(path, encoding="utf-8-sig") as f:
            while f.read(1 << 20):
                pass
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "cp1252"


def _open_text(path: str, enc: str):
    return open(path, encoding=enc, errors="replace" if enc == "cp1252" else "strict", newline=None)


def _sniff(lines: list[str]) -> tuple[str | None, str]:
    """Devuelve (delimitador, separador decimal) a partir de líneas numéricas."""
    data_lines = [ln for ln in lines if NUM_START.match(ln)][:200]
    if not data_lines:
        data_lines = lines[:50]
    tabs = sum(ln.count("\t") for ln in data_lines)
    semis = sum(ln.count(";") for ln in data_lines)
    commas = sum(ln.count(",") for ln in data_lines)
    if tabs:
        delim = "\t"
    elif semis:
        delim = ";"
    elif commas:
        delim = ","
    else:
        delim = None  # espacios
    decimal = "."
    if delim != ",":
        sample = " ".join(data_lines)
        if re.search(r"\d,\d", sample) and not re.search(r"\d\.\d", sample):
            decimal = ","
    return delim, decimal


def _split(line: str, delim: str | None) -> list[str]:
    return line.split(delim) if delim else line.split()


def _to_float(tok: str, decimal: str) -> float:
    tok = tok.strip().strip('"').strip("'").strip()
    if not tok:
        return np.nan
    if decimal == ",":
        tok = tok.replace(",", ".")
    try:
        return float(tok)
    except ValueError:
        return np.nan


def _parse_numeric(lines: list[str], delim: str | None, decimal: str, ncols_hint: int | None) -> tuple[np.ndarray, list]:
    """Convierte líneas numéricas en matriz. Extrae comentarios '#'."""
    comments = []
    clean = []
    for i, ln in enumerate(lines):
        if "#" in ln:
            pos = ln.index("#")
            txt = ln[pos:].strip()
            comments.append((i, txt))
            ln = ln[:pos].rstrip(" ")
            if delim:
                ln = ln.rstrip(delim)  # separador sobrante antes del comentario
        ln = ln.rstrip("\r\n")
        clean.append(ln.strip(" ") if delim else ln.strip())
    if decimal == ",":
        clean = [c.replace(",", ".") for c in clean]
    d = delim if delim else None
    try:
        arr = np.loadtxt(clean, delimiter=d, dtype=np.float64, ndmin=2)
        return arr, comments
    except ValueError:
        pass
    # Ruta lenta y tolerante: celdas vacías o texto -> NaN
    rows = [_split(c, d) for c in clean]
    ncols = ncols_hint or max(len(r) for r in rows)
    arr = np.full((len(rows), ncols), np.nan)
    for i, r in enumerate(rows):
        for j, tok in enumerate(r[:ncols]):
            arr[i, j] = _to_float(tok, ".")
    return arr, comments


def _parse_header_line(line: str, delim: str | None) -> tuple[str, list[str]] | None:
    """Líneas tipo LabChart 'Clave=\\tv1\\tv2'."""
    toks = _split(line.rstrip("\r\n"), delim)
    if not toks:
        return None
    first = toks[0].strip()
    if "=" in first:
        key, _, rest = first.partition("=")
        vals = ([rest.strip()] if rest.strip() else []) + [t.strip() for t in toks[1:]]
        return key.strip(), vals
    return None


class _BlockAcc:
    """Acumula las líneas numéricas de un bloque y las convierte por tramos."""

    def __init__(self, meta, delim, decimal, ncols_hint):
        self.meta, self.delim, self.decimal, self.hint = meta, delim, decimal, ncols_hint
        self.lines: list[str] = []
        self.parts: list[np.ndarray] = []
        self.comments: list = []
        self.nrows = 0

    def add(self, ln: str):
        self.lines.append(ln)
        if len(self.lines) >= CHUNK_ROWS:
            self._convert()

    def _convert(self):
        if not self.lines:
            return
        hint = self.hint or (self.parts[0].shape[1] if self.parts else None)
        arr, com = _parse_numeric(self.lines, self.delim, self.decimal, hint)
        self.comments += [(self.nrows + i, t) for i, t in com]
        self.parts.append(arr)
        self.nrows += arr.shape[0]
        self.lines = []

    def finish(self) -> RawBlock:
        self._convert()
        ncols = max(a.shape[1] for a in self.parts)
        parts = [a if a.shape[1] == ncols else np.hstack([a, np.full((a.shape[0], ncols - a.shape[1]), np.nan)])
                 for a in self.parts]
        data = parts[0] if len(parts) == 1 else np.vstack(parts)
        return RawBlock(data, self.comments, dict(self.meta))


class _DiskBlockAcc(_BlockAcc):
    """Como _BlockAcc, pero escribe cada tramo convertido en un .npy mapeado (orden de columnas, para
    que cada canal sea un tramo contiguo del archivo y no haya que copiarlo a memoria)."""

    def __init__(self, meta, delim, decimal, ncols, nrows, directory):
        super().__init__(meta, delim, decimal, ncols)
        import uuid
        self.ncols, self.expected = int(ncols), int(nrows)
        self.path = os.path.join(directory, f"imp_{os.getpid()}_{uuid.uuid4().hex}.tmp")
        self.mm = np.lib.format.open_memmap(self.path, mode="w+", dtype=np.float64,
                                            shape=(self.expected, self.ncols), fortran_order=True)
        self.n_truncated = 0

    def _convert(self):
        if not self.lines:
            return
        arr, com = _parse_numeric(self.lines, self.delim, self.decimal, self.ncols)
        if arr.shape[1] > self.ncols:
            self.n_truncated += int(np.sum(np.any(np.isfinite(arr[:, self.ncols:]), axis=1)))
            arr = arr[:, :self.ncols]
        k = arr.shape[0]
        if self.nrows + k > self.expected:
            raise ImportErrorEF("El archivo cambió durante la lectura (más filas que en el primer recorrido).")
        self.mm[self.nrows:self.nrows + k, :arr.shape[1]] = arr
        if arr.shape[1] < self.ncols:
            self.mm[self.nrows:self.nrows + k, arr.shape[1]:] = np.nan
        self.comments += [(self.nrows + i, t) for i, t in com]
        self.nrows += k
        self.lines = []

    def finish(self) -> RawBlock:
        self._convert()
        if self.nrows != self.expected:
            raise ImportErrorEF("El archivo cambió durante la lectura (menos filas que en el primer recorrido).")
        self.mm.flush()
        self.mm = None
        data = np.load(self.path, mmap_mode="r")  # solo lectura: los canales serán vistas sin copia
        return RawBlock(data, self.comments, dict(self.meta))


def _scan_blocks(path, enc, delim, progress=None, cancel=None, total=1):
    """Primer recorrido del modo a disco: filas numéricas por bloque y número de columnas (estimado con las
    1000 primeras filas de cada bloque y la fila de nombres, si la hay). Misma segmentación que la lectura."""
    counts, ncols = [], []
    in_block, names_cols = False, 0
    seen = n_lines = 0
    with _open_text(path, enc) as f:
        for ln in f:
            n_lines += 1
            seen += len(ln)
            if n_lines % 50000 == 0:
                if cancel is not None and cancel.is_set():
                    raise ImportCancelled("Importación cancelada por el usuario.")
                if progress is not None:
                    progress(min(0.25 * seen / total, 0.25))
            ln = ln.rstrip("\r\n")
            if not ln.strip():
                continue
            if NUM_START.match(ln):
                if not in_block:
                    counts.append(0)
                    ncols.append(0)
                    in_block = True
                counts[-1] += 1
                if counts[-1] <= 1000:
                    ncols[-1] = max(ncols[-1], len(_split(ln, delim)))
                continue
            if _parse_header_line(ln, delim) is not None:
                in_block = False
                continue
            if not counts and not names_cols:
                names_cols = len(_split(ln, delim))
    return counts, max(ncols + [names_cols, 1])


DISK_THRESHOLD_BYTES = 300 * 2 ** 20  # texto a partir del cual se importa directamente a disco


def _disk_threshold() -> int:
    v = os.environ.get("EF_DISCO_UMBRAL_MB")
    return int(float(v) * 2 ** 20) if v else DISK_THRESHOLD_BYTES


def read_text_table(path: str, progress=None, cancel=None, to_disk: bool | None = None,
                    disk_dir: str | None = None) -> RawTable:
    """progress(fracción 0–1) se llama periódicamente; si cancel (threading.Event) se activa, se lanza
    ImportCancelled antes de devolver nada (no quedan datos a medias).

    to_disk: None = automático (archivos de texto ≥ EF_DISCO_UMBRAL_MB, 300 MB por defecto). En modo a
    disco se recorre el archivo dos veces: la primera cuenta filas por bloque y la segunda convierte cada
    tramo directamente a un .npy mapeado en `disk_dir` (caché de la aplicación por defecto). La memoria
    usada no crece con la duración del registro. Los archivos temporales llevan extensión .tmp: si el
    proceso se interrumpe, la limpieza de la caché los borra; si se cancela, se borran al momento.
    """
    total = max(os.path.getsize(path), 1)
    if to_disk is None:
        to_disk = total >= _disk_threshold()
    if not to_disk:
        return _read_text_table(path, progress, cancel)
    if disk_dir is None:
        from .project_io import default_cache_dir
        disk_dir = default_cache_dir()
    os.makedirs(disk_dir, exist_ok=True)
    created: list[str] = []
    try:
        return _read_text_table(path, progress, cancel, disk_dir=disk_dir, created=created)
    except BaseException as e:
        import traceback
        traceback.clear_frames(e.__traceback__)  # suelta los mapas de memoria para poder borrar
        for p in created:
            try:
                os.remove(p)
            except OSError:
                pass
        raise


def _read_text_table(path: str, progress=None, cancel=None, disk_dir: str | None = None,
                     created: list | None = None) -> RawTable:
    enc = _detect_encoding(path)
    total = max(os.path.getsize(path), 1)
    seen_chars = 0
    n_lines = 0
    head = []
    with _open_text(path, enc) as f:
        for ln in f:
            if ln.strip():
                head.append(ln.rstrip("\r\n"))
            if len(head) >= 500:
                break
    delim, decimal = _sniff(head)
    metadata: dict = {}
    column_names: list[str] = []
    blocks: list[RawBlock] = []
    warnings: list[str] = []
    n_unrecognized = 0
    acc: _BlockAcc | None = None
    cur_meta: dict = {}
    disk = disk_dir is not None
    p0, pk = 0.0, 1.0
    if disk:
        from shutil import disk_usage
        counts, g_cols = _scan_blocks(path, enc, delim, progress, cancel, total)
        need = sum(counts) * g_cols * 8
        free = disk_usage(disk_dir).free
        if free < need * 1.05 + (64 << 20):
            raise ImportErrorEF(f"Espacio insuficiente en {disk_dir}: la importación necesita unos "
                                f"{need / 2 ** 20:.0f} MB y hay {free / 2 ** 20:.0f} MB libres.")
        p0, pk = 0.25, 0.75
    n_trunc = 0
    with _open_text(path, enc) as f:
        for ln in f:
            n_lines += 1
            seen_chars += len(ln)
            if n_lines % 50000 == 0:
                if cancel is not None and cancel.is_set():
                    raise ImportCancelled("Importación cancelada por el usuario.")
                if progress is not None:
                    progress(min(p0 + pk * seen_chars / total, 0.99))
            ln = ln.rstrip("\r\n")
            if not ln.strip():
                continue
            if NUM_START.match(ln):
                if acc is None:
                    if disk:
                        if len(blocks) >= len(counts):
                            raise ImportErrorEF("El archivo cambió durante la lectura (más bloques).")
                        acc = _DiskBlockAcc(cur_meta, delim, decimal, g_cols, counts[len(blocks)], disk_dir)
                        created.append(acc.path)
                    else:
                        acc = _BlockAcc(cur_meta, delim, decimal, len(column_names) or None)
                acc.add(ln)
                continue
            hdr = _parse_header_line(ln, delim)
            if hdr is not None:
                if acc is not None:  # nuevo bloque LabChart
                    blocks.append(acc.finish())
                    n_trunc += getattr(acc, "n_truncated", 0)
                    acc = None
                    cur_meta = {}
                key, vals = hdr
                cur_meta[key] = vals
                metadata.setdefault(key, vals)
                continue
            if acc is None and not blocks and not column_names:
                toks = [t.strip().strip('"') for t in _split(ln, delim)]
                if toks:
                    column_names = toks
                    continue
            n_unrecognized += 1
            if n_unrecognized <= 50:
                warnings.append(f"Línea no reconocida ignorada: {ln[:80]!r}")
    if acc is not None:
        blocks.append(acc.finish())
        n_trunc += getattr(acc, "n_truncated", 0)
        acc = None
    if disk and len(blocks) != len(counts):
        raise ImportErrorEF("El archivo cambió durante la lectura (número de bloques distinto).")
    if n_trunc:
        warnings.append(f"Importación a disco: {n_trunc} filas tenían más columnas que las primeras filas del "
                        f"bloque; las columnas sobrantes se descartaron.")
    if disk:
        warnings.append("Importación directa a disco: los datos se leen desde la caché local, no desde la memoria.")
    if n_unrecognized > 50:
        warnings.append(f"En total se ignoraron {n_unrecognized} líneas no reconocidas (se listan las 50 primeras).")
    if not blocks:
        raise ImportErrorEF("No se encontraron filas numéricas en el archivo.")
    ncols = max(b.data.shape[1] for b in blocks)
    # descartar columnas finales vacías en todos los bloques (separadores sobrantes)
    while ncols > 1 and all(b.data.shape[1] < ncols or np.all(np.isnan(b.data[:, ncols - 1])) for b in blocks):
        ncols -= 1
        for b in blocks:
            b.data = b.data[:, :ncols] if b.data.shape[1] > ncols else b.data
    for b in blocks:
        if b.data.shape[1] < ncols:
            pad = np.full((b.data.shape[0], ncols - b.data.shape[1]), np.nan)
            b.data = np.hstack([b.data, pad])
    if not column_names:
        column_names = _names_from_labchart(metadata, ncols)
    if len(column_names) < ncols:
        column_names = column_names + [f"Columna {i + 1}" for i in range(len(column_names), ncols)]
    column_names = column_names[:ncols]
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "txt"
    return RawTable(
        path=os.path.abspath(path),
        format=ext,
        sha256=file_sha256(path),
        size_bytes=os.path.getsize(path),
        delimiter=delim,
        decimal=decimal,
        column_names=column_names,
        metadata=metadata,
        blocks=blocks,
        warnings=warnings,
    )


def _names_from_labchart(meta: dict, ncols: int) -> list[str]:
    titles = meta.get("ChannelTitle")
    if titles:
        titles = [t for t in titles]
        if len(titles) == ncols - 1:
            return ["Tiempo"] + titles
        if len(titles) == ncols:
            return titles
    return [f"Columna {i + 1}" for i in range(ncols)]


def read_xlsx_table(path: str, sheet: str | None = None) -> RawTable:
    import importlib.util
    if importlib.util.find_spec("openpyxl") is None:  # pragma: no cover
        raise ImportErrorEF("Se requiere openpyxl para leer XLSX.")
    wb = _open_xlsx(path, data_only=True)
    try:
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    metadata: dict = {"Hoja": [ws.title]}
    column_names: list[str] = []
    numeric: list[list] = []
    warnings: list[str] = []
    for r in rows:
        if r is None or all(v is None for v in r):
            continue
        vals = list(r)
        is_num = [isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals]
        if any(is_num):
            numeric.append([float(v) if ok else np.nan for v, ok in zip(vals, is_num)])
        elif not numeric:
            first = str(vals[0]) if vals[0] is not None else ""
            if "=" in first:
                k, _, rest = first.partition("=")
                metadata[k.strip()] = ([rest.strip()] if rest.strip() else []) + [str(v) for v in vals[1:] if v is not None]
            elif not column_names:
                column_names = [str(v) if v is not None else "" for v in vals]
        else:
            warnings.append("Fila no numérica dentro de los datos ignorada.")
    if not numeric:
        raise ImportErrorEF("La hoja no contiene filas numéricas.")
    ncols = max(len(x) for x in numeric)
    arr = np.full((len(numeric), ncols), np.nan)
    for i, x in enumerate(numeric):
        arr[i, : len(x)] = x
    # descartar columnas completamente vacías al final
    while ncols > 1 and np.all(np.isnan(arr[:, ncols - 1])):
        ncols -= 1
    arr = arr[:, :ncols]
    if not column_names:
        column_names = _names_from_labchart(metadata, ncols)
    column_names = (column_names + [f"Columna {i + 1}" for i in range(len(column_names), ncols)])[:ncols]
    column_names = [c if c else f"Columna {i + 1}" for i, c in enumerate(column_names)]
    return RawTable(
        path=os.path.abspath(path), format="xlsx", sha256=file_sha256(path),
        size_bytes=os.path.getsize(path), delimiter=None, decimal=".",
        column_names=column_names, metadata=metadata, blocks=[RawBlock(arr)], warnings=warnings,
    )


def _open_xlsx(path: str, data_only: bool = False):
    """Abre un libro XLSX; un archivo dañado o que no es XLSX da un aviso claro (N05; antes, BadZipFile)."""
    import zipfile
    import openpyxl
    try:
        return openpyxl.load_workbook(path, read_only=True, data_only=data_only)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError) as e:
        raise ImportErrorEF(f"El archivo no es un libro XLSX válido o está dañado ({type(e).__name__}). "
                            "Ábralo en Excel y guárdelo de nuevo, o expórtelo como TXT o CSV.") from e


def xlsx_sheets(path: str) -> list[str]:
    wb = _open_xlsx(path)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def read_table(path: str, sheet: str | None = None, progress=None, cancel=None, to_disk: bool | None = None,
               disk_dir: str | None = None) -> RawTable:
    if not os.path.isfile(path):
        raise ImportErrorEF(f"No existe el archivo: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return read_xlsx_table(path, sheet)
    if ext == ".adicht":
        raise ImportErrorEF(
            "Los archivos .adicht no se leen directamente: es un formato propietario y no hay en este equipo "
            "una biblioteca de lectura verificada de ADInstruments. Exporte el registro desde LabChart como "
            "texto (Archivo > Exportar… > Texto) e impórtelo."
        )
    return read_text_table(path, progress, cancel, to_disk=to_disk, disk_dir=disk_dir)


# ---------------------------------------------------------------------------
# Propuesta automática de asignación
# ---------------------------------------------------------------------------

def _split_name_unit(name: str) -> tuple[str, str]:
    m = UNIT_IN_NAME.match(name.strip())
    if m:
        return m.group(1).strip() or name, m.group(2).strip()
    return name.strip(), ""


def _units_from_meta(meta: dict, nchan: int) -> list[str]:
    units = meta.get("UnitName")
    if units and len(units) >= nchan:
        return [u.strip() for u in units[:nchan]]
    rng = meta.get("Range")
    if rng and len(rng) >= nchan:
        out = []
        for r in rng[:nchan]:
            parts = r.strip().split()
            out.append(parts[-1] if len(parts) >= 2 else "")
        return out
    return [""] * nchan


def _interval_from_meta(meta: dict) -> float | None:
    iv = meta.get("Interval")
    if not iv:
        return None
    m = re.match(r"\s*([-+0-9.eE,]+)\s*(\w*)", iv[0])
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    unit = m.group(2).lower()
    scale = {"s": 1.0, "": 1.0, "ms": 1e-3, "us": 1e-6, "µs": 1e-6}.get(unit, 1.0)
    return val * scale if val > 0 else None


def looks_like_time(col: np.ndarray) -> bool:
    c = col[np.isfinite(col)]
    if c.size < 3:
        return False
    d = np.diff(c)
    return bool(np.all(d > 0) and (np.std(d) <= 1e-3 * abs(np.mean(d)) + 1e-12))


def suggest_spec(raw: RawTable) -> dict:
    """Propone asignación de columnas. El usuario puede corregirla en la GUI."""
    data0 = raw.blocks[0].data
    if isinstance(data0, np.memmap) or isinstance(getattr(data0, "base", None), np.memmap):
        data0 = np.asarray(data0[:200_000])  # importación a disco: la propuesta se basa en el inicio
    names = list(raw.column_names)
    notes = []  # M01 (B5): decisiones de la propuesta que el usuario debe conocer
    time_col = None
    for j, nm in enumerate(names):
        base, _ = _split_name_unit(nm)
        if nm.strip().lower() in TIME_NAMES or base.strip().lower() in TIME_NAMES:
            if looks_like_time(data0[:, j]):
                time_col = j
                break
            notes.append(f"La columna «{nm}» parece de tiempo pero no es creciente y uniforme (reinicio, hueco o "
                         "valor no numérico): se importó como canal y no se usó para el tiempo.")
    if time_col is None and data0.shape[1] > 1 and looks_like_time(data0[:, 0]):
        time_col = 0
    interval = _interval_from_meta(raw.metadata)
    if raw.metadata.get("Interval") and not interval:
        notes.append(f"«Interval={raw.metadata['Interval'][0]}» no es un intervalo de muestreo válido (debe ser "
                     "positivo); se ignoró.")
    fs = None
    if interval:
        fs = 1.0 / interval
    elif time_col is not None:
        d = np.diff(data0[:, time_col])
        d = d[np.isfinite(d) & (d > 0)]
        if d.size:
            fs = 1.0 / float(np.median(d))
    chan_cols = [j for j in range(data0.shape[1]) if j != time_col]
    meta_units = _units_from_meta(raw.metadata, len(chan_cols))
    channels = []
    for k, j in enumerate(chan_cols):
        if np.all(np.isnan(data0[:, j])):
            notes.append(f"La columna «{names[j]}» no tiene ningún valor numérico: no se importó como canal.")
            continue
        base, unit = _split_name_unit(names[j])
        # prioridad: UnitName= explícito > unidad entre paréntesis en el nombre > unidad de Range=
        explicit = raw.metadata.get("UnitName")
        if explicit and len(explicit) > k and explicit[k].strip():
            paren = unit
            unit = explicit[k].strip()
            if paren and paren != unit:
                base = names[j].strip()  # el paréntesis no era la unidad: forma parte del nombre
        unit = unit or meta_units[k]
        low = base.lower()
        role = "ecg" if ("ecg" in low or "ekg" in low) else (
            "estimulo" if ("estim" in low or "stim" in low) else "electrofisiologia")
        channels.append({"column": j, "name": base or f"Canal {k + 1}", "unit": unit, "role": role})
    return {
        "time_column": time_col,
        "fs": fs,
        "fs_source": "Interval (metadatos)" if interval else ("columna de tiempo" if fs else "sin determinar"),
        "channels": channels,
        "blocks": "todos",
        "avisos_propuesta": notes,
    }


def _time_checks_chunked(t, fs: float, chunk: int = 1_000_000) -> list[str]:
    """Mismas comprobaciones que el modo en memoria, por tramos (columna de tiempo mapeada).

    La mediana del intervalo se toma del primer millón de intervalos (en memoria se usa el registro
    entero); la variación máxima y la monotonía se comprueban en todo el registro.
    """
    n = t.shape[0]
    if n < 2:
        return []
    out = []
    med = None
    bad = False
    dmin, dmax = np.inf, -np.inf
    for a in range(0, n - 1, chunk):
        seg = np.asarray(t[a:min(a + chunk + 1, n)], dtype=np.float64)
        d = np.diff(seg)
        if np.any(~np.isfinite(d)) or np.any(d <= 0):
            bad = True
            break
        if med is None:
            med = float(np.median(d))
        dmin, dmax = min(dmin, float(d.min())), max(dmax, float(d.max()))
    if bad:
        return ["La columna de tiempo no es estrictamente creciente (posible reinicio o hueco)."]
    jit = max(abs(dmax - med), abs(dmin - med)) / med
    if abs(1.0 / med - fs) / fs > 1e-3:
        out.append(f"La frecuencia indicada ({fs:g} Hz) difiere de la deducida de la columna de tiempo ({1 / med:g} Hz).")
    if jit > 1e-3:
        out.append(f"Muestreo no uniforme: variación máxima del intervalo {jit * 100:.2f} %.")
    return out


def build_recordings(raw: RawTable, spec: dict, name: str | None = None, synthetic: bool | None = None) -> list[Recording]:
    """Crea registros inmutables (uno por bloque) según la asignación `spec`."""
    fs = spec.get("fs")
    if not fs or fs <= 0:
        why = ""
        if spec.get("fs_source") == "sin determinar":
            why = (" No se pudo deducir: el archivo no tiene «Interval=» y no hay una columna de tiempo creciente "
                   "(puede estar dañado, truncado o tener un reinicio del tiempo). Indíquela en el diálogo de importación.")
        raise ImportErrorEF("Debe indicar una frecuencia de muestreo válida (Hz)." + why)
    chans = spec.get("channels") or []
    if not chans:
        raise ImportErrorEF("Debe asignar al menos un canal.")
    for c in chans:
        if c.get("role", "otro") not in ROLES:
            c["role"] = "otro"
    tcol = spec.get("time_column")
    which = spec.get("blocks", "todos")
    idxs = range(len(raw.blocks)) if which == "todos" else [int(i) for i in (which if isinstance(which, (list, tuple)) else [which])]
    base_name = name or os.path.splitext(os.path.basename(raw.path))[0]
    if synthetic is None:
        synthetic = "SINTETICO" in os.path.basename(raw.path).upper() or any(
            "SINTETICO" in k.upper() for k in raw.metadata)
    recs = []
    for bi in idxs:
        blk = raw.blocks[bi]
        warnings = list(raw.warnings) + [w for w in (spec.get("avisos_propuesta") or []) if w not in raw.warnings]
        data = blk.data
        t0 = 0.0
        mapped = isinstance(data, np.memmap) or isinstance(getattr(data, "base", None), np.memmap)
        if tcol is not None and mapped:
            t = data[:, tcol]
            if np.isfinite(t[0]):
                t0 = float(t[0])
            warnings += _time_checks_chunked(t, fs)
        elif tcol is not None:
            t = data[:, tcol]
            if np.isfinite(t[0]):
                t0 = float(t[0])
            d = np.diff(t)
            if d.size:
                if np.any(~np.isfinite(d)) or np.any(d <= 0):
                    warnings.append("La columna de tiempo no es estrictamente creciente (posible reinicio o hueco).")
                else:
                    med = float(np.median(d))
                    jit = float(np.max(np.abs(d - med)) / med)
                    if abs(1.0 / med - fs) / fs > 1e-3:
                        warnings.append(
                            f"La frecuencia indicada ({fs:g} Hz) difiere de la deducida de la columna de tiempo ({1 / med:g} Hz).")
                    if jit > 1e-3:
                        warnings.append(f"Muestreo no uniforme: variación máxima del intervalo {jit * 100:.2f} %.")
        comments = []
        for row_i, txt in blk.comments:
            if 0 <= row_i < data.shape[0]:
                tc = float(data[row_i, tcol]) if tcol is not None and np.isfinite(data[row_i, tcol]) \
                    else t0 + row_i / fs
                comments.append([tc, txt.lstrip("#*").strip() or txt])
        channels = []
        for c in chans:
            col = int(c["column"])
            arr = data[:, col]
            n_nan = n_inf = 0
            for a in range(0, arr.shape[0], CHUNK_ROWS * 5):
                seg = arr[a:a + CHUNK_ROWS * 5]
                n_nan += int(np.sum(np.isnan(seg)))
                n_inf += int(np.sum(np.isinf(seg)))
            if n_nan:
                warnings.append(f"Canal '{c['name']}': {n_nan} valores vacíos o no numéricos (NaN conservados).")
            if n_inf:  # M01 (B5): antes se contaban como NaN
                warnings.append(f"Canal '{c['name']}': {n_inf} valores infinitos (±inf) conservados; las medidas que "
                                "los incluyan no serán finitas.")
            name = c.get("name") or f"Columna {col + 1}"
            # S100 (S17): dos columnas con el mismo nombre se distinguen; los resultados se guardan por la etiqueta del
            # canal y, con nombres iguales, el cálculo del segundo pisaba al del primero
            taken = [ch.name for ch in channels]
            if name in taken:
                k = 2
                while f"{name} ({k})" in taken:
                    k += 1
                warnings.append(f"Columnas con el mismo nombre «{name}»: la columna {col + 1} se importa como "
                                f"«{name} ({k})». Compruebe cuál es cuál y renómbrelas si hace falta.")
                name = f"{name} ({k})"
            if not str(c.get("unit", "") or "").strip():
                warnings.append(f"Canal '{name}' sin unidad: no se supone ninguna (indíquela en las propiedades del "
                                "canal si la conoce).")
            channels.append(Channel(new_id("ch"), name, c.get("unit", ""), arr, c.get("role", "otro"), col))
        src = SourceInfo(
            path=raw.path, sha256=raw.sha256, size_bytes=raw.size_bytes, format=raw.format,
            imported_at=now_iso(), block_index=bi, import_spec=_jsonable(spec),
            metadata={**{k: v for k, v in {**raw.metadata, **blk.metadata}.items()}, "comentarios": comments},
            warnings=warnings, synthetic=bool(synthetic),
        )
        label = base_name if len(raw.blocks) == 1 else f"{base_name} · bloque {bi + 1}"
        recs.append(Recording(new_id("rec"), label, float(fs), t0, channels, src))
    return recs


def _jsonable(spec: dict) -> dict:
    out = {}
    for k, v in spec.items():
        if isinstance(v, (np.floating, np.integer)):
            v = v.item()
        out[k] = v
    return out


def export_timestamp(rec: Recording):
    """Fecha/hora de ExcelDateTime de una exportación de LabChart (o None)."""
    from datetime import datetime
    v = rec.source.metadata.get("ExcelDateTime")
    if not v or len(v) < 2:
        return None
    for fmt in ("%d/%m/%Y %H:%M:%S.%f", "%m/%d/%Y %H:%M:%S.%f", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
        try:
            return datetime.strptime(v[1].strip(), fmt)
        except ValueError:
            continue
    return None


def combine_recordings(recs: list[Recording], name: str | None = None, max_seconds_apart: float = 1.0) -> Recording:
    """Une exportaciones de canales de UN mismo registro en un solo Recording alineado por tiempo.

    Requisitos (si alguno falla se lanza ImportErrorEF, no se combina):
    - misma frecuencia de muestreo;
    - tiempos de inicio en la misma rejilla de muestreo (diferencia múltiplo de 1/fs, ±1 %);
    - fecha/hora de exportación (ExcelDateTime) presente en todos y a ≤ max_seconds_apart s.
    El nombre de los archivos no interviene. Las muestras sin dato de un canal quedan como NaN.
    Los datos se copian sin modificar; la procedencia de cada archivo queda en los metadatos.
    """
    if len(recs) < 2:
        raise ImportErrorEF("Se necesitan al menos dos exportaciones para combinar.")
    fs = recs[0].fs
    if any(abs(r.fs - fs) > 1e-9 * fs for r in recs):
        raise ImportErrorEF("Las exportaciones tienen distinta frecuencia de muestreo: no se combinan.")
    stamps = [export_timestamp(r) for r in recs]
    if any(s is None for s in stamps):
        raise ImportErrorEF("Alguna exportación no tiene ExcelDateTime: no se puede confirmar que sean del mismo "
                            "registro y momento.")
    span = (max(stamps) - min(stamps)).total_seconds()
    if span > max_seconds_apart:
        raise ImportErrorEF(f"Las exportaciones se hicieron con {span:.1f} s de diferencia (máximo "
                            f"{max_seconds_apart:g} s): no se puede confirmar que sean del mismo registro.")
    t_min = min(r.t0 for r in recs)
    offs = []
    for r in recs:
        o = (r.t0 - t_min) * fs
        if abs(o - round(o)) > 0.01:
            raise ImportErrorEF("Los tiempos de inicio no caen en la misma rejilla de muestreo.")
        offs.append(int(round(o)))
    n = max(o + r.n_samples for o, r in zip(offs, recs))
    channels, sources = [], []
    for o, r in zip(offs, recs):
        for c in r.channels:
            data = np.full(n, np.nan)
            data[o:o + r.n_samples] = c.data
            channels.append(Channel(new_id("ch"), c.name, c.unit, data, c.role, c.source_column))
        sources.append({"archivo": r.source.path, "sha256": r.source.sha256, "t0": r.t0, "muestras": r.n_samples,
                        "desplazamiento_muestras": o, "canales": [c.name for c in r.channels],
                        "ExcelDateTime": r.source.metadata.get("ExcelDateTime"),
                        "comentarios": r.source.metadata.get("comentarios", [])})
    names = [c.name for c in channels]
    if len(set(names)) != len(names):
        raise ImportErrorEF(f"Hay canales con el mismo nombre ({names}): renómbrelos antes de combinar.")
    comments = sorted({(round(t, 9), txt) for r in recs for t, txt in r.source.metadata.get("comentarios", [])})
    warnings = [f"Combinado de {len(recs)} exportaciones; {sum(o > 0 for o in offs)} canal(es) empiezan después "
                f"del primero y quedan con NaN al inicio o al final."]
    src = SourceInfo(path="; ".join(r.source.path for r in recs), sha256="; ".join(r.source.sha256 for r in recs),
                     size_bytes=sum(r.source.size_bytes for r in recs), format="combinado", imported_at=now_iso(),
                     import_spec={"combinado": sources},
                     metadata={"ExcelDateTime": recs[0].source.metadata.get("ExcelDateTime"),
                               "comentarios": [list(c) for c in comments], "exportaciones": sources},
                     warnings=warnings + [w for r in recs for w in r.source.warnings],
                     synthetic=all(r.source.synthetic for r in recs))
    return Recording(new_id("rec"), name or os.path.commonprefix([r.name for r in recs]).strip() or recs[0].name,
                     fs, t_min, channels, src)


def import_file(path: str, spec_overrides: dict | None = None) -> list[Recording]:
    """Atajo no interactivo: lee, propone asignación y construye registros."""
    raw = read_table(path)
    spec = suggest_spec(raw)
    if spec_overrides:
        spec.update(spec_overrides)
    return build_recordings(raw, spec)
