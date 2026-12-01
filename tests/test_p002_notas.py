"""P0-02 (1A): las notas de intervalos no disponibles conservan todas las causas (datos sintéticos).

Con M02, un intervalo que necesita un marcador excluido por estar separado de su latido por otro R recibe una nota
que lo explica. Esa nota no debe borrar otras causas del mismo intervalo (p. ej. «falta marcador: QRS_inicio»)
ni repetir el mismo texto. No cambia valores ni estados.
"""
import pytest

from efanalyzer.analysis import overlay as O
from test_m02_asociacion import _add_r, _propagate, _setup, _t_peak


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


def _r_falso_tras_el_traslado(win, tmp_path, k=5):
    """R añadido sobre el pico de T del latido k DESPUÉS del traslado: el latido del R falso no tiene marcadores
    propios y el T_pico/T_fin del latido k quedan detrás de él."""
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    rms0 = g._r_markers(rec.channels[0].id)
    _add_r(win, rec, _t_peak(rec, rms0[k].time))
    g.compute(silent=True)
    rms = g._r_markers(rec.channels[0].id)
    i = next(j for j, m in enumerate(rms) if abs(m.time - rms0[k].time) < 1e-9)
    return rec, g, i, win.project.results["ecg"]["filas"]


def test_nota_conserva_falta_qrs_inicio_y_marcador_interceptado(win, tmp_path):
    """Caso mínimo de P0-01: en el latido del R falso, QT no tiene QRS_inicio propio y su T_fin es del latido
    anterior. Antes, la nota solo decía lo segundo."""
    _, _, i, rows = _r_falso_tras_el_traslado(win, tmp_path)
    qt = rows[i + 1]["QT"]
    assert qt["valor"] is None and qt["estado"] == "no_disponible"
    assert "falta marcador: QRS_inicio" in qt["nota"], qt["nota"]
    assert f"T_fin del latido {i + 1} queda detrás del R siguiente" in qt["nota"], qt["nota"]


def test_nota_sin_textos_repetidos_y_varios_motivos(win, tmp_path):
    """Tp–Te del latido propietario: T_pico y T_fin interceptados a la vez; cada causa una sola vez."""
    _, _, i, rows = _r_falso_tras_el_traslado(win, tmp_path)
    for row in (rows[i], rows[i + 1]):
        for k in ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ"):
            nota = row[k].get("nota", "")
            for frase in ("T_fin del latido", "T_pico del latido", "falta marcador"):
                assert nota.count(frase) <= 1, (k, nota)
    tp = rows[i]["Tp_Te"]["nota"]
    assert "T_pico del latido" in tp and "T_fin del latido" in tp, tp
    assert "falta marcador" not in tp, tp  # ambos marcadores existen: solo están fuera de su latido


def test_ausencia_simple_sin_cambios(win, tmp_path):
    """Sin R intermedio, un marcador que falta conserva la nota de siempre."""
    rec, g = _setup(win, tmp_path)
    rms = _propagate(win, rec, g)
    win.project.markers = [m for m in win.project.markers if not (m.group == rms[4].id and m.kind == "T_fin")]
    g.compute(silent=True)
    rows = win.project.results["ecg"]["filas"]
    assert rows[4]["QT"]["nota"] == "falta marcador: T_fin"
    assert rows[4]["TQ"]["nota"] == "falta marcador: T_fin"


def test_registro_limpio_sin_notas_de_conflicto(win, tmp_path):
    rec, g = _setup(win, tmp_path)
    _propagate(win, rec, g)
    rows = win.project.results["ecg"]["filas"]
    assert not any("queda detrás" in (r[k].get("nota") or "") for r in rows for k in ("QT", "TQ", "Tp_Te"))


def test_notas_no_cambian_valores_ni_estados(win, tmp_path):
    """Las notas son la única diferencia con la regla de M02: valores y estados iguales."""
    _, g, _, rows = _r_falso_tras_el_traslado(win, tmp_path)
    antes = [{k: (r[k]["valor"], r[k]["estado"]) for k in ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ")} for r in rows]
    g.compute(silent=True)
    rows2 = g.host.project.results["ecg"]["filas"]
    assert antes == [{k: (r[k]["valor"], r[k]["estado"]) for k in ("QRS", "PR_PQ", "QT", "Tp_Te", "TQ")} for r in rows2]


def test_explicar_ausencias_funcion_pura():
    beats = [{"QRS_inicio": 1}, {}, {"QRS_inicio": 1, "T_fin": 1}]
    fuera = {("T_fin", 0): "A", ("T_fin", 1): "A"}
    assert O.explain_unavailable([("QRS_inicio", 1), ("T_fin", 1)], 1, beats, fuera) == "falta marcador: QRS_inicio; A"
    assert O.explain_unavailable([("QRS_inicio", 0), ("T_fin", 0)], 0, beats, fuera) == "A"
    assert O.explain_unavailable([("T_fin", 0), ("QRS_inicio", 1)], 0, beats, fuera) == \
        "falta marcador: QRS_inicio (latido siguiente); A"
    assert O.explain_unavailable([("QRS_inicio", 2), ("T_fin", 2)], 2, beats, fuera) is None  # nada que explicar
    assert O.explain_unavailable([("T_fin", 2), ("QRS_inicio", 3)], 2, beats, fuera) is None  # fuera de rango
