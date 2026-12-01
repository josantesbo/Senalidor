"""Modelo de datos.

Principio central: los datos originales importados son inmutables (arreglos de
solo lectura). Toda transformación se describe como un canal derivado con su
cadena de operaciones y parámetros, y se recalcula a partir del original.
"""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any

import numpy as np

ROLES = ("electrofisiologia", "ecg", "estimulo", "otro")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def array_sha256(a: np.ndarray, chunk: int = 1 << 20) -> str:
    """SHA-256 de los datos como float64 contiguos, calculado por tramos (no copia el arreglo entero;
    importante con arreglos mapeados en disco). Mismo resultado que hashear a.tobytes()."""
    h = hashlib.sha256()
    flat = np.asarray(a).reshape(-1)
    for i in range(0, flat.size, chunk):
        h.update(np.ascontiguousarray(flat[i:i + chunk], dtype=np.float64).tobytes())
    return h.hexdigest()


def frozen_array(a) -> np.ndarray:
    arr = np.array(a, dtype=np.float64, copy=True)
    arr.setflags(write=False)
    return arr


@dataclass
class Channel:
    """Canal original importado. `data` es de solo lectura."""

    id: str
    name: str
    unit: str
    data: np.ndarray
    role: str = "otro"
    source_column: int | None = None

    def __post_init__(self):
        if self.data.flags.writeable:
            self.data = frozen_array(self.data)
        if self.role not in ROLES:
            self.role = "otro"

    @property
    def sha256(self) -> str:
        # los datos son inmutables: la huella se calcula una vez (antes se recalculaba en cada refresco
        # del árbol, costoso con registros de horas)
        h = self.__dict__.get("_sha256_cache")
        if h is None or self.__dict__.get("_sha256_id") != id(self.data):
            h = array_sha256(self.data)
            self.__dict__["_sha256_cache"] = h
            self.__dict__["_sha256_id"] = id(self.data)
        return h

    def meta(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "unit": self.unit,
            "role": self.role,
            "source_column": self.source_column,
            "n": int(self.data.size),
            "sha256": self.sha256,
        }


@dataclass
class SourceInfo:
    path: str = ""
    sha256: str = ""
    size_bytes: int = 0
    format: str = ""
    imported_at: str = ""
    block_index: int = 0
    import_spec: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    synthetic: bool = False


RESPONSE_TYPES = ("no_determinada", "CNAP", "CMAP", "otra")
EXPERIMENT_FIELDS = (
    # clave, etiqueta
    ("animal_id", "Identificador del animal"),
    ("especie", "Especie"),
    ("cepa", "Cepa / línea"),
    ("sexo", "Sexo"),
    ("grupo", "Grupo experimental"),
    ("tratamiento", "Tratamiento"),
    ("edad_o_tiempo", "Edad o tiempo experimental"),
    ("preparacion", "Preparación"),
    ("nervio_estimulado", "Nervio estimulado"),
    ("tejido_registrado", "Tejido registrado"),
    ("ubicacion_electrodo", "Ubicación del electrodo"),
    ("modalidad_estimulo", "Modalidad de estimulación"),
    ("tipo_respuesta", "Tipo de respuesta"),
    ("condicion", "Condición experimental"),
    ("notas", "Notas"),
)


def default_experiment() -> dict:
    """Metadatos experimentales vacíos. Nada se infiere: el usuario los rellena."""
    d = {k: "" for k, _ in EXPERIMENT_FIELDS}
    d["tipo_respuesta"] = "no_determinada"
    return d


@dataclass
class Recording:
    id: str
    name: str
    fs: float
    t0: float
    channels: list[Channel]
    source: SourceInfo = field(default_factory=SourceInfo)
    experiment: dict = field(default_factory=default_experiment)

    def __post_init__(self):
        if not (self.fs > 0 and np.isfinite(self.fs)):
            raise ValueError("La frecuencia de muestreo debe ser positiva y finita.")
        lens = {c.data.size for c in self.channels}
        if len(lens) > 1:
            raise ValueError("Todos los canales de un registro deben tener la misma longitud.")

    @property
    def n_samples(self) -> int:
        return self.channels[0].data.size if self.channels else 0

    @property
    def duration(self) -> float:
        return self.n_samples / self.fs

    def time(self) -> np.ndarray:
        return self.t0 + np.arange(self.n_samples) / self.fs

    def channel(self, channel_id: str) -> Channel:
        for c in self.channels:
            if c.id == channel_id:
                return c
        raise KeyError(channel_id)

    def index_of_time(self, t: float) -> int:
        i = int(round((t - self.t0) * self.fs))
        return min(max(i, 0), max(self.n_samples - 1, 0))


@dataclass
class Operation:
    kind: str
    params: dict = field(default_factory=dict)


@dataclass
class DerivedChannel:
    """Canal derivado: original + cadena de operaciones. Nunca sobrescribe el original."""

    id: str
    recording_id: str
    source_channel_id: str
    name: str
    operations: list[Operation] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @staticmethod
    def from_dict(d: dict) -> "DerivedChannel":
        ops = [Operation(o["kind"], dict(o.get("params", {}))) for o in d.get("operations", [])]
        return DerivedChannel(
            id=d["id"],
            recording_id=d["recording_id"],
            source_channel_id=d["source_channel_id"],
            name=d["name"],
            operations=ops,
            created_at=d.get("created_at", ""),
        )


MARKER_KINDS = (
    "evento",
    "pico_positivo",
    "pico_negativo",
    "inicio_respuesta",
    "fin_respuesta",
    "R",
    "P_inicio",
    "P_fin",
    "QRS_inicio",
    "QRS_fin",
    "T_pico",
    "T_fin",
    "nota",
)


@dataclass
class Marker:
    id: str
    recording_id: str
    time: float
    kind: str = "nota"
    channel_id: str | None = None
    label: str = ""
    origin: str = "manual"  # manual | automatico | corregido
    group: str = ""  # p. ej. id de evento o de latido

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Region:
    id: str
    recording_id: str
    t_start: float
    t_end: float
    kind: str = "analisis"  # analisis | basal
    label: str = ""

    def __post_init__(self):
        if self.t_end < self.t_start:
            self.t_start, self.t_end = self.t_end, self.t_start

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LogEntry:
    time: str
    action: str
    details: dict = field(default_factory=dict)


@dataclass
class Project:
    name: str = "Proyecto sin título"
    recordings: list[Recording] = field(default_factory=list)
    derived: list[DerivedChannel] = field(default_factory=list)
    markers: list[Marker] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    results: dict[str, Any] = field(default_factory=dict)
    log: list[LogEntry] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)
    path: str | None = None
    dirty: bool = False

    def add_log(self, action: str, **details):
        self.log.append(LogEntry(now_iso(), action, details))
        self.dirty = True

    def recording(self, rec_id: str) -> Recording:
        for r in self.recordings:
            if r.id == rec_id:
                return r
        raise KeyError(rec_id)

    def add_recording(self, rec: Recording):
        self.recordings.append(rec)
        self.add_log(
            "importar_registro",
            recording_id=rec.id,
            name=rec.name,
            source=rec.source.path,
            source_sha256=rec.source.sha256,
            fs=rec.fs,
            n_samples=rec.n_samples,
            channels=[c.meta() for c in rec.channels],
        )

    def comment_markers(self, rec: Recording) -> list["Marker"]:
        """Marcadores 'nota' a partir de los comentarios del archivo (p. ej. LabChart '#')."""
        out = []
        for t, txt in rec.source.metadata.get("comentarios", []):
            out.append(Marker(new_id("mk"), rec.id, float(t), "nota", None, str(txt)[:60], "importado"))
        return out

    def add_derived(self, d: DerivedChannel):
        self.derived.append(d)
        self.add_log(
            "crear_canal_derivado",
            derived_id=d.id,
            source_channel_id=d.source_channel_id,
            operations=[asdict(o) for o in d.operations],
        )

    def remove_derived(self, derived_id: str):
        self.derived = [d for d in self.derived if d.id != derived_id]
        self.add_log("eliminar_canal_derivado", derived_id=derived_id)

    def derived_for(self, rec_id: str) -> list[DerivedChannel]:
        return [d for d in self.derived if d.recording_id == rec_id]

    def markers_for(self, rec_id: str) -> list[Marker]:
        return [m for m in self.markers if m.recording_id == rec_id]

    def regions_for(self, rec_id: str) -> list[Region]:
        return [r for r in self.regions if r.recording_id == rec_id]
