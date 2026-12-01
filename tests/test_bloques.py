"""Cálculo por bloques (N02): debe coincidir con el cálculo completo en cualquier límite de bloque."""
import os

import numpy as np
import pytest

from efanalyzer.dsp import blocks as B
from efanalyzer.dsp.transforms import TransformError, apply_operations

FS = 2000.0


def _signal(n=20011, seed=3, nan_runs=()):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / FS
    x = np.sin(2 * np.pi * 3.0 * t) + 0.3 * np.sin(2 * np.pi * 47.0 * t) + rng.normal(0, 0.05, n) - 0.2
    for a, b in nan_runs:
        x[a:b] = np.nan
    return x


CHAINS = {
    "derivada_central": [("derivada", {"method": "central"})],
    "derivada_adelante": [("derivada", {"method": "adelante"})],
    "derivada_lsq_3": [("derivada", {"method": "minimos_cuadrados", "window": 3})],
    "derivada_lsq_11_suavizada": [("derivada", {"method": "minimos_cuadrados", "window": 11, "smooth_ms": 3.0})],
    "media_movil": [("suavizado", {"method": "media_movil", "window_ms": 7.0})],
    "savgol": [("suavizado", {"method": "savitzky_golay", "window_ms": 6.0, "polyorder": 3})],
    "escala_invertir_abs": [("escala", {"factor": 2.5, "offset": -1.0}), ("invertir", {}), ("absoluto", {})],
    "basal_region": [("basal", {"method": "media_region", "t_start": 0.5, "t_end": 1.0})],
    "basal_valor": [("basal", {"method": "valor", "value": 0.37})],
    "integral_rect": [("integral", {"rule": "rectangulo"})],
    "integral_trap": [("integral", {"rule": "trapecio"})],
    "integral_rect_ciclo": [("integral", {"rule": "rectangulo", "reset": "cada_ciclo"})],
    "integral_trap_ciclo_abs": [("integral", {"rule": "trapecio", "reset": "cada_ciclo", "kind": "absoluto"})],
    "integral_temporizada": [("integral", {"rule": "rectangulo", "reset": "temporizado", "reset_s": 0.37})],
    "integral_trap_temporizada_pos": [("integral", {"rule": "trapecio", "reset_s": 0.25, "kind": "positivo"})],
    "integral_valor_neg": [("integral", {"baseline": "valor", "baseline_value": -0.1, "kind": "negativo"})],
    "derivada_y_luego_integral": [("derivada", {"method": "minimos_cuadrados", "window": 3}),
                                  ("integral", {"rule": "rectangulo", "reset": "cada_ciclo"})],
    "integral_y_luego_suavizado": [("integral", {"rule": "trapecio"}),
                                   ("suavizado", {"method": "media_movil", "window_ms": 4.0})],
}


@pytest.mark.parametrize("block", [997, 4096, 50000])
@pytest.mark.parametrize("name", sorted(CHAINS))
def test_bloques_igual_al_calculo_completo(tmp_path, name, block):
    ops = CHAINS[name]
    x = _signal()
    ref, unit_ref = apply_operations(x, FS, ops, "mV", t0=0.0)
    got, unit = B.apply_operations_blocked(x, FS, ops, "mV", 0.0, str(tmp_path / "out.npy"), block=block)
    assert unit == unit_ref
    assert got.shape == ref.shape
    # bit a bit: misma aritmética en el mismo orden
    np.testing.assert_array_equal(np.asarray(got), ref)
    del got
    assert [f for f in os.listdir(tmp_path) if f.endswith(".tmp")] == []


@pytest.mark.parametrize("name", ["derivada_lsq_11_suavizada", "savgol", "media_movil", "derivada_central",
                                  "integral_rect", "integral_trap_ciclo_abs"])
def test_bloques_con_nan_junto_a_los_limites(tmp_path, name):
    # tramos NaN que cruzan, empiezan o terminan justo en los límites de bloque (997·k)
    runs = [(990, 1000), (1994, 1994 + 40), (2991 - 3, 2991 + 1), (5000, 5600), (7975, 7976), (19990, 20011)]
    x = _signal(nan_runs=runs)
    ops = CHAINS[name]
    ref, _ = apply_operations(x, FS, ops, "mV")
    got, _ = B.apply_operations_blocked(x, FS, ops, "mV", 0.0, str(tmp_path / "o.npy"), block=997)
    np.testing.assert_array_equal(np.isnan(np.asarray(got)), np.isnan(ref))
    np.testing.assert_array_equal(np.asarray(got), ref)


def test_integral_con_media_global(tmp_path):
    x = _signal()
    ops = [("integral", {"baseline": "media", "rule": "rectangulo"})]
    ref, _ = apply_operations(x, FS, ops, "mV")
    got, _ = B.apply_operations_blocked(x, FS, ops, "mV", 0.0, str(tmp_path / "o.npy"), block=1000)
    # la media se suma por tramos: no es bit a bit, pero la diferencia es de redondeo
    np.testing.assert_allclose(np.asarray(got), ref, rtol=0, atol=1e-12 * np.max(np.abs(ref)))


def test_entrada_mapeada_y_sin_operaciones(tmp_path):
    x = _signal(5000)
    src = tmp_path / "src.npy"
    np.save(src, x)
    xm = np.load(src, mmap_mode="r")
    got, unit = B.apply_operations_blocked(xm, FS, [], "mV", 0.0, str(tmp_path / "o.npy"), block=777)
    np.testing.assert_array_equal(np.asarray(got), x)
    assert unit == "mV" and not got.flags.writeable


def test_cadenas_no_calculables_por_bloques(tmp_path):
    for ops in ([("pasabanda", {"low_hz": 1.0, "high_hz": 100.0})], [("notch", {"freq_hz": 60.0})],
                [("basal", {"method": "mediana"})], [("basal", {"method": "tendencia", "order": 2})]):
        ok, why = B.streamable(ops, FS)
        assert not ok and why
        with pytest.raises(TransformError):
            B.apply_operations_blocked(_signal(100), FS, ops, "mV", 0.0, str(tmp_path / "o.npy"))
    assert B.streamable(CHAINS["derivada_y_luego_integral"], FS) == (True, "")


def test_cancelacion_no_deja_archivos(tmp_path):
    import threading
    ev = threading.Event()
    calls = []

    def prog(f):
        calls.append(f)
        ev.set()  # cancela tras la primera operación
    with pytest.raises(B.BlocksCancelled):
        B.apply_operations_blocked(_signal(), FS, CHAINS["derivada_y_luego_integral"], "mV", 0.0,
                                   str(tmp_path / "o.npy"), block=1000, cancel=ev, progress=prog)
    assert calls and os.listdir(tmp_path) == []


def test_espacio_insuficiente(tmp_path, monkeypatch):
    import collections
    Usage = collections.namedtuple("Usage", "total used free")
    monkeypatch.setattr(B.shutil, "disk_usage", lambda p: Usage(10, 10, 1000))
    with pytest.raises(TransformError, match="Espacio insuficiente"):
        B.apply_operations_blocked(_signal(), FS, CHAINS["integral_rect"], "mV", 0.0, str(tmp_path / "o.npy"))
    assert os.listdir(tmp_path) == []
