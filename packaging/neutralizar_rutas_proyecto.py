"""Quita las rutas absolutas de un proyecto .efproj que se va a empaquetar (L01).

Uso: python neutralizar_rutas_proyecto.py <proyecto.efproj>

El proyecto de demostración del repositorio se creó en el equipo de desarrollo y su manifiesto guarda la ruta
completa del archivo de origen (con la carpeta del usuario). Este script reescribe SOLO la copia que va dentro del
paquete: cada cadena que es una ruta absoluta de Windows se sustituye por su nombre de archivo. Las muestras
(originals/*.npy) se copian byte a byte y sus huellas no cambian. Sale con 1 si después queda alguna ruta absoluta.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

ABS = re.compile(r"^[A-Za-z]:[\\/]|^\\\\")
ANY_ABS = re.compile(r"[A-Za-z]:[\\/][^\"\s]*")


def clean(v):
    if isinstance(v, str):
        if ABS.match(v):
            return os.path.basename(v.replace("/", "\\").rstrip("\\")) or "(ruta eliminada)"
        return ANY_ABS.sub(lambda m: os.path.basename(m.group(0).replace("/", "\\")), v)
    if isinstance(v, list):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def main(path: str) -> int:
    tmp = tempfile.mktemp(suffix=".efproj", dir=os.path.dirname(os.path.abspath(path)))
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "manifest.json":
                man = clean(json.loads(data.decode("utf-8")))
                data = json.dumps(man, ensure_ascii=False, indent=1).encode("utf-8")
            zout.writestr(info, data)
    shutil.move(tmp, path)
    with zipfile.ZipFile(path) as z:
        text = z.read("manifest.json").decode("utf-8")
    left = ANY_ABS.findall(text)
    print(f"{os.path.basename(path)}: rutas absolutas restantes = {len(left)}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
