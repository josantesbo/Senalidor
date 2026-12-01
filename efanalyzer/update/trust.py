"""R1: raíz de confianza del actualizador.

Las claves públicas válidas por canal vienen de los recursos de la aplicación, no de la configuración del usuario:
solo cambian con una versión nueva instalada (que a su vez llega firmada por la clave anterior o a mano). Esta versión
no lleva claves de producción: sin `_claves_confianza.py` no hay claves y las actualizaciones quedan desactivadas.

`_claves_confianza.py` lo genera únicamente la herramienta de compilación de pruebas (R1/R1-C) con claves efímeras y
`PRUEBA = True`; no está en el repositorio. Solo contiene claves PÚBLICAS.
"""
from __future__ import annotations


def _module():
    try:
        from . import _claves_confianza as m  # noqa: F401
        return m
    except ImportError:
        return None


def trusted_keys() -> dict:
    m = _module()
    return dict(getattr(m, "CLAVES", {}) or {}) if m is not None else {}


def is_test_build() -> bool:
    m = _module()
    return bool(getattr(m, "PRUEBA", False)) if m is not None else False
