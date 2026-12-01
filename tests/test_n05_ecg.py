"""N05: fin de T e inicio de P por el método del trapecio (perfil humano) y protección de rata y ratón."""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis.common import PENDIENTE
from efanalyzer.synthetic.generators import synthetic_ecg


def test_metodos_por_especie():
    assert G.ECGConfig.from_preset("humano").t_method() == "trapecio"
    assert G.ECGConfig.from_preset("humano").p_method() == "trapecio"
    for sp in ("rata", "raton"):
        cfg = G.ECGConfig.from_preset(sp)
        assert cfg.t_method() == "tangente" and cfg.p_method() == "tangente"
    # el método elegido por el usuario manda sobre el de la especie
    assert G.ECGConfig.from_preset("rata", t_end_method="trapecio").t_method() == "trapecio"


def test_proyecto_antiguo_sin_metodo_usa_el_de_la_especie():
    d = G.ECGConfig.from_preset("rata").to_dict()
    d.pop("t_end_method"), d.pop("p_onset_method")  # configuración guardada por 0.5.0b1
    cfg = G.ECGConfig(**d)
    assert cfg.t_method() == "tangente"


def test_metodo_desconocido_rechazado():
    t, y, _ = synthetic_ecg(fs=1000.0, duration=4, hr_bpm=72, species="humano", noise_sd=0.002)
    cfg = G.ECGConfig.from_preset("humano", t_end_method="otro")
    det = G.detect_r_peaks(y, 1000.0, 0.0, cfg)
    with pytest.raises(ValueError):
        G.t_wave_assisted(y, 1000.0, 0.0, det["indices"], cfg)


def test_trapecio_gaussiana_mas_alla_de_la_tangente():
    # Gaussiana T (pico c = 0,25 s, σ = 0,04 s): la tangente corta en c + 2σ; la «rodilla» del trapecio queda
    # más lejos, donde la onda ya casi ha vuelto a la basal (entre c + 2σ y c + 3,5σ).
    fs, c, sig = 1000.0, 0.25, 0.04
    t, y, _ = synthetic_ecg(fs=fs, duration=10, hr_bpm=72, species="humano", noise_sd=0.002)
    cfg = G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = [r for r in G.t_wave_assisted(y, fs, 0.0, det["indices"], cfg) if r["estado"] == PENDIENTE]
    assert len(res) >= det["indices"].size - 1
    for r in res:
        tr = det["times"][list(det["indices"]).index(r["R_idx"])]
        assert r["metodo_fin"] == "trapecio"
        assert c + 2 * sig < r["T_fin"] - tr < c + 3.5 * sig
        assert "Vázquez-Seisdedos" in r["nota"]


def test_trapecio_onda_P_en_espejo():
    fs, c, sig = 1000.0, -0.16, 0.02
    t, y, _ = synthetic_ecg(fs=fs, duration=10, hr_bpm=72, species="humano", noise_sd=0.001)
    cfg = G.ECGConfig.from_preset("humano")
    det = G.detect_r_peaks(y, fs, 0.0, cfg)
    res = [r for r in G.p_wave_assisted(y, fs, 0.0, det["indices"], cfg) if r["estado"] == PENDIENTE]
    assert len(res) >= det["indices"].size - 1
    for r in res:
        tr = det["times"][list(det["indices"]).index(r["R_idx"])]
        assert c - 3.5 * sig < r["P_inicio"] - tr < c - 2 * sig


def test_rodilla_del_trapecio_rampa_y_meseta():
    # rampa descendente que termina en t = 50 y meseta después: la rodilla es exactamente 50
    f = np.concatenate([np.linspace(1.0, 0.0, 51), np.zeros(100)])
    assert G._trapezium_knee(f, 10, 140) == 50
    # en espejo (referencia antes del punto de máxima pendiente)
    g = f[::-1].copy()
    assert G._trapezium_knee(g, g.size - 11, g.size - 141) == g.size - 51
    assert G._trapezium_knee(f, 10, 10) is None


@pytest.mark.parametrize("sp,fs,hr", [("rata", 4000.0, 360), ("raton", 4000.0, 600)])
def test_rata_y_raton_sin_cambios(sp, fs, hr):
    # rata y ratón siguen con la tangente: mismos resultados que con el método explícito de N04
    t, y, _ = synthetic_ecg(fs=fs, duration=5, hr_bpm=hr, species=sp if sp == "rata" else "rata", noise_sd=0.002)
    base = G.ECGConfig.from_preset(sp)
    old = G.ECGConfig.from_preset(sp, t_end_method="tangente", p_onset_method="tangente")
    det = G.detect_r_peaks(y, fs, 0.0, base)
    a = G.t_wave_assisted(y, fs, 0.0, det["indices"], base)
    b = G.t_wave_assisted(y, fs, 0.0, det["indices"], old)
    assert [r["T_fin"] for r in a] == [r["T_fin"] for r in b]
    pa = G.p_wave_assisted(y, fs, 0.0, det["indices"], base)
    pb = G.p_wave_assisted(y, fs, 0.0, det["indices"], old)
    assert [r["P_inicio"] for r in pa] == [r["P_inicio"] for r in pb]
    assert G.PRESETS[sp] == {"rata": dict(low_hz=10.0, high_hz=60.0, refractory_s=0.08, refine_s=0.012,
                                          qrs_search_s=0.03, sustain_s=0.002),
                             "raton": dict(low_hz=10.0, high_hz=80.0, refractory_s=0.05, refine_s=0.008,
                                           qrs_search_s=0.02, sustain_s=0.0015)}[sp]


def test_validacion_prueba_protegida():
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools"))
    import validar_qtdb as V
    with pytest.raises(SystemExit):
        V.select_records(["sel100"], "prueba", final=False)
    import json
    with open(V.PARTICION, encoding="utf-8") as fh:
        part = json.load(fh)
    assert not set(part["desarrollo"]) & set(part["prueba"])
    assert len(part["desarrollo"]) + len(part["prueba"]) == 105


def test_xlsx_danado_da_aviso_claro(tmp_path):
    from efanalyzer.io import importers as I
    p = tmp_path / "danado.xlsx"
    p.write_bytes(b"esto no es un libro de Excel")
    with pytest.raises(I.ImportErrorEF, match="XLSX válido"):
        I.import_file(str(p))
    with pytest.raises(I.ImportErrorEF):
        I.xlsx_sheets(str(p))


def test_tiempo_sin_frecuencia_explica_la_causa(tmp_path):
    from efanalyzer.io import importers as I
    p = tmp_path / "reinicio.txt"
    p.write_text("\n".join(f"{(i % 100) / 1000}\t{i}" for i in range(500)), encoding="utf-8")
    with pytest.raises(I.ImportErrorEF, match="No se pudo deducir"):
        I.import_file(str(p))


def test_plantilla_asimetrica_cubre_el_fin_de_T_humano():
    fs = 1000.0
    t, y, _ = synthetic_ecg(fs=fs, duration=12, hr_bpm=100, species="humano", noise_sd=0.002)
    cfg = G.ECGConfig.from_preset("humano")
    rt = G.detect_r_peaks(y, fs, 0.0, cfg)["times"]
    rr = float(np.median(np.diff(rt)))
    pre, post = G.TEMPLATE_WINDOW_FRAC["humano"]
    q = G.beat_quality(y, fs, 0.0, list(rt), pre * rr, post_window_s=post * rr)
    assert q["t_ms"][0] == pytest.approx(-pre * rr * 1000, abs=1.0)
    assert q["t_ms"][-1] == pytest.approx(post * rr * 1000, abs=1.0)
    # sin post_window_s, simétrica como antes
    q2 = G.beat_quality(y, fs, 0.0, list(rt), pre * rr)
    assert q2["t_ms"][-1] == pytest.approx(-q2["t_ms"][0], abs=1.0)
    assert G.TEMPLATE_WINDOW_FRAC["rata"] == (0.45, 0.45) and G.TEMPLATE_WINDOW_FRAC["raton"] == (0.45, 0.45)


def test_selector_de_metodo_y_proyectos_antiguos(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    try:
        g = w.ecg
        g.preset.setCurrentIndex(g.preset.findData("humano"))
        assert g.config().t_method() == "trapecio" and "sin ajustar" in g.adj_lbl.text()
        g.fidm.setCurrentIndex(g.fidm.findData("tangente"))
        cfg = g.config()
        assert cfg.t_method() == "tangente" and cfg.p_method() == "tangente"
        assert "tangente (base: trapecio)" in g.adj_lbl.text()
        st = g.get_state()
        assert st["fidm"] == "tangente"
        g._apply_preset()  # restablecer: vuelve al método base
        assert g.config().t_method() == "trapecio"
        g.set_state(st)
        assert g.config().t_method() == "tangente"
        # estado guardado por 0.5.0b1 (sin «fidm»): se abre con la tangente para reproducir sus resultados
        old = {k: v for k, v in st.items() if k != "fidm"}
        g.fidm.setCurrentIndex(0)
        g.set_state(old)
        assert g.config().t_method() == "tangente"
        g.set_state({})  # sin estado: no cambia nada
        assert g.config().t_method() == "tangente"
    finally:
        w.project.dirty = False
        w.close()
