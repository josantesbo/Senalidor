"""Detección morfológica de respuestas cuando no hay canal de estímulo.

Criterio (explícito y configurable; ningún valor está validado con respuestas reales):
1. Tendencia lenta robusta: mediana de bloques de `detrend_ms`/8, mediana móvil de 9 bloques e interpolación
   lineal entre centros de bloque (coste lineal; exacta con una rampa; una respuesta o un artefacto breve no la
   desplaza). Se resta para que la deriva no dispare detecciones.
2. Ruido = DE robusta (1,4826·MAD) de lo que queda. Umbral = `k` · ruido.
3. Muestras con |x − tendencia| > umbral forman tramos. Tramos separados por menos de `merge_ms` se unen: una
   respuesta bifásica o con oscilaciones cuenta UNA vez.
4. Se descartan, con su motivo: tramos más cortos que `min_dur_ms` (picos de una muestra, interferencias); más
   largos que `max_dur_ms`; los que no vuelven al nivel previo (mediana de `return_ms` antes y después difiere
   más que el umbral: escalón o cambio de nivel); y los que tocan el valor máximo o mínimo del canal durante
   más de `sat_ms` (saturación).
5. Entre dos eventos debe haber al menos `refractory_ms`; si no, se conserva el de mayor amplitud.
6. El tiempo del evento es el inicio del tramo menos `pre_ms`: así la ventana de medida (relativa al evento)
   incluye el comienzo de la respuesta y la basal pre-evento queda antes de ella.

Devuelve también los candidatos rechazados con su motivo, para que se puedan revisar.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

ALGORITHM_VERSION = "morfologica-2"


@dataclass
class MorphConfig:
    k: float = 8.0
    detrend_ms: float = 200.0
    merge_ms: float = 5.0
    min_dur_ms: float = 0.3
    max_dur_ms: float = 80.0
    return_ms: float = 20.0
    refractory_ms: float = 20.0
    pre_ms: float = 2.0
    sat_ms: float = 0.5
    max_events: int = 100_000

    def to_dict(self):
        return asdict(self)


def robust_trend(x: np.ndarray, fs: float, detrend_ms: float) -> np.ndarray:
    """Tendencia lenta robusta (ver criterio 1). Lineal en coste; reproduce exactamente una rampa."""
    from scipy.ndimage import median_filter
    n = x.size
    blk = max(int(round(detrend_ms * fs / 1000.0 / 8.0)), 1)
    nb = -(-n // blk)
    if nb < 3:
        return np.full(n, float(np.median(x)))
    xp = np.concatenate([x, np.full(nb * blk - n, x[-1])])
    med = np.median(xp.reshape(nb, blk), axis=1)
    centers = (np.arange(nb) * blk + (blk - 1) / 2.0)
    centers[-1] = (nb - 1) * blk + (n - (nb - 1) * blk - 1) / 2.0  # último bloque incompleto
    h = 4
    k = min(h, nb - 1)
    left = 2 * med[0] - med[1:k + 1][::-1]
    right = 2 * med[-1] - med[-k - 1:-1][::-1]
    mp = median_filter(np.concatenate([left, med, right]), size=2 * h + 1, mode="nearest")[k:k + nb]
    # pendiente en los extremos: prolongar linealmente con los dos primeros/últimos centros
    return np.interp(np.arange(n), centers, mp, left=None, right=None) + _edge_slope(np.arange(n), centers, mp)


def _edge_slope(i, centers, mp):
    """Corrección para extrapolar linealmente fuera del primer y último centro (np.interp los deja planos)."""
    out = np.zeros(i.size)
    if centers.size >= 2:
        s0 = (mp[1] - mp[0]) / (centers[1] - centers[0])
        s1 = (mp[-1] - mp[-2]) / (centers[-1] - centers[-2])
        lo = i < centers[0]
        hi = i > centers[-1]
        out[lo] = (i[lo] - centers[0]) * s0
        out[hi] = (i[hi] - centers[-1]) * s1
    return out


def _runs(mask: np.ndarray) -> np.ndarray:
    """Pares [inicio, fin] (fin inclusivo) de tramos verdaderos."""
    if not mask.any():
        return np.empty((0, 2), dtype=np.int64)
    d = np.diff(mask.astype(np.int8), prepend=0, append=0)
    a = np.flatnonzero(d == 1)
    b = np.flatnonzero(d == -1) - 1
    return np.column_stack([a, b])


def detect_responses(x, fs: float, t0: float = 0.0, cfg: MorphConfig | None = None) -> dict:
    cfg = cfg or MorphConfig()
    x = np.asarray(x, dtype=np.float64)
    out = {"eventos": [], "rechazados": [], "parametros": cfg.to_dict(), "version": ALGORITHM_VERSION,
           "ruido": None, "umbral": None}
    finite = np.isfinite(x)
    if finite.sum() < 10:
        out["motivo"] = "señal vacía o sin valores finitos"
        return out
    xf = np.where(finite, x, np.nanmedian(x))
    trend = robust_trend(xf, fs, cfg.detrend_ms)
    r = xf - trend
    noise = 1.4826 * float(np.median(np.abs(r - np.median(r))))
    if not noise > 0:
        out["motivo"] = "ruido nulo: señal constante o cuantizada en exceso"
        return out
    thr = cfg.k * noise
    out["ruido"], out["umbral"] = noise, thr
    runs = _runs((np.abs(r) > thr) & finite)
    if runs.size == 0:
        return out
    # unir tramos cercanos (una respuesta con varias fases es un solo evento)
    gap = int(round(cfg.merge_ms * fs / 1000.0))
    merged = [list(runs[0])]
    for a, b in runs[1:]:
        if a - merged[-1][1] - 1 <= gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    lo, hi = float(np.nanmin(x)), float(np.nanmax(x))
    min_len = max(int(round(cfg.min_dur_ms * fs / 1000.0)), 2)
    sat_len = max(int(round(cfg.sat_ms * fs / 1000.0)), 2)
    cands = []
    for a, b in merged:
        seg = xf[a:b + 1]
        amp = float(np.max(np.abs(r[a:b + 1])))
        t_on = t0 + a / fs
        info = {"t_s": t_on - cfg.pre_ms / 1000.0, "t_inicio_s": t_on, "t_fin_s": t0 + b / fs,
                "duracion_ms": (b - a + 1) * 1000.0 / fs, "amplitud": amp, "amplitud_en_ruidos": amp / noise}
        above = np.abs(r[a:b + 1]) > thr
        if int(above.sum()) < min_len:
            cands.append((info, f"más corto que {cfg.min_dur_ms:g} ms sobre el umbral (pico aislado)"))
            continue
        if info["duracion_ms"] > cfg.max_dur_ms:
            cands.append((info, f"dura más de {cfg.max_dur_ms:g} ms (cambio de nivel o deriva, no una respuesta)"))
            continue
        ret = max(int(round(cfg.return_ms * fs / 1000.0)), 2)
        pre = xf[max(a - ret, 0):max(a - 1, 0)]
        post = xf[b + 2:b + 2 + ret]
        if pre.size >= 2 and post.size >= 2 and abs(float(np.median(post)) - float(np.median(pre))) > thr:
            cands.append((info, f"no vuelve al nivel previo en {cfg.return_ms:g} ms (escalón o cambio de nivel)"))
            continue
        at_rail = np.isclose(seg, hi) | np.isclose(seg, lo)
        if _runs(at_rail).shape[0] and int((_runs(at_rail)[:, 1] - _runs(at_rail)[:, 0] + 1).max()) >= sat_len:
            cands.append((info, f"en el valor extremo del canal durante ≥ {cfg.sat_ms:g} ms (posible saturación)"))
            continue
        cands.append((info, None))
    # periodo refractario: se conserva el de mayor amplitud
    ref = cfg.refractory_ms / 1000.0
    kept: list[dict] = []
    for info, why in cands:
        if why:
            out["rechazados"].append({**info, "motivo": why})
            continue
        if kept and info["t_inicio_s"] - kept[-1]["t_inicio_s"] < ref:
            loser = info if info["amplitud"] <= kept[-1]["amplitud"] else kept[-1]
            if loser is kept[-1]:
                kept[-1] = info
            out["rechazados"].append({**loser, "motivo": f"a menos de {cfg.refractory_ms:g} ms de otro evento mayor"})
            continue
        kept.append(info)
        if len(kept) >= cfg.max_events:
            out["motivo"] = f"se alcanzó el máximo de {cfg.max_events} eventos"
            break
    out["eventos"] = kept
    return out


def score_detections(detected, truth, tol_s: float) -> dict:
    """Aciertos, omisiones, falsos positivos, duplicados y error temporal frente a tiempos verdaderos."""
    det = np.sort(np.asarray(detected, dtype=float))
    tru = np.sort(np.asarray(truth, dtype=float))
    used = np.zeros(det.size, dtype=bool)
    errs, hit = [], 0
    for t in tru:
        if det.size == 0:
            break
        i = int(np.argmin(np.abs(det - t) + used * 1e9))
        if not used[i] and abs(det[i] - t) <= tol_s:
            used[i] = True
            hit += 1
            errs.append(det[i] - t)
    dup = 0
    for i in np.flatnonzero(~used):
        if tru.size and np.min(np.abs(tru - det[i])) <= tol_s:
            dup += 1
    fp = int((~used).sum()) - dup
    return {"verdaderos": int(tru.size), "detectados": int(det.size), "aciertos": hit, "omisiones": int(tru.size - hit),
            "falsos_positivos": fp, "duplicados": dup,
            "error_medio_ms": float(np.mean(errs) * 1000) if errs else None,
            "error_max_abs_ms": float(np.max(np.abs(errs)) * 1000) if errs else None}
