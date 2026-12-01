"""Cálculo de canales derivados a partir de los originales, con caché.

Si el canal de origen está mapeado desde disco (proyectos grandes o importación directa a disco) y
supera el umbral `EF_BLOQUES_UMBRAL_MB` (256 MB por defecto), la cadena se calcula por bloques y el
resultado queda en la caché de disco (`der_<huella>.npy`, con su SHA-256 en `.json`). Se reutiliza
entre sesiones si la huella coincide; si no, se recalcula. Las cadenas que no se pueden calcular por
bloques (filtros de fase cero, basal por mediana o tendencia) se calculan en memoria.
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from ..dsp import blocks
from ..dsp.transforms import apply_operations
from .model import DerivedChannel, Project, array_sha256

BLOCK_THRESHOLD_BYTES = 256 * 2 ** 20


def _block_threshold() -> int:
    v = os.environ.get("EF_BLOQUES_UMBRAL_MB")
    return int(float(v) * 2 ** 20) if v else BLOCK_THRESHOLD_BYTES


def is_mapped(a) -> bool:
    return isinstance(a, np.memmap) or isinstance(getattr(a, "base", None), np.memmap)


class DerivedCache:
    def __init__(self, cache_dir: str | None = None):
        self._cache: dict[str, tuple[str, np.ndarray, str]] = {}
        self.cache_dir = cache_dir
        self.last_mode: dict[str, str] = {}  # id del derivado → «memoria» | «bloques» | «bloques (caché)»

    @staticmethod
    def _key(d: DerivedChannel) -> str:
        return json.dumps([d.source_channel_id, [(o.kind, o.params) for o in d.operations]], sort_keys=True,
                          default=str)

    def _dir(self) -> str:
        if self.cache_dir:
            return self.cache_dir
        from ..io.project_io import default_cache_dir
        return default_cache_dir()

    def _blocked(self, rec, src, d: DerivedChannel) -> tuple[np.ndarray, str]:
        ops_key = json.dumps([[o.kind, o.params] for o in d.operations], sort_keys=True, default=str)
        h = hashlib.sha256(f"{src.sha256}|{rec.fs!r}|{rec.t0!r}|{ops_key}".encode()).hexdigest()
        directory = self._dir()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"der_{h}.npy")
        meta = path[:-4] + ".json"
        if os.path.exists(path) and os.path.exists(meta):
            try:
                with open(meta, encoding="utf-8") as fh:
                    info = json.load(fh)
                y = np.load(path, mmap_mode="r")
                if y.shape == src.data.shape and array_sha256(y) == info.get("sha256"):
                    os.utime(path)
                    self.last_mode[d.id] = "bloques (caché)"
                    return y, info["unidad"]
                del y
            except (OSError, ValueError, KeyError):
                pass
            for p in (path, meta):  # caché incompleta o alterada: se recalcula
                try:
                    os.remove(p)
                except OSError:
                    pass
        y, unit = blocks.apply_operations_blocked(src.data, rec.fs, d.operations, src.unit, rec.t0, path)
        tmp = meta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"sha256": array_sha256(y), "unidad": unit, "origen_sha256": src.sha256,
                       "operaciones": json.loads(ops_key)}, fh, ensure_ascii=False)
        os.replace(tmp, meta)
        self.last_mode[d.id] = "bloques"
        return y, unit

    def get(self, project: Project, d: DerivedChannel) -> tuple[np.ndarray, str]:
        key = self._key(d)
        hit = self._cache.get(d.id)
        if hit and hit[0] == key:
            return hit[1], hit[2]
        rec = project.recording(d.recording_id)
        src = rec.channel(d.source_channel_id)
        if (is_mapped(src.data) and src.data.nbytes >= _block_threshold()
                and blocks.streamable(d.operations, rec.fs)[0]):
            y, unit = self._blocked(rec, src, d)
        else:
            y, unit = apply_operations(src.data, rec.fs, d.operations, src.unit, rec.t0)
            y = np.asarray(y, dtype=np.float64)
            y.setflags(write=False)
            self.last_mode[d.id] = "memoria"
        self._cache[d.id] = (key, y, unit)
        return y, unit

    def invalidate(self, derived_id: str | None = None):
        if derived_id is None:
            self._cache.clear()
        else:
            self._cache.pop(derived_id, None)


def describe_operations(d: DerivedChannel) -> str:
    parts = []
    for o in d.operations:
        ps = ", ".join(f"{k}={v}" for k, v in o.params.items())
        parts.append(f"{o.kind}({ps})")
    return " → ".join(parts) if parts else "(sin operaciones)"
