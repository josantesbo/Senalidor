"""M03 (fase 7): registro de errores sin datos identificables.

Un error puede llevar en su mensaje la ruta o el nombre de un archivo de datos (por ejemplo,
«C:\\Users\\nombre\\ECG\\Perez Juan.txt»). `redact`:

1. sustituye la carpeta personal por %USERPROFILE%;
2. reduce cada ruta completa que termina en un archivo de datos a «<ruta>\\<archivo>.ext» (también con espacios);
3. reduce los nombres sueltos de archivos de datos a «<archivo>.ext».

Las rutas del código del programa (`…\\efanalyzer\\….py`), necesarias para diagnosticar, se conservan. Límite
conocido: un nombre suelto con espacios fuera de una ruta completa solo se reduce desde el último espacio.
"""
from __future__ import annotations

import os
import re

DATA_EXT = ("txt", "csv", "tsv", "xlsx", "xls", "efproj", "adicht", "json", "html", "htm", "pdf", "svg", "png",
            "npy", "npz", "bak", "tmp", "mat", "edf", "dat", "hea", "atr")
_EXT = "(?:" + "|".join(DATA_EXT) + ")"
_FULL = re.compile(r"(?:[A-Za-z]:|%USERPROFILE%|\\\\[^\\\s]+)[\\/][^\"'<>|*?\r\n]*?\.(?P<ext>" + _EXT + r")(?![\w.])",
                   re.IGNORECASE)
_BARE = re.compile(r"(?<![\w<])[^\s\"'<>|*?\\/:]+\.(?P<ext>" + _EXT + r")(?![\w.])", re.IGNORECASE)


def redact(text: str, home: str | None = None) -> str:
    home = home if home is not None else os.path.expanduser("~")
    out = text
    if home and len(home) > 3:
        for h in sorted({home, home.replace("\\", "/")}, key=len, reverse=True):
            out = re.sub(re.escape(h), "%USERPROFILE%", out, flags=re.IGNORECASE)
    out = _FULL.sub(lambda m: f"<ruta>\\<archivo>.{m.group('ext')}", out)
    return _BARE.sub(lambda m: f"<archivo>.{m.group('ext')}", out)
