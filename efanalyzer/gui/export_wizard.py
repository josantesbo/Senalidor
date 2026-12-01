"""S100 (S2): diálogo «Exportar». Qué registros, qué contenido, qué formato y dónde, sin ambigüedad.

1. Registros: registro actual, registros seleccionados o todos; tabla Seleccionar · Registro · ID · Especie ·
   Canales · Estado. Los excluidos de informes y exportaciones aparecen deshabilitados (se incluyen desde el árbol).
2. Contenido: módulos de análisis (solo los que tienen resultados), canales y periodo.
3. Formatos: Excel científico, CSV, informes HTML y PDF (completo y breve), señales y texto para LabChart.
4. Destino: carpeta y nombre base (propuesto según la selección, nunca el del primer archivo importado).

Antes de exportar muestra «Se exportarán N registros, M canales y K módulos de análisis» y una vista previa de la
tabla principal con su `registro_id`. Exporta con gui/export_engine.py.
"""
from __future__ import annotations

import json
import os

from PySide6 import QtCore, QtGui, QtWidgets

from ..core import selection as SEL
from . import export_engine as ENG

_SETTINGS_KEY = "exportacion/guiada"
DEFAULT_FORMATS = ("xlsx", "pdf_breve")


class ChannelPicker(QtWidgets.QDialog):
    """Canales por registro (originales y derivados). Devuelve {registro_id: claves} o None (todos)."""

    def __init__(self, host, rec_ids, current: dict | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Canales que se exportan")
        self.resize(520, 460)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Desmarque los canales que no quiera exportar. Un canal original también "
                                       "entra si es el origen de un derivado elegido (procedencia)."))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Canal", "Unidad", "Tipo"])
        self.tree.setColumnWidth(0, 260)
        lay.addWidget(self.tree, 1)
        P = host.project
        for rid in rec_ids:
            rec = P.recording(rid)
            top = QtWidgets.QTreeWidgetItem([f"{rec.name} [{rec.id}]", "", ""])
            top.setFlags(top.flags() & ~QtCore.Qt.ItemFlag.ItemIsSelectable)
            self.tree.addTopLevelItem(top)
            chosen = None if current is None else set(current.get(rid, ()))
            for c in rec.channels:
                it = QtWidgets.QTreeWidgetItem([c.name, c.unit, "original"])
                it.setData(0, QtCore.Qt.ItemDataRole.UserRole, (rid, f"orig:{c.id}"))
                it.setCheckState(0, QtCore.Qt.CheckState.Checked if chosen is None or f"orig:{c.id}" in chosen
                                 else QtCore.Qt.CheckState.Unchecked)
                top.addChild(it)
            for d in P.derived:
                if d.recording_id != rid:
                    continue
                it = QtWidgets.QTreeWidgetItem([d.name, "", "derivado"])
                it.setData(0, QtCore.Qt.ItemDataRole.UserRole, (rid, f"der:{d.id}"))
                it.setCheckState(0, QtCore.Qt.CheckState.Checked if chosen is None or f"der:{d.id}" in chosen
                                 else QtCore.Qt.CheckState.Unchecked)
                top.addChild(it)
            top.setExpanded(True)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def value(self) -> dict | None:
        out, all_on = {}, True
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                it = top.child(j)
                rid, key = it.data(0, QtCore.Qt.ItemDataRole.UserRole)
                out.setdefault(rid, [])
                if it.checkState(0) == QtCore.Qt.CheckState.Checked:
                    out[rid].append(key)
                else:
                    all_on = False
        return None if all_on else {k: tuple(v) for k, v in out.items()}


class ExportDialog(QtWidgets.QDialog):
    COLS = ("", "Registro", "ID", "Especie", "Canales", "Estado")

    def __init__(self, host, parent=None):
        super().__init__(parent or host)
        self.host = host
        self.channels: dict | None = None
        self.result: dict | None = None
        self.setWindowTitle("Exportar resultados")
        self.setObjectName("dialogo_exportar")
        self.resize(1060, 720)
        lay = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel("<b style='font-size:13pt'>Exportar resultados</b><br><span>Elija qué registros, "
                                "qué contenido y en qué formato. Cada salida lleva el identificador interno de cada "
                                "registro.</span>")
        head.setWordWrap(True)
        lay.addWidget(head)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        lay.addWidget(split, 1)

        # --------------------------------------------------------------- 1. registros
        left = QtWidgets.QGroupBox("1 · Registros")
        ll = QtWidgets.QVBoxLayout(left)
        self.mode_group = QtWidgets.QButtonGroup(self)
        rec = host.current_recording()
        self.r_actual = QtWidgets.QRadioButton(
            "Registro actual" + (f": {rec.name} [{rec.id}]" if rec is not None else " (ninguno activo)"))
        self.r_sel = QtWidgets.QRadioButton("Registros seleccionados en la lista")
        self.r_all = QtWidgets.QRadioButton("Todos los registros")
        for i, b in enumerate((self.r_actual, self.r_sel, self.r_all)):
            self.mode_group.addButton(b, i)
            ll.addWidget(b)
        self.table = QtWidgets.QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(list(self.COLS))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        ll.addWidget(self.table, 1)
        row = QtWidgets.QHBoxLayout()
        b_all = QtWidgets.QPushButton("Marcar todos")
        b_none = QtWidgets.QPushButton("Ninguno")
        self.b_channels = QtWidgets.QPushButton("Canales…")
        self.b_channels.setToolTip("Elegir qué canales de cada registro entran (por defecto, todos)")
        self.lbl_channels = QtWidgets.QLabel("Todos los canales")
        self.lbl_channels.setObjectName("sutil")
        for w in (b_all, b_none, self.b_channels):
            row.addWidget(w)
        row.addWidget(self.lbl_channels, 1)
        ll.addLayout(row)
        split.addWidget(left)

        # --------------------------------------------------------------- 2–4
        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        g2 = QtWidgets.QGroupBox("2 · Contenido")
        g2l = QtWidgets.QGridLayout(g2)
        self.mod_checks = {}
        for i, m in enumerate(SEL.MODULES):
            c = QtWidgets.QCheckBox(SEL.MODULE_LABELS[m])
            self.mod_checks[m] = c
            g2l.addWidget(c, i // 2, i % 2)
        n = (len(SEL.MODULES) + 1) // 2
        g2l.addWidget(QtWidgets.QLabel("Periodo:"), n, 0)
        self.period = QtWidgets.QComboBox()
        g2l.addWidget(self.period, n, 1)
        pr = QtWidgets.QHBoxLayout()
        self.p_from = QtWidgets.QDoubleSpinBox()
        self.p_to = QtWidgets.QDoubleSpinBox()
        for s in (self.p_from, self.p_to):
            s.setDecimals(3)
            s.setRange(-1e9, 1e9)
            s.setSuffix(" s")
        pr.addWidget(QtWidgets.QLabel("desde"))
        pr.addWidget(self.p_from)
        pr.addWidget(QtWidgets.QLabel("hasta"))
        pr.addWidget(self.p_to)
        self.p_custom = QtWidgets.QWidget()
        self.p_custom.setLayout(pr)
        g2l.addWidget(self.p_custom, n + 1, 0, 1, 2)
        rl.addWidget(g2)
        g3 = QtWidgets.QGroupBox("3 · Formatos")
        g3l = QtWidgets.QGridLayout(g3)
        self.fmt_checks = {}
        for i, (k, lab) in enumerate(ENG.FORMATS):
            c = QtWidgets.QCheckBox(lab)
            self.fmt_checks[k] = c
            g3l.addWidget(c, i // 2, i % 2)
        self.anon = QtWidgets.QCheckBox("Seudonimizar (códigos en lugar de registro, sujeto y proyecto; sin rutas ni "
                                        "notas libres)")
        self.anon.setToolTip("Seudonimización, no anonimización: quien tenga los originales puede reidentificar los "
                             "datos. Las mediciones no cambian.")
        g3l.addWidget(self.anon, (len(ENG.FORMATS) + 1) // 2, 0, 1, 2)
        rl.addWidget(g3)
        g4 = QtWidgets.QGroupBox("4 · Destino")
        g4l = QtWidgets.QFormLayout(g4)
        dr = QtWidgets.QHBoxLayout()
        self.folder = QtWidgets.QLineEdit()
        b_dir = QtWidgets.QPushButton("Elegir…")
        dr.addWidget(self.folder, 1)
        dr.addWidget(b_dir)
        g4l.addRow("Carpeta:", dr)
        self.base = QtWidgets.QLineEdit()
        g4l.addRow("Nombre base:", self.base)
        rl.addWidget(g4)
        rl.addStretch(1)
        split.addWidget(right)
        split.setSizes([560, 480])

        # --------------------------------------------------------------- resumen y vista previa
        self.summary = QtWidgets.QLabel()
        self.summary.setObjectName("resumen_exportacion")
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.summary)
        self.preview_box = QtWidgets.QGroupBox("Vista previa (primeras filas de la tabla principal)")
        pv = QtWidgets.QVBoxLayout(self.preview_box)
        self.preview = QtWidgets.QTableWidget()
        self.preview.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview.setMinimumHeight(120)
        pv.addWidget(self.preview)
        self.preview_box.setCheckable(True)
        self.preview_box.setChecked(False)
        self.preview.setVisible(False)
        self.preview_box.toggled.connect(self._toggle_preview)
        lay.addWidget(self.preview_box)
        bar = QtWidgets.QHBoxLayout()
        self.result_lbl = QtWidgets.QLabel()
        self.result_lbl.setWordWrap(True)
        self.result_lbl.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        bar.addWidget(self.result_lbl, 1)
        self.b_open = QtWidgets.QPushButton("Abrir la carpeta")
        self.b_open.setEnabled(False)
        self.b_export = QtWidgets.QPushButton("Exportar")
        self.b_export.setObjectName("primario")
        self.b_export.setDefault(True)
        b_close = QtWidgets.QPushButton("Cerrar")
        for b in (self.b_open, self.b_export, b_close):
            bar.addWidget(b)
        lay.addLayout(bar)

        # --------------------------------------------------------------- datos y señales
        self._fill_table()
        self._fill_periods()
        self._load_settings()
        self.mode_group.idClicked.connect(lambda *_: self._mode_changed())
        self.table.itemChanged.connect(self._item_changed)
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        self.b_channels.clicked.connect(self._pick_channels)
        self.period.currentIndexChanged.connect(lambda *_: self._period_changed())
        for c in list(self.mod_checks.values()) + list(self.fmt_checks.values()) + [self.anon]:
            c.toggled.connect(lambda *_: self.refresh_summary())
        self.p_from.valueChanged.connect(lambda *_: self.refresh_summary())
        self.p_to.valueChanged.connect(lambda *_: self.refresh_summary())
        b_dir.clicked.connect(self._choose_folder)
        self.b_export.clicked.connect(lambda: self.do_export())
        self.b_open.clicked.connect(self._open_folder)
        b_close.clicked.connect(self.close)
        if rec is None:
            self.r_actual.setEnabled(False)
        (self.r_actual if rec is not None and len(host.project.recordings) > 1 else self.r_all).setChecked(True)
        if len(host.project.recordings) <= 1 and rec is not None:
            self.r_actual.setChecked(True)
        self._mode_changed()
        self._period_changed()

    # ------------------------------------------------------------------ registros
    def _fill_table(self):
        P = self.host.project
        excl = SEL.excluded(P)
        self.table.blockSignals(True)
        self.table.setRowCount(len(P.recordings))
        for i, r in enumerate(P.recordings):
            chk = QtWidgets.QTableWidgetItem()
            chk.setData(QtCore.Qt.ItemDataRole.UserRole, r.id)
            if r.id in excl:
                chk.setFlags(QtCore.Qt.ItemFlag.ItemIsSelectable)
                chk.setCheckState(QtCore.Qt.CheckState.Unchecked)
                chk.setToolTip("Excluido de informes y exportaciones: inclúyalo desde el árbol del proyecto")
            else:
                chk.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable
                             | QtCore.Qt.ItemFlag.ItemIsSelectable)
                chk.setCheckState(QtCore.Qt.CheckState.Checked)
            self.table.setItem(i, 0, chk)
            state, warns = ENG._record_state(P, r.id)
            if r.id in excl:
                state = "excluido de informes y exportaciones"
            n_ch = len(SEL.recording_channel_keys(P, r))
            vals = (r.name, r.id, (r.experiment or {}).get("especie") or "no indicada", str(n_ch), state)
            for j, v in enumerate(vals, start=1):
                it = QtWidgets.QTableWidgetItem(v)
                if warns:
                    it.setToolTip("\n".join(warns[:6]))
                if r.id in excl:
                    it.setForeground(QtGui.QBrush(QtGui.QColor("#8a8f96")))
                self.table.setItem(i, j, it)
        self.table.blockSignals(False)

    def checked_ids(self) -> list[str]:
        out = []
        for i in range(self.table.rowCount()):
            it = self.table.item(i, 0)
            if it.checkState() == QtCore.Qt.CheckState.Checked and it.flags() & QtCore.Qt.ItemFlag.ItemIsEnabled:
                out.append(it.data(QtCore.Qt.ItemDataRole.UserRole))
        return out

    def set_checked(self, ids):
        ids = set(ids)
        self.table.blockSignals(True)
        for i in range(self.table.rowCount()):
            it = self.table.item(i, 0)
            if it.flags() & QtCore.Qt.ItemFlag.ItemIsEnabled:
                it.setCheckState(QtCore.Qt.CheckState.Checked if it.data(QtCore.Qt.ItemDataRole.UserRole) in ids
                                 else QtCore.Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.r_sel.setChecked(True)
        self._mode_changed()

    def _check_all(self, on: bool):
        self.set_checked([r.id for r in self.host.project.recordings] if on else [])

    def _item_changed(self, item):
        if item.column() == 0 and not self.r_sel.isChecked():
            self.r_sel.setChecked(True)
        self._mode_changed()

    def mode(self) -> str:
        return {0: "actual", 1: "seleccionados", 2: "todos"}.get(self.mode_group.checkedId(), "todos")

    def _mode_changed(self):
        m = self.mode()
        rec = self.host.current_recording()
        # en «actual» y «todos» la lista refleja lo que entra (sin cambiar lo que el usuario marcó a mano)
        excl = SEL.excluded(self.host.project)
        for i in range(self.table.rowCount()):
            it = self.table.item(i, 0)
            rid = it.data(QtCore.Qt.ItemDataRole.UserRole)
            inside = (m == "todos" and rid not in excl) or (m == "actual" and rec is not None and rid == rec.id) or \
                (m == "seleccionados" and it.checkState() == QtCore.Qt.CheckState.Checked)
            for j in range(1, self.table.columnCount()):
                cell = self.table.item(i, j)
                f = cell.font()
                f.setBold(bool(inside))
                cell.setFont(f)
        self._update_modules()
        self.refresh_summary()

    def _pick_channels(self):
        try:
            ids = self._resolved_ids()
        except SEL.SelectionError as e:
            QtWidgets.QMessageBox.information(self, "Canales", str(e))
            return
        dlg = ChannelPicker(self.host, ids, self.channels, self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.channels = dlg.value()
            self._update_channel_label()
            self.refresh_summary()

    def _update_channel_label(self):
        if self.channels is None:
            self.lbl_channels.setText("Todos los canales")
        else:
            n = sum(len(v) for v in self.channels.values())
            self.lbl_channels.setText(f"Canales elegidos: {n}")

    # ------------------------------------------------------------------ contenido
    def _fill_periods(self):
        self.period.blockSignals(True)
        self.period.clear()
        self.period.addItem("Registro completo", ("completo", None, ""))
        try:
            a, b = self.host.view.x_range()
            self.period.addItem(f"Intervalo visible ({a:.3f} a {b:.3f} s)", ("visible", (float(a), float(b)),
                                                                             "intervalo visible"))
        except Exception:  # noqa: BLE001 — sin vista no hay intervalo visible
            pass
        rec = self.host.current_recording()
        if rec is not None:
            for g in self.host.project.regions_for(rec.id):
                lab = g.label or g.kind
                self.period.addItem(f"Región «{lab}» ({g.t_start:.3f} a {g.t_end:.3f} s)",
                                    ("region", (g.t_start, g.t_end), f"región {lab}"))
        self.period.addItem("Personalizado…", ("custom", None, "personalizado"))
        self.period.blockSignals(False)

    def _period_changed(self):
        kind = (self.period.currentData() or ("completo",))[0]
        self.p_custom.setVisible(kind == "custom")
        self.refresh_summary()

    def period_value(self):
        kind, rng, label = self.period.currentData() or ("completo", None, "")
        if kind == "custom":
            a, b = self.p_from.value(), self.p_to.value()
            return (min(a, b), max(a, b)), label
        return rng, label

    def _update_modules(self):
        try:
            sel = self.selection(validate=True)
            with self.host.exporting(sel):
                avail = set(ENG.available_modules(self.host))
        except SEL.SelectionError:
            avail = set()
        for m, c in self.mod_checks.items():
            c.setEnabled(m in avail)
            if m not in avail:
                c.setToolTip("Sin resultados de este módulo en los registros elegidos")
            else:
                c.setToolTip("")

    def modules(self) -> tuple:
        return tuple(m for m, c in self.mod_checks.items() if c.isChecked() and c.isEnabled())

    def formats(self) -> list[str]:
        return [k for k, c in self.fmt_checks.items() if c.isChecked()]

    # ------------------------------------------------------------------ selección
    def _resolved_ids(self) -> list[str]:
        rec = self.host.current_recording()
        sel = SEL.ExportSelection(mode=self.mode(), recording_ids=tuple(self.checked_ids()))
        return SEL.resolve(self.host.project, sel, rec.id if rec is not None else None)

    def selection(self, validate: bool = False) -> SEL.ExportSelection:
        rng, label = self.period_value()
        sel = SEL.ExportSelection(mode=self.mode(), recording_ids=tuple(self.checked_ids()),
                                  channels=self.channels, modules=self.modules() or None,
                                  period=rng, period_label=label)
        if validate:
            rec = self.host.current_recording()
            sel = SEL.resolved(self.host.project, sel, rec.id if rec is not None else None)
        return sel

    def refresh_summary(self):
        try:
            sel = self.selection(validate=True)
        except SEL.SelectionError as e:
            self.summary.setText(f"<b>No se puede exportar:</b> {e}")
            self.b_export.setEnabled(False)
            return
        mods = list(self.modules())
        txt = SEL.summary_text(self.host.project, sel, mods)
        fmts = self.formats()
        if not self.base.isModified() or not self.base.text().strip():
            with self.host.exporting(sel):
                self.base.setText(self.host.export_basename("resultados"))
        names = ", ".join(ENG.FORMAT_LABELS[f] for f in fmts) or "ningún formato elegido"
        recs = ", ".join(f"{self.host.project.recording(r).name} [{r}]" for r in sel.recording_ids[:6])
        more = f" y {len(sel.recording_ids) - 6} más" if len(sel.recording_ids) > 6 else ""
        self.summary.setText(f"<b>{txt}</b><br>Registros: {recs}{more}<br>Formatos: {names}"
                             + (" · seudonimizado" if self.anon.isChecked() else ""))
        self.b_export.setEnabled(bool(fmts) and bool(mods))
        if self.preview_box.isChecked():
            self._fill_preview(sel)

    def _toggle_preview(self, on):
        self.preview.setVisible(on)
        if on:
            self.refresh_summary()

    def _fill_preview(self, sel):
        with self.host.exporting(sel):
            tables = ENG._filter_tables(self.host.measurement_tables(), set(self.modules()), sel.period)
        name = next((k for k in ("ecg", "presion", "evocados") if tables.get(k)), next(iter(tables), None))
        self.preview.clear()
        if not name:
            self.preview.setRowCount(0)
            self.preview.setColumnCount(0)
            return
        rows = tables[name][:50]
        keys = ["registro_id", "registro"] + [k for k in rows[0].keys() if k not in ("registro_id", "registro")][:14]
        self.preview.setColumnCount(len(keys))
        self.preview.setHorizontalHeaderLabels(keys)
        self.preview.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, k in enumerate(keys):
                v = r.get(k)
                if isinstance(v, dict) and "valor" in v:
                    v = "" if v["valor"] is None else f"{v['valor']:.4g}"
                self.preview.setItem(i, j, QtWidgets.QTableWidgetItem("" if v is None else str(v)))
        self.preview_box.setTitle(f"Vista previa: tabla «{name}», {len(tables[name])} filas (se muestran "
                                  f"{len(rows)})")

    # ------------------------------------------------------------------ destino y exportación
    def _choose_folder(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta de destino", self.folder.text() or
                                                       self.host._last_dir())
        if d:
            self.folder.setText(d)

    def _open_folder(self):
        if self.result and self.result.get("archivos"):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.dirname(self.result["archivos"][0])))

    def do_export(self, folder: str | None = None) -> dict | None:
        try:
            sel = self.selection(validate=False)
            rec = self.host.current_recording()
            SEL.resolve(self.host.project, sel, rec.id if rec is not None else None)
        except SEL.SelectionError as e:
            QtWidgets.QMessageBox.warning(self, "Exportar", str(e))
            return None
        folder = folder or self.folder.text().strip()
        if not folder:
            self._choose_folder()
            folder = self.folder.text().strip()
            if not folder:
                return None
        self._save_settings(folder)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            res = ENG.run_export(self.host, sel, self.formats(), folder, self.base.text().strip() or None,
                                 anonymize=self.anon.isChecked(), modules=self.modules())
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.result = res
        files = res["archivos"]
        msg = f"<b>{len(files)} archivo(s) escritos</b> en {folder}: " + ", ".join(os.path.basename(f) for f in files)
        if res["errores"]:
            msg += "<br><span style='color:#b00020'>No se escribió: " + "; ".join(res["errores"]) + "</span>"
        self.result_lbl.setText(msg)
        self.b_open.setEnabled(bool(files))
        self.host.status(f"Exportación: {res['resumen']} {len(files)} archivo(s).", 15000)
        return res

    # ------------------------------------------------------------------ preferencias
    def _settings(self):
        from .main_window import settings
        return settings()

    def _load_settings(self):
        try:
            cfg = json.loads(self._settings().value(_SETTINGS_KEY, "{}") or "{}")
        except (TypeError, ValueError):
            cfg = {}
        fmts = set(cfg.get("formatos") or DEFAULT_FORMATS)
        for k, c in self.fmt_checks.items():
            c.setChecked(k in fmts)
        mods = cfg.get("modulos")
        for m, c in self.mod_checks.items():
            c.setChecked(True if mods is None else m in mods)
        self.anon.setChecked(bool(cfg.get("seudonimizar", False)))
        self.folder.setText(cfg.get("carpeta") or self.host._last_dir())

    def _save_settings(self, folder):
        cfg = {"formatos": self.formats(), "modulos": [m for m, c in self.mod_checks.items() if c.isChecked()],
               "seudonimizar": self.anon.isChecked(), "carpeta": folder}
        s = self._settings()
        s.setValue(_SETTINGS_KEY, json.dumps(cfg))
        s.sync()


def open_export_dialog(host):
    if not host.project.recordings:
        QtWidgets.QMessageBox.information(host, "Exportar", "Importe un registro para exportar resultados.")
        return None
    dlg = ExportDialog(host)
    dlg.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, False)
    host._export_dialog = dlg
    dlg.show()
    return dlg
