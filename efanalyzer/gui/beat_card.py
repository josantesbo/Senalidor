"""E110 (rediseño, fase B): ficha del latido elegido en el panel ECG.

Muestra las medidas del latido que se eligió en la tabla o con un clic en la gráfica, en lugar de escribirlas sobre el
trazo (tapaban la onda que se revisa). Solo presenta valores ya calculados: no recalcula nada.
"""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..analysis import review as RV

# (clave de la fila, etiqueta, decimales)
FIELDS = (("RR", "RR", 1), ("FC", "FC", 1), ("PR_PQ", "PR/PQ", 1), ("QRS", "QRS", 1), ("QT", "QT", 1),
          ("Tp_Te", "Tp–Te", 1), ("TQ", "TQ", 1), ("confianza_latido", "Confianza", 2))
STATE_TEXT = {RV.DETECTADO: "detectado", RV.PENDIENTE: "por revisar", RV.CORREGIDO: "corregido",
              RV.REVISADO: "revisado", RV.NO_IDENTIFICABLE: "no identificable", RV.RECHAZADO: "rechazado"}


def _fmt(cell, dec: int) -> str:
    v = (cell or {}).get("valor") if isinstance(cell, dict) else None
    if v is None:
        return "—"
    u = (cell or {}).get("unidad") or ""
    return f"{v:.{dec}f} {u}".replace(".", ",").strip()


class BeatCard(QtWidgets.QGroupBox):
    def __init__(self, host, parent=None):
        super().__init__("", parent)  # el título es la propia línea «Latido N» (sin rótulo duplicado)
        self.setAccessibleName("Latido elegido")
        self.setObjectName("tarjeta_latido")
        self.host = host
        self.row = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(4)
        self.title = QtWidgets.QLabel()
        self.title.setTextFormat(QtCore.Qt.TextFormat.RichText)
        lay.addWidget(self.title)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(1)
        self.values = {}
        for i, (key, lab, _d) in enumerate(FIELDS):
            k = QtWidgets.QLabel(lab)
            k.setProperty("muted", True)
            v = QtWidgets.QLabel("—")
            v.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            v.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(k, i // 2, (i % 2) * 2)
            grid.addWidget(v, i // 2, (i % 2) * 2 + 1)
            self.values[key] = v
        lay.addLayout(grid)
        row = QtWidgets.QHBoxLayout()
        self.b_rev = QtWidgets.QPushButton("Marcar revisado")
        self.b_rev.setToolTip("Marca este latido como revisado (se puede deshacer desde el menú de la tabla)")
        self.b_rev.clicked.connect(self._mark_reviewed)
        self.b_detail = QtWidgets.QPushButton("Vista detallada")
        self.b_detail.setToolTip("Latido ampliado con todos sus marcadores y medidas (Ctrl+D)")
        self.b_detail.clicked.connect(lambda: self.host.open_event_detail())
        row.addWidget(self.b_rev)
        row.addWidget(self.b_detail)
        lay.addLayout(row)
        self.clear()

    def clear(self):
        self.row = None
        self.title.setText("<span style='color:#7a7f85'>Elija un latido en la tabla o con un clic en la gráfica: "
                           "aquí verá sus medidas.</span>")
        for v in self.values.values():
            v.setText("—")
        self.b_rev.setEnabled(False)
        self.b_detail.setEnabled(False)

    def show_row(self, res: dict | None, row: int):
        rows = (res or {}).get("filas") or []
        if not 0 <= row < len(rows):
            self.clear()
            return
        r = rows[row]
        self.row = row
        t = (r.get("t_R") or {}).get("valor")
        state = r.get("estado_revision") or ""
        st = STATE_TEXT.get(state, state)
        warn = state in (RV.PENDIENTE, RV.NO_IDENTIFICABLE, RV.RECHAZADO)
        col = "#a15c00" if warn else "#2e7d32" if state in (RV.REVISADO, RV.CORREGIDO) else "#7a7f85"
        tt = "" if t is None else f" · R en {t:.3f} s".replace(".", ",")
        rid = r.get("latido_id") or ""
        self.title.setText(f"<b>Latido {row + 1}</b> <span style='color:{col}'>{'⚠ ' if warn else ''}{st}</span>"
                           f"<br><small style='color:#7a7f85'>{rid}{tt}</small>")
        for key, _lab, dec in FIELDS:
            self.values[key].setText(_fmt(r.get(key), dec))
        self.b_rev.setEnabled(state != RV.REVISADO)
        self.b_detail.setEnabled(True)

    def _mark_reviewed(self):
        if self.row is None:
            return
        self.host.set_review_state("ecg", [self.row], RV.REVISADO)
