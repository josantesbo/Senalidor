"""Funciones puras del análisis automático (sin Qt).

- `classify_channel`: propone la función de un canal por la forma de la señal (estímulo, ECG o respuesta
  electrofisiológica), con el motivo y las cifras en que se basa. Es una propuesta: el usuario la ve y puede
  cambiarla; el programa no la aplica si la importación ya fijó una función por el nombre del canal.
- `stimulus_threshold`: umbral para un tren de pulsos a partir de los propios pulsos.
- `template_fiducials`: aplica los criterios asistidos de QRS, T y P UNA vez sobre el latido promedio y
  devuelve la posición de cada fiducial respecto a R, para trasladarla después a cada latido. El promedio
  tiene menos ruido que cada latido, así que el criterio no salta entre rasgos distintos de un latido a otro.
  También mide la deflexión positiva y la negativa previas al QRS y marca la onda P como ambigua cuando las
  dos tienen tamaño comparable: la elección de cuál es la onda P sigue siendo del investigador.
"""
from __future__ import annotations

import numpy as np

from . import ecg as G

STIM, ECG, EF = "estimulo", "ecg", "electrofisiologia"


def _robust_sd(v):
    v = v[np.isfinite(v)]
    return float(1.4826 * np.median(np.abs(v - np.median(v)))) if v.size else 0.0


def stimulus_threshold(x, min_ratio: float = 10.0, frac: float = 0.2, fs: float | None = None) -> dict | None:
    """Umbral = basal + máx(frac × altura del mayor pulso, min_ratio × ruido).

    Basal = mediana; altura = máximo (o mínimo) − basal, en el sentido de la mayor desviación. Se usa una
    fracción baja (20 %) y no la mitad para no perder los pulsos pequeños cuando el registro tiene varios niveles
    de estímulo (por ejemplo 20, 30 y 40 V). Si la altura no supera min_ratio veces el ruido (DE robusta, con un
    mínimo del 1 % del rango), no hay pulsos claros: None.
    Con fs, si hay pulsos de estimulador más pequeños que ese nivel (ver _smallest_pulse_plateau), el umbral baja a
    la mitad del menor de ellos.
    """
    v = np.asarray(x, dtype=np.float64)
    v = v[np.isfinite(v)]
    if v.size < 10:
        return None
    base = float(np.median(v))
    # máximo y mínimo, no percentiles: un tren de pulsos de 0,2 ms a 1 Hz ocupa ~0,02 % de las muestras
    hi, lo = float(v.max()), float(v.min())
    up, down = hi - base, base - lo
    sgn = 1.0 if up >= down else -1.0
    height = max(up, down)
    noise = max(_robust_sd(v), 0.01 * float(v.max() - v.min()), 1e-12)
    if height < min_ratio * noise:
        return None
    level = min(max(frac * height, min_ratio * noise), 0.9 * height)
    crit = f"basal + {100 * level / height:.0f} % de la altura del mayor pulso"
    if fs:
        small = _smallest_pulse_plateau(v, fs, base, sgn, height)
        if small is not None and 0.5 * small < level:
            level = 0.5 * small
            crit = (f"mitad del pulso más pequeño ({small:.3g} sobre la basal; pulsos de techo plano de ≤ 20 ms "
                    "buscados por debajo del 20 % del mayor)")
    return {"umbral": base + sgn * level, "direccion": "subida" if sgn > 0 else "bajada",
            "basal": base, "altura": height, "ruido": noise, "criterio": crit}


def _smallest_pulse_plateau(v, fs: float, base: float, sgn: float, height: float, max_excursions: int = 200_000):
    """Meseta (sobre la basal) del pulso más pequeño del canal, o None.

    Busca salidas por encima de máx(10 × DE robusta de la basal, 3 % de la altura) que sean pulsos: de ≤ 20 ms,
    de techo plano (mediana/máximo ≥ 0,9) y monofásicas (sin deflexión contraria > 25 % en ±2 ms). Sirve para no
    perder las intensidades bajas de una curva entrada-salida, que quedan por debajo del 20 % del pulso mayor.
    """
    dev = sgn * (v - base)
    low = max(10.0 * _robust_sd(v), 0.03 * height)
    above = dev > low
    d = np.diff(np.concatenate([[0], above.astype(np.int8), [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    if starts.size == 0 or starts.size > max_excursions:
        return None
    max_w = max(int(0.02 * fs), 1)
    m = max(int(round(0.002 * fs)), 1)
    plateaus = []
    for s, e in zip(starts, ends):
        if e - s > max_w:
            continue
        seg = dev[s:e]
        pk = float(seg.max())
        if float(np.median(seg / pk)) < 0.9:
            continue
        if -float(dev[max(s - m, 0):min(e + m, dev.size)].min()) > 0.25 * pk:
            continue
        plateaus.append(float(np.median(seg)))
    return min(plateaus) if plateaus else None


def _pulse_like(v, fs) -> dict | None:
    """¿Tren de pulsos? Casi todas las muestras en la basal y salidas breves y repetidas."""
    th = stimulus_threshold(v, 20.0)
    if th is None:
        return None
    above = (v > th["umbral"]) if th["direccion"] == "subida" else (v < th["umbral"])
    frac = float(above.mean())
    if frac == 0 or frac > 0.05:
        return None
    # fuera de los pulsos la señal está en la basal: en un ECG las ondas P y T y la deflexión del QRS la apartan
    # de ella una fracción apreciable del tiempo
    near = float(np.mean(np.abs(v - th["basal"]) <= 0.05 * th["altura"]))
    if near < 0.90:
        return None
    # pulso de estimulador: monofásico y de techo plano. Una respuesta evocada es bifásica o redondeada.
    sgn = 1.0 if th["direccion"] == "subida" else -1.0
    dev = sgn * (v - th["basal"])
    if -float(dev.min()) > 0.25 * th["altura"]:
        return None
    d = np.diff(above.astype(np.int8))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    n = int(min(starts.size, ends.size))
    if n < 2:
        return None
    if ends[0] < starts[0]:
        ends = ends[1:]
        n = int(min(starts.size, ends.size))
    widths_ms = (ends[:n] - starts[:n]) * 1000.0 / fs
    if n == 0 or float(np.median(widths_ms)) > 20.0:
        return None
    # techo plano medido en cada pulso contra su propio máximo (los niveles de estímulo pueden variar)
    flat = []
    for a, b in zip(starts[:n] + 1, ends[:n] + 1):
        seg = dev[a:b]
        if seg.size:
            flat.append(float(np.median(seg / seg.max())))
    if not flat or float(np.median(flat)) < 0.90:
        return None
    return {"pulsos": int(starts.size), "ancho_mediano_ms": float(np.median(widths_ms)), "fraccion_activa": frac,
            "fraccion_en_basal": near}


ECG_MIN_SNR = 6.0  # rango del latido promedio / DE entre latidos (ver _detrended_similarity)
# τ = rango del latido promedio / su pendiente máxima (medida en 2 ms): tiempo que tardaría en recorrer su rango a la
# velocidad del QRS. Un ECG sintético da ≈ 4 ms (rata) y ≈ 17 ms (humano) a cualquier FC, el ECG real de rata 5 ms; una
# senoide da 1/(π·f) y una respiración ≈ 80 ms. El límite por preajuste queda ≥ 3 veces por encima del ECG típico y
# por debajo de la senoide más rápida que admite su periodo refractario.
ECG_MAX_TAU_MS = {"humano": 50.0, "rata": 15.0, "raton": 12.0}
# autocorrelación máxima de la señal filtrada en la banda del preajuste a desfases menores que el RR (tras el lóbulo
# central): una onda periódica rápida detectada cada 2 o 3 ciclos (periodo refractario) da ≈ 1; el ECG sintético y el
# real dan ≤ 0,4 porque el QRS no se repite dentro del RR
ECG_MAX_SUB_RR_AC = 0.6


def _sub_rr_periodicity(v, fs: float, cfg, rr_samples: float, max_s: float = 60.0) -> float:
    """Máximo de la autocorrelación normalizada de la señal pasada por la banda de detección, entre el primer cruce
    por cero y 0,8·RR. Usa como mucho los primeros max_s segundos."""
    from ..dsp.transforms import bandpass
    f = bandpass(v[:int(max_s * fs)], fs, *G._effective_band(cfg, fs), order=2)
    f = f[np.isfinite(f)]
    f = f - f.mean()
    n = f.size
    if n < 8 or not np.any(f):
        return float("nan")
    F = np.fft.rfft(f, 2 * n)
    ac = np.fft.irfft(F * np.conj(F), 2 * n)[:n]
    ac = ac / ac[0]
    neg = np.nonzero(ac < 0)[0]
    hi = min(int(0.8 * rr_samples), n)
    if neg.size == 0 or hi <= neg[0]:
        return float("nan")
    return float(ac[neg[0]:hi].max())


def _detrended_similarity(v, fs: float, idx, half_s: float, lp_hz: float = 0.0) -> tuple[float, float, float]:
    """Latidos de ±half_s alrededor de R, cada uno sin su recta de mínimos cuadrados. Devuelve (mediana de r entre
    cada latido y el promedio, rango del promedio / mediana de la DE entre latidos). NaN si hay menos de 3 latidos
    completos. El cociente separa complejos verdaderos de máximos locales de una deriva aleatoria, que alineados
    también se parecen entre sí (forma de «tienda») pero varían tanto como su propio promedio. El tercer valor es τ
    (ms, ver ECG_MAX_TAU_MS): separa el QRS de ondas lisas periódicas (respiración, senoides). La pendiente se mide
    sobre el promedio pasado por un pasa bajos de lp_hz (si 0 < lp_hz < 0,45·fs): sin él, el ruido que queda en el
    promedio de una onda lisa de poca amplitud aumenta la pendiente y acorta τ."""
    h = int(round(half_s * fs))
    idx = np.asarray(idx, dtype=np.int64)
    idx = idx[(idx - h >= 0) & (idx + h < v.size)]
    if idx.size < 3 or h < 2:
        return float("nan"), float("nan"), float("nan")
    seg = v[idx[:, None] + np.arange(-h, h + 1)[None, :]]
    u = np.arange(-h, h + 1, dtype=np.float64)
    u -= u.mean()
    seg = seg - seg.mean(axis=1, keepdims=True)
    seg = seg - np.outer(seg @ u / float(u @ u), u)
    tpl = seg.mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (seg @ tpl) / (np.sqrt((seg * seg).sum(axis=1)) * np.sqrt(float(tpl @ tpl)))
    sd = float(np.median(seg.std(axis=0, ddof=1)))
    snr = float(np.ptp(tpl)) / sd if sd > 0 else float("inf")
    m = max(1, int(round(0.002 * fs)))
    sm = tpl
    if 0 < lp_hz < 0.45 * fs and tpl.size > 8:
        from scipy import signal as sps
        sos = sps.butter(2, lp_hz, btype="lowpass", fs=fs, output="sos")
        sm = sps.sosfiltfilt(sos, tpl, padtype="odd", padlen=min(15, tpl.size - 1))
    slope = float(np.max(np.abs(sm[m:] - sm[:-m]))) / (m / fs) if sm.size > m else 0.0
    tau_ms = 1000.0 * float(np.ptp(tpl)) / slope if slope > 0 else float("inf")
    return (float(np.nanmedian(r)) if np.isfinite(r).any() else float("nan")), snr, tau_ms


def _ecg_like(v, fs, preferred: str = "rata") -> dict | None:
    """¿ECG? Picos agudos periódicos: al menos 5 latidos, RR regular y latidos parecidos entre sí.

    Si el registro pasa con varios preajustes, se devuelve el preferido (especie de los metadatos o del perfil);
    si no pasa con él, el de mayor semejanza entre latidos.
    """
    if v.size / fs < 1.0:
        return None
    best = None
    valid = {}
    for preset in dict.fromkeys((preferred, "rata", "humano")):
        cfg = G.ECGConfig.from_preset(preset)
        try:
            det = G.detect_r_peaks(v, fs, 0.0, cfg)
        except Exception:
            continue
        idx = det["indices"]
        if idx.size < 5:
            continue
        rr = np.diff(idx) / fs
        cv = float(np.std(rr) / np.mean(rr))
        hr = 60.0 / float(np.median(rr))
        if not (20.0 <= hr <= 900.0) or cv > 0.25:
            continue
        q = G.beat_quality(v, fs, 0.0, list(idx / fs), 0.4 * float(np.median(rr)))
        r_med = q["r_mediana"]
        if not np.isfinite(r_med):
            r_med = 0.0
        # la semejanza se mide sin la tendencia lineal de cada latido: en una rampa o una deriva todos los tramos
        # «se parecen» (r ≈ 1) aunque no haya ningún complejo, y una deriva de la basal baja r en un ECG verdadero.
        # La r sin corregir solo decide entre preajustes.
        r_dt, snr, tau = _detrended_similarity(v, fs, idx, 0.4 * float(np.median(rr)),
                                               lp_hz=2.0 * G._effective_band(cfg, fs)[1])
        if not np.isfinite(r_dt) or r_dt < 0.8 or not snr >= ECG_MIN_SNR or                 not tau <= ECG_MAX_TAU_MS.get(preset, 50.0):
            continue
        sub_ac = _sub_rr_periodicity(v, fs, cfg, float(np.median(np.diff(idx))))
        if sub_ac > ECG_MAX_SUB_RR_AC:
            continue
        cand = {"preajuste": preset, "latidos": int(idx.size), "fc_lpm": hr, "cv_rr": cv, "r_mediana": r_med,
                "r_sin_tendencia": r_dt, "relacion_senal_variabilidad": snr, "tau_qrs_ms": tau,
                "autocorrelacion_dentro_rr": sub_ac}
        valid[preset] = cand
        if best is None or r_med > best["r_mediana"]:
            best = cand
    # el preferido gana salvo que otro preajuste dé latidos claramente más parecidos entre sí (un ECG humano con el
    # preajuste de rata «pasa», pero con peor alineación de R)
    if preferred in valid and best is not None and best["r_mediana"] - valid[preferred]["r_mediana"] < 0.01:
        return valid[preferred]
    return best


def classify_channel(x, fs: float, preferred_preset: str = "rata") -> dict:
    """Propone la función de un canal. Devuelve {'funcion', 'motivo', 'datos'}."""
    v = np.asarray(x, dtype=np.float64)
    v = v[np.isfinite(v)]
    if v.size < 10 or float(np.ptp(v)) == 0.0:
        return {"funcion": "otro", "motivo": "canal vacío o constante", "datos": {}}
    # la interferencia de red es periódica y de forma constante: sin quitarla, una respuesta con 60 Hz pasaba por ECG.
    # Solo para decidir el tipo de canal se usa una copia con notch; la señal no cambia.
    from .quality import mains_interference
    raw = v
    mi = mains_interference(v, fs)
    if mi:
        from ..dsp.transforms import notch
        v = notch(v, fs, mi["frecuencia_hz"], 30.0, 3)
    p = _pulse_like(v, fs)
    if p:
        return {"funcion": STIM, "motivo": f"tren de {p['pulsos']} pulsos breves (ancho mediano "
                f"{p['ancho_mediano_ms']:.2g} ms) sobre una basal estable", "datos": p}
    pref = preferred_preset if preferred_preset in G.PRESETS else "rata"
    e = _ecg_like(v, fs, pref)
    if e and mi:
        # el tipo se decidió sin la red; el preajuste se elige sobre la señal que se analizará (con su interferencia)
        e_raw = _ecg_like(raw, fs, pref)
        if e_raw and abs(e_raw["latidos"] - e["latidos"]) <= 0.1 * e["latidos"]:  # la red no generó «latidos» falsos
            e = dict(e, preajuste=e_raw["preajuste"])
        e = dict(e, sin_red=True)
    if e:
        return {"funcion": ECG, "motivo": f"{e['latidos']} complejos periódicos ({e['fc_lpm']:.0f} lpm, CV del RR "
                f"{e['cv_rr']:.2f}) con forma repetida (r mediana {e['r_mediana']:.2f}); preajuste {e['preajuste']}",
                "datos": e}
    return {"funcion": EF, "motivo": "sin pulsos de estímulo ni complejos periódicos: se trata como respuesta "
            "electrofisiológica", "datos": {}}


def stimulus_amplitudes(x, fs: float, t0: float, event_times, pulse_ms: float = 5.0, pre_ms: float = 5.0) -> np.ndarray:
    """Amplitud de cada pulso: extremo en [t, t + pulse_ms] menos la mediana de [t − pre_ms, t)."""
    v = np.asarray(x, dtype=np.float64)
    out = []
    for t in event_times:
        i = int(round((t - t0) * fs))
        a, b = max(i - int(round(pre_ms * fs / 1000)), 0), min(i + max(int(round(pulse_ms * fs / 1000)), 1) + 1, v.size)
        if i <= a or b <= i:
            out.append(np.nan)
            continue
        base = float(np.median(v[a:i]))
        seg = v[i:b] - base
        out.append(float(seg[np.argmax(np.abs(seg))]))
    return np.asarray(out)


def group_amplitudes(amps, rel_tol: float = 0.05, resolution: float = 0.0) -> list[dict]:
    """Agrupa amplitudes de estímulo parecidas. Dos amplitudes van al mismo grupo si difieren menos de
    max(rel_tol·|a|, resolution). Devuelve grupos ordenados por amplitud con su mediana e índices."""
    a = np.asarray(amps, dtype=np.float64)
    order = [i for i in np.argsort(a) if np.isfinite(a[i])]
    groups = []
    for i in order:
        if groups and abs(a[i] - groups[-1]["ultima"]) <= max(rel_tol * abs(a[i]), resolution):
            groups[-1]["indices"].append(int(i))
            groups[-1]["ultima"] = a[i]
        else:
            groups.append({"indices": [int(i)], "ultima": a[i]})
    for g in groups:
        g["mediana"] = float(np.median(a[g["indices"]]))
        g["n"] = len(g["indices"])
        del g["ultima"]
    return groups


def auto_response_window(x, fs: float, t0: float, event_times, blank_ms: float, pre_ms: float = 10.0,
                         post_ms: float = 50.0, k: float = 5.0, margin_ms: float = 1.0) -> dict | None:
    """Ventana de respuesta desde el promedio de las respuestas alineadas.

    Basal del promedio: [−pre_ms, −0,5 ms]. Umbral: k × (DE de la basal de cada respuesta / √n), es decir, k veces
    el error estándar del promedio. Respuesta = primer y último instante después de blank_ms en que
    |promedio − basal| supera el umbral; ventana = [máx(blank_ms, inicio − margen), fin + margen].
    Devuelve None si el promedio no supera el umbral (no hay respuesta distinguible) o si hay menos de 2 eventos.
    """
    from .evoked import epochs
    ep = epochs(x, fs, t0, list(event_times), pre_ms, post_ms)
    n = len(ep["incluidos"])
    if n < 2:
        return None
    t, mat = ep["t_ms"], ep["matriz"]
    bmask = (t >= -pre_ms) & (t <= -0.5)
    if bmask.sum() < 3:
        return None
    base_each = mat[:, bmask]
    sd = float(np.mean(np.std(base_each, axis=1, ddof=1)))
    avg = ep["media"] - float(np.mean(base_each))
    thr = k * max(sd, 1e-12) / np.sqrt(n)
    after = t > blank_ms
    hit = np.flatnonzero(after & (np.abs(avg) > thr))
    if hit.size == 0:
        return None
    on, off = float(t[hit[0]]), float(t[hit[-1]])
    return {"inicio_ms": max(blank_ms, on - margin_ms), "fin_ms": min(post_ms, off + margin_ms),
            "respuesta_ms": (on, off), "umbral": thr, "n": n,
            "criterio": f"|promedio − basal| > {k:g}·EE del promedio después de {blank_ms:.2g} ms; margen {margin_ms:g} ms"}


def classify_recording(channels, fs: float, preferred_preset: str = "rata", lock_ms: float = 50.0,
                       lock_frac: float = 0.8, known_stim=()) -> list[dict]:
    """Clasifica todos los canales de un registro juntos. channels: lista de arrays.

    Corrección conjunta: un canal que parece ECG pero cuyos «latidos» caen casi todos (≥ lock_frac) dentro de
    los lock_ms posteriores a un pulso del canal de estímulo son respuestas evocadas repetidas, no un ECG.
    """
    out = [classify_channel(x, fs, preferred_preset) for x in channels]
    for i in known_stim:  # canales que la importación ya identificó como estímulo por su nombre
        if out[i]["funcion"] != STIM:
            out[i] = {"funcion": STIM, "motivo": "estímulo por el nombre del canal", "datos": {}}
    stims = [i for i, c in enumerate(out) if c["funcion"] == STIM]
    if not stims:
        return out
    from .evoked import detect_events
    th = stimulus_threshold(channels[stims[0]])
    ev = detect_events(channels[stims[0]], fs, 0.0, th["umbral"], th["direccion"], 0.005) if th else np.array([])
    if ev.size == 0:
        return out
    for i, c in enumerate(out):
        if c["funcion"] != ECG:
            continue
        cfg = G.ECGConfig.from_preset(c["datos"]["preajuste"])
        sig = np.asarray(channels[i], dtype=np.float64)
        if c["datos"].get("sin_red"):  # misma copia sin interferencia de red que decidió el tipo
            from ..dsp.transforms import notch
            from .quality import mains_interference
            mi = mains_interference(sig, fs)
            if mi:
                sig = notch(sig, fs, mi["frecuencia_hz"], 30.0, 3)
        r = G.detect_r_peaks(sig, fs, 0.0, cfg)["times"]
        if r.size == 0:
            continue
        j = np.searchsorted(ev, r, side="right") - 1
        lag = np.where(j >= 0, r - ev[np.clip(j, 0, None)], np.inf) * 1000.0
        frac = float(np.mean((lag >= 0) & (lag <= lock_ms)))
        if frac >= lock_frac:
            out[i] = {"funcion": EF, "motivo": f"complejos periódicos, pero el {frac * 100:.0f} % cae en los {lock_ms:g} ms "
                      "posteriores a un estímulo: son respuestas evocadas repetidas", "datos": {"ligados_al_estimulo": frac}}
    return out


def _prior_deflections(template, t_ms, qrs_on_ms, cfg) -> dict:
    """Mayor deflexión positiva y negativa en la ventana de búsqueda de P sobre la plantilla."""
    pp = G.P_PRESETS.get(cfg.preset, G.P_PRESETS["humano"])
    a_ms = qrs_on_ms - pp["p_window_s"] * 1000.0
    b_ms = qrs_on_ms - pp["p_guard_s"] * 1000.0
    base_m = (t_ms >= a_ms - 10.0) & (t_ms < a_ms)
    seg_m = (t_ms >= a_ms) & (t_ms <= b_ms)
    if base_m.sum() < 3 or seg_m.sum() < 3:
        return {}
    base = float(np.median(template[base_m]))
    seg, ts = template[seg_m] - base, t_ms[seg_m]
    ip, ineg = int(np.argmax(seg)), int(np.argmin(seg))
    return {"positiva": {"t_ms": float(ts[ip]), "amplitud": float(seg[ip])},
            "negativa": {"t_ms": float(ts[ineg]), "amplitud": float(seg[ineg])}}


def template_fiducials(x, fs: float, r_indices, cfg: G.ECGConfig, p_polarity: str = "auto",
                       exclude=(), ambiguity_ratio: float = 0.5) -> dict:
    """Fiduciales sobre el latido promedio. Devuelve offsets (ms respecto a R), la plantilla y avisos."""
    r_idx = np.asarray(r_indices, dtype=np.int64)
    if r_idx.size < 3:
        return {"offsets_ms": {}, "avisos": ["menos de 3 latidos: no hay plantilla"], "plantilla": None}
    rr_med = float(np.median(np.diff(r_idx))) / fs
    # ventana de la plantilla de la especie (N05: humano −0,45·RR a +0,65·RR; rata y ratón ±0,45·RR). Antes el
    # automático usaba siempre ±0,45·RR: con RR cortos el fin de T humano quedaba en el borde y no se trasladaba
    # a ningún latido (DEF-N06-04, ECG-H02)
    pre_f, post_f = G.TEMPLATE_WINDOW_FRAC.get(cfg.preset, (0.45, 0.45))
    q = G.beat_quality(x, fs, 0.0, list(r_idx / fs), pre_f * rr_med, exclude=exclude, post_window_s=post_f * rr_med)
    t_ms, tpl = np.asarray(q["t_ms"]), np.asarray(q["media"])
    if q["n"] < 3 or not np.all(np.isfinite(tpl)):
        return {"offsets_ms": {}, "avisos": ["plantilla con menos de 3 latidos completos"], "plantilla": q}
    c = int(np.argmin(np.abs(t_ms)))  # índice de R en la plantilla
    t0 = -c / fs
    out, avisos, notas = {}, [], {}
    qrs = G.qrs_assisted(tpl, fs, t0, [c], cfg)[0]
    if qrs["QRS_inicio"] is None:
        avisos.append("QRS: " + qrs["nota"])
    else:
        out["QRS_inicio"] = qrs["QRS_inicio"] * 1000.0
        out["QRS_fin"] = qrs["QRS_fin"] * 1000.0
    T = G.t_wave_assisted(tpl, fs, t0, [c], cfg,
                          [qrs["QRS_inicio"]] if qrs["QRS_inicio"] is not None else None,
                          [qrs["QRS_fin"]] if qrs["QRS_fin"] is not None else None)[0]
    if T["T_pico"] is None:
        avisos.append("onda T: " + T["nota"])
    else:
        out["T_pico"], out["T_fin"] = T["T_pico"] * 1000.0, T["T_fin"] * 1000.0
    if "QRS_inicio" in out:
        P = G.p_wave_assisted(tpl, fs, t0, [c], cfg, [qrs["QRS_inicio"]], None, p_polarity=p_polarity)[0]
        if P["P_inicio"] is None:
            avisos.append("onda P: " + P["nota"])
        else:
            out["P_inicio"] = P["P_inicio"] * 1000.0
            notas["P_pico_ms"] = P["P_pico"] * 1000.0
            notas["P_amplitud"] = P["amplitud_P"]
        defl = _prior_deflections(tpl, t_ms, out["QRS_inicio"], cfg)
        if defl:
            notas["deflexiones_previas"] = defl
            a_pos, a_neg = defl["positiva"]["amplitud"], -defl["negativa"]["amplitud"]
            if a_pos > 0 and a_neg > 0 and min(a_pos, a_neg) >= ambiguity_ratio * max(a_pos, a_neg):
                notas["P_ambigua"] = True
                avisos.append(f"onda P ambigua: hay una deflexión positiva a {defl['positiva']['t_ms']:.1f} ms "
                              f"({a_pos:.3g}) y una negativa a {defl['negativa']['t_ms']:.1f} ms ({-a_neg:.3g}) de "
                              f"tamaño comparable; polaridad usada: {p_polarity}. Elija la polaridad en el panel ECG.")
    return {"offsets_ms": out, "avisos": avisos, "notas": notas, "plantilla": q, "polaridad_P": p_polarity}
