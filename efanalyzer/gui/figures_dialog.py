"""E110 (1.1): generador de figuras científicas. Tacograma y Poincaré del resultado ECG activo, y comparación entre
grupos con el sujeto como unidad. Exporta PNG, SVG y los datos de la figura en CSV."""
from __future__ import annotations

import csv
import os

from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import figure_data as FD
from ..core.scope import included_recordings
from ..io.export import safe_text
from . import report_figures as F

KINDS = (("tacograma", "Tacograma RR (registro activo)"), ("poincare", "Poincaré de NN (registro activo)"),
         ("grupos", "Comparación entre grupos (un punto por sujeto)"))


class FiguresDialog(QtWidgets.QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Generador de figuras científicas")
        area = (host.screen() if host is not None else QtWidgets.QApplication.primaryScreen()).availableGeometry()
        self.resize(min(1180, area.width() - 24), min(760, area.height() - 48))
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QHBoxLayout()
        self.kind = QtWidgets.QComboBox()
        for k, lab in KINDS:
            self.kind.addItem(lab, k)
        self.var = QtWidgets.QComboBox()
        for v in FD.VARIABLES:
            self.var.addItem(v, v)
        self.title = QtWidgets.QLineEdit()
        self.title.setPlaceholderText("Título (opcional)")
        form.addWidget(QtWidgets.QLabel("Figura:"))
        form.addWidget(self.kind, 2)
        form.addWidget(QtWidgets.QLabel("Variable:"))
        form.addWidget(self.var, 1)
        form.addWidget(self.title, 2)
        lay.addLayout(form)
        self.view = QtWidgets.QLabel()
        self.view.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.view.setStyleSheet("QLabel { background: #ffffff; }")
        self.view.setMinimumSize(320, 200)
        lay.addWidget(self.view, 1)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bar = QtWidgets.QHBoxLayout()
        bar.addStretch(1)
        self.b_export = QtWidgets.QPushButton("Exportar PNG, SVG y datos…")
        close = QtWidgets.QPushButton("Cerrar")
        bar.addWidget(self.b_export)
        bar.addWidget(close)
        lay.addLayout(bar)
        self.b_export.clicked.connect(lambda: self.export())
        close.clicked.connect(self.reject)
        for w in (self.kind, self.var):
            w.currentIndexChanged.connect(self.render)
        self.title.editingFinished.connect(self.render)
        self._png, self._draw, self._rows = b"", None, []
        self.render()

    # -------------------------------------------------------------- datos y dibujo
    def _group_rows(self, variable):
        rows = []
        for rec in included_recordings(self.host.project):
            v, senal = FD.record_value(self.host.project.results, rec.id, variable)
            ex = rec.experiment or {}
            rows.append({"grupo": ex.get("grupo") or "", "sujeto": ex.get("animal_id") or "", "registro_id": rec.id,
                         "registro": rec.name, "senal": senal, "valor": v})
        return rows

    def render(self, *_):
        k, var = self.kind.currentData(), self.var.currentData()
        self.var.setEnabled(k == "grupos")
        title = self.title.text().strip()
        self._draw, self._rows = None, []
        if k in ("tacograma", "poincare"):
            res, rec = self.host.active_result("ecg"), self.host.current_recording()
            if not res or rec is None:
                return self._empty("Calcule RR, FC e intervalos del registro activo para ver esta figura.")
            if k == "tacograma":
                d = FD.tachogram(res)
                if d["n_RR"] < 2:
                    return self._empty("Hay menos de 2 intervalos RR.")
                title = title or f"Tacograma · {rec.name} · {res.get('senal')}"
                self._draw = lambda p: F.tachogram_figure(d, title, svg_path=p)
                self._rows = [["t_fin_s", "RR_ms", "NN"]] + [[f"{a:.6f}", f"{b:.3f}", int(c)] for a, b, c in
                                                             zip(d["t_s"], d["rr_ms"], d["nn"])]
                note = (f"{d['n_RR']} RR, {d['n_NN']} NN. Línea: NN consecutivos. Cruces: RR que no son NN (excluidos, "
                        "atípicos o junto a un hueco).")
            else:
                d = FD.poincare(res)
                if d["n_pares"] < 3:
                    return self._empty("Hay menos de 3 pares de NN sucesivos.")
                title = title or f"Poincaré · {rec.name} · {res.get('senal')}"
                self._draw = lambda p: F.poincare_figure(d, title, svg_path=p)
                self._rows = [["NN_i_ms", "NN_i1_ms"]] + [[f"{a:.3f}", f"{b:.3f}"] for a, b in zip(d["x"], d["y"])]
                note = (f"{d['n_pares']} pares de NN sucesivos de un registro. SD1 = {d['SD1_ms']:.2f} ms, SD2 = "
                        f"{d['SD2_ms']:.2f} ms (Brennan et al., 2001), descriptivos. Diagonal: identidad.")
        else:
            rows = self._group_rows(var)
            groups = FD.hierarchical(rows)
            if not groups:
                return self._empty(f"Ningún registro tiene «{var}».")
            unit = FD.VARIABLES[var][2]
            title = title or f"{var} por grupo"
            self._draw = lambda p: F.groups_figure(groups, title, f"{var} ({unit})", svg_path=p)
            self._rows = [["grupo", "sujeto", "registro_id", "registro", "senal", f"valor_{unit}"]] + [
                [safe_text(r["grupo"] or "sin grupo"), safe_text(r["sujeto"]), r["registro_id"], safe_text(r["registro"]),
                 safe_text(r["senal"]), "" if r["valor"] is None else f"{r['valor']:.6g}"] for r in rows]
            parts = []
            for g in groups:
                ic = f", IC 95 % {g['ic95'][0]:.4g} a {g['ic95'][1]:.4g}" if g["ic95"] else ""
                de = f" ± {g['de']:.4g}" if g["de"] is not None else ""
                parts.append(f"{g['grupo']}: n = {g['n_sujetos']} sujetos ({g['n_registros']} registros), media "
                             f"{g['media']:.4g}{de}{ic}, mediana {g['mediana']:.4g}"
                             + (f"; {g['sujetos_sin_identificar']} registro(s) sin sujeto" if g["sujetos_sin_identificar"]
                                else ""))
            note = ("Un punto por sujeto (media de sus registros); caja: rango intercuartílico; línea: mediana. "
                    "Media ± DE e IC 95 % (t de Student) entre sujetos. Sin valor p: elija la prueba según el diseño. "
                    + " · ".join(parts))
        self._png = self._draw(None)
        pm = QtGui.QPixmap()
        pm.loadFromData(self._png, "PNG")
        self.view.setPixmap(pm.scaled(self.view.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                      QtCore.Qt.TransformationMode.SmoothTransformation))
        self.note.setText(note)
        self.b_export.setEnabled(True)

    def _empty(self, msg):
        self.view.clear()
        self.note.setText(msg)
        self.b_export.setEnabled(False)

    def resizeEvent(self, e):  # noqa: N802 (API de Qt)
        super().resizeEvent(e)
        if self._png:
            pm = QtGui.QPixmap()
            pm.loadFromData(self._png, "PNG")
            self.view.setPixmap(pm.scaled(self.view.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                          QtCore.Qt.TransformationMode.SmoothTransformation))

    def export(self, base: str | None = None) -> list[str] | None:
        if self._draw is None:
            return None
        if not base:
            base, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar figura", os.path.join(
                self.host._last_dir(), f"figura_{self.kind.currentData()}.png"), "PNG (*.png)")
            if not base:
                return None
        base = os.path.splitext(base)[0]
        with open(base + ".png", "wb") as fh:
            fh.write(self._png)
        self._draw(base + ".svg")
        with open(base + "_datos.csv", "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(self._rows)
        out = [base + ".png", base + ".svg", base + "_datos.csv"]
        self.host.project.add_log("exportar_figura", tipo=self.kind.currentData(), archivos=[os.path.basename(p) for p in out])
        self.note.setText(self.note.text() + f"\nExportada: {os.path.basename(base)}.png, .svg y _datos.csv")
        return out


def open_figures(host):
    dlg = FiguresDialog(host)
    dlg.exec()
    return dlg
