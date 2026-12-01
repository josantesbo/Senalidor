"""Extracción segura de un ZIP de registros experimentales.

- Calcula SHA-256 del ZIP y de cada archivo (comprueba también el CRC del ZIP).
- Rechaza rutas absolutas, '..' y nombres duplicados; nunca sobrescribe.
- Extrae a una carpeta nueva y vacía y marca los archivos como de solo lectura.
- Escribe un inventario JSON junto a los archivos extraídos.

Uso: python tools/extraer_registros.py ZIP CARPETA_DESTINO_NUEVA
"""
import hashlib
import json
import os
import stat
import sys
import zipfile
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(zip_path, dest):
    if os.path.exists(dest) and os.listdir(dest):
        raise SystemExit(f"La carpeta destino no está vacía: {dest}")
    os.makedirs(dest, exist_ok=True)
    dest_abs = os.path.realpath(dest)
    inv = {"zip": os.path.abspath(zip_path), "zip_sha256": sha256_file(zip_path),
           "zip_bytes": os.path.getsize(zip_path), "extraido": datetime.now(timezone.utc).astimezone().isoformat(),
           "archivos": []}
    seen = set()
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit(f"CRC incorrecto en {bad}")
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or ":" in name:
                raise SystemExit(f"Ruta no permitida en el ZIP: {name}")
            target = os.path.realpath(os.path.join(dest_abs, *name.split("/")))
            if not target.startswith(dest_abs + os.sep):
                raise SystemExit(f"Ruta fuera del destino: {name}")
            if target.lower() in seen or os.path.exists(target):
                raise SystemExit(f"Nombre duplicado o existente: {name}")
            seen.add(target.lower())
            os.makedirs(os.path.dirname(target), exist_ok=True)
            h = hashlib.sha256()
            with z.open(info) as src, open(target, "xb") as out:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    h.update(chunk)
                    out.write(chunk)
            os.chmod(target, stat.S_IREAD)
            mt = datetime(*info.date_time).isoformat()
            inv["archivos"].append({"ruta_zip": name, "bytes": info.file_size, "sha256": h.hexdigest(),
                                    "fecha_zip": mt, "extension": os.path.splitext(name)[1].lower()})
    with open(os.path.join(dest_abs, "INVENTARIO_SHA256.json"), "x", encoding="utf-8") as f:
        json.dump(inv, f, ensure_ascii=False, indent=1)
    print(json.dumps(inv, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
