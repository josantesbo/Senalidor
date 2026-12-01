"""E110: el manual que se instala con el programa debe decir la versión que se compila.

Defecto encontrado por la validación de instalación de 1.1.0a1: el manual seguía diciendo «1.0.1rc4».
"""
import os
import re

from efanalyzer import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_manual_dice_la_version_del_programa():
    txt = open(os.path.join(ROOT, "docs", "MANUAL_DE_USUARIO.md"), encoding="utf-8").read()
    m = re.search(r"Versión del programa: (\S+)", txt)
    assert m and m.group(1) == __version__
