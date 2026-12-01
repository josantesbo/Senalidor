"""Identificación de la compilación que se está ejecutando (L01).

Varias ramas declararon la misma versión «0.6.0rc2» con código científico distinto (R02). Para que la pantalla,
los informes, las exportaciones y los proyectos digan exactamente qué código se usó:

- En el ejecutable, `tools/construir_ejecutable.ps1` escribe `_build_stamp.py` antes de PyInstaller con el commit,
  la rama y la fecha de construcción.
- Ejecutado desde el código fuente, se consulta Git en la carpeta del paquete; si hay cambios sin confirmar se
  añade «+cambios locales». Sin Git ni sello, la compilación queda como «desconocida» y así se muestra.
"""
from __future__ import annotations

import functools
import os
import subprocess

from . import __version__

CANDIDATE = "E101"


@functools.lru_cache(maxsize=1)
def build_info() -> dict:
    try:
        from . import _build_stamp as st  # generado solo al construir el ejecutable
        return {"origen": "ejecutable", "commit": st.COMMIT, "rama": st.RAMA, "construido": st.CONSTRUIDO,
                "cambios_locales": bool(getattr(st, "CAMBIOS_LOCALES", False))}
    except ImportError:
        pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    info = {"origen": "código fuente", "commit": None, "rama": None, "construido": None, "cambios_locales": False,
            "carpeta": root}
    try:
        kw = dict(cwd=root, capture_output=True, text=True, timeout=5,
                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        c = subprocess.run(["git", "rev-parse", "HEAD"], **kw)
        if c.returncode == 0:
            info["commit"] = c.stdout.strip()
            b = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], **kw)
            info["rama"] = b.stdout.strip() or None
            s = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", "efanalyzer"], **kw)
            info["cambios_locales"] = bool(s.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def build_id() -> str:
    """Texto corto: «compilación 1a2b3c4d» (+cambios locales) o «compilación desconocida»."""
    i = build_info()
    if not i.get("commit"):
        return "compilación desconocida"
    return f"compilación {i['commit'][:8]}" + (" +cambios locales" if i.get("cambios_locales") else "")


def version_label() -> str:
    """Versión visible completa, p. ej. «0.8.0a2 (M03, compilación 1a2b3c4d)»."""
    return f"{__version__} ({CANDIDATE}, {build_id()})"


def build_record() -> dict:
    """Datos de compilación para guardar en proyectos y exportaciones."""
    i = build_info()
    return {"version": __version__, "candidata": CANDIDATE, "commit": i.get("commit"), "rama": i.get("rama"),
            "cambios_locales": i.get("cambios_locales"), "origen": i.get("origen"), "construido": i.get("construido")}


def build_detail_html() -> str:
    """Detalle para la ventana «Acerca de»: commit completo, rama, origen y fecha de construcción."""
    import html
    i = build_info()
    parts = [f"Candidata {CANDIDATE}", f"commit {i.get('commit') or 'desconocido'}"]
    if i.get("rama"):
        parts.append(f"rama {i['rama']}")
    parts.append(f"ejecutado desde: {i.get('origen')}")
    if i.get("construido"):
        parts.append(f"construido {i['construido']}")
    if i.get("cambios_locales"):
        parts.append("con cambios locales sin confirmar")
    return html.escape(" · ".join(parts))
