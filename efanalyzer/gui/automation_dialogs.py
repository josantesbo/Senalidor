"""Diálogos del análisis automático: informe de un registro y análisis por lotes."""
from __future__ import annotations

import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import automation as AU


class AutoReportDialog(QtWidgets.QDialog):
    """Resumen del análisis automático y lista de elementos a revisar (doble clic: ir al tiempo)."""

    def __init__(self, host, rep: dict):
        super().__init__(host)
        self.host, self.rep = host, rep
        self.setWindowTitle("Análisis automático")
        self.resize(980, 640)
        lay = QtWidgets.QVBoxLayout(self)
        ov = host.review_overview(rep.get("recording_id")) if hasattr(host, "review_overview") else None
        if ov is not None:
            parts = [f"<b>Canales analizados:</b> {len(ov['senales'])}", f"<b>Eventos y latidos:</b> {ov['eventos']}",
                     f"<b>Medidos:</b> {ov['medidos']}", f"<b>Con medidas pendientes:</b> {ov['con_pendientes']}",
                     f"<b>Rechazados:</b> {ov['rechazados']}", f"<b>Revisados por el usuario:</b> {ov['revisados']}",
                     f"<b>Problemas para revisar:</b> {len(rep['revisar'])}"]
            self.overview = QtWidgets.QLabel(" · ".join(parts) + "<br><small>Recuentos reales, sin probabilidades. "
                                             "«Revisado» lo decide el usuario; una detección de buena calidad no es una "
                                             "medida validada.</small>")
            self.overview.setWordWrap(True)
            lay.addWidget(self.overview)
            acc = QtWidgets.QHBoxLayout()
            for txt, fn, tip in (
                    ("Ver todas las mediciones", lambda: (host.dock_res.show(), host.res_tabs.setCurrentIndex(0)),
                     "Tabla de resultados (ordenar, filtrar, copiar)"),
                    ("Revisar eventos dudosos", host.review_doubtful,
                     "Filtra las filas con medidas pendientes y abre la vista detallada"),
                    ("Ver el registro completo", host.view.view_all, "Ajusta la vista a todo el registro"),
                    ("Comparar condiciones", host.compare_conditions, "Estadística por condición de los eventos incluidos"),
                    ("Exportar resultados…", host.export_center, "Centro de exportación: Excel, CSV o TXT con vista previa"),
                    ("Guardar proyecto", host.save_project, "Guarda señales, análisis, correcciones y estados")):
                b = QtWidgets.QPushButton(txt)
                b.setToolTip(tip)
                b.clicked.connect(lambda _=False, fn=fn: fn())
                acc.addWidget(b)
            acc.addStretch(1)
            lay.addLayout(acc)
        tb = QtWidgets.QTextBrowser()
        tb.setHtml(AU.report_html(rep))
        lay.addWidget(tb, 3)
        lay.addWidget(QtWidgets.QLabel("<b>Bandeja de revisión</b> (doble clic para ir al momento del registro). "
                                       "Se guardan todas las incidencias; la tabla las carga por páginas."))
        self._build_tray(lay, rep["revisar"])
        row = QtWidgets.QHBoxLayout()
        self.b_trend = QtWidgets.QPushButton("Tendencia y periodos…")
        self.b_trend.setToolTip("Cada medida evento a evento o latido a latido, con los comentarios y la media de cada periodo")
        self.b_trend.clicked.connect(host.show_trend)
        row.addWidget(self.b_trend)
        has_io = any(e.get("entrada_salida") for e in rep.get("evocados", []))
        self.b_io = QtWidgets.QPushButton("Curva entrada-salida…")
        self.b_io.setEnabled(has_io)
        self.b_io.setToolTip("Media por intensidad y ajuste de Boltzmann" if has_io else
                             "Hace falta más de una intensidad de estímulo")
        self.b_io.clicked.connect(host.show_input_output)
        row.addWidget(self.b_io)
        row.addStretch(1)
        b = QtWidgets.QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        row.addWidget(b)
        lay.addLayout(row)

    # ---- M02 (A3): bandeja con todas las incidencias, filtros, prioridad y carga incremental
    def _build_tray(self, lay, items):
        from .review_tray import SORT_MODES, ReviewTrayModel
        self.tray = ReviewTrayModel(items, parent=self)
        bar = QtWidgets.QHBoxLayout()
        self.tray_text = QtWidgets.QLineEdit()
        self.tray_text.setPlaceholderText("Filtrar por texto (p. ej. T_fin, RR, calidad)")
        self.tray_text.setClearButtonEnabled(True)
        self.tray_channel = QtWidgets.QComboBox()
        self.tray_channel.addItem("Todos los canales", "")
        for ch in self.tray.channels():
            self.tray_channel.addItem(ch or "(sin canal)", ch)
        self.tray_cat = QtWidgets.QComboBox()
        self.tray_cat.addItem("Todas las categorías", "")
        counts = self.tray.counts_by_category()
        for cat in self.tray.categories():
            self.tray_cat.addItem(f"{cat} ({counts.get(cat, 0)})", cat)
        self.tray_sort = QtWidgets.QComboBox()
        names = {"prioridad": "Orden: prioridad", "tiempo": "Orden: tiempo", "canal": "Orden: canal",
                 "categoria": "Orden: categoría"}
        for m in SORT_MODES:
            self.tray_sort.addItem(names[m], m)
        self.tray_sort.setToolTip("Prioridad: especie sin confirmar, discrepancias latido-plantilla (mayor magnitud "
                                  "primero), posición de R y asociación R-T, P ambigua, RR atípico y morfología, "
                                  "eventos y, al final, calidad de señal")
        for w in (self.tray_text, self.tray_channel, self.tray_cat, self.tray_sort):
            bar.addWidget(w, 2 if w is self.tray_text else 1)
        lay.addLayout(bar)
        self.tray_view = QtWidgets.QTableView()
        self.tray_view.setModel(self.tray)
        self.tray_view.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tray_view.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.tray_view.setAlternatingRowColors(True)
        hh = self.tray_view.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for col, wpx in ((0, 70), (1, 170), (3, 110), (4, 90), (5, 100)):
            self.tray_view.setColumnWidth(col, wpx)
        self.tray_view.doubleClicked.connect(lambda ix: self._goto(ix.row(), ix.column()))
        lay.addWidget(self.tray_view, 2)
        foot = QtWidgets.QHBoxLayout()
        self.tray_count = QtWidgets.QLabel()
        foot.addWidget(self.tray_count, 1)
        self.b_more = QtWidgets.QPushButton("Cargar más")
        self.b_more.clicked.connect(self.load_more)
        self.b_all = QtWidgets.QPushButton("Cargar todas")
        self.b_all.setToolTip("Pinta todas las filas filtradas (puede tardar con decenas de miles)")
        self.b_all.clicked.connect(self.load_all)
        foot.addWidget(self.b_more)
        foot.addWidget(self.b_all)
        lay.addLayout(foot)
        self.tray_text.textChanged.connect(lambda t: (self.tray.set_filter(text=t), self._tray_status()))
        self.tray_channel.currentIndexChanged.connect(
            lambda _: (self.tray.set_filter(channel=self.tray_channel.currentData()), self._tray_status()))
        self.tray_cat.currentIndexChanged.connect(
            lambda _: (self.tray.set_filter(category=self.tray_cat.currentData()), self._tray_status()))
        self.tray_sort.currentIndexChanged.connect(
            lambda _: (self.tray.set_sort_mode(self.tray_sort.currentData()), self._tray_status()))
        self.tray.rowsInserted.connect(lambda *a: self._tray_status())
        self._tray_status()

    def _tray_status(self):
        t, f, v = self.tray.total(), self.tray.filtered_count(), self.tray.visible_count()
        txt = f"Mostrando {v} de {f}" + (f" filtradas ({t} en total)" if f != t else f" incidencias (total {t})")
        self.tray_count.setText(txt)
        more = v < f
        self.b_more.setEnabled(more)
        self.b_all.setEnabled(more)

    def load_more(self):
        self.tray.fetchMore()
        self._tray_status()

    def load_all(self):
        self.tray.fetch_all()
        self._tray_status()

    def _goto(self, r, c):
        if r >= self.tray.rowCount():
            return
        t = self.tray.item_at(r).get("t")
        if t is not None:
            self.host.view.set_x_range(t - 0.25, t + 0.25)
            self.host.view.auto_y()


class BatchDialog(QtWidgets.QDialog):
    """Elegir archivos o carpeta, carpeta de salida y perfil; ejecutar con progreso y cancelación."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Análisis automático por lotes")
        self.resize(760, 460)
        self.inputs: list[str] = []
        lay = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(
            "Importa y analiza cada archivo (TXT de LabChart, CSV o XLSX) sin tocar el proyecto abierto: funciones de "
            "canal, eventos, evocados, ECG con fiduciales desde el promedio y control de calidad. Guarda un proyecto y "
            "un libro de mediciones por archivo, y un resumen del lote con la lista de lo que hay que revisar.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("Añadir archivos…")
        b1.clicked.connect(self._add_files)
        b2 = QtWidgets.QPushButton("Añadir carpeta…")
        b2.clicked.connect(self._add_dir)
        b3 = QtWidgets.QPushButton("Vaciar")
        b3.clicked.connect(lambda: (self.inputs.clear(), self._refresh()))
        for b in (b1, b2, b3):
            row.addWidget(b)
        lay.addLayout(row)
        # cola: una fila por archivo con su estado, lo medido, lo que hay que revisar y el error si lo hubo
        self.list = QtWidgets.QListWidget()  # compatibilidad: lista de entradas (la captura y las pruebas la usan)
        self.list.setVisible(False)
        self.queue = QtWidgets.QTableWidget(0, 6)
        self.queue.setHorizontalHeaderLabels(["Archivo", "Estado", "Filas medidas", "Para revisar", "Avisos",
                                              "Error o resultado"])
        self.queue.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.queue.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.queue.horizontalHeader().setStretchLastSection(True)
        self.queue.verticalHeader().setVisible(False)
        self.queue.cellDoubleClicked.connect(self._queue_open)
        lay.addWidget(self.queue, 1)
        form = QtWidgets.QFormLayout()
        self.out = QtWidgets.QLineEdit()
        bo = QtWidgets.QPushButton("Elegir…")
        bo.clicked.connect(self._pick_out)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(self.out, 1)
        h.addWidget(bo)
        form.addRow("Carpeta de salida:", h)
        from ..analysis import profiles as PR
        self.profiles = PR.builtin_profiles() + PR.user_profiles()
        self.prof = QtWidgets.QComboBox()
        self.prof.addItem("Configuración actual de los paneles", None)
        for i, p in enumerate(self.profiles):
            self.prof.addItem(p["nombre"], i)
        form.addRow("Perfil:", self.prof)
        self.design = QtWidgets.QLineEdit()
        self.design.setPlaceholderText("opcional: CSV o XLSX con archivo, animal_id, grupo, tratamiento…")
        bd = QtWidgets.QPushButton("Elegir…")
        bd.clicked.connect(self._pick_design)
        bt = QtWidgets.QPushButton("Crear plantilla…")
        bt.setToolTip("Crea una tabla con una fila por archivo elegido para rellenar animal, grupo, tratamiento, etc.")
        bt.clicked.connect(self._design_template)
        hd = QtWidgets.QHBoxLayout()
        hd.addWidget(self.design, 1)
        hd.addWidget(bd)
        hd.addWidget(bt)
        form.addRow("Tabla de diseño:", hd)
        # M02 (A2): por defecto se exige especie confirmada en los ECG; el modo exploratorio es una elección explícita
        self.exploratory = QtWidgets.QCheckBox("Modo exploratorio: analizar también los ECG sin especie confirmada "
                                               "(quedan marcados «NO CONFIRMADA»)")
        self.exploratory.setChecked(False)
        self.exploratory.setToolTip(
            "Sin marcar (predeterminado): un archivo con algún ECG sin especie confirmada queda «bloqueado» con el "
            "motivo; no se guarda ni se exporta y el lote sigue. La especie se confirma con la tabla de diseño, los "
            "metadatos del registro o un perfil de esa especie; nunca se deduce de la forma del QRS. Marcado: se "
            "analizan como procesamiento experimental, y el modo y el estado quedan escritos en cada archivo, en el "
            "resumen y en el informe. Los archivos sin ECG no se ven afectados.")
        self.exploratory.toggled.connect(self._species_hint)
        form.addRow("Especie (ECG):", self.exploratory)
        self.species_hint = QtWidgets.QLabel()
        self.species_hint.setWordWrap(True)
        form.addRow("", self.species_hint)
        self._species_hint()
        lay.addLayout(form)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.bar)
        self.msg = QtWidgets.QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        row = QtWidgets.QHBoxLayout()
        self.open_report_b = QtWidgets.QPushButton("Abrir el informe")
        self.open_report_b.setToolTip("lote_informe.html: archivos, resumen y comparación entre grupos, periodos y curvas")
        self.open_report_b.setEnabled(False)
        self.open_report_b.clicked.connect(lambda: self._open(self.summary.get("informe_html")))
        self.open_dir_b = QtWidgets.QPushButton("Abrir la carpeta de salida")
        self.open_dir_b.setEnabled(False)
        self.open_dir_b.clicked.connect(lambda: self._open(self.summary.get("salida")))
        self.retry_b = QtWidgets.QPushButton("Reintentar los fallidos")
        self.retry_b.setToolTip("Analiza de nuevo solo los archivos con error, en una subcarpeta «reintento_N»; el resumen "
                                "del lote original no se modifica")
        self.retry_b.setEnabled(False)
        self.retry_b.clicked.connect(self.retry_failed)
        row.addWidget(self.open_report_b)
        row.addWidget(self.open_dir_b)
        row.addWidget(self.retry_b)
        row.addStretch(1)
        self.run_b = QtWidgets.QPushButton("Analizar")
        self.run_b.setObjectName("primario")
        self.run_b.clicked.connect(self.run)
        self.cancel_b = QtWidgets.QPushButton("Cancelar el lote")
        self.cancel_b.setEnabled(False)
        self.cancel_b.clicked.connect(lambda: setattr(self, "_cancel", True))
        close = QtWidgets.QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        for b in (self.run_b, self.cancel_b, close):
            row.addWidget(b)
        lay.addLayout(row)
        self._cancel = False
        self.summary = None

    def _refresh(self):
        self.list.clear()
        files = AU.batch_inputs(self.inputs)
        for f in files:
            self.list.addItem(f)
        self._fill_queue(files)

    def _fill_queue(self, files, profile_name: str = ""):
        self.queue.setRowCount(len(files))
        self._queue_files = list(files)
        for i, f in enumerate(files):
            for j, v in enumerate((os.path.basename(f), "pendiente", "", "", "", "")):
                it = QtWidgets.QTableWidgetItem(v)
                if j == 0:
                    it.setToolTip(f)
                self.queue.setItem(i, j, it)
        self.queue.resizeColumnToContents(0)

    def _set_row(self, k: int, item: dict):
        from . import theme
        if not 0 <= k < self.queue.rowCount():
            return
        ok = item.get("ok")
        av = item.get("avisos") or []
        vals = ("listo" if ok else "error", str(item.get("filas_medidas", "")) if ok else "",
                str(item.get("revisar", "")) if ok else "", str(len(av)) if av else "",
                (item.get("mediciones") or item.get("proyecto") or "") if ok else item.get("error", ""))
        for j, v in enumerate(vals, start=1):
            it = QtWidgets.QTableWidgetItem(os.path.basename(v) if (j == 5 and ok and v) else v)
            it.setToolTip(v if j == 5 else ("\n".join(av) if j == 4 else ""))
            if j == 1:
                it.setForeground(QtGui.QColor(theme.current()["warning"]) if not ok else QtGui.QColor("#2e7d32"))
            self.queue.setItem(k, j, it)
        self.queue.scrollToItem(self.queue.item(k, 0))

    def _queue_open(self, r, c):
        it = self.queue.item(r, 5)
        tip = it.toolTip() if it else ""
        if tip and os.path.exists(tip):
            self._open(tip)

    def failed_files(self) -> list[str]:
        s = self.summary or {}
        return [a["archivo"] for a in s.get("archivos", []) if not a.get("ok")]

    def retry_failed(self):
        """Vuelve a analizar solo los archivos que fallaron, en una subcarpeta (el resumen del lote no se pisa)."""
        failed = self.failed_files()
        if not failed:
            self.msg.setText("No hay archivos con error.")
            return None
        base = self.out.text().strip()
        n = 1
        while os.path.exists(os.path.join(base, f"reintento_{n}")):
            n += 1
        self._retry_dir = os.path.join(base, f"reintento_{n}")
        return self.run(files=failed, out_dir=self._retry_dir)

    def _add_files(self):
        fs, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Archivos", self.host._last_dir(),
                                                       "Registros (*.txt *.csv *.xlsx *.xlsm)")
        self.inputs += fs
        self._refresh()

    def _add_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta con registros", self.host._last_dir())
        if d:
            self.inputs.append(d)
            if not self.out.text():
                self.out.setText(os.path.join(d, "senalidor_lote"))
            self._refresh()

    def species_mode(self) -> str:
        """«exigir» (predeterminado) o «advertir» (modo exploratorio explícito)."""
        return "advertir" if self.exploratory.isChecked() else "exigir"

    def _species_hint(self, *_):
        if self.exploratory.isChecked():
            self.species_hint.setText("<span style='color:#b45309'>⚠ Modo exploratorio: los ECG sin especie confirmada "
                                      "se analizarán con un preajuste propuesto por la forma de la señal. Queda escrito "
                                      "en cada archivo, el resumen y el informe.</span>")
        else:
            self.species_hint.setText("<small>Los ECG sin especie confirmada (tabla de diseño, metadatos o perfil) "
                                      "quedarán bloqueados con el motivo. Los demás archivos se analizan igual.</small>")

    def _pick_design(self):
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Tabla de diseño", self.host._last_dir(),
                                                     "Tabla (*.csv *.xlsx)")
        if f:
            self.design.setText(f)

    def _design_template(self, path: str | None = None):
        if not AU.batch_inputs(self.inputs):
            self.msg.setText("Añada primero los archivos del lote.")
            return None
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Plantilla de la tabla de diseño",
                                                            os.path.join(self.host._last_dir(), "diseno_lote.csv"),
                                                            "CSV (*.csv)")
        if path:
            AU.write_design_template(self.inputs, path)
            self.design.setText(path)
            self.msg.setText(f"Plantilla creada: {path}. Rellénela (por ejemplo en Excel) y vuelva a pulsar «Analizar».")
        return path

    def _pick_out(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta de salida", self.host._last_dir())
        if d:
            self.out.setText(d)

    def run(self, files=None, out_dir=None):
        files = AU.batch_inputs(self.inputs) if files is None else list(files)
        if not files:
            self.msg.setText("Añada al menos un archivo.")
            return None
        if not self.out.text().strip():
            self.msg.setText("Elija la carpeta de salida.")
            return None
        out_dir = out_dir or self.out.text().strip()
        self._fill_queue(files)
        i = self.prof.currentData()
        profile = self.profiles[i] if i is not None else None
        self._cancel = False
        self.bar.setVisible(True)
        self.bar.setRange(0, len(files))
        self.run_b.setEnabled(False)
        self.cancel_b.setEnabled(True)

        def prog(k, n, name):
            self.bar.setValue(k)
            self.msg.setText(f"Analizando {k + 1} de {n}: {name}" if name else "Escribiendo el resumen del lote…")
            if name and k < self.queue.rowCount():
                self.queue.setItem(k, 1, QtWidgets.QTableWidgetItem("analizando…"))
                self.queue.scrollToItem(self.queue.item(k, 0))
            QtWidgets.QApplication.processEvents()

        def done(k, item):
            self._set_row(k, item)
            QtWidgets.QApplication.processEvents()
        try:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            self.summary = AU.run_batch(files, out_dir, profile, prog, lambda: self._cancel,
                                        design=self.design.text().strip() or None, on_item=done,
                                        species_mode=self.species_mode())
        except ValueError as e:  # tabla de diseño inválida
            self.msg.setText(f"No se pudo leer la tabla de diseño: {e}")
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.run_b.setEnabled(True)
            self.cancel_b.setEnabled(False)
        s = self.summary
        for k in range(len(s["archivos"]), self.queue.rowCount()):
            self.queue.setItem(k, 1, QtWidgets.QTableWidgetItem("no analizado (lote cancelado)"))
        ok = sum(a["ok"] for a in s["archivos"])
        self.retry_b.setEnabled(bool(self.failed_files()))
        self.msg.setText(f"{ok} de {len(s['archivos'])} archivos analizados"
                         + (" (lote cancelado)" if s.get("cancelado") else "")
                         + f". Resumen: {s.get('resumen_xlsx')}. Elementos para revisar: {len(s['revisar'])}.")
        self.host.project.add_log("analisis_por_lotes", salida=s["salida"], archivos=len(s["archivos"]), correctos=ok,
                                  perfil=s.get("perfil"))
        self.open_report_b.setEnabled(bool(s.get("informe_html")))
        self.open_dir_b.setEnabled(True)
        return s

    @staticmethod
    def _open(path):
        if path and os.path.exists(path):
            from PySide6 import QtGui
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
