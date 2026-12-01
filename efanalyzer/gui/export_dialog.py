"""Diálogo de exportación de texto con perfiles (io/text_export.py)."""
from __future__ import annotations

import os

from PySide6 import QtCore, QtWidgets

from ..io import text_export as T

CONTENTS = (("mediciones", "Mediciones (una fila por evento o latido; valor, estado y nota de cada medida)"),
            ("senales", "Señales visibles (tiempo + canales originales o derivados)"),
            ("eventos", "Eventos y marcadores con sus tiempos"),
            ("metadatos", "Metadatos, parámetros y procedencia"))


class TextExportDialog(QtWidgets.QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Exportar texto (CSV o tabulado)")
        lay = QtWidgets.QVBoxLayout(self)
        g = QtWidgets.QGroupBox("Qué exportar (un archivo por elemento)")
        gl = QtWidgets.QVBoxLayout(g)
        self.checks = {}
        for k, lab in CONTENTS:
            c = QtWidgets.QCheckBox(lab)
            c.setChecked(k in ("mediciones", "eventos"))
            gl.addWidget(c)
            self.checks[k] = c
        lay.addWidget(g)
        form = QtWidgets.QFormLayout()
        self.profile = QtWidgets.QComboBox()
        for k, p in T.PROFILES.items():
            self.profile.addItem(p["etiqueta"], k)
        form.addRow("Formato:", self.profile)
        self.range = QtWidgets.QComboBox()
        self.range.addItem("Registro completo", "completo")
        self.range.addItem("Solo el intervalo visible", "visible")
        form.addRow("Señales:", self.range)
        self.digits = QtWidgets.QSpinBox()
        self.digits.setRange(4, 17)
        self.digits.setValue(10)
        self.digits.setToolTip("Cifras significativas de las muestras (las mediciones se escriben con 15)")
        form.addRow("Cifras de las señales:", self.digits)
        lay.addLayout(form)
        note = QtWidgets.QLabel("<small>Los archivos se escriben primero como «.part» y solo toman su nombre al "
                                "terminar y comprobar el número de filas; si cancela, no queda un archivo a medias. "
                                "Para abrir en LabChart use «Exportar canales visibles como texto tipo LabChart».</small>")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Exportar…")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def options(self) -> dict:
        return {"contenido": [k for k, c in self.checks.items() if c.isChecked()],
                "perfil": self.profile.currentData(), "intervalo": self.range.currentData(),
                "cifras": self.digits.value()}


def run_text_export(host, base: str, opts: dict) -> list[str]:
    """Escribe los archivos pedidos con base «ruta/nombre» (sin extensión). Devuelve las rutas escritas."""
    from ..io.export import flatten_rows
    prof = T.PROFILES[opts["perfil"]]
    ext = prof["ext"]
    meta = host._export_meta()
    meta["perfil_de_exportacion"] = prof["etiqueta"]
    out = []
    rec = host.current_recording()
    if "mediciones" in opts["contenido"]:
        # S100 (S1): antes se leía project.results entero: entraban registros excluidos y resultados huérfanos, y
        # las filas no llevaban el identificador del registro. Ahora, la misma vista filtrada que las demás salidas.
        res = host.export_view().results
        tables = {}
        for kind, per in (("evocados", res.get("evocados_por_senal") or {}), ("ecg", res.get("ecg_por_registro") or {})):
            rows = [{"registro": r.get("registro", ""), "registro_id": r.get("recording_id", ""),
                     "senal": r.get("senal", ""), **row}
                    for r in per.values() for row in r["filas"]]
            if rows:
                tables[kind] = rows
        if res.get("regiones"):
            tables["regiones"] = res["regiones"]["filas"]
        for name, rows in tables.items():
            h, data = flatten_rows(rows)
            p = f"{base}_{name}{ext}"
            T.write_rows(p, h, data, prof, meta, digits=15)
            out.append(p)
    if "eventos" in opts["contenido"] and rec is not None:
        names = host.channel_names()
        rows = [[m.kind, m.time, m.origin, names.get(m.channel_id, "todos"), m.group, m.label, m.id]
                for m in sorted(host.markers_for_rec(), key=lambda m: m.time)]
        p = f"{base}_eventos{ext}"
        T.write_rows(p, ["tipo", "tiempo (s)", "origen", "canal", "grupo", "etiqueta", "id"], rows, prof, meta,
                     digits=15)
        out.append(p)
    if "metadatos" in opts["contenido"]:
        ex = host.export_extras()
        rows = ([["proyecto", k, v] for k, v in meta.items()]
                + [["parámetro", " · ".join(str(x) for x in r[:4] if x != ""), r[4]] for r in ex["parameters"]]
                + [["procedencia", f"{r[0]} · {r[1]}", r[2]] for r in ex["provenance"]])
        p = f"{base}_metadatos{ext}"
        T.write_rows(p, ["sección", "campo", "valor"], rows, prof, None, digits=15)
        out.append(p)
    if "senales" in opts["contenido"] and rec is not None:
        keys = host.visible_keys()
        t = host._time(rec)
        i0, i1 = 0, rec.n_samples
        if opts["intervalo"] == "visible":
            a, b = host.view.x_range()
            i0, i1 = rec.index_of_time(a), rec.index_of_time(b) + 1
        cols, units = {}, {}
        for k in keys:
            y, u, _ = host.get_signal(k)
            lab = host.key_label(k)
            cols[lab], units[lab] = y[i0:i1], u
        p = f"{base}_senales{ext}"
        dlg = QtWidgets.QProgressDialog("Escribiendo señales…", "Cancelar", 0, max(i1 - i0, 1), host)
        dlg.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(300)

        def prog(done, total):
            dlg.setValue(done)
            QtWidgets.QApplication.processEvents()
        try:
            T.write_signals(p, t[i0:i1], cols, units, prof, meta, digits=opts["cifras"], progress=prog,
                            cancel=dlg.wasCanceled)
            out.append(p)
        except T.ExportCancelled:
            host.status("Exportación de señales cancelada: no se escribió el archivo.")
        finally:
            dlg.reset()
            dlg.deleteLater()
    host.project.add_log("exportar_texto", perfil=opts["perfil"], archivos=out, contenido=opts["contenido"])
    return out


def export_text(host):
    dlg = TextExportDialog(host)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return []
    opts = dlg.options()
    if not opts["contenido"]:
        return []
    rec = host.current_recording()
    default = os.path.join(host._last_dir(), (rec.name if rec else host.project.name))
    path, _ = QtWidgets.QFileDialog.getSaveFileName(host, "Nombre base de los archivos", default,
                                                    "Nombre base (*)")
    if not path:
        return []
    base = os.path.splitext(path)[0]
    try:
        files = run_text_export(host, base, opts)
    except Exception as e:  # noqa: BLE001 — se informa y no queda archivo a medias
        QtWidgets.QMessageBox.critical(host, "Exportar texto", f"No se pudo exportar:\n{e}")
        return []
    host.status(f"{len(files)} archivo(s) exportado(s): " + "; ".join(os.path.basename(f) for f in files), 15000)
    return files


class LabChartExportDialog(QtWidgets.QDialog):
    """Canales, intervalo y comentarios para el texto tipo LabChart."""

    def __init__(self, host):
        super().__init__(host)
        self.setWindowTitle("Exportar texto tipo LabChart")
        lay = QtWidgets.QVBoxLayout(self)
        rec = host.current_recording()
        lay.addWidget(QtWidgets.QLabel(f"Registro: <b>{rec.name}</b> · {rec.fs:g} Hz (todos los canales comparten esta "
                                       "frecuencia; no se remuestrea)"))
        g = QtWidgets.QGroupBox("Canales")
        gl = QtWidgets.QVBoxLayout(g)
        self.checks = {}
        visible = set(host.visible_keys())
        for label, key, _ in host.channel_options():
            c = QtWidgets.QCheckBox(label)
            c.setChecked(key in visible)
            gl.addWidget(c)
            self.checks[key] = c
        lay.addWidget(g)
        form = QtWidgets.QFormLayout()
        self.interval = QtWidgets.QComboBox()
        self.interval.addItem("Registro completo", "completo")
        self.interval.addItem("Intervalo visible", "visible")
        self.interval.addItem("Región seleccionada", "region")
        form.addRow("Intervalo:", self.interval)
        self.comments = QtWidgets.QCheckBox("Incluir notas y eventos como comentarios de LabChart («#*»)")
        self.comments.setChecked(True)
        form.addRow(self.comments)
        lay.addLayout(form)
        n = QtWidgets.QLabel("<small>El archivo imita la exportación de texto de LabChart 7 (Interval=, ChannelTitle=, "
                             "UnitName=). Señalidor lo reimporta sin pérdidas; su apertura en LabChart aún no se ha "
                             "comprobado (procedimiento de ida y vuelta en el manual, §12). No es un archivo .adicht.</small>")
        n.setWordWrap(True)
        lay.addWidget(n)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Exportar…")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def options(self):
        return ([k for k, c in self.checks.items() if c.isChecked()], self.interval.currentData(),
                self.comments.isChecked())
