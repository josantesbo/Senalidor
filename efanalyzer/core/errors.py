"""S100 (S13): mensajes de error comprensibles. El detalle técnico va al registro (log), no a la pantalla.

Ejemplo: «IndexError: list index out of range» se muestra como «No fue posible analizar este segmento porque no
contiene suficientes muestras válidas.» y el rastreo completo queda en el registro técnico de la sesión.
"""
from __future__ import annotations

import errno
import logging
import traceback

log = logging.getLogger("efanalyzer")

_BY_TYPE = (
    (MemoryError, "No hay memoria suficiente para esta operación. Cierre otros programas o trabaje con un tramo más "
                  "corto del registro."),
    (PermissionError, "Sin permiso para escribir en la carpeta de destino, o el archivo está abierto en otro "
                      "programa (por ejemplo, Excel). Ciérrelo o elija otra carpeta."),
    (FileNotFoundError, "No se encontró el archivo o la carpeta. Puede que se haya movido o borrado."),
    (IsADirectoryError, "Se esperaba un archivo y se indicó una carpeta."),
    (UnicodeDecodeError, "El archivo tiene caracteres que no se pueden leer con la codificación esperada. Expórtelo "
                         "de nuevo como texto UTF-8 o elija la codificación en la configuración de importación."),
    (IndexError, "No fue posible analizar este segmento porque no contiene suficientes muestras válidas."),
    (ZeroDivisionError, "No fue posible calcular el resultado: el tramo no tiene datos suficientes (división entre "
                        "cero evitada)."),
    (KeyError, "Falta un dato interno necesario para esta operación (canal, registro o resultado ya no existe). "
               "Vuelva a seleccionar el registro y el canal."),
)


def friendly(e: BaseException, context: str = "") -> str:
    """Texto para el usuario. Registra el rastreo técnico en el log. Los mensajes que el programa ya redactó en
    español (ValueError o RuntimeError propios) se muestran tal cual."""
    log.error("%s%s", f"{context}: " if context else "", "".join(traceback.format_exception(type(e), e,
                                                                                          e.__traceback__)))
    if isinstance(e, OSError) and getattr(e, "errno", None) == errno.ENOSPC:
        return "No queda espacio en el disco de destino."
    for t, msg in _BY_TYPE:
        if isinstance(e, t):
            return msg
    text = str(e).strip()
    if isinstance(e, (ValueError, RuntimeError)) and text and _looks_spanish(text):
        return text
    if isinstance(e, OSError):
        return "No se pudo leer o escribir el archivo. Compruebe que la ruta existe y que tiene permiso."
    return "Ocurrió un problema inesperado. El detalle técnico quedó en el registro de errores (errores.log)."


def user_message(e: BaseException) -> str:
    """Como friendly(), sin volver a registrar el rastreo (quien llama ya lo guardó)."""
    lg = logging.getLogger("efanalyzer")
    prev = lg.disabled
    lg.disabled = True
    try:
        return friendly(e)
    finally:
        lg.disabled = prev


def _looks_spanish(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in (" el ", " la ", " de ", " no ", " del ", " los ", " las ", "ningún", "debe", "señal",
                                "registro", "canal", "muestras")) or any(ch in t for ch in "áéíóúñ¿¡")
