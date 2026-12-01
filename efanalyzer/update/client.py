"""U01 (puerta GF): actualizaciones firmadas de Señalidor, con dos canales y consentimiento del usuario.

Modelo (ver U01/U01_ACTUALIZACIONES_SEGURAS.md):

- El servidor publica por canal un **manifiesto firmado** (`senalidor-actualizacion-1`): la carga útil (JSON en
  base64) contiene canal, versión, secuencia, fechas de publicación y caducidad, arquitectura, y el nombre, URL,
  tamaño y SHA-256 del instalador. La firma (ECDSA P-256/SHA-256, `cng.py`) cubre exactamente esos bytes.
- El programa lleva **una clave pública por canal**. Un manifiesto del canal experimental firmado con su clave no
  es válido en el canal del laboratorio, y la carga útil declara su canal, que también se comprueba.
- Se rechaza: firma inválida o ausente, canal distinto, arquitectura distinta, versión igual o anterior (salvo la
  reinstalación explícita de una versión anterior ya verificada), secuencia anterior a la última vista (repetición
  de un manifiesto viejo), manifiesto caducado, URL no HTTPS (en pruebas se admite HTTP solo hacia 127.0.0.1) o de
  otro servidor, nombre de archivo sospechoso, tamaño o SHA-256 distintos.
- La descarga se guarda en `.part` y se reanuda; se comprueba el espacio libre; el SHA-256 se verifica al terminar
  la descarga **y otra vez justo antes de ejecutar** el instalador.
- Nada se instala sin consentimiento: `launch_installer` lo exige y ejecuta el instalador Inno Setup visible
  (por usuario, sin permisos de administrador); el programa debe cerrarse después.
- La reversión es reinstalar el instalador anterior verificado que se conserva en la caché.

Los proyectos y la configuración viven en carpetas del usuario que el instalador no toca.
Este módulo no importa Qt.
"""
from __future__ import annotations

import base64
import dataclasses
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import cng

FORMAT = "senalidor-actualizacion-1"
CHANNELS = ("laboratorio", "experimental")
_NAME_RE = re.compile(r"^Senalidor-[0-9A-Za-z.\-]+-instalador-x64\.exe$")
_VER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")


class UpdateRejected(Exception):
    """Manifiesto o paquete rechazado. `reason` es un código estable; el mensaje, la explicación."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def version_key(v: str) -> tuple:
    m = _VER_RE.match(str(v).strip())
    if not m:
        raise UpdateRejected("version_invalida", f"versión no reconocida: {v!r}")
    stage = {"a": 0, "b": 1, "rc": 2, None: 3}[m.group(4)]
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), stage, int(m.group(5) or 0)


def _now():
    return datetime.now(timezone.utc)


def _parse_time(s: str) -> datetime:
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ publicación (herramienta y pruebas)
def build_manifest(payload: dict, private_blob: bytes) -> dict:
    """Manifiesto firmado. Solo lo usa la herramienta de publicación (la clave privada nunca va en el programa)."""
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return {"formato": FORMAT, "carga": base64.b64encode(body).decode("ascii"),
            "firma": base64.b64encode(cng.sign(private_blob, body)).decode("ascii")}


def file_digest(path: str) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


# ------------------------------------------------------------------ cliente
@dataclasses.dataclass
class UpdateConfig:
    channel: str                       # «laboratorio» o «experimental»
    manifest_url: str                  # URL del manifiesto de ese canal
    public_keys: dict                  # {canal: base64 de X‖Y}
    state_dir: str                     # %LOCALAPPDATA%\Senalidor\actualizaciones
    arch: str = "x64"
    allow_loopback_http: bool = False  # solo pruebas locales

    @staticmethod
    def load(path: str, state_dir: str) -> "UpdateConfig | None":
        """Configuración desde JSON. None si no existe: las actualizaciones quedan desactivadas.

        R1: el archivo elige canal y URL, pero **no** las claves: la raíz de confianza son las claves públicas de los
        recursos de la aplicación (`trust.py`), que solo cambian con una versión nueva. Unas «claves_publicas» en el
        archivo se ignoran (antes, quien editara el archivo decidía qué firmas eran válidas). El HTTP local solo se
        admite en compilaciones de prueba."""
        from . import trust
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict) or d.get("canal") not in CHANNELS or not isinstance(d.get("url_manifiesto"), str):
            raise UpdateRejected("configuracion", f"configuración de actualizaciones no válida en {path}")
        return UpdateConfig(d["canal"], d["url_manifiesto"], trust.trusted_keys(), state_dir,
                            "x64", bool(d.get("permitir_http_local", False)) and trust.is_test_build())


@dataclasses.dataclass
class Offer:
    channel: str
    version: str
    sequence: int
    name: str
    url: str
    sha256: str
    size: int
    notes: str
    published: str
    payload: dict
    manifest: dict


def _check_url(cfg: UpdateConfig, url: str, base: str | None = None):
    u = urllib.parse.urlsplit(url)
    host = u.hostname or ""
    loop = False
    try:
        loop = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loop = host == "localhost"
    if u.scheme == "https":
        pass
    elif u.scheme == "http" and cfg.allow_loopback_http and loop:
        pass
    else:
        raise UpdateRejected("url_no_confiable", f"URL rechazada (se exige HTTPS): {url}")
    if base is not None:
        b = urllib.parse.urlsplit(base)
        if (u.scheme, u.hostname, u.port) != (b.scheme, b.hostname, b.port):
            raise UpdateRejected("url_no_confiable", "el instalador está en un servidor distinto del manifiesto")


def _state_path(cfg):
    return os.path.join(cfg.state_dir, "estado.json")


def load_state(cfg) -> dict:
    try:
        with open(_state_path(cfg), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(cfg, st: dict):
    os.makedirs(cfg.state_dir, exist_ok=True)
    tmp = _state_path(cfg) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _state_path(cfg))


def verify_manifest(cfg: UpdateConfig, manifest: dict, current_version: str, for_rollback: bool = False,
                    now: datetime | None = None) -> Offer:
    """Comprueba firma, canal, arquitectura, versión, secuencia, caducidad y URL. Devuelve la oferta o lanza
    UpdateRejected con el motivo. No toca la red ni el disco salvo el estado leído.
    for_rollback: reinstalación explícita de una versión anterior ya descargada y verificada: admite versión
    anterior y no exige caducidad ni secuencia (sí firma, canal, arquitectura, nombre y URL)."""
    if not isinstance(manifest, dict) or manifest.get("formato") != FORMAT:
        raise UpdateRejected("formato", "manifiesto con formato desconocido")
    try:
        body = base64.b64decode(manifest["carga"], validate=True)
        sig = base64.b64decode(manifest["firma"], validate=True)
    except (KeyError, ValueError, TypeError):
        raise UpdateRejected("sin_firma", "manifiesto sin firma o mal codificado")
    key_b64 = (cfg.public_keys or {}).get(cfg.channel)
    if not key_b64:
        raise UpdateRejected("configuracion", f"no hay clave pública para el canal «{cfg.channel}»")
    if not cng.verify(base64.b64decode(key_b64), body, sig):
        raise UpdateRejected("firma_invalida", "la firma del manifiesto no es válida para este canal")
    try:
        p = json.loads(body.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (ValueError, UnicodeDecodeError):
        raise UpdateRejected("formato", "carga del manifiesto ilegible o con claves repetidas")
    _validate_payload(p)
    ins = p["instalador"]
    if p.get("canal") != cfg.channel:
        raise UpdateRejected("canal_distinto", f"manifiesto del canal «{p.get('canal')}», se esperaba «{cfg.channel}»")
    if p.get("arquitectura") != cfg.arch:
        raise UpdateRejected("arquitectura", f"arquitectura «{p.get('arquitectura')}» distinta de «{cfg.arch}»")
    now = now or _now()
    try:
        if _parse_time(p["caduca"]) <= now and not for_rollback:
            raise UpdateRejected("caducado", "manifiesto caducado (posible repetición de uno antiguo)")
    except (KeyError, ValueError):
        raise UpdateRejected("formato", "manifiesto sin fecha de caducidad válida")
    seq = p["secuencia"]
    last = int(load_state(cfg).get("secuencia", {}).get(cfg.channel, -1))
    if seq < last and not for_rollback:
        raise UpdateRejected("secuencia_anterior", f"secuencia {seq} anterior a la última vista ({last})")
    newer = version_key(p["version"]) > version_key(current_version)
    if not newer and not for_rollback:
        raise UpdateRejected("sin_version_nueva" if version_key(p["version"]) == version_key(current_version)
                             else "downgrade", f"versión ofrecida {p['version']} no posterior a {current_version}")
    name = str(ins.get("nombre", ""))
    if not _NAME_RE.match(name):
        raise UpdateRejected("nombre", f"nombre de instalador no admitido: {name!r}")
    _check_url(cfg, cfg.manifest_url)
    _check_url(cfg, ins["url"], cfg.manifest_url)
    if not re.fullmatch(r"[0-9a-f]{64}", ins["sha256"]):
        raise UpdateRejected("formato", "SHA-256 del instalador no válido")
    return Offer(cfg.channel, p["version"], seq, name, ins["url"], ins["sha256"], int(ins["tamano"]),
                 str(p.get("notas", "")), str(p.get("publicado", "")), p, manifest)


_MAX_NOTES = 20_000
_MAX_SIZE = 2 << 30  # 2 GiB


def _no_duplicates(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"clave repetida: {k}")
        d[k] = v
    return d


def _validate_payload(p):
    """R1: tipos y límites de la carga firmada (antes, un tipo inesperado daba una excepción interna)."""
    def bad(msg):
        raise UpdateRejected("formato", f"carga del manifiesto no válida: {msg}")
    if not isinstance(p, dict):
        bad("no es un objeto")
    for k in ("canal", "version", "arquitectura", "publicado", "caduca"):
        if not isinstance(p.get(k), str) or not 0 < len(p[k]) <= 64:
            bad(f"«{k}» ausente o no es texto")
    if not isinstance(p.get("secuencia"), int) or isinstance(p["secuencia"], bool) or p["secuencia"] < 0:
        bad("«secuencia» debe ser un entero mayor o igual que 0")
    if not isinstance(p.get("notas", ""), str) or len(p.get("notas", "")) > _MAX_NOTES:
        bad("«notas» no es texto o es demasiado largo")
    ins = p.get("instalador")
    if not isinstance(ins, dict):
        bad("«instalador» no es un objeto")
    for k in ("nombre", "url", "sha256"):
        if not isinstance(ins.get(k), str) or not 0 < len(ins[k]) <= 2048:
            bad(f"«instalador.{k}» ausente o no es texto")
    t = ins.get("tamano")
    if not isinstance(t, int) or isinstance(t, bool) or not 0 < t <= _MAX_SIZE:
        bad("«instalador.tamano» fuera de rango")
    try:
        if _parse_time(p["publicado"]) > _parse_time(p["caduca"]):
            bad("publicado después de caducar")
    except ValueError:
        bad("fechas no válidas")
    version_key(p["version"])


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """R1: no se siguen redirecciones (antes se seguían sin comprobar el destino: otro servidor o HTTP)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise UpdateRejected("redireccion", f"el servidor redirige a {newurl}; no se siguen redirecciones")


_OPENER = urllib.request.build_opener(_NoRedirect)


def _get(url: str, headers=None, timeout=20.0):
    req = urllib.request.Request(url, headers=dict(headers or {}, **{"User-Agent": "Senalidor-actualizador"}))
    return _OPENER.open(req, timeout=timeout)  # noqa: S310 (URL validada antes)


def check(cfg: UpdateConfig, current_version: str, fetch=None) -> Offer | None:
    """Descarga y verifica el manifiesto. None si no hay versión nueva; UpdateRejected si algo no es válido.
    Sin red: OSError (el programa sigue funcionando sin conexión)."""
    _check_url(cfg, cfg.manifest_url)
    data = fetch(cfg.manifest_url) if fetch else _get(cfg.manifest_url).read(1 << 20)
    try:
        manifest = json.loads(data.decode("utf-8"))
    except ValueError:
        raise UpdateRejected("formato", "manifiesto ilegible")
    try:
        offer = verify_manifest(cfg, manifest, current_version)
    except UpdateRejected as e:
        if e.reason == "sin_version_nueva":
            _remember_sequence(cfg, manifest)
            return None
        raise
    _remember_sequence(cfg, manifest)
    return offer


def _remember_sequence(cfg, manifest):
    try:
        seq = int(json.loads(base64.b64decode(manifest["carga"]))["secuencia"])
    except (KeyError, ValueError, TypeError):
        return
    st = load_state(cfg)
    s = st.setdefault("secuencia", {})
    s[cfg.channel] = max(int(s.get(cfg.channel, -1)), seq)
    save_state(cfg, st)


def download(cfg: UpdateConfig, offer: Offer, progress=None, chunk: int = 1 << 16, opener=None) -> str:
    """Descarga el instalador a la caché (reanudable desde `.part`) y verifica tamaño y SHA-256.
    progress(bytes, total) -> False cancela (queda el `.part` para reanudar)."""
    with update_lock(cfg):
        return _download(cfg, offer, progress, chunk, opener)


_CONTENT_RANGE = re.compile(r"bytes (" + "[0-9]" + r"+)-")


def _download(cfg, offer, progress, chunk, opener):
    folder = os.path.join(cfg.state_dir, "descargas")
    os.makedirs(folder, exist_ok=True)
    final = os.path.join(folder, offer.name)
    part = final + ".part"
    if os.path.isfile(final) and file_digest(final) == (offer.sha256, offer.size):
        return final
    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if have > offer.size:
        os.remove(part)
        have = 0
    if have == offer.size:  # R1: .part completo (o ajeno del mismo tamaño): se comprueba sin pedir nada
        if file_digest(part) == (offer.sha256, offer.size):
            return _finish(part, final, offer)
        os.remove(part)
        raise UpdateRejected("paquete_alterado", "la descarga guardada no coincide con el manifiesto firmado; "
                                                 "se ha borrado")
    free = shutil.disk_usage(folder).free
    if free < (offer.size - have) + (16 << 20):
        raise UpdateRejected("sin_espacio", f"espacio libre insuficiente ({free // 2**20} MB)")
    headers = {"Range": f"bytes={have}-"} if have else {}
    resp = (opener or _get)(offer.url, headers)
    if have:
        status = getattr(resp, "status", 200)
        hdrs = getattr(resp, "headers", None)
        cr = (hdrs.get("Content-Range", "") if hdrs is not None else "") if status == 206 else ""
        m = _CONTENT_RANGE.match(cr or "")
        if status != 206 or not m or int(m.group(1)) != have:
            # R1: el servidor no reanuda o reanuda desde otro byte: empezar de nuevo, sin mezclar bytes
            if hasattr(resp, "close"):
                resp.close()
            have = 0
            resp = (opener or _get)(offer.url, {})
    with open(part, "ab" if have else "wb") as f:
        got = have
        while True:
            b = resp.read(chunk)
            if not b:
                break
            got += len(b)
            if got > offer.size:
                f.close()
                os.remove(part)
                raise UpdateRejected("tamano", "el instalador descargado es mayor que el anunciado")
            f.write(b)
            if progress is not None and progress(got, offer.size) is False:
                raise UpdateRejected("cancelado", "descarga cancelada por el usuario (se reanudará)")
    if got < offer.size:  # conexión cortada: se conserva el .part para continuar con Range
        raise UpdateRejected("incompleta", f"descarga interrumpida ({got} de {offer.size} bytes); se reanudará")
    digest = file_digest(part)
    if digest != (offer.sha256, offer.size):
        os.remove(part)
        raise UpdateRejected("paquete_alterado", "el SHA-256 o el tamaño del instalador no coinciden con el "
                                                 "manifiesto firmado; se ha borrado la descarga")
    return _finish(part, final, offer)


def _finish(part, final, offer):
    os.replace(part, final)
    with open(final + ".manifiesto.json", "w", encoding="utf-8") as f:
        json.dump(offer.manifest, f)
    return final


class update_lock:
    """R1: una sola actualización a la vez por carpeta de estado (archivo de bloqueo exclusivo; uno de más de una
    hora se considera abandonado)."""

    def __init__(self, cfg):
        self.path = os.path.join(cfg.state_dir, "actualizacion.lock")

    def __enter__(self):
        import time
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            if time.time() - os.path.getmtime(self.path) > 3600:
                os.remove(self.path)
        except OSError:
            pass
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise UpdateRejected("en_curso", "ya hay una actualización en curso")
        os.write(self.fd, str(os.getpid()).encode())
        return self

    def __exit__(self, *a):
        os.close(self.fd)
        try:
            os.remove(self.path)
        except OSError:
            pass
        return False


def launch_installer(cfg: UpdateConfig, offer: Offer, path: str, consent: bool, extra_args=(), wait=False,
                     popen=subprocess.Popen):
    """Ejecuta el instalador verificado, solo con consentimiento. Vuelve a comprobar el SHA-256 inmediatamente
    antes (un archivo cambiado en la caché no se ejecuta). Registra la versión instalada para la reversión."""
    if not consent:
        raise UpdateRejected("sin_consentimiento", "el usuario no aceptó la instalación")
    if file_digest(path) != (offer.sha256, offer.size):
        raise UpdateRejected("paquete_alterado", "el instalador cambió en la caché después de verificarlo")
    st = load_state(cfg)
    st.setdefault("instalados", []).append({"version": offer.version, "canal": offer.channel, "archivo": path,
                                            "sha256": offer.sha256, "fecha": _now().isoformat(timespec="seconds")})
    save_state(cfg, st)
    args = [path, "/SP-", "/NORESTART", "/CLOSEAPPLICATIONS", *extra_args]
    proc = popen(args)
    if wait:
        proc.wait()
    return proc


def rollback_offer(cfg: UpdateConfig, current_version: str) -> Offer | None:
    """Oferta para reinstalar la versión anterior verificada conservada en la caché (con su manifiesto firmado),
    o None si no hay ninguna. Se vuelve a verificar la firma; la caducidad no se exige para una versión ya
    instalada antes."""
    folder = os.path.join(cfg.state_dir, "descargas")
    best = None
    for fn in os.listdir(folder) if os.path.isdir(folder) else []:
        if not fn.endswith(".manifiesto.json"):
            continue
        with open(os.path.join(folder, fn), encoding="utf-8") as f:
            man = json.load(f)
        try:
            p = json.loads(base64.b64decode(man["carga"]))
            if version_key(p["version"]) >= version_key(current_version):
                continue
            off = verify_manifest(cfg, man, current_version, for_rollback=True)
        except (UpdateRejected, KeyError, ValueError):
            continue
        if best is None or version_key(off.version) > version_key(best.version):
            best = off
    return best
