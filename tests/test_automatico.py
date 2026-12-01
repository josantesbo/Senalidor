"""Análisis automático (N02): clasificación de canales, umbral de estímulo, fiduciales desde el promedio,
flujo completo en la interfaz, lotes y línea de comandos. Datos sintéticos de solución conocida."""
import os

import numpy as np
import pytest


from efanalyzer.analysis import auto as A
from efanalyzer.analysis import ecg as G
from efanalyzer.synthetic.generators import add_gaussian, biphasic_train, synthetic_ecg, write_labchart_txt

FS = 4000.0


def _three(fs=FS, dur=3.0, events=(0.5, 1.5, 2.5)):
    t, y, stim, _ = biphasic_train(fs=fs, duration=dur, event_times=events, amps_pos=(1,) * len(events),
                                   amps_neg=(-0.8,) * len(events), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=300.0, noise_sd=0.005)
    return t, stim, y, e


def test_umbral_de_estimulo_y_clasificacion():
    t, stim, y, e = _three()
    th = A.stimulus_threshold(stim)
    assert th["direccion"] == "subida" and th["umbral"] == pytest.approx(1.0)  # 20 % de pulsos de 5 V
    assert A.stimulus_threshold(np.random.default_rng(0).normal(0, 1, 5000)) is None
    assert A.classify_channel(stim, FS)["funcion"] == "estimulo"
    c = A.classify_channel(e, FS)
    assert c["funcion"] == "ecg" and c["datos"]["preajuste"] == "rata" and c["datos"]["latidos"] >= 10
    assert A.classify_channel(y, FS)["funcion"] == "electrofisiologia"
    assert A.classify_channel(np.zeros(100), FS)["funcion"] == "otro"
    assert A.classify_channel(-stim, FS)["funcion"] == "estimulo"  # pulsos negativos


def test_respuestas_periodicas_ligadas_al_estimulo_no_son_ecg():
    # respuestas evocadas a 1 Hz: periódicas y de forma constante, pero cada una 4 a 8 ms después de un estímulo
    events = tuple(0.3 + k for k in range(8))
    t, y, stim, _ = biphasic_train(fs=FS, duration=8.5, event_times=events, amps_pos=(1,) * 8, amps_neg=(-0.8,) * 8,
                                   noise_sd=0.002)
    _, e, _ = synthetic_ecg(fs=FS, duration=8.5, hr_bpm=300.0, noise_sd=0.005)
    solo = A.classify_channel(y, FS)["funcion"]
    out = A.classify_recording([stim, y, e], FS)
    assert [c["funcion"] for c in out] == ["estimulo", "electrofisiologia", "ecg"]
    if solo == "ecg":  # por sí solo parecía ECG: la corrección conjunta lo explica
        assert "estímulo" in out[1]["motivo"]


def test_fiduciales_desde_el_promedio_solucion_conocida():
    # modelo de rata: P centrada a −35 ms con σ = 4 ms → la tangente corta la basal en −43 ms; pico de T a +35 ms
    fs = 4000.0
    t, e, truth = synthetic_ecg(fs=fs, duration=6, hr_bpm=300, species="rata", noise_sd=0.002)
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(e, fs, 0.0, cfg)
    tf = A.template_fiducials(e, fs, det["indices"], cfg)
    o = tf["offsets_ms"]
    assert o["P_inicio"] == pytest.approx(-43.0, abs=0.8)
    assert o["T_pico"] == pytest.approx(35.0, abs=0.5)
    assert o["QRS_inicio"] < -3 and o["QRS_fin"] > 3
    assert not tf["notas"].get("P_ambigua")
    # con una deflexión negativa de tamaño comparable antes del QRS, la onda P se marca como ambigua
    e2 = e.copy()
    for tr in truth["r_times_s"]:
        add_gaussian(e2, fs, tr - 0.020, 0.003, -0.09)
    det2 = G.detect_r_peaks(e2, fs, 0.0, cfg)
    tf2 = A.template_fiducials(e2, fs, det2["indices"], cfg)
    assert tf2["notas"]["P_ambigua"] and any("ambigua" in a for a in tf2["avisos"])
    assert A.template_fiducials(e, fs, det["indices"][:2], cfg)["offsets_ms"] == {}


@pytest.fixture
def neutral_file(tmp_path):
    t, stim, y, e = _three()
    p = tmp_path / "SINTETICO_neutro.txt"
    write_labchart_txt(str(p), t, {"Canal 1": stim, "Canal 2": y, "Canal 3": e},
                       {"Canal 1": "V", "Canal 2": "mV", "Canal 3": "mV"}, FS)
    return str(p)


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


def test_analisis_automatico_de_un_registro(win, neutral_file, monkeypatch):
    from efanalyzer.io import importers as I
    from efanalyzer.gui import automation_dialogs as D
    win.add_recordings(I.import_file(neutral_file))
    rec = win.current_recording()
    assert [c.role for c in rec.channels] == ["electrofisiologia"] * 3  # por nombre no se sabe nada
    n_undo = len(win._undo)
    monkeypatch.setattr(D.AutoReportDialog, "exec", lambda self: 0)
    rep = win.auto_analyze()
    assert len(win._undo) == n_undo + 1  # un solo paso de deshacer
    assert [c.role for c in rec.channels] == ["estimulo", "electrofisiologia", "ecg"]
    assert len(win.markers_of_kind("evento")) == 3
    ev = rep["evocados"][0]
    assert ev["eventos"] == 3 and ev["pico_a_pico"]["media"] == pytest.approx(1.8, abs=0.05)
    e = rep["ecg"][0]
    assert e["latidos"] >= 10 and e["resumen"]["fc_media_lpm"] == pytest.approx(300, abs=3)
    assert e["fiduciales_plantilla_ms"]["P_inicio"] == pytest.approx(-43.0, abs=1.0)
    asis = [m for m in win.project.markers if m.kind == "P_inicio" and m.origin == "asistido"]
    assert len(asis) >= e["latidos"] - 2
    assert rep["calidad"]["total"] > 0 and win.project.results["analisis_automatico"][rec.id] is rep
    assert "analisis_automatico" in [x.action for x in win.project.log]
    assert win._auto_dialog.tray.total() == len(rep["revisar"])  # M02 (A3): bandeja paginada con todas
    # una corrección manual sobrevive a un nuevo análisis automático
    pk = next(m for m in win.project.markers if m.kind == "pico_positivo")
    pk.origin = "corregido"
    pk.time += 0.0002
    t_corr = pk.time
    win.auto_analyze(show=False)
    assert any(m.kind == "pico_positivo" and m.origin == "corregido" and m.time == t_corr for m in win.project.markers)


def test_lote_con_un_archivo_danado(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.io import project_io as P
    import openpyxl
    src = tmp_path / "entrada"
    src.mkdir()
    for k in range(2):
        t, stim, y, e = _three(events=(0.4 + 0.1 * k, 1.4, 2.4))
        write_labchart_txt(str(src / f"SINTETICO_{k}.txt"), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                           {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, FS)
    (src / "roto.txt").write_text("esto no es un registro\n", encoding="utf-8")
    calls = []
    # M02 (A2): el lote exige especie por defecto; esta prueba trata de archivos dañados, no de la especie
    s = run_batch([str(src)], str(tmp_path / "salida"), None, progress=lambda k, n, f: calls.append((k, n)),
                  species_mode="advertir")
    ok = [a for a in s["archivos"] if a["ok"]]
    assert len(s["archivos"]) == 3 and len(ok) == 2
    assert "error" in next(a for a in s["archivos"] if not a["ok"])
    assert calls[-1] == (3, 3)
    wb = openpyxl.load_workbook(s["resumen_xlsx"])
    assert {"archivos", "resumen", "revisar"} <= set(wb.sheetnames)
    tipos = [r[2] for r in wb["resumen"].iter_rows(min_row=2, values_only=True)]
    assert tipos.count("evocados") == 2 and tipos.count("ecg") == 2
    q = P.load_project(ok[0]["proyecto"])
    assert q.results["analisis_automatico"] and os.path.exists(ok[0]["mediciones"])
    # cancelación antes de empezar
    s2 = run_batch([str(src)], str(tmp_path / "salida2"), None, cancel=lambda: True)
    assert s2.get("cancelado") and s2["archivos"] == []


def test_lote_por_linea_de_comandos(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.__main__ import batch_cli
    t, stim, y, e = _three()
    f = tmp_path / "SINTETICO_cli.txt"
    write_labchart_txt(str(f), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, FS)
    out = tmp_path / "out"
    assert batch_cli(["--lote", str(f), "--salida", str(out), "--perfil", "ECG de rata, una derivación",
                      "--resumen", str(tmp_path / "r.json")]) == 0
    assert (out / "lote_resumen.xlsx").exists() and (out / "lote_informe.html").exists()
    assert batch_cli(["--lote", str(f)]) == 2
    assert batch_cli(["--lote", str(f), "--salida", str(out), "--perfil", "no existe"]) == 2


def _stim_tres_niveles(fs=FS):
    """Tres bloques de 4 estímulos de 2, 3 y 4 V; respuesta con pico positivo a 4 ms y negativo a 8 ms
    proporcional al estímulo."""
    events = tuple(0.3 + 0.25 * k for k in range(12))
    levels = [2.0] * 4 + [3.0] * 4 + [4.0] * 4
    t, y, stim, _ = biphasic_train(fs=fs, duration=3.5, event_times=events, amps_pos=tuple(l / 4 for l in levels),
                                   amps_neg=tuple(-0.2 * l for l in levels), noise_sd=0.005)
    s = np.zeros_like(t)
    for te, l in zip(events, levels):
        i = int(round(te * fs))
        s[i:i + 4] = l  # pulso de 1 ms
    return t, s, y, events, levels


def test_amplitudes_y_grupos_de_estimulo():
    t, s, y, events, levels = _stim_tres_niveles()
    assert A.classify_channel(s, FS)["funcion"] == "estimulo"  # varios niveles de estímulo
    assert [c["funcion"] for c in A.classify_recording([s, y], FS)] == ["estimulo", "electrofisiologia"]
    amps = A.stimulus_amplitudes(s, FS, 0.0, events)
    assert np.allclose(amps, levels)
    g = A.group_amplitudes(amps)
    assert [x["mediana"] for x in g] == [2.0, 3.0, 4.0] and [x["n"] for x in g] == [4, 4, 4]
    assert len(A.group_amplitudes([1.0, 1.02, 1.04, 2.0])) == 2  # 5 % de tolerancia


def test_ventana_automatica_desde_el_promedio():
    t, s, y, events, levels = _stim_tres_niveles()
    w = A.auto_response_window(y, FS, 0.0, events, blank_ms=1.5)
    # picos a 4 y 8 ms con σ = 0,6 ms: la respuesta ocupa unos 2,5 a 9,5 ms
    assert 1.5 <= w["inicio_ms"] < 3.5 and 9.0 < w["fin_ms"] < 11.5
    assert A.auto_response_window(np.random.default_rng(1).normal(0, 0.01, t.size), FS, 0.0, events, 1.5) is None
    assert A.auto_response_window(y, FS, 0.0, events[:1], 1.5) is None


def test_analisis_automatico_con_condiciones(win, tmp_path, monkeypatch):
    from efanalyzer.io import importers as I
    t, s, y, events, levels = _stim_tres_niveles()
    f = tmp_path / "SINTETICO_niveles.txt"
    write_labchart_txt(str(f), t, {"Estimulo": s, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, FS)
    win.add_recordings(I.import_file(str(f)))
    from efanalyzer.gui.automation import analyze_recording, report_html
    rep = analyze_recording(win)
    assert [c["etiqueta"] for c in rep["condiciones"]] == ["estímulo 2 V", "estímulo 3 V", "estímulo 4 V"]
    e = rep["evocados"][0]
    assert e["ventana_automatica"] and 1.5 <= e["ventana_ms"][0] < 3.5
    pc = e["por_condicion"]
    for lv in (2, 3, 4):
        assert pc[f"estímulo {lv} V"]["pico_a_pico"]["media"] == pytest.approx(lv / 4 + 0.2 * lv, rel=0.03)
        assert pc[f"estímulo {lv} V"]["pico_a_pico"]["n"] == 4
    assert win.evoked.w0.value() == 1.0 and win.evoked.w1.value() == 20.0  # el panel vuelve a su ventana
    assert "Condición" in report_html(rep)


def test_tabla_de_diseno_y_resumen_por_grupo(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui import automation as AU
    import openpyxl
    src = tmp_path / "entrada"
    src.mkdir()
    for k, factor in enumerate((1.0, 1.0, 2.0, 2.0)):
        events = (0.4, 1.4, 2.4)
        t, y, stim, _ = biphasic_train(fs=FS, duration=3.0, event_times=events, amps_pos=(factor,) * 3,
                                       amps_neg=(-0.8 * factor,) * 3, noise_sd=0.005, seed=k)
        write_labchart_txt(str(src / f"SINTETICO_r{k}.txt"), t, {"Estimulo": stim, "Respuesta": y},
                           {"Estimulo": "V", "Respuesta": "mV"}, FS)
    plantilla = AU.write_design_template([str(src)], str(tmp_path / "diseno.csv"))
    rows = open(plantilla, encoding="utf-8-sig").read().splitlines()
    assert rows[0].startswith("archivo;animal_id") and len(rows) == 5
    # el investigador la rellena (con o sin extensión; columna desconocida; un archivo sin fila)
    with open(plantilla, "w", encoding="utf-8-sig") as fh:
        fh.write("archivo;animal_id;grupo;color\n")
        fh.write("SINTETICO_r0.txt;A1;control;x\nSINTETICO_r1;A2;control;x\nSINTETICO_r2.txt;B1;tratado;x\n")
    d, av = AU.read_design(plantilla)
    assert d["SINTETICO_r1"] == {"animal_id": "A2", "grupo": "control"} and any("color" in a for a in av)
    s = AU.run_batch([str(src)], str(tmp_path / "salida"), None, design=plantilla)
    assert all(a["ok"] for a in s["archivos"])
    assert any("SINTETICO_r3.txt" in a and "no está" in a for a in s["avisos_diseno"])
    g = {(r["grupo"], r["medida"]): r for r in s["por_grupo"] if r["tipo"] == "evocados" and r["condicion"] == "(todas)"}
    assert g[("control", "pico_a_pico")]["n_animales"] == 2
    assert g[("control", "pico_a_pico")]["media"] == pytest.approx(1.8, rel=0.03)
    # r3 no tiene fila: se analiza y exporta, pero con tabla de diseño no entra en los resúmenes por grupo
    assert g[("tratado", "pico_a_pico")]["n_animales"] == 1
    assert ("(sin grupo)", "pico_a_pico") not in g
    assert s["archivos"][3]["mediciones"]
    wb = openpyxl.load_workbook(s["resumen_xlsx"])
    assert {"resumen_por_grupo", "por_animal", "avisos"} <= set(wb.sheetnames)
    from efanalyzer.io import project_io as P
    q = P.load_project(s["archivos"][0]["proyecto"])
    assert q.recordings[0].experiment["animal_id"] == "A1"
    bad = tmp_path / "mal.csv"
    bad.write_text("nombre;grupo\nx;y\n", encoding="utf-8")
    with pytest.raises(ValueError, match="archivo"):
        AU.read_design(str(bad))


def test_extracto_corto_sin_estimulo(win, tmp_path):
    """Exportación de LabChart de una sola respuesta (10 ms, con comentario): medidas sobre el extracto completo."""
    from efanalyzer.io import importers as I
    from efanalyzer.gui.automation import analyze_recording
    fs = 10000.0
    t = np.arange(100) / fs + 1310.64
    y = np.zeros(100)
    add_gaussian(y, fs, 0.004, 0.0006, 2.0)
    add_gaussian(y, fs, 0.007, 0.0006, -1.0)
    f = tmp_path / "SINTETICO_extracto.txt"
    write_labchart_txt(str(f), t, {"Canal 1": y}, {"Canal 1": "mV"}, fs)
    txt = f.read_text(encoding="utf-8").splitlines()
    txt[8] = txt[8] + "\t#* 1.5ms 20v"  # comentario de LabChart en una fila del extracto, como en los TXT reales
    f.write_text("\n".join(txt) + "\n", encoding="utf-8")
    win.add_recordings(I.import_file(str(f)))
    rep = analyze_recording(win)
    assert not rep["evocados"] and len(rep["extractos"]) == 1
    x = rep["extractos"][0]
    assert x["maximo"] == pytest.approx(2.0, abs=1e-3) and x["t_maximo_rel"] == pytest.approx(4.0, abs=0.15)
    assert x["minimo"] == pytest.approx(-1.0, abs=1e-3) and x["pico_a_pico"] == pytest.approx(3.0, abs=2e-3)
    assert any("extracto" in a for a in rep["avisos"])


def test_interferencia_de_red_y_notch_automatico(win, tmp_path):
    from efanalyzer.analysis import quality as Q
    from efanalyzer.io import importers as I
    from efanalyzer.gui.automation import analyze_recording
    events = tuple(0.5 + k for k in range(6))
    t, y, stim, _ = biphasic_train(fs=FS, duration=6.5, event_times=events, amps_pos=(1,) * 6, amps_neg=(-0.8,) * 6,
                                   noise_sd=0.005, mains_hz=60, mains_amp=0.2)
    mi = Q.mains_interference(y, FS)
    assert mi["frecuencia_hz"] == 60 and mi["amplitud"] == pytest.approx(0.2, rel=0.05)
    _, e, _ = synthetic_ecg(fs=2000.0, duration=10.0, hr_bpm=360.0, noise_sd=0.01)
    assert Q.mains_interference(e, 2000.0) is None  # armónico 10.º de 6 Hz en 60 Hz: no es la red
    f = tmp_path / "SINTETICO_red.txt"
    write_labchart_txt(str(f), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, FS)
    win.add_recordings(I.import_file(str(f)))
    rep = analyze_recording(win)
    labels = [x["senal"] for x in rep["evocados"]]
    assert len(labels) == 2 and "notch 60 Hz" in labels[1] and rep["evocados"][1]["filtrado"]
    err = [abs(x["pico_a_pico"]["media"] - 1.8) for x in rep["evocados"]]
    assert err[1] < err[0]  # el notch reduce el error que introduce la red
    analyze_recording(win)
    assert sum("notch" in d.name for d in win.project.derived) == 1  # repetir no duplica el canal


def test_preajuste_por_semejanza_entre_latidos():
    # el ECG humano del conjunto sintético (72 lpm, ruido y 50 Hz): con el preajuste de rata «pasaba», con un R desplazado
    from efanalyzer.io import importers as I
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    rec = I.import_file(os.path.join(root, "datos_sinteticos", "SINTETICO_ECG_humano_72lpm_ruido.txt"))[0]
    assert A.classify_channel(rec.channels[0].data, rec.fs)["datos"]["preajuste"] == "humano"
    _, r, _ = synthetic_ecg(fs=2000.0, duration=10.0, hr_bpm=360.0, noise_sd=0.01)
    assert A.classify_channel(r, 2000.0)["datos"]["preajuste"] == "rata"
