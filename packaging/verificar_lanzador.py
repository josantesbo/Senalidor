"""Comprueba que `efanalyzer` se carga desde la carpeta indicada y muestra la compilación (lanzador L01).

Uso: python verificar_lanzador.py <carpeta>. Sale con 0 si coincide y con 3 si el paquete viene de otro sitio.
"""
import os
import sys

folder = os.path.normcase(os.path.abspath(sys.argv[1]))
sys.path.insert(0, folder)
import efanalyzer  # noqa: E402
from efanalyzer.buildinfo import version_label  # noqa: E402

pkg = os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(efanalyzer.__file__))))
print(f"Señalidor {version_label()}")
print(f"Código: {pkg}")
sys.exit(0 if pkg == folder else 3)
