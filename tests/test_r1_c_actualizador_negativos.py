"""R1-C: pruebas negativas del actualizador añadidas en la auditoría (además de tests/test_u01_f_actualizador.py).
Claves EXCLUSIVAMENTE de prueba generadas en cada ejecución; servidores HTTP/HTTPS en 127.0.0.1."""
import base64
import hashlib
import http.server
import json
import os
import shutil
import ssl
import subprocess
import threading
from datetime import datetime, timedelta, timezone

import pytest

from efanalyzer.update import client as C
from efanalyzer.update import cng

pytestmark = pytest.mark.skipif(not cng.available(), reason="CNG solo en Windows")
NAME = "Senalidor-0.9.0a9-instalador-x64.exe"


class _H(http.server.BaseHTTPRequestHandler):
    files, redirects, ranges_ignored = {}, {}, set()

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in self.redirects:
            self.send_response(302)
            self.send_header("Location", self.redirects[self.path])
            self.end_headers()
            return
        d = self.files.get(self.path)
        if d is None:
            self.send_error(404)
            return
        start = 0
        if self.headers.get("Range") and self.path not in self.ranges_ignored:
            start = int(self.headers["Range"].split("=")[1].split("-")[0])
        if self.headers.get("Range"):
            # con «ranges_ignored» responde 206 pero desde el byte 0 (servidor defectuoso o malicioso)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(d) - 1}/{len(d)}")
        else:
            self.send_response(200)
        body = d[start:]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve(handler=_H, tls_ctx=None):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    if tls_ctx is not None:
        srv.socket = tls_ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture(scope="module")
def servers():
    a, b = _serve(), _serve()
    yield f"http://127.0.0.1:{a.server_address[1]}", f"http://127.0.0.1:{b.server_address[1]}"
    for s in (a, b):
        s.shutdown()
        s.server_close()


@pytest.fixture(scope="module")
def keys():
    return {ch: cng.generate_keypair() for ch in C.CHANNELS}


def _cfg(tmp_path, base, keys):
    return C.UpdateConfig("laboratorio", f"{base}/lab.json",
                          {ch: base64.b64encode(pub).decode() for ch, (_, pub) in keys.items()},
                          str(tmp_path / "estado"), allow_loopback_http=True)


def _payload(base, data=b"y" * 50_000, **kw):
    now = datetime.now(timezone.utc)
    p = {"canal": "laboratorio", "version": "0.9.0a9", "secuencia": 3, "arquitectura": "x64",
         "publicado": now.isoformat(), "caduca": (now + timedelta(days=5)).isoformat(), "notas": "n",
         "instalador": {"nombre": NAME, "url": f"{base}/{NAME}", "sha256": hashlib.sha256(data).hexdigest(),
                        "tamano": len(data)}}
    p.update(kw)
    return p


def _signed_raw(body: bytes, key) -> dict:
    return {"formato": C.FORMAT, "carga": base64.b64encode(body).decode(),
            "firma": base64.b64encode(cng.sign(key, body)).decode()}


# ------------------------------------------------------------------ raíz de confianza
def test_configuracion_con_claves_propias_no_cambia_la_raiz_de_confianza(tmp_path, keys):
    """Un actualizaciones.json editado con la clave de un atacante no debe hacer válidas sus firmas: las claves
    vienen de los recursos de la aplicación (trust.py), no del archivo de configuración."""
    evil_priv, evil_pub = cng.generate_keypair()
    cfgfile = tmp_path / "actualizaciones.json"
    cfgfile.write_text(json.dumps({"canal": "laboratorio", "url_manifiesto": "https://ejemplo.invalid/lab.json",
                                   "claves_publicas": {"laboratorio": base64.b64encode(evil_pub).decode()}}))
    cfg = C.UpdateConfig.load(str(cfgfile), str(tmp_path / "estado"))
    man = C.build_manifest(_payload("https://ejemplo.invalid"), evil_priv)
    with pytest.raises(C.UpdateRejected) as e:
        C.verify_manifest(cfg, man, "0.9.0a1")
    assert e.value.reason in ("configuracion", "firma_invalida")
    assert base64.b64encode(evil_pub).decode() not in json.dumps(cfg.public_keys)


# ------------------------------------------------------------------ manifiestos mal formados
@pytest.mark.parametrize("case", ["duplicado", "secuencia_texto", "tamano_negativo", "version_numero",
                                  "instalador_lista", "notas_enormes", "publicado_tras_caducar", "carga_no_json",
                                  "canal_ausente"])
def test_carga_mal_formada_se_rechaza_sin_excepcion_interna(tmp_path, keys, case):
    cfg = _cfg(tmp_path, "http://127.0.0.1:9", keys)
    p = _payload("http://127.0.0.1:9")
    body = None
    if case == "duplicado":
        js = json.dumps(p, sort_keys=True)
        body = js.replace('"canal": "laboratorio"', '"canal": "experimental", "canal": "laboratorio"').encode()
    elif case == "secuencia_texto":
        p["secuencia"] = "cinco"
    elif case == "tamano_negativo":
        p["instalador"]["tamano"] = -1
    elif case == "version_numero":
        p["version"] = 1.0
    elif case == "instalador_lista":
        p["instalador"] = [1, 2]
    elif case == "notas_enormes":
        p["notas"] = "x" * 100_000
    elif case == "publicado_tras_caducar":
        p["publicado"], p["caduca"] = p["caduca"], p["publicado"]
    elif case == "carga_no_json":
        body = b"\xff\xfe no es json"
    elif case == "canal_ausente":
        del p["canal"]
    body = body if body is not None else json.dumps(p, sort_keys=True).encode()
    man = _signed_raw(body, keys["laboratorio"][0])
    with pytest.raises(C.UpdateRejected):
        C.verify_manifest(cfg, man, "0.9.0a1")


def test_firma_y_carga_con_base64_corrupto(tmp_path, keys):
    cfg = _cfg(tmp_path, "http://127.0.0.1:9", keys)
    man = C.build_manifest(_payload("http://127.0.0.1:9"), keys["laboratorio"][0])
    for field in ("carga", "firma"):
        bad = dict(man)
        bad[field] = man[field][:-4] + "!!!!"
        with pytest.raises(C.UpdateRejected):
            C.verify_manifest(cfg, bad, "0.9.0a1")
    bad = dict(man, firma=base64.b64encode(b"\x00" * 64).decode())
    with pytest.raises(C.UpdateRejected) as e:
        C.verify_manifest(cfg, bad, "0.9.0a1")
    assert e.value.reason == "firma_invalida"


def test_reloj_adelantado_rechaza_y_reloj_atrasado_queda_documentado(tmp_path, keys):
    cfg = _cfg(tmp_path, "http://127.0.0.1:9", keys)
    man = C.build_manifest(_payload("http://127.0.0.1:9"), keys["laboratorio"][0])
    with pytest.raises(C.UpdateRejected) as e:
        C.verify_manifest(cfg, man, "0.9.0a1", now=datetime.now(timezone.utc) + timedelta(days=30))
    assert e.value.reason == "caducado"
    # con el reloj atrasado el manifiesto sigue siendo válido: la secuencia monótona impide volver a uno anterior
    assert C.verify_manifest(cfg, man, "0.9.0a1", now=datetime.now(timezone.utc) - timedelta(days=30)).version


# ------------------------------------------------------------------ red
def test_redireccion_a_otro_servidor_se_rechaza(tmp_path, keys, servers):
    a, b = servers
    data = os.urandom(10_000)
    _H.files["/lab.json"] = json.dumps(C.build_manifest(_payload(b, data=data), keys["laboratorio"][0])).encode()
    _H.redirects["/lab_redir.json"] = f"{b}/lab.json"
    cfg = _cfg(tmp_path, a, keys)
    cfg.manifest_url = f"{a}/lab_redir.json"
    with pytest.raises(C.UpdateRejected) as e:
        C.check(cfg, "0.9.0a1")
    assert e.value.reason == "redireccion"
    _H.redirects.clear()


def test_redireccion_de_la_descarga_se_rechaza(tmp_path, keys, servers):
    a, b = servers
    data = os.urandom(10_000)
    _H.files["/lab.json"] = json.dumps(C.build_manifest(_payload(a, data=data), keys["laboratorio"][0])).encode()
    _H.files["/" + NAME] = data
    _H.redirects["/" + NAME] = f"{b}/{NAME}"
    cfg = _cfg(tmp_path, a, keys)
    offer = C.check(cfg, "0.9.0a1")
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer)
    assert e.value.reason == "redireccion"
    _H.redirects.clear()


def test_respuesta_range_incorrecta_reinicia_la_descarga(tmp_path, keys, servers):
    a, _ = servers
    data = os.urandom(200_000)
    _H.files["/lab.json"] = json.dumps(C.build_manifest(_payload(a, data=data), keys["laboratorio"][0])).encode()
    _H.files["/" + NAME] = data
    cfg = _cfg(tmp_path, a, keys)
    offer = C.check(cfg, "0.9.0a1")
    folder = os.path.join(cfg.state_dir, "descargas")
    os.makedirs(folder)
    with open(os.path.join(folder, NAME + ".part"), "wb") as f:
        f.write(data[:50_000])
    _H.ranges_ignored.add("/" + NAME)  # responde 206 pero desde el byte 0
    path = C.download(cfg, offer)
    _H.ranges_ignored.clear()
    assert open(path, "rb").read() == data


def test_part_malicioso_se_descarta(tmp_path, keys, servers):
    a, _ = servers
    data = os.urandom(30_000)
    _H.files["/lab.json"] = json.dumps(C.build_manifest(_payload(a, data=data), keys["laboratorio"][0])).encode()
    _H.files["/" + NAME] = data
    cfg = _cfg(tmp_path, a, keys)
    offer = C.check(cfg, "0.9.0a1")
    folder = os.path.join(cfg.state_dir, "descargas")
    os.makedirs(folder)
    with open(os.path.join(folder, NAME + ".part"), "wb") as f:
        f.write(b"M" * len(data))  # mismo tamaño, contenido ajeno
    with pytest.raises(C.UpdateRejected) as e:
        C.download(cfg, offer)
    assert e.value.reason == "paquete_alterado" and not os.path.exists(os.path.join(folder, NAME + ".part"))
    assert open(C.download(cfg, offer), "rb").read() == data


def test_dos_actualizaciones_a_la_vez(tmp_path, keys, servers):
    a, _ = servers
    data = os.urandom(10_000)
    _H.files["/lab.json"] = json.dumps(C.build_manifest(_payload(a, data=data), keys["laboratorio"][0])).encode()
    _H.files["/" + NAME] = data
    cfg = _cfg(tmp_path, a, keys)
    offer = C.check(cfg, "0.9.0a1")
    with C.update_lock(cfg):
        with pytest.raises(C.UpdateRejected) as e:
            C.download(cfg, offer)
        assert e.value.reason == "en_curso"
    assert open(C.download(cfg, offer), "rb").read() == data


def test_certificado_tls_no_valido(tmp_path, keys):
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    if not os.path.isfile(openssl):
        pytest.fail("no se encontró openssl para generar el certificado de prueba")
    crt, key = str(tmp_path / "c.pem"), str(tmp_path / "k.pem")
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
                    "-days", "1", "-subj", "/CN=127.0.0.1"], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    _H.files["/lab.json"] = b"{}"
    srv = _serve(tls_ctx=ctx)
    try:
        cfg = _cfg(tmp_path, f"https://127.0.0.1:{srv.server_address[1]}", keys)
        with pytest.raises(OSError) as e:  # urllib.error.URLError (CERTIFICATE_VERIFY_FAILED)
            C.check(cfg, "0.9.0a1")
        assert "CERTIFICATE_VERIFY_FAILED" in str(e.value) or "certificate" in str(e.value).lower()
    finally:
        srv.shutdown()
        srv.server_close()
