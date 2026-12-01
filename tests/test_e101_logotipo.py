"""E101 · E2: el logotipo es el original del piloto P02-R1, byte a byte (blobs de Git y SHA-256 del icono)."""
import hashlib
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLOBS = {"senalidor.svg": "0e4fdade97c9a40b6c290b52d8020e77410891d2",
         "senalidor_pequeno.svg": "75715894d8f3bc2b12f9233aade6b459a29c14b2",
         "senalidor_mono.svg": "a1c4837ce2ca46972db4dbb0c6fdd9e3c36f3567"}


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_svg_identicos_a_p02_r1():
    for nombre, esperado in BLOBS.items():
        with open(os.path.join(ROOT, "efanalyzer", "resources", nombre), "rb") as fh:
            datos = fh.read().replace(b"\r\n", b"\n")
        assert _git_blob(datos) == esperado, nombre


def test_icono_identico_a_p02_r1():
    with open(os.path.join(ROOT, "packaging", "identidad", "senalidor_P02R1.ico"), "rb") as fh:
        assert hashlib.sha256(fh.read()).hexdigest() == (
            "15daa6be0f0ad1fd2add8406e7e95679319421e554bd26d049eb472aeaf79ef1")
