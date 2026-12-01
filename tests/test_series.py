"""Curva entrada-salida (Boltzmann) y resumen por periodos, con soluciones conocidas."""
import os
import numpy as np
import pytest

from efanalyzer.analysis import series as S


def _curve(levels, x50=2.0, k=0.3, bottom=0.05, top=2.0, noise=0.02, n=8, seed=0):
    rng = np.random.default_rng(seed)
    lv = np.repeat(levels, n)
    y = S.boltzmann(lv, bottom, top, x50, k) + rng.normal(0, noise, lv.size)
    return lv, y


def test_boltzmann_recupera_parametros():
    lv, y = _curve(np.array([0.5, 1.0, 1.5, 1.8, 2.0, 2.2, 2.5, 3.0, 4.0]))
    snr = np.where(S.boltzmann(lv, 0.05, 2.0, 2.0, 0.3) > 0.2, 20.0, 1.0)
    c = S.input_output_curve(lv, y, "V", "mV", snr)
    a = c["ajuste"]
    assert a["I50"]["valor"] == pytest.approx(2.0, abs=0.03)
    assert a["k"]["valor"] == pytest.approx(0.3, abs=0.03)
    assert a["arriba"]["valor"] == pytest.approx(2.0, abs=0.03)
    assert a["R2"]["valor"] > 0.99 and a["I50"]["estado"] == "automatica"
    assert c["umbral"]["valor"] == 1.5  # primera intensidad con S/R ≥ 5
    assert [r["n"] for r in c["niveles"]] == [8] * 9
    assert len(c["curva_ajustada"]["x"]) == 50


def test_curva_decreciente():
    lv, y = _curve(np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]), x50=3.5, k=-0.5 * -1, bottom=2.0, top=0.1)
    c = S.input_output_curve(lv, y, "V", "mV")
    assert c["ajuste"]["I50"]["valor"] == pytest.approx(3.5, abs=0.1)
    assert "umbral" not in c  # sin S/R no se define el umbral


@pytest.mark.parametrize("levels,motivo", [
    ([1.0, 2.0, 3.0], "al menos 4"),
    ([0.5, 0.6, 0.7, 0.8, 0.9], "I50 fuera"),  # solo el pie de la curva (sube sin llegar a la meseta)
])
def test_ajuste_no_disponible_con_motivo(levels, motivo):
    lv, y = _curve(np.array(levels), x50=1.3, k=0.12, noise=0.005)
    c = S.input_output_curve(lv, y, "V", "mV")
    a = c["ajuste"]
    assert a["I50"]["valor"] is None and a["I50"]["estado"] == "no_disponible"
    assert motivo in a["I50"]["nota"]


def test_ajuste_rechazado_si_no_describe_la_curva():
    rng = np.random.default_rng(3)
    lv = np.repeat([1.0, 2.0, 3.0, 4.0, 5.0], 6)
    y = rng.normal(1.0, 0.5, lv.size)  # sin relación con la intensidad
    a = S.input_output_curve(lv, y, "V", "mV")["ajuste"]
    assert a["I50"]["valor"] is None
    assert "R²" in a["I50"]["nota"] or "fuera" in a["I50"]["nota"] or "convergió" in a["I50"]["nota"]
    lv2 = np.repeat([1.0, 2.0, 3.0, 4.0], 3)
    assert "no cambia" in S.input_output_curve(lv2, np.ones(lv2.size), "V", "mV")["ajuste"]["I50"]["nota"]


def test_periodos_desde_comentarios():
    p = S.periods_from_comments([(120.0, "fármaco"), (300.0, "lavado"), (999.0, "fuera")], 0.0, 600.0)
    assert [x["etiqueta"] for x in p] == ["antes de «fármaco»", "fármaco", "lavado"]
    assert [(x["inicio_s"], x["fin_s"]) for x in p] == [(0.0, 120.0), (120.0, 300.0), (300.0, 600.0)]
    # comentario al inicio: no hay periodo «antes»; comentarios casi simultáneos se unen
    p2 = S.periods_from_comments([(0.0, "basal"), (100.0, "A"), (100.5, "B")], 0.0, 200.0, min_gap_s=1.0)
    assert [x["etiqueta"] for x in p2] == ["basal", "A / B"]
    assert [x["etiqueta"] for x in S.periods_from_comments([], 0.0, 10.0)] == ["registro completo"]


def test_resumen_por_periodo_y_porcentaje():
    t = np.arange(0, 600, 2.0)
    amp = np.where(t < 120, 1.0, np.where(t < 300, 0.5, 0.9))
    per = S.periods_from_comments([(120.0, "fármaco"), (300.0, "lavado")], 0.0, 600.0)
    rows = S.period_summary(t, {"pico_a_pico": (amp, "mV")}, per)
    m = [r["medidas"]["pico_a_pico"] for r in rows]
    assert [x["n"] for x in m] == [60, 90, 150]
    assert m[1]["pct_referencia"] == pytest.approx(50.0) and m[2]["pct_referencia"] == pytest.approx(90.0)
    assert "pct_referencia" not in m[0]
    # solo los últimos 60 s de cada periodo
    tail = S.period_summary(t, {"pico_a_pico": (amp, "mV")}, per, tail_s=60.0)
    assert [r["medidas"]["pico_a_pico"]["n"] for r in tail] == [30, 30, 30]
    assert tail[1]["desde_s"] == 240.0
    # referencia con menos de 3 valores: sin porcentaje y con nota
    few = S.period_summary(t, {"x": (amp, "mV")}, S.periods_from_comments([(3.0, "A")], 0.0, 600.0))
    assert few[1]["medidas"]["x"]["pct_referencia"] is None and "referencia" in few[1]["medidas"]["x"]["nota"]


# ---------------------------------------------------------------- flujo completo en el análisis automático

def _with_comments(path, fs, comments):
    """Añade comentarios de LabChart («#* texto» al final de la línea de datos) a un TXT sintético."""
    lines = open(path, encoding="utf-8").read().split("\n")
    head = next(i for i, ln in enumerate(lines) if ln and ln[0].isdigit())
    for t, txt in comments:
        lines[head + int(round(t * fs))] += f"\t#* {txt}"
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines))


@pytest.fixture(scope="module")
def worker():
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from efanalyzer.gui.automation import _worker_window
    from efanalyzer.gui.main_window import MainWindow
    return _worker_window(MainWindow)


def test_curva_entrada_salida_y_periodos_automaticos(worker, tmp_path):
    from efanalyzer.core.model import Project
    from efanalyzer.gui.automation import analyze_recording, report_html, series_tables
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import add_gaussian, synthetic_ecg, write_labchart_txt
    fs, dur = 4000.0, 60.0
    n = int(fs * dur)
    rng = np.random.default_rng(1)
    stim = np.zeros(n)
    resp = rng.normal(0, 0.005, n)
    levels = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
    times = np.arange(0.5, dur - 0.5, 0.5)
    truth = []
    for k, te in enumerate(times):
        lv = levels[k % len(levels)]
        i = int(te * fs)
        stim[i:i + 4] = lv
        amp = S.boltzmann(lv, 0.0, 1.0, 2.2, 0.35) * (0.5 if te >= 30.0 else 1.0)  # el fármaco reduce a la mitad
        add_gaussian(resp, fs, te + 0.004, 0.0008, amp)
        add_gaussian(resp, fs, te + 0.009, 0.0008, -0.8 * amp)
        truth.append((te, lv, 1.8 * amp))
    _, ecg1, _ = synthetic_ecg(fs=fs, duration=30.0, hr_bpm=360.0, noise_sd=0.005, seed=2)
    _, ecg2, _ = synthetic_ecg(fs=fs, duration=30.0, hr_bpm=300.0, noise_sd=0.005, seed=3)
    ecg = np.concatenate([ecg1, ecg2])[:n]
    p = tmp_path / "SINTETICO_curva.txt"
    write_labchart_txt(str(p), np.arange(n) / fs, {"Estimulo": stim, "Respuesta": resp, "ECG": ecg},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs, decimals=6)
    _with_comments(str(p), fs, [(30.0, "fármaco")])
    worker._load(Project(name="curva"))
    worker.add_recordings(I.import_file(str(p)))
    worker.refresh_all()
    rep = analyze_recording(worker)
    worker.project.dirty = False
    ev = next(e for e in rep["evocados"] if e["senal"].startswith("Respuesta"))
    c = ev["entrada_salida"]
    assert [lv["nivel"] for lv in c["niveles"]] == pytest.approx(levels, rel=0.01)
    a = c["ajuste"]
    # la curva mezcla los dos periodos (amplitud media ×0,75), pero I50 y k no dependen de la escala
    assert a["I50"]["valor"] == pytest.approx(2.2, abs=0.1) and a["k"]["valor"] == pytest.approx(0.35, abs=0.08)
    assert any("cada periodo" in x for x in rep["avisos"])
    # una curva por periodo: mismo I50, meseta a la mitad tras el «fármaco»
    cp = ev["entrada_salida_por_periodo"]
    assert [x["periodo"] for x in cp] == ["antes de «fármaco»", "fármaco"]
    i50 = [x["ajuste"]["I50"]["valor"] for x in cp]
    top = [x["ajuste"]["arriba"]["valor"] for x in cp]
    assert i50[0] == pytest.approx(2.2, abs=0.1) and i50[1] == pytest.approx(2.2, abs=0.15)
    assert top[1] / top[0] == pytest.approx(0.5, abs=0.04)
    pc = ev["periodos_por_condicion"]
    # 0,5 V no supera el ruido de la basal: sin porcentaje
    # sin porcentaje exactamente en las intensidades que no superan el ruido de la basal
    resp = {lv["nivel"]: lv["responde"] for lv in c["niveles"]}
    for lab, periods in pc.items():
        lvl = float(lab.split()[1])
        m = periods[1]["medidas"]["pico_a_pico"]
        responds = next(v for k, v in resp.items() if abs(k - lvl) < 0.01 * lvl)
        assert (m["pct_referencia"] is None) == (not responds)
    pasos = rep["pasos"]
    i_ev = next(i for i, x in enumerate(pasos) if x.startswith("evocados «Respuesta»"))
    assert pasos[i_ev + 1].startswith("curva entrada-salida") and pasos[i_ev + 2].startswith("periodos «Respuesta»")
    assert pc["estímulo 5 V"][1]["medidas"]["pico_a_pico"]["pct_referencia"] == pytest.approx(50.0, abs=3.0)
    per = ev["periodos"]
    assert [x["periodo"] for x in per] == ["antes de «fármaco»", "fármaco"]
    # 50 % construido; algo más porque en las intensidades bajas el pico a pico es sobre todo ruido, que no se reduce
    assert 49.0 < per[1]["medidas"]["pico_a_pico"]["pct_referencia"] < 57.0
    e = rep["ecg"][0]
    fc = [x["medidas"]["FC"]["media"] for x in e["periodos"]]
    assert fc[0] == pytest.approx(360.0, abs=3) and fc[1] == pytest.approx(300.0, abs=3)
    assert e["periodos"][1]["medidas"]["FC"]["pct_referencia"] == pytest.approx(100 * 300 / 360, abs=1.5)
    html = report_html(rep)
    assert "Curva entrada-salida" in html and "Periodos" in html and "I50" in html
    t = series_tables(worker.project.results)
    assert {"entrada_salida", "ajuste_entrada_salida", "periodos"} <= set(t)
    assert any(r["parametro"] == "I50" and r["estado"] == "automatica" for r in t["ajuste_entrada_salida"])
    # diálogos: curva con su ajuste y tendencia con los periodos
    from efanalyzer.gui.tools import InputOutputDialog, TrendDialog
    d = InputOutputDialog(worker, worker)
    assert d.sig.count() == 1 and "I50 =" in d.info.text() and "Una curva por periodo" in d.info.text()
    d.close()
    tr = TrendDialog(worker, worker)
    labels = [tr.table.itemText(i) for i in range(tr.table.count())]
    assert any(x.startswith("Evocados · Respuesta") for x in labels) and any(x.startswith("ECG") for x in labels)
    assert "Periodos (media; % del primero)" in tr.info.text() and "fármaco" in tr.info.text()
    tr.close()
    # el lote lleva las mismas tablas a la hoja de cada archivo y al resumen
    import openpyxl
    from efanalyzer.gui.automation import run_batch
    out = tmp_path / "lote"
    out.mkdir()
    s = run_batch([str(p)], str(out), species_mode="advertir")  # M02 (A2): prueba de series, no de especie
    assert s["archivos"][0]["ok"]
    names = openpyxl.load_workbook(s["resumen_xlsx"], read_only=True).sheetnames
    assert {"entrada_salida", "ajuste_entrada_salida", "periodos"} <= set(names)
    assert "periodos" in openpyxl.load_workbook(s["archivos"][0]["mediciones"], read_only=True).sheetnames


def test_lote_periodos_por_grupo(worker, tmp_path):
    # 2 animales con fármaco (respuesta al 50 % tras el comentario) y 2 con vehículo (sin cambio)
    import openpyxl
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    fs, dur = 2000.0, 20.0
    n = int(fs * dur)
    src = tmp_path / "entrada"
    src.mkdir()
    design = ["archivo;animal_id;grupo"]
    for k, (grupo, factor) in enumerate((("farmaco", 0.5), ("farmaco", 0.5), ("vehiculo", 1.0), ("vehiculo", 1.0))):
        rng = np.random.default_rng(10 + k)
        stim = np.zeros(n)
        resp = rng.normal(0, 0.003, n)
        for te in np.arange(0.5, dur - 0.5, 0.5):
            i = int(te * fs)
            stim[i:i + 2] = 5.0
            amp = (1.0 + 0.1 * k) * (factor if te >= 10.0 else 1.0)
            add_gaussian(resp, fs, te + 0.004, 0.0008, amp)
            add_gaussian(resp, fs, te + 0.009, 0.0008, -0.8 * amp)
        name = f"SINTETICO_animal{k}.txt"
        write_labchart_txt(str(src / name), np.arange(n) / fs, {"Estimulo": stim, "Respuesta": resp},
                           {"Estimulo": "V", "Respuesta": "mV"}, fs, decimals=6)
        _with_comments(str(src / name), fs, [(10.0, "farmaco" if grupo == "farmaco" else "vehiculo")])
        design.append(f"{name};R{k};{grupo}")
    dpath = tmp_path / "diseno.csv"
    dpath.write_text("\n".join(design), encoding="utf-8")
    out = tmp_path / "lote"
    out.mkdir()
    s = run_batch([str(src)], str(out), design=str(dpath))
    assert all(a["ok"] for a in s["archivos"])
    rows = [r for r in s["periodos_por_grupo"] if r["medida"] == "pico_a_pico" and r["valor"] == "% del periodo 1"]
    by_group = {r["grupo"]: r for r in rows}
    assert by_group["farmaco"]["media"] == pytest.approx(50.0, abs=2.0) and by_group["farmaco"]["n_animales"] == 2
    assert by_group["vehiculo"]["media"] == pytest.approx(100.0, abs=2.0) and by_group["vehiculo"]["n_animales"] == 2
    assert by_group["farmaco"]["periodo_n"] == 2
    # el texto distinto de los comentarios se muestra con su recuento
    assert "farmaco (2)" in by_group["farmaco"]["periodo"] and "vehiculo (2)" in by_group["farmaco"]["periodo"]
    assert "periodos_por_grupo" in openpyxl.load_workbook(s["resumen_xlsx"], read_only=True).sheetnames
    html = open(s["informe_html"], encoding="utf-8").read()
    assert "Periodos por grupo" in html and "Resumen por grupo" in html and "farmaco" in html
    assert html.count("href='SINTETICO_animal") == 4  # enlace a las mediciones de cada archivo


def test_umbral_contra_el_ruido_de_la_basal():
    # pico a pico del ruido solo: con 200 muestras por ventana su S/R pasa de 5; el criterio S/R ≥ 5 daría
    # «respuesta» en la intensidad más baja. Contra la basal medida, el umbral es la primera intensidad con respuesta.
    rng = np.random.default_rng(4)
    n_win = 200
    levels = np.repeat([0.5, 1.0, 1.5, 2.0, 3.0], 20)
    true = np.where(levels >= 1.5, (levels - 1.0) * 10.0, 0.0)  # sin respuesta por debajo de 1,5
    p2p = np.array([np.ptp(rng.normal(0, 1, n_win) + np.r_[a, np.zeros(n_win - 1)]) for a in true])
    noise = np.array([np.ptp(rng.normal(0, 1, n_win)) for _ in range(100)])
    snr = p2p / 1.0
    assert np.median(snr[levels == 0.5]) > 5  # el ruido solo ya supera S/R = 5
    c = S.input_output_curve(levels, p2p, "V", "mV", snr, noise)
    assert c["umbral"]["valor"] == 1.5 and "percentil 95" in c["umbral"]["nota"]
    assert [r["responde"] for r in c["niveles"]] == [False, False, True, True, True]
    assert c["ruido_p95"]["valor"] == pytest.approx(np.percentile(noise, 95))
    assert S.input_output_curve(levels, p2p, "V", "mV", snr)["umbral"]["valor"] == 0.5  # criterio anterior


def test_escalon_entre_dos_intensidades_no_determina_i50():
    # todo o nada entre 2 y 3 V: cualquier I50 entre ambas ajusta igual
    rng = np.random.default_rng(8)
    lv = np.repeat([1.0, 1.5, 2.0, 3.0, 4.0, 5.0], 10)
    y = np.where(lv >= 3.0, 1.0, 0.0) + rng.normal(0, 0.01, lv.size)
    a = S.input_output_curve(lv, y, "V", "mV")["ajuste"]
    assert a["I50"]["valor"] is None and "no determinan" in a["I50"]["nota"]
    # una curva bien muestreada da su error estándar
    lv2, y2 = _curve(np.array([0.5, 1.0, 1.5, 1.8, 2.0, 2.2, 2.5, 3.0, 4.0]))
    a2 = S.input_output_curve(lv2, y2, "V", "mV")["ajuste"]
    assert 0 < a2["I50"]["ee"] < 0.05 and "error estándar" in a2["I50"]["nota"]



def test_ejemplo_sin_respuesta_en_la_intensidad_menor(worker):
    # datos_sinteticos/SINTETICO_curva_y_farmaco.txt: a 0,5 V la respuesta construida (0,014 mV) queda por debajo del
    # ruido de la basal; su pico a pico no debe dar un «% de efecto»
    import os
    from efanalyzer.core.model import Project
    from efanalyzer.gui.automation import analyze_recording, report_html
    from efanalyzer.io import importers as I
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    worker._load(Project(name="ejemplo"))
    worker.add_recordings(I.import_file(os.path.join(root, "datos_sinteticos", "SINTETICO_curva_y_farmaco.txt")))
    worker.refresh_all()
    rep = analyze_recording(worker)
    worker.project.dirty = False
    ev = next(e for e in rep["evocados"] if e["senal"].startswith("Respuesta"))
    m05 = ev["periodos_por_condicion"]["estímulo 0.5 V"][1]["medidas"]["pico_a_pico"]
    assert m05["sin_respuesta"] and m05["pct_referencia"] is None and "ruido" in m05["nota"]
    m5 = ev["periodos_por_condicion"]["estímulo 5 V"][1]["medidas"]["pico_a_pico"]
    assert m5["pct_referencia"] == pytest.approx(50.0, abs=2.0)
    assert ev["entrada_salida"]["umbral"]["valor"] == 1.0
    assert "(sin respuesta)" in report_html(rep)


def test_lote_extractos_por_grupo(worker, tmp_path):
    # extractos de una respuesta (como las exportaciones del laboratorio): máximo 1 mV en el grupo A y 2 mV en el B
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    fs = 10000.0
    n = 100  # 10 ms
    src = tmp_path / "extractos"
    src.mkdir()
    design = ["archivo;animal_id;grupo"]
    for k, (g, amp) in enumerate((("A", 1.0), ("A", 1.0), ("B", 2.0), ("B", 2.0))):
        y = np.zeros(n)
        add_gaussian(y, fs, 0.004, 0.0008, amp)
        name = f"extracto_{k}.txt"
        write_labchart_txt(str(src / name), np.arange(n) / fs, {"Canal 1": y}, {"Canal 1": "mV"}, fs)
        design.append(f"{name};R{k};{g}")
    (tmp_path / "d.csv").write_text("\n".join(design), encoding="utf-8")
    # un archivo que no está en la tabla de diseño (p. ej. una hoja de resultados): se analiza, no entra en los grupos
    y = np.zeros(n)
    add_gaussian(y, fs, 0.004, 0.0008, 50.0)
    write_labchart_txt(str(src / "otro.txt"), np.arange(n) / fs, {"Canal 1": y}, {"Canal 1": "mV"}, fs)
    out = tmp_path / "lote_ext"
    out.mkdir()
    s = run_batch([str(src)], str(out), design=str(tmp_path / "d.csv"))
    rows = {r["grupo"]: r for r in s["por_grupo"] if r["tipo"] == "extracto" and r["medida"] == "maximo"}
    assert rows["A"]["media"] == pytest.approx(1.0, abs=1e-3) and rows["B"]["media"] == pytest.approx(2.0, abs=1e-3)
    assert rows["A"]["n_animales"] == 2 and rows["A"]["senal"] == "Canal 1 [mV]"
    assert set(rows) == {"A", "B"} and all(a["ok"] for a in s["archivos"]) and len(s["archivos"]) == 5
    assert any("otro.txt" in x and "no entra en los resúmenes" in x for x in s["avisos_diseno"])
    t = {r["grupo"]: r for r in s["por_grupo"] if r["tipo"] == "extracto" and r["medida"] == "t_maximo_rel"}
    assert t["A"]["media"] == pytest.approx(4.0, abs=0.11)


def test_deteccion_de_trenes_y_pares():
    rng = np.random.default_rng(3)
    # pares a 50 ms cada 2 s (con pequeñas variaciones)
    t = np.sort(np.concatenate([np.arange(10) * 2.0 + 1.0, np.arange(10) * 2.0 + 1.05]) + rng.normal(0, 1e-4, 20))
    tr = S.detect_trains(t)
    assert tr["pulsos_por_tren"] == 2 and tr["n_trenes"] == 10 and tr["intervalo_ms"] == pytest.approx(50, abs=1)
    # estimulación regular a 1 Hz: no hay trenes
    assert S.detect_trains(np.arange(30) * 1.0) is None
    # trenes de 5 pulsos a 3 Hz cada 10 s; un tren incompleto queda fuera
    t3 = [k * 10.0 + j / 3.0 for k in range(6) for j in range(5)] + [60.0, 60.333]
    tr3 = S.detect_trains(t3)
    assert tr3["pulsos_por_tren"] == 5 and tr3["n_trenes"] == 6 and tr3["trenes_descartados"] == 1
    assert tr3["frecuencia_hz"] == pytest.approx(3.0, rel=1e-3)
    # decremento del 20 % al quinto pulso
    vals = []
    for k in range(6):
        vals += [1.0 + 0.1 * k, (1.0 + 0.1 * k) * 0.95, (1.0 + 0.1 * k) * 0.9, (1.0 + 0.1 * k) * 0.85,
                 (1.0 + 0.1 * k) * 0.8]
    vals += [1.0, 1.0]
    sm = S.train_summary(vals, tr3, "mV")
    assert [p["relacion_con_p1"] for p in sm["posiciones"]] == pytest.approx([1.0, 0.95, 0.9, 0.85, 0.8])
    assert sm["cambio_ultimo_pct"]["valor"] == pytest.approx(-20.0)
    assert "relacion_pares" not in sm
    # pocos trenes o intervalos irregulares: nada
    assert S.detect_trains([1.0, 1.05, 3.0, 3.05]) is None
    assert S.detect_trains([1.0, 1.05, 3.0, 3.09, 5.0, 5.02, 7.0, 7.07]) is None


def test_pares_de_pulsos_automaticos(worker, tmp_path):
    # facilitación: la segunda respuesta, 30 ms después, es 1,5 veces la primera
    from efanalyzer.core.model import Project
    from efanalyzer.gui.automation import analyze_recording, report_html, series_tables
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    fs, dur = 10000.0, 12.0
    n = int(fs * dur)
    rng = np.random.default_rng(5)
    stim = np.zeros(n)
    resp = rng.normal(0, 0.005, n)
    for k in range(10):
        for j, (dt, a) in enumerate(((0.0, 1.0), (0.030, 1.5))):
            te = 1.0 + k + dt
            i = int(round(te * fs))
            stim[i:i + 2] = 5.0
            add_gaussian(resp, fs, te + 0.004, 0.0008, a)
            add_gaussian(resp, fs, te + 0.009, 0.0008, -0.8 * a)
    p = tmp_path / "pares.txt"
    write_labchart_txt(str(p), np.arange(n) / fs, {"Estimulo": stim, "Respuesta": resp},
                       {"Estimulo": "V", "Respuesta": "mV"}, fs, decimals=6)
    worker._load(Project(name="pares"))
    worker.add_recordings(I.import_file(str(p)))
    worker.refresh_all()
    rep = analyze_recording(worker)
    worker.project.dirty = False
    ev = next(e for e in rep["evocados"] if e["senal"].startswith("Respuesta"))
    assert ev["ventana_ms"][1] < 30.0  # la ventana no alcanza el segundo estímulo
    tr = ev["trenes"]
    assert tr["pulsos_por_tren"] == 2 and tr["n_trenes"] == 10 and tr["intervalo_ms"] == pytest.approx(30.0, abs=0.2)
    assert tr["relacion_pares"]["valor"] == pytest.approx(1.5, abs=0.03)
    assert any(x.startswith("trenes «Respuesta»") and "P2/P1" in x for x in rep["pasos"])
    assert "Pares de pulsos" in report_html(rep)
    assert len(series_tables(worker.project.results)["trenes"]) == 2


def test_rmssd_por_periodo():
    from efanalyzer.gui.automation import _add_rmssd
    # RR alterna 200/210 ms antes (RMSSD = 10) y 200/220 después (RMSSD = 20)
    rr = [200.0, 210.0] * 10 + [200.0, 220.0] * 10
    t, acc = [], 0.0
    for x in rr:
        acc += x / 1000.0
        t.append(acc)
    rows = [{"t_R": {"valor": a}, "RR": {"valor": b}} for a, b in zip(t, rr)]
    per = S.periods_from_comments([(t[20] - 0.001, "fármaco")], 0.0, t[-1] + 1)
    out = S.period_summary(t, {"RR": (rr, "ms")}, per)
    _add_rmssd(out, rows)
    m0, m1 = out[0]["medidas"]["RMSSD"], out[1]["medidas"]["RMSSD"]
    assert m0["media"] == pytest.approx(10.0) and m1["media"] == pytest.approx(20.0)
    assert m1["pct_referencia"] == pytest.approx(200.0) and m0["n"] == 19 and m1["n"] == 19


def test_curso_temporal_por_minuto():
    t = np.arange(0.5, 330.0, 1.0)  # 5,5 min, un evento por segundo
    v = np.where(t < 120, 1.0, 0.5)
    b = S.binned_summary(t, {"x": (v, "mV")}, 0.0, 330.0, 60.0)
    assert [r["intervalo"] for r in b] == [1, 2, 3, 4, 5, 6] and b[-1]["fin_s"] == 330.0
    assert [r["medidas"]["x"]["n"] for r in b] == [60, 60, 60, 60, 60, 30]
    assert [r["medidas"]["x"]["media"] for r in b] == pytest.approx([1.0, 1.0, 0.5, 0.5, 0.5, 0.5])


def test_curso_temporal_en_el_analisis_automatico(worker):
    # registro largo (6 min) de ECG sin comentarios: curso temporal por minuto, sin periodos
    import os
    import tempfile
    from efanalyzer.core.model import Project
    from efanalyzer.gui.automation import analyze_recording, series_tables
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    fs = 500.0
    t, e, _ = synthetic_ecg(fs=fs, duration=360.0, hr_bpm=330.0, noise_sd=0.01)
    p = os.path.join(tempfile.mkdtemp(), "largo.txt")
    write_labchart_txt(p, t, {"ECG": e}, {"ECG": "mV"}, fs, decimals=5)
    worker._load(Project(name="largo"))
    worker.add_recordings(I.import_file(p))
    worker.refresh_all()
    rep = analyze_recording(worker)
    worker.project.dirty = False
    ct = rep["ecg"][0]["curso_temporal"]
    assert len(ct["intervalos"]) == 6 and "periodos" not in rep["ecg"][0]
    assert all(r["medidas"]["FC"]["media"] == pytest.approx(330.0, abs=3) for r in ct["intervalos"])
    assert "RMSSD" in ct["intervalos"][0]["medidas"]
    rows = series_tables(worker.project.results)["curso_temporal"]
    assert len(rows) == 6 and rows[0]["FC_media"] == pytest.approx(330.0, abs=3)


def test_comparacion_entre_grupos_por_animal():
    from scipy import stats
    from efanalyzer.analysis.groups import compare_groups, holm
    a = [1.0, 1.2, 0.9, 1.1]
    b = [2.0, 2.3, 1.8, 2.1]
    rows = [{"grupo": "control", "animal_id": f"c{i}", "media": v} for i, v in enumerate(a)] + \
           [{"grupo": "tratado", "animal_id": f"t{i}", "media": v} for i, v in enumerate(b)]
    c = compare_groups(rows)
    assert c["prueba"] == "t de Welch" and c["p"] == pytest.approx(stats.ttest_ind(b, a, equal_var=False).pvalue)
    assert c["diferencia"] == pytest.approx(np.mean(b) - np.mean(a)) and c["g_hedges"] > 3
    assert c["comparacion"] == "tratado − control" and c["n_animales"] == {"control": 4, "tratado": 4}
    # menos de 3 animales: sin prueba, con motivo; sin grupo: no participa
    c2 = compare_groups(rows[:2] + rows[4:] + [{"grupo": "(sin grupo)", "animal_id": "x", "media": 9.0}])
    assert "p" not in c2 and "menos de 3" in c2["nota"]
    # tres grupos: ANOVA
    c3 = compare_groups(rows + [{"grupo": "dosis_alta", "animal_id": f"d{i}", "media": v} for i, v in enumerate([3, 3.2, 2.9])])
    assert c3["prueba"] == "ANOVA de una vía" and c3["p"] < 0.001 and 0 < c3["eta2"] <= 1
    assert holm([0.01, None, 0.04, 0.03]) == pytest.approx([0.03, None, 0.06, 0.06])


def test_lote_compara_grupos(worker, tmp_path):
    # 3 animales por grupo: el grupo B tiene la respuesta al doble
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    fs = 10000.0
    n = 100
    src = tmp_path / "ext"
    src.mkdir()
    design = ["archivo;animal_id;grupo"]
    amps = {"A": (1.0, 1.1, 0.9), "B": (2.0, 2.2, 1.9)}
    for g, vals in amps.items():
        for k, amp in enumerate(vals):
            y = np.zeros(n)
            add_gaussian(y, fs, 0.004, 0.0008, amp)
            name = f"{g}{k}.txt"
            write_labchart_txt(str(src / name), np.arange(n) / fs, {"Canal 1": y}, {"Canal 1": "mV"}, fs)
            design.append(f"{name};{g}{k};{g}")
    (tmp_path / "d.csv").write_text("\n".join(design), encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    s = run_batch([str(src)], str(out), design=str(tmp_path / "d.csv"))
    comp = {r["medida"]: r for r in s["comparacion_grupos"] if r["tipo"] == "extracto"}
    m = comp["maximo"]
    assert m["prueba"] == "t de Welch" and m["p"] < 0.01 and m["diferencia"] == pytest.approx(1.0333, abs=1e-3)
    assert m["p_holm"] >= m["p"] and m["n_comparaciones"] >= 1 and "A (n = 3" in m["grupos"]
    import openpyxl
    assert "comparacion_grupos" in openpyxl.load_workbook(s["resumen_xlsx"], read_only=True).sheetnames
    assert "Comparación entre grupos (exploratoria)" in open(s["informe_html"], encoding="utf-8").read()


def test_dialogo_de_lotes(worker, tmp_path, monkeypatch):
    from PySide6 import QtGui
    from efanalyzer.gui.automation_dialogs import BatchDialog
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    src = tmp_path / "in"
    src.mkdir()
    for k in range(2):
        y = np.zeros(100)
        add_gaussian(y, 10000.0, 0.004, 0.0008, 1.0 + k)
        write_labchart_txt(str(src / f"e{k}.txt"), np.arange(100) / 1e4, {"Canal 1": y}, {"Canal 1": "mV"}, 1e4)
    d = BatchDialog(worker)
    d.inputs = [str(src)]
    d._refresh()
    assert d.list.count() == 2 and not d.open_report_b.isEnabled()
    d.out.setText(str(tmp_path / "out"))
    s = d.run()
    assert s and all(a["ok"] for a in s["archivos"]) and "2 de 2" in d.msg.text()
    opened = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    assert d.open_report_b.isEnabled() and d.open_dir_b.isEnabled()
    d.open_report_b.click()
    assert opened and opened[0].endswith("lote_informe.html")
    d.close()


def test_informe_cientifico_incluye_el_analisis_automatico(worker):
    import os
    from efanalyzer.core.model import Project
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.io import importers as I
    from efanalyzer.io.report import build_report
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    worker._load(Project(name="informe"))
    worker.add_recordings(I.import_file(os.path.join(root, "datos_sinteticos", "SINTETICO_pares_facilitacion.txt")))
    worker.refresh_all()
    analyze_recording(worker)
    worker.project.dirty = False
    h = build_report(worker.project)
    assert "<h2>Análisis automático · SINTETICO_pares_facilitacion</h2>" in h and "Pares de pulsos" in h
    assert "doble clic" not in h and "sección 8 bis" in h


def test_periodo_frente_a_basal_dentro_del_grupo(worker, tmp_path):
    # un solo grupo de 3 animales; el «fármaco» deja la respuesta al 50, 55 y 45 %
    from efanalyzer.analysis.groups import compare_to_reference
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    r = compare_to_reference([{"grupo": "g", "media": v} for v in (50.0, 55.0, 45.0)])[0]
    assert r["p"] < 0.01 and r["diferencia"] == pytest.approx(-50.0) and r["dz_cohen"] < -5
    assert "menos de 3" in compare_to_reference([{"grupo": "g", "media": 50.0}])[0]["nota"]
    fs, dur = 2000.0, 12.0
    n = int(fs * dur)
    src = tmp_path / "in"
    src.mkdir()
    design = ["archivo;animal_id;grupo"]
    for k, factor in enumerate((0.5, 0.55, 0.45)):
        rng = np.random.default_rng(40 + k)
        stim = np.zeros(n)
        resp = rng.normal(0, 0.003, n)
        for te in np.arange(0.5, dur - 0.5, 0.5):
            i = int(te * fs)
            stim[i:i + 2] = 5.0
            a = factor if te >= 6.0 else 1.0
            add_gaussian(resp, fs, te + 0.004, 0.0008, a)
            add_gaussian(resp, fs, te + 0.009, 0.0008, -0.8 * a)
        write_labchart_txt(str(src / f"r{k}.txt"), np.arange(n) / fs, {"Estimulo": stim, "Respuesta": resp},
                           {"Estimulo": "V", "Respuesta": "mV"}, fs, decimals=6, comments=[(6.0, "fármaco")])
        design.append(f"r{k}.txt;R{k};tratados")
    (tmp_path / "d.csv").write_text("\n".join(design), encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    s = run_batch([str(src)], str(out), design=str(tmp_path / "d.csv"))
    c = next(x for x in s["comparacion_grupos"] if x["medida"] == "pico_a_pico" and "dentro del grupo" in x["condicion"])
    assert c["prueba"].startswith("t de una muestra") and c["p"] < 0.01
    assert c["diferencia"] == pytest.approx(-50.0, abs=3.0) and "tratados (n = 3" in c["grupos"]


def test_cola_del_lote_con_estado_y_reintento(worker, tmp_path):
    from efanalyzer.gui.automation_dialogs import BatchDialog
    from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt
    src = tmp_path / "in"
    src.mkdir()
    y = np.zeros(100)
    add_gaussian(y, 10000.0, 0.004, 0.0008, 1.0)
    write_labchart_txt(str(src / "a_bueno.txt"), np.arange(100) / 1e4, {"Canal 1": y}, {"Canal 1": "mV"}, 1e4)
    (src / "b_danado.txt").write_text("esto no es un registro\n\u0000\u0001", encoding="utf-8")
    d = BatchDialog(worker)
    d.inputs = [str(src)]
    d._refresh()
    assert d.queue.rowCount() == 2 and d.queue.item(0, 1).text() == "pendiente"
    d.out.setText(str(tmp_path / "out"))
    s = d.run()
    assert [a["ok"] for a in s["archivos"]] == [True, False]
    assert d.queue.item(0, 1).text() == "listo" and d.queue.item(1, 1).text() == "error"
    assert int(d.queue.item(0, 2).text()) >= 1 and d.queue.item(1, 5).text()
    assert d.retry_b.isEnabled() and d.failed_files() == [str(src / "b_danado.txt")]
    # el libro de cada archivo usa el formato nuevo
    import openpyxl
    wb = openpyxl.load_workbook(s["archivos"][0]["mediciones"])
    assert wb.sheetnames[0] == "Resumen del proyecto" and "Procedencia" in wb.sheetnames
    s2 = d.retry_failed()
    assert s2 is not None and os.path.isdir(tmp_path / "out" / "reintento_1")
    assert d.queue.rowCount() == 1 and d.queue.item(0, 1).text() == "error"
    assert os.path.exists(tmp_path / "out" / "lote_resumen.xlsx")  # el resumen original sigue ahí
    d.close()
