"""N06: regresión de los defectos encontrados con los ECG humanos del laboratorio (datos sintéticos).

DEF-N06-02 (P0): la especie confirmada (metadatos o perfil) manda sobre la propuesta por la forma de la señal.
DEF-N06-01 (P1): el análisis automático y el perfil humano usan el método base de la especie (trapecio en humano);
                 un estado guardado antes de 0.6.0 conserva la tangente.
P2: el traslado desde el promedio ajusta cada latido aunque haya deriva de basal, y distingue «ajustado» de
    «copiado» en marcadores y filas.
DEF-N06-03 (P3): la exportación Windows-1252 sustituye símbolos con equivalente y lo lista; sin equivalente, falla
                 sin dejar archivo.
P4: falsa saturación por redondeo; revisión de la posición de R.
"""
import numpy as np
import pytest

from efanalyzer.analysis import auto as A
from efanalyzer.analysis import ecg as G
from efanalyzer.analysis import quality as Q
from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt

FS = 1000.0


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


def _human_txt(path, hr=72, dur=12.0, seed=1):
    t, y, _ = synthetic_ecg(fs=FS, duration=dur, hr_bpm=hr, species="humano", noise_sd=0.002, seed=seed)
    write_labchart_txt(str(path), t, {"Canal 1": y}, {"Canal 1": "mV"}, FS)  # nombre sin «ECG», como en N06
    return str(path)


def _classifier_proposes_rat(monkeypatch):
    """Simula lo ocurrido con H05, H06 y H09: el clasificador propone el preajuste de rata para un ECG humano."""
    orig = A.classify_recording

    def fake(*a, **k):
        out = orig(*a, **k)
        for c in out:
            if c["funcion"] == A.ECG:
                c["datos"] = dict(c["datos"], preajuste="rata")
        return out
    monkeypatch.setattr(A, "classify_recording", fake)


def _human_profile():
    from efanalyzer.analysis import profiles as PR
    return next(p for p in PR.builtin_profiles() if p.get("especie") == "humano")


# --------------------------------------------------------------------------- P0: especie
def test_perfil_humano_fija_la_especie_aunque_la_forma_proponga_rata(win, tmp_path, monkeypatch):
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.io import importers as I
    _classifier_proposes_rat(monkeypatch)
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt")))
    win.apply_profile(_human_profile())
    rep = analyze_recording(win)
    e = rep["ecg"][0]
    assert e["preajuste"] == "humano" and e["especie_confirmada"] == "humano"
    assert e["origen_especie"].startswith("perfil")
    assert win.project.results["ecg_deteccion"]["config"]["preset"] == "humano"
    assert not any("especie no confirmada" in r["tipo"] for r in rep["revisar"])


def test_sin_especie_confirmada_se_avisa(win, tmp_path, monkeypatch):
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.io import importers as I
    _classifier_proposes_rat(monkeypatch)
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt")))
    rep = analyze_recording(win)
    e = rep["ecg"][0]
    # sin metadatos ni perfil se mantiene la propuesta (comportamiento de rata sin cambios), pero ya no en silencio
    assert e["preajuste"] == "rata" and e["especie_confirmada"] is None
    assert any(r["tipo"].startswith("especie no confirmada") for r in rep["revisar"])
    assert any("especie no confirmada" in a for a in rep["avisos"])


def test_metadatos_mandan_y_conflicto_con_el_perfil(win, tmp_path, monkeypatch):
    from efanalyzer.gui.automation import analyze_recording, species_of
    from efanalyzer.io import importers as I
    _classifier_proposes_rat(monkeypatch)
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt")))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    assert species_of(rec, win.project) == ("humano", "metadatos del registro")
    rep = analyze_recording(win)
    assert rep["ecg"][0]["preajuste"] == "humano"
    # metadatos «rata» y perfil humano: mandan los metadatos y se avisa
    rec.experiment["especie"] = "rata"
    win.apply_profile(_human_profile())
    rep = analyze_recording(win)
    assert rep["ecg"][0]["preajuste"] == "rata"
    assert any("no coincide con la del perfil" in a for a in rep["avisos"])


def test_lote_con_perfil_humano_usa_humano_y_trapecio(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.automation import run_batch
    from efanalyzer.io import project_io as P
    _classifier_proposes_rat(monkeypatch)
    src = tmp_path / "entrada"
    src.mkdir()
    _human_txt(src / "SINTETICO_1.txt", hr=65)
    s = run_batch([str(src)], str(tmp_path / "salida"), _human_profile())
    assert all(a["ok"] for a in s["archivos"])
    pr = P.load_project(s["archivos"][0]["proyecto"])
    cfg = pr.results["ecg_deteccion"]["config"]
    assert cfg["preset"] == "humano"
    assert G.ECGConfig(**cfg).t_method() == "trapecio" and G.ECGConfig(**cfg).p_method() == "trapecio"


def test_panel_manual_carga_la_especie_confirmada_y_el_recalculo_no_cambia(win, tmp_path):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt")))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    g = win.ecg
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()  # acción nueva: pasa al preajuste humano y lo registra
    assert g.preset.currentData() == "humano"
    assert win.project.results["ecg_deteccion"]["config"]["preset"] == "humano"
    assert "preajuste_ajustado_a_especie" in [e.action for e in win.project.log]
    # recálculo de lo ya marcado con otro preajuste: no cambia nada, solo avisa
    g.preset.setCurrentIndex(g.preset.findData("rata"))
    g.compute(silent=True)
    assert g.preset.currentData() == "rata"
    assert "no coincide con la especie confirmada" in win.project.results["ecg"]["advertencias"][0]


def test_rata_sin_especie_sigue_igual(win, tmp_path):
    """Registro de rata sin metadatos ni perfil: el clasificador propone rata como antes (tests de N02)."""
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.io import importers as I
    t, y, _ = synthetic_ecg(fs=4000.0, duration=4.0, hr_bpm=360.0, species="rata", noise_sd=0.005)
    f = tmp_path / "SINTETICO_rata.txt"
    write_labchart_txt(str(f), t, {"ECG": y}, {"ECG": "mV"}, 4000.0)
    win.add_recordings(I.import_file(str(f)))
    rep = analyze_recording(win)
    assert rep["ecg"][0]["preajuste"] == "rata" and rep["ecg"][0]["metodo_fin_T"] == "tangente"


# --------------------------------------------------------------------------- P1: método
def test_perfil_humano_lleva_el_metodo_base():
    p = _human_profile()
    assert p["paneles"]["ecg"]["fidm"] == "" and p["version"] == "3"


def test_automatico_humano_usa_trapecio_y_respeta_el_metodo_historico(win, tmp_path):
    from efanalyzer.gui.automation import analyze_recording
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt")))
    win.current_recording().experiment["especie"] = "humano"
    rep = analyze_recording(win)
    assert rep["ecg"][0]["metodo_fin_T"] == "trapecio" and rep["ecg"][0]["metodo_inicio_P"] == "trapecio"
    # estado de panel guardado antes de 0.6.0 (sin «fidm»): se reproduce con la tangente
    win.ecg.set_state({"preset": "humano"})
    assert win.ecg.fidm.currentData() == "tangente"
    rep = analyze_recording(win)
    assert rep["ecg"][0]["metodo_fin_T"] == "tangente"


# --------------------------------------------------------------------------- P2: traslado
def _beats_with_offsets(shift_ms=3.0, offset_sd=0.5, seed=0):
    fs = 2000.0
    t, y, _ = synthetic_ecg(fs=fs, duration=20.0, hr_bpm=60, species="humano", noise_sd=0.001, seed=seed)
    cfg = G.ECGConfig.from_preset("humano")
    idx = G.detect_r_peaks(y, fs, 0.0, cfg)["indices"]
    rng = np.random.default_rng(seed)
    x = y.copy()
    bounds = np.r_[0, (idx[:-1] + idx[1:]) // 2, x.size]
    for a, b in zip(bounds[:-1], bounds[1:]):
        x[a:b] += rng.normal(0, offset_sd)  # desplazamiento de basal distinto en cada latido (como en N06)
    return fs, x, idx


def test_traslado_ajusta_con_deriva_de_basal():
    fs, x, idx = _beats_with_offsets()
    q = G.beat_quality(x, fs, 0.0, list(idx / fs), 0.45, post_window_s=0.65)
    # con desplazamientos de basal la DE sin corregir supera el rango del tramo del QRS
    j = int(np.argmin(np.abs(q["t_ms"] - (-30.0))))
    assert np.ptp(q["media"][j - 24:j + 25]) < 4 * np.nanmean(q["de"][j - 24:j + 25])
    old = G.propagate_fiducials(x, fs, 0.0, idx, q["t_ms"], q["media"], {"QRS_inicio": -30.0},
                                template_sd=q["de"])  # criterio anterior (rata y ratón): todo copiado
    assert all("sin forma distinguible" in b["QRS_inicio"]["nota"] for b in old)
    prop = G.propagate_fiducials(x, fs, 0.0, idx, q["t_ms"], q["media"], {"QRS_inicio": -30.0},
                                 template_sd=q["de"], flat_reference="forma")
    notes = [b["QRS_inicio"]["nota"] for b in prop]
    assert not any("sin forma distinguible" in n for n in notes)
    assert sum("sin refinamiento" not in n for n in notes) >= 0.5 * len(notes)


def test_tramo_realmente_plano_se_copia():
    fs, x, idx = _beats_with_offsets(offset_sd=0.0)
    x = x + np.random.default_rng(3).normal(0, 0.05, x.size)  # ruido mayor que la forma en la basal
    q = G.beat_quality(x, fs, 0.0, list(idx / fs), 0.45, post_window_s=0.65)
    prop = G.propagate_fiducials(x, fs, 0.0, idx, q["t_ms"], q["media"], {"P_fin": -400.0}, template_sd=q["de"],
                                 flat_reference="forma")
    assert all("sin forma distinguible" in b["P_fin"]["nota"] for b in prop if b["P_fin"]["t"] is not None)


def test_marcadores_y_filas_distinguen_ajustado_de_copiado(win, tmp_path):
    from efanalyzer.io import importers as I
    win.add_recordings(I.import_file(_human_txt(tmp_path / "SINTETICO_h.txt", dur=15.0)))
    rec = win.current_recording()
    rec.experiment["especie"] = "humano"
    g = win.ecg
    g.sig.setCurrentIndex(g.sig.findData(f"orig:{rec.channels[0].id}"))
    g.detect()
    y = np.asarray(rec.channels[0].data)
    rms = g._r_markers(rec.channels[0].id)
    q = G.beat_quality(y, rec.fs, rec.t0, [m.time for m in rms], 0.4, post_window_s=0.6)
    summ = g.apply_template_fiducials(q, {"QRS_inicio": -40.0, "T_fin": 330.0}, search_ms=0.0)  # 0 ms: todo copiado
    assert summ["QRS_inicio"]["ajustados"] == 0 and summ["QRS_inicio"]["sin_refinar"] == summ["QRS_inicio"]["asignados"]
    asis = [m for m in win.project.markers if m.origin == "asistido" and m.kind in ("QRS_inicio", "T_fin")]
    assert asis and all(m.label == "plantilla: copiado" for m in asis)
    rows = win.project.results["ecg"]["filas"]
    with_qt = [r for r in rows if r["QT"]["valor"] is not None]
    assert with_qt and all("T_fin" in r["marcadores_copiados"] for r in with_qt)
    assert all("copiada de la plantilla" in r["QT"]["nota"] for r in with_qt)
    assert all(r["QT"]["estado"] == "pendiente_revision" for r in with_qt)
    assert win.project.results["ecg"]["resumen"]["latidos_con_marcadores_copiados"] >= len(with_qt)
    summ = g.apply_template_fiducials(q, {"QRS_inicio": -40.0}, search_ms=5.0)
    labs = {m.label.split(" ")[1] for m in win.project.markers if m.origin == "asistido" and m.kind == "QRS_inicio"}
    assert labs <= {"ajustado", "copiado"} and summ["QRS_inicio"]["ajustados"] + summ["QRS_inicio"]["sin_refinar"] \
        == summ["QRS_inicio"]["asignados"]


# --------------------------------------------------------------------------- P3: Windows-1252
def test_windows_1252_sustituye_y_lista(tmp_path):
    from efanalyzer.io import text_export as T
    head = ["TQ (ms)", "TQ nota", "QTc nota"]
    rows = [[512.0, "TQ = QRS_inicio(latido siguiente) − T_fin", "Fridericia: QTc = QT / ∛(RR en s)"]]
    rep = {}
    p = tmp_path / "ansi.txt"
    assert T.write_rows(str(p), head, rows, "tab_ansi", {"aviso": "≥ 2 ms"}, report=rep) == 1
    txt = p.read_text(encoding="cp1252")
    assert "QRS_inicio(latido siguiente) - T_fin" in txt and "QT / raíz cúbica de (RR en s)" in txt
    assert ">= 2 ms" in txt and "# caracteres_sustituidos" in txt and "U+2212" in txt and "U+221B" in txt
    assert set(rep["sustituidos"]) == {"−", "∛", "≥"}
    # UTF-8: nada cambia
    p8 = tmp_path / "utf8.txt"
    T.write_rows(str(p8), head, rows, "tab")
    assert "−" in p8.read_text(encoding="utf-8") and "caracteres_sustituidos" not in p8.read_text(encoding="utf-8")


def test_windows_1252_sin_equivalente_falla_sin_archivo(tmp_path):
    from efanalyzer.io import text_export as T
    p = tmp_path / "ansi.txt"
    with pytest.raises(T.ExportEncodingError, match="UTF-8"):
        T.write_rows(str(p), ["nota"], [["símbolo ☃ sin equivalente"]], "tab_ansi")
    assert not p.exists() and not (tmp_path / "ansi.txt.part").exists()


def test_windows_1252_en_senales(tmp_path):
    from efanalyzer.io import text_export as T
    p = tmp_path / "s.txt"
    t = np.arange(5) / 1000.0
    T.write_signals(str(p), t, {"ΔV": np.zeros(5)}, {"ΔV": "mV"}, "tab_ansi")
    txt = p.read_text(encoding="cp1252")
    assert "Delta V (mV)" in txt and "U+0394" in txt


# --------------------------------------------------------------------------- P4: saturación y posición de R
def test_meseta_por_redondeo_no_es_saturacion():
    fs = 10000.0
    _, y, _ = synthetic_ecg(fs=fs, duration=6.0, hr_bpm=70, species="humano", noise_sd=0.0)
    yq = np.round(y, 3)  # 3 decimales, como las exportaciones de N06
    tipos = {h["tipo"] for h in Q.check_channel(yq, fs, 0.0, "c", "mV")}
    assert "posible_saturacion" not in tipos
    clip = np.minimum(yq, 0.8 * yq.max())
    f = {h["tipo"]: h for h in Q.check_channel(clip, fs, 0.0, "c", "mV")}
    assert f["posible_saturacion"]["valor"] >= 5
    # con el rango de adquisición conocido y lejos: no es saturación del conversor, sino posible artefacto
    f = {h["tipo"]: h for h in Q.check_channel(clip, fs, 0.0, "c", "mV", acq_range=10.0)}
    assert "posible_saturacion" not in f and f["meseta_en_extremo"]["nivel"] == "aviso"
    # en el rango: saturación como antes
    f = {h["tipo"] for h in Q.check_channel(clip, fs, 0.0, "c", "mV", acq_range=float(clip.max()) / 0.995)}
    assert "posible_saturacion" in f


def _qrs_template(fs, kind, n=12, rr=0.8):
    """Latidos con complejo QS (solo negativo) o RS (R positiva pequeña y S negativa grande)."""
    t = np.arange(int(n * rr * fs)) / fs
    x = np.zeros_like(t)
    for k in range(n):
        c = 0.4 + k * rr
        x += -1.0 * np.exp(-0.5 * ((t - c) / 0.008) ** 2)
        if kind == "RS":
            x += 0.7 * np.exp(-0.5 * ((t - (c - 0.03)) / 0.006) ** 2)
    return x


def test_r_negativa_qs_no_es_error_y_rs_avisa():
    fs = 1000.0
    for kind, frase in (("QS", "no es un error por sí mismo"), ("RS", "puede estar en S")):
        x = _qrs_template(fs, kind)
        det = G.detect_r_peaks(x, fs, 0.0, G.ECGConfig.from_preset("humano"))
        assert det["polaridad"] == "negativa"
        rv = G.r_placement_review(x, fs, det["indices"], det["polaridad"])
        assert len(rv["global"]) == 1 and frase.lower() in rv["global"][0].lower()


def test_r_prematuro_distinto_y_baja_amplitud():
    fs = 1000.0
    _, y, _ = synthetic_ecg(fs=fs, duration=10.0, hr_bpm=60, species="humano", noise_sd=0.001)
    idx = list(G.detect_r_peaks(y, fs, 0.0, G.ECGConfig.from_preset("humano"))["indices"])
    fake = idx[4] + int(0.3 * fs)  # «R» sobre la onda T del latido 5
    idx2 = sorted(idx + [fake])
    k = idx2.index(fake)
    r = [0.99] * len(idx2)
    r[k] = 0.4
    rv = G.r_placement_review(y, fs, idx2, "positiva", r, list(range(len(idx2))))
    item = next(i for i in rv["latidos"] if i["latido"] == k)
    assert any("posible R sobre T" in a for a in item["avisos"])
    assert any("baja amplitud" in a for a in item["avisos"])
    assert all(i["latido"] == k for i in rv["latidos"])  # los latidos normales no se marcan


def test_criterio_de_forma_por_especie():
    # rata y ratón conservan el criterio anterior hasta tener anotaciones de referencia de esas especies
    assert G.FLAT_REFERENCE == {"humano": "forma", "rata": "de_plantilla", "raton": "de_plantilla"}
    with pytest.raises(ValueError):
        G.propagate_fiducials(np.zeros(100), 1000.0, 0.0, [50], np.arange(-10, 11), np.zeros(21), {}, flat_reference="x")


def test_extremo_aislado_en_ecg_se_avisa():
    # el redondeo no oculta un artefacto: un pico aislado muy por encima de los latidos da aviso (solo en ECG)
    _, y, _ = synthetic_ecg(fs=FS, duration=10.0, hr_bpm=72, species="humano", noise_sd=0.005)
    assert "extremo_aislado" not in {h["tipo"] for h in Q.check_channel(y, FS, 0.0, "c", "mV", role="ecg")}
    y2 = np.round(y, 3)
    y2[5000:5003] = 4.0 * y.max()
    f = {h["tipo"]: h for h in Q.check_channel(y2, FS, 0.0, "c", "mV", acq_range=10.0, role="ecg")}
    assert f["extremo_aislado"]["nivel"] == "aviso" and f["extremo_aislado"]["tiempos_s"] == [5.0]
    # fuera de un canal ECG (p. ej. respuestas evocadas escasas) no se aplica
    assert "extremo_aislado" not in {h["tipo"] for h in Q.check_channel(y2, FS, 0.0, "c", "mV")}


def test_plantilla_del_automatico_usa_la_ventana_de_la_especie():
    # DEF-N06-04: con RR corto el fin de T humano quedaba en el borde de una plantilla de ±0,45·RR
    fs = 1000.0
    _, y, _ = synthetic_ecg(fs=fs, duration=15.0, hr_bpm=85, species="humano", noise_sd=0.002)
    for sp, (pre, post) in (("humano", (0.45, 0.65)), ("rata", (0.45, 0.45))):
        cfg = G.ECGConfig.from_preset(sp)
        idx = list(G.detect_r_peaks(y, fs, 0.0, G.ECGConfig.from_preset("humano"))["indices"])
        tf = A.template_fiducials(y, fs, idx, cfg)
        rr = float(np.median(np.diff(idx))) / fs * 1000.0
        t = tf["plantilla"]["t_ms"]
        assert t[0] == pytest.approx(-pre * rr, abs=2.0) and t[-1] == pytest.approx(post * rr, abs=2.0)
    cfg = G.ECGConfig.from_preset("humano")
    tf = A.template_fiducials(y, fs, idx, cfg)
    q = tf["plantilla"]
    prop = G.propagate_fiducials(y, fs, 0.0, np.asarray(idx), q["t_ms"], q["media"], {"T_fin": tf["offsets_ms"]["T_fin"]},
                                 template_sd=q["de"], flat_reference="forma")
    assert not any("borde de la plantilla" in b["T_fin"]["nota"] for b in prop)
