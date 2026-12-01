"""P02 (P0, puerta G1): «Resultados ECG» y la barra de contexto siempre muestran el resultado del registro y canal
activos, nunca el último cálculo de otro registro.

Defecto de P01 (ledger n.º 11): con dos registros, al pasar de A (calculado) a B (sin calcular) la tabla y el
resumen seguían mostrando las filas de A mientras la barra decía «sin calcular en este registro». Las exportaciones
ya iban por registro. Solo datos SINTÉTICOS generados aquí; nombres ficticios.
"""
import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def dialogs(monkeypatch):
    """Ningún cuadro modal puede quedar abierto en una prueba sin pantalla: se registran y se responde por defecto."""
    from PySide6 import QtWidgets
    seen = []
    MB = QtWidgets.QMessageBox

    def fake(kind, ret):
        def f(*a, **k):
            seen.append((kind, " ".join(str(x) for x in a[1:3])))
            return ret
        return f
    monkeypatch.setattr(MB, "information", staticmethod(fake("information", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "warning", staticmethod(fake("warning", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "critical", staticmethod(fake("critical", MB.StandardButton.Ok)))
    monkeypatch.setattr(MB, "question", staticmethod(fake("question", MB.StandardButton.Yes)))
    return seen


@pytest.fixture
def win(app, tmp_path, monkeypatch, dialogs):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def _write(tmp_path, tag, hr, seed, dur=8.0, two_leads=False, noise_only=False):
    fs = 1000.0
    _, e, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr, species="rata", noise_sd=0.005, seed=seed)
    if noise_only:
        e = np.random.default_rng(seed).normal(0, 0.005, e.size)
    t = np.arange(e.size) / fs
    chans, units = {"ECG": e}, {"ECG": "mV"}
    if two_leads:
        _, e2, _ = synthetic_ecg(fs=fs, duration=dur, hr_bpm=hr * 1.25, species="rata", noise_sd=0.005, seed=seed + 7)
        chans["ECG2"] = e2
        units["ECG2"] = "mV"
    p = tmp_path / f"SINTETICO_{tag}.txt"
    write_labchart_txt(str(p), t, chans, units, fs)
    return str(p)


def _add(win, path, name=None, especie="rata"):
    from efanalyzer.io import importers as I
    recs = I.import_file(path)
    for r in recs:
        r.experiment["especie"] = especie
        if name:
            r.name = name
    win.add_recordings(recs)
    return recs[0].id


def _activate(win, rid):
    win.rec_id = rid
    win.refresh_all(reset_view=True)


def _compute(win, rid):
    _activate(win, rid)
    win.ecg.detect()
    win.ecg.compute(silent=True)


def _per(win, rid, senal="ECG"):
    out = [r for r in (win.project.results.get("ecg_por_registro") or {}).values()
           if r.get("recording_id") == rid and r.get("senal", "").split(" ")[0] == senal]
    assert len(out) == 1, out
    return out[0]


def _shown_rows(win):
    return win.tbl_ecg.model_.rowCount()


def _warn(win):
    return win.tbl_ecg._bar.warn.text() if win.tbl_ecg._bar is not None else ""


def _bar(win):
    from efanalyzer.gui.context_bar import context_items
    return {k: v for k, v, _ in context_items(win)}


def _n_calc(win):
    return sum(1 for e in win.project.log if e.action == "calcular_ecg")


# ---------------------------------------------------------------- 1. A calculado, B sin calcular
def test_b_sin_calcular_no_muestra_resultados_de_a(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    n_a = len(_per(win, a)["filas"])
    assert _shown_rows(win) == n_a > 0
    _activate(win, b)
    assert _bar(win)["ECG"].startswith("sin calcular")
    assert _shown_rows(win) == 0, "la tabla conserva las filas de otro registro"
    txt = win.sum_ecg.text()
    assert "sin calcular" in txt and win.project.recording(a).name not in txt
    assert win.active_result("ecg") is None
    # A conserva sus resultados
    _activate(win, a)
    assert _shown_rows(win) == n_a
    assert win.project.recording(a).name in win.sum_ecg.text()


# ---------------------------------------------------------------- 2. A y B calculados, alternar sin recalcular
def test_alternar_a_b_recupera_cada_resultado_sin_recalcular(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    _compute(win, b)
    na, nb = len(_per(win, a)["filas"]), len(_per(win, b)["filas"])
    assert na != nb
    n0 = _n_calc(win)
    for rid, n in ((a, na), (b, nb), (a, na), (b, nb)):
        _activate(win, rid)
        assert _shown_rows(win) == n
        assert win.active_result("ecg") is _per(win, rid)
        assert win.project.recording(rid).name in win.sum_ecg.text()
        assert _bar(win)["Registro"].startswith(win.project.recording(rid).name)
        assert _bar(win)["ECG"] in ("al día", "calculado")
        assert _bar(win)["Latidos"].startswith(str(n))
    assert _n_calc(win) == n0, "cambiar de registro no debe recalcular"


# ---------------------------------------------------------------- 3. Mismo nombre, ids distintos
def test_mismo_nombre_resultados_aislados_por_id(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1), name="RATA_01")
    c = _add(win, _write(tmp_path, "CCQX", 480, 3), name="RATA_01")
    _compute(win, a)
    _activate(win, c)
    assert _shown_rows(win) == 0
    _compute(win, c)
    na, nc = len(_per(win, a)["filas"]), len(_per(win, c)["filas"])
    assert na != nc
    _activate(win, a)
    assert _shown_rows(win) == na and win.active_result("ecg") is _per(win, a)
    _activate(win, c)
    assert _shown_rows(win) == nc and win.active_result("ecg") is _per(win, c)


# ---------------------------------------------------------------- 4. Guardar y reabrir
def test_guardar_y_reabrir_recupera_resultados_y_estado(win, tmp_path):
    from efanalyzer.io import project_io as P
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    _compute(win, b)
    na, nb = len(_per(win, a)["filas"]), len(_per(win, b)["filas"])
    _activate(win, a)
    path = str(tmp_path / "proyecto_p02.efproj")
    win.project.path = path
    assert win.save_project()
    win.project.dirty = False
    win.open_project(path)
    assert win.rec_id == a
    assert _shown_rows(win) == na
    assert _bar(win)["ECG"] in ("al día", "calculado")
    # la vista usa la entrada por registro (la que va a los informes), no una copia suelta del último cálculo
    assert win.active_result("ecg") is _per(win, a)
    _activate(win, b)
    assert _shown_rows(win) == nb and win.active_result("ecg") is _per(win, b)
    # una marca de revisión hecha tras reabrir llega a la entrada que se exporta
    win.set_review_state("ecg", [0], "revisado")
    assert _per(win, b)["filas"][0]["estado_revision"] == "revisado"
    assert P  # importado para documentar el formato usado


# ---------------------------------------------------------------- 5. Multicanal
def test_cambiar_de_canal_no_reutiliza_resultados(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1, two_leads=True))
    _activate(win, a)
    i1 = next(i for i in range(win.ecg.sig.count()) if win.ecg.sig.itemText(i).startswith("ECG "))
    win.ecg.sig.setCurrentIndex(i1)
    win.ecg.detect()
    win.ecg.compute(silent=True)
    n1 = _shown_rows(win)
    assert n1 > 0
    i2 = next(i for i in range(win.ecg.sig.count()) if win.ecg.sig.itemText(i).startswith("ECG2 "))
    win.ecg.sig.setCurrentIndex(i2)
    assert _shown_rows(win) == 0
    bar = _bar(win)
    assert bar["ECG"].startswith("sin calcular en este canal")
    assert "ECG" in bar["ECG"]  # dice en qué canal sí hay resultados
    win.ecg.sig.setCurrentIndex(i1)
    assert _shown_rows(win) == n1


# ---------------------------------------------------------------- 6. Excluir, quitar
def test_excluir_conserva_y_quitar_depura_solo_lo_suyo(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    _compute(win, b)
    na, nb = len(_per(win, a)["filas"]), len(_per(win, b)["filas"])
    win.set_recording_in_outputs(b, False)
    _activate(win, b)
    assert _shown_rows(win) == nb, "excluir del informe no borra ni oculta el cálculo"
    win.remove_recording(b)
    assert win.rec_id == a
    assert _shown_rows(win) == na and win.active_result("ecg") is _per(win, a)
    assert all(r.get("recording_id") != b for r in win.project.results["ecg_por_registro"].values())


# ---------------------------------------------------------------- 8. Cambiar especie
def test_cambiar_especie_solo_invalida_su_registro(win, tmp_path):
    from efanalyzer.core.scope import invalidate_species_results
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    _compute(win, b)
    assert invalidate_species_results(win.project.results, a, "rata", "raton") == 1
    assert _per(win, a).get("invalidado") and not _per(win, b).get("invalidado")
    _activate(win, b)
    assert "INVALIDADO" not in _warn(win)
    _activate(win, a)
    assert "INVALIDADO" in _warn(win)


# ---------------------------------------------------------------- 9. Proyecto histórico sin id
def test_resultado_historico_sin_registro_no_se_atribuye(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    legacy = dict(_per(win, a))
    legacy.pop("recording_id")
    res = win.project.results
    res.pop("ecg_por_registro")
    res["ecg"] = legacy
    for rid in (a, b):
        _activate(win, rid)
        assert _shown_rows(win) == 0, "un resultado sin registro no se muestra como si fuera de este"
    # con id declarado, solo en su registro
    legacy["recording_id"] = a
    _activate(win, b)
    assert _shown_rows(win) == 0
    _activate(win, a)
    assert _shown_rows(win) == len(legacy["filas"])


# ---------------------------------------------------------------- 10. Cálculo que termina con otro registro activo
def test_calculo_de_a_no_se_muestra_en_b(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, b)
    nb = len(_per(win, b)["filas"])
    _compute(win, a)  # «último cálculo» = A
    _activate(win, b)
    assert _shown_rows(win) == nb
    assert win.project.results["ecg"]["recording_id"] == a  # el último cálculo sigue siendo A...
    assert win.active_result("ecg") is _per(win, b)       # ...pero la vista es la de B


# ---------------------------------------------------------------- 11. Exportar después de alternar
def test_exportar_tras_alternar_coincide_con_cada_registro(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, a)
    _compute(win, b)
    for rid in (a, b, a):
        _activate(win, rid)
    tabs = win.measurement_tables()
    by = {}
    for row in tabs["ecg"]:
        by[row["registro_id"]] = by.get(row["registro_id"], 0) + 1
    assert by == {a: len(_per(win, a)["filas"]), b: len(_per(win, b)["filas"])}


# ---------------------------------------------------------------- 12. Avisos de calidad por registro
def test_aviso_de_calidad_queda_en_su_registro(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1, dur=20.0, noise_only=True))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _compute(win, b)
    _compute(win, a)
    assert any("coherentes" in x for x in _per(win, a).get("advertencias") or [])
    _activate(win, b)
    assert "coherentes" not in win.sum_ecg.text() and "coherentes" not in win.sum_ecg.toolTip()
    assert not any("coherentes" in v for v in _bar(win).values())
    assert "REQUIERE REVISIÓN" not in win.sum_ecg.text() and "Revisión" not in _bar(win)


# ---------------------------------------------------------------- P02 (T2): el aviso D3 se ve en la vista
def test_aviso_requiere_revision_visible_en_resumen_y_barra(win, tmp_path):
    a = _add(win, _write(tmp_path, "AAQX", 300, 1, dur=20.0, noise_only=True))
    _compute(win, a)
    before = [(r.get("RR") or {}).get("valor") for r in _per(win, a)["filas"]]
    assert "REQUIERE REVISIÓN" in win.sum_ecg.text()
    assert any("coherentes" in t for t in win.sum_ecg.toolTip().splitlines())
    assert _bar(win)["Revisión"].startswith("REQUIERE REVISIÓN")
    # solo texto: los valores no cambian al mostrarse
    _activate(win, a)
    assert [(r.get("RR") or {}).get("valor") for r in _per(win, a)["filas"]] == before


# ---------------------------------------------------------------- evocados: misma regla por registro
def test_evocados_de_a_no_se_muestran_en_b(win, tmp_path):
    from efanalyzer.synthetic.generators import biphasic_train
    fs = 2000.0
    t, y, stim, _ = biphasic_train(fs=fs, duration=6.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                   amps_pos=(1, 0.8, 1.2, 1, 1), amps_neg=(-1, -0.8, -1.2, -1, -1),
                                   noise_sd=0.005, seed=5)
    p = tmp_path / "SINTETICO_EVQX.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y}, {"Estimulo": "V", "Respuesta": "mV"}, fs)
    a = _add(win, str(p))
    b = _add(win, _write(tmp_path, "BBZW", 420, 2))
    _activate(win, a)
    win.auto_analyze(show=False, ask_species=False)
    n_a = win.tbl_ev.model_.rowCount()
    assert n_a > 0
    _activate(win, b)
    assert win.tbl_ev.model_.rowCount() == 0 and "sin calcular" in win.sum_ev.text()
    _activate(win, a)
    assert win.tbl_ev.model_.rowCount() == n_a
