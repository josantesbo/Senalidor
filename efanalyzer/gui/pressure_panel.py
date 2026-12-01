"""S100 (S10): panel «Presión» (presión arterial continua, ventricular o valores aislados).

Flujo: elegir canal (o pedir sugerencias), especie, tipo de presión y, si la unidad no está determinada, confirmarla;
después «Analizar presión». Los resultados van a la pestaña «Resultados presión» (un pulso por fila) y a las
exportaciones (hoja PRESION_ARTERIAL). El análisis está en analysis/bp.py.
"""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..analysis import bp as BP

MIN_VALID_PCT = 80  # E110: pulsos válidos mínimos por registro (DECISIONES_PRESION.md, n.º 14)


class PressurePanel(QtWidgets.QScrollArea):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        inner = QtWidgets.QWidget()
        self.setWidget(inner)
        L = QtWidgets.QVBoxLayout(inner)
        intro = QtWidgets.QLabel(
            "<b>Presión arterial</b><br><small>Pulso a pulso: PAS, PAD, PAM (media de la onda), presión de pulso, "
            "frecuencia de pulso, tiempos de subida y descenso, dP/dt y área. Un pulso incompleto, saturado o con "
            "huecos queda NO EVALUABLE y no entra en el resumen.</small>")
        intro.setWordWrap(True)
        L.addWidget(intro)
        g = QtWidgets.QGroupBox("1 · Canal y unidad")
        f = QtWidgets.QFormLayout(g)
        self.sig = QtWidgets.QComboBox()
        self.sig.setMinimumContentsLength(14)
        self.sig.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        b_sug = QtWidgets.QPushButton("Sugerir canal")
        b_sug.setToolTip("Puntúa cada canal por su nombre, su unidad y la forma de la señal, y elige el más probable")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.sig, 1)
        row.addWidget(b_sug)
        f.addRow("Canal:", row)
        self.sug_lbl = QtWidgets.QLabel()
        self.sug_lbl.setObjectName("sutil")
        self.sug_lbl.setWordWrap(True)
        f.addRow(self.sug_lbl)
        # E110 (rediseño, fase C): la gráfica de este espacio muestra solo el canal elegido
        self.only_channel = QtWidgets.QCheckBox("Mostrar solo este canal en la gráfica")
        self.only_channel.setToolTip("En el espacio Presión, oculta los demás canales (por ejemplo, el ECG) para que "
                                     "la onda de presión ocupe la vista. No cambia ningún dato.")
        from .main_window import settings as _settings
        self.only_channel.setChecked(str(_settings().value("presion/solo_canal", "true")).lower() in ("true", "1"))
        self.only_channel.toggled.connect(self._focus_changed)
        f.addRow(self.only_channel)
        self.unit_lbl = QtWidgets.QLabel()
        self.unit_lbl.setWordWrap(True)
        f.addRow("Unidad:", self.unit_lbl)
        self.unit_confirm = QtWidgets.QComboBox()
        for k, lab in (("", "(sin confirmar)"), ("mmHg", "mmHg"), ("kPa", "kPa"), ("cmH2O", "cmH2O"),
                       ("V", "sin calibrar (voltios)")):
            self.unit_confirm.addItem(lab, k)
        self.unit_confirm.setToolTip("Solo si el canal no dice su unidad. Señalidor nunca supone mmHg.")
        f.addRow("Confirmar unidad:", self.unit_confirm)
        cal = QtWidgets.QHBoxLayout()
        self.cal_lbl = QtWidgets.QLabel("sin calibración")
        self.cal_lbl.setWordWrap(True)
        b_cal = QtWidgets.QPushButton("Calibrar (2 puntos)…")
        b_cal.setToolTip("Para canales en V o mV: dos lecturas conocidas del transductor (por ejemplo 0 y 100 mmHg). "
                         "La señal original no cambia; la calibración se guarda con el proyecto y con cada resultado.")
        b_quit = QtWidgets.QPushButton("Quitar")
        cal.addWidget(self.cal_lbl, 1)
        cal.addWidget(b_cal)
        cal.addWidget(b_quit)
        f.addRow("Calibración:", cal)
        b_cal.clicked.connect(lambda: self.edit_calibration())
        b_quit.clicked.connect(lambda: self.set_calibration(None))
        L.addWidget(g)
        g2 = QtWidgets.QGroupBox("2 · Especie y tipo")
        f2 = QtWidgets.QFormLayout(g2)
        self.species = QtWidgets.QComboBox()
        for k, lab in (("humano", "Humano"), ("rata", "Rata"), ("raton", "Ratón")):
            self.species.addItem(lab, k)
        f2.addRow("Especie:", self.species)
        self.ptype = QtWidgets.QComboBox()
        for k, lab in BP.TYPES.items():
            self.ptype.addItem(lab, k)
        self.ptype.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.ptype.setMinimumContentsLength(14)
        f2.addRow("Tipo de presión:", self.ptype)
        L.addWidget(g2)
        self.b_run = QtWidgets.QPushButton("Analizar presión")
        self.b_run.setObjectName("primario")
        self.b_run.setMinimumHeight(32)
        L.addWidget(self.b_run)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        L.addWidget(self.summary)
        L.addStretch(1)
        b_sug.clicked.connect(self.suggest)
        self.b_run.clicked.connect(lambda: self.analyze())
        self.sig.currentIndexChanged.connect(lambda *_: self._update_unit())
        self.sig.currentIndexChanged.connect(lambda *_: self._focus_changed())
        self.unit_confirm.currentIndexChanged.connect(lambda *_: self._update_unit())

    def _focus_changed(self, *_):
        from .main_window import settings as _settings
        _settings().setValue("presion/solo_canal", self.only_channel.isChecked())
        if getattr(self.host, "workspace", None) == "presion" and hasattr(self.host, "view"):
            self.host.refresh_view()

    # ------------------------------------------------------------------ canales
    def refresh_channels(self):
        rec = self.host.current_recording()
        cur = self.sig.currentData()
        self.sig.blockSignals(True)
        self.sig.clear()
        if rec is not None:
            for label, key, _ in self.host.channel_options():
                self.sig.addItem(label, key)
            i = self.sig.findData(cur)
            if i >= 0:
                self.sig.setCurrentIndex(i)
            sp = (rec.experiment or {}).get("especie", "").strip().lower()
            sp = {"ratón": "raton", "humana": "humano"}.get(sp, sp)
            j = self.species.findData(sp)
            if j >= 0:
                self.species.setCurrentIndex(j)
        self.sig.blockSignals(False)
        self._update_unit()

    def suggest(self) -> dict | None:
        rec = self.host.current_recording()
        if rec is None:
            return None
        cands = BP.candidate_channels(rec, self.species.currentData())
        if not cands:
            return None
        best = cands[0]
        i = self.sig.findData(f"orig:{best['canal_id']}")
        if i >= 0 and best["puntuacion"] > 0:
            self.sig.setCurrentIndex(i)
        txt = "; ".join(f"{c['canal']}: {c['puntuacion']:.2f}" for c in cands[:4])
        why = ", ".join(best["motivos"]) or "ningún indicio de presión"
        self.sug_lbl.setText(f"Sugerido: <b>{best['canal']}</b> ({why}). Puntuaciones: {txt}. Compruebe la elección.")
        return best

    def _unit_of_key(self):
        key = self.sig.currentData()
        if key is None:
            return ""
        try:
            return self.host.get_signal(key)[1]
        except Exception:  # noqa: BLE001
            return ""

    # ------------------------------------------------------------------ calibración (E110, misión 7.2)
    def _cal_key(self):
        rec, key = self.host.current_recording(), self.sig.currentData()
        return f"{rec.id}|{key}" if rec is not None and key else None

    def calibration(self) -> dict | None:
        k = self._cal_key()
        return (self.host.project.results.get("calibracion_presion") or {}).get(k) if k else None

    def set_calibration(self, points, note: str = "") -> dict | None:
        """Guarda (o quita, con points=None) la calibración de dos puntos del canal elegido. Devuelve la guardada."""
        k = self._cal_key()
        if k is None:
            return None
        store = self.host.project.results.setdefault("calibracion_presion", {})
        if points is None:
            if store.pop(k, None) is not None:
                self.host.project.add_log("quitar_calibracion_presion", canal=k)
            self._update_unit()
            return None
        from ..core.model import now_iso
        c = BP.calibration_from_points(points)  # valida antes de guardar
        entry = {"recording_id": k.split("|")[0], "senal_clave": k.split("|", 1)[1], "puntos": c["puntos"],
                 "nota": note.strip(), "fecha": now_iso()}
        store[k] = entry
        self.host.project.dirty = True
        self.host.project.add_log("calibrar_presion", canal=k, puntos=c["puntos"],
                                  ganancia=c["ganancia_mmHg_por_unidad"], desplazamiento=c["desplazamiento_mmHg"])
        self._update_unit()
        return entry

    def edit_calibration(self):
        if self._cal_key() is None:
            return None
        cur = self.calibration() or {"puntos": [[0.0, 0.0], [1.0, 100.0]], "nota": ""}
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Calibración de presión (2 puntos)")
        form = QtWidgets.QFormLayout(dlg)
        u = self._unit_of_key() or "unidad del canal"
        boxes = []
        for i, (raw, mm) in enumerate(cur["puntos"], 1):
            a, b = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
            for sb, v in ((a, raw), (b, mm)):
                sb.setRange(-1e6, 1e6)
                sb.setDecimals(6)
                sb.setValue(v)
            a.setAccessibleName(f"Punto {i}: valor del canal")
            b.setAccessibleName(f"Punto {i}: presión en mmHg")
            row = QtWidgets.QHBoxLayout()
            row.addWidget(a)
            row.addWidget(QtWidgets.QLabel(f"{u} ="))
            row.addWidget(b)
            row.addWidget(QtWidgets.QLabel("mmHg"))
            form.addRow(f"Punto {i}:", row)
            boxes.append((a, b))
        note = QtWidgets.QLineEdit(cur.get("nota", ""))
        note.setPlaceholderText("Transductor, manómetro o fecha de la calibración")
        form.addRow("Nota:", note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        form.addRow(bb)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        try:
            return self.set_calibration([(a.value(), b.value()) for a, b in boxes], note.text())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Calibración", str(e))
            return None

    def _update_unit(self):
        u = self._unit_of_key()
        cal = self.calibration() if hasattr(self, "cal_lbl") else None
        if hasattr(self, "cal_lbl"):
            self.cal_lbl.setText("sin calibración" if not cal else
                                 "; ".join(f"{r:g} = {m:g} mmHg" for r, m in cal["puntos"])
                                 + (f" ({cal['nota']})" if cal.get("nota") else ""))
        nu = BP.normalize_unit(u, self.unit_confirm.currentData() or "", cal)
        from . import theme
        if nu["estado"] == "determinada":
            extra = f" ({nu['nota']})" if nu["nota"] else ""
            self.unit_lbl.setText(f"{nu['unidad_original'] or u}{extra}")
        else:
            self.unit_lbl.setText(f"<b style='color:{theme.current()['warning']}'>{BP.UNDETERMINED}</b> "
                                  f"(el canal dice «{u or 'nada'}»): confirme la unidad para obtener presiones en "
                                  "mmHg.")
        self.unit_confirm.setEnabled(normalize_needs_confirmation(u))

    # ------------------------------------------------------------------ análisis
    def analyze(self, key: str | None = None, species: str | None = None, ptype: str | None = None,
                unit_confirmed: str | None = None) -> dict | None:
        rec = self.host.current_recording()
        key = key or self.sig.currentData()
        if rec is None or key is None:
            return None
        y, unit, ch_id = self.host.get_signal(key)
        cal = (self.host.project.results.get("calibracion_presion") or {}).get(f"{rec.id}|{key}")
        cfg = BP.BPConfig(species=species or self.species.currentData(), pressure_type=ptype or self.ptype.currentData(),
                          unit_confirmed=unit_confirmed if unit_confirmed is not None else
                          (self.unit_confirm.currentData() or ""),
                          extra={"calibracion": {"puntos": cal["puntos"], "nota": cal.get("nota", ""),
                                                 "fecha": cal.get("fecha", "")}} if cal else {})
        from ..core.model import now_iso
        try:
            res = BP.analyze(y, rec.fs, rec.t0, unit, cfg)
        except Exception as e:  # noqa: BLE001
            from ..core.errors import friendly
            QtWidgets.QMessageBox.warning(self, "Presión", friendly(e, "análisis de presión"))
            return None
        label = self.sig.currentText() if key == self.sig.currentData() else self.host.key_label(key)
        res.update({"recording_id": rec.id, "registro": rec.name, "senal": label, "senal_clave": key,
                    "canal_id": ch_id, "fecha": now_iso()})
        P = self.host.project
        P.results["presion"] = res
        P.results.setdefault("presion_por_senal", {})[f"{rec.id}|{label}"] = res
        s = res["resumen"]
        P.add_log("calcular_presion", recording_id=rec.id, senal=label, especie=cfg.species, tipo=cfg.pressure_type,
                  unidad=s.get("unidad"), n_pulsos=s.get("n_pulsos"), n_validos=s.get("n_validos"))
        self.show_summary(res)
        self.host.show_pressure_results()
        if hasattr(self.host, "context_bar"):  # 1.2.1: la barra seguía diciendo «Presión: sin calcular»
            self.host.context_bar.refresh()
        return res

    def show_summary(self, res):
        s = res.get("resumen") or {}
        u = s.get("unidad", "")

        def f(k, unit=None, d=1):
            v = s.get(k)
            return "—" if v is None else f"{v:.{d}f} {unit if unit is not None else u}".strip()
        warn = "".join(f"<br><b>⚠ {w}</b>" for w in res.get("avisos") or [])
        pct = s.get("pct_validos")
        if pct is not None and s.get("tipo_presion") != "aislados" and pct < MIN_VALID_PCT:
            # E110: criterio adoptado (hoja de decisiones de presión, n.º 14). Solo se informa; no cambia el resultado
            warn += (f"<br><b>⚠ {pct:.0f} % de pulsos válidos: por debajo del {MIN_VALID_PCT} % que se exige para "
                     "incluir el registro en un análisis.</b>")
        if s.get("tipo_presion") == "aislados":
            self.summary.setText(f"Valores aislados: {s.get('n_lecturas')} lecturas, media {f('media')}."
                                 f"{warn}")
            return
        self.summary.setText(
            f"<b>{s.get('n_validos', 0)} de {s.get('n_pulsos', 0)} pulsos válidos</b> "
            f"({s.get('pct_validos', 0):.0f} %) · tipo: {s.get('tipo_presion')} ({s.get('tipo_presion_motivo', '')})"
            f"<br>PAS {f('PAS_media')} (DE {f('PAS_de')}) · PAD {f('PAD_media')} (DE {f('PAD_de')}) · "
            f"PAM {f('PAM_media')} · PP {f('PP_media')}<br>FC de pulso {f('FC_pulso_media', 'lpm')} · intervalo "
            f"{f('IBI_media', 'ms')} (RMSSD {f('IBI_rmssd', 'ms')}, {s.get('IBI_rmssd_pares', 0)} pares)"
            f"{warn}")


def normalize_needs_confirmation(unit: str) -> bool:
    return BP.normalize_unit(unit)["estado"] != "determinada"
