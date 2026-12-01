"""U01 (puerta GB): variabilidad de la frecuencia cardiaca en el dominio del tiempo, por especie.

Núcleo numérico independiente de la interfaz. Definiciones operativas (versión `HRV_VERSION`):

- **RR**: diferencia entre dos picos R consecutivos detectados o marcados, en ms.
- **NN**: RR elegible (ver causas de exclusión). Un RR excluido no se sustituye ni se interpola.
- **Par sucesivo elegible**: dos NN contiguos en el orden de los latidos, es decir, que comparten un R real
  (NN_i termina en el R donde empieza NN_{i+1}). Nunca se forman pares saltando un RR excluido: eliminar los
  excluidos y luego diferenciar unirían intervalos no adyacentes.
- **NNx** = número de pares sucesivos elegibles con |NN_{i+1} − NN_i| **estrictamente mayor** que x ms.
  Una diferencia exactamente igual a x no cuenta.
- **pNNx** (%) = 100 · NNx / N_pares_elegibles. Si N_pares_elegibles = 0, pNNx es **no evaluable** (`None`),
  nunca 0.
- **AVNN** = media de los NN; **SDNN** = desviación estándar muestral (n − 1) de los NN; **RMSSD** = raíz de la
  media de los cuadrados de las diferencias de los pares sucesivos elegibles; **FC media** = 60 000 / AVNN (lpm).
  Cada una exige un mínimo explícito de datos; por debajo, `None` con el motivo.

Exactitud: con la frecuencia de muestreo conocida, las comparaciones con el umbral se hacen en números enteros de
muestras (|ΔNN| · 1000 > x · fs), de modo que la igualdad exacta al umbral se reconoce sin error de coma flotante.
La resolución temporal es 1000/fs ms: un umbral de 5 ms con fs = 200 Hz equivale a una sola muestra y el
resultado debe leerse con esa limitación (se avisa).

Umbrales por defecto (configurables, **no son normas clínicas universales**):
humano NN50; rata NN5 (alternativa documental NN10); ratón NN5 (alternativa documental NN6). Sin especie
confirmada, los NNx dependientes de especie no se calculan salvo que el usuario fije los umbrales.

No se calculan índices espectrales (LF/HF): sus bandas no son transferibles entre especies sin revisar la
fisiología, la respiración, la longitud de ventana y la estacionariedad (ver U01_ECG_HRV_INTERESPECIES.md).
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from fractions import Fraction

import numpy as np

HRV_VERSION = "U01-hrv-1"

# umbrales x (ms) de NNx por especie: (por defecto, alternativas documentales)
SPECIES_NNX = {
    "humano": (50.0, (20.0,)),
    "rata": (5.0, (10.0,)),
    "raton": (5.0, (6.0,)),
}
# intervalo RR orientativo por perfil (ms): solo genera un aviso, no excluye (no es un filtro clínico)
SPECIES_RR_ORIENTATIVO_MS = {"humano": (240.0, 3000.0), "rata": (75.0, 500.0), "raton": (50.0, 400.0)}

# causas de exclusión de un RR (orden de prioridad)
C_NO_FINITO = "R no finito"
C_NO_POSITIVO = "RR ≤ 0 (R duplicado o desordenado)"
C_DISCONTINUIDAD = "cruza una discontinuidad o un tramo sin datos"
C_LATIDO_EXCLUIDO = "latido excluido (usuario o artefacto)"
C_FALTANTE = "posible latido no detectado (RR largo respecto de la mediana local)"
C_ATIPICO = "RR atípico respecto de la mediana local (posible ectópico o artefacto)"
CAUSES = (C_NO_FINITO, C_NO_POSITIVO, C_DISCONTINUIDAD, C_LATIDO_EXCLUIDO, C_FALTANTE, C_ATIPICO)


@dataclass
class HRVPolicy:
    """Política de cálculo. Todo lo que cambia un resultado está aquí y se guarda con él."""
    thresholds_ms: tuple | None = None   # None = los de la especie
    ectopic_pct: float = 20.0            # |RR − mediana local| / mediana local > pct → excluido
    missing_factor: float = 1.75         # RR > factor · mediana local → «posible latido no detectado»
    local_window: int = 5                # RR vecinos a cada lado para la mediana local
    min_nn_sdnn: int = 10                # NN mínimos para SDNN
    min_pairs_rmssd: int = 10            # pares mínimos para RMSSD
    min_pairs_pnnx: int = 1              # pares mínimos para pNNx (0 pares → siempre no evaluable)
    low_pairs_warning: int = 30          # aviso de baja precisión de pNNx por debajo de estos pares
    window_s: float | None = None        # ventanas consecutivas (None = registro completo)

    def to_dict(self):
        d = asdict(self)
        d["thresholds_ms"] = list(self.thresholds_ms) if self.thresholds_ms is not None else None
        return d


def species_thresholds(species: str | None) -> tuple | None:
    """Umbrales por defecto + alternativas documentales de la especie, o None si no está confirmada."""
    if species not in SPECIES_NNX:
        return None
    base, alt = SPECIES_NNX[species]
    return (base,) + tuple(alt)


def _label(x: float) -> str:
    return f"NN{x:g}"


def _local_medians(rr: np.ndarray, valid: np.ndarray, w: int) -> np.ndarray:
    """Mediana de los RR válidos vecinos (±w, sin el propio). Si hay menos de 2 vecinos, mediana global."""
    n = rr.size
    glob = float(np.median(rr[valid])) if valid.any() else float("nan")
    out = np.full(n, glob)
    for i in range(n):
        lo, hi = max(0, i - w), min(n, i + w + 1)
        idx = [j for j in range(lo, hi) if j != i and valid[j]]
        if len(idx) >= 2:
            out[i] = float(np.median(rr[idx]))
    return out


def _gt_threshold(d_samples, d_ms, x: float, fs: float | None) -> bool:
    """|ΔNN| > x, exacto en muestras si se conoce fs."""
    if fs is not None and d_samples is not None:
        return abs(d_samples) * 1000 > Fraction(str(x)) * Fraction(str(fs))
    return round(abs(d_ms), 6) > x


def classify_rr(r_times, fs: float | None = None, excluded_beats=(), gaps=(), policy: HRVPolicy | None = None):
    """Intervalos RR con su elegibilidad. Devuelve lista de dicts por RR:
    {i, t_inicio_s, t_fin_s, rr_ms, rr_muestras, nn: bool, causa: str|None, mediana_local_ms}."""
    pol = policy or HRVPolicy()
    r = np.asarray(r_times, dtype=np.float64).reshape(-1)
    excl = set(int(k) for k in excluded_beats)
    n = max(r.size - 1, 0)
    out = []
    if n == 0:
        return out
    rr = np.diff(r) * 1000.0
    samp = None
    if fs is not None and np.isfinite(fs) and fs > 0:
        with np.errstate(invalid="ignore"):
            idx = np.round(r * fs)
        samp = np.diff(idx)
    finite = np.isfinite(rr)
    pos = finite & (rr > 0)
    if samp is not None:
        pos &= np.isfinite(samp) & (samp > 0)
    cause = [None] * n
    for i in range(n):
        if not (np.isfinite(r[i]) and np.isfinite(r[i + 1])):
            cause[i] = C_NO_FINITO
        elif not pos[i]:
            cause[i] = C_NO_POSITIVO
        elif any(min(r[i + 1], b) > max(r[i], a) for a, b in gaps):
            cause[i] = C_DISCONTINUIDAD
        elif i in excl or (i + 1) in excl:
            cause[i] = C_LATIDO_EXCLUIDO
    base_valid = np.array([c is None for c in cause])
    med = _local_medians(np.where(base_valid, rr, np.nan), base_valid, pol.local_window)
    for i in range(n):
        if cause[i] is None and np.isfinite(med[i]) and med[i] > 0:
            if rr[i] > pol.missing_factor * med[i]:
                cause[i] = C_FALTANTE
            elif abs(rr[i] - med[i]) / med[i] * 100.0 > pol.ectopic_pct:
                cause[i] = C_ATIPICO
    for i in range(n):
        out.append({"i": i + 1, "t_inicio_s": float(r[i]), "t_fin_s": float(r[i + 1]),
                    "rr_ms": float(rr[i]) if np.isfinite(rr[i]) else None,
                    "rr_muestras": int(samp[i]) if samp is not None and np.isfinite(samp[i]) else None,
                    "nn": cause[i] is None, "causa": cause[i],
                    "mediana_local_ms": float(med[i]) if np.isfinite(med[i]) else None})
    return out


def _metrics(items: list[dict], thresholds, fs, pol: HRVPolicy) -> dict:
    """Métricas sobre una lista ordenada de RR clasificados (registro completo o una ventana)."""
    nn = [it for it in items if it["nn"]]
    nn_ms = np.array([it["rr_ms"] for it in nn], dtype=np.float64)
    # pares sucesivos: NN contiguos por índice de RR (comparten un R)
    pairs = [(a, b) for a, b in zip(items, items[1:]) if a["nn"] and b["nn"] and b["i"] == a["i"] + 1]
    # segmentos consecutivos válidos
    seg, segs = 0, []
    prev = None
    for it in items:
        if it["nn"] and prev is not None and prev["nn"] and it["i"] == prev["i"] + 1:
            seg += 1
        elif it["nn"]:
            if seg:
                segs.append(seg)
            seg = 1
        prev = it
    if seg:
        segs.append(seg)
    d_ms = [b["rr_ms"] - a["rr_ms"] for a, b in pairs]
    d_s = [(b["rr_muestras"] - a["rr_muestras"]) if a["rr_muestras"] is not None and b["rr_muestras"] is not None
           else None for a, b in pairs]
    m = {"n_RR": len(items), "n_NN": len(nn), "n_pares_elegibles": len(pairs), "n_segmentos_validos": len(segs),
         "segmento_mas_largo_NN": max(segs) if segs else 0,
         "excluidos_por_causa": {c: sum(1 for it in items if it["causa"] == c) for c in CAUSES
                                 if any(it["causa"] == c for it in items)}}
    reasons = {}
    m["AVNN_ms"] = float(nn_ms.mean()) if nn_ms.size else None
    if m["AVNN_ms"] is None:
        reasons["AVNN_ms"] = "sin intervalos NN"
    m["FC_media_lpm"] = 60000.0 / m["AVNN_ms"] if m["AVNN_ms"] else None
    if m["FC_media_lpm"] is None:
        reasons["FC_media_lpm"] = "sin intervalos NN"
    if nn_ms.size >= max(pol.min_nn_sdnn, 2):
        m["SDNN_ms"] = float(nn_ms.std(ddof=1))
    else:
        m["SDNN_ms"] = None
        reasons["SDNN_ms"] = f"{nn_ms.size} NN < mínimo {max(pol.min_nn_sdnn, 2)}"
    if len(pairs) >= max(pol.min_pairs_rmssd, 1):
        m["RMSSD_ms"] = float(math.sqrt(sum(x * x for x in d_ms) / len(d_ms)))
    else:
        m["RMSSD_ms"] = None
        reasons["RMSSD_ms"] = f"{len(pairs)} pares sucesivos < mínimo {max(pol.min_pairs_rmssd, 1)}"
    nnx = {}
    for x in thresholds or ():
        lab = _label(x)
        count = sum(1 for ds, dm in zip(d_s, d_ms) if _gt_threshold(ds, dm, x, fs))
        if len(pairs) == 0 or len(pairs) < pol.min_pairs_pnnx:
            p, why = None, ("sin pares sucesivos elegibles" if not pairs
                            else f"{len(pairs)} pares < mínimo {pol.min_pairs_pnnx}")
        else:
            p, why = 100.0 * count / len(pairs), None
        nnx[lab] = {"umbral_ms": x, "NNx": count if pairs else None, "pNNx_pct": p,
                    "denominador": len(pairs), "motivo_no_evaluable": why}
    m["NNx"] = nnx
    m["motivos_no_disponible"] = reasons
    return m


def analyze(r_times, fs: float | None = None, species: str | None = None, excluded_beats=(), gaps=(),
            policy: HRVPolicy | None = None, t_start: float | None = None, t_end: float | None = None) -> dict:
    """HRV temporal de un registro. `species`: «humano», «rata», «raton» confirmada, o None.

    excluded_beats: índices (0-based) de latidos excluidos; se excluyen los dos RR que tocan cada uno.
    gaps: [(t_a, t_b)] tramos sin datos o discontinuidades; un RR que los cruza no es NN.
    t_start/t_end: límites del registro analizado (para las ventanas)."""
    pol = policy or HRVPolicy()
    warns = []
    if pol.thresholds_ms is not None:
        thresholds = tuple(float(x) for x in pol.thresholds_ms)
        th_src = "elegidos por el usuario (perfil de investigación)"
    else:
        thresholds = species_thresholds(species)
        th_src = f"por defecto de la especie «{species}»" if thresholds else None
        if thresholds is None:
            warns.append("Especie no confirmada: NNx/pNNx no se calculan (el umbral depende de la especie). "
                         "Confirme la especie o fije los umbrales en un perfil de investigación.")
    r = np.asarray(r_times, dtype=np.float64).reshape(-1)
    n_nonfinite = int(np.sum(~np.isfinite(r)))
    items = classify_rr(r, fs, excluded_beats, gaps, pol)
    out = {"version": HRV_VERSION, "politica": pol.to_dict(), "especie": species, "umbrales_ms": list(thresholds or []),
           "origen_umbrales": th_src, "fs_hz": fs, "resolucion_ms": (1000.0 / fs) if fs else None,
           "n_R": int(r.size), "n_R_no_finitos": n_nonfinite}
    out.update(_metrics(items, thresholds, fs, pol))
    if fs:
        res_ms = 1000.0 / fs
        for x in thresholds or ():
            if x < 2 * res_ms:
                warns.append(f"NN{x:g} con fs = {fs:g} Hz: el umbral equivale a {x / res_ms:.2g} muestras; "
                             f"la cuantización temporal limita la precisión de pNN{x:g}.")
    if out["n_pares_elegibles"] and out["n_pares_elegibles"] < pol.low_pairs_warning and thresholds:
        warns.append(f"Solo {out['n_pares_elegibles']} pares sucesivos elegibles: pNNx con poca precisión.")
    lim = SPECIES_RR_ORIENTATIVO_MS.get(species)
    if lim:
        fuera = sum(1 for it in items if it["nn"] and not (lim[0] <= it["rr_ms"] <= lim[1]))
        if fuera:
            warns.append(f"{fuera} NN fuera del intervalo orientativo del perfil ({lim[0]:g}–{lim[1]:g} ms); "
                         "no se excluyen: revise la especie, la detección de R o el estado del animal.")
    if pol.window_s:
        a = t_start if t_start is not None else (float(np.nanmin(r)) if r.size else 0.0)
        b = t_end if t_end is not None else (float(np.nanmax(r)) if r.size else 0.0)
        wins = []
        k = 0
        while a + k * pol.window_s < b:
            w0, w1 = a + k * pol.window_s, a + (k + 1) * pol.window_s
            sub = [it for it in items if it["t_inicio_s"] >= w0 and it["t_fin_s"] <= w1]
            mm = _metrics(sub, thresholds, fs, pol)
            mm.update(ventana=k + 1, t_inicio_s=w0, t_fin_s=min(w1, b), completa=w1 <= b + 1e-9)
            wins.append(mm)
            k += 1
        out["ventanas"] = wins
        if wins and not wins[-1]["completa"]:
            warns.append("La última ventana es incompleta (más corta que las demás): se informa marcada.")
    out["intervalos"] = items
    out["advertencias"] = warns
    return out


def summary_row(h: dict) -> dict:
    """Fila plana (una por registro y señal) para las tablas exportadas; sin los RR individuales."""
    row = {"hrv_version": h["version"], "especie_hrv": h.get("especie") or "no confirmada",
           "origen_umbrales": h.get("origen_umbrales") or "—", "fs_hz": h.get("fs_hz"),
           "resolucion_ms": h.get("resolucion_ms"), "n_R": h["n_R"], "n_RR": h["n_RR"], "n_NN": h["n_NN"],
           "n_pares_elegibles": h["n_pares_elegibles"], "n_segmentos_validos": h["n_segmentos_validos"],
           "AVNN_ms": h["AVNN_ms"], "SDNN_ms": h["SDNN_ms"], "RMSSD_ms": h["RMSSD_ms"],
           "FC_media_NN_lpm": h["FC_media_lpm"]}
    for c in CAUSES:
        row[f"RR_excluidos: {c}"] = h["excluidos_por_causa"].get(c, 0)
    for lab, d in h["NNx"].items():
        row[f"{lab}"] = d["NNx"]
        row[f"p{lab}_pct"] = d["pNNx_pct"]
        row[f"p{lab}_denominador"] = d["denominador"]
        row[f"p{lab}_motivo"] = d["motivo_no_evaluable"] or ""
    row["motivos_no_disponible"] = "; ".join(f"{k}: {v}" for k, v in h["motivos_no_disponible"].items())
    row["advertencias_hrv"] = " | ".join(h.get("advertencias") or [])
    row["politica_hrv"] = json.dumps(h["politica"], ensure_ascii=False, sort_keys=True)
    return row


def summary_text(h: dict) -> str:
    """Resumen de una línea: NN, SDNN, RMSSD y cada pNNx con su numerador y denominador."""
    def v(x, d=1):
        return "—" if x is None else f"{x:.{d}f}"
    parts = [f"NN: {h['n_NN']} de {h['n_RR']} RR", f"SDNN: {v(h['SDNN_ms'])} ms", f"RMSSD(NN): {v(h['RMSSD_ms'])} ms"]
    for lab, d in (h.get("NNx") or {}).items():
        parts.append(f"p{lab}: " + (f"{d['pNNx_pct']:.1f} % ({d['NNx']}/{d['denominador']} pares)"
                                    if d["pNNx_pct"] is not None else "no evaluable"))
    if not h.get("NNx"):
        parts.append("pNNx: no calculado (especie no confirmada)")
    return " · ".join(parts)


def report_html(h: dict | None, esc) -> str:
    """Sección HTML del informe: definiciones, denominadores, exclusiones por causa y motivos de no disponibilidad."""
    if not h:
        return ""
    def v(x, d=2):
        return "no disponible" if x is None else f"{x:.{d}f}"
    rows = [("Picos R", h["n_R"]), ("Intervalos RR", h["n_RR"]), ("Intervalos NN elegibles", h["n_NN"]),
            ("Pares sucesivos elegibles (denominador de pNNx)", h["n_pares_elegibles"]),
            ("Segmentos consecutivos válidos", h["n_segmentos_validos"]),
            ("AVNN (ms)", v(h["AVNN_ms"])), ("SDNN (ms)", v(h["SDNN_ms"])), ("RMSSD de NN (ms)", v(h["RMSSD_ms"])),
            ("FC media de NN (lpm)", v(h["FC_media_lpm"], 1))]
    for lab, d in (h.get("NNx") or {}).items():
        rows.append((f"{lab} (|ΔNN| > {d['umbral_ms']:g} ms)", "no evaluable" if d["NNx"] is None else d["NNx"]))
        rows.append((f"p{lab} (%)", (f"{d['pNNx_pct']:.2f} ({d['NNx']} de {d['denominador']} pares)"
                                    if d["pNNx_pct"] is not None else f"no evaluable: {d['motivo_no_evaluable']}")))
    for c, n in (h.get("excluidos_por_causa") or {}).items():
        rows.append((f"RR excluidos: {c}", n))
    for k, why in (h.get("motivos_no_disponible") or {}).items():
        rows.append((f"{k} no disponible", why))
    body = "".join(f"<tr><td style='text-align:left'>{esc(str(a))}</td><td>{esc(str(b))}</td></tr>" for a, b in rows)
    warn = "".join(f"<li>{esc(w)}</li>" for w in h.get("advertencias") or [])
    return (f"<h3>Variabilidad de la frecuencia cardiaca (dominio del tiempo, {esc(h['version'])})</h3>"
            f"<p>Umbrales: {esc(', '.join(f'{x:g} ms' for x in h.get('umbrales_ms') or []) or 'ninguno')} "
            f"({esc(h.get('origen_umbrales') or 'especie no confirmada')}). NNx cuenta pares de NN consecutivos con "
            "diferencia estrictamente mayor que x; pNNx = NNx / pares elegibles × 100. Un RR excluido rompe la "
            "secuencia: no se forman pares a través de él. Resolución temporal: "
            f"{esc(v(h.get('resolucion_ms'), 3))} ms. Sin índices espectrales (LF/HF).</p>"
            f"<table><tr><th>Medida</th><th>Valor</th></tr>{body}</table>" + (f"<ul>{warn}</ul>" if warn else ""))


def nan_gaps(y, fs: float, t0: float) -> list[tuple[float, float]]:
    """Tramos no finitos de una señal como [(t_a, t_b)] (discontinuidades para `analyze`)."""
    bad = ~np.isfinite(np.asarray(y, dtype=np.float64))
    if not bad.any():
        return []
    d = np.diff(np.concatenate([[0], bad.astype(np.int8), [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(t0 + (s - 1) / fs, t0 + e / fs) for s, e in zip(starts, ends)]
