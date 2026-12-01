"""Sistema de unidades: dimensiones, conversiones reversibles y casos límite."""
import math

import pytest

from efanalyzer.core import units as U


@pytest.mark.parametrize("u,f,d", [
    ("V", 1.0, {"V": 1}), ("mV", 1e-3, {"V": 1}), ("µV", 1e-6, {"V": 1}), ("μV", 1e-6, {"V": 1}),
    ("uV", 1e-6, {"V": 1}), ("s", 1.0, {"s": 1}), ("ms", 1e-3, {"s": 1}), ("µs", 1e-6, {"s": 1}),
    ("min", 60.0, {"s": 1}), ("h", 3600.0, {"s": 1}), ("Hz", 1.0, {"s": -1}), ("kHz", 1e3, {"s": -1}),
    ("mV/s", 1e-3, {"V": 1, "s": -1}), ("mV/ms", 1.0, {"V": 1, "s": -1}), ("µV/ms", 1e-3, {"V": 1, "s": -1}),
    ("V·s", 1.0, {"V": 1, "s": 1}), ("mV·ms", 1e-6, {"V": 1, "s": 1}), ("mV*s", 1e-3, {"V": 1, "s": 1}),
    ("1/s", 1.0, {"s": -1}), ("V/s^2", 1.0, {"V": 1, "s": -2}),
])
def test_parse(u, f, d):
    ff, dd = U.parse(u)
    assert ff == pytest.approx(f, rel=1e-12)
    assert dd == d


@pytest.mark.parametrize("u", ["", "lpm", "%", "mmHg", "u.a.", "m", "mV/s/s", "xV", "V··s"])
def test_unidades_no_reconocidas_no_se_convierten(u):
    assert not U.known(u)
    assert U.to_display(3.0, u, {"amplitud": "µV", "duracion": "ms"}) == (3.0, u)


def test_clases_estrictas():
    assert U.dimension_class("mV") == "amplitud"
    assert U.dimension_class("mV/s") == "derivada"  # tasa de cambio, no amplitud
    assert U.dimension_class("mV·ms") == "integral"
    assert U.dimension_class("ms") == "duracion"
    assert U.dimension_class("kHz") == "frecuencia"
    assert U.dimension_class("1/s") == "frecuencia"
    assert U.dimension_class("lpm") is None


@pytest.mark.parametrize("a,b,f", [("mV", "µV", 1e3), ("V", "mV", 1e3), ("s", "ms", 1e3), ("ms", "µs", 1e3),
                                   ("mV/s", "mV/ms", 1e-3), ("V/s", "mV/ms", 1.0), ("mV·ms", "mV·s", 1e-3),
                                   ("V·s", "µV·ms", 1e9), ("kHz", "Hz", 1e3), ("min", "s", 60.0), ("h", "min", 60.0)])
def test_factores_y_reversibilidad(a, b, f):
    assert U.factor(a, b) == pytest.approx(f, rel=1e-12)
    for v in (0.0, 1.0, -2.5, 1e-9, 7.3e6):
        assert U.convert(U.convert(v, a, b), b, a) == pytest.approx(v, rel=1e-12, abs=1e-300)


@pytest.mark.parametrize("a,b", [("mV", "ms"), ("mV/s", "mV"), ("mV·s", "mV/s"), ("Hz", "s"), ("mV", "lpm")])
def test_dimensiones_incompatibles(a, b):
    with pytest.raises(U.UnitError):
        U.factor(a, b)


def test_presentacion_por_clase():
    prefs = {"amplitud": "µV", "duracion": "µs", "derivada": "mV/ms", "integral": "µV·ms"}
    assert U.to_display(1.5, "mV", prefs) == (pytest.approx(1500.0), "µV")
    assert U.to_display(2.0, "ms", prefs) == (pytest.approx(2000.0), "µs")
    assert U.to_display(250.0, "mV/s", prefs) == (pytest.approx(0.25), "mV/ms")
    assert U.to_display(0.004, "mV·s", prefs) == (pytest.approx(4000.0), "µV·ms")
    # los tiempos absolutos no se convierten; sin preferencia, sin cambio; None se conserva
    assert U.to_display(12.5, "s", prefs, key="t_evento_s") == (12.5, "s")
    assert U.to_display(3.0, "Hz", prefs) == (3.0, "Hz")
    assert U.to_display(None, "mV", prefs) == (None, "mV")


def test_extremos_y_formato():
    assert U.convert(math.inf, "mV", "µV") == math.inf
    assert math.isnan(U.convert(math.nan, "mV", "µV"))
    assert U.convert(None, "mV", "µV") is None
    assert U.fmt(None, "mV") == "—"
    assert U.fmt(float("nan"), "mV") == "—"
    assert U.fmt(0.000123456, "mV") == "0.0001235 mV"
    assert U.fmt(1234567.0, "µV") == "1.235e+06 µV"
    assert U.derivative_unit("mV") == "mV/s" and U.integral_unit("mV", "ms") == "mV·ms"
    assert U.derivative_unit("") == "1/s"


def test_todas_las_opciones_son_de_su_clase():
    for c, opts in U.CHOICES.items():
        for o in opts:
            assert U.dimension_class(o) == c
