"""Centro de control de calidad (N02): cada comprobación con un defecto sembrado y un caso limpio."""
import numpy as np
import pytest

from efanalyzer.analysis import quality as Q

FS = 1000.0


def _clean(n=20_000, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / FS
    return np.sin(2 * np.pi * 2 * t) + rng.normal(0, 0.01, n)


def _types(f):
    return {x["tipo"]: x for x in f}


def test_canal_limpio_sin_avisos():
    f = Q.check_channel(_clean(), FS, 0.0, "A", "mV")
    assert [x for x in f if x["nivel"] == Q.AVISO] == []
    assert {"ruido_alta_frecuencia", "deriva_basal"} <= set(_types(f))


def test_saturacion_por_extremo_y_por_rango():
    x = _clean()
    x[5000:5100] = x.max() + 0.5  # recorte en el máximo durante 100 ms
    f = _types(Q.check_channel(x, FS, 10.0, "A", "mV"))
    assert "posible_saturacion" in f
    assert f["posible_saturacion"]["tiempos_s"][0] == pytest.approx(15.0)
    y = _clean()
    y[8000:8010] = 4.999  # cerca del rango de adquisición de 5 mV, sin ser el máximo absoluto del canal
    y[100] = 6.0
    f = _types(Q.check_channel(y, FS, 0.0, "A", "mV", acq_range=5.0))
    assert "posible_saturacion" in f and f["posible_saturacion"]["tiempos_s"][0] == pytest.approx(8.0)


def test_saltos_tramos_planos_y_nan():
    x = _clean()
    x[12_000:] += 3.0  # escalón
    x[2000:3000] = x[2000]  # 1 s sin variación
    x[15_000:15_010] = np.nan
    f = _types(Q.check_channel(x, FS, 0.0, "A", "mV"))
    assert f["discontinuidad"]["tiempos_s"][0] == pytest.approx(12.0)
    assert f["tramo_plano"]["tiempos_s"][0] == pytest.approx(2.0, abs=0.002)
    assert f["muestras_ausentes"]["valor"] == 10 and f["muestras_ausentes"]["tiempos_s"] == [15.0]


def test_deriva_y_ruido():
    t = np.arange(30_000) / FS
    x = np.sin(2 * np.pi * 2 * t) + 0.2 * t  # 6 unidades de deriva en 30 s, rango propio ≈ 2
    f = _types(Q.check_channel(x, FS, 0.0, "A", "mV"))
    assert f["deriva_basal"]["nivel"] == Q.AVISO and f["deriva_basal"]["valor"] == pytest.approx(0.2, rel=0.05)
    rng = np.random.default_rng(1)
    y = np.sin(2 * np.pi * 2 * t) + rng.normal(0, 0.5, t.size)
    assert _types(Q.check_channel(y, FS, 0.0))["ruido_alta_frecuencia"]["nivel"] == Q.AVISO


def test_respuestas_breves_y_canal_de_estimulo_sin_falsos_avisos():
    # respuestas de 2 ms cada segundo sobre ruido bajo: el canal no es «ruidoso» aunque casi todo sea ruido
    rng = np.random.default_rng(3)
    x = rng.normal(0, 0.01, 20_000)
    for k in range(1, 20):
        x[k * 1000:k * 1000 + 2] += 1.0
    f = _types(Q.check_channel(x, FS, 0.0))
    assert f["ruido_alta_frecuencia"]["nivel"] == Q.INFO
    # tren de pulsos: casi siempre en 0 (no es saturación) y solo se revisan las muestras ausentes
    stim = np.zeros(20_000)
    stim[::1000] = 5.0
    assert "posible_saturacion" not in _types(Q.check_channel(stim, FS, 0.0))
    g = Q.check_channel(stim, FS, 0.0, role="estimulo")
    assert [x["tipo"] for x in g] == ["canal_de_estimulo"]


def test_canal_mapeado_por_tramos(tmp_path):
    x = _clean(n=(1 << 20) + 5000)
    x[(1 << 20) - 2:(1 << 20) + 300] = x.max() + 1  # saturación que cruza el límite de tramo
    p = tmp_path / "x.npy"
    np.save(p, x)
    xm = np.load(p, mmap_mode="r")
    f = _types(Q.check_channel(xm, FS, 0.0))
    assert f["posible_saturacion"]["valor"] == 1  # un solo tramo, no dos


def test_sin_datos_y_resultados():
    assert Q.check_channel(np.full(10, np.nan), FS, 0.0)[0]["tipo"] == "sin_datos"
    res = {"evocados_por_senal": {"r|s": {"registro": "R", "senal": "S", "filas": [
        {"t_evento_s": {"valor": 1.0, "estado": "automatica"},
         "pico_positivo": {"valor": 1.0, "estado": "pendiente_revision", "nota": "pico < 5·DE"},
         "relacion_senal_ruido": {"valor": 3.0, "estado": "automatica", "nota": ""}},
        {"t_evento_s": {"valor": 9.9, "estado": "automatica"},
         "pico_positivo": {"valor": None, "estado": "no_disponible", "nota": "ventana de respuesta vacía o fuera del registro"}},
    ]}}}
    f = _types(Q.check_results(res))
    assert f["medidas_baja_confianza"]["valor"] == {"pendientes": 1, "no_disponibles": 1}
    assert f["eventos_incompletos"]["tiempos_s"] == [9.9]
    assert f["amplitud_insuficiente"]["tiempos_s"] == [1.0]
