"""S100 (secciones 41 y 71): la herramienta de publicación produce manifiestos que el programa acepta, y nunca deja
la clave privada en el repositorio."""
import base64
import importlib.util
import json
import os

import pytest

from efanalyzer.update import client as C
from efanalyzer.update import cng

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("publicar_actualizacion",
                                              os.path.join(ROOT, "tools", "publicar_actualizacion.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

pytestmark = pytest.mark.skipif(not cng.available(), reason="sin CNG (solo Windows)")


def test_clave_privada_dentro_del_repositorio_se_rechaza():
    with pytest.raises(P.Rechazo):
        P.cmd_claves("laboratorio", os.path.join(ROOT, "S100", "no_debe_existir"))
    assert not os.path.exists(os.path.join(ROOT, "S100", "no_debe_existir"))


def test_manifiesto_firmado_lo_acepta_el_programa(tmp_path, monkeypatch):
    monkeypatch.delenv("OneDrive", raising=False)
    monkeypatch.delenv("OneDriveConsumer", raising=False)
    monkeypatch.delenv("OneDriveCommercial", raising=False)
    keys = tmp_path / "claves"
    pub = P.cmd_claves("laboratorio", str(keys))
    with pytest.raises(P.Rechazo):  # no sobrescribe una clave existente
        P.cmd_claves("laboratorio", str(keys))
    inst = tmp_path / "Senalidor-1.0.1-instalador-x64.exe"
    inst.write_bytes(os.urandom(4096))
    out = tmp_path / "laboratorio.json"
    P.cmd_manifiesto(str(keys / "laboratorio.clave_privada"), "laboratorio", "1.0.1", 3, str(inst),
                     "https://ejemplo.org/senalidor", str(out))
    man = json.load(open(out, encoding="utf-8"))
    cfg = C.UpdateConfig("laboratorio", "https://ejemplo.org/senalidor/laboratorio.json", {"laboratorio": pub},
                         str(tmp_path / "estado"))
    offer = C.verify_manifest(cfg, man, "1.0.0")
    assert offer.version == "1.0.1" and offer.size == 4096
    # la clave privada no aparece en el manifiesto ni en el módulo de recursos
    priv = (keys / "laboratorio.clave_privada").read_bytes()
    rec = tmp_path / "_claves_confianza.py"
    P.cmd_recursos(str(rec), [f"laboratorio={pub}"])
    for blob in (out.read_bytes(), rec.read_bytes()):
        assert base64.b64encode(priv) not in blob and priv not in blob
    assert "PRUEBA = False" in rec.read_text(encoding="utf-8")


def test_url_http_y_canal_desconocido_se_rechazan(tmp_path):
    with pytest.raises(P.Rechazo):
        P.cmd_manifiesto("x", "laboratorio", "1.0.1", 1, "x", "http://ejemplo.org", str(tmp_path / "m.json"))
    with pytest.raises(P.Rechazo):
        P.cmd_manifiesto("x", "otro", "1.0.1", 1, "x", "https://ejemplo.org", str(tmp_path / "m.json"))
