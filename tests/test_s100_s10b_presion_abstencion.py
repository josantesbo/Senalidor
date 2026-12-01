"""S100 (V-PA2, enmienda del plan): el módulo de presión no retiene ni marca pulsos buenos sin motivo.

Defectos hallados al medir la abstención (que V-PA no medía):
1. un extremo de una sola muestra repetido en varios pulsos se tomaba por saturación;
2. el intervalo atípico se juzgaba frente a la mediana de todo el registro: un cambio de frecuencia marcaba la mitad;
3. la presión ventricular usaba los límites de plausibilidad de la PAD arterial: todo quedaba en revisión.
"""
import numpy as np

from efanalyzer.analysis import bp as BP
from efanalyzer.synthetic import bp_signals as S


def _rows(cond, sp, seed, ptype="arterial", unit="mmHg"):
    g = S.generate(cond, sp, seed=seed)
    res = BP.analyze(g["p"], g["fs"], 0.0, unit, BP.BPConfig(species=sp, pressure_type=ptype))
    return res["filas"]


def _frac(rows, pred):
    full = [r for r in rows[:-1]]  # el último pulso no tiene pie siguiente
    return sum(1 for r in full if pred(r)) / max(len(full), 1)


def test_extremo_de_una_muestra_repetido_no_es_saturacion():
    # ratón, semilla 13: la caminata de la PAD toca su límite y repite el mismo mínimo en varios pulsos
    rows = _rows("limpio", "raton", 13)
    sat = [r for r in rows if "saturación" in (r["PAS"].get("nota") or "")]
    assert not sat, f"{len(sat)} pulsos limpios tomados por saturación"


def test_meseta_recortada_sigue_siendo_saturacion():
    for sp in ("humano", "rata", "raton"):
        rows = _rows("saturacion", sp, 1)
        assert any("saturación" in (r["PAS"].get("nota") or "") for r in rows), sp
        # ningún pulso recortado sale como automático con su PAS
        assert all(r["PAS"]["estado"] != "automatica" or "saturación" not in (r["PAS"].get("nota") or "")
                   for r in rows)


def test_cambio_de_frecuencia_no_marca_la_mitad_de_los_pulsos():
    for sp in ("humano", "rata", "raton"):
        rows = _rows("cambios_frecuencia", sp, 1000)
        f = _frac(rows, lambda r: "intervalo atípico" in (r["PAS"].get("nota") or ""))
        assert f < 0.05, (sp, f)


def test_un_intervalo_realmente_atipico_sigue_marcado():
    g = S.generate("limpio", "rata", seed=7)
    p, fs = g["p"].copy(), g["fs"]
    feet = np.array(g["verdad"]["pies_s"])
    # se borra un pie (un pulso «perdido» en la mitad): el intervalo que lo cruza dura el doble
    k = len(feet) // 2
    a, b = int(feet[k] * fs), int(feet[k + 1] * fs)
    p[a:b] = np.linspace(p[a], p[b], b - a)
    rows = BP.analyze(p, fs, 0.0, "mmHg", BP.BPConfig(species="rata"))["filas"]
    assert any(r["PAS"]["estado"] != "automatica" and r["PAS"]["valor"] is not None or
               r["PAS"]["estado"] == "no_evaluable" for r in rows
               if abs(r["t_pie_s"]["valor"] - feet[k - 1]) < 0.02)


def test_presion_ventricular_no_queda_toda_en_revision():
    for sp in ("humano", "rata", "raton"):
        rows = _rows("ventricular", sp, 1, ptype="ventricular")
        f = _frac(rows, lambda r: r["PAS"]["estado"] == "pendiente_revision")
        assert f < 0.05, (sp, f)


def test_ventricular_en_kpa_leida_como_mmhg_sigue_avisando():
    g = S.generate("ventricular", "rata", seed=1)
    res = BP.analyze(g["p"] / 7.50062, g["fs"], 0.0, "mmHg", BP.BPConfig(species="rata", pressure_type="ventricular"))
    full = res["filas"][:-1]
    assert sum(1 for r in full if "plausibilidad" in (r["PAS"].get("nota") or "")) > 0.9 * len(full)
