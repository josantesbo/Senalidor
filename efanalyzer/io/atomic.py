"""U01 (GA): exportaciones atómicas.

`atomic_target(path)` da una ruta temporal en una carpeta oculta junto al destino (mismo volumen). El código escribe
ahí uno o varios archivos (un XLSX, o un CSV por tabla con el mismo prefijo). `commit()` los mueve a la carpeta de
destino con `os.replace` y devuelve las rutas finales; si algo falla antes, se borra la carpeta temporal y los
archivos de destino quedan como estaban (un archivo anterior con el mismo nombre no se pierde a medias).
"""
from __future__ import annotations

import errno
import os
import secrets
import shutil


def _make_tmpdir(folder: str, attempts: int = 50) -> str:
    """Carpeta temporal oculta en `folder`, con un número LIMITADO de intentos.

    P01 (D2): `tempfile.mkdtemp` reintenta sin fin en Windows ante PermissionError cuando `os.access` dice que la
    carpeta es escribible (System32, carpetas protegidas, recursos de red): la exportación colgaba el programa."""
    if not os.path.isdir(folder):
        raise FileNotFoundError(errno.ENOENT, "La carpeta de destino no existe", folder)
    for _ in range(attempts):
        p = os.path.join(folder, ".senalidor_tmp_" + secrets.token_hex(6))
        try:
            os.mkdir(p)
            return p
        except FileExistsError:
            continue
        except PermissionError as e:
            if os.path.exists(p):
                continue
            raise PermissionError(errno.EACCES, "Sin permiso para escribir en la carpeta de destino; elija otra "
                                                "carpeta (por ejemplo, Documentos)", folder) from e
    raise FileExistsError(errno.EEXIST, "No se pudo crear un archivo temporal en la carpeta de destino", folder)


class AtomicTarget:
    def __init__(self, path: str):
        self.final = os.path.abspath(path)
        self.folder = os.path.dirname(self.final)
        self.tmpdir = _make_tmpdir(self.folder)
        self.path = os.path.join(self.tmpdir, os.path.basename(self.final))

    def final_of(self, tmp_file: str) -> str:
        return os.path.join(self.folder, os.path.relpath(tmp_file, self.tmpdir))

    def commit(self) -> list[str]:
        out = []
        for root, _, files in os.walk(self.tmpdir):
            for fn in sorted(files):
                src = os.path.join(root, fn)
                dst = self.final_of(src)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(src, dst)
                out.append(dst)
        self.discard()
        return out

    def discard(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.discard()
        return False


def atomic_target(path: str) -> AtomicTarget:
    return AtomicTarget(path)
