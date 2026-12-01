"""Archivo de proyecto `.efproj` (ZIP).

Contenido (formato 2, desde la versión 0.2):
- manifest.json  → metadatos, procedencia, canales derivados (definiciones),
                    marcadores, regiones, resultados y bitácora.
- originals/<rec_id>/<canal_id>.npy → copia de cada canal original, SIN comprimir (ZIP_STORED).
Formato 1 (versión 0.1): originals/<rec_id>.npz; se sigue leyendo.

Proyectos grandes (≥ umbral, 512 MB por defecto o EF_MMAP_UMBRAL_MB): cada canal se extrae una vez a una
caché de solo lectura fuera de OneDrive (%LOCALAPPDATA%/efanalyzer/cache/<sha256>.npy) y se abre con
memmap: el sistema solo lee de disco las partes que se usan. Nunca se mapea el propio .efproj, así que
guardar (que reemplaza el archivo) no choca con el bloqueo de archivos mapeados de Windows.

Los canales derivados no se guardan como datos: se guardan sus operaciones y
se recalculan al abrir. Al abrir se verifica la huella SHA-256 de cada canal
original; si no coincide, la apertura falla.
"""
from __future__ import annotations

import io
import json
import os
import zipfile
from dataclasses import asdict

import numpy as np

from .. import __version__
from ..buildinfo import build_record
from ..core.model import (Channel, DerivedChannel, LogEntry, Marker, Project, Recording, Region, SourceInfo,
                          default_experiment,
                          array_sha256, now_iso)

FORMAT_VERSION = 2
EXT = ".efproj"
MMAP_THRESHOLD = 512 * 2 ** 20  # bytes de datos originales a partir de los cuales se usa la caché mapeada


def default_cache_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "efanalyzer", "cache")


def _threshold() -> int:
    v = os.environ.get("EF_MMAP_UMBRAL_MB")
    return int(float(v) * 2 ** 20) if v else MMAP_THRESHOLD


CACHE_MAX_BYTES = 20 * 2 ** 30  # tamaño máximo de la caché; EF_CACHE_MAX_GB lo cambia


def _cache_limit() -> int:
    v = os.environ.get("EF_CACHE_MAX_GB")
    return int(float(v) * 2 ** 30) if v else CACHE_MAX_BYTES


def prune_cache(cache_dir: str | None = None, max_bytes: int | None = None,
                keep: set[str] | frozenset = frozenset()) -> dict:
    """Borra los archivos de caché usados hace más tiempo hasta quedar por debajo de max_bytes.

    Nunca borra los de `keep` (huellas del proyecto abierto) ni los que Windows tiene en uso; los
    temporales huérfanos (*.tmp) se borran siempre. Devuelve un resumen con lo borrado y lo conservado.
    """
    cache_dir = cache_dir or default_cache_dir()
    max_bytes = _cache_limit() if max_bytes is None else max_bytes
    out = {"borrados": 0, "bytes_liberados": 0, "en_uso": 0, "total_final": 0}
    if not os.path.isdir(cache_dir):
        return out
    files = []
    for f in os.listdir(cache_dir):
        p = os.path.join(cache_dir, f)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if f.endswith(".tmp"):
            try:
                os.remove(p)
                out["borrados"] += 1
                out["bytes_liberados"] += st.st_size
            except OSError:
                out["en_uso"] += 1
                files.append((st.st_mtime, st.st_size, p, True))
            continue
        files.append((st.st_mtime, st.st_size, p, f[:-4] in keep))
    total = sum(s for _, s, _, _ in files)
    for mtime, size, p, protected in sorted(files):
        if total <= max_bytes:
            break
        if protected:
            continue
        try:
            os.remove(p)
        except OSError:
            out["en_uso"] += 1
            continue
        total -= size
        out["borrados"] += 1
        out["bytes_liberados"] += size
    out["total_final"] = total
    return out


class ProjectFileError(Exception):
    pass


def _default(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, tuple):
        return list(o)
    raise TypeError(type(o))


def save_project(project: Project, path: str) -> str:
    if not path.lower().endswith(EXT):
        path += EXT
    _write_project(project, path, extra_log=LogEntry(now_iso(), "guardar_proyecto", {"path": path}))
    project.log.append(LogEntry(now_iso(), "guardar_proyecto", {"path": path}))
    project.path = path
    project.dirty = False
    return path


# ------------------------------------------------------------------ recuperación tras interrupciones

def recovery_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "efanalyzer", "recuperacion")
    os.makedirs(d, exist_ok=True)
    return d


def recovery_path(project: Project, directory: str | None = None) -> str:
    import hashlib
    ident = os.path.abspath(project.path) if project.path else f"sin_guardar|{project.created_at}|{project.name}"
    h = hashlib.sha256(ident.encode("utf-8")).hexdigest()[:16]
    return os.path.join(directory or recovery_dir(), f"recuperacion_{h}{EXT}")


def _channels_in_file(path: str) -> dict:
    """{(rec_id, canal_id): sha256} de un .efproj de formato 2 (para no duplicar datos en la copia)."""
    try:
        with zipfile.ZipFile(path) as z:
            man = json.loads(z.read("manifest.json").decode("utf-8"))
            if int(man.get("format_version", 1)) < 2:
                return {}
            names = set(z.namelist())
            return {(rm["id"], cm["id"]): cm["sha256"] for rm in man["recordings"] for cm in rm["channels"]
                    if f"originals/{rm['id']}/{cm['id']}.npy" in names}
    except (OSError, zipfile.BadZipFile, KeyError, ValueError):
        return {}


def autosave(project: Project, directory: str | None = None) -> str:
    """Copia de recuperación del estado actual, sin cambiar el proyecto (ni su ruta ni «cambios sin guardar»).

    Los canales que ya están en el último .efproj guardado no se copian: la recuperación los lee de allí y
    comprueba su huella. Los registros importados después de guardar sí se incluyen.
    """
    target = recovery_path(project, directory)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    base = os.path.abspath(project.path) if project.path and os.path.exists(project.path) else None
    skip = _channels_in_file(base) if base else {}
    _write_project(project, target, skip=skip, recovery={"base": base, "guardado": now_iso(),
                                                         "nombre": project.name})
    return target


def list_recoveries(directory: str | None = None) -> list[dict]:
    out = []
    d = directory or recovery_dir()
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not (f.startswith("recuperacion_") and f.endswith(EXT)):
            continue
        p = os.path.join(d, f)
        try:
            with zipfile.ZipFile(p) as z:
                man = json.loads(z.read("manifest.json").decode("utf-8"))
            info = dict(man.get("recuperacion") or {})
            info.update(path=p, nombre=man.get("name", ""), registros=len(man.get("recordings", [])),
                        modificado=os.path.getmtime(p))
            out.append(info)
        except (OSError, zipfile.BadZipFile, KeyError, ValueError):
            continue
    return out


def discard_recovery(project: Project, directory: str | None = None):
    try:
        os.remove(recovery_path(project, directory))
    except OSError:
        pass


def _write_project(project: Project, path: str, skip: dict | None = None, recovery: dict | None = None,
                   extra_log: LogEntry | None = None):
    """Escribe el .efproj en `path` (temporal + reemplazo atómico; el anterior queda como .bak) sin modificar
    el objeto Project. `skip`: canales que no se copian (copia de recuperación con proyecto base)."""
    skip = skip or {}
    manifest = {
        "formato": "efanalyzer-proyecto",
        "format_version": FORMAT_VERSION,
        "app_version": __version__,
        "app_build": build_record(),
        # R1-E: las versiones anteriores a 0.9.0a1 ignoran la exclusión de registros del informe; las posteriores
        # pueden avisar con este campo (las anteriores no lo leen: no hay protección retroactiva)
        **({"requiere_version_minima": {"version": "0.9.0a1", "motivo": "registros excluidos de informes y "
                                        "exportaciones"}}
           if (project.results.get("alcance_exportacion") or {}).get("excluidos") else {}),
        "name": project.name,
        "created_at": project.created_at,
        "saved_at": now_iso(),
        "recordings": [],
        "derived": [d.to_dict() for d in project.derived],
        "markers": [m.to_dict() for m in project.markers],
        "regions": [r.to_dict() for r in project.regions],
        "results": project.results,
        "log": [asdict(e) for e in project.log] + ([asdict(extra_log)] if extra_log else []),
    }
    if recovery:
        manifest["recuperacion"] = recovery
    tmp = path + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for rec in project.recordings:
                manifest["recordings"].append({
                    "id": rec.id, "name": rec.name, "fs": rec.fs, "t0": rec.t0,
                    "channels": [c.meta() for c in rec.channels],
                    "source": asdict(rec.source),
                    "experiment": dict(rec.experiment),
                })
                for c in rec.channels:
                    if skip.get((rec.id, c.id)) == c.sha256:
                        continue  # ya está, idéntico, en el proyecto base
                    info = zipfile.ZipInfo(f"originals/{rec.id}/{c.id}.npy", date_time=(2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_STORED  # sin comprimir: extracción a caché sin coste de CPU
                    with z.open(info, "w", force_zip64=True) as f:
                        np.lib.format.write_array(f, np.asarray(c.data, dtype=np.float64), allow_pickle=False)
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1, default=_default))
    except BaseException:
        try:
            os.remove(tmp)  # escritura incompleta (disco lleno, cancelación): no se toca el proyecto existente
        except OSError:
            pass
        raise
    if os.path.exists(path) and not recovery:
        bak = path + ".bak"
        try:
            os.replace(path, bak)
        except OSError:
            pass
    os.replace(tmp, path)
    return path


def _cached_array(z: zipfile.ZipFile, member: str, sha: str, cache_dir: str) -> np.ndarray:
    """Extrae el .npy del canal a la caché (si falta o está alterado) y lo devuelve mapeado, solo lectura."""
    os.makedirs(cache_dir, exist_ok=True)
    target = os.path.join(cache_dir, f"{sha}.npy")
    for attempt in (0, 1):
        if not os.path.exists(target):
            tmp = f"{target}.{os.getpid()}.tmp"
            with z.open(member) as src, open(tmp, "wb") as dst:
                for chunk in iter(lambda: src.read(1 << 22), b""):
                    dst.write(chunk)
            os.replace(tmp, target)
        arr = np.load(target, mmap_mode="r")
        if array_sha256(arr) == sha:
            try:
                os.utime(target)  # marca de uso reciente para prune_cache
            except OSError:
                pass
            return arr
        del arr  # caché alterada: se descarta y se extrae de nuevo una vez
        try:
            os.remove(target)
        except OSError:
            break
    raise ProjectFileError("Integridad comprometida: un canal no coincide con su huella SHA-256 "
                           f"(archivo de caché {target}).")


def load_project(path: str, mmap_threshold: int | None = None, cache_dir: str | None = None) -> Project:
    """Abre un .efproj (formatos 1 y 2) verificando la huella de cada canal original.

    mmap_threshold (bytes): con formato 2 y datos ≥ umbral, los canales se abren mapeados desde la caché.
    M03: cualquier daño del archivo (JSON roto, claves ausentes, canal truncado…) se informa como ProjectFileError
    con un mensaje claro, nunca como una excepción interna. El archivo no se modifica.
    """
    import zlib
    try:
        return _load_project(path, mmap_threshold, cache_dir)
    except ProjectFileError:
        raise
    except (KeyError, ValueError, TypeError, EOFError, IndexError, zipfile.BadZipFile, zlib.error) as e:
        raise ProjectFileError(f"El proyecto está dañado o incompleto y no se puede abrir ({type(e).__name__}: {e}). "
                               "Pruebe con la copia anterior (.bak) o con una copia de recuperación.") from e


def _load_project(path: str, mmap_threshold: int | None, cache_dir: str | None) -> Project:
    try:
        z = zipfile.ZipFile(path, "r")
    except (zipfile.BadZipFile, OSError) as e:
        raise ProjectFileError(f"No es un proyecto válido: {e}") from e
    with z:
        try:
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
        except KeyError as e:
            raise ProjectFileError("El proyecto no contiene manifest.json") from e
        if manifest.get("formato") != "efanalyzer-proyecto":
            raise ProjectFileError("Formato de proyecto desconocido.")
        if int(manifest.get("format_version", 0)) > FORMAT_VERSION:
            raise ProjectFileError("El proyecto fue creado con una versión más reciente del programa.")
        version = int(manifest.get("format_version", 1))
        total = sum(int(cm.get("n", 0)) * 8 for rm in manifest["recordings"] for cm in rm["channels"])
        thr = _threshold() if mmap_threshold is None else mmap_threshold
        use_mmap = version >= 2 and total >= thr
        cache_dir = cache_dir or default_cache_dir()
        names = set(z.namelist())
        base_path = (manifest.get("recuperacion") or {}).get("base")
        base_z = None
        recs = []
        for rm in manifest["recordings"]:
            chans = []
            npz = np.load(io.BytesIO(z.read(f"originals/{rm['id']}.npz"))) if version < 2 else None
            for cm in rm["channels"]:
                member = f"originals/{rm['id']}/{cm['id']}.npy"
                src_z = z
                if version >= 2 and member not in names:
                    # copia de recuperación: el canal está en el proyecto guardado del que partió
                    if not base_path or not os.path.exists(base_path):
                        raise ProjectFileError(f"Falta el canal '{cm['name']}' y no se encuentra el proyecto "
                                               f"base de la recuperación ({base_path}).")
                    if base_z is None:
                        base_z = zipfile.ZipFile(base_path, "r")
                    if member not in base_z.namelist():
                        raise ProjectFileError(f"El proyecto base ya no contiene el canal '{cm['name']}'.")
                    src_z = base_z
                if version < 2:
                    data = np.array(npz[cm["id"]], dtype=np.float64)
                elif use_mmap:
                    data = _cached_array(src_z, member, cm["sha256"], cache_dir)
                else:
                    with src_z.open(member) as f:
                        data = np.lib.format.read_array(f, allow_pickle=False)
                if not use_mmap and array_sha256(data) != cm["sha256"]:
                    raise ProjectFileError(
                        f"Integridad comprometida: el canal '{cm['name']}' no coincide con su huella SHA-256.")
                chans.append(Channel(cm["id"], cm["name"], cm["unit"], data, cm.get("role", "otro"),
                                     cm.get("source_column")))
            if npz is not None:
                npz.close()
            src = SourceInfo(**{k: v for k, v in rm.get("source", {}).items() if k in SourceInfo.__dataclass_fields__})
            exp = default_experiment()
            exp.update(rm.get("experiment") or {})  # proyectos de N01 no tienen metadatos experimentales
            recs.append(Recording(rm["id"], rm["name"], float(rm["fs"]), float(rm["t0"]), chans, src, exp))
        if base_z is not None:
            base_z.close()
    p = Project(
        name=manifest.get("name", "Proyecto"),
        recordings=recs,
        derived=[DerivedChannel.from_dict(d) for d in manifest.get("derived", [])],
        markers=[Marker(**m) for m in manifest.get("markers", [])],
        regions=[Region(**r) for r in manifest.get("regions", [])],
        results=manifest.get("results", {}),
        log=[LogEntry(**e) for e in manifest.get("log", [])],
        created_at=manifest.get("created_at", ""),
        path=os.path.abspath(path),
    )
    p.log.append(LogEntry(now_iso(), "abrir_proyecto", {"path": os.path.abspath(path)}))
    # R1-E: versión que lo guardó y requisitos declarados (no se guardan de nuevo: el próximo guardado escribe los suyos)
    p.__dict__["_guardado_con"] = manifest.get("app_version")
    p.__dict__["_requiere"] = manifest.get("requiere_version_minima")
    if use_mmap:
        keep = {cm["sha256"] for rm in manifest["recordings"] for cm in rm["channels"]}
        pr = prune_cache(cache_dir, keep=keep)
        if pr["borrados"]:
            p.log.append(LogEntry(now_iso(), "limpiar_cache", pr))
    p.dirty = False
    if manifest.get("recuperacion"):
        # se abre como el proyecto original con cambios sin guardar: al guardar, se escribe sobre él
        rinfo = manifest["recuperacion"]
        p.path = rinfo.get("base")
        p.dirty = True
        p.log.append(LogEntry(now_iso(), "recuperar_proyecto", {"copia": os.path.abspath(path),
                                                                 "copia_de": rinfo.get("guardado")}))
    return p
