"""S100 (S11): página «Comparación»: mediciones manuales frente a Señalidor, por registro, sujeto, especie y
parámetro, con diferencias, error porcentual, sesgo, límites de acuerdo de Bland y Altman (por sujeto, nunca por
latido) y su gráfico. La comparación latido a latido sigue en validation/concordance.py (botón al final).

Las filas se guardan en el proyecto (`results["comparacion_manual"]`) y entran en las exportaciones.
"""
from __future__ import annotations

import os

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..analysis import agreement as AG

COLS = ("Registro", "ID", "Sujeto", "Especie", "Parámetro", "Unidad", "Manual", "Señalidor", "Diferencia", "|Dif.|",
        "Error %")
KEYS = ("registro", "registro_id", "sujeto", "especie", "parametro", "unidad", "manual", "programa")


class ComparisonPage(QtWidgets.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.stats: list[dict] = []
        lay = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(
            "<b style='font-size:13pt'>Comparación: medición manual frente a Señalidor</b><br>Una fila por registro y "
            "parámetro. Escriba el valor manual (o importe un CSV); el valor de Señalidor se toma del resultado de ese "
            "mismo registro. Diferencia = Señalidor − manual. La unidad experimental es el sujeto: varios registros "
            "de un mismo animal no cuentan como animales distintos.")
        head.setWordWrap(True)
        lay.addWidget(head)
        bar = QtWidgets.QHBoxLayout()
        self.param = QtWidgets.QComboBox()
        for k, (lab, unit, _) in AG.PARAMETERS.items():
            self.param.addItem(f"{lab} ({unit})", k)
        b_add = QtWidgets.QPushButton("Añadir el registro actual")
        b_add_all = QtWidgets.QPushButton("Añadir todos los registros")
        b_fill = QtWidgets.QPushButton("Rellenar valores de Señalidor")
        b_imp = QtWidgets.QPushButton("Importar CSV…")
        b_tpl = QtWidgets.QPushButton("Plantilla CSV…")
        b_del = QtWidgets.QPushButton("Quitar filas")
        self.b_calc = QtWidgets.QPushButton("Calcular concordancia")
        self.b_calc.setObjectName("primario")
        for w in (QtWidgets.QLabel("Parámetro:"), self.param, b_add, b_add_all, b_fill):
            bar.addWidget(w)
        bar.addStretch(1)
        lay.addLayout(bar)
        bar2 = QtWidgets.QHBoxLayout()
        for w in (b_imp, b_tpl, b_del):
            bar2.addWidget(w)
        bar2.addStretch(1)
        bar2.addWidget(self.b_calc)
        lay.addLayout(bar2)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self.table = QtWidgets.QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(list(COLS))
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        split.addWidget(self.table)
        bottom = QtWidgets.QWidget()
        bl = QtWidgets.QHBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        self.res = QtWidgets.QTableWidget(0, 10)
        self.res.setHorizontalHeaderLabels(["Parámetro", "Especie", "Unidad", "Registros", "Sujetos", "Sesgo (por sujeto)",
                                            "DE", "Límite inferior", "Límite superior", "Avisos"])
        self.res.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.res.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        bl.addWidget(self.res, 3)
        import pyqtgraph as pg
        self.plot = pg.PlotWidget()
        self.plot.setLabel("bottom", "Media de los dos métodos")
        self.plot.setLabel("left", "Señalidor − manual")
        self.plot.setMinimumWidth(320)
        bl.addWidget(self.plot, 2)
        split.addWidget(bottom)
        split.setSizes([320, 260])
        lay.addWidget(split, 1)
        foot = QtWidgets.QHBoxLayout()
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        foot.addWidget(self.info, 1)
        b_exp = QtWidgets.QPushButton("Exportar comparación…")
        b_beat = QtWidgets.QPushButton("Comparación latido a latido (CSV)…")
        b_beat.setToolTip("Puntos fiduciales latido a latido de varios evaluadores (formato de P0-02): Bland y Altman "
                          "con medidas repetidas, por derivación, condición y conjunto")
        foot.addWidget(b_exp)
        foot.addWidget(b_beat)
        lay.addLayout(foot)
        b_add.clicked.connect(lambda: self.add_rows([self._current_id()], [self.param.currentData()]))
        b_add_all.clicked.connect(lambda: self.add_rows([r.id for r in self.host.project.recordings],
                                                        [self.param.currentData()]))
        b_fill.clicked.connect(self.fill_program)
        b_imp.clicked.connect(lambda: self.import_csv())
        b_tpl.clicked.connect(lambda: self.write_template())
        b_del.clicked.connect(self.remove_selected)
        self.b_calc.clicked.connect(lambda: self.compute())
        b_exp.clicked.connect(lambda: self.export())
        b_beat.clicked.connect(self.beat_level)
        self.res.currentCellChanged.connect(lambda r, *_: self._plot(r))
        self.table.itemChanged.connect(self._edited)

    # ------------------------------------------------------------------ filas
    def _current_id(self):
        rec = self.host.current_recording()
        return rec.id if rec is not None else None

    def reload(self):
        """Muestra las filas guardadas sin escribir nada en el proyecto (cambiar de espacio no modifica)."""
        data = (self.host.project.results.get("comparacion_manual") or {}).get("filas") or []
        self.stats = (self.host.project.results.get("comparacion_manual") or {}).get("resultado") or []
        self._set_rows(data, store=False)

    def rows(self) -> list[dict]:
        out = []
        for i in range(self.table.rowCount()):
            r = {}
            for j, k in enumerate(KEYS):
                it = self.table.item(i, j)
                txt = it.text().strip() if it else ""
                if k in ("manual", "programa"):
                    try:
                        r[k] = float(txt.replace(",", ".")) if txt else None
                    except ValueError:
                        r[k] = None
                else:
                    r[k] = txt
            r["recording_id"] = r.get("registro_id")
            out.append(r)
        return out

    def _set_rows(self, rows, store: bool = True):
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            dd = AG.row_differences(r)
            vals = [r.get(k) for k in KEYS] + [dd["diferencia"], dd["diferencia_abs"], dd["error_pct"]]
            for j, v in enumerate(vals):
                txt = "" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))
                it = QtWidgets.QTableWidgetItem(txt)
                if j not in (2, 6):  # solo sujeto y valor manual se escriben a mano
                    it.setFlags(it.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(i, j, it)
        self.table.blockSignals(False)
        if store:
            self._store()

    def _store(self):
        self.host.project.results["comparacion_manual"] = {"filas": self.rows(),
                                                           "resultado": self.stats}

    def _edited(self, _item):
        self._set_rows(self.rows())
        self.host.project.dirty = True

    def add_rows(self, rids, params):
        P = self.host.project
        rows = self.rows()
        have = {(r["registro_id"], r["parametro"]) for r in rows}
        for rid in rids:
            if not rid:
                continue
            rec = P.recording(rid)
            ex = rec.experiment or {}
            for par in params:
                if (rid, par) in have:
                    continue
                lab, unit, _ = AG.PARAMETERS[par]
                rows.append({"registro": rec.name, "registro_id": rid, "sujeto": ex.get("animal_id", ""),
                             "especie": ex.get("especie", ""), "parametro": par, "unidad": unit, "manual": None,
                             "programa": AG.program_value(P.results, rid, par)})
        self._set_rows(rows)
        return rows

    def fill_program(self):
        P = self.host.project
        rows = self.rows()
        for r in rows:
            try:
                P.recording(r["registro_id"])
            except KeyError:
                continue
            r["programa"] = AG.program_value(P.results, r["registro_id"], r["parametro"])
        self._set_rows(rows)

    def remove_selected(self):
        keep = sorted({ix.row() for ix in self.table.selectedIndexes()})
        rows = [r for i, r in enumerate(self.rows()) if i not in keep]
        self._set_rows(rows)

    def import_csv(self, path: str | None = None):
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "CSV de mediciones manuales", self.host._last_dir(),
                                                            "CSV (*.csv)")
            if not path:
                return None
        new = AG.read_manual_csv(path)
        rows = self.rows()
        index = {(r["registro_id"], r["parametro"]): r for r in rows}
        for n in new:
            k = (n.get("registro_id"), n.get("parametro"))
            if k in index:
                index[k]["manual"] = n.get("manual")
                if n.get("sujeto"):
                    index[k]["sujeto"] = n["sujeto"]
            else:
                if n.get("programa") is None and n.get("registro_id"):
                    n["programa"] = AG.program_value(self.host.project.results, n["registro_id"], n["parametro"])
                rows.append(n)
        self._set_rows(rows)
        self.host.project.add_log("comparacion_importar_csv", archivo=os.path.basename(path), filas=len(new))
        return rows

    def write_template(self, path: str | None = None):
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Plantilla de mediciones manuales",
                                                            os.path.join(self.host._last_dir(),
                                                                         "comparacion_manual.csv"), "CSV (*.csv)")
            if not path:
                return None
        rows = self.rows() or [{"registro": r.name, "registro_id": r.id, "sujeto": (r.experiment or {}).get(
            "animal_id", ""), "especie": (r.experiment or {}).get("especie", ""), "parametro": "QT", "unidad": "ms"}
            for r in self.host.project.recordings]
        return AG.write_template(path, rows)

    # ------------------------------------------------------------------ concordancia
    def compute(self) -> list[dict]:
        self.stats = AG.agreement(self.rows())
        self.res.setRowCount(len(self.stats))
        for i, s in enumerate(self.stats):
            vals = (s["etiqueta"], s["especie"], s["unidad"], s["n_registros"], s["n_sujetos"], s["sesgo_por_sujeto"],
                    s.get("de"), s.get("loa_inferior"), s.get("loa_superior"), s.get("avisos", ""))
            for j, v in enumerate(vals):
                self.res.setItem(i, j, QtWidgets.QTableWidgetItem(
                    "" if v is None or (isinstance(v, float) and not np.isfinite(v))
                    else (f"{v:.3g}" if isinstance(v, float) else str(v))))
        n_pairs = sum(s["n_registros"] for s in self.stats)
        self.info.setText(f"{len(self.stats)} grupo(s) parámetro × especie con {n_pairs} pares. El sesgo por sujeto "
                          "pesa a cada sujeto igual; con menos de 5 sujetos los límites son orientativos.")
        self._store()
        self.host.project.add_log("comparacion_calcular", grupos=len(self.stats), pares=n_pairs)
        if self.stats:
            self.res.selectRow(0)
            self._plot(0)
        return self.stats

    def _plot(self, i):
        import pyqtgraph as pg

        from . import theme
        self.plot.setBackground(theme.current()["plot_bg"])  # 1.2.1: antes, fondo negro con el tema claro
        self.plot.clear()
        if not (0 <= i < len(self.stats)):
            return
        s = self.stats[i]
        xs = [p["media"] for p in s["pares"]]
        ys = [p["diferencia"] for p in s["pares"]]
        self.plot.addItem(pg.ScatterPlotItem(xs, ys, size=8, brush=pg.mkBrush(29, 95, 140, 200)))
        for y, style in ((s["sesgo_por_sujeto"], QtCore.Qt.PenStyle.SolidLine),
                         (s.get("loa_inferior"), QtCore.Qt.PenStyle.DashLine),
                         (s.get("loa_superior"), QtCore.Qt.PenStyle.DashLine)):
            if y is not None and np.isfinite(y):  # 1.2.1: un NaN hacía fallar el dibujo de pyqtgraph
                self.plot.addItem(pg.InfiniteLine(y, angle=0, pen=pg.mkPen((180, 60, 40), width=1.5, style=style)))
        self.plot.setTitle(f"Bland y Altman · {s['etiqueta']} ({s['unidad']}) · {s['especie']}")

    def export(self, path: str | None = None):
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar comparación",
                                                            os.path.join(self.host._last_dir(), "comparacion.xlsx"),
                                                            "Excel (*.xlsx)")
            if not path:
                return None
        if not self.stats:
            self.compute()
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "PARES"
        ws.append(list(KEYS) + ["diferencia", "diferencia_abs", "error_pct"])
        for r in self.rows():
            dd = AG.row_differences(r)
            ws.append([r.get(k) for k in KEYS] + [dd["diferencia"], dd["diferencia_abs"], dd["error_pct"]])
        ws2 = wb.create_sheet("CONCORDANCIA")
        cols = ["parametro", "especie", "unidad", "n_registros", "n_sujetos", "sesgo_por_registro",
                "sesgo_por_sujeto", "de", "loa_inferior", "loa_superior", "media_dif_abs", "media_error_pct",
                "metodo", "avisos"]
        ws2.append(cols)
        for s in self.stats:
            ws2.append([s.get(c) for c in cols])
        ws2.append([])
        ws2.append(["Diferencia = Señalidor − manual. Unidad experimental: el sujeto (Bland y Altman 2007 con medidas "
                    "repetidas si hay varios registros por sujeto). Con menos de 5 sujetos, límites orientativos."])
        for w in (ws, ws2):
            w.freeze_panes = "A2"
        wb.save(path)
        self.host.project.add_log("comparacion_exportar", archivo=os.path.basename(path))
        return path

    def beat_level(self):
        QtWidgets.QMessageBox.information(
            self, "Comparación latido a latido",
            "La comparación de puntos fiduciales latido a latido (varios evaluadores, Bland y Altman con medidas "
            "repetidas, por derivación, condición y conjunto) usa la plantilla CSV de P0-02. Desde el código: "
            "tools/concordancia.py. Guía: PREGUNTAS_Y_GUIA_PARA_EL_DR.md, sección «Comparación».")
