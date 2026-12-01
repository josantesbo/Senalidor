"""Geometría de las anotaciones de medición (sin Qt).

Traduce una fila de resultados (evocados o ECG) en primitivas que la interfaz dibuja sobre la onda:
segmentos, puntos, áreas y bandas. Cada primitiva pertenece a una capa que el usuario muestra u oculta.

Las posiciones salen de los mismos tiempos y valores de la fila (no se vuelven a medir): lo que se dibuja
es exactamente lo que dice la tabla. Las áreas se sombrean con las muestras del canal medido, a resolución
completa, entre los límites de la fila.

Primitivas (dict):
- {"tipo": "segmento", "x": [x0, x1], "y": [y0, y1], "estilo": "continua|discontinua|punteada",
   "flechas": bool, "etiqueta": str, "ancla": (x, y)}
- {"tipo": "punto", "x": x, "y": y, "simbolo": "t1|t|o|d", "etiqueta": str}
- {"tipo": "area", "x": arreglo, "y": arreglo, "y0": basal, "signo": "+|-", "etiqueta": str}
- {"tipo": "banda_x", "x0": a, "x1": b, "etiqueta": str}
Todas llevan "capa" y "color" (clave semántica; la interfaz la traduce a un color del tema).
"""
from __future__ import annotations

import numpy as np

# capas en el orden en que se ofrecen en el menú; (clave, nombre visible, visible por defecto)
EVOKED_LAYERS = (
    ("basal", "Basal y su ventana", True),
    ("picos", "Picos positivo y negativo", True),
    ("amplitud", "Amplitud pico a pico", True),
    ("fases", "Amplitud de cada fase (desde la basal)", True),
    ("duracion", "Duración de la respuesta", True),
    ("latencia", "Latencias desde el evento", False),
    ("area", "Área integrada", True),
    ("pendiente", "Pendiente máxima y mínima", False),
)
ECG_LAYERS = (
    ("ecg_ondas", "Ondas P, QRS y T", True),
    ("ecg_intervalos", "Intervalos PR, QRS, QT, Tp–Te", True),
    ("ecg_rr", "Intervalo RR", True),
    ("ecg_tq", "Intervalo TQ (fin de T → QRS siguiente)", True),
)
LAYERS = EVOKED_LAYERS + ECG_LAYERS
LAYER_NAMES = {k: n for k, n, _ in LAYERS}
DEFAULT_VISIBLE = {k: v for k, _, v in LAYERS}


def _v(row: dict, key: str):
    m = row.get(key)
    if isinstance(m, dict):
        return m.get("valor")
    return None


def plain_format(value, unit: str) -> str:
    if value is None:
        return "—"
    return f"{value:.4g} {unit}".strip()


def _label(row: dict, key: str, name: str, fmt) -> str:
    m = row.get(key) or {}
    txt = f"{name} = {fmt(m.get('valor'), m.get('unidad', ''))}"
    if m.get("estado") == "pendiente_revision":
        txt += " (pendiente)"
    elif m.get("estado") == "corregida_manual":
        txt += " (corregida)"
    return txt


def evoked_window(row: dict, cfg: dict) -> tuple[float, float] | None:
    """Intervalo absoluto (s) que abarca basal pre-evento y ventana de respuesta de la fila."""
    te = _v(row, "t_evento_s")
    if te is None:
        return None
    a = te + min(float(cfg.get("base_start_ms", 0.0)) if cfg.get("baseline_mode") == "pre_evento" else 0.0,
                 float(cfg.get("win_start_ms", 0.0))) / 1000.0
    b = te + float(cfg.get("win_end_ms", 20.0)) / 1000.0
    return a, b


def evoked_overlay(row: dict, cfg: dict, y, fs: float, t0: float, fmt=plain_format,
                   names: dict | None = None) -> list[dict]:
    """Primitivas de una fila de evocados. y: señal medida (unidades de la fila), fs, t0 del registro.

    names permite usar la nomenclatura elegida (clave → nombre visible) en las etiquetas."""
    names = names or {}
    nm = lambda k, d: names.get(k, d)  # noqa: E731
    out: list[dict] = []
    te = _v(row, "t_evento_s")
    base = _v(row, "basal")
    if te is None:
        return out
    if base is None:
        base = 0.0
    y = np.asarray(y, dtype=np.float64)
    w = evoked_window(row, cfg)
    w0 = te + float(cfg.get("win_start_ms", 0.0)) / 1000.0
    w1 = te + float(cfg.get("win_end_ms", 20.0)) / 1000.0
    i0 = max(int(round((w0 - t0) * fs)), 0)
    i1 = min(int(round((w1 - t0) * fs)), y.size)
    seg = y[i0:i1]
    seg = seg[np.isfinite(seg)]
    lo, hi = (float(seg.min()), float(seg.max())) if seg.size else (base - 1.0, base + 1.0)
    span = max(hi - lo, 1e-12)
    width = max(w1 - w0, 1e-9)

    # --- basal
    if cfg.get("baseline_mode") == "pre_evento":
        out.append({"tipo": "banda_x", "capa": "basal", "color": "basal",
                    "x0": te + float(cfg.get("base_start_ms", 0.0)) / 1000.0,
                    "x1": te + float(cfg.get("base_end_ms", 0.0)) / 1000.0, "etiqueta": "ventana basal"})
    elif cfg.get("baseline_mode") == "region" and cfg.get("base_region"):
        a, b = cfg["base_region"]
        out.append({"tipo": "banda_x", "capa": "basal", "color": "basal", "x0": float(a), "x1": float(b),
                    "etiqueta": "región basal"})
    out.append({"tipo": "segmento", "capa": "basal", "color": "basal", "estilo": "discontinua",
                "x": [w[0], w[1]], "y": [base, base], "flechas": False,
                "etiqueta": _label(row, "basal", nm("basal", "basal"), fmt) if "basal" in row else "",
                "ancla": (w[0], base), "alinear": "izquierda"})

    tp, tn = _v(row, "t_pico_positivo_s"), _v(row, "t_pico_negativo_s")
    vp, vn = _v(row, "pico_positivo"), _v(row, "pico_negativo")
    yp = base + vp if vp is not None else None
    yn = base + vn if vn is not None else None

    # --- picos
    if tp is not None and yp is not None:
        out.append({"tipo": "punto", "capa": "picos", "color": "pico_positivo", "x": tp, "y": yp, "simbolo": "t1",
                    "etiqueta": nm("pico_positivo", "pico +")})
    if tn is not None and yn is not None:
        out.append({"tipo": "punto", "capa": "picos", "color": "pico_negativo", "x": tn, "y": yn, "simbolo": "t",
                    "etiqueta": nm("pico_negativo", "pico −")})

    # --- amplitud pico a pico: guías horizontales desde cada pico hasta una barra vertical común
    if None not in (tp, tn, yp, yn) and _v(row, "pico_a_pico") is not None:
        xb = max(tp, tn) + 0.08 * width
        out.append({"tipo": "segmento", "capa": "amplitud", "color": "amplitud", "estilo": "punteada",
                    "x": [tp, xb], "y": [yp, yp], "flechas": False, "etiqueta": ""})
        out.append({"tipo": "segmento", "capa": "amplitud", "color": "amplitud", "estilo": "punteada",
                    "x": [tn, xb], "y": [yn, yn], "flechas": False, "etiqueta": ""})
        out.append({"tipo": "segmento", "capa": "amplitud", "color": "amplitud", "estilo": "continua",
                    "x": [xb, xb], "y": [yn, yp], "flechas": True,
                    "etiqueta": _label(row, "pico_a_pico", nm("pico_a_pico", "pico a pico"), fmt),
                    "ancla": (xb, (yp + yn) / 2)})

    # --- amplitud de cada fase, desde la basal
    for t_pk, y_pk, key, col in ((tp, yp, "pico_positivo", "pico_positivo"), (tn, yn, "pico_negativo", "pico_negativo")):
        if t_pk is not None and y_pk is not None:
            out.append({"tipo": "segmento", "capa": "fases", "color": col, "estilo": "continua",
                        "x": [t_pk, t_pk], "y": [base, y_pk], "flechas": True,
                        "etiqueta": _label(row, key, nm(key, key.replace("_", " ")), fmt),
                        "ancla": (t_pk, y_pk)})

    # --- duración: límites verticales y llave horizontal bajo la respuesta
    ta, tb = _v(row, "t_inicio_respuesta_s"), _v(row, "t_fin_respuesta_s")
    if ta is not None and tb is not None:
        ybr = lo - 0.22 * span
        for tx in (ta, tb):
            out.append({"tipo": "segmento", "capa": "duracion", "color": "duracion", "estilo": "discontinua",
                        "x": [tx, tx], "y": [ybr, hi], "flechas": False, "etiqueta": ""})
        crit = (row.get("duracion_respuesta") or {}).get("nota", "")
        out.append({"tipo": "segmento", "capa": "duracion", "color": "duracion", "estilo": "continua",
                    "x": [ta, tb], "y": [ybr, ybr], "flechas": True,
                    "etiqueta": _label(row, "duracion_respuesta", nm("duracion_respuesta", "duración"), fmt),
                    "ancla": ((ta + tb) / 2, ybr), "alinear": "debajo", "detalle": crit})

    # --- latencias desde el evento (por encima de la respuesta)
    k = 0
    for t_pk, key in ((tp, "latencia_pico_positivo"), (tn, "latencia_pico_negativo")):
        if t_pk is None or _v(row, key) is None:
            continue
        yl = hi + (0.10 + 0.08 * k) * span
        out.append({"tipo": "segmento", "capa": "latencia", "color": "latencia", "estilo": "continua",
                    "x": [te, t_pk], "y": [yl, yl], "flechas": True,
                    "etiqueta": _label(row, key, nm(key, key.replace("_", " ")), fmt), "ancla": ((te + t_pk) / 2, yl)})
        k += 1
    if k:
        out.append({"tipo": "segmento", "capa": "latencia", "color": "latencia", "estilo": "punteada",
                    "x": [te, te], "y": [lo, hi + (0.10 + 0.08 * (k - 1)) * span], "flechas": False,
                    "etiqueta": "evento"})

    # --- área: entre inicio y fin de respuesta si existen; si no, ventana completa (como la medida)
    if _v(row, "area_neta") is not None:
        if ta is not None and tb is not None:
            a_i, b_i = int(round((ta - t0) * fs)), int(round((tb - t0) * fs))
        else:
            a_i, b_i = i0, i1 - 1
        a_i, b_i = max(a_i, 0), min(b_i, y.size - 1)
        if b_i > a_i:
            xs = t0 + np.arange(a_i, b_i + 1) / fs
            ys = y[a_i:b_i + 1]
            lab = (_label(row, "area_neta", nm("area_neta", "área neta"), fmt) + " · "
                   + _label(row, "area_absoluta", nm("area_absoluta", "área absoluta"), fmt))
            out.append({"tipo": "area", "capa": "area", "color": "area_positiva", "x": xs, "y": ys, "y0": base,
                        "signo": "+", "etiqueta": _label(row, "area_positiva", nm("area_positiva", "área +"), fmt)})
            out.append({"tipo": "area", "capa": "area", "color": "area_negativa", "x": xs, "y": ys, "y0": base,
                        "signo": "-", "etiqueta": _label(row, "area_negativa", nm("area_negativa", "área −"), fmt),
                        "resumen": lab, "ancla": (float(xs[0]), hi + 0.25 * span)})

    # --- pendiente: tangente en el instante de la pendiente máxima y mínima
    hw = max(3.0 / fs, 0.05 * width)
    for tk, key, col in (("t_velocidad_despolarizacion_s", "velocidad_despolarizacion", "pendiente_max"),
                         ("t_velocidad_repolarizacion_s", "velocidad_repolarizacion", "pendiente_min")):
        ts, s = _v(row, tk), _v(row, key)
        if ts is None or s is None:
            continue
        i = int(round((ts - t0) * fs))
        if not 0 <= i < y.size or not np.isfinite(y[i]):
            continue
        y_c = float(y[i])
        out.append({"tipo": "segmento", "capa": "pendiente", "color": col, "estilo": "continua",
                    "x": [ts - hw, ts + hw], "y": [y_c - s * hw, y_c + s * hw], "flechas": False,
                    "etiqueta": _label(row, key, nm(key, key.replace("_", " ")), fmt), "ancla": (ts + hw, y_c + s * hw)})
    return out


ECG_WAVES = (("P", "P_inicio", "P_fin"), ("QRS", "QRS_inicio", "QRS_fin"), ("T", "T_pico", "T_fin"))
ECG_INTERVALS = (("PR_PQ", "P_inicio", "QRS_inicio", "PR/PQ"), ("QRS", "QRS_inicio", "QRS_fin", "QRS"),
                 ("QT", "QRS_inicio", "T_fin", "QT"), ("Tp_Te", "T_pico", "T_fin", "Tp–Te"))


def ecg_overlay(row: dict, fiducials: dict, y, fs: float, t0: float, t_next_r: float | None = None,
                t_prev_r: float | None = None, fmt=plain_format, t_next_qrs_on: float | None = None) -> list[dict]:
    """Primitivas de un latido. fiducials = {tipo: tiempo_s} ya asignados a este latido (P_inicio, P_fin,
    QRS_inicio, QRS_fin, T_pico, T_fin). Solo se dibuja lo que existe: no se inventan límites.
    t_next_qrs_on: inicio del QRS del latido siguiente (extremo final de TQ)."""
    out: list[dict] = []
    tr = _v(row, "t_R")
    if tr is None:
        return out
    y = np.asarray(y, dtype=np.float64)
    times = [tr] + [t for t in fiducials.values() if t is not None]
    a = min(times) - 0.02
    b = max(times) + 0.02
    i0, i1 = max(int(round((a - t0) * fs)), 0), min(int(round((b - t0) * fs)), y.size)
    seg = y[i0:i1]
    seg = seg[np.isfinite(seg)]
    lo, hi = (float(seg.min()), float(seg.max())) if seg.size else (-1.0, 1.0)
    span = max(hi - lo, 1e-12)
    ir = int(round((tr - t0) * fs))
    if 0 <= ir < y.size:
        out.append({"tipo": "punto", "capa": "ecg_ondas", "color": "R", "x": tr, "y": float(y[ir]), "simbolo": "t1",
                    "etiqueta": "R"})
    for name, k0, k1 in ECG_WAVES:
        t_a, t_b = fiducials.get(k0), fiducials.get(k1)
        if t_a is not None and t_b is not None and t_b > t_a:
            out.append({"tipo": "banda_x", "capa": "ecg_ondas", "color": f"onda_{name}", "x0": t_a, "x1": t_b,
                        "etiqueta": name})
        else:
            for k in (k0, k1):
                t = fiducials.get(k)
                if t is not None:
                    out.append({"tipo": "segmento", "capa": "ecg_ondas", "color": f"onda_{name}",
                                "estilo": "discontinua", "x": [t, t], "y": [lo, hi], "flechas": False,
                                "etiqueta": k})
    lvl = 0
    for key, k0, k1, name in ECG_INTERVALS:
        t_a, t_b = fiducials.get(k0), fiducials.get(k1)
        if t_a is None or t_b is None or _v(row, key) is None:
            continue
        yl = lo - (0.10 + 0.13 * lvl) * span
        out.append({"tipo": "segmento", "capa": "ecg_intervalos", "color": f"int_{key}", "estilo": "continua",
                    "x": [t_a, t_b], "y": [yl, yl], "flechas": True, "etiqueta": _label(row, key, name, fmt),
                    "ancla": (t_b, yl), "alinear": "derecha"})
        lvl += 1
    if t_prev_r is not None and _v(row, "RR") is not None:
        yr = hi + 0.10 * span
        out.append({"tipo": "segmento", "capa": "ecg_rr", "color": "R", "estilo": "continua",
                    "x": [t_prev_r, tr], "y": [yr, yr], "flechas": True, "etiqueta": _label(row, "RR", "RR", fmt),
                    "ancla": ((t_prev_r + tr) / 2, yr)})
    te = fiducials.get("T_fin")
    if te is not None and t_next_qrs_on is not None and _v(row, "TQ") is not None and t_next_qrs_on > te:
        # TQ: puntos en ambos extremos y flecha horizontal a la altura de la basal aproximada (mediana del tramo)
        ia, ib = max(int(round((te - t0) * fs)), 0), min(int(round((t_next_qrs_on - t0) * fs)) + 1, y.size)
        tramo = y[ia:ib]
        tramo = tramo[np.isfinite(tramo)]
        ytq = float(np.median(tramo)) if tramo.size else lo
        for tx, lab in ((te, "fin de T"), (t_next_qrs_on, "inicio QRS siguiente")):
            ix = int(round((tx - t0) * fs))
            if 0 <= ix < y.size and np.isfinite(y[ix]):
                out.append({"tipo": "punto", "capa": "ecg_tq", "color": "int_TQ", "x": tx, "y": float(y[ix]),
                            "simbolo": "o", "etiqueta": lab})
        out.append({"tipo": "segmento", "capa": "ecg_tq", "color": "int_TQ", "estilo": "continua",
                    "x": [te, t_next_qrs_on], "y": [ytq, ytq], "flechas": True, "etiqueta": _label(row, "TQ", "TQ", fmt),
                    "ancla": ((te + t_next_qrs_on) / 2, ytq), "alinear": "debajo"})
    return out


def beat_index_by_time(kind: str, t: float, r_times) -> int | None:
    """Latido que corresponde a un fiducial por su tiempo: P_inicio, P_fin y QRS_inicio al primer R posterior;
    QRS_fin, T_pico y T_fin al último R anterior. None si el tipo no es un fiducial."""
    if kind in ("P_inicio", "P_fin", "QRS_inicio"):
        return int(np.searchsorted(r_times, t, side="left"))
    if kind in ("QRS_fin", "T_pico", "T_fin"):
        return int(np.searchsorted(r_times, t, side="right")) - 1
    return None


def owner_conflict(kind: str, t: float, group: str, r_times, r_index: dict) -> tuple[int, int] | None:
    """(propietario, latido por tiempo) si el marcador se creó para un R (group = id de ese R, todavía presente) y
    su tiempo lo lleva a otro latido: hay un R entre el marcador y su latido (posible R falso o latido prematuro).
    Ese marcador no se usa en ningún latido (M02). Sin propietario conocido (a mano, proyectos antiguos o R
    borrado) manda el tiempo, como antes."""
    owner = r_index.get(group) if group else None
    k = beat_index_by_time(kind, t, r_times)
    if owner is None or k is None or owner == k:
        return None
    return owner, k


def explain_unavailable(used, bi: int, beats, fuera: dict) -> str | None:
    """Nota de un intervalo no disponible cuando alguno de sus marcadores se excluyó por `owner_conflict` (M02).

    used: [(tipo, latido)] en el orden del intervalo; bi: latido de la fila; beats: [{tipo: ...}] asignados;
    fuera: {(tipo, latido): texto} de los excluidos. Junta, sin repetir, «falta marcador: …» para lo que falta sin
    otra explicación y el texto de cada marcador excluido (P0-02). None si no interviene ningún marcador excluido o
    si el intervalo sale del registro: entonces vale la nota original."""
    falta, motivos = [], []
    for kind, j in used:
        if not 0 <= j < len(beats):
            return None
        if kind in beats[j]:
            continue
        if (kind, j) in fuera:
            if fuera[(kind, j)] not in motivos:
                motivos.append(fuera[(kind, j)])
        else:
            falta.append(kind + (" (latido siguiente)" if j != bi else ""))
    if not motivos:
        return None
    return "; ".join((["falta marcador: " + ", ".join(falta)] if falta else []) + motivos)


def beat_fiducials(markers, r_times, r_ids=None) -> list[dict]:
    """Asigna fiduciales a latidos con la misma regla que el cálculo de intervalos: P_inicio, P_fin y
    QRS_inicio al primer R posterior; QRS_fin, T_pico y T_fin al último R anterior. Si hay varios del mismo
    tipo, el más cercano al R. markers: iterable de (tipo, tiempo) o (tipo, tiempo, group). Con r_ids (id de
    cada R), un marcador cuyo R propietario sigue presente y no es el de su tiempo no se asigna (`owner_conflict`)."""
    r_times = np.asarray(r_times, dtype=float)
    r_index = {rid: i for i, rid in enumerate(r_ids) if rid} if r_ids is not None else {}
    beats: list[dict] = [dict() for _ in range(r_times.size)]
    for mk in markers:
        kind, t = mk[0], mk[1]
        k = beat_index_by_time(kind, t, r_times)
        if k is None or owner_conflict(kind, t, mk[2] if len(mk) > 2 else "", r_times, r_index) is not None:
            continue
        if 0 <= k < r_times.size:
            prev = beats[k].get(kind)
            if prev is None or abs(prev - r_times[k]) > abs(t - r_times[k]):
                beats[k][kind] = float(t)
    return beats


def nearest_row(times, t: float, max_dist: float | None = None) -> int | None:
    """Índice de la fila cuyo tiempo de referencia está más cerca de t (None si no hay o está lejos)."""
    arr = np.asarray([np.nan if v is None else v for v in times], dtype=float)
    if arr.size == 0 or not np.isfinite(arr).any():
        return None
    d = np.abs(arr - t)
    d[~np.isfinite(d)] = np.inf
    i = int(np.argmin(d))
    if max_dist is not None and d[i] > max_dist:
        return None
    return i


def event_row_at(rows: list[dict], cfg: dict, t: float) -> int | None:
    """Fila de evocados cuyo intervalo (basal + ventana) contiene t; si varias, la de evento más cercano."""
    best, best_d = None, np.inf
    for i, r in enumerate(rows):
        w = evoked_window(r, cfg)
        if w is None or not (w[0] <= t <= w[1]):
            continue
        d = abs(_v(r, "t_evento_s") - t)
        if d < best_d:
            best, best_d = i, d
    return best
