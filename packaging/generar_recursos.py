"""Genera los recursos de empaquetado a partir del símbolo SVG de Señalidor.

- senalidor.ico: icono de Windows con 16, 20, 24, 32, 40, 48, 64, 128 y 256 px (por debajo de 32 px se usa la
  variante simplificada). Se escribe a mano el contenedor ICO con imágenes PNG, que Windows Vista y
  posteriores leen, para no depender del plugin ICO de Qt (solo guarda un tamaño).
- version_info.txt: información de versión del ejecutable (PyInstaller).
- instalador_*.bmp: imágenes del asistente de instalación (Inno Setup).
- senalidor_mono.svg: variante monocromática para documentos (copiada a docs/identidad).
"""
import hashlib
import io
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from efanalyzer import APP_NAME, APP_SUBTITLE, __version__  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from efanalyzer.gui import theme  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICO_P02R1_SHA256 = "15daa6be0f0ad1fd2add8406e7e95679319421e554bd26d049eb472aeaf79ef1"


def png_bytes(pm: QtGui.QPixmap) -> bytes:
    ba = QtCore.QByteArray()
    buf = QtCore.QBuffer(ba)
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    pm.toImage().save(buf, "PNG")
    buf.close()
    return bytes(ba)


def write_ico(path: str):
    imgs = [(s, png_bytes(theme.logo_pixmap(s))) for s in SIZES]
    out = io.BytesIO()
    out.write(struct.pack("<HHH", 0, 1, len(imgs)))
    offset = 6 + 16 * len(imgs)
    for s, data in imgs:
        out.write(struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    for _, data in imgs:
        out.write(data)
    with open(path, "wb") as fh:
        fh.write(out.getvalue())


def write_bmp(path: str, w: int, h: int, big: bool):
    img = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor(theme.BRAND["petroleo"] if big else "#ffffff"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if big:
        s = min(w - 24, 140)
        p.drawPixmap((w - s) // 2, 40, theme.logo_pixmap(s))
        p.setPen(QtGui.QColor("#ffffff"))
        f = QtGui.QFont("Segoe UI")
        f.setPixelSize(22)
        f.setWeight(QtGui.QFont.Weight.DemiBold)
        p.setFont(f)
        p.drawText(QtCore.QRect(0, 200, w, 30), QtCore.Qt.AlignmentFlag.AlignHCenter, APP_NAME)
        f.setPixelSize(11)
        f.setWeight(QtGui.QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QtGui.QColor("#dbe7f0"))
        p.drawText(QtCore.QRect(10, 236, w - 20, 60),
                   int(QtCore.Qt.AlignmentFlag.AlignHCenter) | int(QtCore.Qt.TextFlag.TextWordWrap), APP_SUBTITLE)
    else:
        s = min(w, h) - 6
        p.drawPixmap((w - s) // 2, (h - s) // 2, theme.logo_pixmap(s))
    p.end()
    img.save(path, "BMP")


def numeric_version():
    import re
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", __version__)
    return tuple(int(x) for x in m.groups()) + (0,) if m else (0, 0, 0, 0)


def main():
    # E101: el icono es el archivo original del piloto P02-R1, copiado byte a byte; no se regenera desde el SVG.
    original = os.path.join(HERE, "identidad", "senalidor_P02R1.ico")
    with open(original, "rb") as fh:
        datos = fh.read()
    if hashlib.sha256(datos).hexdigest() != ICO_P02R1_SHA256:
        raise SystemExit(f"El icono original no coincide con su huella: {original}")
    with open(os.path.join(HERE, "senalidor.ico"), "wb") as fh:
        fh.write(datos)
    write_bmp(os.path.join(HERE, "instalador_lateral.bmp"), 164, 314, True)
    write_bmp(os.path.join(HERE, "instalador_pequeno.bmp"), 55, 58, False)
    ver = numeric_version()
    with open(os.path.join(HERE, "version_info.txt"), "w", encoding="utf-8") as f:
        f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={ver}, prodvers={ver}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[StringFileInfo([StringTable('0C0A04B0', [
      StringStruct('CompanyName', 'Señalidor, proyecto de investigación (sin aval institucional)'),
      StringStruct('FileDescription', '{APP_NAME}: {APP_SUBTITLE}'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{__version__}'),
      StringStruct('LegalCopyright', 'Software de investigación; no es un dispositivo médico'),
      StringStruct('OriginalFilename', 'Senalidor.exe')])]),
        VarFileInfo([VarStruct('Translation', [3082, 1200])])]
)
""")
    print("recursos generados:", sorted(f for f in os.listdir(HERE) if f.endswith((".ico", ".bmp", ".txt"))))


if __name__ == "__main__":
    main()
