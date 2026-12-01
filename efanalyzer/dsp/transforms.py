"""Transformaciones y filtros. Todas las funciones son puras: devuelven un
arreglo nuevo y nunca modifican la entrada.

Cada operación se registra en `OPERATIONS` con su especificación de
parámetros (usada por la GUI) y la regla de unidades resultante.

Nota científica: estas operaciones NO se presentan como equivalentes exactas
de los canales calculados de LabChart (cuya configuración —ventana de la
derivada, reinicio de la integral, filtros— no se conoce aquí).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy import signal as sps


class TransformError(ValueError):
    pass


@dataclass
class Param:
    name: str
    label: str
    kind: str  # float | int | choice | bool
    default: object
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple = ()
    help: str = ""


@dataclass
class OpSpec:
    kind: str
    label: str
    func: Callable
    params: list[Param] = field(default_factory=list)
    unit_rule: Callable[[str], str] = lambda u: u
    description: str = ""


def _check(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 1:
        raise TransformError("Se esperaba un canal unidimensional.")
    return x


def _nan_guard(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Interpola linealmente NaN para filtrar; devuelve (x_sin_nan, máscara_nan)."""
    mask = ~np.isfinite(x)
    if not mask.any():
        return x, mask
    if mask.all():
        raise TransformError("El canal no contiene valores numéricos.")
    idx = np.arange(x.size)
    y = x.copy()
    y[mask] = np.interp(idx[mask], idx[~mask], x[~mask])
    return y, mask


# ---------------------------------------------------------------- derivada

def lsq_slope(x, fs: float, window: int = 3) -> np.ndarray:
    """Pendiente por mínimos cuadrados de una recta sobre una ventana impar centrada.

    Es la definición de la derivada de primer orden de LabChart 7 (ayuda «Derivative
    Calculation»): ventana impar de 3 a 255 puntos; en los extremos, donde la ventana no
    cabe, se repite el valor calculado más cercano. Con ventana 3 equivale a
    (x[n+1] − x[n−1]) / (2·dt). Se calcula en doble precisión (LabChart usa simple).
    """
    x = _check(x)
    w = int(window)
    if w < 3 or w % 2 == 0 or w > 255:
        raise TransformError("La ventana debe ser impar, entre 3 y 255 puntos.")
    if x.size < w:
        raise TransformError("El canal es más corto que la ventana de la derivada.")
    h = w // 2
    j = np.arange(-h, h + 1, dtype=np.float64)
    k = j / (np.sum(j * j) / fs)
    y, mask = _nan_guard(x)
    core = np.convolve(y, k[::-1], mode="valid")  # posiciones h … n−h−1
    out = np.empty_like(y)
    out[h:y.size - h] = core
    out[:h] = core[0]
    out[y.size - h:] = core[-1]
    out[mask] = np.nan
    return out


def derivative(x, fs: float, method: str = "central", smooth_ms: float = 0.0, window: int = 3) -> np.ndarray:
    """Derivada temporal en unidades/s.

    central: diferencias centrales de 2.º orden (np.gradient), extremos de 1.er orden.
    adelante: (x[n+1]-x[n])*fs, último valor repetido.
    minimos_cuadrados: pendiente de una recta ajustada en `window` puntos (convención de
        LabChart 7; bordes = valor calculado más cercano). Ver lsq_slope.
    smooth_ms > 0 aplica antes una media móvil centrada de esa duración.
    """
    x = _check(x)
    if smooth_ms and smooth_ms > 0:
        x = moving_average(x, fs, smooth_ms)
    if x.size < 2:
        return np.zeros_like(x)
    if method == "minimos_cuadrados":
        return lsq_slope(x, fs, window)
    if method == "central":
        return np.gradient(x, 1.0 / fs)
    if method == "adelante":
        d = np.empty_like(x)
        d[:-1] = np.diff(x) * fs
        d[-1] = d[-2]
        return d
    raise TransformError(f"Método de derivada desconocido: {method}")


# ---------------------------------------------------------------- integral

def integral(x, fs: float, baseline: str = "ninguna", baseline_value: float = 0.0,
             rectify: bool = False, reset_s: float = 0.0, rule: str = "trapecio", kind: str = "estandar",
             reset: str = "auto") -> np.ndarray:
    """Integral acumulada, en unidades·s.

    baseline: 'ninguna' | 'valor' (resta baseline_value) | 'media' (resta la media del canal).
    kind: 'estandar' | 'absoluto' | 'positivo' (solo x > 0) | 'negativo' (solo x < 0);
        rectify=True equivale a 'absoluto' (compatibilidad con proyectos de N01).
    rule: 'trapecio' (empieza en 0; Σ (x[k]+x[k−1])/2·dt) o 'rectangulo'
        (Σ x[k]·dt incluyendo la muestra actual: «suma de los puntos multiplicada por el
        intervalo de muestreo», definición de la ayuda de LabChart 7).
    reset: 'auto' (= 'temporizado' si reset_s > 0, si no 'ninguno') | 'ninguno' |
        'temporizado' (cada reset_s s) | 'cada_ciclo' (cuando la señal pasa por cero hacia un
        valor positivo, como «Reset Each Cycle» de LabChart; la muestra positiva inicia el ciclo).
    """
    x = _check(x).copy()
    if baseline == "valor":
        x = x - baseline_value
    elif baseline == "media":
        x = x - np.nanmean(x)
    elif baseline != "ninguna":
        raise TransformError(f"Opción de basal desconocida: {baseline}")
    src = x.copy()  # señal (con basal restada) que define los ciclos
    if rectify and kind == "estandar":
        kind = "absoluto"
    if kind == "absoluto":
        x = np.abs(x)
    elif kind == "positivo":
        x = np.where(x > 0, x, 0.0)
    elif kind == "negativo":
        x = np.where(x < 0, x, 0.0)
    elif kind != "estandar":
        raise TransformError(f"Tipo de integral desconocido: {kind}")
    if rule not in ("trapecio", "rectangulo"):
        raise TransformError(f"Regla de integración desconocida: {rule}")
    dt = 1.0 / fs
    out = np.zeros_like(x)
    if x.size < 2:
        return out
    if reset == "auto":
        reset = "temporizado" if reset_s and reset_s > 0 else "ninguno"
    if reset == "temporizado":
        seg = max(int(round(reset_s * fs)), 1)
        starts = np.arange(0, x.size, seg)
    elif reset == "cada_ciclo":
        up = np.flatnonzero((src[1:] > 0) & (src[:-1] <= 0)) + 1
        starts = np.r_[0, up]
    elif reset == "ninguno":
        starts = np.array([0])
    else:
        raise TransformError(f"Tipo de reinicio desconocido: {reset}")
    bounds = np.r_[starts, x.size]
    for a, b in zip(bounds[:-1], bounds[1:]):
        s = x[a:b]
        if rule == "rectangulo":
            out[a:b] = np.cumsum(s) * dt
        elif s.size > 1:
            out[a + 1:b] = np.cumsum((s[1:] + s[:-1]) * 0.5 * dt)
    return out


# ---------------------------------------------------------------- línea basal

def baseline_correct(x, fs: float, method: str = "media_region", t_start: float = 0.0,
                     t_end: float = 0.0, t0: float = 0.0, order: int = 1, value: float = 0.0) -> np.ndarray:
    """Corrección de línea basal.

    media_region: resta la media de [t_start, t_end] (s, tiempo absoluto del registro).
    valor: resta una constante.
    tendencia: resta un polinomio de grado `order` ajustado a todo el canal (mínimos cuadrados).
    mediana: resta la mediana del canal.
    """
    x = _check(x)
    if method == "media_region":
        i0 = int(round((t_start - t0) * fs))
        i1 = int(round((t_end - t0) * fs))
        i0, i1 = max(min(i0, i1), 0), min(max(i0, i1), x.size)
        if i1 - i0 < 1:
            raise TransformError("La región basal está vacía o fuera del registro.")
        return x - np.nanmean(x[i0:i1])
    if method == "valor":
        return x - value
    if method == "mediana":
        return x - np.nanmedian(x)
    if method == "tendencia":
        n = np.arange(x.size, dtype=np.float64)
        ok = np.isfinite(x)
        u = (n - n.mean()) / max(n.std(), 1.0)
        coef = np.polyfit(u[ok], x[ok], int(order))
        return x - np.polyval(coef, u)
    raise TransformError(f"Método de basal desconocido: {method}")


# ---------------------------------------------------------------- filtros

def _nyq_check(fs, *freqs):
    nyq = fs / 2.0
    for f in freqs:
        if f is not None and f > 0 and f >= nyq:
            raise TransformError(f"La frecuencia {f:g} Hz debe ser menor que Nyquist ({nyq:g} Hz).")


def bandpass(x, fs: float, low_hz: float = 0.0, high_hz: float = 0.0, order: int = 4) -> np.ndarray:
    """Butterworth de fase cero (sosfiltfilt). low=0 → pasa bajos; high=0 → pasa altos.

    El orden efectivo es el doble del indicado por el filtrado ida y vuelta.
    """
    x = _check(x)
    low = low_hz if low_hz and low_hz > 0 else None
    high = high_hz if high_hz and high_hz > 0 else None
    _nyq_check(fs, low, high)
    if low is None and high is None:
        raise TransformError("Indique al menos una frecuencia de corte.")
    if low is not None and high is not None and low >= high:
        raise TransformError("La frecuencia inferior debe ser menor que la superior.")
    if low is not None and high is not None:
        sos = sps.butter(order, [low, high], btype="bandpass", fs=fs, output="sos")
    elif low is not None:
        sos = sps.butter(order, low, btype="highpass", fs=fs, output="sos")
    else:
        sos = sps.butter(order, high, btype="lowpass", fs=fs, output="sos")
    y, mask = _nan_guard(x)
    # Relleno por extensión impar de ~3 constantes de tiempo del corte más bajo
    # (el valor por defecto de SciPy, unas pocas muestras, deja transitorios de borde).
    fc_min = min(f for f in (low, high) if f is not None)
    padlen = min(max(3 * (2 * len(sos) + 1), int(np.ceil(3.0 * fs / fc_min))), y.size - 1)
    out = sps.sosfiltfilt(sos, y, padtype="odd", padlen=max(padlen, 0))
    out[mask] = np.nan
    return out


def notch(x, fs: float, freq_hz: float = 60.0, q: float = 30.0, harmonics: int = 1) -> np.ndarray:
    """Notch IIR de 2.º orden (iirnotch), fase cero, en f0 y opcionalmente armónicos."""
    x = _check(x)
    y, mask = _nan_guard(x)
    for h in range(1, int(harmonics) + 1):
        f = freq_hz * h
        if f >= fs / 2:
            break
        b, a = sps.iirnotch(f, q, fs=fs)
        y = sps.filtfilt(b, a, y)
    y = np.asarray(y, dtype=np.float64)
    y[mask] = np.nan
    return y


def moving_average(x, fs: float, window_ms: float = 5.0) -> np.ndarray:
    """Media móvil centrada; ventana redondeada a un número impar de muestras."""
    x = _check(x)
    n = int(round(window_ms * 1e-3 * fs))
    if n <= 1:
        return x.copy()
    if n % 2 == 0:
        n += 1
    y, mask = _nan_guard(x)
    k = np.ones(n) / n
    pad = n // 2
    yp = np.pad(y, pad, mode="edge")
    out = np.convolve(yp, k, mode="valid")
    out[mask] = np.nan
    return out


def savgol(x, fs: float, window_ms: float = 5.0, polyorder: int = 3) -> np.ndarray:
    x = _check(x)
    n = int(round(window_ms * 1e-3 * fs))
    if n % 2 == 0:
        n += 1
    if n <= polyorder:
        raise TransformError("La ventana debe tener más muestras que el orden del polinomio.")
    y, mask = _nan_guard(x)
    out = sps.savgol_filter(y, n, polyorder, mode="interp")
    out[mask] = np.nan
    return out


def smooth(x, fs: float, method: str = "media_movil", window_ms: float = 5.0, polyorder: int = 3) -> np.ndarray:
    if method == "media_movil":
        return moving_average(x, fs, window_ms)
    if method == "savitzky_golay":
        return savgol(x, fs, window_ms, polyorder)
    raise TransformError(f"Método de suavizado desconocido: {method}")


def invert(x, fs: float) -> np.ndarray:
    return -_check(x)


def scale(x, fs: float, factor: float = 1.0, offset: float = 0.0) -> np.ndarray:
    return _check(x) * factor + offset


# ---------------------------------------------------------------- espectro

def power_spectrum(x, fs: float, segment_s: float = 1.0, detrend: str = "constant") -> tuple[np.ndarray, np.ndarray]:
    """Densidad espectral de potencia por Welch (ventana Hann, 50 % de solapamiento).

    Devuelve (frecuencias en Hz, PSD en unidad²/Hz). Los NaN se interpolan antes.
    Resolución en frecuencia ≈ 1/segment_s.
    """
    x = _check(x)
    y, _ = _nan_guard(x)
    nper = max(min(int(round(segment_s * fs)), y.size), 8)
    f, p = sps.welch(y, fs=fs, window="hann", nperseg=nper, noverlap=nper // 2, detrend=detrend,
                     scaling="density")
    return f, p


# ---------------------------------------------------------------- registro

OPERATIONS: dict[str, OpSpec] = {}


def _reg(spec: OpSpec):
    OPERATIONS[spec.kind] = spec


_reg(OpSpec("derivada", "Derivada", derivative, [
    Param("method", "Método", "choice", "central", choices=("central", "adelante", "minimos_cuadrados"),
          help="minimos_cuadrados = convención de la derivada de LabChart 7 (recta ajustada en la ventana)"),
    Param("window", "Ventana (puntos, impar; solo mínimos cuadrados)", "int", 3, 3, 255),
    Param("smooth_ms", "Suavizado previo (ms, 0 = ninguno)", "float", 0.0, 0.0, 1000.0),
], lambda u: f"{u}/s" if u else "1/s",
    "Derivada temporal. «minimos_cuadrados» con ventana 3 reprodujo el canal de derivada de LabChart en un "
    "registro real dentro de la resolución de exportación (ver docs/CONTRASTE_LABCHART.md)."))

_reg(OpSpec("integral", "Integral", integral, [
    Param("baseline", "Basal a restar", "choice", "ninguna", choices=("ninguna", "valor", "media")),
    Param("baseline_value", "Valor basal", "float", 0.0, -1e12, 1e12),
    Param("rectify", "Rectificar (|x|) [compatibilidad; use Tipo]", "bool", False),
    Param("kind", "Tipo", "choice", "estandar", choices=("estandar", "absoluto", "positivo", "negativo")),
    Param("rule", "Regla", "choice", "trapecio", choices=("trapecio", "rectangulo"),
          help="rectangulo = suma de puntos × intervalo (definición de LabChart 7)"),
    Param("reset", "Reinicio", "choice", "auto", choices=("auto", "ninguno", "temporizado", "cada_ciclo"),
          help="cada_ciclo = reinicia al pasar por cero hacia positivo (Reset Each Cycle de LabChart)"),
    Param("reset_s", "Reiniciar cada (s; reinicio temporizado)", "float", 0.0, 0.0, 1e7),
], lambda u: f"{u}·s" if u else "s", "Integral acumulada (trapecio o rectángulo) con reinicio configurable."))

_reg(OpSpec("basal", "Corrección de línea basal", baseline_correct, [
    Param("method", "Método", "choice", "media_region", choices=("media_region", "valor", "mediana", "tendencia")),
    Param("t_start", "Inicio región basal (s)", "float", 0.0, -1e9, 1e9),
    Param("t_end", "Fin región basal (s)", "float", 0.0, -1e9, 1e9),
    Param("order", "Grado de la tendencia", "int", 1, 0, 5),
    Param("value", "Valor a restar", "float", 0.0, -1e12, 1e12),
], lambda u: u, "Resta de línea basal."))

_reg(OpSpec("pasabanda", "Filtro pasa banda / pasa bajos / pasa altos", bandpass, [
    Param("low_hz", "Corte inferior (Hz, 0 = sin pasa altos)", "float", 1.0, 0.0, 1e6),
    Param("high_hz", "Corte superior (Hz, 0 = sin pasa bajos)", "float", 100.0, 0.0, 1e6),
    Param("order", "Orden Butterworth", "int", 4, 1, 10),
], lambda u: u, "Butterworth de fase cero (sosfiltfilt)."))

_reg(OpSpec("notch", "Filtro notch (red eléctrica)", notch, [
    Param("freq_hz", "Frecuencia (Hz)", "choice", 60.0, choices=(50.0, 60.0)),
    Param("q", "Factor de calidad Q", "float", 30.0, 1.0, 500.0),
    Param("harmonics", "Número de armónicos", "int", 1, 1, 10),
], lambda u: u, "Notch IIR de fase cero."))

_reg(OpSpec("suavizado", "Suavizado", smooth, [
    Param("method", "Método", "choice", "media_movil", choices=("media_movil", "savitzky_golay")),
    Param("window_ms", "Ventana (ms)", "float", 5.0, 0.01, 1e6),
    Param("polyorder", "Orden polinomio (S-G)", "int", 3, 1, 9),
], lambda u: u, "Suavizado configurable."))

_reg(OpSpec("invertir", "Invertir polaridad", invert, [], lambda u: u, "Multiplica por −1."))

_reg(OpSpec("absoluto", "Valor absoluto", lambda x, fs: np.abs(_check(x)), [], lambda u: u,
            "|x| muestra a muestra (equivalente conceptual a Abs() de LabChart; no verificado contra LabChart)."))

_reg(OpSpec("escala", "Escalar y desplazar", scale, [
    Param("factor", "Factor", "float", 1.0, -1e12, 1e12),
    Param("offset", "Desplazamiento", "float", 0.0, -1e12, 1e12),
], lambda u: u, "y = factor·x + desplazamiento."))


def default_params(kind: str) -> dict:
    return {p.name: p.default for p in OPERATIONS[kind].params}


def apply_operations(x: np.ndarray, fs: float, operations, unit: str = "", t0: float = 0.0) -> tuple[np.ndarray, str]:
    """Aplica una cadena de operaciones [(kind, params)] o objetos Operation."""
    y = np.asarray(x, dtype=np.float64)
    for op in operations:
        kind = op.kind if hasattr(op, "kind") else op[0]
        params = dict(op.params if hasattr(op, "params") else op[1])
        if kind not in OPERATIONS:
            raise TransformError(f"Operación desconocida: {kind}")
        spec = OPERATIONS[kind]
        if kind == "basal":
            params.setdefault("t0", t0)
        y = spec.func(y, fs, **params)
        unit = spec.unit_rule(unit)
    if y is x:
        y = y.copy()
    return y, unit
