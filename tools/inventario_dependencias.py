"""S100 (sección 45): inventario de dependencias y SBOM (CycloneDX 1.5, JSON) de una compilación de Señalidor.

Uso: python -I tools/inventario_dependencias.py SALIDA_DIR [--dist CARPETA_DEL_EJECUTABLE]

Ejecútese con el MISMO entorno de Python que construyó el ejecutable. Escribe en SALIDA_DIR:
- `sbom_cyclonedx.json`: componentes de ejecución (cierre de las dependencias declaradas en pyproject.toml) con
  versión, licencia declarada en los metadatos, purl y SHA-256 del registro RECORD del paquete instalado;
- `INVENTARIO_DEPENDENCIAS.md`: la misma lista en una tabla, más el entorno de construcción (Python, PyInstaller,
  Qt) y, con --dist, qué paquetes aparecen dentro del ejecutable.
No incluye rutas locales: solo nombres de paquete y versiones.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata as md

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def declared() -> list[str]:
    import tomllib
    with open(os.path.join(REPO, "pyproject.toml"), "rb") as f:
        deps = tomllib.load(f)["project"]["dependencies"]
    return [re.split(r"[<>=!~;\[ ]", d, maxsplit=1)[0] for d in deps]


def closure(roots: list[str]) -> dict:
    seen, todo = {}, list(roots)
    while todo:
        n = _norm(todo.pop())
        if n in seen:
            continue
        try:
            dist = md.distribution(n)
        except md.PackageNotFoundError:
            seen[n] = None
            continue
        seen[n] = dist
        for req in dist.requires or []:
            if ";" in req and "extra ==" in req:
                continue  # dependencias opcionales
            if ";" in req:
                marker = req.split(";", 1)[1]
                if "sys_platform" in marker and "win32" not in marker and "!=" not in marker:
                    continue
            todo.append(re.split(r"[<>=!~;\[ (]", req, maxsplit=1)[0])
    return {k: v for k, v in seen.items() if v is not None}


def license_of(dist) -> str:
    m = dist.metadata
    expr = m.get("License-Expression")
    if expr:
        return expr.strip()
    lic = (m.get("License") or "").strip()
    if lic and len(lic) < 80 and "\n" not in lic:
        return lic
    cls = [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::")]
    return "; ".join(cls) if cls else "ver metadatos del paquete"


def _only_stubs(dist, owners: dict) -> bool:
    """Paquete agrupador cuyos archivos PROPIOS (que ninguna otra distribución declara) son solo definiciones de
    tipos, p. ej. PySide6 frente a PySide6_Essentials: su __init__.py y sus módulos comunes también los declara
    Essentials."""
    own = [f for f in dist.files or [] if f.parts and not f.parts[0].endswith((".dist-info", ".data"))
           and "__pycache__" not in f.parts and owners.get(str(f), 0) <= 1]
    return bool(own) and all(f.suffix in (".pyi", ".typed") for f in own)


def record_sha(dist) -> str:
    try:
        txt = dist.read_text("RECORD") or ""
    except Exception:  # noqa: BLE001
        txt = ""
    return hashlib.sha256(txt.encode("utf-8")).hexdigest() if txt else ""


def main():
    out = sys.argv[1]
    dist_dir = sys.argv[sys.argv.index("--dist") + 1] if "--dist" in sys.argv else None
    os.makedirs(out, exist_ok=True)
    sys.path.insert(0, REPO)
    import efanalyzer
    comps = closure(declared())
    bundled = set()
    owners = {}
    if dist_dir and os.path.isdir(dist_dir):
        # S100 (rc1): por ARCHIVO, no por carpeta. Los módulos .py van dentro del archivo PYZ (lista en PYZ-00.toc de
        # la carpeta de trabajo de PyInstaller); bibliotecas y datos se copian con su ruta relativa en _internal. Por
        # carpeta, openpyxl salía «no» (está en el PYZ) y PySide6_WebEngine «sí» (comparte la carpeta PySide6).
        import ast
        internal = os.path.join(dist_dir, "_internal") if os.path.isdir(os.path.join(dist_dir, "_internal")) else dist_dir
        work = sys.argv[sys.argv.index("--work") + 1] if "--work" in sys.argv else None
        pyz = set()
        if work and os.path.isfile(os.path.join(work, "PYZ-00.toc")):
            toc = ast.literal_eval(open(os.path.join(work, "PYZ-00.toc"), encoding="utf-8").read())
            pyz = {e[0] for e in toc[1]}
        # un archivo que declaran varias distribuciones (p. ej. PySide6/__init__.py en todas las de PySide6) no
        # prueba que una de ellas esté dentro
        for n, d in comps.items():
            for f in d.files or []:
                owners[str(f)] = owners.get(str(f), 0) + 1
        for n, d in comps.items():
            for f in d.files or []:
                parts = f.parts
                if not parts or parts[0].endswith((".dist-info", ".data")) or "__pycache__" in parts:
                    continue
                if owners.get(str(f), 0) > 1:
                    continue
                if f.suffix == ".py":
                    mod = ".".join(parts)[:-3]
                    mod = mod[:-9] if mod.endswith(".__init__") else mod
                    hit = mod in pyz
                else:
                    hit = os.path.isfile(os.path.join(internal, *parts))
                if hit:
                    bundled.add(n)
                    break
    tools = {}
    for t in ("pyinstaller", "pytest"):
        try:
            tools[t] = md.version(t)
        except md.PackageNotFoundError:
            pass
    try:
        from PySide6 import QtCore
        qt = QtCore.qVersion()
    except Exception:  # noqa: BLE001
        qt = "?"
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    bom = {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": now,
                     "tools": [{"name": "tools/inventario_dependencias.py", "version": efanalyzer.__version__}],
                     "component": {"type": "application", "name": "Señalidor", "version": efanalyzer.__version__,
                                   "description": "Research/Laboratory Release"},
                     "properties": [{"name": "python", "value": platform.python_version()},
                                    {"name": "qt", "value": qt}] +
                                   [{"name": f"herramienta:{k}", "value": v} for k, v in tools.items()]},
        "components": []}
    rows = []
    for n in sorted(comps):
        d = comps[n]
        name, ver = d.metadata["Name"], d.version
        lic = license_of(d)
        c = {"type": "library", "name": name, "version": ver, "purl": f"pkg:pypi/{_norm(name)}@{ver}",
             "licenses": [{"license": {"name": lic}}],
             "hashes": ([{"alg": "SHA-256", "content": record_sha(d)}] if record_sha(d) else []),
             "properties": [{"name": "en_el_ejecutable", "value": ("sí" if n in bundled else
                                                                      ("no (solo definiciones de tipos .pyi)"
                                                                       if _only_stubs(d, owners) else "no (excluido)"))
                             if dist_dir else "no comprobado"}]}
        bom["components"].append(c)
        rows.append((name, ver, lic, c["properties"][0]["value"]))
    with open(os.path.join(out, "sbom_cyclonedx.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(bom, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "INVENTARIO_DEPENDENCIAS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# Inventario de dependencias de Señalidor {efanalyzer.__version__}\n\n")
        f.write(f"Generado el {now} por `tools/inventario_dependencias.py` con el entorno de construcción.\n\n")
        f.write(f"Entorno: Python {platform.python_version()} (64 bits), Qt {qt}, "
                + ", ".join(f"{k} {v}" for k, v in tools.items()) + ".\n\n")
        f.write("| Paquete | Versión | Licencia declarada en sus metadatos | Dentro del ejecutable |\n|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |\n")
        if dist_dir:
            f.write("\nCómo se decide «dentro del ejecutable»: un archivo propio del paquete (que ninguna otra "
                    "distribución declara) está en la carpeta del programa o, si es un módulo .py, en el archivo PYZ "
                    "de PyInstaller. «PySide6» es un paquete agrupador: Qt y sus módulos van en PySide6_Essentials y "
                    "PySide6_Addons, y sus archivos propios (definiciones de tipos y configuración de compilación) no "
                    "hacen falta para ejecutar. PySide6_WebEngine está excluido en `packaging/senalidor.spec`.\n")
        f.write("\nLos textos completos de las licencias están en `LICENCIAS_TERCEROS.md` y en las carpetas "
                "`*.dist-info` de cada paquete. SBOM: `sbom_cyclonedx.json` (CycloneDX 1.5).\n")
    print(f"{len(rows)} componentes; en el ejecutable: {len(bundled) if dist_dir else 'no comprobado'}")


if __name__ == "__main__":
    main()
