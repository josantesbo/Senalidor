"""E101 (E3): diálogo «Informe integrado del estudio»: qué entra, resumen previo, vista previa y exportación."""
from __future__ import annotations

import base64
import os
import re

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.scope import included_recordings
from . import integrated_report as IR

ROLE = QtCore.Qt.ItemDataRole.UserRole


class IntegratedReportDialog(QtWidgets.QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Informe integrado del estudio")
        screen = host.screen() if host is not None else QtWidgets.QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(*self.initial_size(area.width(), area.height()))
        root = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(QtWidgets.QLabel("<b>Registros y canales</b>"))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName("Registros y canales que entran en el informe")
        left.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        for txt, fn in (("Registro actual", self.select_current), ("Todos", lambda: self.select_all(True)),
                        ("Ninguno", lambda: self.select_all(False))):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        left.addLayout(row)
        box = QtWidgets.QGroupBox("Contenido")
        form = QtWidgets.QVBoxLayout(box)
        self.c_ecg = QtWidgets.QCheckBox("ECG y HRV")
        self.c_bp = QtWidgets.QCheckBox("Presión arterial")
        self.c_full = QtWidgets.QCheckBox("Señal completa de cada registro")
        self.c_detail = QtWidgets.QCheckBox("Paneles de detalle (inicio, centro y peor tramo)")
        self.c_rep = QtWidgets.QCheckBox("Latido y pulso representativos")
        self.c_trace = QtWidgets.QCheckBox("Trazabilidad de correcciones")
        self.c_anon = QtWidgets.QCheckBox("Seudonimizar (recomendado si se comparte)")
        for c in (self.c_ecg, self.c_bp, self.c_full, self.c_detail, self.c_rep, self.c_trace):
            c.setChecked(True)
        for c in (self.c_ecg, self.c_bp, self.c_full, self.c_detail, self.c_rep, self.c_trace, self.c_anon):
            form.addWidget(c)
            c.toggled.connect(self.update_plan)
        self.c_full.toggled.connect(self.c_detail.setEnabled)
        self.c_annex = QtWidgets.QCheckBox("Anexos: figuras SVG y PNG, tablas Excel y CSV")
        self.c_annex.setChecked(True)
        self.c_annex.setToolTip("Crea una carpeta junto al informe con cada figura y una tabla por registro, canal y variable")
        form.addWidget(self.c_annex)
        self.c_period = QtWidgets.QCheckBox("Limitar figuras a un periodo (s)")
        self.c_period.setToolTip("Las figuras y el latido o pulso representativo usan ese tramo. Las tablas de resultados "
                                 "siguen siendo del registro completo, y el informe lo indica.")
        form.addWidget(self.c_period)
        period = QtWidgets.QHBoxLayout()
        recs = included_recordings(host.project)
        t_lo = min((float(r.t0) for r in recs), default=0.0)
        t_hi = max((float(r.t0) + float(r.duration) for r in recs), default=1.0)
        self.p_start, self.p_end = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for sb, v, name in ((self.p_start, t_lo, "Inicio del periodo en segundos"),
                            (self.p_end, t_hi, "Fin del periodo en segundos")):
            sb.setRange(t_lo, t_hi)
            sb.setDecimals(3)
            sb.setValue(v)
            sb.setEnabled(False)
            sb.setAccessibleName(name)
            sb.valueChanged.connect(self.update_plan)
        period.addWidget(QtWidgets.QLabel("De"))
        period.addWidget(self.p_start, 1)
        period.addWidget(QtWidgets.QLabel("a"))
        period.addWidget(self.p_end, 1)
        form.addLayout(period)
        self.c_period.toggled.connect(self.p_start.setEnabled)
        self.c_period.toggled.connect(self.p_end.setEnabled)
        self.c_period.toggled.connect(self.update_plan)
        left.addWidget(box)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(QtCore.Qt.TextFormat.RichText)
        left.addWidget(self.summary)
        bar = QtWidgets.QHBoxLayout()
        self.b_preview = QtWidgets.QPushButton("Vista previa")
        self.b_export = QtWidgets.QPushButton("Exportar…")
        self.b_export.setDefault(True)
        close = QtWidgets.QPushButton("Cerrar")
        self.b_preview.clicked.connect(lambda: self.preview())
        self.b_export.clicked.connect(lambda: self.export())
        close.clicked.connect(self.reject)
        for b in (self.b_preview, self.b_export, close):
            bar.addWidget(b)
        self.tree.setMinimumHeight(110)
        holder = QtWidgets.QWidget()
        holder.setLayout(left)
        # con escalas altas, las opciones se desplazan y los botones de acción siguen siempre a la vista
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        scroll.setMinimumWidth(340)
        scroll.setMinimumHeight(120)
        side = QtWidgets.QWidget()
        side.setMaximumWidth(430)
        side_lay = QtWidgets.QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.addWidget(scroll, 1)
        side_lay.addLayout(bar)
        root.addWidget(side)
        self.browser = QtWidgets.QTextBrowser()
        self.browser.setMinimumWidth(240)
        # la vista previa es una hoja: el informe se escribe para papel blanco, también con el tema oscuro, y conserva su
        # ancho aunque la escala deje poco espacio (se desplaza en vez de partir las palabras de las tablas)
        self.browser.setStyleSheet("QTextBrowser { background-color: #ffffff; color: #12303f; }")
        self.browser.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.FixedPixelWidth)
        self.browser.setLineWrapColumnOrWidth(860)
        self.browser.setAccessibleName("Vista previa del informe")
        self.browser.setPlaceholderText("Pulse «Vista previa» para ver el primer registro elegido tal como saldrá.")
        root.addWidget(self.browser, 1)
        self._fill()
        self.tree.itemChanged.connect(lambda *_: self.update_plan())
        self.update_plan()

    @staticmethod
    def initial_size(avail_w: int, avail_h: int) -> tuple[int, int]:
        """Tamaño inicial dentro del área disponible, con margen para el marco de la ventana."""
        return min(1080, max(avail_w - 24, 600)), min(720, max(avail_h - 48, 240))

    def _fill(self):
        P = self.host.project
        self.tree.clear()
        for rec in included_recordings(P):
            it = QtWidgets.QTreeWidgetItem([rec.name])
            it.setData(0, ROLE, rec.id)
            it.setFlags(it.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsAutoTristate)
            it.setToolTip(0, rec.id)
            self.tree.addTopLevelItem(it)
            items = [(f"{c.name} ({c.unit})", f"orig:{c.id}") for c in rec.channels]
            items += [(f"{d.name} (derivado)", f"der:{d.id}") for d in P.derived_for(rec.id)]
            for label, key in items:
                ch = QtWidgets.QTreeWidgetItem([label])
                ch.setData(0, ROLE, key)
                ch.setFlags(ch.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                ch.setCheckState(0, QtCore.Qt.CheckState.Checked)
                it.addChild(ch)
            it.setExpanded(True)

    def select_all(self, on: bool):
        state = QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, state)

    def select_current(self):
        rec = self.host.current_recording()
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            on = rec is not None and it.data(0, ROLE) == rec.id
            it.setCheckState(0, QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked)

    def options(self, only_first: bool = False) -> IR.IntegratedOptions:
        ids, channels = [], {}
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            keys = [it.child(j).data(0, ROLE) for j in range(it.childCount())
                    if it.child(j).checkState(0) == QtCore.Qt.CheckState.Checked]
            if not keys:
                continue
            ids.append(it.data(0, ROLE))
            if len(keys) < it.childCount():
                channels[it.data(0, ROLE)] = keys
            if only_first:
                break
        mods = tuple(m for m, c in (("ecg", self.c_ecg), ("presion", self.c_bp)) if c.isChecked())
        return IR.IntegratedOptions(recording_ids=ids, channels=channels or None, modules=mods,
                                    full_signal=self.c_full.isChecked(),
                                    detail_panels=self.c_full.isChecked() and self.c_detail.isChecked(),
                                    representative=self.c_rep.isChecked(), traceability=self.c_trace.isChecked(),
                                    anonymize=self.c_anon.isChecked(), annexes=self.c_annex.isChecked(),
                                    period=(self.p_start.value(), self.p_end.value()) if self.c_period.isChecked()
                                    else None)

    def _period_ok(self) -> bool:
        return not self.c_period.isChecked() or self.p_end.value() > self.p_start.value()

    def update_plan(self, *_):
        if not hasattr(self, "summary"):  # señales emitidas mientras se construye el diálogo
            return
        o = self.options()
        if not o.recording_ids or not o.modules or not self._period_ok():
            self.summary.setText("<b>Elija al menos un registro y un módulo.</b>" if self._period_ok() else
                                 "<b>El fin del periodo debe ser posterior al inicio.</b>")
            self.b_export.setEnabled(False)
            self.b_preview.setEnabled(False)
            return
        p = IR.plan(self.host.project, o)
        names = {"ecg": "ECG", "presion": "presión"}
        txt = (f"<b>Se generará:</b> {p['registros']} registro(s), {p['canales']} canal(es), módulos: "
               f"{', '.join(names[m] for m in p['modulos']) or 'ninguno'}, {p['figuras']} figura(s), "
               f"{p['observaciones']} observaciones, {p['no_evaluables']} no evaluables, {p['excluidos']} excluidas.")
        if p["sin_resultados"]:
            txt += "<br><b>Sin resultados de estos módulos:</b> " + ", ".join(p["sin_resultados"])
        if p["fuera_del_periodo"]:
            txt += "<br><b>Fuera del periodo:</b> " + ", ".join(p["fuera_del_periodo"])
        self.summary.setText(txt)
        self.b_export.setEnabled(bool(p["modulos"]))
        self.b_preview.setEnabled(bool(p["modulos"]))

    def preview(self) -> str:
        """Muestra el primer registro elegido, con las mismas funciones que el archivo final."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            doc, _, _ = IR.build(self.host.project, self.options(only_first=True))
            names = {}

            def to_resource(m):
                name = f"previa_{len(names)}.png"
                names[name] = m.group(1)
                return f'src="{name}"' + (m.group(2) or ' width="680"')  # el logotipo conserva su tamaño
            view = re.sub(r'src="data:image/png;base64,([A-Za-z0-9+/=]+)"( width="\d+")?', to_resource, doc)
            target = self.browser.document()
            target.clear()
            for name, b64 in names.items():
                img = QtGui.QImage.fromData(base64.b64decode(b64), "PNG")
                target.addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl(name), img)
            self.browser.setHtml(view)
            return view
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def export(self, path: str | None = None) -> str | None:
        o = self.options()
        if not o.recording_ids or not o.modules or not self._period_ok():
            return None
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Exportar informe integrado",
                os.path.join(self.host._last_dir(), f"{self.host.export_basename('informe_integrado')}.pdf"),
                "PDF (*.pdf);;HTML (*.html)")
            if not path:
                return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            man = IR.write(self.host.project, path, o)
        except Exception as e:  # noqa: BLE001
            from ..core.errors import friendly
            QtWidgets.QMessageBox.warning(self, "Informe integrado", friendly(e, "informe integrado"))
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.host.project.add_log("exportar_informe_integrado", archivo=os.path.basename(path),
                                  registros=list(o.recording_ids), modulos=list(o.modules), figuras=man["figuras"],
                                  seudonimizado=o.anonymize, huella_alcance=man["alcance"]["huella_alcance"],
                                  periodo=list(o.period) if o.period else None,
                                  anexos=(man.get("anexos") or {}).get("carpeta"))
        self.host.status(f"Informe integrado exportado: {path}")
        self.summary.setText(self.summary.text() + f"<br><b>Exportado:</b> {os.path.basename(path)}")
        return path


def open_integrated_report(host):
    if not included_recordings(host.project):
        QtWidgets.QMessageBox.information(host, "Informe integrado", "No hay registros para incluir en el informe.")
        return None
    dlg = IntegratedReportDialog(host)
    dlg.exec()
    return dlg
