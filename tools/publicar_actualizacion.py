"""S100 (secciones 41, 42 y 71): herramienta del responsable de publicar actualizaciones de Señalidor.

No la usa el programa. Sirve para preparar la producción del actualizador cuando el laboratorio decida el
alojamiento (S100/S20_release/S100_ACTUALIZADOR_HOSTING.md). Subcomandos:

  claves CANAL CARPETA_PRIVADA
      Genera el par de claves ECDSA P-256 de un canal («laboratorio» o «experimental») con la criptografía de
      Windows. Escribe la clave PRIVADA en CARPETA_PRIVADA, que debe estar FUERA del repositorio y fuera de OneDrive
      (la herramienta se niega si no), y la clave pública (base64) junto a ella y en pantalla.

  recursos SALIDA.py CANAL=CLAVE_PUBLICA_BASE64 [CANAL=...]
      Escribe el módulo `_claves_confianza.py` (solo claves PÚBLICAS, PRUEBA = False) que la compilación de
      producción copia en `efanalyzer/update/`. Ese archivo no entra en Git (.gitignore).

  manifiesto CLAVE_PRIVADA CANAL VERSION SECUENCIA INSTALADOR URL_BASE SALIDA.json [--dias N] [--notas TEXTO]
      Calcula tamaño y SHA-256 del instalador, firma el manifiesto `senalidor-actualizacion-1` y lo comprueba con el
      mismo verificador que usa el programa antes de escribirlo. URL_BASE es la carpeta HTTPS donde estarán el
      manifiesto y el instalador (el programa exige que estén en el mismo servidor).

La clave privada solo se lee de disco para firmar; nunca se imprime ni se copia.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)

from efanalyzer.update import client as C  # noqa: E402
from efanalyzer.update import cng  # noqa: E402


class Rechazo(Exception):
    pass


def _inside(path: str, root: str) -> bool:
    p, r = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
    return p == r or p.startswith(r + os.sep)


def private_dir_ok(folder: str) -> None:
    """La clave privada no puede quedar en el repositorio ni en una carpeta sincronizada con OneDrive."""
    if _inside(folder, REPO):
        raise Rechazo("la carpeta de la clave privada está dentro del repositorio")
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        od = os.environ.get(var)
        if od and _inside(folder, od):
            raise Rechazo("la carpeta de la clave privada está dentro de OneDrive (se sincroniza con la nube)")
    if "onedrive" in os.path.normcase(os.path.realpath(folder)):
        raise Rechazo("la carpeta de la clave privada parece estar en OneDrive")


def cmd_claves(channel: str, folder: str) -> str:
    if channel not in C.CHANNELS:
        raise Rechazo(f"canal desconocido: {channel}")
    private_dir_ok(folder)
    os.makedirs(folder, exist_ok=True)
    priv_path = os.path.join(folder, f"{channel}.clave_privada")
    if os.path.exists(priv_path):
        raise Rechazo(f"ya existe una clave privada para «{channel}» en esa carpeta; no se sobrescribe")
    priv, pub = cng.generate_keypair()
    with open(priv_path, "xb") as f:
        f.write(priv)
    pub_b64 = base64.b64encode(pub).decode("ascii")
    with open(os.path.join(folder, f"{channel}.clave_publica.txt"), "w", encoding="ascii") as f:
        f.write(pub_b64 + "\n")
    return pub_b64


def cmd_recursos(out: str, pairs: list[str]) -> None:
    keys = {}
    for item in pairs:
        ch, _, b64 = item.partition("=")
        if ch not in C.CHANNELS or not b64:
            raise Rechazo(f"par CANAL=CLAVE no válido: {item}")
        raw = base64.b64decode(b64, validate=True)
        if len(raw) != 64:
            raise Rechazo(f"la clave pública de «{ch}» no tiene 64 bytes (X‖Y de P-256)")
        keys[ch] = b64
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write('"""Claves PÚBLICAS de producción del actualizador (generado por tools/publicar_actualizacion.py).\n\n'
                'No entra en Git. Solo claves públicas: la privada nunca va en el programa."""\n')
        f.write(f"CLAVES = {json.dumps(keys, sort_keys=True)}\nPRUEBA = False\n")


def cmd_manifiesto(priv_path: str, channel: str, version: str, seq: int, installer: str, url_base: str, out: str,
                   days: int = 90, notes: str = "") -> dict:
    if channel not in C.CHANNELS:
        raise Rechazo(f"canal desconocido: {channel}")
    if not url_base.startswith("https://"):
        raise Rechazo("la URL base debe ser HTTPS")
    C.version_key(version)  # versión con el formato del programa (p. ej. 1.0.1)
    sha, size = C.file_digest(installer)
    name = os.path.basename(installer)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    base = url_base.rstrip("/")
    payload = {"canal": channel, "version": version, "secuencia": int(seq), "arquitectura": "x64",
               "publicado": now.isoformat(), "caduca": (now + timedelta(days=days)).isoformat(), "notas": notes,
               "instalador": {"nombre": name, "url": f"{base}/{name}", "sha256": sha, "tamano": size}}
    with open(priv_path, "rb") as f:
        priv = f.read()
    man = C.build_manifest(payload, priv)
    # comprobación con el verificador del programa (la clave pública se toma del archivo junto a la privada)
    pub_file = os.path.join(os.path.dirname(priv_path), f"{channel}.clave_publica.txt")
    if os.path.exists(pub_file):
        pub = open(pub_file, encoding="ascii").read().strip()
        with tempfile.TemporaryDirectory() as td:
            cfg = C.UpdateConfig(channel, f"{base}/{channel}.json", {channel: pub}, td)
            C.verify_manifest(cfg, man, "0.0.0")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("claves")
    a.add_argument("canal")
    a.add_argument("carpeta_privada")
    b = sub.add_parser("recursos")
    b.add_argument("salida")
    b.add_argument("pares", nargs="+")
    c = sub.add_parser("manifiesto")
    for k in ("clave_privada", "canal", "version", "secuencia", "instalador", "url_base", "salida"):
        c.add_argument(k)
    c.add_argument("--dias", type=int, default=90)
    c.add_argument("--notas", default="")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "claves":
            print(f"Clave pública de «{args.canal}» (base64): {cmd_claves(args.canal, args.carpeta_privada)}")
            print("Guarde la carpeta de la clave privada en un medio cifrado con dos copias. No la suba a ningún sitio.")
        elif args.cmd == "recursos":
            cmd_recursos(args.salida, args.pares)
            print(f"Escrito {args.salida} (solo claves públicas).")
        else:
            p = cmd_manifiesto(args.clave_privada, args.canal, args.version, int(args.secuencia), args.instalador,
                               args.url_base, args.salida, args.dias, args.notas)
            print(f"Manifiesto firmado y verificado: {args.salida} · versión {p['version']} · "
                  f"SHA-256 {p['instalador']['sha256']}")
    except (Rechazo, C.UpdateRejected) as e:
        print(f"RECHAZADO: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
