"""M02, fase F1: informe breve. Solo datos SINTÉTICOS generados en la prueba (con identificadores ficticios)."""
import os

import pytest

from efanalyzer.synthetic.generators import biphasic_train, synthetic_ecg, write_labchart_txt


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


@pytest.fixture
def analyzed(win, tmp_path):
    from efanalyzer.io import importers as I
    fs = 4000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=6.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                   amps_pos=(1, 0.8, 1.2, 1, 1), amps_neg=(-1, -0.8, -1.2, -1, -1), noise_sd=0.005)
    _, e, _ = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=300.0, noise_sd=0.005)
    # identificador ficticio que simula un dato personal en el nombre del archivo y en las notas
    p = tmp_path / "SINTETICO_PerezGomez_Juan_rata07.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    recs = I.import_file(str(p))
    for r in recs:
        r.experiment.update(especie="rata", animal_id="RATA-JPG-07", notas="nota libre de Juan Pérez")
    win.add_recordings(recs)
    win.auto_analyze(show=False)
    return win


def test_cifras_del_breve_coinciden_con_el_resumen_del_programa(analyzed):
    from efanalyzer.io.report import brief_stats
    res = analyzed.project.results
    (r,) = res["ecg_por_registro"].values()
    for k in ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ"):
        s = brief_stats(r["filas"], k)
        assert s["n"] == r["resumen"][f"{k}_n"]
        if s["n"]:
            assert s["media"] == pytest.approx(r["resumen"][f"{k}_media_ms"], rel=1e-12)
        assert 0 <= s["disponibilidad_pct"] <= 100
    (ev,) = res["evocados_por_senal"].values()
    for k in ("pico_a_pico", "duracion_respuesta", "area_neta"):
        s = brief_stats(ev["filas"], k)
        assert s["n"] == ev["resumen"][k]["n"]
        assert s["media"] == pytest.approx(ev["resumen"][k]["media"], rel=1e-12)


def test_no_disponible_no_cuenta_como_cero():
    from efanalyzer.io.report import brief_stats
    rows = [{"QRS": {"valor": 80.0, "unidad": "ms", "estado": "automatica"}},
            {"QRS": {"valor": None, "unidad": "ms", "estado": "no_disponible"}},
            {"QRS": {"valor": 100.0, "unidad": "ms", "estado": "pendiente_revision"}},
            {"QRS": {"valor": 500.0, "unidad": "ms", "estado": "automatica"}, "excluido": {"motivo": "artefacto"}}]
    s = brief_stats(rows, "QRS")
    assert s["n"] == 2 and s["n_incluidos"] == 3 and s["media"] == 90.0
    assert s["disponibilidad_pct"] == pytest.approx(200 / 3)
    assert s["estados"] == {"automatica": 1, "no_disponible": 1, "pendiente_revision": 1}


def test_breve_seudonimizado_sin_fugas(analyzed, tmp_path):
    from efanalyzer.io.report import build_brief_report
    html = build_brief_report(analyzed.project)
    for leak in ("PerezGomez", "Juan", "RATA-JPG-07", "nota libre", str(tmp_path), "Pérez"):
        assert leak not in html, leak
    assert "seudonimizado" in html and "n medidos" in html and "Disponib." in html
    assert "Informe breve" in html


def test_breve_html_y_pdf_desde_la_interfaz(analyzed, tmp_path):
    out = analyzed.export_brief_report(str(tmp_path / "breve.html"), anonymize=True)
    txt = open(out, encoding="utf-8").read()
    assert "Informe breve" in txt and "ECG" in txt and "Evocados" in txt
    pdf = analyzed.export_brief_report(str(tmp_path / "breve.pdf"), anonymize=True)
    data = open(pdf, "rb").read()
    assert data.startswith(b"%PDF")
    # 1 o 2 páginas
    n_pages = data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") + data.count(b"/Type/Page\n")
    assert 1 <= max(n_pages, data.count(b"/Type /Page") - data.count(b"/Type /Pages")) <= 2
    assert analyzed.project.log[-1].action == "exportar_informe"
    with pytest.raises(ValueError):
        analyzed.export_report(str(tmp_path / "x.html"), False, modality="resumido")


def test_creditos_en_acerca_de_e_informes(win, analyzed):
    from efanalyzer import APP_CREATOR, APP_LAB, APP_REVIEWER
    from efanalyzer.io.report import build_brief_report, build_report
    # M03: grafía literal del mensaje del creador (pendiente de confirmación)
    assert APP_CREATOR == "Jose Antonio Espinosa Bolaños" and "Lopez y Lopez" in APP_LAB
    assert APP_REVIEWER == "M.C. Fausto Atonal Flores"
    for html in (build_brief_report(analyzed.project), build_report(analyzed.project)):
        assert APP_CREATOR in html and APP_REVIEWER in html
    from efanalyzer.__main__ import splash_pixmap
    assert not splash_pixmap().isNull()
