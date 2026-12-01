"""Diálogo de metadatos experimentales de un registro."""
from __future__ import annotations

from PySide6 import QtWidgets

from ..core.model import EXPERIMENT_FIELDS, RESPONSE_TYPES

SUGGESTIONS = {
    "especie": ["", "rata", "ratón", "humano", "otra"],
    "sexo": ["", "hembra", "macho", "no registrado"],
}
RESPONSE_LABELS = {"no_determinada": "No determinada", "CNAP": "CNAP (potencial de acción nervioso compuesto)",
                   "CMAP": "CMAP (potencial de acción muscular compuesto)", "otra": "Otra"}


class MetadataDialog(QtWidgets.QDialog):
    def __init__(self, rec_name: str, values: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Metadatos experimentales — {rec_name}")
        self.resize(560, 560)
        lay = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel("Datos descriptivos del experimento. El programa no los infiere: deje vacío lo que no "
                                "conste. «Tipo de respuesta» queda como «No determinada» mientras no se haya "
                                "verificado si es un CNAP, un CMAP u otra respuesta.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QtWidgets.QFormLayout()
        self.w = {}
        for key, label in EXPERIMENT_FIELDS:
            v = values.get(key, "")
            if key == "tipo_respuesta":
                w = QtWidgets.QComboBox()
                for t in RESPONSE_TYPES:
                    w.addItem(RESPONSE_LABELS[t], t)
                w.setCurrentIndex(max(w.findData(v or "no_determinada"), 0))
            elif key in SUGGESTIONS:
                w = QtWidgets.QComboBox()
                w.setEditable(True)
                w.addItems(SUGGESTIONS[key])
                w.setCurrentText(v)
            elif key == "notas":
                w = QtWidgets.QPlainTextEdit(v)
                w.setMaximumHeight(70)
            else:
                w = QtWidgets.QLineEdit(v)
            form.addRow(label + ":", w)
            self.w[key] = w
        lay.addLayout(form)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                        QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Guardar")
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self) -> dict:
        out = {}
        for key, w in self.w.items():
            if isinstance(w, QtWidgets.QComboBox) and key == "tipo_respuesta":
                out[key] = w.currentData()
            elif isinstance(w, QtWidgets.QComboBox):
                out[key] = w.currentText().strip()
            elif isinstance(w, QtWidgets.QPlainTextEdit):
                out[key] = w.toPlainText().strip()
            else:
                out[key] = w.text().strip()
        return out
