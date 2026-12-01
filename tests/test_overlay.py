"""Anotaciones de medición: lo dibujado coincide con los valores de la fila."""
import numpy as np
import pytest

from efanalyzer.analysis import evoked as E
from efanalyzer.analysis import overlay as O

FS, T0 = 20000.0, 0.5


def _signal(base=0.2, amp_p=1.0, amp_n=-0.6, t_ev=1.0):
    t = T0 + np.arange(int(2.0 * FS)) / FS
    y = np.full(t.size, base)
    y = y + amp_p * np.exp(-0.5 * ((t - (t_ev + 0.004)) / 0.0006) ** 2)
    y = y + amp_n * np.exp(-0.5 * ((t - (t_ev + 0.007)) / 0.0008) ** 2)
    rng = np.random.default_rng(1)
    return y + rng.normal(0, 0.002, t.size)


def _row(y, t_ev=1.0, cfg=None):
    cfg = cfg or E.EvokedConfig(win_start_ms=1.0, win_end_ms=15.0)
    return E.measure_response(y, FS, T0, t_ev, cfg, "mV"), cfg.to_dict()


def _by(prims, capa, tipo=None):
    return [p for p in prims if p["capa"] == capa and (tipo is None or p["tipo"] == tipo)]


def test_amplitud_pico_a_pico_coincide_con_la_fila():
    y = _signal()
    row, cfg = _row(y)
    prims = O.evoked_overlay(row, cfg, y, FS, T0)
    bar = [p for p in _by(prims, "amplitud") if p["flechas"]]
    assert len(bar) == 1
    b = bar[0]
    assert b["x"][0] == b["x"][1]  # vertical
    base = row["basal"]["valor"]
    assert max(b["y"]) == pytest.approx(base + row["pico_positivo"]["valor"])
    assert min(b["y"]) == pytest.approx(base + row["pico_negativo"]["valor"])
    assert max(b["y"]) - min(b["y"]) == pytest.approx(row["pico_a_pico"]["valor"])
    assert f"{row['pico_a_pico']['valor']:.4g}" in b["etiqueta"]
    # guías horizontales que salen de cada pico
    guides = [p for p in _by(prims, "amplitud") if not p["flechas"]]
    assert {g["x"][0] for g in guides} == {row["t_pico_positivo_s"]["valor"], row["t_pico_negativo_s"]["valor"]}


def test_fases_desde_la_basal_y_picos():
    y = _signal()
    row, cfg = _row(y)
    prims = O.evoked_overlay(row, cfg, y, FS, T0)
    base = row["basal"]["valor"]
    fases = _by(prims, "fases")
    assert len(fases) == 2
    for f in fases:
        assert f["y"][0] == pytest.approx(base)
    ends = sorted(f["y"][1] - base for f in fases)
    assert ends == pytest.approx(sorted([row["pico_positivo"]["valor"], row["pico_negativo"]["valor"]]))
    pts = _by(prims, "picos", "punto")
    assert {p["simbolo"] for p in pts} == {"t1", "t"}


def test_duracion_y_area_entre_limites():
    y = _signal()
    row, cfg = _row(y)
    prims = O.evoked_overlay(row, cfg, y, FS, T0)
    llave = [p for p in _by(prims, "duracion") if p["flechas"]][0]
    ta, tb = row["t_inicio_respuesta_s"]["valor"], row["t_fin_respuesta_s"]["valor"]
    assert llave["x"] == [ta, tb]
    assert (tb - ta) * 1000 == pytest.approx(row["duracion_respuesta"]["valor"], abs=1e-6)
    assert "DE basal" in llave["detalle"]  # criterio visible
    areas = _by(prims, "area", "area")
    assert {a["signo"] for a in areas} == {"+", "-"}
    a = areas[0]
    assert a["x"][0] == pytest.approx(ta) and a["x"][-1] == pytest.approx(tb)
    # el área sombreada (trapecios sobre las mismas muestras) reproduce el área neta de la fila
    net = np.sum((a["y"][1:] + a["y"][:-1] - 2 * a["y0"]) / 2) * 1000 / FS
    assert net == pytest.approx(row["area_neta"]["valor"], rel=1e-9)


def test_pendiente_tangente_con_la_pendiente_de_la_fila():
    y = _signal()
    row, cfg = _row(y)
    prims = O.evoked_overlay(row, cfg, y, FS, T0)
    pend = _by(prims, "pendiente")
    assert len(pend) == 2
    for p, key in zip(pend, ("velocidad_despolarizacion", "velocidad_repolarizacion")):
        s = (p["y"][1] - p["y"][0]) / (p["x"][1] - p["x"][0])
        assert s == pytest.approx(row[key]["valor"], rel=1e-9)


def test_sin_pico_no_dibuja_amplitud():
    t = T0 + np.arange(int(1.0 * FS)) / FS
    y = 0.1 + np.exp(-0.5 * ((t - 1.004) / 0.0006) ** 2)  # solo fase positiva, sin ruido
    row, cfg = _row(y)
    assert row["pico_a_pico"]["valor"] is None
    prims = O.evoked_overlay(row, cfg, y, FS, T0)
    assert not _by(prims, "amplitud")
    assert len(_by(prims, "fases")) == 1


def test_etiquetas_con_nomenclatura_y_estado():
    y = _signal()
    row, cfg = _row(y)
    row["pico_a_pico"] = dict(row["pico_a_pico"], estado="pendiente_revision")
    prims = O.evoked_overlay(row, cfg, y, FS, T0, names={"pico_a_pico": "Amplitud total"})
    lab = [p for p in _by(prims, "amplitud") if p["flechas"]][0]["etiqueta"]
    assert lab.startswith("Amplitud total") and "pendiente" in lab


def test_fila_vacia_o_sin_evento():
    assert O.evoked_overlay({}, {}, np.zeros(10), FS, T0) == []
    assert O.ecg_overlay({}, {}, np.zeros(10), FS, T0) == []


def test_ecg_solo_dibuja_intervalos_con_fiduciales():
    fs = 4000.0
    y = np.zeros(8000)
    row = {"t_R": {"valor": 1.0, "unidad": "s", "estado": "automatica"},
           "RR": {"valor": 180.0, "unidad": "ms", "estado": "automatica"},
           "QRS": {"valor": 14.0, "unidad": "ms", "estado": "pendiente_revision"},
           "QT": {"valor": None, "unidad": "ms", "estado": "no_disponible"},
           "PR_PQ": {"valor": None, "unidad": "ms", "estado": "no_disponible"}}
    fid = {"QRS_inicio": 0.994, "QRS_fin": 1.008}
    prims = O.ecg_overlay(row, fid, y, fs, 0.0, t_prev_r=0.82)
    iv = _by(prims, "ecg_intervalos")
    assert len(iv) == 1 and iv[0]["x"] == [0.994, 1.008] and "pendiente" in iv[0]["etiqueta"]
    assert len(_by(prims, "ecg_rr")) == 1
    bands = _by(prims, "ecg_ondas", "banda_x")
    assert [b["etiqueta"] for b in bands] == ["QRS"]


def test_asignacion_de_fiduciales_a_latidos():
    r = [1.0, 1.2, 1.4]
    mk = [("P_inicio", 1.15), ("QRS_inicio", 1.19), ("QRS_fin", 1.21), ("T_fin", 1.30), ("T_fin", 1.25),
          ("R", 1.2), ("P_inicio", 0.5)]
    b = O.beat_fiducials(mk, r)
    assert b[1] == {"P_inicio": 1.15, "QRS_inicio": 1.19, "QRS_fin": 1.21, "T_fin": 1.25}
    assert b[0] == {"P_inicio": 0.5}


def test_fila_bajo_el_cursor():
    y = _signal(t_ev=1.0)
    cfg = E.EvokedConfig(win_start_ms=1.0, win_end_ms=15.0)
    rows = [E.measure_response(y, FS, T0, te, cfg, "mV") for te in (0.8, 1.0, 1.2)]
    c = cfg.to_dict()
    assert O.event_row_at(rows, c, 1.005) == 1
    assert O.event_row_at(rows, c, 0.795) == 0  # dentro de la basal pre-evento
    assert O.event_row_at(rows, c, 1.1) is None
    assert O.nearest_row([1.0, None, 2.0], 1.9) == 2
    assert O.nearest_row([1.0], 3.0, max_dist=0.5) is None
