"""Diálogos de perfiles de análisis y del centro de control de calidad."""
from __future__ import annotations

import html
import json
import os

from PySide6 import QtWidgets

from ..analysis import profiles as PR
from ..analysis import quality as QC


def _describe(p: dict) -> str:
    def block(title, d):
        if not d:
            return ""
        if isinstance(d, dict):
            items = "".join(f"<li><b>{html.escape(str(k))}</b>: {html.escape(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)}</li>"
                            for k, v in d.items())
        else:
            items = "".join(f"<li>{html.escape(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)}</li>"
                            for v in d)
        return f"<p><b>{title}</b></p><ul>{items}</ul>"
    pr = p.get("procedencia") or {}
    adv = "".join(f"<li>{html.escape(a)}</li>" for a in p.get("advertencias", []))
    return (f"<h3>{html.escape(p['nombre'])}</h3>"
            f"<p>{html.escape(p.get('descripcion', ''))}</p>"
            f"<p>Tipo de señal: <b>{p['tipo_senal']}</b>"
            + (f" · especie: {html.escape(p['especie'])}" if p.get("especie") else "")
            + (f" · unidades esperadas: {html.escape(p['unidades_esperadas'])}" if p.get("unidades_esperadas") else "")
            + f"<br>Versión del perfil: {html.escape(str(p.get('version', '')))} · origen: {pr.get('origen', '')}"
            + (f" · autor: {html.escape(pr.get('autor', ''))}" if pr.get("autor") else "")
            + f" · creado: {pr.get('creado', '')} · programa: {pr.get('version_programa', '')}</p>"
            + (f"<p><b>Advertencias</b></p><ul>{adv}</ul>" if adv else "")
            + block("Filtros recomendados", p.get("filtros") or ["ninguno"])
            + block("Detección", p.get("deteccion"))
            + block("Criterios de duración", p.get("criterios_duracion"))
            + block("Línea basal", p.get("linea_basal"))
            + block("Áreas", p.get("areas"))
            + block("Variables exportadas", p.get("variables_exportadas"))
            + block("Reglas de calidad", p.get("calidad")))


class ProfilesDialog(QtWidgets.QDialog):
    def __init__(self, host, directory: str | None = None):
        super().__init__(host)
        self.host = host
        self.directory = directory
        self.setWindowTitle("Perfiles de análisis")
        self.resize(900, 600)
        lay = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        self.list = QtWidgets.QListWidget()
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list, 1)
        for label, fn in (("Aplicar al proyecto", self.apply), ("Guardar configuración actual como perfil…", self.save_current),
                          ("Importar perfil…", self.import_profile), ("Exportar perfil…", self.export_profile),
                          ("Eliminar perfil de usuario", self.delete)):
            b = QtWidgets.QPushButton(label)
            if label.startswith("Aplicar"):
                b.setObjectName("primario")
            b.clicked.connect(lambda _=False, f=fn: f())
            left.addWidget(b)
        close = QtWidgets.QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        left.addWidget(close)
        lay.addLayout(left, 2)
        self.detail = QtWidgets.QTextBrowser()
        lay.addWidget(self.detail, 3)
        self.reload()

    def reload(self, select: str | None = None):
        self.profiles = PR.builtin_profiles() + PR.user_profiles(self.directory)
        self.list.clear()
        for p in self.profiles:
            origin = (p.get("procedencia") or {}).get("origen", "")
            self.list.addItem(f"{p['nombre']}  ·  {'integrado' if origin == 'integrado' else 'usuario'}")
        idx = next((i for i, p in enumerate(self.profiles) if p["nombre"] == select), 0)
        if self.profiles:
            self.list.setCurrentRow(idx)

    def current(self) -> dict | None:
        i = self.list.currentRow()
        return self.profiles[i] if 0 <= i < len(self.profiles) else None

    def _show(self, i):
        p = self.current()
        self.detail.setHtml(_describe(p) if p else "")

    def apply(self):
        p = self.current()
        if p:
            self.host.apply_profile(p)

    def save_current(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "Nuevo perfil", "Nombre del perfil:")
        if not ok or not name.strip():
            return
        tipo, ok = QtWidgets.QInputDialog.getItem(self, "Nuevo perfil", "Tipo de señal:", list(PR.SIGNAL_TYPES), 0, False)
        if not ok:
            return
        desc, _ = QtWidgets.QInputDialog.getText(self, "Nuevo perfil", "Descripción (opcional):")
        autor, _ = QtWidgets.QInputDialog.getText(self, "Nuevo perfil", "Autor (opcional):")
        p = PR.from_panels(name.strip(), tipo, self.host.panel_states(), desc, autor)
        path = PR.save_user_profile(p, self.directory)
        self.host.status(f"Perfil guardado: {path}")
        self.reload(select=name.strip())

    def import_profile(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Importar perfil", "", "Perfil (*.json)")
        if not path:
            return
        try:
            p = PR.load_profile(path)
            PR.save_user_profile(p, self.directory)
        except (OSError, ValueError) as e:
            QtWidgets.QMessageBox.warning(self, "Perfil", f"No se pudo importar:\n{e}")
            return
        self.reload(select=p["nombre"])

    def export_profile(self):
        p = self.current()
        if not p:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar perfil", f"{PR._slug(p['nombre'])}.json",
                                                        "Perfil (*.json)")
        if path:
            q = {k: v for k, v in p.items() if not k.startswith("_")}
            q["huella"] = PR.fingerprint(q)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(q, fh, ensure_ascii=False, indent=1)

    def delete(self):
        p = self.current()
        if not p or (p.get("procedencia") or {}).get("origen") == "integrado" or "_ruta" not in p:
            QtWidgets.QMessageBox.information(self, "Perfil", "Los perfiles integrados no se pueden eliminar.")
            return
        if QtWidgets.QMessageBox.question(self, "Perfil", f"¿Eliminar el perfil «{p['nombre']}»?") == \
                QtWidgets.QMessageBox.StandardButton.Yes:
            os.remove(p["_ruta"])
            self.reload()


class QualityDialog(QtWidgets.QDialog):
    """Hallazgos del control de calidad del registro actual; doble clic lleva al primer tiempo listado."""

    COLS = ("Nivel", "Tipo", "Canal", "Descripción", "Criterio", "Primeros tiempos (s)")

    def __init__(self, host, findings: list[dict], cfg: dict):
        super().__init__(host)
        self.host = host
        self.findings = findings
        self.setWindowTitle("Control de calidad")
        self.resize(1100, 520)
        lay = QtWidgets.QVBoxLayout(self)
        n_av = sum(f["nivel"] == QC.AVISO for f in findings)
        top = QtWidgets.QLabel(f"<b>{n_av}</b> avisos y {len(findings) - n_av} indicadores informativos. "
                               "Son avisos para revisar: el programa no elimina ni corrige nada. Doble clic en una fila "
                               "para ir al primer tiempo listado.")
        top.setWordWrap(True)
        lay.addWidget(top)
        self.table = QtWidgets.QTableWidget(len(findings), len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setWordWrap(True)
        for i, f in enumerate(findings):
            vals = ("⚠ aviso" if f["nivel"] == QC.AVISO else "info", QC.tipo_texto(f["tipo"]), f["canal"], f["descripcion"],
                    f["criterio"], ", ".join(f"{t:.4f}" for t in f["tiempos_s"][:5])
                    + (" …" if len(f["tiempos_s"]) > 5 else ""))
            for j, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(str(v))
                it.setToolTip(str(v))
                self.table.setItem(i, j, it)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.resizeColumnsToContents()
        for j in (3, 4):
            self.table.setColumnWidth(j, 330)
        self.table.resizeRowsToContents()
        self.table.cellDoubleClicked.connect(self._goto)
        lay.addWidget(self.table, 1)
        lay.addWidget(QtWidgets.QLabel("<small>Umbrales usados (registrados en la bitácora): "
                                       + html.escape(json.dumps(cfg, ensure_ascii=False)) + "</small>"))
        row = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("Exportar CSV…")
        b.clicked.connect(self.export_csv)
        row.addWidget(b)
        row.addStretch(1)
        c = QtWidgets.QPushButton("Cerrar")
        c.clicked.connect(self.accept)
        row.addWidget(c)
        lay.addLayout(row)

    def _goto(self, r, c):
        ts = self.findings[r]["tiempos_s"]
        if ts:
            t = ts[0]
            self.host.view.set_x_range(t - 0.25, t + 0.25)
            self.host.view.auto_y()

    def export_csv(self, path: str | None = None):
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar control de calidad", "control_calidad.csv",
                                                            "CSV (*.csv)")
        if not path:
            return None
        from ..io.export import write_csv
        rows = [[f["nivel"], f["tipo"], f["canal"], f["descripcion"], f["criterio"],
                 " ".join(f"{t:.6f}" for t in f["tiempos_s"]), json.dumps(f["valor"], ensure_ascii=False, default=str)]
                for f in self.findings]
        write_csv(path, ["nivel", "tipo", "canal", "descripcion", "criterio", "tiempos_s", "valor"], rows,
                  {"generado_por": "Señalidor · control de calidad"})
        return path


def _acq_range(rec, channel) -> float | None:
    """Rango de adquisición de LabChart (Range=) del canal, si está en los metadatos."""
    rng = (rec.source.metadata or {}).get("Range") if rec.source else None
    if not rng or channel.source_column is None:
        return None
    # Range= tiene un valor por canal de datos, sin la columna de tiempo
    tcol = (rec.source.import_spec or {}).get("time_column")
    k = channel.source_column - (1 if tcol is not None and channel.source_column > tcol else 0)
    if not 0 <= k < len(rng):
        return None
    try:
        return abs(float(str(rng[k]).split()[0].replace(",", ".")))
    except (ValueError, IndexError):
        return None


def run_quality(host, cfg: QC.QCConfig | None = None) -> list[dict]:
    cfg = cfg or QC.QCConfig()
    rec = host.current_recording()
    findings = []
    if rec is not None:
        for ch in rec.channels:
            findings += QC.check_channel(ch.data, rec.fs, rec.t0, ch.name, ch.unit, _acq_range(rec, ch), cfg,
                                         role=ch.role)
    # U01: solo los resultados del registro revisado (antes se mezclaban los de todos los registros del proyecto)
    rid = rec.id if rec is not None else None
    own = {k: {kk: r for kk, r in (host.project.results.get(k) or {}).items() if r.get("recording_id") == rid}
           for k in ("evocados_por_senal", "ecg_por_registro")}
    findings += QC.check_results(own)
    host.project.results["control_calidad"] = {"registro": rec.name if rec else None,
                                               "recording_id": rec.id if rec else None, "config": cfg.to_dict(),
                                               "hallazgos": findings}
    host.project.add_log("control_calidad", recording_id=rec.id if rec else None, config=cfg.to_dict(),
                         avisos=sum(f["nivel"] == QC.AVISO for f in findings), total=len(findings))
    return findings

