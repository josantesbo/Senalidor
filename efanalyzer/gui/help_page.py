"""S100 (S12, sección 37 de la misión): página «Ayuda» con las guías dentro del programa.

Las guías son archivos Markdown de docs/ (se empaquetan con el ejecutable). Si una guía falta, la página lo dice y
no inventa contenido.
"""
from __future__ import annotations

import os
import sys

from PySide6 import QtCore, QtWidgets

GUIDES = (
    ("Guía paso a paso con imágenes (empiece aquí)", "guias/GUIA_PASO_A_PASO.md"),
    ("Guía completa: cada sección paso a paso", "guias/GUIA_COMPLETA.md"),
    ("Guía rápida (Isac)", "guias/GUIA_RAPIDA_ISAC.md"),
    ("Manual completo", "MANUAL_DE_USUARIO.md"),
    ("ECG en humano, rata y ratón", "guias/GUIA_ECG_ESPECIES.md"),
    ("Variabilidad (HRV)", "guias/GUIA_HRV.md"),
    ("Calidad de señal", "guias/GUIA_CALIDAD_SENAL.md"),
    ("Presión arterial", "guias/GUIA_PRESION_ARTERIAL.md"),
    ("Potenciales evocados y multicanal", "guias/GUIA_EVOCADOS_MULTICANAL.md"),
    ("Exportación", "guias/GUIA_EXPORTACION.md"),
    ("Corrección manual, deshacer y bitácora", "guias/GUIA_CORRECCION_MANUAL.md"),
    ("Figuras científicas", "guias/GUIA_FIGURAS.md"),
    ("Comparación manual frente a Señalidor", "guias/GUIA_COMPARACION.md"),
    ("Interpretación de advertencias y estados", "guias/GUIA_ADVERTENCIAS.md"),
    ("Actualizaciones", "guias/GUIA_ACTUALIZACIONES.md"),
    ("Metodología científica", "SEÑALIDOR_METODOLOGIA.md"),
    ("Limitaciones conocidas", "LIMITACIONES.md"),
)


def docs_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "docs")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "docs"))


class HelpPage(QtWidgets.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        lay = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        title = QtWidgets.QLabel("<b style='font-size:13pt'>Ayuda</b>")
        left.addWidget(title)
        self.list = QtWidgets.QListWidget()
        for lab, rel in GUIDES:
            it = QtWidgets.QListWidgetItem(lab)
            it.setData(QtCore.Qt.ItemDataRole.UserRole, rel)
            self.list.addItem(it)
        self.list.setMaximumWidth(300)
        left.addWidget(self.list, 1)
        left.addWidget(QtWidgets.QLabel("<b>Recorridos guiados</b>"))
        for txt, key in (("▶ Recorrido general de la pantalla", "general"),
                         ("▶ ECG: analizar y corregir marcadores", "ecg"),
                         ("▶ Exportar resultados", "exportar"),
                         ("▶ Estadística: comparar grupos y graficar", "estadistica")):
            b = QtWidgets.QPushButton(txt)
            b.setToolTip("Recuadros flotantes que van señalando cada paso sobre la ventana (Esc para salir)")
            b.clicked.connect(lambda _=False, k=key: host.start_tour(k))
            left.addWidget(b)
        for txt, fn in (("Atajos y uso del visor", host.help_view), ("Acerca de y limitaciones", host.about),
                        ("Buscar actualizaciones…", host.check_updates)):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            left.addWidget(b)
        lay.addLayout(left)
        self.text = QtWidgets.QTextBrowser()
        self.text.setOpenExternalLinks(True)
        lay.addWidget(self.text, 1)
        self.list.currentRowChanged.connect(self.show_guide)
        self.list.setCurrentRow(0)

    def show_guide(self, i: int):
        if not 0 <= i < len(GUIDES):
            return
        lab, rel = GUIDES[i]
        d = docs_dir()
        path = os.path.join(d, rel)
        if not os.path.isfile(path):
            self.text.setMarkdown(f"# {lab}\n\nNo se encontró la guía `{rel}` en esta instalación.")
            return
        self.text.document().setBaseUrl(QtCore.QUrl.fromLocalFile(os.path.dirname(path) + os.sep))
        with open(path, encoding="utf-8") as fh:
            self.text.setMarkdown(fh.read())
        try:
            from .main_window import fit_images
            fit_images(self.text.document(), os.path.dirname(path), 900)
        except Exception:  # noqa: BLE001 — sin imágenes la guía se sigue leyendo
            pass
