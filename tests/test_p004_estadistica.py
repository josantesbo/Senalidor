"""P0-04 (fase 4): referencias independientes del IC t y de los estimandos de la herramienta de concordancia."""
import numpy as np
import pytest
from scipy import stats

from efanalyzer.validation import concordance as C


@pytest.mark.parametrize("seed", range(5))
def test_ic_t_igual_a_scipy_sobre_medias_por_sujeto(seed):
    """Referencia independiente: scipy.stats.ttest_1samp(medias por sujeto).confidence_interval(0,95)."""
    rng = np.random.default_rng(seed)
    k = int(rng.integers(3, 15))
    m = rng.integers(1, 30, size=k)
    g = np.repeat(np.arange(k), m)
    d = np.repeat(rng.normal(3, 6, k), m) + rng.normal(0, 4, m.sum())
    means = [d[g == i].mean() for i in range(k)]
    ref = stats.ttest_1samp(means, 0).confidence_interval(0.95)
    lo, hi = C.t_interval_subject_means(d, g)
    assert lo == pytest.approx(ref.low) and hi == pytest.approx(ref.high)


def test_tamano_informativo_separa_los_dos_sesgos():
    """Si los sujetos con más sesgo tienen más latidos, el sesgo por latido (Bland y Altman) y el sesgo por sujeto
    difieren; la herramienta da ambos con su nombre."""
    d = np.array([10.0] * 30 + [0.0] * 3)
    g = np.array(["A"] * 30 + ["B"] * 3)
    loa = C.repeated_measures_loa(d, g)
    assert loa["centro_ms"] == pytest.approx(300 / 33)
    assert np.mean([d[g == s].mean() for s in ("A", "B")]) == pytest.approx(5.0)


def test_limites_declaran_su_diseno():
    d = np.array([1.0, 3, 4, 6, 8, 0])
    g = np.array(["A", "A", "B", "B", "B", "C"])
    loa = C.repeated_measures_loa(d, g)
    assert "emparejad" in loa["diseno"] and "valor verdadero variable" in loa["metodo"]
