"""Diálogo de importación con asignación manual de columnas y canales."""
from __future__ import annotations

import os

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.model import ROLES
from ..io import importers as I

ROLE_LABELS = {"electrofisiologia": "Electrofisiología", "ecg": "ECG", "estimulo": "Estímulo", "otro": "Otro"}
USE_TIME, USE_CHANNEL, USE_IGNORE = "Tiempo", "Canal", "Ignorar"


class ImportDialog(QtWidgets.QDialog):
    def __init__(self, raw: I.RawTable, parent=None):
        super().__init__(parent)
        self.raw = raw
        self.setWindowTitle(f"Importar — {os.path.basename(raw.path)}")
        self.resize(980, 680)
        spec = I.suggest_spec(raw)
        lay = QtWidgets.QVBoxLayout(self)

        info = QtWidgets.QLabel(
            f"<b>Archivo:</b> {raw.path}<br><b>Formato:</b> {raw.format.upper()} · "
            f"<b>Separador:</b> {self._delim_name(raw.delimiter)} · <b>Decimal:</b> '{raw.decimal}' · "
            f"<b>Bloques:</b> {len(raw.blocks)} · <b>Filas (bloque 1):</b> {raw.blocks[0].data.shape[0]:,} · "
            f"<b>SHA-256:</b> {raw.sha256[:16]}…<br>"
            "<i>El archivo original no se modifica; el proyecto guarda una copia de los datos y su huella.</i>")
        info.setWordWrap(True)
        info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(info)

        form = QtWidgets.QHBoxLayout()
        form.addWidget(QtWidgets.QLabel("Frecuencia de muestreo (Hz):"))
        self.fs = QtWidgets.QDoubleSpinBox()
        self.fs.setDecimals(4)
        self.fs.setRange(0.0, 1e7)
        self.fs.setValue(spec["fs"] or 0.0)
        form.addWidget(self.fs)
        self.fs_src = QtWidgets.QLabel(f"(origen: {spec['fs_source']})")
        form.addWidget(self.fs_src)
        form.addSpacing(20)
        form.addWidget(QtWidgets.QLabel("Bloques:"))
        self.blocks = QtWidgets.QComboBox()
        self.blocks.addItem("Todos (un registro por bloque)", "todos")
        for i, b in enumerate(raw.blocks):
            self.blocks.addItem(f"Bloque {i + 1} ({b.data.shape[0]:,} filas)", i)
        form.addWidget(self.blocks)
        form.addSpacing(20)
        form.addWidget(QtWidgets.QLabel("Nombre:"))
        self.name = QtWidgets.QLineEdit(os.path.splitext(os.path.basename(raw.path))[0])
        form.addWidget(self.name, 1)
        lay.addLayout(form)

        lay.addWidget(QtWidgets.QLabel("<b>Asignación de columnas</b> (corrija nombre, unidad y función si es necesario):"))
        self.map = QtWidgets.QTableWidget(raw.n_columns, 5)
        self.map.setHorizontalHeaderLabels(["Columna", "Uso", "Nombre", "Unidad", "Función"])
        self.map.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        chan_by_col = {c["column"]: c for c in spec["channels"]}
        for j in range(raw.n_columns):
            it = QtWidgets.QTableWidgetItem(f"{j + 1}: {raw.column_names[j]}")
            it.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.map.setItem(j, 0, it)
            use = QtWidgets.QComboBox()
            use.addItems([USE_TIME, USE_CHANNEL, USE_IGNORE])
            if spec["time_column"] == j:
                use.setCurrentText(USE_TIME)
            elif j in chan_by_col:
                use.setCurrentText(USE_CHANNEL)
            else:
                use.setCurrentText(USE_IGNORE)
            use.currentTextChanged.connect(self._on_use_changed)
            self.map.setCellWidget(j, 1, use)
            c = chan_by_col.get(j, {"name": raw.column_names[j], "unit": "", "role": "otro"})
            self.map.setItem(j, 2, QtWidgets.QTableWidgetItem(c["name"]))
            self.map.setItem(j, 3, QtWidgets.QTableWidgetItem(c["unit"]))
            role = QtWidgets.QComboBox()
            for r in ROLES:
                role.addItem(ROLE_LABELS[r], r)
            role.setCurrentIndex(ROLES.index(c["role"]))
            self.map.setCellWidget(j, 4, role)
        self.map.setMaximumHeight(36 + 30 * min(raw.n_columns, 8))
        lay.addWidget(self.map)

        lay.addWidget(QtWidgets.QLabel("<b>Vista previa</b> (primeras 200 filas del bloque 1):"))
        prev = raw.blocks[0].data[:200]
        self.preview = QtWidgets.QTableWidget(prev.shape[0], prev.shape[1])
        self.preview.setHorizontalHeaderLabels(raw.column_names)
        for i in range(prev.shape[0]):
            for j in range(prev.shape[1]):
                v = prev[i, j]
                self.preview.setItem(i, j, QtWidgets.QTableWidgetItem("" if np.isnan(v) else f"{v:.8g}"))
        self.preview.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.preview, 1)

        meta_txt = "; ".join(f"{k}: {' | '.join(map(str, v))}" for k, v in list(raw.metadata.items())[:12])
        warn = list(raw.warnings[:8])
        details = QtWidgets.QLabel(
            f"<b>Metadatos:</b> {meta_txt or '—'}" + (
                "<br><b style='color:#b26a00'>Avisos:</b> " + "<br>".join(warn) if warn else ""))
        details.setWordWrap(True)
        lay.addWidget(details)

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                          QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        btns.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Importar")
        btns.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        btns.accepted.connect(self._accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        self.recordings = []

    @staticmethod
    def _delim_name(d):
        return {"\t": "tabulador", ";": "punto y coma", ",": "coma", None: "espacios"}.get(d, repr(d))

    def _on_use_changed(self, text):
        if text != USE_TIME:
            return
        sender = self.sender()
        for j in range(self.map.rowCount()):
            w = self.map.cellWidget(j, 1)
            if w is not sender and w.currentText() == USE_TIME:
                w.blockSignals(True)
                w.setCurrentText(USE_IGNORE)
                w.blockSignals(False)
        # recalcular fs desde la nueva columna de tiempo si no hay Interval
        for j in range(self.map.rowCount()):
            if self.map.cellWidget(j, 1) is sender and "Interval" not in self.raw.metadata:
                d = np.diff(np.asarray(self.raw.blocks[0].data[:200_000, j]))  # inicio del registro
                d = d[np.isfinite(d) & (d > 0)]
                if d.size:
                    self.fs.setValue(1.0 / float(np.median(d)))
                    self.fs_src.setText("(origen: columna de tiempo)")

    def spec(self) -> dict:
        tcol, chans = None, []
        for j in range(self.map.rowCount()):
            use = self.map.cellWidget(j, 1).currentText()
            if use == USE_TIME:
                tcol = j
            elif use == USE_CHANNEL:
                chans.append({"column": j, "name": self.map.item(j, 2).text().strip() or f"Columna {j + 1}",
                              "unit": self.map.item(j, 3).text().strip(),
                              "role": self.map.cellWidget(j, 4).currentData()})
        return {"time_column": tcol, "fs": self.fs.value(), "channels": chans, "blocks": self.blocks.currentData()}

    def _accept(self):
        try:
            self.recordings = I.build_recordings(self.raw, self.spec(), name=self.name.text().strip() or None)
        except I.ImportErrorEF as e:
            QtWidgets.QMessageBox.warning(self, "Importación", str(e))
            return
        self.accept()
