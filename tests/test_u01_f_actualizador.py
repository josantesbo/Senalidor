"""U01 (puerta GF): cliente de actualizaciones firmado. Claves EXCLUSIVAMENTE de prueba, generadas en cada
ejecución; servidor HTTP local en 127.0.0.1. No se instala nada (el lanzamiento usa un Popen simulado)."""
import base64
import hashlib
import http.server
import json
import os
import threading
from datetime import datetime, timedelta, timezone

import pytest

from efanalyzer.update import client as C
from efanalyzer.update import cng

pytestmark = pytest.mark.skipif(not cng.available(), reason="CNG solo en Windows")

NAME2 = "Senalidor-0.9.0a2-instalador-x64.exe"


class _Handler(http.server.BaseHTTPRequestHandler):
    files = {}
    cut_after = {}  # ruta -> bytes enviados antes de cortar la conexión (simula interrupción)

    def log_message(self, *a):
        pass

    def do_GET(self):
        data = self.files.get(self.path)
        if data is None:
            self.send_error(404)
            return
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            self.send_response(200)
        body = data[start:]
        cut = self.cut_after.pop(self.path, None)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body if cut is None else body[:cut])


@pytest.fixture(scope="module")
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture(scope="module")
def keys():
    return {ch: cng.generate_keypair() for ch in C.CHANNELS}


def _payload(base, version="0.9.0a2", channel="laboratorio", seq=2, data=b"x" * 300_000, name=NAME2, **kw):
    now = datetime.now(timezone.utc)
    p = {"canal": channel, "version": version, "secuencia": seq, "arquitectura": "x64",
         "publicado": now.isoformat(), "caduca": (now + timedelta(days=30)).isoformat(),
         "notas": "Prueba", "instalador": {"nombre": name, "url": f"{base}/{name}",
                                            "sha256": hashlib.sha256(data).hexdigest(), "tamano": len(data)}}
    for k, v in kw.items():
        p[k] = v
    return p


@pytest.fixture
def cfg(tmp_path, server, keys):
    return C.UpdateConfig("laboratorio", f"{server}/laboratorio.json",
                          {ch: base64.b64encode(pub).decode() for ch, (_, pub) in keys.items()},
                          str(tmp_path / "estado"), allow_loopback_http=True)


def _publish(server, keys, payload, channel_key="laboratorio", path="/laboratorio.json", data=None):
    man = C.build_manifest(payload, keys[channel_key][0])
    _Handler.files[path] = json.dumps(man).encode()
    if data is not None:
        _Handler.files["/" + payload["instalador"]["nombre"]] = data
    return man


def test_version_key_orden():
    vs = ["0.8.0a2", "0.8.0b1", "0.8.0rc1", "0.8.0", "0.9.0a1", "1.0.0"]
    assert sorted(vs, key=C.version_key) == vs
    with pytest.raises(C.UpdateRejected):
        C.version_key("0.8")


def test_aceptacion_y_descarga_verificada(cfg, server, keys):
    data = os.urandom(300_000)
    _publish(server, keys, _payload(server, data=data), data=data)
    offer = C.check(cfg, "0.8.0a2")
    assert offer.version == "0.9.0a2" and offer.size == len(data)
    path = C.download(cfg, offer)
    assert open(path, "rb").read() == data and os.path.isfile(path + ".manifiesto.json")
    calls = []
    C.launch_installer(cfg, offer, path, consent=True, popen=lambda a: calls.append(a) or type("P", (), {})())
    assert calls and calls[0][0] == path and "/CLOSEAPPLICATIONS" in calls[0]
    assert C.load_state(cfg)["instalados"][-1]["version"] == "0.9.0a2"


def test_sin_version_nueva_devuelve_none(cfg, server, keys):
    _publish(server, keys, _payload(server, version="0.8.0a2"))
    assert C.check(cfg, "0.8.0a2") is None


@pytest.mark.parametrize("case,reason", [
    ("firma_alterada", "firma_invalida"), ("sin_firma", "sin_firma"), ("clave_de_otro_canal", "firma_invalida"),
    ("canal_en_carga", "canal_distinto"), ("arquitectura", "arquitectura"), ("downgrade", "downgrade"),
    ("caducado", "caducado"), ("http_remoto", "url_no_confiable"), ("otro_servidor", "url_no_confiable"),
    ("nombre", "nombre"), ("formato", "formato")])
def test_rechazos(cfg, server, keys, case, reason):
    p = _payload(server)
    key = "laboratorio"
    if case == "clave_de_otro_canal":
        key = "experimental"
    elif case == "canal_en_carga":
        p["canal"] = "experimental"
    elif case == "arquitectura":
        p["arquitectura"] = "arm64"
    elif case == "downgrade":
        p["version"] = "0.7.0"
    elif case == "caducado":
        p["publicado"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()  # R1: coherente
        p["caduca"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    elif case == "http_remoto":
        p["instalador"]["url"] = "http://ejemplo.invalid/" + NAME2
    elif case == "otro_servidor":
        p["instalador"]["url"] = "https://otro.invalid/" + NAME2
    elif case == "nombre":
        p["instalador"]["nombre"] = "malware.exe"
    man = C.build_manifest(p, keys[key][0])
    if case == "firma_alterada":
        body = json.loads(base64.b64decode(man["carga"]))
        body["instalador"]["sha256"] = "0" * 64
        man["carga"] = base64.b64encode(json.dumps(body, sort_keys=True).encode()).decode()
    elif case == "sin_firma":
        del man["firma"]
    elif case == "formato":
        man["formato"] = "otro"
    with pytest.raises(C.UpdateRejected) as e:
        C.verify_manifest(cfg, man, "0.8.0a2")
    assert e.value.reason == reason


def test_repeticion_de_manifiesto_antiguo(cfg, server, keys):
    _publish(server, keys, _payload(server, version="0.9.0a3", seq=5))
    C.check(cfg, "0.8.0a2")
    old = C.build_manifest(_payload(server, version="0.9.0a2", seq=4), keys["laboratorio"][0])
    with pytest.raises(C.UpdateRejected) as e:
        C.verify_manifest(cfg, old, "0.8.0a2")
    assert e.value.reason == "secuencia_anterior"


def test_canal_experimental_no_cruza_al_laboratorio(cfg, server, keys):
    _publish(server, keys, _payload(server, channel="experimental", version="0.9.0a9"), channel_key="experimental",
             path="/laboratorio.json")
    with pytest.raises(C.UpdateRejected) as e:
        C.check(cfg, "0.8.0a2")
    assert e.value.reason == "firma_invalida"


def test_paquete_manipulado_se_borra_y_no_se_ejecuta(cfg, server, keys):
    data = os.urandom(200_000)
    _publish(server, keys, _payload(server, data=data))
    _Handler.files["/" + NAME2] = data[:-1] + bytes([data[-1] ^ 1])
    offer = C.check(cfg, "0.8.0a2")
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer)
    assert e.value.reason == "paquete_alterado"
    assert not os.listdir(os.path.join(cfg.state_dir, "descargas"))


def test_descarga_interrumpida_se_reanuda(cfg, server, keys):
    data = os.urandom(500_000)
    _publish(server, keys, _payload(server, data=data), data=data)
    offer = C.check(cfg, "0.8.0a2")
    _Handler.cut_after["/" + NAME2] = 123_456
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer)  # conexión cortada antes del tamaño anunciado
    assert e.value.reason == "incompleta"
    part = os.path.join(cfg.state_dir, "descargas", NAME2 + ".part")
    assert os.path.getsize(part) == 123_456  # se conserva para continuar
    path = C.download(cfg, offer)  # continúa con Range desde el byte 123 456
    assert open(path, "rb").read() == data


def test_cancelacion_y_reanudacion(cfg, server, keys):
    data = os.urandom(400_000)
    _publish(server, keys, _payload(server, data=data), data=data)
    offer = C.check(cfg, "0.8.0a2")
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer, progress=lambda got, tot: got < 100_000)
    assert e.value.reason == "cancelado"
    part = os.path.join(cfg.state_dir, "descargas", NAME2 + ".part")
    assert 0 < os.path.getsize(part) < len(data)
    path = C.download(cfg, offer)
    assert open(path, "rb").read() == data


def test_sin_espacio(cfg, server, keys, monkeypatch):
    data = os.urandom(10_000)
    _publish(server, keys, _payload(server, data=data), data=data)
    offer = C.check(cfg, "0.8.0a2")
    monkeypatch.setattr(C.shutil, "disk_usage", lambda p: type("U", (), {"free": 1000})())
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer)
    assert e.value.reason == "sin_espacio"


def test_sin_consentimiento_o_archivo_cambiado_no_se_ejecuta(cfg, server, keys):
    data = os.urandom(50_000)
    _publish(server, keys, _payload(server, data=data), data=data)
    offer = C.check(cfg, "0.8.0a2")
    path = C.download(cfg, offer)
    boom = lambda a: (_ for _ in ()).throw(AssertionError("no debía ejecutarse"))  # noqa: E731
    with pytest.raises(C.UpdateRejected) as e:
        C.launch_installer(cfg, offer, path, consent=False, popen=boom)
    assert e.value.reason == "sin_consentimiento"
    with open(path, "ab") as f:
        f.write(b"!")
    with pytest.raises(C.UpdateRejected) as e:
        C.launch_installer(cfg, offer, path, consent=True, popen=boom)
    assert e.value.reason == "paquete_alterado"


def test_sin_red_no_rompe(tmp_path, keys):
    cfg = C.UpdateConfig("laboratorio", "http://127.0.0.1:9/no.json",
                         {"laboratorio": base64.b64encode(keys["laboratorio"][1]).decode()},
                         str(tmp_path), allow_loopback_http=True)
    with pytest.raises(OSError):
        C.check(cfg, "0.8.0a2")


def test_https_obligatorio_sin_modo_de_prueba(tmp_path, keys):
    cfg = C.UpdateConfig("laboratorio", "http://127.0.0.1:9/no.json", {}, str(tmp_path))
    with pytest.raises(C.UpdateRejected) as e:
        C.check(cfg, "0.8.0a2")
    assert e.value.reason == "url_no_confiable"


def test_reversion_a_la_version_anterior_verificada(cfg, server, keys):
    d1 = os.urandom(30_000)
    n1 = "Senalidor-0.9.0a1-instalador-x64.exe"
    _publish(server, keys, _payload(server, version="0.9.0a1", seq=1, data=d1, name=n1), data=d1)
    C.download(cfg, C.check(cfg, "0.8.0a2"))
    d2 = os.urandom(30_000)
    _publish(server, keys, _payload(server, version="0.9.0a2", seq=2, data=d2), data=d2)
    C.download(cfg, C.check(cfg, "0.9.0a1"))
    back = C.rollback_offer(cfg, "0.9.0a2")
    assert back is not None and back.version == "0.9.0a1" and back.name == n1


def test_configuracion_ausente_desactiva(tmp_path):
    assert C.UpdateConfig.load(str(tmp_path / "no.json"), str(tmp_path)) is None
