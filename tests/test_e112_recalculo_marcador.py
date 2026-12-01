"""1.2.0: el marcador ECG añadido a mano entra en la medición en todos los casos que vio Isac con 1.1.1.

En 1.1.1 el marcador aparecía pero la medición no:
- en proyectos hechos con versiones anteriores (0.6…1.0) el resultado no guarda todos sus parámetros y no se
  recalculaba (solo un aviso discreto en la barra de estado);
- si el latido ya tenía un marcador asistido o automático de ese tipo más cerca del R, el manual se ignoraba;
- si el canal tenía R pero aún no se había calculado el ECG, no pasaba nada.
Datos SINTÉTICOS."""
import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Ok)
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    w.resize(1366, 740)
    w.show()
    app.processEvents()
    yield w
    w.project.dirty = False
    w.close()


def _human(win, tmp_path, analyze=True):
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=40.0, hr_bpm=70, rr_jitter_ms=25, species="humano", noise_sd=0.01,
                            seed=7)
    t = np.arange(e.size) / 1000.0
    f = str(tmp_path / "SINTETICO_ECG_HUMANO.txt")
    write_labchart_txt(f, t, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(f)[0]
    rec.experiment.update(especie="humano")
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    if analyze:
        win.auto_analyze(show=False, ask_species=False)
    return rec


def _res(win):
    return next(iter((win.project.results.get("ecg_por_registro") or {}).values()))


def _beat_without_qrs_fin(win, rec):
    rows = _res(win)["filas"]
    i = next(k for k, r in enumerate(rows) if (r.get("QRS") or {}).get("valor") is None
             and "QRS_fin" in str((r.get("QRS") or {}).get("nota")))
    t_r = sorted(m.time for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id)[i]
    return i, t_r


def _click(win, app, kind, t):
    win.set_marker_kind(kind, activate=True)
    win._on_plot_clicked(t, win.view.traces[0].key)
    app.processEvents()


def test_proyecto_de_version_anterior_si_recalcula(win, tmp_path, app):
    """Resultado guardado por 0.6–1.0: sin umbrales NNx ni fórmula QTc guardados. Antes: no se recalculaba."""
    rec = _human(win, tmp_path)
    for res in win.project.results["ecg_por_registro"].values():
        (res.get("hrv") or {}).get("politica", {}).pop("thresholds_ms", None)
        (res.get("resumen") or {}).pop("QTc_formula", None)
    assert win.ecg.stored_target(_res(win)) is not None, "un resultado antiguo con su configuración debe recalcularse"
    i, t_r = _beat_without_qrs_fin(win, rec)
    _click(win, app, "QRS_fin", t_r + 0.040)
    qrs = _res(win)["filas"][i]["QRS"]
    assert qrs["valor"] is not None and 60 <= qrs["valor"] <= 110, qrs


def test_manual_manda_sobre_asistido_del_mismo_latido(win, tmp_path, app):
    """El latido ya tiene QRS_fin asistido; el usuario pone el suyo más lejos del R. Antes ganaba el asistido."""
    rec = _human(win, tmp_path)
    rows = _res(win)["filas"]
    i = next(k for k, r in enumerate(rows) if (r.get("QRS") or {}).get("valor") is not None)
    before = rows[i]["QRS"]["valor"]
    r_ids = sorted((m for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id),
                   key=lambda m: m.time)
    t_r = r_ids[i].time
    auto_fin = [m for m in win.project.markers if m.kind == "QRS_fin" and t_r < m.time < r_ids[i + 1].time]
    assert auto_fin and all(m.origin != "manual" for m in auto_fin)
    t_new = max(m.time for m in auto_fin) + 0.020
    _click(win, app, "QRS_fin", t_new)
    row = _res(win)["filas"][i]
    assert row["QRS"]["valor"] == pytest.approx(before + 20.0, abs=1.5), row["QRS"]
    assert "QRS_fin" in row["marcadores_corregidos"]


def test_sin_calculo_previo_calcula_al_anadir(win, tmp_path, app):
    """Canal con R detectados pero sin ECG calculado: al añadir QRS_inicio y QRS_fin aparece la medición."""
    rec = _human(win, tmp_path, analyze=False)
    win.ecg.detect() if hasattr(win.ecg, "detect") else None
    rs = sorted(m.time for m in win.project.markers if m.kind == "R" and m.recording_id == rec.id)
    if len(rs) < 2:
        pytest.skip("el panel no expone la detección de R por separado")
    win.project.results.pop("ecg_por_registro", None)
    win.project.results.pop("ecg", None)
    win.project.markers = [m for m in win.project.markers if m.kind not in ("QRS_inicio", "QRS_fin")]
    t_r = rs[5]
    _click(win, app, "QRS_inicio", t_r - 0.040)
    _click(win, app, "QRS_fin", t_r + 0.045)
    res = win.project.results.get("ecg_por_registro")
    assert res, "debe calcularse el ECG del canal al añadir el marcador"
    qrs = _res(win)["filas"][5]["QRS"]
    assert qrs["valor"] == pytest.approx(85.0, abs=1.5), qrs


def test_aviso_claro_si_no_se_puede_medir(win, tmp_path, app):
    """Sin R en el canal no hay latidos: el programa lo dice en un mensaje visible, no solo en la barra de estado."""
    rec = _human(win, tmp_path, analyze=False)
    win.project.markers = [m for m in win.project.markers if m.recording_id != rec.id]
    seen = []
    win._marker_feedback = lambda title, text: seen.append(text)
    _click(win, app, "QRS_fin", rec.t0 + 2.0)
    assert seen and "R" in seen[-1], seen


def test_mensaje_con_el_valor_medido(win, tmp_path, app):
    rec = _human(win, tmp_path)
    i, t_r = _beat_without_qrs_fin(win, rec)
    msgs = []
    orig = win.status
    win.status = lambda txt, *a, **k: (msgs.append(txt), orig(txt, *a, **k))
    _click(win, app, "QRS_fin", t_r + 0.040)
    assert any(f"Latido {i + 1}" in m and "QRS" in m and "ms" in m for m in msgs), msgs
