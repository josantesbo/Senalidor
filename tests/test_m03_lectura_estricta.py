"""M03, fase 2: lectura estricta de investigación. Solo señales SINTÉTICAS. No cambia ningún valor normal."""
import numpy as np
import pytest

from efanalyzer.analysis import strict_reading as SR
from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt

FS = 500.0


def _row(t, qrs, qt, excl=False):
    r = {"t_R": {"valor": t}, "QRS": {"valor": qrs, "unidad": "ms", "estado": "automatica"},
         "QT": {"valor": qt, "unidad": "ms", "estado": "pendiente_revision"},
         "PR_PQ": {"valor": None, "unidad": "ms", "estado": "no_disponible"}}
    if excl:
        r["excluido"] = {"motivo": "artefacto"}
    return r


def test_solo_cuentan_latidos_con_los_dos_fiduciales_coincidentes():
    rows = [_row(1.0, 80, 400), _row(2.0, 90, 420), _row(3.0, 100, 600), _row(4.0, 85, 410, excl=True)]
    st = {1.0: {"QRS_inicio": "coincide", "QRS_fin": "coincide", "T_fin": "coincide"},
          2.0: {"QRS_inicio": "coincide", "QRS_fin": "coincide", "T_fin": "discrepa"},
          3.0: {"QRS_inicio": "coincide", "QRS_fin": "sin_medida", "T_fin": "coincide"},
          4.0: {"QRS_inicio": "coincide", "QRS_fin": "coincide", "T_fin": "coincide"}}
    s = SR.strict_summary(rows, st)["intervalos"]
    assert s["QRS"]["n_estricto"] == 2 and s["QRS"]["n_lectura_normal"] == 3 and s["QRS"]["media"] == 85.0
    assert s["QT"]["n_estricto"] == 2 and s["QT"]["media"] == 500.0  # latidos 1 y 3; el 4 está excluido
    assert s["QRS"]["cobertura_pct"] == pytest.approx(200 / 3)
    assert s["PR_PQ"]["n_lectura_normal"] == 0 and s["PR_PQ"]["media"] is None  # ausente ≠ 0


def _ecg(dur=20.0, odd_every=4, seed=5):
    rng = np.random.default_rng(seed)
    n = int(dur * FS)
    y = np.zeros(n)
    tr, k = 0.5, 0
    while tr < dur - 0.7:
        tw = (0.36, 0.07, 0.3) if odd_every and k % odd_every == odd_every - 1 else (0.27, 0.04, 0.3)
        for dt, sg, a in ((-0.16, 0.02, 0.12), (-0.03, 0.008, -0.15), (0.0, 0.010, 1.0), (0.03, 0.008, -0.25), tw):
            add_gaussian(y, FS, tr + dt, sg, a)
        tr += 0.85
        k += 1
    return y + rng.normal(0, 0.005, n)


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def test_analisis_automatico_humano_guarda_la_lectura_estricta_sin_cambiar_valores(win, tmp_path):
    from efanalyzer.io import importers as I
    from efanalyzer.io.report import build_brief_report, build_report
    y = _ecg()
    p = tmp_path / "SINTETICO_estricta.txt"
    write_labchart_txt(str(p), np.arange(y.size) / FS, {"ECG": y}, {"ECG": "mV"}, FS)
    recs = I.import_file(str(p))
    for r in recs:
        r.experiment["especie"] = "humano"
    win.add_recordings(recs)
    rep = win.auto_analyze(show=False)
    rep = rep if isinstance(rep, dict) else win.project.results["analisis_automatico"][win.rec_id]
    res = win.project.results["ecg"]
    ls = res.get("lectura_estricta")
    assert ls and rep["ecg"][0]["lectura_estricta"] is ls
    qt = ls["intervalos"]["QT"]
    assert qt["n_lectura_normal"] == res["resumen"]["QT_n"]
    assert 0 < qt["n_estricto"] < qt["n_lectura_normal"]  # las T anchas cada 4 latidos discrepan
    # la lectura normal no cambia: misma media que el resumen del programa
    vals = [r["QT"]["valor"] for r in res["filas"] if r.get("excluido") is None and r["QT"]["valor"] is not None]
    assert np.mean(vals) == pytest.approx(res["resumen"]["QT_media_ms"])
    for html in (build_report(win.project), build_brief_report(win.project)):
        assert "Lectura estricta (investigación)" in html and "no es una validación clínica" in html

    # la misma lectura llega a la exportación de mediciones (coherencia pantalla-exportación)
    rows_x = win.measurement_tables()["ecg_lectura_estricta"]
    qt_x = next(r for r in rows_x if r["intervalo"] == "QT")
    assert qt_x["n_estricto"] == qt["n_estricto"] and qt_x["media_ms"] == pytest.approx(qt["media"])


def test_etiquetas_de_fiduciales_cortas_y_procedencia_en_el_tooltip(win, tmp_path):
    """M03 (fase 5): la nota «plantilla: ajustado…» ya no se dibuja en la gráfica (las etiquetas se solapaban)."""
    from efanalyzer.gui.signal_view import MARKER_SHORT
    from efanalyzer.io import importers as I
    y = _ecg(dur=8.0)
    p = tmp_path / "SINTETICO_etiquetas.txt"
    write_labchart_txt(str(p), np.arange(y.size) / FS, {"ECG": y}, {"ECG": "mV"}, FS)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "humano"
    win.add_recordings(recs)
    win.auto_analyze(show=False)
    win.view.set_x_range(2.0, 4.0)
    # E110: los marcadores del ECG solo se rotulan en el latido elegido; se elige uno dentro de la vista
    rows = win.active_result("ecg")["filas"]
    i = next(k for k, r in enumerate(rows) if 2.5 <= (r["t_R"]["valor"] or 0) <= 3.5)
    win._on_result_row("ecg", i)
    win.redraw_markers()
    seen = labelled = 0
    for mid, items in win.view._markers.items():
        kind, _ch, label, _o, _s = win.view._marker_info[mid]
        for _p, ln in items:
            if label.startswith("plantilla"):
                # la procedencia va en el tooltip, tenga o no rótulo
                assert "plantilla" in ln.toolTip() or "promedio" in ln.toolTip()
                seen += 1
            lab = getattr(ln, "label", None)
            if lab is None or kind in ("evento", "nota"):
                continue
            assert lab.format == MARKER_SHORT.get(kind, kind)
            labelled += 1
    assert seen and labelled
