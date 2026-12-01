"""M01 (E2, E5): respuestas evocadas superpuestas: no se inventan límites. Señales SINTÉTICAS con solución conocida."""
import numpy as np
import pytest

from efanalyzer.analysis import evoked as E
from efanalyzer.synthetic.generators import add_gaussian

FS = 10000.0


def _signal(events, amp=1.0):
    y = np.random.default_rng(1).normal(0, 0.005, int(0.6 * FS))
    for t in events:
        add_gaussian(y, FS, t + 0.004, 0.0008, amp)
        add_gaussian(y, FS, t + 0.007, 0.0012, -0.6 * amp)
    return y


CFG = E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)


def test_respuestas_separadas_no_se_marcan_y_dan_la_solucion():
    ev = [0.1, 0.3, 0.5]
    rows = E.analyze_events(_signal(ev), FS, 0.0, ev, CFG, "mV")
    assert E.overlap_notes(ev, CFG) == ["", "", ""]
    for r in rows:
        assert "solapamiento" not in r
        assert r["duracion_respuesta"]["valor"] is not None and r["area_neta"]["valor"] is not None
        # pico positivo ≈ 1 + cola de la negativa en el pico (gaussianas separadas 3 ms): solución analítica
        expected = 1.0 - 0.6 * np.exp(-0.5 * (0.003 / 0.0012) ** 2)
        assert r["pico_positivo"]["valor"] == pytest.approx(expected, abs=0.03)


def test_respuestas_superpuestas_sin_limites_ni_areas_inventadas():
    ev = [0.1, 0.108, 0.3]
    rows = E.analyze_events(_signal(ev), FS, 0.0, ev, CFG, "mV")
    notes = E.overlap_notes(ev, CFG)
    assert "evento siguiente" in notes[0] and "evento anterior" in notes[1] and notes[2] == ""
    for r in rows[:2]:
        assert r["solapamiento"]["estado"] == "pendiente_revision"
        for k in ("fin_respuesta", "duracion_respuesta", "area_neta", "area_absoluta", "inicio_respuesta"):
            assert r[k]["valor"] is None and r[k]["estado"] == "no_disponible" and "superpuesta" in r[k]["nota"]
        assert r["pico_a_pico"]["valor"] is not None and r["pico_a_pico"]["estado"] == "pendiente_revision"
    assert "solapamiento" not in rows[2] and rows[2]["area_neta"]["valor"] is not None


def test_orden_de_eventos_y_basal_de_region_no_afectan_a_la_regla():
    ev = [0.3, 0.1, 0.108]
    notes = E.overlap_notes(ev, CFG)
    assert notes[0] == "" and "siguiente" in notes[1] and "anterior" in notes[2]
    cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=5, base_start_ms=-10, base_end_ms=-1, baseline_mode="ninguna")
    assert E.overlap_notes([0.1, 0.108], cfg) == ["", ""]
