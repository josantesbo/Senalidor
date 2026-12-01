"""L01: candidata de laboratorio. Identificación de la compilación, especie visible, disponibilidad con su n,
trazabilidad automático → revisado, informe, exportaciones y figuras. Solo señales sintéticas.

Ninguna de estas pruebas cambia un algoritmo: comprueban que lo nuevo describe los mismos valores que ya se calculaban.
"""
import json
import os
import struct
import zipfile

import numpy as np
import pytest

from efanalyzer.analysis import auto as A
from efanalyzer.analysis import availability as AV
from efanalyzer.analysis import review_trace as RT
from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt

FS = 500.0


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _human(path, rr_ms=850.0, dur=30.0, p_amp=0.12, t_amp=0.3, spikes_every=0, seed=4):
    """ECG humano sintético; p_amp = 0 → sin onda P; spikes_every = k → artefacto agudo en el TP cada k latidos."""
    rng = np.random.default_rng(seed)
    w = dict(P=(-0.16, 0.02, p_amp), Q=(-0.03, 0.008, -0.15), R=(0.0, 0.010, 1.0), S=(0.03, 0.008, -0.25),
             T=(0.27, 0.04, t_amp))
    n = int(dur * FS)
    t = np.arange(n) / FS
    y = np.zeros(n)
    r_t, tr = [], 0.4
    while tr < dur - 0.6:
        r_t.append(tr)
        tr += rr_ms / 1000.0 + rng.normal(0, 0.012)
    for k, tr in enumerate(r_t):
        for _, (dt, sg, a) in w.items():
            if a:
                add_gaussian(y, FS, tr + dt, sg, a)
        if spikes_every and k % spikes_every == 0 and k + 1 < len(r_t):
            add_gaussian(y, FS, tr + 0.75 * (r_t[k + 1] - tr), 0.006, 1.1)
    y += rng.normal(0, 0.01, n)
    write_labchart_txt(str(path), t, {"Canal 1": y}, {"Canal 1": "mV"}, FS)
    return str(path)


def _load(win, path, especie=None):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(path))
    if especie:
        win.current_recording().experiment["especie"] = especie


def _propose_rat(monkeypatch):
    orig = A.classify_recording

    def fake(*a, **k):
        out = orig(*a, **k)
        for c in out:
            if c["funcion"] == A.ECG:
                c["datos"] = dict(c["datos"], preajuste="rata")
        return out
    monkeypatch.setattr(A, "classify_recording", fake)


# ------------------------------------------------------------------ versión y compilación
def test_version_nueva_e_identificador_de_compilacion():
    import efanalyzer
    from efanalyzer import buildinfo as B
    # M01: la candidata cambia de versión (0.7.0rc1, M01); no se reutilizan 0.6.0rc2 ni 0.6.0rc3
    assert efanalyzer.__version__ not in ("0.6.0rc2", "0.6.0rc3", "0.7.0rc1", "0.8.0a1", "0.8.0a2", "0.9.0a1")  # R1: 0.9.0a2
    lab = B.version_label()
    assert lab.startswith(f"{efanalyzer.__version__} ({B.CANDIDATE}, compilación ")
    rec = B.build_record()
    assert rec["version"] == efanalyzer.__version__ and rec["candidata"] == B.CANDIDATE
    assert rec["commit"] is None or len(rec["commit"]) == 40  # en un checkout de Git, el commit completo


def test_proyecto_y_exportacion_guardan_la_compilacion(win, tmp_path):
    from efanalyzer.io import project_io as P
    _load(win, _human(tmp_path / "SINTETICO_a.txt"), "humano")
    win.auto_analyze(show=False)
    path = P.save_project(win.project, str(tmp_path / "p.efproj"))
    with zipfile.ZipFile(path) as z:
        man = json.loads(z.read("manifest.json"))
    import efanalyzer
    from efanalyzer.buildinfo import CANDIDATE
    assert man["app_version"] == efanalyzer.__version__ and man["app_build"]["candidata"] == CANDIDATE
    files = win.write_measurements(str(tmp_path / "m.xlsx"), win.measurement_tables())
    import openpyxl
    wb = openpyxl.load_workbook(files[0], read_only=True)
    text = " ".join(str(c) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for c in row if c)
    assert f"{efanalyzer.__version__} ({CANDIDATE}" in text
    assert "ecg_disponibilidad" in wb.sheetnames


def test_ventana_muestra_la_version(win):
    import efanalyzer
    from efanalyzer.buildinfo import CANDIDATE
    assert f"{efanalyzer.__version__} ({CANDIDATE}" in win.windowTitle()


# ------------------------------------------------------------------ especie y perfil
def test_humano_con_preajuste_de_rata_queda_visible_y_explicado(win, tmp_path, monkeypatch):
    _propose_rat(monkeypatch)
    _load(win, _human(tmp_path / "SINTETICO_r.txt"))
    win.auto_analyze(show=False)  # ventana oculta: no pregunta (comportamiento anterior)
    res = win.project.results["ecg"]
    assert res["especie"]["confirmada"] is None and res["especie"]["preajuste_usado"] == "rata"
    assert "Especie no confirmada" in res["especie"]["aviso"]
    d = res["disponibilidad"]
    assert d["QT"]["con_valor"] == 0 and next(iter(d["QT"]["motivos"])).startswith("falta marcador")
    assert "⚠ Especie: no confirmada" in win.sum_ecg.text() and "Sin valores" in win.sum_ecg.text()
    from efanalyzer.gui.context_bar import context_items
    items = {lab: (val, lvl) for lab, val, lvl in context_items(win)}
    assert items["Especie"] == ("no confirmada", "aviso") and items["Preajuste ECG"][1] == "aviso"
    rep = win.project.results["analisis_automatico"][win.current_recording().id]
    assert "Especie no confirmada" in rep["ecg"][0]["especie_aviso"]


def test_confirmar_especie_antes_del_automatico(win, tmp_path, monkeypatch):
    _propose_rat(monkeypatch)
    _load(win, _human(tmp_path / "SINTETICO_c.txt"))
    assert win.confirm_species_before_auto(choice="Humano")
    assert win.current_recording().experiment["especie"] == "humano"
    assert "editar_metadatos_experimentales" in [e.action for e in win.project.log]
    win.auto_analyze(show=False)
    res = win.project.results["ecg"]
    assert res["especie"]["confirmada"] == "humano" and res["especie"]["preajuste_usado"] == "humano"
    assert res["especie"]["aviso"] == "" and res["resumen"]["QT_n"] > 0


def test_continuar_sin_confirmar_no_infiere_especie(win, tmp_path, monkeypatch):
    _propose_rat(monkeypatch)
    _load(win, _human(tmp_path / "SINTETICO_s.txt"))
    assert win.confirm_species_before_auto(choice=win.SPECIES_CHOICES[-1][0])
    assert not win.current_recording().experiment.get("especie")
    assert "analisis_sin_especie_confirmada" in [e.action for e in win.project.log]
    win.auto_analyze(show=False)
    # la especie no se deduce de la duración del QRS ni de nada más: sigue «no confirmada»
    assert win.project.results["ecg"]["especie"]["confirmada"] is None


def test_especie_confirmada_no_pregunta(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_h.txt"), "humano")
    assert win.confirm_species_before_auto()  # sin diálogo: ya está confirmada


# ------------------------------------------------------------------ PR, TQ, denominadores
def test_pr_no_medible_sin_onda_p_y_medible_con_ella(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_sinP.txt", p_amp=0.0), "humano")
    win.auto_analyze(show=False)
    d = win.project.results["ecg"]["disponibilidad"]["PR_PQ"]
    rows = win.project.results["ecg"]["filas"]
    # sin P no se inventa un PR ni se pone 0: no disponible con su causa
    assert d["con_valor"] == 0 and all(r["PR_PQ"]["valor"] is None for r in rows)
    assert all(r["PR_PQ"]["nota"] for r in rows)


def test_pr_medible_con_onda_p(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_conP.txt"), "humano")
    win.auto_analyze(show=False)
    s = win.project.results["ecg"]["resumen"]
    assert s["PR_PQ_n"] > 0 and 100 < s["PR_PQ_media_ms"] < 300


def _identity_residuals(rows, beats_q, r_times):
    out = []
    for i in range(len(rows) - 1):
        tq, qt, rr = rows[i]["TQ"]["valor"], rows[i]["QT"]["valor"], rows[i + 1]["RR"]["valor"]
        q0, q1 = beats_q.get(i), beats_q.get(i + 1)
        if None in (tq, qt, rr, q0, q1):
            continue
        dqr = ((r_times[i + 1] - q1) - (r_times[i] - q0)) * 1000.0
        out.append(rr - qt - tq - dqr)
    return out


def _qrs_on_by_beat(win, rows):
    r_times = [r["t_R"]["valor"] for r in rows]
    rs = sorted((m for m in win.project.markers if m.kind == "R"), key=lambda m: m.time)
    idx = {m.id: j for j, m in enumerate(rs)}
    q = {idx[m.group]: m.time for m in win.project.markers if m.kind == "QRS_inicio" and m.group in idx}
    return q, r_times


def test_identidad_tq_con_marcadores_del_mismo_latido(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_tq.txt"), "humano")
    win.auto_analyze(show=False)
    rows = win.project.results["ecg"]["filas"]
    q, r_times = _qrs_on_by_beat(win, rows)
    res = _identity_residuals(rows, q, r_times)
    assert len(res) > 20 and max(abs(x) for x in res) < 1e-6  # TQ = RR(i+1) − QT − ΔQR, exacta por latido


def test_r_adicional_por_artefacto_no_rompe_la_identidad_y_se_avisa(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_art.txt", rr_ms=985.0, spikes_every=3), "humano")
    win.auto_analyze(show=False)
    res = win.project.results["ecg"]
    rows = res["filas"]
    assert res["resumen"]["marcadores_fuera_de_su_latido"] > 0  # M02: marcadores separados de su latido
    assert res["resumen"]["n_rr_atipicos"] > 0
    q, r_times = _qrs_on_by_beat(win, rows)
    resid = _identity_residuals(rows, q, r_times)
    assert resid and max(abs(x) for x in resid) < 1e-6
    assert all(r["TQ"]["valor"] > 0 for r in rows if r["TQ"]["valor"] is not None)


def test_estadisticos_del_informe_coinciden_con_el_resumen(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_st.txt", rr_ms=985.0, spikes_every=4), "humano")
    win.auto_analyze(show=False)
    res = win.project.results["ecg"]
    rows, s = res["filas"], res["resumen"]
    st = AV.summary_stats(rows)
    for k in ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ"):
        assert st[k]["n"] == s[f"{k}_n"]
        if s[f"{k}_media_ms"] is not None:
            assert st[k]["media"] == pytest.approx(s[f"{k}_media_ms"], abs=1e-9)
    assert st["RR"]["media"] == pytest.approx(s["rr_media_ms"], abs=1e-9)


def test_marcadores_copiados_se_pueden_filtrar(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_cp.txt"), "humano")
    win.auto_analyze(show=False)
    tbl = win.tbl_ecg
    n_all = len(tbl.visible_source_rows())
    tbl.set_filter_state("copiados")
    n_cp = len(tbl.visible_source_rows())
    assert n_cp == sum(1 for r in win.project.results["ecg"]["filas"] if r.get("marcadores_copiados"))
    tbl.set_filter_state("nd:TQ")
    assert len(tbl.visible_source_rows()) == sum(
        1 for r in win.project.results["ecg"]["filas"] if r["TQ"]["valor"] is None)
    tbl.set_filter_state("")
    assert len(tbl.visible_source_rows()) == n_all


# ------------------------------------------------------------------ automático → revisión → recálculo
def test_correccion_manual_conserva_el_automatico_y_queda_trazada(win, tmp_path):
    from efanalyzer.io import project_io as P
    from efanalyzer.io.report import build_report
    _load(win, _human(tmp_path / "SINTETICO_rev.txt"), "humano")
    win.auto_analyze(show=False)
    key = next(iter(win.project.results["ecg_automatico_original"]))
    auto = win.project.results["ecg_automatico_original"][key][-1]
    qt_auto = auto["resumen"]["QT_media_ms"]
    tf = sorted((m for m in win.project.markers if m.kind == "T_fin"), key=lambda m: m.time)[3]
    tf_id, t0 = tf.id, tf.time  # el objeto marcador se modifica al moverlo: guardar el tiempo original
    win._on_marker_moved(tf_id, t0 + 0.030)
    win.ecg.compute(silent=True)
    cur = win.project.results["ecg"]
    assert cur["resumen"]["QT_media_ms"] != pytest.approx(qt_auto)
    # el automático original no cambió
    assert win.project.results["ecg_automatico_original"][key][-1]["resumen"]["QT_media_ms"] == qt_auto
    corr = RT.corrections_after(win.project.log, cur["recording_id"], auto["fecha"])
    mv = [c for c in corr if c["accion"] == "mover_marcador"]
    assert mv and mv[-1]["latido"] is not None and "QT" in mv[-1]["variables"]
    assert mv[-1]["origen_anterior"] in ("asistido", "automatico")
    html = build_report(win.project)
    assert "Resultado automático original frente a resultado actual" in html and "<b>revisados</b>" in html
    assert "Correcciones registradas" in html
    # deshacer devuelve el marcador; rehacer lo vuelve a mover
    win.undo()
    assert next(m for m in win.project.markers if m.id == tf_id).time == pytest.approx(t0)
    win.redo()
    assert next(m for m in win.project.markers if m.id == tf_id).time == pytest.approx(t0 + 0.030)
    # guardar, cerrar y reabrir conserva el automático original y la bitácora
    path = P.save_project(win.project, str(tmp_path / "rev.efproj"))
    p2 = P.load_project(path)
    assert p2.results["ecg_automatico_original"][key][-1]["resumen"]["QT_media_ms"] == qt_auto
    assert any(e.action == "mover_marcador" and e.details.get("latido") for e in p2.log)


def test_nuevo_automatico_no_sobrescribe_el_anterior(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_dos.txt"), "humano")
    win.auto_analyze(show=False)
    win.auto_analyze(show=False)
    snaps = next(iter(win.project.results["ecg_automatico_original"].values()))
    assert len(snaps) == 2


def test_resumen_automatico_lleva_los_n(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_n.txt"), "humano")
    rep = win.auto_analyze(show=False)
    s = rep["ecg"][0]["resumen"]
    for k in ("QRS_n", "PR_PQ_n", "QT_n", "Tp_Te_n", "TQ_n", "TQ_RR_menos_QT_media_ms"):
        assert k in s


# ------------------------------------------------------------------ informe y figuras
def test_informe_con_n_por_variable_y_seudonimizado(win, tmp_path):
    from efanalyzer.io.report import build_report
    _load(win, _human(tmp_path / "SINTETICO_Persona_Ficticia.txt"), "humano")
    win.current_recording().experiment["animal_id"] = "Sujeto Ficticio Siete"
    win.auto_analyze(show=False)
    plain = build_report(win.project)
    assert "Disponibilidad y estadísticos por variable" in plain and "Commit:" in plain
    anon = build_report(win.project, figure_png=b"\x89PNGfalso", anonymize=True)
    assert "SINTETICO_Persona_Ficticia" not in anon and "Sujeto Ficticio Siete" not in anon
    assert str(tmp_path) not in anon and "REG-01" in anon and "Informe seudonimizado" in anon


def _png_info(path):
    with open(path, "rb") as f:
        data = f.read()
    w, h = struct.unpack(">II", data[16:24])
    i = data.find(b"pHYs")
    ppm = struct.unpack(">I", data[i + 4:i + 8])[0] if i > 0 else None
    return w, h, ppm


def test_figura_png_300_ppp_y_svg_vectorial(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_fig.txt"), "humano")
    win.auto_analyze(show=False)
    win.resize(1366, 768)
    p = str(tmp_path / "f.png")
    win.view.export_png(p, 2008, 300)
    w, h, ppm = _png_info(p)
    assert w == 2008 and ppm is not None and abs(ppm * 0.0254 - 300) < 1
    svg = str(tmp_path / "f.svg")
    win.view.export_svg(svg)
    txt = open(svg, encoding="utf-8").read()
    assert ("<path" in txt or "<polyline" in txt) and "<image" not in txt  # vectorial, sin mapa de bits
    assert "SINTETICO_fig" not in txt and "SINTETICO_fig" not in open(p, "rb").read().decode("latin-1")


def test_exportar_figura_no_cambia_las_etiquetas_en_pantalla(win, tmp_path):
    _load(win, _human(tmp_path / "SINTETICO_lab.txt"), "humano")
    win.auto_analyze(show=False)
    tf = sorted((m for m in win.project.markers if m.kind == "T_fin"), key=lambda m: m.time)[2]
    win._on_marker_moved(tf.id, tf.time + 0.02)  # un marcador corregido lleva etiqueta visible
    labels = [(ln.label, ln.label.format, ln.label.orthoPos) for items in win.view._markers.values()
              for _p, ln in items if getattr(ln, "label", None) is not None]
    assert labels
    win.view.export_png(str(tmp_path / "f.png"), 2008, 300)
    win.view.export_svg(str(tmp_path / "f.svg"))
    for lab, fmt, pos in labels:
        assert lab.format == fmt and lab.orthoPos == pos


def test_hoja_de_disponibilidad_no_confunde_n_con_el_latido(win, tmp_path):
    import openpyxl
    _load(win, _human(tmp_path / "SINTETICO_xl.txt"), "humano")
    win.auto_analyze(show=False)
    files = win.write_measurements(str(tmp_path / "m.xlsx"), win.measurement_tables())
    ws = openpyxl.load_workbook(files[0], read_only=True)["ecg_disponibilidad"]
    head = [c for c in next(ws.iter_rows(values_only=True))]
    assert "Latido" not in head and any(h and "n_con_valor" in str(h) for h in head)
