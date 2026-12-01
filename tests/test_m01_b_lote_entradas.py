"""M01, fase B: especie en el lote (B3), integridad de resultados (B4) y entradas mal formadas (B5).
Solo señales SINTÉTICAS generadas en la prueba."""
import os

import numpy as np
import openpyxl
import pytest

from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt

FS = 500.0


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def env(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path


@pytest.fixture
def win(env):
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _human(path, dur=12.0, p_amp=0.12, seed=3):
    rng = np.random.default_rng(seed)
    n = int(dur * FS)
    t = np.arange(n) / FS
    y = np.zeros(n)
    tr = 0.4
    while tr < dur - 0.6:
        for dt, sg, a in ((-0.16, 0.02, p_amp), (-0.03, 0.008, -0.15), (0.0, 0.010, 1.0), (0.03, 0.008, -0.25),
                          (0.27, 0.04, 0.3)):
            if a:
                add_gaussian(y, FS, tr + dt, sg, a)
        tr += 0.85
    y += rng.normal(0, 0.01, n)
    write_labchart_txt(str(path), t, {"ECG": y}, {"ECG": "mV"}, FS)
    return str(path)


def _human_profile():
    from efanalyzer.analysis import profiles as PR
    return next(p for p in PR.builtin_profiles() if p.get("especie") == "humano")


# ------------------------------------------------------------------ B3: especie en el lote
def test_lote_sin_especie_modo_advertir_deja_estado_explicito(env):
    from efanalyzer.gui.automation import run_batch
    src = _human(env / "SINTETICO_lote_a.txt")
    out = env / "salida"
    s = run_batch([src], str(out), None, species_mode="advertir")  # M02 (A2): ya no es el predeterminado
    a = s["archivos"][0]
    assert a["ok"] and a["especie"]["estado"] == "no_confirmada" and a["especie"]["modo"] == "advertir"
    assert "experimental" in a["especie"]["texto"]
    html = (out / "lote_informe.html").read_text(encoding="utf-8")
    assert "NO CONFIRMADA" in html and "sin especie confirmada" in html
    ws = openpyxl.load_workbook(out / "lote_resumen.xlsx")["archivos"]
    head = [c.value for c in ws[1]]
    row = dict(zip(head, [c.value for c in ws[2]]))
    assert row["especie_estado"] == "no_confirmada" and row["especie_modo"] == "advertir"


def test_lote_sin_especie_modo_exigir_bloquea_sin_escribir(env):
    from efanalyzer.gui.automation import run_batch
    src = _human(env / "SINTETICO_lote_b.txt")
    out = env / "salida"
    s = run_batch([src], str(out), None, species_mode="exigir")
    a = s["archivos"][0]
    assert not a["ok"] and a.get("bloqueado") and a["error"].startswith("bloqueado: especie no confirmada")
    assert not a.get("proyecto") and not a.get("mediciones")
    assert sorted(os.listdir(out)) == ["lote_informe.html", "lote_resumen.xlsx"]
    assert "bloqueados" in (out / "lote_informe.html").read_text(encoding="utf-8")


def test_lote_con_perfil_de_especie_confirmada_pasa_en_modo_exigir(env):
    from efanalyzer.gui.automation import run_batch
    src = _human(env / "SINTETICO_lote_c.txt")
    s = run_batch([src], str(env / "salida"), _human_profile(), species_mode="exigir")
    a = s["archivos"][0]
    assert a["ok"] and a["especie"]["estado"] == "confirmada" and a["especie"]["preajustes"] == ["humano"]


def test_modo_de_especie_desconocido_y_linea_de_comandos(env):
    from efanalyzer.__main__ import batch_cli
    from efanalyzer.gui.automation import run_batch
    src = _human(env / "SINTETICO_lote_d.txt")
    with pytest.raises(ValueError):
        run_batch([src], str(env / "x"), None, species_mode="deducir")
    assert batch_cli(["--lote", src, "--salida", str(env / "o1"), "--especie", "deducir"]) == 2
    assert batch_cli(["--lote", src, "--salida", str(env / "o2"), "--especie", "exigir"]) == 1
    assert batch_cli(["--lote", src, "--salida", str(env / "o3"), "--especie", "exigir",
                      "--perfil", _human_profile()["nombre"]]) == 0


# ------------------------------------------------------------------ B4: integridad de resultados
def _load(win, path, species="humano"):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment["especie"] = species
    win.add_recordings(recs)


def test_correccion_sin_recalcular_marca_el_informe_como_pendiente(win, env):
    from efanalyzer.io.report import build_report
    _load(win, _human(env / "SINTETICO_b4.txt"))
    win.auto_analyze(show=False)
    assert "PENDIENTE DE RECALCULAR" not in build_report(win.project)
    win.ecg.auto.setChecked(False)
    tf = sorted((m for m in win.project.markers if m.kind == "T_fin"), key=lambda m: m.time)[2]
    win._on_marker_moved(tf.id, tf.time + 0.030)
    html = build_report(win.project)
    assert "PENDIENTE DE RECALCULAR" in html and "pendientes de recalcular" in html
    win.ecg.compute(silent=True)
    assert "PENDIENTE DE RECALCULAR" not in build_report(win.project)


def test_valor_ausente_no_es_cero_y_exportado_igual_al_mostrado(win, env):
    """Sin onda P: PR no disponible en la tabla, vacío (no 0) en XLSX y CSV; QT exportado = QT del proyecto."""
    _load(win, _human(env / "SINTETICO_sinP.txt", p_amp=0.0))
    win.auto_analyze(show=False)
    rows = win.project.results["ecg"]["filas"]
    assert all((r.get("PR_PQ") or {}).get("valor") is None for r in rows)
    dlg = win.export_center("ecg")
    f = dlg.export(str(env / "m.xlsx"))[0]
    ws = openpyxl.load_workbook(f)["ecg"]
    head = [c.value for c in ws[1]]
    data = [dict(zip(head, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]
    assert len(data) == len(rows)
    assert all(d["Intervalo PR/PQ (ms)"] is None and d["Intervalo PR/PQ · estado"] == "no_disponible" for d in data)
    for r, d in zip(rows, data):
        a, b = r["QT"]["valor"], d["Intervalo QT (ms)"]
        assert (a is None and b is None) or b == pytest.approx(a, abs=1e-9)
    import csv
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("csv"))
    lines = open(dlg.export(str(env / "m.csv"))[0], encoding="utf-8-sig").read().splitlines()
    dlg.close()
    rd = list(csv.DictReader([ln for ln in lines if not ln.startswith("#")]))
    assert len(rd) == len(rows) and all(x["PR_PQ (ms)"] == "" and x["PR_PQ estado"] == "no_disponible" for x in rd)
    assert [float(x["QT (ms)"]) for x in rd] == pytest.approx([r["QT"]["valor"] for r in rows], abs=1e-6)


# ------------------------------------------------------------------ B5: entradas mal formadas
HDR = "Interval=\t0.001 s\nChannelTitle=\tA\tB\nRange=\t10 V\t10 V\n"


def _body(n=500):
    return "".join(f"{i * 0.001:.3f}\t{np.sin(i / 10):.4f}\t{0.1 * i:.4f}\n" for i in range(n))


def _imp(path):
    from efanalyzer.io import importers as I
    return I.import_file(str(path))


@pytest.mark.parametrize("content", ["", HDR, "hola\nesto no es\nun registro\n"])
def test_archivos_sin_datos_dan_un_error_claro(tmp_path, content):
    from efanalyzer.io.importers import ImportErrorEF
    p = tmp_path / "x.txt"
    p.write_text(content, encoding="utf-8")
    with pytest.raises(ImportErrorEF):
        _imp(p)


def test_binario_no_se_interpreta_ni_se_ejecuta(tmp_path):
    from efanalyzer.io.importers import ImportErrorEF
    p = tmp_path / "x.txt"
    p.write_bytes(bytes(range(256)) * 20)
    with pytest.raises(ImportErrorEF):
        _imp(p)


def test_canal_vacio_se_avisa(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text(HDR + "".join(f"{i * 0.001:.3f}\tNaN\t{0.1 * i:.4f}\n" for i in range(500)), encoding="utf-8")
    r = _imp(p)[0]
    assert [c.name for c in r.channels] == ["B"]
    assert any("«A»" in w and "no se importó" in w for w in r.source.warnings)


@pytest.mark.parametrize("iv", ["0", "-0.001"])
def test_intervalo_invalido_se_avisa_y_no_se_usa(tmp_path, iv):
    p = tmp_path / "x.txt"
    p.write_text(HDR.replace("0.001", iv, 1) + _body(), encoding="utf-8")
    r = _imp(p)[0]
    assert r.fs == pytest.approx(1000.0, rel=1e-6)  # deducida de la columna de tiempo
    assert any("no es un intervalo de muestreo válido" in w for w in r.source.warnings)


def test_infinitos_se_cuentan_aparte_de_los_nan(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text(HDR + _body().replace("\t0.0000\n", "\tinf\n", 1) + "0.500\t-inf\t\n", encoding="utf-8")
    r = _imp(p)[0]
    w = " ".join(r.source.warnings)
    assert "infinitos" in w
    a = next(c for c in r.channels if c.name == "A")
    assert np.isinf(np.asarray(a.data)).sum() == 1  # el dato importado no se altera


def test_tiempo_con_reinicio_se_avisa(tmp_path):
    p = tmp_path / "x.txt"
    body = "".join(f"{i * 0.001:.3f}\t1\t2\n" for i in range(300)) + "".join(f"{i * 0.001:.3f}\t1\t2\n" for i in range(50))
    p.write_text("ChannelTitle=\tA\tB\n" + "Tiempo\tA\tB\n" + body, encoding="utf-8")
    from efanalyzer.io import importers as I
    from efanalyzer.io.importers import ImportErrorEF
    try:
        r = I.import_file(str(p))[0]
    except ImportErrorEF as e:  # sin Interval= ni tiempo creciente: error explícito también es aceptable
        assert "frecuencia de muestreo" in str(e)
        return
    assert any("no es creciente" in w for w in r.source.warnings)


def test_truncado_conserva_nan_con_aviso(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text(HDR + _body() + "0.500\t0.12", encoding="utf-8")
    r = _imp(p)[0]
    assert r.n_samples == 501 and any("NaN conservados" in w for w in r.source.warnings)
