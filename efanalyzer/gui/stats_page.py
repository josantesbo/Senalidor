"""1.2.0: espacio «Estadística», al estilo de GraphPad Prism.

Tabla de datos (columnas = grupos, o tabla larga con dos factores), elección de la prueba (automática o a mano),
comparaciones múltiples, informe con descriptivos, supuestos y resultados, gráfica con barras de error, puntos y
corchetes de significancia, y exportación (Excel, PNG/TIFF/SVG/PDF). Los datos se escriben, se pegan desde Excel,
se importan de CSV/Excel o se traen de los resultados del proyecto (una media por animal).

Todo se guarda en el proyecto (`results["estadistica"]`)."""
from __future__ import annotations

import csv
import html
import os

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import stats as ST
from ..analysis import stats_data as SD
from . import stats_chart as C

MODE_COLS, MODE_LONG = "columnas", "agrupada"
LONG_HEAD = ("Factor de filas", "Factor de columnas", "Valor")
PALETTES = {"prism": ("Prism (gris, naranja, azul…)", C.PALETTE),
            "grises": ("Escala de grises", ["#ffffff", "#bdbdbd", "#7a7a7a", "#3d3d3d", "#000000", "#e0e0e0",
                                            "#9e9e9e", "#5c5c5c"]),
            "vivos": ("Colores vivos", ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b", "#e377c2",
                                        "#17becf"])}


def _num(x, digits=4):
    if x is None:
        return ""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    if not np.isfinite(f):
        return ""
    if f == 0:
        return "0"
    if abs(f) >= 1e5 or abs(f) < 1e-3:
        return f"{f:.{digits - 1}e}"
    return f"{f:.{max(0, digits - 1 - int(np.floor(np.log10(abs(f)))))}f}"


class DataTable(QtWidgets.QTableWidget):
    """Tabla editable que acepta pegar desde Excel (Ctrl+V) y borrar con Supr."""
    pasted = QtCore.Signal()

    def keyPressEvent(self, e):
        if e.matches(QtGui.QKeySequence.StandardKey.Paste):
            self.paste_text(QtWidgets.QApplication.clipboard().text())
            return
        if e.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace) and self.state() != \
                QtWidgets.QAbstractItemView.State.EditingState:
            for it in self.selectedItems():
                it.setText("")
            return
        super().keyPressEvent(e)

    def paste_text(self, text: str, header_row: bool | None = None):
        """Pega texto separado por tabuladores (Excel, Prism, LibreOffice) desde la celda actual. Si se pega desde
        la fila 0 y la primera fila no es numérica, se usa como nombres de los grupos."""
        lines = [ln for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
        while lines and not lines[-1].strip():
            lines.pop()
        if not lines:
            return
        grid = [ln.split("\t") for ln in lines]
        r0 = max(0, self.currentRow())
        c0 = max(0, self.currentColumn())
        first_is_head = header_row if header_row is not None else (
            r0 == 0 and any(c.strip() for c in grid[0])
            and all(not _is_number(c) for c in grid[0] if c.strip()) and len(grid) > 1)
        self.blockSignals(True)
        if first_is_head and self.property("modo") == MODE_COLS:
            for j, name in enumerate(grid[0]):
                if c0 + j >= self.columnCount():
                    self.setColumnCount(c0 + j + 1)
                self.setHorizontalHeaderItem(c0 + j, QtWidgets.QTableWidgetItem(name.strip() or f"Grupo {c0 + j + 1}"))
            grid = grid[1:]
        elif first_is_head:
            grid = grid[1:]
        need_r = r0 + len(grid) + 1
        if need_r > self.rowCount():
            self.setRowCount(need_r)
        for i, row in enumerate(grid):
            for j, val in enumerate(row):
                if c0 + j >= self.columnCount():
                    if self.property("modo") != MODE_COLS:
                        continue
                    self.setColumnCount(c0 + j + 1)
                    self.setHorizontalHeaderItem(c0 + j, QtWidgets.QTableWidgetItem(f"Grupo {c0 + j + 1}"))
                self.setItem(r0 + i, c0 + j, QtWidgets.QTableWidgetItem(val.strip()))
        self.blockSignals(False)
        self.pasted.emit()


# legible con el tema claro y con el oscuro (sin fondos fijos)
_STYLE = ("<style>td,th{padding:3px 8px;border-bottom:1px solid #8a9096;} th{text-align:left;font-weight:bold}"
          " .sig{color:#e0453a;font-weight:bold}</style>")


def _save_error(path: str, e: OSError) -> str:
    return (f"No se pudo guardar «{os.path.basename(path)}». Si el archivo está abierto (por ejemplo en Excel o en un "
            f"visor de imágenes), ciérrelo y vuelva a intentarlo, o elija otro nombre o carpeta.\n\nDetalle: "
            f"{e.strerror or e}")


def _p(p) -> str:
    return html.escape(ST.fmt_p(p))


def _is_number(s: str) -> bool:
    try:
        float(str(s).strip().replace(",", "."))
        return True
    except ValueError:
        return False


class GatherDialog(QtWidgets.QDialog):
    """Traer una medida de los resultados del proyecto (media por animal)."""

    def __init__(self, parent, project):
        super().__init__(parent)
        self.P = project
        self.setWindowTitle("Traer datos de Señalidor")
        form = QtWidgets.QFormLayout(self)
        intro = QtWidgets.QLabel("Cada valor de la tabla será la <b>media de un animal</b> (sus latidos, eventos o "
                                 "ciclos promediados por registro y después por animal). Los latidos excluidos no "
                                 "cuentan. Los grupos salen de los datos del experimento de cada registro "
                                 "(Datos › Experimento).")
        intro.setWordWrap(True)
        form.addRow(intro)
        self.src = QtWidgets.QComboBox()
        for k, (store, label) in SD.SOURCES.items():
            if project.results.get(store):
                self.src.addItem(label, k)
        self.sig = QtWidgets.QComboBox()
        self.mea = QtWidgets.QComboBox()
        self.f1 = QtWidgets.QComboBox()
        self.f2 = QtWidgets.QComboBox()
        self.f2.addItem("(ninguno: un solo factor)", None)
        for k, lab in SD.FACTORS:
            self.f1.addItem(lab, k)
            self.f2.addItem(lab, k)
        self.level = QtWidgets.QComboBox()
        self.level.addItem("Media por animal (recomendado)", "animal")
        self.level.addItem("Media por registro", "registro")
        self.preview = QtWidgets.QLabel()
        self.preview.setWordWrap(True)
        form.addRow("Resultados de:", self.src)
        form.addRow("Señal:", self.sig)
        form.addRow("Medida:", self.mea)
        form.addRow("Grupos según:", self.f1)
        form.addRow("Segundo factor:", self.f2)
        form.addRow("Cada valor es:", self.level)
        form.addRow(self.preview)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.src.currentIndexChanged.connect(self._fill_signals)
        self.sig.currentIndexChanged.connect(self._fill_measures)
        for w in (self.mea, self.f1, self.f2, self.level):
            w.currentIndexChanged.connect(self._preview)
        self._fill_signals()

    def _fill_signals(self):
        self.sig.blockSignals(True)
        self.sig.clear()
        if self.src.currentData():
            for s in SD.signals(self.P, self.src.currentData()):
                self.sig.addItem(s, s)
        self.sig.blockSignals(False)
        self._fill_measures()

    def _fill_measures(self):
        self.mea.blockSignals(True)
        self.mea.clear()
        if self.src.currentData():
            for k, u in SD.measures(self.P, self.src.currentData(), self.sig.currentData()):
                self.mea.addItem(f"{k} ({u})" if u else k, k)
            i = self.mea.findData("QT")
            if i >= 0:
                self.mea.setCurrentIndex(i)
        self.mea.blockSignals(False)
        self._preview()

    def result(self) -> dict | None:
        if not (self.src.currentData() and self.mea.currentData()):
            return None
        return SD.gather(self.P, self.src.currentData(), self.sig.currentData(), self.mea.currentData(),
                         self.f1.currentData(), self.f2.currentData(), self.level.currentData())

    def _preview(self, *_):
        r = self.result()
        if r is None:
            self.preview.setText("<i>No hay resultados con medidas en este proyecto.</i>")
            return
        if "columnas" in r:
            txt = "; ".join(f"{k}: n = {len(v)}" for k, v in r["columnas"].items())
        else:
            cells = {}
            for a, b, _ in r["largo"]:
                cells[(a, b)] = cells.get((a, b), 0) + 1
            txt = "; ".join(f"{a} × {b}: n = {n}" for (a, b), n in sorted(cells.items()))
        warn = "<br>".join(html.escape(a) for a in r["avisos"][:4])
        self.preview.setText(f"<b>{html.escape(txt) or 'sin valores'}</b>"
                             + (f"<br><span style='color:#9a5b00'>{warn}</span>" if warn else ""))


class StatsPage(QtWidgets.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.result: ST.Result | None = None
        self.result2: dict | None = None
        self.colors: list[str] = list(C.PALETTE)
        self._loading = False
        lay = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(
            "<b style='font-size:13pt'>Estadística</b>&nbsp;&nbsp;Escriba o pegue los datos (una columna por grupo), "
            "o tráigalos de los resultados del proyecto. Elija la prueba (o deje que el programa la sugiera), pulse "
            "<b>Analizar</b> y ajuste la gráfica. La unidad experimental debe ser el animal, no el latido.")
        head.setWordWrap(True)
        lay.addWidget(head)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        lay.addWidget(split, 1)
        # ------------------------------------------------------------ izquierda: datos y opciones
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        mrow = QtWidgets.QHBoxLayout()
        self.mode = QtWidgets.QComboBox()
        self.mode.addItem("Columnas: un factor (t, ANOVA de una vía…)", MODE_COLS)
        self.mode.addItem("Agrupada: dos factores (ANOVA de dos vías)", MODE_LONG)
        self.mode.setToolTip("Columnas: cada columna es un grupo y cada celda un animal (o el mismo sujeto en cada "
                             "fila si el diseño es pareado).\nAgrupada: una fila por animal con sus dos factores "
                             "(p. ej. dieta y semanas) y el valor.")
        mrow.addWidget(QtWidgets.QLabel("Tabla:"))
        mrow.addWidget(self.mode, 1)
        ll.addLayout(mrow)
        brow = QtWidgets.QHBoxLayout()
        self.b_gather = QtWidgets.QPushButton("Traer de Señalidor…")
        self.b_gather.setToolTip("Una medida de los resultados del proyecto (ECG, evocados o presión), una media por "
                                 "animal, con los grupos de los datos del experimento")
        b_imp = QtWidgets.QPushButton("Importar…")
        b_imp.setToolTip("CSV o Excel: primera fila con los nombres de los grupos")
        b_add = QtWidgets.QPushButton("+ Grupo")
        b_del = QtWidgets.QPushButton("− Grupo")
        b_clear = QtWidgets.QPushButton("Vaciar")
        for b in (self.b_gather, b_imp, b_add, b_del, b_clear):
            brow.addWidget(b)
        ll.addLayout(brow)
        self.table = DataTable(14, 3)
        self.table.setProperty("modo", MODE_COLS)
        self.table.setHorizontalHeaderLabels(["Grupo A", "Grupo B", "Grupo C"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(96)
        self.table.setToolTip("Doble clic en el encabezado para renombrar el grupo. Ctrl+V pega desde Excel "
                              "(si la primera fila son nombres, se usan como grupos).")
        ll.addWidget(self.table, 1)
        opt = QtWidgets.QGroupBox("Análisis")
        of = QtWidgets.QFormLayout(opt)
        self.design = QtWidgets.QComboBox()
        self.design.addItem("Independientes (un animal por celda)", "independiente")
        self.design.addItem("Pareados: el mismo sujeto en cada fila", "pareado")
        self.test = QtWidgets.QComboBox()
        self.posthoc = QtWidgets.QComboBox()
        self.compare = QtWidgets.QComboBox()
        self.compare.addItem("Todas las parejas", None)
        self.control = QtWidgets.QComboBox()
        self.b_run = QtWidgets.QPushButton("Analizar")
        self.b_run.setObjectName("primario")
        self.b_run.setMinimumHeight(32)
        of.addRow("Diseño:", self.design)
        of.addRow("Prueba:", self.test)
        of.addRow("Comparaciones:", self.posthoc)
        of.addRow("Comparar:", self.compare)
        of.addRow("Control:", self.control)
        of.addRow(self.b_run)
        ll.addWidget(opt)
        split.addWidget(left)
        # ------------------------------------------------------------ derecha: resultados y gráfica
        self.tabs = QtWidgets.QTabWidget()
        self.report = QtWidgets.QTextBrowser()
        self.report.setOpenExternalLinks(False)
        rep = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(rep)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.report, 1)
        rb = QtWidgets.QHBoxLayout()
        b_xlsx = QtWidgets.QPushButton("Exportar a Excel…")
        b_copy = QtWidgets.QPushButton("Copiar informe")
        b_meth = QtWidgets.QPushButton("Copiar texto de métodos")
        for b in (b_xlsx, b_copy, b_meth):
            rb.addWidget(b)
        rb.addStretch(1)
        rl.addLayout(rb)
        self.tabs.addTab(rep, "Resultados")
        graph = QtWidgets.QWidget()
        gl = QtWidgets.QHBoxLayout(graph)
        gl.setContentsMargins(0, 0, 0, 0)
        self.chart = C.ChartWidget()
        gl.addWidget(self.chart, 1)
        side = QtWidgets.QWidget()
        side.setMaximumWidth(300)
        sf = QtWidgets.QFormLayout(side)
        self.g_kind = QtWidgets.QComboBox()
        for k, lab in C.KINDS.items():
            self.g_kind.addItem(lab, k)
        self.g_err = QtWidgets.QComboBox()
        for k, lab in C.ERRORS.items():
            self.g_err.addItem(lab, k)
        self.g_title = QtWidgets.QLineEdit()
        self.g_y = QtWidgets.QLineEdit()
        self.g_x = QtWidgets.QLineEdit()
        self.g_which = QtWidgets.QComboBox()
        self.g_which.addItem("Solo las significativas", "significativas")
        self.g_which.addItem("Todas (con «ns»)", "todas")
        self.g_which.addItem("Ninguna", "ninguna")
        self.g_style = QtWidgets.QComboBox()
        self.g_style.addItem("Prism: * ** *** ****", "gp")
        self.g_style.addItem("APA: * ** ***", "apa")
        self.g_symbol = QtWidgets.QLineEdit("*")
        self.g_symbol.setMaxLength(2)
        self.g_symbol.setToolTip("Carácter del símbolo (p. ej. † o #). Se repite según el nivel de p.")
        self.g_showp = QtWidgets.QCheckBox("Escribir el valor p")
        self.g_zero = QtWidgets.QCheckBox("Eje Y desde 0")
        self.g_zero.setChecked(True)
        self.g_note = QtWidgets.QCheckBox("Leyenda de símbolos al pie")
        self.g_note.setChecked(True)
        self.g_pal = QtWidgets.QComboBox()
        for k, (lab, _) in PALETTES.items():
            self.g_pal.addItem(lab, k)
        b_color = QtWidgets.QPushButton("Color de un grupo…")
        self.g_size = QtWidgets.QComboBox()
        for w, h, lab in ((520, 420, "Mediana (520 × 420)"), (360, 320, "Una columna (360 × 320)"),
                          (720, 480, "Ancha (720 × 480)"), (420, 520, "Alta (420 × 520)")):
            self.g_size.addItem(lab, (w, h))
        self.g_font = QtWidgets.QSpinBox()
        self.g_font.setRange(8, 24)
        self.g_font.setValue(13)
        self.g_dpi = QtWidgets.QComboBox()
        for d in (300, 600, 150):
            self.g_dpi.addItem(f"{d} ppp", d)
        sf.addRow("Tipo:", self.g_kind)
        sf.addRow("Error:", self.g_err)
        sf.addRow("Título:", self.g_title)
        sf.addRow("Eje Y:", self.g_y)
        sf.addRow("Eje X:", self.g_x)
        sf.addRow("Mostrar:", self.g_which)
        sf.addRow("Símbolos:", self.g_style)
        sf.addRow("Carácter:", self.g_symbol)
        sf.addRow(self.g_showp)
        sf.addRow(self.g_zero)
        sf.addRow(self.g_note)
        sf.addRow("Colores:", self.g_pal)
        sf.addRow(b_color)
        sf.addRow("Tamaño:", self.g_size)
        sf.addRow("Letra:", self.g_font)
        sf.addRow("Resolución:", self.g_dpi)
        b_fig = QtWidgets.QPushButton("Exportar figura…")
        b_fig.setObjectName("primario")
        b_clip = QtWidgets.QPushButton("Copiar figura")
        sf.addRow(b_fig)
        sf.addRow(b_clip)
        gl.addWidget(side)
        self.tabs.addTab(graph, "Gráfica")
        split.addWidget(self.tabs)
        split.setSizes([430, 760])
        # ------------------------------------------------------------ conexiones
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.design.currentIndexChanged.connect(self._refresh_tests)
        self.test.currentIndexChanged.connect(self._refresh_posthoc)
        self.compare.currentIndexChanged.connect(self._refresh_posthoc_enabled)
        self.table.itemChanged.connect(self._data_changed)
        self.table.pasted.connect(self._data_changed)
        self.table.horizontalHeader().sectionDoubleClicked.connect(self._rename_group)
        self.b_gather.clicked.connect(lambda: self.gather())
        b_imp.clicked.connect(lambda: self.import_file())
        b_add.clicked.connect(self._add_group)
        b_del.clicked.connect(self._del_group)
        b_clear.clicked.connect(self._clear)
        self.b_run.clicked.connect(lambda: self.analyze())
        b_xlsx.clicked.connect(lambda: self.export_excel())
        b_copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.report.toPlainText()))
        b_meth.clicked.connect(self._copy_methods)
        b_fig.clicked.connect(lambda: self.export_figure())
        b_clip.clicked.connect(self._copy_figure)
        b_color.clicked.connect(self._pick_color)
        for w in (self.g_kind, self.g_err, self.g_which, self.g_style, self.g_size, self.g_pal):
            w.currentIndexChanged.connect(self._style_changed)
        for w in (self.g_title, self.g_y, self.g_x, self.g_symbol):
            w.textChanged.connect(self._style_changed)
        for w in (self.g_showp, self.g_zero, self.g_note):
            w.toggled.connect(self._style_changed)
        self.g_font.valueChanged.connect(self._style_changed)
        self._refresh_tests()
        self._show_empty_report()

    # ================================================================ datos
    def group_names(self) -> list[str]:
        return [(self.table.horizontalHeaderItem(j).text() if self.table.horizontalHeaderItem(j) else f"Grupo {j + 1}")
                for j in range(self.table.columnCount())]

    def columns(self) -> dict[str, list]:
        out = {}
        for j, name in enumerate(self.group_names()):
            vals = []
            for i in range(self.table.rowCount()):
                it = self.table.item(i, j)
                vals.append(it.text() if it else "")
            while vals and not vals[-1].strip():
                vals.pop()
            key, n = name.strip() or f"Grupo {j + 1}", 2
            while key in out:  # nombres repetidos: se distinguen
                key = f"{name} ({n})"
                n += 1
            out[key] = vals
        return out

    def long_rows(self) -> list[tuple[str, str, float]]:
        rows = []
        for i in range(self.table.rowCount()):
            cells = [self.table.item(i, j).text().strip() if self.table.item(i, j) else "" for j in range(3)]
            v = ST.clean([cells[2]])
            if cells[0] and cells[1] and v.size:
                rows.append((cells[0], cells[1], float(v[0])))
        return rows

    def set_columns(self, cols: dict[str, list]):
        self._set_mode(MODE_COLS)
        self.table.blockSignals(True)
        n = max([len(v) for v in cols.values()] + [0])
        self.table.clear()
        self.table.setColumnCount(max(1, len(cols)))
        self.table.setRowCount(max(14, n + 2))
        self.table.setHorizontalHeaderLabels(list(cols) or ["Grupo A"])
        for j, vals in enumerate(cols.values()):
            for i, v in enumerate(vals):
                txt = v if isinstance(v, str) else ("" if v is None else f"{float(v):.10g}")
                self.table.setItem(i, j, QtWidgets.QTableWidgetItem(txt))
        self.table.blockSignals(False)
        self._data_changed()

    def set_long(self, rows):
        self._set_mode(MODE_LONG)
        self.table.blockSignals(True)
        self.table.clear()
        self.table.setColumnCount(3)
        self.table.setRowCount(max(14, len(rows) + 2))
        self.table.setHorizontalHeaderLabels(list(LONG_HEAD))
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                self.table.setItem(i, j, QtWidgets.QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v)))
        self.table.blockSignals(False)
        self._data_changed()

    def _set_mode(self, mode):
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.mode.blockSignals(False)
        self.table.setProperty("modo", mode)
        self._refresh_tests()

    def _mode_changed(self, *_):
        mode = self.mode.currentData()
        has = any(self.table.item(i, j) and self.table.item(i, j).text().strip()
                  for i in range(self.table.rowCount()) for j in range(self.table.columnCount()))
        if has and QtWidgets.QMessageBox.question(
                self, "Estadística", "Cambiar el tipo de tabla vacía los datos actuales. ¿Continuar?") != \
                QtWidgets.QMessageBox.StandardButton.Yes:
            self._set_mode(MODE_LONG if mode == MODE_COLS else MODE_COLS)
            return
        if mode == MODE_COLS:
            self.set_columns({"Grupo A": [], "Grupo B": [], "Grupo C": []})
        else:
            self.set_long([])

    def _data_changed(self, *_):
        if self.table.rowCount() and any(self.table.item(self.table.rowCount() - 1, j) and
                                         self.table.item(self.table.rowCount() - 1, j).text().strip()
                                         for j in range(self.table.columnCount())):
            self.table.setRowCount(self.table.rowCount() + 4)
        self._refresh_control()
        self._refresh_tests()
        if not self._loading:
            # 1.2.1: el análisis anterior ya no corresponde a la tabla. Antes la gráfica mezclaba los datos nuevos con
            # los grupos y los p del análisis viejo (corchetes sobre otras barras, o un error si cambiaban los nombres)
            if self.result is not None or self.result2 is not None:
                self.result = self.result2 = None
                self.report.setHtml("<p><b>Los datos cambiaron.</b> Pulse <b>Analizar</b> para actualizar el informe "
                                    "y la gráfica.</p>")
                self.chart.set_chart([], [], self.style())
            self._store(dirty=True)

    def _rename_group(self, j):
        if self.mode.currentData() != MODE_COLS:
            return
        old = self.group_names()[j]
        name, ok = QtWidgets.QInputDialog.getText(self, "Nombre del grupo", "Nombre:", text=old)
        if ok and name.strip():
            self.table.setHorizontalHeaderItem(j, QtWidgets.QTableWidgetItem(name.strip()))
            self._data_changed()

    def _add_group(self):
        if self.mode.currentData() != MODE_COLS:
            return
        j = self.table.columnCount()
        self.table.setColumnCount(j + 1)
        self.table.setHorizontalHeaderItem(j, QtWidgets.QTableWidgetItem(f"Grupo {chr(65 + j) if j < 26 else j + 1}"))
        self._data_changed()

    def _del_group(self):
        if self.mode.currentData() != MODE_COLS or self.table.columnCount() <= 1:
            return
        j = self.table.currentColumn() if self.table.currentColumn() >= 0 else self.table.columnCount() - 1
        name = self.group_names()[j]
        if QtWidgets.QMessageBox.question(self, "Estadística", f"¿Quitar el grupo «{name}» y sus datos?") == \
                QtWidgets.QMessageBox.StandardButton.Yes:
            self.table.removeColumn(j)
            self._data_changed()

    def _clear(self):
        if QtWidgets.QMessageBox.question(self, "Estadística", "¿Vaciar la tabla de datos?") == \
                QtWidgets.QMessageBox.StandardButton.Yes:
            self.set_columns({"Grupo A": [], "Grupo B": [], "Grupo C": []}) if self.mode.currentData() == MODE_COLS \
                else self.set_long([])
            self.result = self.result2 = None
            self._show_empty_report()
            self.chart.set_chart([], [], self.style())

    def gather(self, dialog: GatherDialog | None = None) -> dict | None:
        P = self.host.project
        if not any(P.results.get(s) for s, _ in SD.SOURCES.values()):
            QtWidgets.QMessageBox.information(
                self, "Estadística", "Todavía no hay resultados en el proyecto. Analice los registros (ECG, evocados "
                "o presión) y anote el grupo y el animal de cada uno en Datos › Experimento.")
            return None
        dlg = dialog or GatherDialog(self, P)
        if dialog is None and dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        r = dlg.result()
        if not r:
            return None
        if "columnas" in r:
            self.set_columns(r["columnas"])
            if r.get("filas_animales"):  # 1.2.1: diseño pareado, una fila por animal: se rotula cada fila
                self.table.setVerticalHeaderLabels(list(r["filas_animales"]))
                self.design.setCurrentIndex(self.design.findData("pareado"))
        else:
            self.set_long(r["largo"])
        unit = f" ({r['unidad']})" if r["unidad"] else ""
        self.g_y.setText(f"{r['medida']}{unit}")
        P.add_log("estadistica_traer", medida=r["medida"], n_valores=len(r["detalle"]))
        if r["avisos"]:
            self.host.status(" ".join(r["avisos"][:2]), 15000)
        return r

    def import_file(self, path: str | None = None):
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Importar datos", self.host._last_dir(),
                                                            "Excel o CSV (*.xlsx *.csv *.txt)")
            if not path:
                return None
        grid = _read_grid(path)
        if not grid:
            QtWidgets.QMessageBox.warning(self, "Estadística", "El archivo no tiene datos.")
            return None
        head = grid[0]
        if self.mode.currentData() == MODE_LONG:
            rows = [(r[0], r[1], r[2]) for r in grid[1:] if len(r) >= 3]
            self.set_long([(a, b, float(ST.clean([v])[0])) for a, b, v in rows if ST.clean([v]).size])
        else:
            cols = {(h or f"Grupo {j + 1}"): [r[j] if j < len(r) else "" for r in grid[1:]]
                    for j, h in enumerate(head)}
            self.set_columns(cols)
        self.host.project.add_log("estadistica_importar", archivo=os.path.basename(path))
        return path

    # ================================================================ pruebas
    def _k(self) -> int:
        if self.mode.currentData() != MODE_COLS:
            return 0
        return sum(1 for v in self.columns().values() if ST.clean(v).size)

    def _refresh_tests(self, *_):
        cur = self.test.currentData()
        self.test.blockSignals(True)
        self.test.clear()
        if self.mode.currentData() == MODE_LONG:
            self.test.addItem("ANOVA de dos vías ordinaria", "anova2")
            self.design.setEnabled(False)
        else:
            self.design.setEnabled(True)
            k = self._k()
            self.test.addItem("Automática (recomendada)", "auto")
            for key, (name, dis, kmin, kmax, _) in ST.TESTS.items():
                if dis != self.design.currentData():
                    continue
                if k and (k < kmin or (kmax is not None and k > kmax)):
                    continue
                self.test.addItem(name, key)
        i = self.test.findData(cur)
        self.test.setCurrentIndex(i if i >= 0 else 0)
        self.test.blockSignals(False)
        self._refresh_posthoc()

    def _refresh_posthoc(self, *_):
        cur = self.posthoc.currentData()
        self.posthoc.blockSignals(True)
        self.posthoc.clear()
        t = self.test.currentData()
        if t == "anova2":
            opts = ("sidak", "tukey", "bonferroni", "holm_sidak", "fisher")
        elif t == "auto":
            opts = ("auto",)
        else:
            opts = ST.POSTHOC_FOR.get(t, ())
        for k in opts:
            self.posthoc.addItem("La adecuada a la prueba" if k == "auto" else ST.POSTHOC[k], k)
        if not opts:
            self.posthoc.addItem("(no aplica: dos grupos)", None)
        i = self.posthoc.findData(cur)
        self.posthoc.setCurrentIndex(i if i >= 0 else 0)
        self.posthoc.blockSignals(False)
        self.compare.blockSignals(True)
        cur_c = self.compare.currentData()
        self.compare.clear()
        self.compare.addItem("Todas las parejas", None)
        if t != "anova2":
            self.compare.addItem("Cada grupo frente al control", "control")
        self.compare.setCurrentIndex(max(0, self.compare.findData(cur_c)))
        self.compare.blockSignals(False)
        self._refresh_posthoc_enabled()

    def _refresh_posthoc_enabled(self, *_):
        self.control.setEnabled(self.compare.currentData() == "control")
        self.posthoc.setEnabled(self.posthoc.count() > 1)
        self.compare.setEnabled(self._k() != 2 or self.mode.currentData() == MODE_LONG)

    def _refresh_control(self):
        cur = self.control.currentText()
        self.control.blockSignals(True)
        self.control.clear()
        if self.mode.currentData() == MODE_COLS:
            for n in self.columns():
                self.control.addItem(n)
        i = self.control.findText(cur)
        self.control.setCurrentIndex(i if i >= 0 else 0)
        self.control.blockSignals(False)

    def analyze(self, show_errors: bool = True):
        try:
            if self.mode.currentData() == MODE_LONG:
                rows = self.long_rows()
                if not rows:
                    raise ValueError("La tabla no tiene filas completas (factor de filas, factor de columnas y valor).")
                ph = self.posthoc.currentData() or "sidak"
                self.result2 = ST.anova_twoway(rows, ph)
                self.result = None
                if not self._loading:
                    self.host.project.add_log("estadistica_analizar", prueba="anova2", n_valores=len(rows))
            else:
                cols = {k: v for k, v in self.columns().items() if ST.clean(v).size}
                if len(cols) < 2:
                    raise ValueError("Hacen falta al menos 2 grupos con datos.")
                paired = self.design.currentData() == "pareado"
                test = self.test.currentData()
                why = []
                if test == "auto":
                    test, why = ST.recommend(cols, paired)
                ph = self.posthoc.currentData()
                if ph in (None, "auto") or ph not in ST.POSTHOC_FOR.get(test, ()):
                    ph = (ST.POSTHOC_FOR.get(test) or (None,))[0]
                control = self.control.currentText() if self.compare.currentData() == "control" else None
                if control and ph in ("tukey", "games_howell"):
                    # 1.2.1: con Welch se ignoraba «frente al control» (Games-Howell solo frente al control)
                    ph = "dunnett" if test in ("anova1", "anova_mr", "anova_welch") else ph
                self.result = ST.analyze_columns(cols, test, ph, control)
                self.result.extra["motivos"] = why
                self.result2 = None
                if not self._loading:
                    self.host.project.add_log("estadistica_analizar", prueba=test, posthoc=ph, n_grupos=len(cols))
        except (ValueError, ArithmeticError) as e:  # 1.2.1: también divisiones entre cero (sin variación)
            if show_errors:
                QtWidgets.QMessageBox.warning(self, "Estadística", str(e))
            return None
        self._render_report()
        self._update_chart()
        self._store(dirty=not self._loading)
        return self.result or self.result2

    # ================================================================ informe
    def _show_empty_report(self):
        self.report.setHtml(
            "<h3>Cómo usar esta página</h3><ol>"
            "<li>Escriba los valores: <b>una columna por grupo</b>, un animal por celda. O pegue desde Excel con "
            "Ctrl+V (si la primera fila son nombres, se usan como grupos), o pulse <b>Traer de Señalidor</b>.</li>"
            "<li>Indique si los datos son <b>independientes</b> (animales distintos en cada grupo) o <b>pareados</b> "
            "(el mismo animal en cada fila: antes y después, semanas...).</li>"
            "<li>Deje la prueba en <b>Automática</b> o elija una. Pulse <b>Analizar</b>.</li>"
            "<li>En <b>Gráfica</b> elija el tipo, la barra de error y qué comparaciones marcar; exporte a PNG, "
            "TIFF, SVG o PDF.</li></ol>"
            "<p><b>Tabla agrupada</b>: para dos factores (por ejemplo dieta × semanas), una fila por animal con sus "
            "dos factores y el valor.</p>"
            "<p style='color:#555'>Símbolos (estilo Prism): ns p ≥ 0.05; * p &lt; 0.05; ** p &lt; 0.01; "
            "*** p &lt; 0.001; **** p &lt; 0.0001.</p>")

    def _render_report(self):
        self.report.setHtml(self.report_html())

    def report_html(self) -> str:
        if self.result2 is not None:
            return self._report_twoway()
        r = self.result
        if r is None:
            return ""
        h = []
        h.append(_STYLE)
        h.append(f"<h3>{html.escape(r.nombre)}</h3>")
        if r.extra.get("motivos"):
            h.append("<p><b>Elegida automáticamente</b>: " + html.escape("; ".join(r.extra["motivos"])) + ".</p>")
        sig = r.significant()
        rows = [("Prueba", r.nombre)]
        if r.estadistico is not None:
            rows.append((f"Estadístico ({r.nombre_estadistico})", _num(r.estadistico)))
        if r.gl:
            rows.append(("Grados de libertad", r.gl))
        rows.append(("Valor p", ST.fmt_p(r.p)))
        rows.append(("Resumen", ST.stars(r.p) or "N/D"))
        rows.append((f"¿Diferencia significativa (α = {r.alpha:g})?",
                     "N/D" if sig is None else ("Sí" if sig else "No")))
        ex = r.extra
        if "diferencia" in ex and len(r.grupos) == 2 and r.prueba in ("t_student", "t_welch", "t_pareada"):
            rows.append((f"Diferencia de medias ({r.grupos[1]} − {r.grupos[0]})", _num(ex["diferencia"])))
            rows.append(("IC 95 % de la diferencia", f"{_num(ex['ic_inf'])} a {_num(ex['ic_sup'])}"))
        for key, lab in (("R2", "R²"), ("g_hedges", "g de Hedges"), ("dz_cohen", "dz de Cohen"),
                         ("r_biserial", "r biserial de rangos"), ("hodges_lehmann", "Hodges-Lehmann (B − A)"),
                         ("mediana_dif", "Mediana de las diferencias"), ("epsilon_gg", "ε de Greenhouse-Geisser"),
                         ("p_sin_corregir", "p sin corregir (esfericidad)"),
                         ("p_emparejamiento", "p del emparejamiento")):
            if ex.get(key) is not None:
                rows.append((lab, ST.fmt_p(ex[key]) if key.startswith("p_") else _num(ex[key])))
        h.append("<table>" + "".join(f"<tr><th>{html.escape(a)}</th><td{' class=sig' if a == 'Resumen' and sig else ''}>"
                                     f"{html.escape(str(b))}</td></tr>" for a, b in rows) + "</table>")
        if r.comparaciones and (r.posthoc or len(r.grupos) > 2):
            h.append(f"<h4>Comparaciones múltiples: {html.escape(ST.POSTHOC.get(r.posthoc, '') or '')}</h4>")
            dn = "Diferencia de rangos" if r.posthoc == "dunn" else "Diferencia de medias"
            h.append(f"<table><tr><th>Comparación</th><th>{dn}</th><th>IC 95 %</th><th>p ajustado</th>"
                     "<th>Resumen</th></tr>")
            for c in r.comparaciones:
                ci = f"{_num(c.ic_inf)} a {_num(c.ic_sup)}" if c.ic_inf is not None else ""
                s = ST.stars(c.p)
                h.append(f"<tr><td>{html.escape(c.a)} vs. {html.escape(c.b)}</td><td>{_num(c.diferencia)}</td>"
                         f"<td>{ci}</td><td>{_p(c.p)}</td><td{' class=sig' if s != 'ns' else ''}>{s}</td></tr>")
            h.append("</table>")
        h.append("<h4>Descriptivos</h4><table><tr><th>Grupo</th><th>n</th><th>Media</th><th>DE</th><th>EEM</th>"
                 "<th>IC 95 %</th><th>Mediana</th><th>Q1 a Q3</th><th>Mín. a máx.</th></tr>")
        for g in r.grupos:
            d = r.descriptivos[g]
            h.append(f"<tr><td>{html.escape(g)}</td><td>{d['n']}</td><td>{_num(d['media'])}</td><td>{_num(d['de'])}</td>"
                     f"<td>{_num(d['eem'])}</td><td>{_num(d['ic95_inf'])} a {_num(d['ic95_sup'])}</td>"
                     f"<td>{_num(d['mediana'])}</td><td>{_num(d['q1'])} a {_num(d['q3'])}</td>"
                     f"<td>{_num(d['minimo'])} a {_num(d['maximo'])}</td></tr>")
        h.append("</table>")
        h.append("<h4>Supuestos</h4><table><tr><th>Grupo</th><th>Shapiro-Wilk W</th><th>p</th><th>¿Normal?</th></tr>")
        for g, nt in r.supuestos.get("normalidad", {}).items():
            ok = "" if nt["normal"] is None else ("Sí" if nt["normal"] else "No")
            h.append(f"<tr><td>{html.escape(g)}</td><td>{_num(nt['W'])}</td><td>{_p(nt['p'])}</td>"
                     f"<td>{ok or html.escape(nt['nota'])}</td></tr>")
        h.append("</table>")
        v = r.supuestos.get("varianzas") or {}
        if v.get("brown_forsythe_p") is not None:
            h.append(f"<p>Igualdad de varianzas (Brown-Forsythe): F = {_num(v['brown_forsythe_F'])}, "
                     f"p = {_p(v['brown_forsythe_p'])}"
                     + (f". Prueba F (2 grupos): p = {_p(v['F_p'])}" if v.get("F_p") is not None else "")
                     + ".</p>")
        h.append("<p style='color:#555'><small>Con pocos animales por grupo las pruebas de normalidad y de "
                 "varianzas tienen poca potencia: no demuestran que los supuestos se cumplan.</small></p>")
        if r.avisos:
            h.append("<p style='color:#9a5b00'><b>Avisos</b><br>" + "<br>".join(html.escape(a) for a in r.avisos)
                     + "</p>")
        h.append("<h4>Texto para métodos y pie de figura</h4><p>" + html.escape(self.methods_text()) + "</p>")
        return "".join(h)

    def _report_twoway(self) -> str:
        r = self.result2
        h = [_STYLE, "<h3>ANOVA de dos vías ordinaria</h3>",
             f"<p>Factor de filas: {html.escape(', '.join(r['niveles_filas']))}. Factor de columnas: "
             f"{html.escape(', '.join(r['niveles_columnas']))}. Sumas de cuadrados de tipo III (válidas con n "
             "distintas). Mire primero la interacción: si es significativa, el efecto de un factor depende del otro "
             "y los efectos principales se interpretan con cuidado.</p>",
             "<table><tr><th>Fuente de variación</th><th>% de la variación total</th><th>SS</th><th>gl</th><th>MS</th>"
             "<th>F</th><th>p</th><th>Resumen</th></tr>"]
        for t in r["tabla"]:
            s = ST.stars(t["p"]) if t["p"] is not None else ""
            h.append(f"<tr><td>{t['fuente']}</td><td>{_num(t['pct_variacion'])}</td><td>{_num(t['SS'])}</td>"
                     f"<td>{t['gl']}</td><td>{_num(t['MS'])}</td><td>{_num(t['F'])}</td><td>{_p(t['p']) if t['p'] is not None else ''}</td>"
                     f"<td{' class=sig' if s not in ('', 'ns') else ''}>{s}</td></tr>")
        h.append("</table>")
        h.append(f"<h4>Comparaciones dentro de cada fila: {ST.POSTHOC.get(r['posthoc'], r['posthoc'])}</h4>"
                 "<table><tr><th>Fila</th><th>Comparación</th><th>Diferencia</th><th>p ajustado</th><th>Resumen</th></tr>")
        for c in r["comparaciones"]:
            s = ST.stars(c["p"])
            h.append(f"<tr><td>{html.escape(c['fila'])}</td><td>{html.escape(c['a'])} vs. {html.escape(c['b'])}</td>"
                     f"<td>{_num(c['diferencia'])}</td><td>{_p(c['p'])}</td>"
                     f"<td{' class=sig' if s != 'ns' else ''}>{s}</td></tr>")
        h.append("</table><h4>Descriptivos por celda</h4><table><tr><th>Celda</th><th>n</th><th>Media</th><th>DE</th>"
                 "<th>EEM</th></tr>")
        for k, d in r["descriptivos"].items():
            h.append(f"<tr><td>{html.escape(k)}</td><td>{d['n']}</td><td>{_num(d['media'])}</td><td>{_num(d['de'])}</td>"
                     f"<td>{_num(d['eem'])}</td></tr>")
        h.append("</table><h4>Texto para métodos y pie de figura</h4><p>" + html.escape(self.methods_text()) + "</p>")
        return "".join(h)

    def methods_text(self) -> str:
        st = self.style()
        if self.result2 is not None:
            err = {"eem": "media ± EEM", "de": "media ± DE", "ic95": "media con IC 95 %"}.get(st.error, "media")
            txt = (f"Datos expresados como {err}. Se aplicó un ANOVA de dos vías ordinario (sumas de cuadrados de tipo "
                   f"III) con comparaciones múltiples de {ST.POSTHOC.get(self.result2['posthoc'])} dentro de cada "
                   "nivel del factor de filas (α = 0.05, dos colas).")
        elif self.result is not None:
            txt = ST.methods_text(self.result, "mediana" if st.kind == "caja" else st.error)
        else:
            return ""
        if not st.show_p:
            txt += " " + ST.stars_legend(st.star_style, st.symbol or "*") + "."
        return txt

    def _copy_methods(self):
        QtWidgets.QApplication.clipboard().setText(self.methods_text())
        self.host.status("Texto de métodos copiado al portapapeles.")

    # ================================================================ gráfica
    def style(self) -> C.ChartStyle:
        w, h = self.g_size.currentData() or (520, 420)
        return C.ChartStyle(kind=self.g_kind.currentData(), error=self.g_err.currentData(), title=self.g_title.text(),
                            ylabel=self.g_y.text(), xlabel=self.g_x.text(), colors=list(self.colors),
                            y_from_zero=self.g_zero.isChecked(), star_style=self.g_style.currentData(),
                            symbol=self.g_symbol.text() or "*", show_ns=self.g_which.currentData() == "todas",
                            which=self.g_which.currentData(), show_p=self.g_showp.isChecked(), width=w, height=h,
                            font_size=float(self.g_font.value()), legend_note=self.g_note.isChecked())

    def chart_args(self):
        st = self.style()
        if self.result2 is not None:
            r = self.result2
            A, B = r["niveles_filas"], r["niveles_columnas"]
            series = [C.Series(b, np.asarray(r["celdas"][f"{a} | {b}"]), st.colors[j % len(st.colors)], i)
                      for i, a in enumerate(A) for j, b in enumerate(B)]
            comps = [(A.index(c["fila"]) * len(B) + B.index(c["a"]), A.index(c["fila"]) * len(B) + B.index(c["b"]),
                      c["p"]) for c in r["comparaciones"]]
            return series, comps, st, A, [(b, st.colors[j % len(st.colors)]) for j, b in enumerate(B)]
        if self.result is not None:
            r = self.result
            cols = self.columns()
            if r.diseno == "pareado":
                mat, _ = ST.rm_matrix(cols, r.grupos)
                data = {g: mat[:, j] for j, g in enumerate(r.grupos)}
            else:
                data = {g: ST.clean(cols.get(g, [])) for g in r.grupos}
            series = [C.Series(g, data[g], st.colors[i % len(st.colors)]) for i, g in enumerate(r.grupos)]
            comps = [(r.grupos.index(c.a), r.grupos.index(c.b), c.p) for c in r.comparaciones]
            return series, comps, st, None, None
        return [], [], st, None, None

    def _update_chart(self):
        self.chart.set_chart(*self.chart_args())

    def _style_changed(self, *_):
        key = self.g_pal.currentData()
        if self.sender() is self.g_pal and key in PALETTES:
            self.colors = list(PALETTES[key][1])
        if self.sender() is self.g_kind:
            self.g_err.setEnabled(self.g_kind.currentData() != "caja")
        self._update_chart()
        if not self._loading and (self.result or self.result2):
            self._store(dirty=True)

    def _pick_color(self):
        names = self.result.grupos if self.result else (self.result2["niveles_columnas"] if self.result2 else
                                                         list(self.columns()))
        if not names:
            return
        name, ok = QtWidgets.QInputDialog.getItem(self, "Color", "Grupo:", names, 0, False)
        if not ok:
            return
        j = names.index(name)
        while len(self.colors) <= j:
            self.colors.append(C.PALETTE[len(self.colors) % len(C.PALETTE)])
        col = QtWidgets.QColorDialog.getColor(QtGui.QColor(self.colors[j]), self, f"Color de «{name}»")
        if col.isValid():
            self.colors[j] = col.name()
            self._update_chart()
            self._store(dirty=True)

    def export_figure(self, path: str | None = None) -> str | None:
        series, comps, st, clusters, legend = self.chart_args()
        if not series:
            QtWidgets.QMessageBox.information(self, "Estadística", "Primero analice los datos.")
            return None
        if path is None:
            base = (st.title or st.ylabel or "figura").split("(")[0].strip().replace(" ", "_") or "figura"
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Exportar figura", os.path.join(self.host._last_dir(), base + ".png"),
                "PNG (*.png);;TIFF (*.tif *.tiff);;SVG (*.svg);;PDF (*.pdf)")
            if not path:
                return None
        try:
            C.export(path, series, comps, st, clusters, legend, dpi=int(self.g_dpi.currentData() or 300))
        except OSError as e:  # 1.2.1: aviso claro en lugar del error genérico
            QtWidgets.QMessageBox.warning(self, "Estadística", _save_error(path, e))
            return None
        self.host.project.add_log("estadistica_figura", archivo=os.path.basename(path))
        self.host.status(f"Figura guardada: {path}")
        return path

    def _copy_figure(self):
        series, comps, st, clusters, legend = self.chart_args()
        if not series:
            return
        scale = 2.0
        img = QtGui.QImage(int(st.width * scale), int(st.height * scale), QtGui.QImage.Format.Format_ARGB32)
        img.fill(QtGui.QColor("white"))
        p = QtGui.QPainter(img)
        p.scale(scale, scale)
        C.draw(p, st.width, st.height, series, comps, st, clusters, legend)
        p.end()
        QtWidgets.QApplication.clipboard().setImage(img)
        self.host.status("Figura copiada: péguela en Word o PowerPoint.")

    # ================================================================ Excel
    def export_excel(self, path: str | None = None) -> str | None:
        if self.result is None and self.result2 is None:
            QtWidgets.QMessageBox.information(self, "Estadística", "Primero analice los datos.")
            return None
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar estadística",
                                                            os.path.join(self.host._last_dir(), "estadistica.xlsx"),
                                                            "Excel (*.xlsx)")
            if not path:
                return None
        import openpyxl
        from openpyxl.styles import Font
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "DATOS"
        bold = Font(bold=True)
        if self.result2 is not None:
            r = self.result2
            ws.append(list(LONG_HEAD))
            for row in self.long_rows():
                ws.append(list(row))
            t = wb.create_sheet("ANOVA")
            t.append(["Fuente", "% de la variación", "SS", "gl", "MS", "F", "p", "Resumen"])
            for x in r["tabla"]:
                t.append([x["fuente"], x["pct_variacion"], x["SS"], x["gl"], x["MS"], x["F"], x["p"],
                          ST.stars(x["p"]) if x["p"] is not None else ""])
            c = wb.create_sheet("COMPARACIONES")
            c.append(["Fila", "A", "B", "Diferencia (A − B)", "p sin ajustar", "p ajustado", "Resumen"])
            for x in r["comparaciones"]:
                c.append([x["fila"], x["a"], x["b"], x["diferencia"], x["p_sin_ajustar"], x["p"], ST.stars(x["p"])])
            d = wb.create_sheet("DESCRIPTIVOS")
            d.append(["Celda", "n", "Media", "DE", "EEM", "Mediana"])
            for k, v in r["descriptivos"].items():
                d.append([k, v["n"], v["media"], v["de"], v["eem"], v["mediana"]])
        else:
            r = self.result
            cols = self.columns()
            ws.append(list(r.grupos))
            n = max(len(cols.get(g, [])) for g in r.grupos)
            for i in range(n):
                row = []
                for g in r.grupos:
                    v = cols.get(g, [])
                    c_ = ST.clean([v[i]]) if i < len(v) else np.array([])
                    row.append(float(c_[0]) if c_.size else None)
                ws.append(row)
            t = wb.create_sheet("PRUEBA")
            t.append(["Concepto", "Valor"])
            t.append(["Prueba", r.nombre])
            t.append(["Diseño", r.diseno])
            t.append([f"Estadístico ({r.nombre_estadistico})", r.estadistico])
            t.append(["Grados de libertad", r.gl])
            t.append(["p", r.p])
            t.append(["Resumen", ST.stars(r.p)])
            for k, v in r.extra.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    t.append([k, v])
            if r.extra.get("motivos"):
                t.append(["Elegida automáticamente", "; ".join(r.extra["motivos"])])
            for a in r.avisos:
                t.append(["Aviso", a])
            c = wb.create_sheet("COMPARACIONES")
            c.append(["A", "B", "Diferencia (A − B)", "IC 95 % inferior", "IC 95 % superior", "Estadístico",
                      "p sin ajustar", "p ajustado", "Resumen", "Método"])
            for x in r.comparaciones:
                c.append([x.a, x.b, x.diferencia, x.ic_inf, x.ic_sup, x.estadistico, x.p_sin_ajustar, x.p,
                          ST.stars(x.p), ST.POSTHOC.get(r.posthoc, r.nombre)])
            d = wb.create_sheet("DESCRIPTIVOS")
            keys = ["n", "media", "de", "eem", "ic95_inf", "ic95_sup", "mediana", "q1", "q3", "minimo", "maximo",
                    "cv_pct"]
            d.append(["Grupo"] + keys)
            for g in r.grupos:
                d.append([g] + [r.descriptivos[g][k] for k in keys])
            s = wb.create_sheet("SUPUESTOS")
            s.append(["Grupo", "Shapiro-Wilk W", "p", "¿Normal?", "Nota"])
            for g, nt in r.supuestos.get("normalidad", {}).items():
                s.append([g, nt["W"], nt["p"], "" if nt["normal"] is None else ("Sí" if nt["normal"] else "No"),
                          nt["nota"]])
            v = r.supuestos.get("varianzas") or {}
            if v.get("brown_forsythe_p") is not None:
                s.append([])
                s.append(["Brown-Forsythe F", v["brown_forsythe_F"], "p", v["brown_forsythe_p"]])
        m = wb.create_sheet("METODOS")
        m.append([self.methods_text()])
        m.append(["Señalidor: software de investigación; no es un dispositivo médico."])
        for w in wb.worksheets:
            for cell in w[1]:
                cell.font = bold
            w.freeze_panes = "A2"
        try:
            wb.save(path)
        except OSError as e:  # 1.2.1: archivo abierto en Excel o carpeta sin permiso
            QtWidgets.QMessageBox.warning(self, "Estadística", _save_error(path, e))
            return None
        self.host.project.add_log("estadistica_exportar", archivo=os.path.basename(path))
        self.host.status(f"Estadística exportada: {path}")
        return path

    # ================================================================ proyecto
    def _store(self, dirty: bool = False):
        P = self.host.project
        state = {"modo": self.mode.currentData(), "diseno": self.design.currentData(),
                 "prueba": self.test.currentData(), "posthoc": self.posthoc.currentData(),
                 "comparar": self.compare.currentData(), "control": self.control.currentText(),
                 "estilo": self.style().to_dict(), "colores": list(self.colors)}
        if self.mode.currentData() == MODE_COLS:
            state["columnas"] = self.columns()
        else:
            state["largo"] = [list(r) for r in self.long_rows()]
        if self.result is not None:
            state["resultado"] = self.result.to_dict()
        elif self.result2 is not None:
            state["resultado_dos_vias"] = self.result2
        old = P.results.get("estadistica")
        P.results["estadistica"] = state
        if dirty and old != state:
            P.dirty = True
            if hasattr(self.host, "_title"):
                self.host._title()

    def reload(self):
        """Muestra lo guardado en el proyecto sin marcarlo como modificado."""
        st = self.host.project.results.get("estadistica") or {}
        self._loading = True
        try:
            if st.get("modo") == MODE_LONG:
                self.set_long([tuple(r) for r in st.get("largo") or []])
            else:
                self.set_columns(st.get("columnas") or {"Grupo A": [], "Grupo B": [], "Grupo C": []})
            for combo, key in ((self.design, "diseno"), (self.test, "prueba"), (self.posthoc, "posthoc"),
                               (self.compare, "comparar")):
                i = combo.findData(st.get(key))
                if i >= 0:
                    combo.setCurrentIndex(i)
            i = self.control.findText(st.get("control") or "")
            if i >= 0:
                self.control.setCurrentIndex(i)
            sty = C.ChartStyle.from_dict(st.get("estilo"))
            self.colors = list(st.get("colores") or sty.colors or C.PALETTE)
            for combo, val in ((self.g_kind, sty.kind), (self.g_err, sty.error), (self.g_which, sty.which),
                               (self.g_style, sty.star_style), (self.g_size, (sty.width, sty.height))):
                i = combo.findData(val)
                if i >= 0:
                    combo.setCurrentIndex(i)
            self.g_title.setText(sty.title)
            self.g_y.setText(sty.ylabel)
            self.g_x.setText(sty.xlabel)
            self.g_symbol.setText(sty.symbol)
            self.g_showp.setChecked(sty.show_p)
            self.g_zero.setChecked(sty.y_from_zero)
            self.g_note.setChecked(sty.legend_note)
            self.g_font.setValue(int(sty.font_size))
            self.result = self.result2 = None
            if st.get("resultado") or st.get("resultado_dos_vias"):
                self.analyze(show_errors=False)  # se recalcula de los datos: el informe nunca queda desfasado
            else:
                self._show_empty_report()
                self._update_chart()
        finally:
            self._loading = False
        if st:
            self.host.project.results["estadistica"] = st  # recalcular al abrir no cambia el proyecto


def _read_grid(path: str) -> list[list[str]]:
    if path.lower().endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        grid = [["" if c is None else (f"{c:g}" if isinstance(c, float) else str(c)) for c in row]
                for row in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        grid = [row for row in csv.reader(text.splitlines(), dialect)]
    while grid and not any(str(c).strip() for c in grid[-1]):
        grid.pop()
    width = max((len(r) for r in grid), default=0)
    while width and all((len(r) < width or not str(r[width - 1]).strip()) for r in grid):
        width -= 1
    return [[str(c).strip() for c in r[:width]] for r in grid]
