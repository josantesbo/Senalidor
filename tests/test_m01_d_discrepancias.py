"""M01 (EXP02/EXP03): delineación individual experimental y motivo de revisión «discrepancia entre la medida del
latido y la plantilla». Solo señales SINTÉTICAS. La revisión no cambia marcadores ni valores."""
import numpy as np
import pytest

from efanalyzer.analysis import ecg as G
from efanalyzer.analysis import ecg_individual as EI
from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt

FS = 500.0


def _ecg(dur=20.0, odd_every=0, seed=5):
    """ECG humano sintético; odd_every = k → cada k latidos la T es mucho más ancha y tardía."""
    rng = np.random.default_rng(seed)
    n = int(dur * FS)
    y = np.zeros(n)
    tr, k, odd = 0.5, 0, []
    while tr < dur - 0.7:
        tw = (0.27, 0.04, 0.3)
        if odd_every and k % odd_every == odd_every - 1:
            tw = (0.36, 0.07, 0.3)
            odd.append(tr)
        for dt, sg, a in ((-0.16, 0.02, 0.12), (-0.03, 0.008, -0.15), (0.0, 0.010, 1.0), (0.03, 0.008, -0.25), tw):
            add_gaussian(y, FS, tr + dt, sg, a)
        tr += 0.85
        k += 1
    return y + rng.normal(0, 0.005, n), odd


def test_individual_acepta_lo_coincidente_y_marca_ambiguo_lo_demas():
    y, odd = _ecg(odd_every=4)
    cfg = G.ECGConfig.from_preset("humano")
    out = EI.delineate_beats(y, FS, cfg)
    st = out["estados"]
    assert len(st) == len(out["latidos"]) == out["R"].size
    tf = [s["T_fin"][0] for s in st]
    assert tf.count("individual") >= len(tf) // 2
    r = out["R"]
    odd_beats = {int(np.argmin(np.abs(r - t))) for t in odd}
    amb = {i for i, s in enumerate(tf) if s == "ambiguo"}
    assert amb and amb <= odd_beats | {0, len(tf) - 1}
    strict = EI.delineate_beats(y, FS, cfg, strict=True)
    for i in amb:
        assert strict["latidos"][i]["T_fin"] is None and out["latidos"][i]["T_fin"] is not None
    # ningún valor inventado: si no hay ni medida individual ni plantilla, no hay valor
    for row, s in zip(out["latidos"], st):
        for k, (state, _) in s.items():
            assert (row[k] is None) == (state == "no_disponible")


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


def _load(win, tmp_path, y, species):
    from efanalyzer.io import importers as I
    p = tmp_path / f"SINTETICO_{species}.txt"
    write_labchart_txt(str(p), np.arange(y.size) / FS, {"ECG": y}, {"ECG": "mV"}, FS)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = species
    win.add_recordings(recs)


def test_analisis_automatico_lista_las_discrepancias_sin_cambiar_marcadores(win, tmp_path):
    from efanalyzer.gui import automation as AU
    y, odd = _ecg(odd_every=4)
    _load(win, tmp_path, y, "humano")
    rep = win.auto_analyze(show=False)
    rep = rep if isinstance(rep, dict) else win.project.results["analisis_automatico"][win.rec_id]
    info = rep["ecg"][0]["discrepancias_metodos"]
    assert info["evaluado"] and info["latidos_con_discrepancia"] >= 1
    items = [r for r in rep["revisar"] if "plantilla" in r["tipo"] or "medida propia" in r["tipo"]]
    assert items and all(r["t"] is not None for r in items)
    flagged = {round(r["t"], 2) for r in items}
    assert any(min(abs(t - o) for o in odd) < 0.05 for t in flagged)
    # la revisión no toca marcadores ni filas
    before = sorted((m.id, m.kind, m.time) for m in win.project.markers)
    rows = repr(win.project.results["ecg"]["filas"])
    rec = win.current_recording()
    c = next(ch for ch in rec.channels if ch.role == "ecg")
    rms = sorted((m for m in win.project.markers if m.kind == "R" and m.channel_id == c.id), key=lambda m: m.time)
    AU._method_discrepancies(win, rec, c, np.asarray(c.data), [rec.index_of_time(m.time) for m in rms], rms,
                             G.ECGConfig.from_preset("humano"), {}, {"revisar": [], "avisos": []})
    assert sorted((m.id, m.kind, m.time) for m in win.project.markers) == before
    assert repr(win.project.results["ecg"]["filas"]) == rows


def test_en_rata_no_se_evalua(win, tmp_path):
    from efanalyzer.gui import automation as AU
    info = {}
    AU._method_discrepancies(win, None, None, np.zeros(10), [1, 2, 3], [1, 2, 3], G.ECGConfig.from_preset("rata"),
                             info, {"revisar": [], "avisos": []})
    assert info["discrepancias_metodos"]["evaluado"] is False
