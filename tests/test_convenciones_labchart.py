"""Convenciones documentadas en la ayuda de LabChart 7 (derivada por mínimos cuadrados, integral
por suma × intervalo, reinicio por ciclo). Comprobación matemática; la concordancia con datos
reales de LabChart está en tools/contraste_labchart_real.py."""
import numpy as np
import pytest

from efanalyzer.dsp import transforms as T

FS = 10000.0


@pytest.mark.parametrize("w", [3, 5, 7, 11, 255])
def test_pendiente_lsq_igual_a_polyfit(w):
    rng = np.random.default_rng(w)
    x = np.cumsum(rng.normal(0, 1, 600))
    d = T.lsq_slope(x, FS, w)
    h = w // 2
    tt = (np.arange(w) - h) / FS
    for n in (h, 300, x.size - h - 1):
        assert d[n] == pytest.approx(np.polyfit(tt, x[n - h:n + h + 1], 1)[0], rel=1e-9, abs=1e-6)
    assert np.all(d[:h] == d[h]) and np.all(d[x.size - h:] == d[x.size - h - 1])  # bordes LabChart


def test_ventana_3_es_diferencia_central():
    x = np.sin(np.linspace(0, 6, 500))
    assert np.allclose(T.lsq_slope(x, FS, 3)[1:-1], np.gradient(x, 1 / FS)[1:-1])


def test_pendiente_lsq_rampa_exacta_y_validaciones():
    x = 2.5 * np.arange(100) / FS + 1
    assert np.allclose(T.derivative(x, FS, method="minimos_cuadrados", window=9), 2.5)
    with pytest.raises(T.TransformError):
        T.lsq_slope(x, FS, 4)
    with pytest.raises(T.TransformError):
        T.lsq_slope(x[:5], FS, 7)


def test_integral_rectangulo_suma_por_intervalo():
    x = np.full(10, 3.0)
    y = T.integral(x, FS, rule="rectangulo")
    assert np.allclose(y, 3.0 * np.arange(1, 11) / FS)
    assert np.allclose(T.integral(x, FS), 3.0 * np.arange(10) / FS)  # trapecio (por defecto) empieza en 0


def test_integral_reinicio_cada_ciclo():
    x = np.array([-1.0, -1.0, 2.0, 2.0, -1.0, 0.0, 3.0, 1.0])
    y = T.integral(x, 1.0, rule="rectangulo", reset="cada_ciclo")
    # ciclos empiezan donde la señal pasa de ≤0 a >0: índices 2 y 6
    assert np.allclose(y, [-1, -2, 2, 4, 3, 3, 3, 4])


def test_integral_tipos():
    x = np.array([1.0, -2.0, 3.0, -4.0])
    assert T.integral(x, 1.0, rule="rectangulo", kind="positivo")[-1] == 4.0
    assert T.integral(x, 1.0, rule="rectangulo", kind="negativo")[-1] == -6.0
    assert T.integral(x, 1.0, rule="rectangulo", kind="absoluto")[-1] == 10.0
    assert T.integral(x, 1.0, rule="rectangulo", rectify=True)[-1] == 10.0  # compatibilidad N01


def test_parametros_antiguos_mantienen_resultado():
    x = np.sin(np.linspace(0, 10, 1000))
    old = T.integral(x, 1000.0, "ninguna", 0.0, False, 0.0)
    assert np.allclose(old, T.integral(x, 1000.0, rule="trapecio", reset="ninguno"))
    y, u = T.apply_operations(x, 1000.0, [("integral", {"baseline": "ninguna", "baseline_value": 0.0,
                                                         "rectify": False, "reset_s": 0.2})], "mV")
    assert u == "mV·s" and y[200] == 0.0
