"""Centro de exportación (N04): un solo lugar para exportar mediciones con vista previa.

Elige la tabla (ECG, evocados, regiones…), las columnas, el alcance (todas las filas, solo las incluidas en los
resúmenes o solo las seleccionadas en la tabla de resultados) y el formato (XLSX, CSV o texto tabulado). Muestra
dónde quedó el archivo y permite abrirlo con la aplicación predeterminada de Windows. La configuración se
guarda como preferencia y se reutiliza.

Las exportaciones de señales, del texto tipo LabChart y del informe siguen en sus diálogos; el centro da acceso a
ellos y explica qué produce cada uno (mediciones ≠ señales ≠ archivo nativo de LabChart).
"""
from __future__ import annotations

import json
import os

from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis.nomenclature import display_name
from ..io import text_export as T
from ..io.export import flatten_rows

# columnas de identificación: siempre se exportan
IDENT = ("registro", "animal", "especie", "perfil_especie", "senal", "derivacion", "n", "n_evento", "t_R", "t_evento_s",
         "etiqueta_evento", "condicion", "estado_revision", "excluido")
TABLE_NAMES = {"ecg": "ECG (un latido por fila)", "evocados": "Potenciales evocados (un evento por fila)",
               "regiones": "Mediciones de región"}
FORMATS = [("xlsx", "Excel XLSX (libro con resúmenes, parámetros, correcciones y procedencia)")] + \
          [(k, p["etiqueta"]) for k, p in T.PROFILES.items()]
SCOPES = (("todo", "Todas las filas"), ("incluidas", "Solo las filas incluidas en los resúmenes"),
          ("seleccion", "Solo las filas seleccionadas en la tabla de resultados"))


def measure_keys(rows: list[dict]) -> list[str]:
    """Claves de medida (no de identificación) presentes en las filas, en orden de aparición."""
    out = []
    for r in rows:
        for k in r:
            if k not in out and k not in IDENT:
                out.append(k)
    return out


def select(rows: list[dict], columns, scope: str = "todo", selected=None) -> list[dict]:
    """Filas con las columnas de identificación más las elegidas, según el alcance. No inventa valores: una
    medida ausente queda ausente."""
    cols = set(columns)
    if scope == "incluidas":
        rows = [r for r in rows if not r.get("excluido")]
    elif scope == "seleccion":
        sel = set(selected or ())
        rows = [r for i, r in enumerate(rows) if i in sel]
    return [{k: v for k, v in r.items() if k in IDENT or k in cols} for r in rows]


class ExportCenterDialog(QtWidgets.QDialog):
    def __init__(self, host, table: str | None = None):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Centro de exportación")
        self.resize(980, 680)
        self.tables = host.measurement_tables()
        self.last_files: list[str] = []
        lay = QtWidgets.QVBoxLayout(self)
        if not self.tables:
            lay.addWidget(QtWidgets.QLabel("Aún no hay mediciones. Analice el registro (Ctrl+R) o mida evocados o ECG."))
        top = QtWidgets.QFormLayout()
        self.table = QtWidgets.QComboBox()
        for k in self.tables:
            self.table.addItem(TABLE_NAMES.get(k, k.replace("_", " ")), k)
        top.addRow("Tabla:", self.table)
        self.scope = QtWidgets.QComboBox()
        for k, lab in SCOPES:
            self.scope.addItem(lab, k)
        top.addRow("Filas:", self.scope)
        self.fmt = QtWidgets.QComboBox()
        for k, lab in FORMATS:
            self.fmt.addItem(lab, k)
        top.addRow("Formato:", self.fmt)
        self.all_tables = QtWidgets.QCheckBox("XLSX: incluir también las demás tablas (completas) y las hojas de "
                                              "trazabilidad")
        self.all_tables.setChecked(True)
        top.addRow(self.all_tables)
        self.anon = QtWidgets.QCheckBox("Exportación seudonimizada (códigos en lugar de registro, sujeto y proyecto; "
                                        "sin rutas ni notas)")
        self.anon.setToolTip("Seudonimización, no anonimización: quien tenga los originales o la correspondencia de "
                             "códigos puede reidentificar los datos. Las mediciones no cambian. Especie, sexo, edad, "
                             "grupo y condición se conservan: en estudios pequeños pueden identificar a alguien.")
        top.addRow(self.anon)
        lay.addLayout(top)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QtWidgets.QLabel("<b>Columnas</b> (la identificación siempre se incluye)"))
        self.cols = QtWidgets.QListWidget()
        ll.addWidget(self.cols, 1)
        rb = QtWidgets.QHBoxLayout()
        ball, bnone = QtWidgets.QPushButton("Todas"), QtWidgets.QPushButton("Ninguna")
        ball.clicked.connect(lambda: self._check_all(True))
        bnone.clicked.connect(lambda: self._check_all(False))
        rb.addWidget(ball)
        rb.addWidget(bnone)
        ll.addLayout(rb)
        split.addWidget(left)
        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.prev_lbl = QtWidgets.QLabel()
        rl.addWidget(self.prev_lbl)
        self.preview = QtWidgets.QTableWidget()
        self.preview.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        rl.addWidget(self.preview, 1)
        split.addWidget(right)
        split.setSizes([280, 700])
        lay.addWidget(split, 1)
        note = QtWidgets.QLabel(
            "<small>Cada medida lleva su unidad, su estado (automática, pendiente de revisión, corregida, no "
            "disponible) y su nota con el método. Las medidas no disponibles quedan vacías: no se rellenan. "
            "Los números se escriben como números y el texto nunca como fórmula. Esto exporta <b>mediciones</b>; "
            "las señales y el texto para LabChart se exportan aparte (abajo). Señalidor no escribe dentro de un "
            "archivo .adicht.</small>")
        note.setWordWrap(True)
        lay.addWidget(note)
        other = QtWidgets.QHBoxLayout()
        for txt, fn, tip in (("Señales, eventos y metadatos (texto)…", host.export_text,
                              "Muestras de las señales, marcadores y parámetros, con separador y decimal a elegir"),
                             ("Texto para LabChart…", host.export_labchart_text,
                              "Canales en el formato de texto de LabChart (importable en LabChart y en Señalidor)"),
                             ("Informe integrado…", host.export_integrated_report,
                              "ECG completo, latido y pulso representativos, resultados y trazabilidad"),
                             ("Informe completo (HTML o PDF)…", host.export_report, "Informe científico con figuras"),
                             ("Paquete para publicación…", host.export_publication_package,
                              "Figuras vectoriales y PNG, tablas editables, métodos y procedencia"),
                             ("Informe breve (HTML o PDF)…", host.export_brief_report,
                              "Una o dos páginas: medias, n real, disponibilidad, figura y advertencias"),
                             ("Hoja del laboratorio (XLSX)…", host.export_lab_sheet,
                              "Evocados con el formato de la hoja del laboratorio")):
            b = QtWidgets.QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            other.addWidget(b)
        other.addStretch(1)
        lay.addLayout(other)
        self.result = QtWidgets.QLabel()
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.result)
        bar = QtWidgets.QHBoxLayout()
        self.b_save_cfg = QtWidgets.QPushButton("Guardar esta configuración")
        self.b_save_cfg.setToolTip("Recuerda columnas, filas y formato de cada tabla para la próxima vez")
        self.b_open = QtWidgets.QPushButton("Abrir el archivo")
        self.b_folder = QtWidgets.QPushButton("Abrir la carpeta")
        self.b_export = QtWidgets.QPushButton("Exportar…")
        self.b_export.setDefault(True)
        bclose = QtWidgets.QPushButton("Cerrar")
        for b in (self.b_open, self.b_folder):
            b.setEnabled(False)
        bar.addWidget(self.b_save_cfg)
        bar.addStretch(1)
        for b in (self.b_open, self.b_folder, self.b_export, bclose):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.b_save_cfg.clicked.connect(self.save_config)
        self.b_open.clicked.connect(lambda: self._open(self.last_files[0] if self.last_files else None))
        self.b_folder.clicked.connect(lambda: self._open(os.path.dirname(self.last_files[0]) if self.last_files else None))
        self.b_export.clicked.connect(lambda: self.export())
        bclose.clicked.connect(self.close)
        self.b_export.setEnabled(bool(self.tables))
        self.table.currentIndexChanged.connect(self._table_changed)
        self.scope.currentIndexChanged.connect(self.update_preview)
        self.cols.itemChanged.connect(self.update_preview)
        self.fmt.currentIndexChanged.connect(lambda: self.all_tables.setEnabled(self.fmt.currentData() == "xlsx"))
        if table is not None and self.table.findData(table) >= 0:
            self.table.setCurrentIndex(self.table.findData(table))
        self._table_changed()

    # ------------------------------------------------------------ configuración
    def _settings(self):
        from .main_window import settings
        return settings()

    def _saved(self) -> dict:
        try:
            return json.loads(self._settings().value("exportacion/centro", "{}") or "{}")
        except (TypeError, ValueError):
            return {}

    def save_config(self):
        cfg = self._saved()
        cfg[self.table.currentData()] = {"columnas": self.columns(), "filas": self.scope.currentData(),
                                         "formato": self.fmt.currentData(), "todas": self.all_tables.isChecked(),
                                         "anonimizada": self.anon.isChecked()}
        s = self._settings()
        s.setValue("exportacion/centro", json.dumps(cfg))
        s.sync()
        self.result.setText("Configuración guardada para «" + self.table.currentText() + "».")

    # ------------------------------------------------------------ columnas y vista previa
    def _table_changed(self, *_):
        name = self.table.currentData()
        rows = self.tables.get(name, [])
        saved = self._saved().get(name, {})
        chosen = set(saved.get("columnas") or [])
        self.cols.blockSignals(True)
        self.cols.clear()
        for k in measure_keys(rows):
            it = QtWidgets.QListWidgetItem(f"{display_name(k)}  [{k}]")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, k)
            it.setFlags(it.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.CheckState.Checked if (not chosen or k in chosen)
                             else QtCore.Qt.CheckState.Unchecked)
            self.cols.addItem(it)
        self.cols.blockSignals(False)
        for combo, key in ((self.scope, "filas"), (self.fmt, "formato")):
            i = combo.findData(saved.get(key))
            if i >= 0:
                combo.setCurrentIndex(i)
        self.anon.setChecked(bool(saved.get("anonimizada", False)))
        if "todas" in saved:
            self.all_tables.setChecked(bool(saved["todas"]))
        self.update_preview()

    def _check_all(self, on: bool):
        self.cols.blockSignals(True)
        for i in range(self.cols.count()):
            self.cols.item(i).setCheckState(QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked)
        self.cols.blockSignals(False)
        self.update_preview()

    def columns(self) -> list[str]:
        return [self.cols.item(i).data(QtCore.Qt.ItemDataRole.UserRole) for i in range(self.cols.count())
                if self.cols.item(i).checkState() == QtCore.Qt.CheckState.Checked]

    def _selected_source_rows(self) -> list[int]:
        """Filas seleccionadas en la tabla de resultados del registro activo, como índices de la tabla exportada."""
        name = self.table.currentData()
        tbl = {"ecg": self.host.tbl_ecg, "evocados": self.host.tbl_ev, "regiones": self.host.tbl_reg}.get(name)
        if tbl is None:
            return []
        sel = list(tbl.selected_rows())
        res = self.host.project.results.get(name) or {}
        current = res.get("filas") or []
        rows = self.tables.get(name, [])
        # la tabla exportada concatena todos los registros: se localizan las filas del resultado activo por identidad
        ids = {id(current[i]) for i in sel if 0 <= i < len(current)}
        out = [i for i, r in enumerate(rows) if id(r) in ids]
        if not out and ids:  # filas copiadas con la identificación (registro, animal…): comparar por tiempo
            tkey = "t_R" if name == "ecg" else "t_evento_s"
            times = {(current[i].get(tkey) or {}).get("valor") for i in sel if 0 <= i < len(current)}
            # R1: por id de registro (dos registros pueden llamarse igual y tener los mismos tiempos); las filas sin
            # id (tablas anteriores a U01) siguen comparándose por nombre
            rid, rec = res.get("recording_id"), res.get("registro")
            out = [i for i, r in enumerate(rows) if (r.get(tkey) or {}).get("valor") in times
                   and (r.get("registro_id") == rid if r.get("registro_id") else r.get("registro", rec) == rec)
                   and r.get("senal", res.get("senal")) == res.get("senal")]
        return out

    def selected_rows(self) -> list[dict]:
        name = self.table.currentData()
        return select(self.tables.get(name, []), self.columns(), self.scope.currentData(),
                      self._selected_source_rows() if self.scope.currentData() == "seleccion" else None)

    def update_preview(self, *_):
        rows = self.selected_rows()
        h, data = flatten_rows(rows[:50]) if rows else ([], [])
        self.preview.clear()
        self.preview.setColumnCount(len(h))
        self.preview.setRowCount(len(data))
        self.preview.setHorizontalHeaderLabels(h)
        for i, line in enumerate(data):
            for j, v in enumerate(line):
                txt = "" if v is None else (f"{v:.6g}" if isinstance(v, float) else str(v))
                self.preview.setItem(i, j, QtWidgets.QTableWidgetItem(txt))
        self.prev_lbl.setText(f"<b>Vista previa</b>: {len(rows)} fila(s) × {len(h)} columna(s)"
                              + (" (se muestran las 50 primeras)" if len(rows) > 50 else ""))
        self.b_export.setEnabled(bool(rows))

    # ------------------------------------------------------------ exportar
    def export(self, path: str | None = None) -> list[str]:
        name = self.table.currentData()
        rows = self.selected_rows()
        if not rows:
            return []
        fmt = self.fmt.currentData()
        ext = ".xlsx" if fmt == "xlsx" else T.PROFILES[fmt]["ext"]
        if path is None:
            if not self.host.confirm_export_scope("centro de exportación"):
                return []
            default = os.path.join(self.host._last_dir(), f"{self.host.project.name}_{name}{ext}")
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar", default, f"*{ext}")
            if not path:
                return []
        if not path.lower().endswith(ext):
            path += ext
        if fmt == "xlsx":
            tables = dict(self.tables) if self.all_tables.isChecked() else {}
            tables[name] = rows
            files = self.host.write_measurements(path, tables, anonymize=self.anon.isChecked()) or []
        else:
            meta = self.host._export_meta()
            meta["perfil_de_exportacion"] = T.PROFILES[fmt]["etiqueta"]
            meta["filas"] = dict(SCOPES)[self.scope.currentData()]
            if self.anon.isChecked():
                from ..io.anonymize import Anonymizer
                tabs, meta, _, _ = Anonymizer(self.host.project.name).apply({name: rows}, meta)
                rows = tabs[name]
            h, data = flatten_rows(rows)
            enc_report = {}
            try:
                T.write_rows(path, h, data, fmt, meta, digits=15, report=enc_report)
                files = [path]
                if enc_report.get("sustituidos"):
                    QtWidgets.QMessageBox.information(
                        self, "Exportar", "La codificación elegida no admite algunos símbolos. Se sustituyeron así "
                        "(también queda escrito en la cabecera del archivo):\n" + T.substitution_note(
                            enc_report["sustituidos"], literal=True) + "\n\nPara conservarlos, exporte en UTF-8.")
            except Exception as e:  # noqa: BLE001 — se informa; no queda archivo a medias (.part)
                QtWidgets.QMessageBox.critical(self, "Exportar", f"No se pudo exportar:\n{e}")
                files = []
            if files:
                self.host.project.add_log("exportar_centro", tabla=name, formato=fmt, archivos=files,
                                          columnas=self.columns(), filas=self.scope.currentData())
        self.last_files = list(files)
        for b in (self.b_open, self.b_folder):
            b.setEnabled(bool(files))
        if files:
            self.result.setText("<b>Archivo generado:</b> " + "<br>".join(files))
        return files

    def _open(self, path):
        if path:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def open_export_center(host, table: str | None = None):
    dlg = ExportCenterDialog(host, table)
    host._export_center = dlg
    dlg.show()
    dlg.raise_()
    return dlg
