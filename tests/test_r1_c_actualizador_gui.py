"""R1-C: flujo de la interfaz del actualizador (cambios sin guardar, raíz de confianza, gancho de prueba inerte).
Claves de prueba generadas aquí; servidor HTTP en 127.0.0.1; el instalador NO se ejecuta (Popen simulado)."""
import base64
import hashlib
import http.server
import json
import threading
from datetime import datetime, timedelta, timezone

import pytest

from efanalyzer.update import client as C
from efanalyzer.update import cng

pytestmark = pytest.mark.skipif(not cng.available(), reason="CNG solo en Windows")
NAME = "Senalidor-9.9.9-instalador-x64.exe"


class _H(http.server.BaseHTTPRequestHandler):
    files = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        d = self.files.get(self.path)
        if d is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


@pytest.fixture
def offer_env(tmp_path):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    priv, pub = cng.generate_keypair()
    data = b"instalador de prueba" * 1000
    now = datetime.now(timezone.utc)
    p = {"canal": "laboratorio", "version": "9.9.9", "secuencia": 1, "arquitectura": "x64",
         "publicado": now.isoformat(), "caduca": (now + timedelta(days=1)).isoformat(), "notas": "",
         "instalador": {"nombre": NAME, "url": f"{base}/{NAME}", "sha256": hashlib.sha256(data).hexdigest(),
                        "tamano": len(data)}}
    _H.files = {"/lab.json": json.dumps(C.build_manifest(p, priv)).encode(), "/" + NAME: data}
    cfg = C.UpdateConfig("laboratorio", f"{base}/lab.json", {"laboratorio": base64.b64encode(pub).decode()},
                         str(tmp_path / "estado"), allow_loopback_http=True)
    yield cfg, C.check(cfg, "0.9.0a1")
    srv.shutdown()
    srv.server_close()


def test_cambios_sin_guardar_y_cancelar_no_lanza_nada(win, offer_env):
    from efanalyzer.gui.updates import apply_update
    cfg, offer = offer_env
    win.project.add_log("cambio")
    assert win.project.dirty
    launched = []
    st = apply_update(win, cfg, offer, ask_unsaved=lambda: False, popen=lambda a: launched.append(a),
                      quit_app=False)
    assert st == "cancelado_sin_guardar" and not launched and win.project.dirty
    assert not C.load_state(cfg).get("instalados")


def test_cambios_sin_guardar_resueltos_y_luego_se_lanza(win, offer_env):
    from efanalyzer.gui.updates import apply_update
    cfg, offer = offer_env
    win.project.add_log("cambio")
    order = []
    st = apply_update(win, cfg, offer, ask_unsaved=lambda: order.append("preguntar") or True,
                      popen=lambda a: order.append("instalador") or type("P", (), {})(), quit_app=False)
    assert st == "instalador_lanzado" and order == ["preguntar", "instalador"]


def test_sin_claves_en_la_aplicacion_no_hay_actualizaciones(win, tmp_path, monkeypatch):
    """Aunque exista un actualizaciones.json con claves, sin raíz de confianza en los recursos no se activa."""
    from efanalyzer.gui import updates as U
    d = tmp_path / "local" / "Senalidor"
    d.mkdir(parents=True)
    (d / "actualizaciones.json").write_text(json.dumps({
        "canal": "laboratorio", "url_manifiesto": "https://ejemplo.invalid/lab.json",
        "claves_publicas": {"laboratorio": base64.b64encode(b"x" * 64).decode()}}), encoding="utf-8")
    assert U.load_config() is None


def test_gancho_de_prueba_inerte_en_compilaciones_normales(win, tmp_path):
    from efanalyzer.gui.updates import run_test_hook
    spec = tmp_path / "spec.json"
    out = tmp_path / "res.json"
    spec.write_text(json.dumps({"resultado": str(out), "accion": "actualizar"}), encoding="utf-8")
    assert run_test_hook(win, str(spec)) is None and not out.exists()
