"""Detección morfológica sin canal de estímulo: verdad conocida en señales SINTÉTICAS."""
import numpy as np
import pytest

from efanalyzer.analysis import morph as M
from efanalyzer.synthetic.generators import biphasic_train

FS = 10000.0


def _train(times, noise=0.01, amp=1.0, dur=None, seed=0):
    dur = dur or (max(times) + 0.5 if len(times) else 2.0)
    t, y, _, truth = biphasic_train(fs=FS, duration=dur, event_times=tuple(times), amps_pos=tuple(amp for _ in times),
                                    amps_neg=tuple(-amp for _ in times), noise_sd=0.0)
    rng = np.random.default_rng(seed)
    return t, y + rng.normal(0, noise, y.size)


def _onsets(times):
    """Inicio aproximado de la respuesta del generador (el evento es el estímulo)."""
    return np.asarray(times)


def test_detecta_todos_sin_duplicados():
    times = [0.3, 0.7, 1.25, 1.9, 2.2, 3.05]
    t, y = _train(times)
    r = M.detect_responses(y, FS, t[0])
    sc = M.score_detections([e["t_inicio_s"] for e in r["eventos"]], _onsets(times), tol_s=0.01)
    assert sc["aciertos"] == len(times) and sc["falsos_positivos"] == 0 and sc["duplicados"] == 0
    # una respuesta bifásica es UN evento aunque cruce el umbral dos veces
    assert len(r["eventos"]) == len(times)


def test_sin_eventos_y_solo_ruido():
    rng = np.random.default_rng(3)
    y = rng.normal(0, 0.01, int(5 * FS))
    r = M.detect_responses(y, FS)
    assert r["eventos"] == []
    assert M.detect_responses(np.zeros(1000), FS)["eventos"] == []
    assert M.detect_responses(np.full(1000, np.nan), FS)["eventos"] == []


def test_deriva_lenta_no_dispara():
    times = [0.5, 1.5, 2.5]
    t, y = _train(times, dur=3.0)
    y = y + 2.0 * np.sin(2 * np.pi * 0.2 * t)  # deriva mucho mayor que las respuestas
    r = M.detect_responses(y, FS, t[0])
    sc = M.score_detections([e["t_inicio_s"] for e in r["eventos"]], times, tol_s=0.01)
    assert sc["aciertos"] == 3 and sc["falsos_positivos"] == 0


def test_picos_aislados_y_saturacion_se_rechazan_con_motivo():
    times = [0.5, 1.5]
    t, y = _train(times, dur=2.5)
    y[int(1.0 * FS)] = 5.0  # pico de una muestra
    y[int(2.0 * FS):int(2.0 * FS) + 30] = y.max() + 3.0  # meseta en el extremo: saturación
    r = M.detect_responses(y, FS, t[0])
    assert len(r["eventos"]) == 2
    motivos = " ".join(x["motivo"] for x in r["rechazados"])
    assert "pico aislado" in motivos and "saturación" in motivos


def test_refractario_conserva_el_mayor():
    t, y = _train([0.5, 0.512], dur=1.0, amp=0.5)
    y2 = _train([0.512], dur=1.0, amp=1.0)[1]
    r = M.detect_responses(y + y2, FS, t[0], M.MorphConfig(merge_ms=1.0, refractory_ms=20.0))
    assert len(r["eventos"]) == 1
    assert any("de otro evento mayor" in x["motivo"] for x in r["rechazados"])


@pytest.mark.parametrize("seed", range(5))
def test_polaridad_invertida_y_ruido_moderado(seed):
    times = [0.4, 1.1, 1.8]
    t, y = _train(times, noise=0.05, seed=seed)
    r = M.detect_responses(-y, FS, t[0])
    sc = M.score_detections([e["t_inicio_s"] for e in r["eventos"]], times, tol_s=0.01)
    assert sc["aciertos"] == 3 and sc["falsos_positivos"] == 0


def test_puntuacion():
    sc = M.score_detections([1.0, 1.001, 2.0, 5.0], [1.0, 2.0, 3.0], tol_s=0.01)
    assert sc == {"verdaderos": 3, "detectados": 4, "aciertos": 2, "omisiones": 1, "falsos_positivos": 1,
                  "duplicados": 1, "error_medio_ms": pytest.approx(0.0), "error_max_abs_ms": pytest.approx(0.0)}


def test_analisis_automatico_sin_estimulo_usa_la_forma(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    from efanalyzer.gui import automation as AU
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import write_labchart_txt
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    times = [0.45, 1.2, 2.35, 2.9, 4.05]  # irregulares: una serie periódica idéntica puede parecer un ECG
    t, y = _train(times, noise=0.01, dur=4.5)
    p = tmp_path / "SINTETICO_sin_estimulo.txt"
    write_labchart_txt(str(p), t, {"Nervio": y}, {"Nervio": "mV"}, FS)
    w = MainWindow()
    try:
        w.add_recordings(I.import_file(str(p)))
        w.current_recording().channels[0].role = "electrofisiologia"
        rep = AU.analyze_recording(w)
        assert any("por la forma" in x for x in rep["pasos"])
        assert any("sin canal de estímulo" in a for a in rep["avisos"])
        assert sum(1 for r in rep["revisar"] if r["tipo"] == "evento detectado por su forma") == 5
        res = w.project.results["evocados"]
        assert len(res["filas"]) == 5
        pp = [r["pico_a_pico"]["valor"] for r in res["filas"]]
        assert np.allclose(pp, 2.0, atol=0.1)
        assert w.project.results["deteccion_morfologica"][w.rec_id]["version"] == M.ALGORITHM_VERSION
    finally:
        w.project.dirty = False
        w.close()


def test_respuestas_grandes_no_se_confunden_con_cambios_de_nivel():
    times = [0.5, 0.9, 1.6]
    t, y = _train(times, noise=0.002, amp=20.0, dur=2.0)  # 10 000 veces el ruido
    r = M.detect_responses(y, FS, t[0])
    assert len(r["eventos"]) == 3, r["rechazados"]


def test_rampa_es_tendencia_exacta_y_escalon_se_rechaza():
    n = int(2 * FS)
    ramp = np.linspace(-3, 5, n)
    assert np.allclose(M.robust_trend(ramp, FS, 200.0), ramp, atol=1e-9)
    rng = np.random.default_rng(4)
    y = rng.normal(0, 0.01, n)
    y[n // 2:] += 1.0
    r = M.detect_responses(y, FS)
    assert r["eventos"] == []
    assert any("escalón" in x["motivo"] or "más de" in x["motivo"] for x in r["rechazados"])


def test_proyecto_con_resultados_de_n03_se_guarda_y_reabre(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    from efanalyzer.gui import automation as AU
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    from efanalyzer.io import project_io as P
    from efanalyzer.synthetic.generators import write_labchart_txt
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    t, y = _train([0.45, 1.2, 2.35, 2.9, 4.05], noise=0.01, dur=4.5)
    p = tmp_path / "SINTETICO_guardar.txt"
    write_labchart_txt(str(p), t, {"Nervio": y, "Otro": y * 0.5}, {"Nervio": "mV", "Otro": "mV"}, FS)
    w = MainWindow()
    try:
        w.add_recordings(I.import_file(str(p)))
        for c in w.current_recording().channels:
            c.role = "electrofisiologia"
        AU.analyze_recording(w)
        w.set_review_state("evocados", [0], "revisado")
        k = f"orig:{w.current_recording().channels[1].id}"
        w.set_channel_color(k, "#123456")
        w.set_display_units({"amplitud": "µV"})
        out = str(tmp_path / "n03.efproj")
        P.save_project(w.project, out)
        q = P.load_project(out)
        assert q.results["deteccion_morfologica"][w.rec_id]["version"] == M.ALGORITHM_VERSION
        assert q.results["ui_canales"]["props"][k]["color"] == "#123456"
        assert any(e["estado"] == "revisado" for v in q.results["revision"].values() for e in v)
        assert q.results["evocados"]["filas"][0]["estado_revision"] == "revisado"

        w._load(q)
        w.res_tabs.setCurrentIndex(0)
        w.tbl_ev.selectRow(0)
        assert w.view._overlay_items
    finally:
        w.project.dirty = False
        w.close()
