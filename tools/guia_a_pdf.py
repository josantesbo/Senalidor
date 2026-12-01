"""1.1.1: convierte docs/guias/GUIA_PASO_A_PASO.md (con sus imágenes) en un PDF para enviar o imprimir.

Uso: python -I tools/guia_a_pdf.py SALIDA.pdf [GUIA.md]   (por defecto, la guía paso a paso; 1.2.0: cualquier guía)
Usa el mismo intérprete de Markdown que la página de Ayuda del programa (Qt), así que el PDF dice lo mismo que la guía
instalada. Las imágenes se escalan al ancho de la página.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

SRC = os.path.join(ROOT, "docs", "guias", "GUIA_PASO_A_PASO.md")


def main(out: str, src: str = SRC, title: str | None = None):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841
    base = os.path.dirname(os.path.abspath(src))
    md = open(src, encoding="utf-8").read()
    doc = QtGui.QTextDocument()
    doc.setDefaultFont(QtGui.QFont("Segoe UI", 10))
    doc.setBaseUrl(QtCore.QUrl.fromLocalFile(base + os.sep))
    doc.setDefaultStyleSheet("h1{color:#0f6b78;} h2{color:#0f6b78;margin-top:14px;} table{border-collapse:collapse;}"
                             "td,th{border:1px solid #d0d6db;padding:3px 6px;}")
    doc.setMarkdown(md)
    writer = QtGui.QPdfWriter(out)
    writer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.Letter))
    writer.setPageMargins(QtCore.QMarginsF(16, 14, 16, 14), QtGui.QPageLayout.Unit.Millimeter)
    writer.setResolution(150)
    from efanalyzer import __version__
    writer.setTitle(title or f"Señalidor {__version__} · Guía paso a paso")
    writer.setCreator("Señalidor")
    # ancho útil en puntos del documento: las imágenes se limitan a ese ancho manteniendo la proporción
    page_w = writer.pageLayout().paintRectPixels(writer.resolution()).width()
    doc.setPageSize(QtCore.QSizeF(page_w, writer.pageLayout().paintRectPixels(writer.resolution()).height()))
    max_w = page_w * 0.98
    cur = QtGui.QTextCursor(doc)
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            fmt = frag.charFormat()
            if fmt.isImageFormat():
                imf = fmt.toImageFormat()
                path = os.path.join(base, imf.name())
                img = QtGui.QImage(path)
                if not img.isNull():
                    doc.addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl(imf.name()), img)
                    scale = min(1.0, max_w / img.width())
                    imf.setWidth(img.width() * scale)
                    imf.setHeight(img.height() * scale)
                    cur.setPosition(frag.position())
                    cur.setPosition(frag.position() + frag.length(), QtGui.QTextCursor.MoveMode.KeepAnchor)
                    cur.setCharFormat(imf)
            it += 1
        block = block.next()
    doc.print_(writer)
    print("PDF:", out, f"({doc.pageCount()} páginas)")


if __name__ == "__main__":
    src = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else SRC
    # 1.2.1: el título del PDF sale del encabezado de la guía (antes decía siempre «Guía paso a paso»)
    head = next((ln[2:].strip() for ln in open(src, encoding="utf-8") if ln.startswith("# ")), None)
    main(os.path.abspath(sys.argv[1]), src, head)
