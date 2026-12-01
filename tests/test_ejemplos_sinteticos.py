"""Los ejemplos de datos_sinteticos/ son exactamente lo que genera el programa (menú «Datos sintéticos de
demostración…»), y su solución JSON coincide: si el generador cambia, hay que regenerar ambos a la vez."""
import hashlib
import json
import os

from efanalyzer.synthetic.generators import generate_dataset

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def test_ejemplos_reproducibles(tmp_path):
    made = generate_dataset(str(tmp_path))
    for p in made:
        name = os.path.basename(p)
        assert _sha(p) == _sha(os.path.join(ROOT, "datos_sinteticos", name)), name
    gen = json.load(open(tmp_path / "SINTETICO_soluciones.json", encoding="utf-8"))
    repo = json.load(open(os.path.join(ROOT, "datos_sinteticos", "SINTETICO_soluciones.json"), encoding="utf-8"))
    assert gen == repo
