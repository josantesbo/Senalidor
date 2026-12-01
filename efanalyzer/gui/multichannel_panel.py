"""S100 (S12, sección 24 de la misión): panel «Multicanal».

Reúne lo que ya existía disperso en menús contextuales (gui/channels.py): canales visibles, orden, superposición,
canal de referencia (derivación principal del ECG), registros sincronizados por tiempo y exportación por canal.
Todo es presentación: los datos no cambian.
"""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets


class MultichannelPanel(QtWidgets.QScrollArea):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        inner = QtWidgets.QWidget()
        self.setWidget(inner)
        L = QtWidgets.QVBoxLayout(inner)
        intro = QtWidgets.QLabel("<b>Multicanal</b><br><small>Cada canal con su escala y su unidad; la superposición "
                                 "solo junta canales de unidades compatibles. Sincronizar dibuja canales de otro "
                                 "registro con sus propios tiempos. Nada de esto cambia los datos.</small>")
        intro.setWordWrap(True)
        L.addWidget(intro)
        g = QtWidgets.QGroupBox("Canales del registro activo")
        gl = QtWidgets.QVBoxLayout(g)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Canal", "Unidad", "Superpuesto a"])
        self.tree.setRootIsDecorated(False)
        self.tree.setMinimumHeight(160)
        gl.addWidget(self.tree)
        row = QtWidgets.QHBoxLayout()
        b_up, b_down = QtWidgets.QPushButton("Subir"), QtWidgets.QPushButton("Bajar")
        self.sup = QtWidgets.QComboBox()
        self.sup.setToolTip("Superponer el canal elegido sobre otro de unidad compatible")
        b_sup = QtWidgets.QPushButton("Superponer")
        b_unsup = QtWidgets.QPushButton("Separar")
        for w in (b_up, b_down, self.sup, b_sup, b_unsup):
            row.addWidget(w)
        gl.addLayout(row)
        L.addWidget(g)
        g2 = QtWidgets.QGroupBox("Canal de referencia y registros sincronizados")
        f2 = QtWidgets.QFormLayout(g2)
        self.ref = QtWidgets.QComboBox()
        self.ref.setToolTip("Derivación principal del ECG del registro (la que usan los análisis por defecto)")
        f2.addRow("Referencia ECG:", self.ref)
        self.sync = QtWidgets.QListWidget()
        self.sync.setMaximumHeight(110)
        f2.addRow("Sincronizar con:", self.sync)
        L.addWidget(g2)
        b_exp = QtWidgets.QPushButton("Exportar por canal…")
        b_exp.setToolTip("Exportación guiada con la lista de canales para elegir (Ctrl+E)")
        L.addWidget(b_exp)
        L.addStretch(1)
        self.tree.itemChanged.connect(self._visibility)
        b_up.clicked.connect(lambda: self._move(-1))
        b_down.clicked.connect(lambda: self._move(+1))
        b_sup.clicked.connect(self._superpose)
        b_unsup.clicked.connect(lambda: self._superpose(clear=True))
        self.ref.activated.connect(self._set_ref)
        self.sync.itemChanged.connect(self._sync_changed)
        b_exp.clicked.connect(lambda: self.host.export_guided())

    def refresh_channels(self):
        h = self.host
        rec = h.current_recording()
        self.tree.blockSignals(True)
        self.tree.clear()
        self.sup.clear()
        self.ref.clear()
        self.sync.blockSignals(True)
        self.sync.clear()
        if rec is None:
            self.tree.blockSignals(False)
            self.sync.blockSignals(False)
            return
        sup = h.ui_channels()["superpuestos"]
        labels = {}
        for label, key, _ in h.channel_options():
            labels[key] = label
        for label, key, _ in h.channel_options():
            it = QtWidgets.QTreeWidgetItem([label, h._unit_of_key(key), labels.get(sup.get(key), "")])
            it.setData(0, QtCore.Qt.ItemDataRole.UserRole, key)
            it.setFlags(it.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, QtCore.Qt.CheckState.Unchecked if key in h.hidden else QtCore.Qt.CheckState.Checked)
            self.tree.addTopLevelItem(it)
            self.sup.addItem(label, key)
        for c in rec.channels:
            self.ref.addItem(c.name, c.id)
        principal = h.ecg_principal(rec.id)
        if principal:
            self.ref.setCurrentIndex(max(self.ref.findData(principal), 0))
        synced = set(h.ui_channels()["sincronizados"])
        for r in h.project.recordings:
            if r.id == rec.id:
                continue
            it = QtWidgets.QListWidgetItem(f"{r.name} [{r.id}]")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, r.id)
            it.setFlags(it.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.CheckState.Checked if r.id in synced else QtCore.Qt.CheckState.Unchecked)
            self.sync.addItem(it)
        self.tree.blockSignals(False)
        self.sync.blockSignals(False)

    def _selected_key(self):
        it = self.tree.currentItem()
        return it.data(0, QtCore.Qt.ItemDataRole.UserRole) if it else None

    def _visibility(self, it, _col):
        key = it.data(0, QtCore.Qt.ItemDataRole.UserRole)
        on = it.checkState(0) == QtCore.Qt.CheckState.Checked
        (self.host.hidden.discard if on else self.host.hidden.add)(key)
        self.host.refresh_view()

    def _move(self, delta):
        key = self._selected_key()
        if key:
            self.host.move_channel(key, delta)
            self.refresh_channels()

    def _superpose(self, clear=False):
        key = self._selected_key()
        if not key:
            return
        dst = None if clear else self.sup.currentData()
        if dst == key:
            return
        if not self.host.superpose(key, dst):
            QtWidgets.QMessageBox.information(self, "Superponer", "No se puede: unidades incompatibles o el destino ya "
                                              "está superpuesto a otro canal.")
        self.refresh_channels()

    def _set_ref(self, *_):
        cid = self.ref.currentData()
        if cid:
            self.host.set_lead(cid, principal=True)

    def _sync_changed(self, it):
        self.host.set_synchronized(it.data(QtCore.Qt.ItemDataRole.UserRole),
                                   it.checkState() == QtCore.Qt.CheckState.Checked)
