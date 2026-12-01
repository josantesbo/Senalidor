"""U01/R1 (puerta GF): «Ayuda > Buscar actualizaciones…». Experimental y DESACTIVADO por defecto.

Solo se activa si existe `actualizaciones.json` (en %LOCALAPPDATA%\\Senalidor\\ o junto al ejecutable) con canal y URL
del manifiesto, Y la aplicación lleva claves públicas en sus recursos (`update/trust.py`). Ninguna compilación
normal las lleva: el hospedaje y las claves de producción están pendientes de autorización del propietario.
La comprobación corre en un hilo; nada se instala sin que el usuario lo acepte.

R1: el instalador se lanza **después** de resolver los cambios sin guardar (guardar, descartar o cancelar). Antes se
lanzaba primero y luego se cerraba la ventana, que podía pedir guardar mientras el instalador ya estaba en marcha.
"""
from __future__ import annotations

import json
import os
import sys
import threading

from PySide6 import QtCore, QtWidgets

from .. import __version__
from ..update import client as C


def state_dir() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Senalidor", "actualizaciones")


def config_paths() -> list[str]:
    paths = [os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Senalidor",
                          "actualizaciones.json")]
    if getattr(sys, "frozen", False):
        paths.append(os.path.join(os.path.dirname(sys.executable), "actualizaciones.json"))
    return paths


def load_config():
    from ..update import trust
    if not trust.trusted_keys():
        return None  # sin raíz de confianza en la aplicación no hay actualizaciones, diga lo que diga el archivo
    for p in config_paths():
        cfg = C.UpdateConfig.load(p, state_dir())
        if cfg is not None:
            return cfg
    return None


def apply_update(win, cfg, offer, ask_unsaved=None, extra_args=(), quit_app=True, popen=None, retries=1) -> str:
    """Resuelve los cambios sin guardar, descarga y lanza el instalador. Devuelve el estado:
    «instalador_lanzado», «cancelado_sin_guardar» o el motivo del rechazo (UpdateRejected.reason)."""
    if win.project.dirty:
        ok = (ask_unsaved or win._confirm_discard)()
        if not ok:
            win.project.add_log("actualizacion_cancelada", motivo="cambios sin guardar", version=offer.version)
            return "cancelado_sin_guardar"
    path = None
    for attempt in range(retries + 1):
        try:
            path = C.download(cfg, offer)
            break
        except C.UpdateRejected as e:
            if e.reason != "incompleta" or attempt == retries:
                return e.reason
    kw = {"popen": popen} if popen is not None else {}
    try:
        C.launch_installer(cfg, offer, path, consent=True, extra_args=extra_args, **kw)
    except C.UpdateRejected as e:
        return e.reason
    if quit_app:
        win.project.dirty = False  # ya guardado o descartado por el usuario: el cierre no vuelve a preguntar
        QtCore.QTimer.singleShot(0, QtWidgets.QApplication.quit)
    return "instalador_lanzado"


class _Worker(QtCore.QObject):
    done = QtCore.Signal(object, object)

    def run(self, cfg):
        def job():
            try:
                self.done.emit(C.check(cfg, __version__), None)
            except (C.UpdateRejected, OSError, ValueError) as e:
                self.done.emit(None, e)
        threading.Thread(target=job, daemon=True).start()


def check_for_updates(win):
    """Comprobación manual. Muestra versión actual, ofrecida, canal, cambios, tamaño y origen; pide consentimiento."""
    cfg = load_config()
    if cfg is None:
        QtWidgets.QMessageBox.information(
            win, "Buscar actualizaciones",
            f"Versión instalada: {__version__}.\n\nLas actualizaciones automáticas no están configuradas en este "
            "equipo y están desactivadas en esta versión: el programa no contacta ningún servidor (el servicio de "
            "actualizaciones está pendiente de autorización). Para actualizar, instale la nueva versión que le "
            "entregue el responsable del programa; se instala sobre esta y conserva sus proyectos y su configuración.")
        return None
    win.status("Buscando actualizaciones…")
    w = _Worker()
    win._update_worker = w  # mantener viva la referencia

    def finished(offer, err):
        win._update_worker = None
        if err is not None:
            why = getattr(err, "reason", type(err).__name__)
            QtWidgets.QMessageBox.warning(win, "Buscar actualizaciones",
                                          f"No se pudo comprobar o se rechazó la actualización ({why}):\n{err}\n\n"
                                          "No se ha instalado nada.")
            return
        if offer is None:
            QtWidgets.QMessageBox.information(win, "Buscar actualizaciones",
                                              f"No hay versiones nuevas en el canal «{cfg.channel}». "
                                              f"Versión instalada: {__version__}.")
            return
        txt = (f"Versión instalada: {__version__}\nVersión ofrecida: {offer.version}\nCanal: {offer.channel}\n"
               f"Tamaño: {offer.size / 2**20:.1f} MB\nOrigen: {offer.url}\nFirma del manifiesto: verificada\n\n"
               f"Cambios:\n{offer.notes}\n\n¿Descargar e instalar? Señalidor se cerrará para que el instalador lo "
               "sustituya (antes podrá guardar su trabajo). Sus proyectos y su configuración no se modifican.")
        if QtWidgets.QMessageBox.question(win, "Actualización disponible", txt) != \
                QtWidgets.QMessageBox.StandardButton.Yes:
            return
        st = apply_update(win, cfg, offer)
        if st not in ("instalador_lanzado", "cancelado_sin_guardar"):
            QtWidgets.QMessageBox.warning(win, "Actualización", f"No se instaló ({st}).")
    w.done.connect(finished, QtCore.Qt.ConnectionType.QueuedConnection)
    w.run(cfg)
    return w


def run_test_hook(win, spec_path: str):
    """Ensayo automatizado del actualizador DENTRO del ejecutable real. Solo funciona en compilaciones de prueba
    (`trust.is_test_build()`, que solo genera la herramienta de R1); en cualquier otra no hace nada.

    spec (JSON): {"resultado": ruta, "accion": "informe"|"comprobar"|"actualizar"|"revertir",
                  "proyecto_sin_guardar": bool, "respuesta_sin_guardar": bool, "abrir_proyecto": ruta,
                  "args_instalador": [...]}"""
    from ..buildinfo import build_record
    from ..update import trust
    if not trust.is_test_build():
        return None
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    res = {"version": __version__, "compilacion": build_record(), "ejecutable": sys.executable,
           "accion": spec.get("accion")}
    try:
        if spec.get("abrir_proyecto"):
            from ..io.project_io import load_project
            p = load_project(spec["abrir_proyecto"])
            res["proyecto"] = {"registros": [r.name for r in p.recordings], "nombre": p.name}
        cfg = load_config()
        res["configurado"] = cfg is not None
        if spec.get("proyecto_sin_guardar"):
            win.project.add_log("cambio_de_prueba_sin_guardar")
            win.project.dirty = True
        if cfg is not None and spec.get("accion") in ("comprobar", "actualizar"):
            try:
                offer = C.check(cfg, __version__)
            except (C.UpdateRejected, OSError) as e:
                offer = None
                res["rechazo"] = getattr(e, "reason", type(e).__name__)
            res["oferta"] = offer.version if offer else None
            if offer is not None and spec["accion"] == "actualizar":
                res["estado"] = apply_update(win, cfg, offer,
                                             ask_unsaved=lambda: bool(spec.get("respuesta_sin_guardar", False)),
                                             extra_args=spec.get("args_instalador", ()), quit_app=False)
        elif cfg is not None and spec.get("accion") == "revertir":
            back = C.rollback_offer(cfg, __version__)
            res["oferta"] = back.version if back else None
            if back is not None:
                res["estado"] = apply_update(win, cfg, back, ask_unsaved=lambda: True,
                                             extra_args=spec.get("args_instalador", ()), quit_app=False)
    except Exception as e:  # noqa: BLE001 — se informa en el resultado
        res["error"] = f"{type(e).__name__}: {e}"
    res["proyecto_sin_guardar_al_final"] = bool(win.project.dirty)
    with open(spec["resultado"], "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    win.project.dirty = False
    return res
