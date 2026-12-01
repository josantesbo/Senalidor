"""S100 (S5, puerta G3): tabla de resultados legible (queja de Isac) sin cambiar los datos.

Grupos de columnas, columna «Estado», vistas predefinidas, columnas de identificación fijas, decimales por unidad,
ayuda científica por celda y zoom. El texto que devuelve el modelo y los datos no cambian. Datos SINTÉTICOS.
"""
import numpy as np
import pytest

from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setattr(MB, "question", staticmethod(lambda *a, **kw: MB.StandardButton.Yes))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    from efanalyzer.io import importers as I
    _, e, _ = synthetic_ecg(fs=1000.0, duration=8.0, hr_bpm=72, species="humano", noise_sd=0.005, seed=4)
    p = tmp_path / "SINTETICO_H.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    recs = I.import_file(str(p))
    recs[0].experiment["especie"] = "humano"
    w.add_recordings(recs)
    w.rec_id = recs[0].id
    w.refresh_all(reset_view=True)
    w.auto_analyze(show=False, ask_species=False)
    w.show_ecg_results()
    yield w
    w.project.dirty = False
    w.close()


def test_orden_y_grupos(win):
    from efanalyzer.gui import table_style as TS
    t = win.tbl_ecg
    keys = t.model_.keys
    assert keys[:2] == ["n", "t_R"]
    assert keys.index("RR") < keys.index("PR_PQ") < keys.index(TS.STATE_KEY)
    assert TS.group_of("ecg", "QT") == "Intervalos" and TS.group_of("ecg", "t_R") == "Identificación"
    assert isinstance(t.horizontalHeader(), TS.GroupedHeader) and t.horizontalHeader().band() > 0
    # cada grupo es contiguo (la franja de grupos no se parte)
    groups = [TS.group_of("ecg", k) for k in keys]
    seen = []
    for g in groups:
        if not seen or seen[-1] != g:
            assert g not in seen, groups
            seen.append(g)


def test_vistas_y_columnas_fijas(win):
    from efanalyzer.gui import table_style as TS
    t = win.tbl_ecg
    assert t.preset == TS.DEFAULT_PRESET
    k = t.model_.keys
    assert not t.isColumnHidden(k.index("QT")) and t.isColumnHidden(k.index("marcadores_copiados"))
    t.apply_preset("Esencial")
    assert t.isColumnHidden(k.index("PR_PQ")) and not t.isColumnHidden(k.index("QTc"))
    t.apply_preset(TS.COMPLETE)
    assert not any(t.isColumnHidden(j) for j in range(len(k)))
    # columnas de identificación fijas: «Latido» y «Tiempo de R»
    assert t.frozen is not None and t.frozen.cols == [k.index("n"), k.index("t_R")]
    t.set_column_visible("t_R", False)
    assert t.frozen.cols == [k.index("n")] and t.preset == TS.CUSTOM


def test_decimales_por_unidad_sin_cambiar_datos(win):
    from efanalyzer.gui.table_style import format_value
    assert format_value(834.0000000001, "ms", "RR") == "834.0"
    assert format_value(71.94244604316546, "lpm", "FC") == "71.9"
    assert format_value(3.0671, "s", "t_R") == "3.067"
    assert format_value(0.123456, "mV", "x") == "0.123"
    assert format_value(-0.00001, "ms", "x") == "0.0"
    t = win.tbl_ecg
    m = t.model_
    j = m.keys.index("RR")
    row = next(i for i, r in enumerate(m.rows) if r["RR"]["valor"] is not None)
    # el modelo sigue devolviendo el mismo texto que antes (búsqueda, copiar y pruebas anteriores)
    assert m.data(m.index(row, j)) == f"{m.rows[row]['RR']['valor']:.6g}"


def test_estado_y_ayuda_cientifica(win):
    from PySide6 import QtCore
    from efanalyzer.analysis import states as ST
    from efanalyzer.gui.table_style import STATE_KEY
    m = win.tbl_ecg.model_
    js = m.keys.index(STATE_KEY)
    for i in range(min(5, len(m.rows))):
        assert m.data(m.index(i, js)) == ST.row_state(m.rows[i])
    jq = m.keys.index("QT")
    i = next(i for i, r in enumerate(m.rows) if r["QT"]["valor"] is not None)
    tip = m.data(m.index(i, jq), QtCore.Qt.ItemDataRole.ToolTipRole)
    for part in ("Qué es:", "Cómo se calcula:", "Dónde:", "Fila: n.º", "Método:", "Estado:",
                 "Clave en exportaciones: QT"):
        assert part in tip, part
    assert "canal ECG" in tip and "perfil humano" in tip


def test_zoom(win):
    t = win.tbl_ecg
    base = t.font().pointSizeF()
    t.zoom_step(1)
    assert t.font().pointSizeF() > base
    t.zoom_step(0)
    assert abs(t.font().pointSizeF() - base) < 0.6


def test_estados_canonicos():
    from efanalyzer.analysis import states as ST
    m = lambda v, st, nota="": {"valor": v, "unidad": "ms", "estado": st, "nota": nota}  # noqa: E731
    assert ST.measurement_state(m(1.0, "automatica")) == ST.AUTOMATICO
    assert ST.measurement_state(m(1.0, "automatica"), "revisado") == ST.REVISADO
    assert ST.measurement_state(m(1.0, "corregida_manual"), "revisado") == ST.CORREGIDO
    assert ST.measurement_state(m(1.0, "pendiente_revision")) == ST.REQUIERE
    assert ST.measurement_state(m(None, "no_disponible", "primer latido: sin RR previo")) == ST.NO_DISPONIBLE
    assert ST.measurement_state(m(None, "no_disponible", "número insuficiente de intervalos")) == ST.NO_EVALUABLE
    assert ST.measurement_state(m(None, "no_evaluable", "ruido")) == ST.NO_EVALUABLE
    assert ST.measurement_state(m(1.0, "automatica"), "no_identificable") == ST.NO_EVALUABLE
    row = {"RR": m(1.0, "automatica"), "QT": m(2.0, "pendiente_revision"), "TQ": m(None, "no_disponible")}
    assert ST.row_state(row) == ST.REQUIERE
    assert ST.row_state({**row, "excluido": "artefacto"}) == "EXCLUIDO"
    assert [c for _, c, _ in ST.legend_rows()] == ["AUT", "REV", "COR", "N/E", "REQ", "N/D"]
