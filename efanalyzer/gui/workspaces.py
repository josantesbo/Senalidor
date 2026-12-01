"""Paneles de los espacios de trabajo Procesamiento e Informes."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..core.compute import describe_operations
from ..dsp.transforms import OPERATIONS

FILTER_NOTE = (
    "<b>Efectos de los filtros.</b> Los pasa banda, pasa bajos, pasa altos y notch son Butterworth o IIR aplicados "
    "en ida y vuelta (fase cero): no desplazan los picos en el tiempo, pero ensanchan las respuestas rápidas, "
    "producen oscilaciones antes y después de ellas y cambian amplitudes, latencias de inicio, duraciones y áreas. "
    "En respuestas evocadas reales de ≈ 1,5 ms, un pasa bajos de 30–45 Hz redujo la amplitud más de un 90 % "
    "(docs/IMPACTO_FILTROS_REAL.md). Al crear un canal filtrado, el programa compara su rango con el del "
    "original y avisa si cambia más de un 10 %. Ningún filtro se aplica por defecto."
)


def _scrolled(owner: QtWidgets.QWidget) -> QtWidgets.QVBoxLayout:
    """Contenido del panel dentro de un área desplazable (el panel puede quedar bajo en ventanas pequeñas)."""
    outer = QtWidgets.QVBoxLayout(owner)
    outer.setContentsMargins(0, 0, 0, 0)
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    inner = QtWidgets.QWidget()
    area.setWidget(inner)
    outer.addWidget(area)
    return QtWidgets.QVBoxLayout(inner)


class ProcessingPanel(QtWidgets.QWidget):
    """Operaciones sobre canales y lista de canales derivados con su cadena y modo de cálculo."""

    OPS = (("derivada", "Derivada"), ("integral", "Integral"), ("basal", "Línea basal"),
           ("pasabanda", "Pasa banda / bajos / altos"), ("notch", "Notch 50/60 Hz"), ("suavizado", "Suavizado"),
           ("invertir", "Invertir"), ("absoluto", "Valor absoluto"), ("escala", "Escala"))

    def __init__(self, host):
        super().__init__()
        self.host = host
        L = _scrolled(self)
        g = QtWidgets.QGroupBox("Crear canal derivado")
        grid = QtWidgets.QGridLayout(g)
        for i, (kind, label) in enumerate(self.OPS):
            b = QtWidgets.QPushButton(label)
            b.setMinimumHeight(30)
            b.setToolTip(OPERATIONS[kind].description)
            b.clicked.connect(lambda _=False, k=kind: self.host.apply_operation(k))
            grid.addWidget(b, i // 2, i % 2)
        info = QtWidgets.QLabel("<small>Se aplica al canal seleccionado en el árbol del proyecto (o se pregunta). "
                                "El original nunca se modifica: cada operación crea un canal derivado con sus "
                                "parámetros registrados.</small>")
        info.setWordWrap(True)
        grid.addWidget(info, (len(self.OPS) + 1) // 2, 0, 1, 2)
        L.addWidget(g)
        note = QtWidgets.QLabel(FILTER_NOTE)
        note.setObjectName("aviso")
        note.setWordWrap(True)
        note.setTextFormat(QtCore.Qt.TextFormat.RichText)
        L.addWidget(note)
        g2 = QtWidgets.QGroupBox("Canales derivados del registro")
        v = QtWidgets.QVBoxLayout(g2)
        self.list = QtWidgets.QTreeWidget()
        self.list.setHeaderLabels(["Canal", "Operaciones", "Cálculo", "Cambio de rango"])
        self.list.setRootIsDecorated(False)
        self.list.setAlternatingRowColors(True)
        self.list.setMinimumHeight(140)
        v.addWidget(self.list)
        L.addWidget(g2, 1)

    def refresh_channels(self):
        self.list.clear()
        rec = self.host.current_recording()
        if rec is None:
            return
        imp = self.host.project.results.get("impacto_filtros") or {}
        for d in self.host.project.derived:
            if d.recording_id != rec.id:
                continue
            mode = self.host.cache.last_mode.get(d.id, "—")
            ch = imp.get(d.id, {}).get("cambio_rango_pct")
            txt = "—" if ch is None else (f"⚠ {ch:+.1f} %" if abs(ch) > 10 else f"{ch:+.1f} %")
            it = QtWidgets.QTreeWidgetItem([d.name, describe_operations(d), mode, txt])
            it.setToolTip(1, describe_operations(d))
            if ch is not None:
                it.setToolTip(3, "Rango total (máx − mín) del canal filtrado frente al de su entrada. Más de ±10 % "
                                 "indica que el filtro altera las amplitudes: revise las mediciones.")
            self.list.addTopLevelItem(it)
        for c in range(4):
            self.list.resizeColumnToContents(c)

    # compatibilidad con la interfaz de los demás paneles
    def get_state(self):
        return {}

    def set_state(self, state):
        pass


class ReportsPanel(QtWidgets.QWidget):
    """Accesos a las exportaciones, con una línea sobre lo que produce cada una."""

    def __init__(self, host):
        super().__init__()
        self.host = host
        L = _scrolled(self)
        items = [
            ("Centro de exportación (Excel, CSV, TXT)…", host.export_center,
             "Vista previa, columnas, filas (todas, incluidas o seleccionadas) y formato; muestra la ubicación del "
             "archivo y lo abre. Ctrl+E."),
            ("Control de calidad del registro…", host.show_quality,
             "Saturación, muestras ausentes, saltos, tramos planos, ruido, deriva y medidas de baja confianza. "
             "Solo avisa; no elimina nada. El resultado se incluye en el informe."),
            ("Informe integrado del estudio (PDF o HTML)…", host.export_integrated_report,
             "Los registros elegidos con su ECG completo, latido y pulso representativos, resultados y trazabilidad. "
             "Con resumen previo y vista previa."),
            ("Informe científico (HTML o PDF)…", host.export_report,
             "Proyecto, registros, parámetros, figura, tablas con estado de cada medida, advertencias, procedencia, "
             "versión y bitácora. No es un certificado clínico."),
            ("Informe breve (HTML o PDF)…", host.export_brief_report,
             "Una o dos páginas con las medias, la DE, el número real de valores, la disponibilidad, una figura y "
             "las advertencias principales. Seudonimizado por defecto."),
            ("Mediciones (XLSX o CSV)…", host.export_measurements,
             "Datos individuales y resúmenes en hojas separadas, con unidades y estado de cada medida."),
            ("Hoja con el formato del laboratorio (XLSX)…", host.export_lab_sheet,
             "Disposición equivalente a las hojas de evocados del laboratorio."),
            ("Figura de la vista (PNG o SVG)…", host.export_png, "La vista actual del visor."),
            ("Canales visibles (CSV)…", host.export_channels, "Muestras de los canales visibles, con tiempo."),
            ("Canales como texto tipo LabChart…", host.export_labchart_text,
             "Formato de texto que Señalidor vuelve a importar sin pérdidas (no probado en LabChart)."),
            ("Marcadores (CSV)…", host.export_markers, "Tiempo, tipo, canal, origen y grupo de cada marcador."),
        ]
        for label, fn, desc in items:
            b = QtWidgets.QPushButton(label)
            b.setMinimumHeight(30)
            b.clicked.connect(lambda _=False, f=fn: f())
            L.addWidget(b)
            d = QtWidgets.QLabel(f"<small>{desc}</small>")
            d.setObjectName("sutil")
            d.setWordWrap(True)
            d.setContentsMargins(6, 0, 6, 6)
            L.addWidget(d)
        L.addStretch(1)

    def refresh_channels(self):
        pass

    def get_state(self):
        return {}

    def set_state(self, state):
        pass
