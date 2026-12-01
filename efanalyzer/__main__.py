"""Punto de entrada: python -m efanalyzer [archivo.efproj | registro.txt]"""
from __future__ import annotations

import os
import sys
import traceback


def apply_light_palette(app):
    """Tema claro (compatibilidad: lo usan scripts de capturas)."""
    from .gui import theme
    theme.apply(app, "claro")


def splash_pixmap(width: int = 560, height: int = 300):
    """Pantalla de presentación: símbolo, nombre, subtítulo, versión y aviso de uso."""
    from PySide6 import QtCore, QtGui

    from . import APP_CREATOR, APP_NAME, APP_NOTICE, APP_SUBTITLE, __version__
    from .gui import theme
    pm = QtGui.QPixmap(width, height)
    pm.fill(QtGui.QColor(theme.BRAND["petroleo"]))
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.drawPixmap(32, 40, theme.logo_pixmap(132))
    p.setPen(QtGui.QColor("#ffffff"))
    f = QtGui.QFont("Segoe UI")
    f.setPixelSize(40)
    f.setWeight(QtGui.QFont.Weight.DemiBold)
    p.setFont(f)
    p.drawText(QtCore.QRect(190, 52, width - 210, 52), QtCore.Qt.AlignmentFlag.AlignLeft, APP_NAME)
    f.setPixelSize(15)
    f.setWeight(QtGui.QFont.Weight.Normal)
    p.setFont(f)
    p.setPen(QtGui.QColor("#dbe7f0"))
    p.drawText(QtCore.QRect(192, 108, width - 214, 64),
               int(QtCore.Qt.AlignmentFlag.AlignLeft) | int(QtCore.Qt.TextFlag.TextWordWrap), APP_SUBTITLE)
    p.setPen(QtGui.QColor(theme.BRAND["senal"]))
    p.drawText(QtCore.QRect(192, 172, width - 214, 22), QtCore.Qt.AlignmentFlag.AlignLeft, f"Versión {__version__}")
    p.setPen(QtGui.QColor("#dbe7f0"))
    p.drawText(QtCore.QRect(192, 196, width - 214, 22), QtCore.Qt.AlignmentFlag.AlignLeft, f"Creado por {APP_CREATOR}")
    f.setPixelSize(11)
    p.setFont(f)
    p.setPen(QtGui.QColor("#9fb6c8"))
    p.drawText(QtCore.QRect(32, height - 46, width - 64, 36),
               int(QtCore.Qt.AlignmentFlag.AlignLeft) | int(QtCore.Qt.TextFlag.TextWordWrap), APP_NOTICE)
    p.end()
    return pm


def self_test(win, report_path: str) -> dict:
    """Flujo completo sobre datos SINTÉTICOS generados en el momento, dentro del programa ya empaquetado.

    Escribe un JSON con cada paso (ok / error) y no abre diálogos. No toca datos del usuario: trabaja en
    la carpeta del informe.
    """
    import json
    import time

    import numpy as np

    from . import __version__
    from .io import importers as I
    from .io import project_io as P
    from .io.export import export_measurements
    from .synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt
    work = os.path.dirname(os.path.abspath(report_path))
    steps, t_start = [], time.time()

    def step(name, fn):
        try:
            info = fn()
            steps.append({"paso": name, "ok": True, "info": info})
            return True
        except Exception as e:  # el informe recoge el error y sigue
            steps.append({"paso": name, "ok": False, "error": f"{type(e).__name__}: {e}"})
            return False

    fs = 4000.0
    txt = os.path.join(work, "SINTETICO_autoprueba.txt")
    proj = os.path.join(work, "autoprueba.efproj")

    def make_txt():
        t, y, stim, _ = biphasic_train(fs=fs, duration=3.0, event_times=(0.5, 1.5, 2.5), amps_pos=(1, 1, 1),
                                       amps_neg=(-0.8, -0.8, -0.8), noise_sd=0.005)
        _, e, _ = synthetic_ecg(fs=fs, duration=3.0, hr_bpm=300.0, noise_sd=0.005)
        write_labchart_txt(txt, t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                           {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
        return os.path.getsize(txt)

    def do_import():
        win.add_recordings(I.import_file(txt))
        rec = win.current_recording()
        return {"canales": [c.name for c in rec.channels], "fs": rec.fs}

    def process():
        rec = win.current_recording()
        d = win.create_derived(f"orig:{rec.channels[1].id}", "derivada", {"method": "minimos_cuadrados", "window": 3})
        return {"derivado": d.name if d else None}

    def measure():
        rec = win.current_recording()
        ev = win.evoked
        ev.det_chan.setCurrentIndex(ev.det_chan.findData(f"orig:{rec.channels[0].id}"))
        ev.thr.setValue(2.5)
        ev.detect()
        ev.sig.setCurrentIndex(ev.sig.findData(f"orig:{rec.channels[1].id}"))
        ev.measure(False)
        g = win.ecg
        g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[2].id}"))
        g.detect()
        n_ev = len(win.project.results["evocados"]["filas"])
        n_r = len(win.project.results["ecg"]["filas"])
        if n_ev != 3:
            raise AssertionError(f"se esperaban 3 eventos y hay {n_ev}")
        return {"eventos": n_ev, "latidos": n_r}

    def save():
        return P.save_project(win.project, proj)

    def export():
        out = export_measurements(os.path.join(work, "autoprueba.xlsx"),
                                  {"evocados": win.project.results["evocados"]["filas"]}, {"origen": "autoprueba"})
        html = win.export_report(os.path.join(work, "autoprueba.html"))
        return {"xlsx": out, "html": html}

    def review_and_export_n03():
        # funciones de N03 que se importan dentro de funciones: comprueba que viajan en el ejecutable
        from .analysis import morph, overlay
        from .core import units
        from .io import text_export, xlsx_export
        from .gui.export_dialog import run_text_export
        if not (text_export.PROFILES and callable(xlsx_export.write_workbook)):
            raise AssertionError("módulos de exportación incompletos")
        win.tbl_ev.selectRow(0)
        prims = win.overlay_for("evocados", 0)[1]
        win.open_event_detail()
        win._detail.close()
        win.set_review_state("evocados", [0], "revisado")
        rec = win.current_recording()
        det = morph.detect_responses(rec.channels[1].data, rec.fs, rec.t0)
        if len(det["eventos"]) != 3:
            raise AssertionError(f"detección por forma: {len(det['eventos'])} eventos (se esperaban 3)")
        if abs(units.convert(1.0, "mV/ms", "V/s") - 1.0) > 1e-12:
            raise AssertionError("conversión de unidades")
        files = run_text_export(win, os.path.join(work, "autoprueba_texto"),
                                {"contenido": ["mediciones", "senales"], "perfil": "csv_es", "intervalo": "completo",
                                 "cifras": 10})
        x = export_measurements(os.path.join(work, "autoprueba_n03.xlsx"),
                                {"evocados": win.project.results["evocados"]["filas"]}, {"origen": "autoprueba"}, None,
                                win.export_extras())
        return {"anotaciones": len(prims), "capas": sorted({p["capa"] for p in prims}), "por_forma": len(det["eventos"]),
                "texto": len(files), "xlsx": x, "version_overlay": overlay.__name__}

    def tq_species_export_n04():
        # funciones de N04: especie con parámetros ajustables, TQ dibujado, centro de exportación anonimizado
        from .analysis import ecg as G
        from .io import anonymize
        if not callable(anonymize.Anonymizer):  # que viaje en el ejecutable
            raise AssertionError("falta el anonimizador")
        rec = win.current_recording()
        g = win.ecg
        g.preset.setCurrentIndex(g.preset.findData("rata"))
        g.twin.setValue(g.twin.value() + 1.0)
        if "t_window_s" not in G.adjusted_parameters(g.config()):
            raise AssertionError("el ajuste de un parámetro de la especie no se registra")
        g._apply_preset()
        g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[2].id}"))
        g.qrs()
        g.twave()
        rows = win.project.results["ecg"]["filas"]
        k = next((i for i, r in enumerate(rows) if (r.get("TQ") or {}).get("valor") is not None), None)
        if k is None:
            raise AssertionError("ningún latido con TQ")
        capas = {p["capa"] for p in win.overlay_for("ecg", k)[1]}
        if "ecg_tq" not in capas:
            raise AssertionError("TQ no se dibuja")
        dlg = win.export_center("ecg")
        dlg.anon.setChecked(True)
        dlg.fmt.setCurrentIndex(dlg.fmt.findData("csv"))
        f = dlg.export(os.path.join(work, "autoprueba_n04_anon.csv"))
        dlg.close()
        if not f or rec.name in open(f[0], encoding="utf-8-sig").read():
            raise AssertionError("exportación anonimizada")
        return {"latido_con_TQ": k + 1, "TQ_ms": rows[k]["TQ"]["valor"], "csv_anonimizado": f[0]}

    def ecg_human_n05():
        # sin tocar el panel (los pasos siguientes guardan y exportan su estado)
        from .analysis import ecg as G
        from .analysis import review as RV
        from .io import importers as I
        from .synthetic.generators import synthetic_ecg
        if G.ECGConfig.from_preset("humano").t_method() != "trapecio" or G.ECGConfig.from_preset("rata").t_method() != "tangente":
            raise AssertionError("método de fin de T por especie")
        if win.ecg.fidm.findData("tangente") < 0:
            raise AssertionError("falta el selector de método")
        _, y, _ = synthetic_ecg(fs=1000.0, duration=6, hr_bpm=72, species="humano", noise_sd=0.002)
        cfg = G.ECGConfig.from_preset("humano")
        idx = G.detect_r_peaks(y, 1000.0, 0.0, cfg)["indices"]
        t = [r for r in G.t_wave_assisted(y, 1000.0, 0.0, idx, cfg) if r["T_fin"] is not None]
        if len(t) < idx.size - 1 or any(r.get("metodo_fin") != "trapecio" for r in t):
            raise AssertionError("onda T humana por el trapecio")
        if RV.derived_state({"QT": {"valor": 1.0, "estado": "pendiente_revision"}, "marcadores_corregidos": "T_fin"},
                            None) != RV.CORREGIDO:
            raise AssertionError("estado corregido")
        bad = os.path.join(work, "autoprueba_danado.xlsx")
        with open(bad, "wb") as fh:
            fh.write(b"no es un libro")
        try:
            I.import_file(bad)
            raise AssertionError("aceptó un XLSX dañado")
        except I.ImportErrorEF:
            pass
        return {"latidos_T": len(t), "fin_T_medio_tras_R_ms": float(np.mean([(r["T_fin"] - r["R_idx"] / 1000.0) * 1000
                                                                             for r in t]))}

    def integridad_m01():
        # M01: tabla de procedencia alineada en el informe seudonimizado (B1) y respuestas superpuestas sin límites
        # inventados (E2)
        import re as _re
        from .analysis import evoked as _E
        from .io.report import build_report
        html_txt = build_report(win.project, anonymize=True)
        i = html_txt.find("<h2>Registros y procedencia</h2>")
        tbl = html_txt[i:html_txt.find("</table>", i)]
        counts = {len(_re.findall(r"<t[hd][ >]", row)) for row in tbl.split("<tr>")[1:]}
        if len(counts) != 1:
            raise AssertionError(f"tabla de procedencia desalineada: {counts}")
        cfg = _E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)
        notes = _E.overlap_notes([0.1, 0.108, 0.3], cfg)
        if not (notes[0] and notes[1] and not notes[2]):
            raise AssertionError("solapamiento de respuestas")
        return {"celdas_por_fila": counts.pop(), "solapamiento": notes[:2]}

    def candidata_m02():
        # M02: lote con especie exigida por defecto (A2), bandeja con todas las incidencias (A3), corrección manual
        # conservada en respuestas superpuestas (A1), informe breve en PDF (F1) y símbolo nuevo en el ejecutable
        import inspect as _inspect
        from .analysis import evoked as _E
        from .gui import automation as _AU
        from .gui.review_tray import PAGE as _PAGE, ReviewTrayModel as _Tray
        if _inspect.signature(_AU.run_batch).parameters["species_mode"].default != "exigir":
            raise AssertionError("el lote no exige especie por defecto")
        tray = _Tray([{"tipo": "RR atípico", "canal": "ECG", "t": 0.1 * k} for k in range(2000)])
        if tray.total() != 2000 or tray.rowCount() != _PAGE:
            raise AssertionError("bandeja de revisión")
        cfg = _E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)
        row = {"inicio_respuesta": {"valor": 1.5, "unidad": "ms", "estado": "corregida_manual", "nota": ""},
               "fin_respuesta": {"valor": 6.5, "unidad": "ms", "estado": "corregida_manual", "nota": ""}}
        _E.mark_overlaps([row, {}], [0.1, 0.108], cfg)
        if row["inicio_respuesta"]["valor"] != 1.5:
            raise AssertionError("se borró una corrección manual")
        pdf = win.export_brief_report(os.path.join(work, "autoprueba_breve.pdf"), anonymize=True)
        with open(pdf, "rb") as fh:
            if not fh.read(5).startswith(b"%PDF"):
                raise AssertionError("informe breve en PDF")
        from . import resource_path as _rp
        with open(_rp("senalidor.svg"), encoding="utf-8") as fh:
            if "M02" not in fh.read():
                raise AssertionError("símbolo de M02 ausente")
        return {"bandeja": tray.total(), "informe_breve": os.path.basename(pdf)}

    def candidata_m03():
        # M03: lectura estricta (módulo y cálculo), PDF vectorial y paquete de publicación, proyecto dañado con
        # error claro y registro de errores sin rutas personales
        import zipfile as _zip
        from .analysis import strict_reading as _SR
        from .core.log_privacy import redact as _redact
        rows = [{"t_R": {"valor": 1.0}, "QT": {"valor": 400.0, "unidad": "ms"}},
                {"t_R": {"valor": 2.0}, "QT": {"valor": 600.0, "unidad": "ms"}}]
        st = {1.0: {"QRS_inicio": "coincide", "T_fin": "coincide"}, 2.0: {"QRS_inicio": "coincide", "T_fin": "discrepa"}}
        qt = _SR.strict_summary(rows, st)["intervalos"]["QT"]
        if not (qt["n_estricto"] == 1 and qt["media"] == 400.0):
            raise AssertionError("lectura estricta")
        pk = win.export_publication_package(os.path.join(work, "paquete_publicacion"), anonymize=True)
        need = {os.path.join("figuras", "figura.pdf"), os.path.join("figuras", "figura.svg"), "procedencia.json"}
        if not need <= set(pk["archivos"]):
            raise AssertionError("paquete de publicación incompleto")
        with open(os.path.join(work, "paquete_publicacion", "figuras", "figura.pdf"), "rb") as fh:
            if b"/Subtype /Image" in fh.read():
                raise AssertionError("el PDF de la figura no es vectorial")
        bad = os.path.join(work, "danado.efproj")
        with _zip.ZipFile(bad, "w") as z:
            z.writestr("manifest.json", "{roto")
        try:
            P.load_project(bad)
            raise AssertionError("un proyecto dañado se abrió")
        except P.ProjectFileError:
            pass
        if "fulano" in _redact(r"C:\Users\fulano\x\Paciente Uno.txt", r"C:\Users\fulano"):
            raise AssertionError("registro de errores con ruta personal")
        return {"paquete": len(pk["archivos"]), "lectura_estricta_QT_n": qt["n_estricto"]}

    def candidata_l01():
        # L01: compilación identificada, barra de contexto, disponibilidad con n, figuras e informe seudonimizado
        import sys as _sys
        from .analysis import availability as AV
        from .buildinfo import build_info, version_label
        from .io.report import build_report
        lab = version_label()
        bi = build_info()
        from .buildinfo import CANDIDATE
        if CANDIDATE not in lab:
            raise AssertionError(f"versión visible sin candidata: {lab}")
        if getattr(_sys, "frozen", False) and (bi.get("origen") != "ejecutable" or len(bi.get("commit") or "") != 40):
            raise AssertionError("el ejecutable no lleva el sello de compilación")
        win.context_bar.refresh()
        if "Versión" not in win.context_bar.toolTip():
            raise AssertionError("barra de contexto")
        rows = win.project.results["ecg"]["filas"]
        st, disp = AV.summary_stats(rows), AV.availability(rows)
        if st["RR"]["n"] != disp["RR"]["con_valor_incluidos"]:
            raise AssertionError("n de RR incoherente")
        svg = os.path.join(work, "autoprueba_figura.svg")
        win.view.export_svg(svg)
        t = open(svg, encoding="utf-8").read()
        if "<image" in t or not ("<polyline" in t or "<path" in t):
            raise AssertionError("el SVG no es vectorial")
        png = os.path.join(work, "autoprueba_figura_300ppp.png")
        win.view.export_png(png, 2008, 300)
        html = build_report(win.project, anonymize=True)
        if win.current_recording().name in html:
            raise AssertionError("informe seudonimizado con el nombre del registro")
        return {"version": lab, "origen": bi.get("origen"), "commit": bi.get("commit"), "svg_bytes": len(t),
                "png_bytes": os.path.getsize(png)}

    def reopen():
        q = P.load_project(proj)
        a = win.project.recordings[0].channels[1].data
        b = q.recordings[0].channels[1].data
        if not np.array_equal(np.asarray(a), np.asarray(b)):
            raise AssertionError("los datos reabiertos no coinciden")
        return {"registros": len(q.recordings), "derivados": len(q.derived)}

    def candidata_u01():
        # U01: alcance de exportación (registro quitado/excluido), HRV con caso canónico y verificación de firmas
        # con la criptografía de Windows (vector de RFC 6979)
        from .analysis import hrv as _H
        from .core import scope as _S
        from .core.model import Channel, Project, Recording
        recs = [Recording(f"r{k}", f"R{k}", 1000.0, 0.0, [Channel(f"c{k}", "ECG", "mV", np.zeros(10), "ecg")])
                for k in (1, 2)]
        res = {"ecg_por_registro": {"r1|ECG": {"recording_id": "r1"}, "r2|ECG": {"recording_id": "r2"}}}
        p = Project(recordings=recs, results=res)
        _S.set_excluded(p.results, "r1", True)
        if list(_S.scoped_project(p).results["ecg_por_registro"]) != ["r2|ECG"]:
            raise AssertionError("alcance de exportación")
        _S.purge_recording(p.results, "r2")
        if "r2|ECG" in p.results["ecg_por_registro"]:
            raise AssertionError("purga de resultados")
        h = _H.analyze([0.0, 0.200, 0.406, 0.611, 0.811, 1.017], fs=1000.0, species="rata",
                       policy=_H.HRVPolicy(min_nn_sdnn=2, min_pairs_rmssd=1))
        if not (h["NNx"]["NN5"]["NNx"] == 2 and h["NNx"]["NN5"]["pNNx_pct"] == 50.0):
            raise AssertionError("HRV: caso canónico NN5")
        from .update import cng as _cng
        ok = None
        if _cng.available():
            pub = bytes.fromhex("60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6"
                                "7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299")
            sig = bytes.fromhex("EFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716"
                                "F7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8")
            ok = _cng.verify(pub, b"sample", sig) and not _cng.verify(pub, b"samplf", sig)
            if not ok:
                raise AssertionError("verificación de firmas (RFC 6979)")
        return {"pNN5": h["NNx"]["NN5"]["pNNx_pct"], "firma_rfc6979": ok}

    def candidata_r1():
        # R1: la candidata no lleva claves de confianza (actualizador desactivado), el gancho de prueba es inerte y
        # el título heredado de un registro quitado (bitácora) no pasa a las salidas
        from .core import scope as _S
        from .core.model import Channel, LogEntry, Project, Recording
        from .update import trust as _T
        if _T.trusted_keys() or _T.is_test_build():
            raise AssertionError("la candidata lleva claves de confianza o es una compilación de prueba")
        rec = Recording("rk", "R_conservado", 1000.0, 0.0, [Channel("ck", "ECG", "mV", np.zeros(10), "ecg")])
        p = Project(name="R_quitado", recordings=[rec],
                    log=[LogEntry("t", "quitar_registro", {"recording_id": "rq", "name": "R_quitado"})])
        if _S.scoped_project(p).name != "R_conservado":
            raise AssertionError("título heredado de un registro quitado")
        return {"claves_de_confianza": 0, "titulo": "corregido"}

    def candidata_p01():
        # P01 (piloto de laboratorio): tres especies con umbrales NNx por defecto, nombres duplicados con un registro
        # excluido y otro quitado (0 fugas en CSV/XLSX/HTML; los PDF quedan en p01_salidas para leerlos desde fuera,
        # porque QtPdf no viaja en el ejecutable), HRV sin pares = no evaluable, cambio de especie invalidado,
        # correcciones D1–D3 y actualizador sin servicio. Otra ventana: no toca el proyecto de los pasos anteriores.
        import openpyxl as _ox
        from .analysis import ecg as _G
        from .analysis import hrv as _H
        from .buildinfo import CANDIDATE
        from .core.scope import excluded_ids
        from .gui.main_window import MainWindow
        from .gui.updates import load_config
        from .io.atomic import _make_tmpdir
        from .io.export import summary_label
        if CANDIDATE not in ("P01", "P02", "P02-R1", "S100", "E101"):  # las posteriores: regresión de P01
            raise AssertionError(f"candidata {CANDIDATE}")
        if load_config() is not None:
            raise AssertionError("el actualizador tiene configuración activa")
        out_dir = os.path.join(work, "p01_salidas")
        os.makedirs(out_dir, exist_ok=True)
        marks = {"A": "ZQXALFAP01", "B": "ZQXBETAP01", "C": "ZQXGAMMAP01"}
        plan_r = (("A", "rata", 330.0, "Registro_P01"), ("B", "raton", 560.0, "Registro_P01"),
                  ("C", "humano", 70.0, "Registro_C_P01"))
        w2 = MainWindow()
        info = {}
        try:
            ids, umbrales = {}, {}
            for k, (tag, sp, hr, name) in enumerate(plan_r):
                t_, y_, _ = synthetic_ecg(fs=2000.0, duration=12.0, hr_bpm=hr, species=sp, noise_sd=0.005, seed=k + 1,
                                          rr_jitter_ms=2.0)
                p_ = os.path.join(work, f"SINTETICO_p01_{tag}.txt")
                write_labchart_txt(p_, t_, {f"ECG_{marks[tag]}": y_}, {f"ECG_{marks[tag]}": "mV"}, 2000.0)
                recs = I.import_file(p_)
                recs[0].name = name
                recs[0].experiment.update(especie=sp, animal_id=f"ANIMAL_{marks[tag]}")
                w2.add_recordings(recs)
                ids[tag] = recs[0].id
                w2.auto_analyze(show=False, ask_species=False)
                r_ = [v for v in w2.project.results["ecg_por_registro"].values() if v["recording_id"] == recs[0].id]
                umbrales[sp] = r_[0]["hrv"]["umbrales_ms"]
            if umbrales != {"rata": [5.0, 10.0], "raton": [5.0, 6.0], "humano": [50.0, 20.0]}:
                raise AssertionError(f"umbrales NNx por especie: {umbrales}")
            w2.rec_id = ids["B"]
            w2.refresh_all()
            w2.set_recording_in_outputs(ids["A"], False)
            w2.remove_recording(ids["C"])
            files = []
            files += w2.write_measurements(os.path.join(out_dir, "mediciones.xlsx"), w2.measurement_tables()) or []
            files += w2.write_measurements(os.path.join(out_dir, "mediciones.csv"), w2.measurement_tables()) or []
            for name_, kw in (("informe.html", {}), ("informe.pdf", {}), ("breve.pdf", {"modality": "breve"}),
                              ("seudonimizado.pdf", {"anonymize": True})):
                files.append(w2.export_report(os.path.join(out_dir, name_), **{"anonymize": False, **kw}))
            leaks = {}
            for f in files:
                if f.endswith(".pdf"):
                    continue
                if f.endswith(".xlsx"):
                    wb = _ox.load_workbook(f, read_only=True)
                    txt = "\n".join(" | ".join(str(c) for c in row if c is not None)
                                    for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
                    wb.close()
                else:
                    txt = open(f, encoding="utf-8-sig", errors="replace").read()
                lines = [ln for ln in txt.splitlines() if "registros_excluidos_del_informe" not in ln
                         and "excluido de informes y exportaciones" not in ln]
                hit = [m for m in (marks["A"], marks["C"], ids["A"], ids["C"]) if m in "\n".join(lines)]
                if hit:
                    leaks[os.path.basename(f)] = hit
            if leaks:
                raise AssertionError(f"fugas de registros excluidos o quitados: {leaks}")
            if ids["A"] not in excluded_ids(w2.project.results):
                raise AssertionError("la exclusión no se conservó")
            info.update(archivos=len(files), pdf=[os.path.basename(f) for f in files if f.endswith(".pdf")],
                        marcas_prohibidas=[marks["A"], marks["C"]], ids_prohibidos=[ids["A"], ids["C"]])
            # cambio de especie: los resultados anteriores quedan invalidados, no reetiquetados
            w2.edit_experiment(ids["B"], {**dict(w2.project.recording(ids["B"]).experiment), "especie": "rata"})
            rows_ = w2.measurement_tables().get("ecg") or []
            if not rows_ or not all(str(r.get("estado_resultado", "")).startswith("INVALIDADO") for r in rows_):
                raise AssertionError("cambio de especie sin invalidar los resultados")
        finally:
            w2.project.dirty = False
            w2.close()
        h0 = _H.analyze([0.0, 0.8], fs=1000.0, species="humano")
        if h0["NNx"]["NN50"]["pNNx_pct"] is not None:
            raise AssertionError("pNN50 sin pares debe ser no evaluable")
        if "todos los RR" not in summary_label("ECG X · rmssd_ms"):
            raise AssertionError("D1: rótulo de RMSSD de todos los RR")
        try:
            _make_tmpdir(os.path.join(work, "no_existe_p01"))
            raise AssertionError("D2: carpeta inexistente aceptada")
        except FileNotFoundError:
            pass
        x_ = np.random.default_rng(3).normal(0, 0.005, 40000)
        det_ = _G.detect_r_peaks(x_, 2000.0, 0.0, _G.ECGConfig(preset="rata"))
        if not any("coherentes" in a for a in _G.r_placement_review(x_, 2000.0, det_["indices"],
                                                                    det_["polaridad"])["global"]):
            raise AssertionError("D3: ruido puro sin aviso de revisión")
        info.update(umbrales_por_especie=umbrales, pNN50_sin_pares=None, actualizador="sin servicio")
        return info

    def candidata_p02():
        # P02 (G1): con varios registros, «Resultados ECG», su resumen y la barra de contexto muestran el resultado
        # del registro y canal activos. A y B con el MISMO nombre; solo A calculado → B vacío y «sin calcular»;
        # luego B calculado; alternar A→B→A→B sin recalcular; exportación por registro_id. Otra ventana.
        from .buildinfo import CANDIDATE
        from .gui.context_bar import context_items
        from .gui.main_window import MainWindow
        if CANDIDATE not in ("P02", "P02-R1", "S100", "E101"):  # las posteriores conservan este paso como regresión
            raise AssertionError(f"candidata {CANDIDATE}")
        w3 = MainWindow()
        info = {}
        try:
            ids = {}
            for k, (tag, hr) in enumerate((("A", 300.0), ("B", 420.0))):
                t_, y_, _ = synthetic_ecg(fs=1000.0, duration=10.0, hr_bpm=hr, species="rata", noise_sd=0.005,
                                          seed=k + 11)
                p_ = os.path.join(work, f"SINTETICO_p02_{tag}.txt")
                write_labchart_txt(p_, t_, {"ECG": y_}, {"ECG": "mV"}, 1000.0)
                recs = I.import_file(p_)
                recs[0].name = "Registro_P02"  # mismo nombre visible: se distinguen por id
                recs[0].experiment.update(especie="rata")
                w3.add_recordings(recs)
                ids[tag] = recs[0].id

            def go(tag):
                w3.rec_id = ids[tag]
                w3.refresh_all(reset_view=True)
                bar = {a: b for a, b, _ in context_items(w3)}
                return w3.tbl_ecg.model_.rowCount(), bar.get("ECG", ""), w3.sum_ecg.text()

            go("A")
            w3.ecg.detect()
            w3.ecg.compute(silent=True)
            n_a = w3.tbl_ecg.model_.rowCount()
            n_b_vacio, bar_b, txt_b = go("B")
            if n_a < 10 or n_b_vacio != 0 or not bar_b.startswith("sin calcular") or "sin calcular" not in txt_b:
                raise AssertionError(f"B sin calcular muestra otro registro: filas {n_b_vacio}, barra «{bar_b}»")
            w3.ecg.detect()
            w3.ecg.compute(silent=True)
            n_b = w3.tbl_ecg.model_.rowCount()
            if n_b == n_a:
                raise AssertionError("A y B deberían tener distinto número de latidos")
            n_calc = sum(1 for e in w3.project.log if e.action == "calcular_ecg")
            seq = []
            for tag, n in (("A", n_a), ("B", n_b), ("A", n_a), ("B", n_b)):
                rows, bar, _ = go(tag)
                act = w3.active_result("ecg")
                if rows != n or act is None or act.get("recording_id") != ids[tag] or bar not in ("al día", "calculado"):
                    raise AssertionError(f"alternar {tag}: filas {rows} (esperadas {n}), barra «{bar}»")
                seq.append(rows)
            if sum(1 for e in w3.project.log if e.action == "calcular_ecg") != n_calc:
                raise AssertionError("cambiar de registro recalculó")
            by = {}
            for r in w3.measurement_tables().get("ecg") or []:
                by[r["registro_id"]] = by.get(r["registro_id"], 0) + 1
            if by != {ids["A"]: n_a, ids["B"]: n_b}:
                raise AssertionError(f"exportación por registro: {by}")
            info.update(filas_A=n_a, filas_B=n_b, secuencia=seq, B_sin_calcular=bar_b, export_por_id=list(by.values()))
        finally:
            w3.project.dirty = False
            w3.close()
        return info

    def candidata_p02r1():
        # P02-R1: (PRIV) las salidas no llevan la carpeta de origen ni la del proyecto (la de trabajo de la autoprueba
        # contiene el nombre de la cuenta de Windows); nombre de archivo, SHA-256 e id sí. (FIG) dos registros con el
        # MISMO nombre: la figura representativa es la del registro activo (A), aunque el último cálculo sea de B. Los
        # PDF quedan en p02r1_salidas para leerlos desde fuera (QtPdf no viaja en el ejecutable). Otra ventana.
        import re as _re
        import zipfile as _zf
        from .buildinfo import CANDIDATE
        from .gui.main_window import MainWindow
        if CANDIDATE not in ("P02-R1", "S100", "E101"):  # las posteriores conservan este paso como regresión
            raise AssertionError(f"candidata {CANDIDATE}")
        priv = os.path.join(work, "Carpeta_Privada_ZQXR1")
        out_dir = os.path.join(work, "p02r1_salidas")
        os.makedirs(priv, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        w4 = MainWindow()
        info = {}
        try:
            ids = {}
            for k, (tag, hr) in enumerate((("A", 310.0), ("B", 430.0))):
                t_, y_, _ = synthetic_ecg(fs=1000.0, duration=10.0, hr_bpm=hr, species="rata", noise_sd=0.005,
                                          seed=k + 21)
                p_ = os.path.join(priv, f"SINTETICO_p02r1_{tag}.txt")
                write_labchart_txt(p_, t_, {"ECG": y_}, {"ECG": "mV"}, 1000.0)
                recs = I.import_file(p_)
                recs[0].name = "Registro_P02R1"  # mismo nombre visible
                recs[0].experiment.update(especie="rata")
                w4.add_recordings(recs)
                ids[tag] = recs[0].id
                w4.rec_id = recs[0].id
                w4.refresh_all(reset_view=True)
                w4.ecg.detect()
                w4.ecg.compute(silent=True)
            w4.project.path = os.path.join(priv, "proyecto_p02r1.efproj")
            if not w4.save_project():
                raise AssertionError("no se guardó el proyecto")
            w4.rec_id = ids["A"]  # último cálculo: B; activo: A
            w4.refresh_all(reset_view=True)
            files = {}
            for name, anon, mod in (("completo.html", False, "completo"), ("completo.pdf", False, "completo"),
                                    ("breve.pdf", False, "breve"), ("seudonimizado.pdf", True, "completo"),
                                    ("seudonimizado.html", True, "completo")):
                files[name] = w4.export_report(os.path.join(out_dir, name), anonymize=anon, modality=mod)
            tabs = w4.measurement_tables()
            files["mediciones.xlsx"] = w4.write_measurements(os.path.join(out_dir, "mediciones.xlsx"), dict(tabs))[0]
            csvs = w4.write_measurements(os.path.join(out_dir, "mediciones.csv"), dict(tabs))
            needles = ("Carpeta_Privada_ZQXR1", work, work.replace("\\", "/"), work.replace("\\", "\\\\"))
            leaks = {}
            for f in [files["completo.html"], files["seudonimizado.html"], files["mediciones.xlsx"]] + list(csvs):
                if f.endswith(".xlsx"):
                    with _zf.ZipFile(f) as z:
                        txt = "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist()
                                        if n.endswith((".xml", ".rels")))
                else:
                    txt = open(f, encoding="utf-8", errors="replace").read()
                hit = [n for n in needles if n and n in txt]
                if hit:
                    leaks[os.path.basename(f)] = len(hit)
            if leaks:
                raise AssertionError(f"carpeta local en salidas: {leaks}")
            html_ = open(files["completo.html"], encoding="utf-8").read()
            if not all(i in html_ for i in ids.values()) or "SINTETICO_p02r1_A.txt" not in html_:
                raise AssertionError("el informe completo no identifica cada registro (id y nombre de archivo)")
            caps = _re.findall(r'<img alt="evento"[^>]*>\s*<p><small>(.*?)</small></p>', html_, flags=_re.S)
            if len(caps) != 1 or ids["A"] not in caps[0] or ids["B"] in caps[0]:
                raise AssertionError(f"figura representativa no es la del registro activo: {caps}")
            imgs = len(_re.findall(rb"/Subtype\s*/Image", open(files["completo.pdf"], "rb").read()))
            if imgs < 2:
                raise AssertionError(f"PDF completo con {imgs} imágenes (se esperan la figura y el latido)")
            info.update(ids=list(ids.values()), salidas=sorted(os.path.basename(f) for f in
                                                                list(files.values()) + list(csvs)),
                        imagenes_pdf=imgs, figura=caps[0][:60], fugas=0)
        finally:
            w4.project.dirty = False
            w4.close()
        return info

    def candidata_s100():
        # S100 (1.0.0): dos registros con el MISMO nombre (A: ECG de rata limpio; B: ECG + presión arterial), B
        # activo. Exportación guiada del registro actual y de una selección (por id, nunca por nombre ni por el
        # primer archivo); calidad del ECG; ruido puro sin RR «automático»; presión pulso a pulso en mmHg;
        # comparación manual por sujeto; diez espacios. Salidas en s100_salidas para leerlas desde fuera.
        import numpy as _np
        import openpyxl as _ox
        from .buildinfo import CANDIDATE
        from .core.selection import ExportSelection
        from .gui.export_engine import run_export
        from .gui.main_window import MainWindow
        from .io import importers as _I
        from .synthetic import bp_signals as _B
        from .synthetic import difficult_ecg as _D
        from .synthetic.generators import synthetic_ecg as _ecg
        from .synthetic.generators import write_labchart_txt as _w
        if CANDIDATE not in ("S100", "E101"):
            raise AssertionError(f"candidata {CANDIDATE}")
        out_dir = os.path.join(work, "s100_salidas")
        os.makedirs(out_dir, exist_ok=True)
        w5 = MainWindow()
        info = {}
        try:
            fs = 1000.0
            ids = {}
            g = _B.generate("limpio", "rata", 31, duration=8.0)
            for tag, hr, with_bp in (("A", 330.0, False), ("B", 360.0, True)):
                _, e, _ = _ecg(fs=fs, duration=8.0, hr_bpm=hr, species="rata", noise_sd=0.005, seed=40 + len(ids))
                ch, un = {"ECG": e}, {"ECG": "mV"}
                if with_bp:
                    ch["Presion arterial"] = _np.interp(_np.arange(e.size) / fs, g["t"], g["p"])
                    un["Presion arterial"] = "mmHg"
                p = os.path.join(work, f"SINTETICO_s100_{tag}.txt")
                _w(p, _np.arange(e.size) / fs, ch, un, fs)
                rec = _I.import_file(p)[0]
                rec.name = "RATA_HOMONIMA"
                rec.experiment.update(especie="rata", animal_id=f"ANIMAL_{tag}")
                w5.add_recordings([rec])
                ids[tag] = rec.id
                w5.rec_id = rec.id
                w5.refresh_all(reset_view=True)
                w5.ecg.preset.setCurrentIndex(w5.ecg.preset.findData("rata"))
                w5.ecg.sig.setCurrentIndex(w5.ecg.sig.findData(f"orig:{rec.channels[0].id}"))
                w5.ecg.detect()
                w5.ecg.compute(silent=True)
                q = (w5.active_result("ecg") or {}).get("calidad_ecg") or {}
                if q.get("calidad") not in ("Buena", "Aceptable"):
                    raise AssertionError(f"calidad del ECG limpio de {tag}: {q.get('calidad')}")
                if with_bp:
                    w5.pressure.refresh_channels()
                    w5.pressure.sig.setCurrentIndex(w5.pressure.sig.findData(f"orig:{rec.channels[1].id}"))
                    bp = w5.pressure.analyze(species="rata", ptype="arterial")
                    s = bp["resumen"]
                    if s.get("unidad") != "mmHg" or not s.get("n_validos") or s["n_validos"] < 0.9 * s["n_pulsos"] - 1:
                        raise AssertionError(f"presión: {s.get('unidad')} {s.get('n_validos')}/{s.get('n_pulsos')}")
                    info["presion_PAS_media"] = round(s["PAS_media"], 1)
            # B activo: «registro actual» exporta B y nunca A (mismo nombre)
            res = run_export(w5, ExportSelection(mode="actual"), ["xlsx", "csv", "html"], out_dir, "actual_B")
            if res["errores"]:
                raise AssertionError(f"exportación: {res['errores']}")
            wb = _ox.load_workbook(next(f for f in res["archivos"] if f.endswith(".xlsx")))
            txt = "\n".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)
            if ids["B"] not in txt or ids["A"] in txt:
                raise AssertionError("la exportación del registro actual mezcla registros")
            for s_ in ("RESUMEN", "REGISTROS", "ECG", "HRV", "PRESION_ARTERIAL", "CALIDAD_SEÑAL", "LEYENDA"):
                if s_ not in wb.sheetnames:
                    raise AssertionError(f"falta la hoja {s_}")
            sel = run_export(w5, ExportSelection(mode="seleccionados", recording_ids=(ids["A"],)), ["xlsx"], out_dir,
                             "seleccion_A")
            wb2 = _ox.load_workbook(sel["archivos"][0])
            txt2 = "\n".join(str(c.value) for ws in wb2.worksheets for row in ws.iter_rows() for c in row if c.value)
            if ids["A"] not in txt2 or ids["B"] in txt2:
                raise AssertionError("la exportación de la selección mezcla registros")
            # ruido puro: ningún RR se entrega como automático
            rn = _D.generate("ruido_blanco_extremo", "rata", 33, duration=8.0)
            pn = os.path.join(work, "SINTETICO_s100_ruido.txt")
            _w(pn, rn["t"], {"ECG": rn["x"]}, {"ECG": "mV"}, rn["fs"])
            recn = _I.import_file(pn)[0]
            recn.experiment["especie"] = "rata"
            w5.add_recordings([recn])
            w5.rec_id = recn.id
            w5.refresh_all(reset_view=True)
            w5.ecg.preset.setCurrentIndex(w5.ecg.preset.findData("rata"))
            w5.ecg.detect()
            w5.ecg.compute(silent=True)
            rr = w5.active_result("ecg") or {}
            if (rr.get("calidad_ecg") or {}).get("calidad") != "No evaluable" or any(
                    f["RR"]["estado"] == "automatica" and f["RR"]["valor"] is not None and not f.get("excluido")
                    for f in rr.get("filas") or []):
                raise AssertionError("ruido puro con RR automáticos o sin calidad «No evaluable»")
            # comparación por sujeto
            rows = w5.comparison.add_rows([ids["A"], ids["B"]], ["RR"])
            for r in rows:
                r["manual"] = (r["programa"] or 0.0) - 1.0
            w5.comparison._set_rows(rows)
            st = w5.comparison.compute()
            if not st or st[0]["n_sujetos"] != 2:
                raise AssertionError("comparación por sujeto")
            labels = [a.text() for a in w5.nav.actions()]
            if len(labels) != 11 or labels[0] != "Datos" or labels[-1] != "Ayuda" or "Estadística" not in labels:
                raise AssertionError(f"navegación: {labels}")
            info.update(ids=list(ids.values()), salidas=sorted(os.path.basename(f) for f in
                                                                res["archivos"] + sel["archivos"]),
                        resumen_exportacion=res["resumen"], comparacion_sesgo=round(st[0]["sesgo_por_sujeto"], 3))
        finally:
            w5.project.dirty = False
            w5.close()
        return info

    def candidata_e101():
        # E101 (1.0.1): corregir un R del canal 1 con el panel en el canal 2 solo cambia el canal 1; deshacer lo
        # restaura; el informe integrado (PDF y HTML) contiene exactamente el registro elegido.
        import numpy as _np
        from .gui.main_window import MainWindow
        from .io import importers as _I
        from .gui import integrated_report as _IR
        from .synthetic.generators import synthetic_ecg as _ecg
        from .synthetic.generators import write_labchart_txt as _w
        out_dir = os.path.join(work, "e101_salidas")
        os.makedirs(out_dir, exist_ok=True)
        w6 = MainWindow()
        try:
            ids = []
            for tag in ("A", "B"):
                _, e, _ = _ecg(fs=1000.0, duration=8.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=61)
                t = _np.arange(e.size) / 1000.0
                bp = 95 + 18 * (1 + _np.sin(2 * _np.pi * 5.5 * t - _np.pi / 2))
                p = os.path.join(work, f"SINTETICO_e101_{tag}.txt")
                _w(p, t, {"ECG": e, "ECG2": 0.5 * e, "Presion": bp}, {"ECG": "mV", "ECG2": "mV", "Presion": "mmHg"}, 1000.0)
                rec = _I.import_file(p)[0]
                rec.experiment.update(especie="rata", animal_id=f"ANIMAL_{tag}")
                w6.add_recordings([rec])
                ids.append(rec.id)
                w6.rec_id = rec.id
                w6.refresh_all(reset_view=True)
                w6.ecg.preset.setCurrentIndex(w6.ecg.preset.findData("rata"))
                for c in rec.channels[:2]:
                    w6.ecg.sig.setCurrentIndex(w6.ecg.sig.findData(f"orig:{c.id}"))
                    w6.ecg.detect()
                    w6.ecg.compute(silent=True)
                w6.pressure.refresh_channels()
                w6.pressure.sig.setCurrentIndex(w6.pressure.sig.findData(f"orig:{rec.channels[2].id}"))
                w6.pressure.analyze(species="rata", ptype="arterial")
            w6.ecg.auto.setChecked(True)
            a = w6.project.recording(ids[0])
            w6.rec_id = a.id
            w6.refresh_all()
            w6.ecg.sig.setCurrentIndex(w6.ecg.sig.findData(f"orig:{a.channels[1].id}"))
            tab = w6.project.results["ecg_por_registro"]
            k1 = next(k for k, v in tab.items() if v["recording_id"] == a.id and v["canal_id"] == a.channels[0].id)
            k2 = next(k for k, v in tab.items() if v["recording_id"] == a.id and v["canal_id"] == a.channels[1].id)
            r1, r2 = tab[k1], tab[k2]
            mk = next(m for m in w6.project.markers if m.recording_id == a.id and m.channel_id == a.channels[0].id
                      and m.kind == "R")
            t0 = mk.time
            w6._on_marker_moved(mk.id, t0 + 0.002)
            if tab[k2] is not r2 or tab[k1] is r1:
                raise AssertionError("la corrección no quedó limitada a su canal")
            w6.undo()
            if mk.time != t0:
                raise AssertionError("deshacer no restauró el marcador")
            opt = _IR.IntegratedOptions(recording_ids=[a.id])
            pdf, html_p = os.path.join(out_dir, "integrado.pdf"), os.path.join(out_dir, "integrado.html")
            man = _IR.write(w6.project, pdf, opt)
            _IR.write(w6.project, html_p, opt)
            with open(pdf, "rb") as fh:
                if not fh.read(5).startswith(b"%PDF"):
                    raise AssertionError("el PDF integrado no es válido")
            with open(html_p, encoding="utf-8") as fh:
                txt = fh.read()
            if a.id not in txt or ids[1] in txt or "ECG completo" not in txt or "Pulso mediano" not in txt:
                raise AssertionError("contenido del informe integrado")
            return {"figuras": man["figuras"], "registros": man["plan"]["registros"]}
        finally:
            w6.project.dirty = False
            w6.close()

    def candidata_120():
        """1.2.0: estadística tipo Prism (valores frente a statsmodels, figuras PNG/TIFF/SVG/PDF) y marcador manual
        que entra en la medición en un proyecto con resultados de versiones anteriores (caso de Isac)."""
        from .analysis import stats as ST
        from .gui.main_window import MainWindow
        out_dir = os.path.join(work, "candidata_120")
        os.makedirs(out_dir, exist_ok=True)
        G = {"Control": [62.1, 58.4, 60.9, 65.2, 59.7, 61.3, 63.0], "B": [68.5, 71.2, 66.9, 73.4, 69.8, 70.1],
             "C": [64.0, 62.2, 66.8, 61.5, 65.9, 63.7, 67.1, 60.8]}
        r = ST.analyze_columns(G, "anova1", "tukey")
        p_cb = next(c.p for c in r.comparaciones if {c.a, c.b} == {"Control", "C"})
        if abs(r.estadistico - 22.822214452505502) > 1e-6 or abs(p_cb - 0.12076745187609594) > 1e-4:
            raise AssertionError(f"ANOVA/Tukey distintos de la referencia: F={r.estadistico}, p={p_cb}")
        try:  # 1.2.1: grupos sin variación: aviso claro, no una división entre cero
            ST.analyze_columns({"A": [1, 1, 1], "B": [2, 2, 2], "C": [3, 3, 3]}, "anova1")
            raise AssertionError("grupos sin variación no se avisaron")
        except ValueError:
            pass
        w7 = MainWindow()
        try:
            w7.set_workspace("estadistica")
            sp = w7.stats_page
            sp.set_columns(G)
            sp.analyze(show_errors=False)
            sizes = {}
            for ext in ("png", "tif", "svg", "pdf"):
                f = sp.export_figure(os.path.join(out_dir, f"figura.{ext}"))
                sizes[ext] = os.path.getsize(f)
                if sizes[ext] < 1000:
                    raise AssertionError(f"figura {ext} vacía")
            xl = sp.export_excel(os.path.join(out_dir, "estadistica.xlsx"))
            # QRS_fin a mano sobre un resultado sin umbrales NNx ni fórmula QTc (proyectos de 0.6 a 1.0)
            _, e, _ = synthetic_ecg(fs=1000.0, duration=40.0, hr_bpm=70, rr_jitter_ms=25, species="humano",
                                    noise_sd=0.01, seed=7)
            f = os.path.join(out_dir, "SINTETICO_ECG_HUMANO.txt")
            write_labchart_txt(f, np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
            rec = I.import_file(f)[0]
            rec.experiment.update(especie="humano")
            w7.add_recordings([rec])
            w7.rec_id = rec.id
            w7.refresh_all(reset_view=True)
            w7.auto_analyze(show=False, ask_species=False)
            res = next(iter(w7.project.results["ecg_por_registro"].values()))
            res["hrv"]["politica"].pop("thresholds_ms", None)
            res["resumen"].pop("QTc_formula", None)
            rows = res["filas"]
            i = next((k for k, row in enumerate(rows) if row["QRS"]["valor"] is None
                      and "QRS_fin" in str(row["QRS"].get("nota"))), None)
            if i is None:
                raise AssertionError("no hay latido sin QRS_fin para la prueba")
            t_r = sorted(m.time for m in w7.project.markers if m.kind == "R")[i]
            w7.set_marker_kind("QRS_fin", activate=True)
            w7._on_plot_clicked(t_r + 0.040, w7.view.traces[0].key)
            v = next(iter(w7.project.results["ecg_por_registro"].values()))["filas"][i]["QRS"]["valor"]
            if v is None:
                raise AssertionError("el QRS_fin añadido a mano no produjo medición")
            return {"F": r.estadistico, "figuras": sizes, "excel": os.path.basename(xl), "qrs_ms": v}
        finally:
            w7.project.dirty = False
            w7.close()

    plan = (("generar_txt_sintetico", make_txt), ("importar_txt", do_import), ("procesar", process),
            ("medir_evocados_y_ecg", measure), ("revision_y_exportacion_n03", review_and_export_n03),
            ("tq_especie_y_exportacion_n04", tq_species_export_n04), ("ecg_humano_n05", ecg_human_n05),
            ("candidata_l01", candidata_l01), ("integridad_m01", integridad_m01), ("candidata_m02", candidata_m02),
            ("candidata_m03", candidata_m03), ("candidata_u01", candidata_u01), ("candidata_r1", candidata_r1),
            ("candidata_p01", candidata_p01), ("candidata_p02", candidata_p02), ("candidata_p02r1", candidata_p02r1),
            ("candidata_s100", candidata_s100), ("candidata_e101", candidata_e101), ("candidata_120", candidata_120),
            ("guardar_proyecto", save), ("exportar", export), ("reabrir_proyecto", reopen))
    for name, fn in plan:
        if not step(name, fn):
            break
    win.project.dirty = False
    from .buildinfo import build_record
    rep = {"version": __version__, "compilacion": build_record(),
           "congelado": bool(getattr(__import__("sys"), "frozen", False)),
           "ejecutable": __import__("sys").executable, "segundos": round(time.time() - t_start, 2),
           "pasos": steps, "ok": all(s["ok"] for s in steps) and len(steps) == len(plan)}
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1, default=str)
    return rep


LOTE_AYUDA = """Uso: Senalidor.exe --lote ENTRADA [ENTRADA ...] --salida CARPETA [--perfil NOMBRE] [--diseno TABLA] [--resumen ARCHIVO.json] [--especie advertir|exigir]
ENTRADA: archivos TXT/CSV/XLSX o carpetas (sin subcarpetas). Perfil: nombre de un perfil integrado o de usuario.
--especie exigir (por defecto): no guarda ni exporta archivos con ECG sin especie confirmada (tabla de diseño, metadatos o perfil); quedan bloqueados con el motivo.
--especie advertir (modo exploratorio explícito): los analiza como procesamiento experimental y lo marca en cada archivo y en el informe.
Escribe en CARPETA un proyecto y un libro de mediciones por archivo, lote_resumen.xlsx y lote_informe.html."""


def batch_cli(argv) -> int:
    """Análisis automático por lotes sin ventana visible. Códigos de salida: 0 todo correcto, 1 algún archivo falló,
    2 argumentos inválidos."""
    import json
    args = {"--lote": [], "--salida": None, "--perfil": None, "--resumen": None, "--diseno": None, "--especie": None}
    cur = None
    for a in argv:
        if a in args:
            cur = a
            continue
        if cur == "--lote":
            args["--lote"].append(a)
        elif cur in args:
            args[cur] = a
            cur = None
    if not args["--lote"] or not args["--salida"] or args["--especie"] not in (None, "advertir", "exigir"):
        sys.stderr.write(LOTE_AYUDA + "\n") if sys.stderr else None
        return 2
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    from .analysis import profiles as PR
    from .gui import theme
    from .gui.automation import run_batch
    theme.apply(app, "claro")
    profile = None
    if args["--perfil"]:
        profile = next((p for p in PR.builtin_profiles() + PR.user_profiles() if p["nombre"] == args["--perfil"]), None)
        if profile is None:
            sys.stderr.write(f"Perfil desconocido: {args['--perfil']}\n") if sys.stderr else None
            return 2
    try:
        s = run_batch(args["--lote"], args["--salida"], profile, design=args["--diseno"],
                      species_mode=args["--especie"] or "exigir")
    except ValueError as e:
        sys.stderr.write(f"{e}\n") if sys.stderr else None
        return 2
    if args["--resumen"]:
        with open(args["--resumen"], "w", encoding="utf-8") as fh:
            json.dump(s, fh, ensure_ascii=False, indent=1, default=str)
    return 0 if s["archivos"] and all(a["ok"] for a in s["archivos"]) else 1


def install_qt_spanish(app):
    """Textos estándar de Qt en español: botones de los mensajes («Guardar», «Descartar», «Cancelar»),
    «Aceptar» de los diálogos y menús de edición. Sin el archivo de traducción, Qt los deja en inglés."""
    from PySide6 import QtCore
    import PySide6
    tr = QtCore.QTranslator(app)
    for d in (QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath),
              os.path.join(os.path.dirname(PySide6.__file__), "translations")):
        if d and tr.load(QtCore.QLocale(QtCore.QLocale.Language.Spanish), "qtbase", "_", d):
            app.installTranslator(tr)
            return tr
    return None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--lote" in argv:
        return batch_cli(argv)
    import pyqtgraph as pg
    from PySide6 import QtWidgets

    from . import APP_NAME
    from .gui.main_window import MainWindow

    pg.setConfigOptions(antialias=False, foreground="k", useOpenGL=False)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    install_qt_spanish(app)
    from .gui import theme
    from .gui.main_window import settings
    theme.apply(app, str(settings().value("tema", "claro")))
    app.setWindowIcon(theme.app_icon())
    splash = None
    if not os.environ.get("EF_SIN_PRESENTACION"):
        splash = QtWidgets.QSplashScreen(splash_pixmap())
        splash.show()
        app.processEvents()

    def excepthook(etype, value, tb):
        msg = "".join(traceback.format_exception(etype, value, tb))
        if sys.stderr:
            sys.stderr.write(msg)
        try:  # registro persistente para diagnóstico (pythonw no tiene consola)
            from datetime import datetime
            d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "efanalyzer")
            os.makedirs(d, exist_ok=True)
            from .core.log_privacy import redact  # M03: sin rutas personales ni nombres de archivos de datos
            with open(os.path.join(d, "errores.log"), "a", encoding="utf-8") as f:
                f.write(f"\n=== {datetime.now().isoformat(timespec='seconds')} ===\n{redact(msg)}")
        except Exception:
            pass
        try:
            # S100 (sección 38): un mensaje comprensible; el rastreo técnico solo va a errores.log
            from .core.errors import user_message
            QtWidgets.QMessageBox.critical(None, "No se pudo completar la operación",
                                           f"{user_message(value)}\n\nEl proyecto no se ha modificado en disco. El "
                                           "detalle técnico quedó en el archivo errores.log de la carpeta de datos de "
                                           "Señalidor.")
        except Exception:
            pass

    sys.excepthook = excepthook
    win = MainWindow()
    win.show()
    win.fit_to_screen()  # el tamaño inicial no cabe en pantallas bajas (p. ej., 1920×1080 al 125 %)
    if splash is not None:
        splash.finish(win)
    # Temporales de importaciones o cálculos interrumpidos (*.tmp) y exceso de caché: se limpian al
    # iniciar. Windows impide borrar lo que otra instancia tenga abierto, así que no hay riesgo.
    from PySide6 import QtCore as _QtCore

    def _clean_cache():
        try:
            from .io.project_io import prune_cache
            prune_cache()
        except Exception:
            pass
    _QtCore.QTimer.singleShot(1500, _clean_cache)
    if not argv and not os.environ.get("EF_AUTOCERRAR_MS") and not os.environ.get("EF_AUTOPRUEBA"):
        _QtCore.QTimer.singleShot(800, win.check_recoveries)
        if not argv:  # 1.1.1: la primera vez se ofrece el recorrido guiado (una sola vez; luego en Ayuda)
            _QtCore.QTimer.singleShot(1800, win.offer_first_tour)
    for a in argv:
        if a.lower().endswith(".efproj") and os.path.isfile(a):
            win.open_project(a)
        elif os.path.isfile(a):
            win.import_file(a)
    # Autoprueba del programa empaquetado: EF_AUTOPRUEBA=<informe.json> ejecuta un flujo completo
    # (importar TXT, procesar, medir, guardar, exportar, reabrir) en una carpeta de trabajo y cierra.
    auto_test = os.environ.get("EF_AUTOPRUEBA")
    if auto_test:
        from PySide6 import QtCore
        QtCore.QTimer.singleShot(500, lambda: (self_test(win, auto_test), app.quit()))
        return app.exec()
    # R1: ensayo del actualizador dentro del ejecutable real; solo hace algo en compilaciones de prueba
    upd_test = os.environ.get("EF_PRUEBA_ACTUALIZACION")
    if upd_test:
        from PySide6 import QtCore
        from .gui.updates import run_test_hook
        QtCore.QTimer.singleShot(500, lambda: (run_test_hook(win, upd_test), app.quit()))
        return app.exec()
    # Verificación de apertura: EF_AUTOCERRAR_MS cierra la ventana tras ese tiempo
    # (y EF_CAPTURA guarda una captura antes de cerrar).
    auto = os.environ.get("EF_AUTOCERRAR_MS")
    if auto:
        from PySide6 import QtCore

        def _close():
            cap = os.environ.get("EF_CAPTURA")
            if cap:
                win.grab().save(cap)
            win.project.dirty = False
            win.close()
        QtCore.QTimer.singleShot(int(auto), _close)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
