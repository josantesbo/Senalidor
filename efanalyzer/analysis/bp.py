"""S100 (S10): análisis de presión arterial continua (forma de onda), pulso a pulso, para humano, rata y ratón.

Qué hace
- Propone canales candidatos (nombre, unidad y forma de la señal) y explica por qué; el usuario elige.
- Unidades: mmHg, kPa, cmH2O y Pa se convierten a mmHg (1 kPa = 7,50062 mmHg; 1 cmH2O = 0,735559 mmHg). Una
  unidad vacía o desconocida es «UNIDAD NO DETERMINADA»: no se asume mmHg; se calcula en la unidad del canal, sin
  comprobaciones fisiológicas, y todo queda como REQUIERE REVISIÓN hasta que el usuario confirme la unidad.
- Pies de onda (inicio de cada pulso) con la función de suma de pendientes (SSF) de Zong et al. (2003, Computers in
  Cardiology 30:259–262; algoritmo wabp de PhysioNet) con umbral adaptativo por tramos; el pie es el mínimo antes
  de la subida.
- Por pulso i (del pie i al pie i+1): PAS = máximo; PAD = presión en el pie i (diastólica final antes de la subida);
  PAM = media de la onda en el pulso (integral / duración, no la fórmula PAD + PP/3); PP = PAS − PAD; intervalo entre
  pulsos e FC de pulso; tiempo de subida (pie → PAS) y de descenso (PAS → pie siguiente); dP/dt máximo y mínimo; área
  sobre la PAD del pulso (mmHg·s).
- Calidad por pulso: incompleto (sin pie siguiente o en el borde), pérdida o meseta, PP mínima, intervalo implausible
  para la especie, forma distinta de la plantilla. Un pulso sin evidencia queda NO EVALUABLE y no entra en los
  resúmenes; uno dudoso, REQUIERE REVISIÓN.
- Tipo de presión: arterial frente a ventricular (diastólica cercana a 0 y presión de pulso grande) cuando la unidad
  está determinada. No se confunden presión arterial continua, no invasiva continua y valores aislados.

Los perfiles por especie (tabla PROFILES) fijan ventanas de detección según la frecuencia esperada; los límites de
plausibilidad solo generan avisos (unidad o calibración probablemente incorrectas), no son rangos de normalidad.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy import signal as sps

from .common import AUTOMATICA, NO_DISPONIBLE, PENDIENTE, measure, unavailable

NO_EVALUABLE = "no_evaluable"
VERSION = "S100-presion-2"  # V-PA2: meseta para saturación, mediana local del intervalo, límites ventriculares

UNIT_TO_MMHG = {"mmhg": ("mmHg", 1.0), "mm hg": ("mmHg", 1.0), "torr": ("mmHg", 1.0),
                "kpa": ("kPa", 7.50062), "cmh2o": ("cmH2O", 0.735559), "cm h2o": ("cmH2O", 0.735559),
                "pa": ("Pa", 0.00750062)}
UNDETERMINED = "UNIDAD NO DETERMINADA"
UNCALIBRATED_UNITS = ("v", "mv", "µv", "uv")
TYPES = {"arterial": "Presión arterial continua (invasiva)",
         "no_invasiva": "Presión arterial continua no invasiva (p. ej., fotopletismografía digital)",
         "ventricular": "Presión ventricular",
         "aislados": "Valores aislados de presión (no forma de onda)"}

# perfiles por especie: FC esperada (lpm) para el periodo refractario, ventana de la SSF (s), pasa bajos de la
# detección y de la medición (Hz), búsqueda del pie (fracción del intervalo), límites de plausibilidad (mmHg)
PROFILES = {
    "humano": dict(hr_range=(30.0, 220.0), ssf_s=0.128, lp_detect=16.0, lp_measure=25.0, foot_search=0.35,
                   plaus=dict(PAS=(50.0, 260.0), PAD=(20.0, 160.0)), min_pp=5.0),
    "rata": dict(hr_range=(150.0, 650.0), ssf_s=0.040, lp_detect=40.0, lp_measure=60.0, foot_search=0.35,
                 plaus=dict(PAS=(40.0, 260.0), PAD=(15.0, 200.0)), min_pp=5.0),
    "raton": dict(hr_range=(250.0, 950.0), ssf_s=0.025, lp_detect=60.0, lp_measure=90.0, foot_search=0.35,
                  plaus=dict(PAS=(40.0, 220.0), PAD=(15.0, 180.0)), min_pp=5.0),
}


# V-PA2: límites de plausibilidad para presión VENTRICULAR (sistólica y telediastólica del ventrículo). Son amplios a
# propósito: solo detectan una unidad o una calibración erróneas (por ejemplo, kPa leídos como mmHg); no son rangos
# de normalidad. Con los de la PAD arterial, todos los pulsos ventriculares quedaban en revisión.
VENTRICULAR_PLAUS = dict(PAS=(30.0, 300.0), PAD=(-20.0, 60.0))


@dataclass
class BPConfig:
    species: str = "rata"
    pressure_type: str = "arterial"
    unit_confirmed: str = ""        # unidad elegida por el usuario si la del canal no está determinada
    template_r_min: float = 0.8     # correlación mínima con el pulso mediano (por debajo: REQUIERE REVISIÓN)
    ibi_outlier_pct: float = 25.0   # intervalo que difiere más de esto de la mediana local: REQUIERE REVISIÓN
    extra: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


def calibration_from_points(points) -> dict:
    """E110 (misión 7.2): calibración de dos puntos, p. ej. del transductor a 0 y 100 mmHg.
    points = [(valor_crudo_1, mmHg_1), (valor_crudo_2, mmHg_2)] → mmHg = crudo × ganancia + desplazamiento.
    La señal original no se modifica: la conversión se aplica al analizar y queda guardada con el resultado."""
    try:
        (r1, m1), (r2, m2) = [(float(a), float(b)) for a, b in points]
    except (TypeError, ValueError):
        raise ValueError("La calibración necesita dos pares (valor del canal, mmHg).") from None
    if not all(np.isfinite(v) for v in (r1, m1, r2, m2)):
        raise ValueError("Los valores de calibración deben ser números finitos.")
    if r1 == r2 or m1 == m2:
        raise ValueError("Los dos puntos de calibración deben ser distintos en el canal y en mmHg.")
    gain = (m2 - m1) / (r2 - r1)
    return {"puntos": [[r1, m1], [r2, m2]], "ganancia_mmHg_por_unidad": gain, "desplazamiento_mmHg": m1 - gain * r1}


def normalize_unit(unit: str, confirmed: str = "", calibration: dict | None = None) -> dict:
    """Unidad del canal → {unidad, factor a mmHg, estado}. Nunca supone mmHg si no lo dice el canal o el usuario.
    E110: con una calibración de dos puntos, la señal pasa a mmHg con ganancia y desplazamiento (`offset`)."""
    if calibration:
        c = calibration_from_points(calibration.get("puntos"))
        src = (unit or "?").strip() or "?"
        return {"unidad_original": src, "unidad": "mmHg", "factor": c["ganancia_mmHg_por_unidad"],
                "offset": c["desplazamiento_mmHg"], "estado": "determinada",
                "nota": (f"calibrada por el usuario con 2 puntos ({c['puntos'][0][0]:g} {src} = {c['puntos'][0][1]:g} "
                         f"mmHg; {c['puntos'][1][0]:g} {src} = {c['puntos'][1][1]:g} mmHg)"
                         + (f": {calibration['nota']}" if calibration.get("nota") else "")),
                "confirmada_por_usuario": True, "calibracion": dict(c, nota=calibration.get("nota", ""),
                                                                    fecha=calibration.get("fecha", ""))}
    u = (confirmed or unit or "").strip()
    key = u.lower().replace("₂", "2").replace(" ", "") if u else ""
    key = {"mmhg": "mmhg", "torr": "torr", "kpa": "kpa", "cmh2o": "cmh2o", "pa": "pa"}.get(key, key)
    if key in UNIT_TO_MMHG:
        name, f = UNIT_TO_MMHG[key]
        return {"unidad_original": u, "unidad": "mmHg", "factor": f, "estado": "determinada",
                "nota": "" if f == 1.0 else f"convertida de {name} a mmHg (× {f:g})",
                "confirmada_por_usuario": bool(confirmed)}
    if key in UNCALIBRATED_UNITS:
        return {"unidad_original": u, "unidad": u, "factor": None, "estado": "sin_calibrar",
                "nota": f"señal en {u}: sin calibración a presión; las presiones quedan en {u}",
                "confirmada_por_usuario": bool(confirmed)}
    return {"unidad_original": u, "unidad": u or "?", "factor": None, "estado": "no_determinada",
            "nota": f"{UNDETERMINED}: confirme la unidad del canal antes de interpretar las presiones",
            "confirmada_por_usuario": False}


_NAME_RE = re.compile(r"(presi|press|\bbp\b|abp|\bart|\bpa\b|\bpas\b|\bpad\b|\bpam\b|\bmap\b|lvp|\bvi\b|ventric|"
                      r"sist|diast|mmhg|aort|femor|carot|cnap|finap|telem)", re.I)


def candidate_score(name: str, unit: str, x, fs: float, species: str = "rata") -> tuple[float, list[str]]:
    """Puntuación 0–1 de que un canal sea de presión, con los motivos."""
    score, why = 0.0, []
    if _NAME_RE.search(name or ""):
        score += 0.35
        why.append(f"nombre «{name}»")
    nu = normalize_unit(unit)
    if nu["estado"] == "determinada":
        score += 0.35
        why.append(f"unidad {nu['unidad_original']}")
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size > fs * 2:
        seg = x[: int(min(x.size, fs * 30))]
        p = PROFILES.get(species, PROFILES["rata"])
        seg = seg - np.mean(seg)
        if np.std(seg) > 0:
            ac = np.correlate(seg[:: max(int(fs // 200), 1)], seg[:: max(int(fs // 200), 1)], mode="full")
            ac = ac[ac.size // 2:]
            fsd = fs / max(int(fs // 200), 1)
            lo, hi = int(fsd * 60.0 / p["hr_range"][1]), int(fsd * 60.0 / p["hr_range"][0])
            if hi > lo + 2 and ac[0] > 0 and hi < ac.size:
                peak = float(np.max(ac[lo:hi]) / ac[0])
                if peak > 0.5:
                    score += 0.2
                    why.append(f"pulsátil a una frecuencia plausible para {species} (autocorrelación {peak:.2f})")
            # suavidad: un ECG tiene mucha más energía de alta frecuencia que una onda de presión
            d = np.diff(seg)
            k = float(np.mean(d ** 4) / np.mean(d ** 2) ** 2) if np.mean(d ** 2) > 0 else 0.0
            if k < 12:
                score += 0.1
                why.append("forma suave (no parece ECG)")
    return min(score, 1.0), why


def candidate_channels(recording, species: str = "rata") -> list[dict]:
    out = []
    for c in recording.channels:
        s, why = candidate_score(c.name, c.unit, c.data, recording.fs, species)
        out.append({"canal_id": c.id, "canal": c.name, "unidad": c.unit, "puntuacion": round(s, 2), "motivos": why})
    out.sort(key=lambda d: -d["puntuacion"])
    return out


# --------------------------------------------------------------------------------------------- detección
def _lowpass(x, fs, fc):
    fc = min(fc, 0.45 * fs)
    sos = sps.butter(3, fc, btype="low", fs=fs, output="sos")
    return sps.sosfiltfilt(sos, x)


def _fill(x):
    x = np.asarray(x, dtype=np.float64).copy()
    bad = ~np.isfinite(x)
    if bad.all():
        return np.zeros_like(x), bad
    if bad.any():
        i = np.arange(x.size)
        x[bad] = np.interp(i[bad], i[~bad], x[~bad])
    return x, bad


def detect_feet(p, fs: float, species: str) -> np.ndarray:
    """Pies de onda (índices): función de suma de pendientes (SSF) con un umbral que sigue la altura de los pulsos
    recientes (25 % de la mediana de los 5 últimos aceptados) y pie por el método de las tangentes: cruce de la
    tangente en la pendiente máxima con la horizontal del mínimo anterior (inicio de la subida)."""
    prof = PROFILES.get(species, PROFILES["rata"])
    pf, _ = _fill(p)
    lp = _lowpass(pf, fs, prof["lp_detect"])
    d = np.diff(lp, prepend=lp[0])
    u = np.where(d > 0, d, 0.0)
    w = max(int(round(prof["ssf_s"] * fs)), 2)
    ssf = np.convolve(u, np.ones(w), mode="full")[: u.size]
    refr = max(int(round(fs * 60.0 / prof["hr_range"][1] * 0.8)), 1)
    cand, _ = sps.find_peaks(ssf, distance=refr, height=0.08 * np.percentile(ssf, 98) if ssf.size else 0.0)
    init = ssf[: int(5 * fs)]
    recent = [float(np.percentile(init, 98))] if init.size else [1.0]
    peaks = []
    for c in cand:
        ref = float(np.median(recent[-5:]))
        if ssf[c] >= 0.25 * ref:
            peaks.append(int(c))
            recent.append(float(ssf[c]))
    feet = []
    search_max = int(fs * 60.0 / prof["hr_range"][0] * prof["foot_search"])
    prev_pk = -1
    for pk in peaks:
        # la búsqueda empieza después del pico de la SSF anterior: el pie anterior está al principio de su subida y
        # buscar desde él tomaba la pendiente del pulso anterior (pulsos perdidos a frecuencias altas)
        lo = max(pk - search_max, prev_pk + 1, feet[-1] + 1 if feet else 0, 0)
        prev_pk = pk
        if pk - lo < 3:
            continue
        k_md = lo + int(np.argmax(d[lo:pk + 1]))           # pendiente máxima de la subida
        if k_md - lo < 2:
            continue
        k_min = lo + int(np.argmin(lp[lo:k_md]))           # mínimo antes de la subida (diastólica final)
        slope = d[k_md] * fs
        if slope <= 0:
            continue
        t_int = k_md / fs - (lp[k_md] - lp[k_min]) / slope
        f = int(round(min(max(t_int * fs, k_min), k_md)))
        if feet and f - feet[-1] < refr:
            continue
        feet.append(f)
    return np.asarray(feet, dtype=np.int64)


def _foot_min(lp, a, b_search):
    """Índice del mínimo de la onda en el entorno inmediato antes del pie (la diastólica final)."""
    lo = max(b_search, 0)
    return lo + int(np.argmin(lp[lo:a + 1])) if a >= lo else a


def _corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    den = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / den) if den > 0 else 0.0


def analyze(x, fs: float, t0: float, unit: str, cfg: BPConfig | None = None) -> dict:
    """Análisis pulso a pulso. Devuelve filas (una por pulso), resumen, unidad, tipo y avisos."""
    cfg = cfg or BPConfig()
    sp = cfg.species if cfg.species in PROFILES else "rata"
    prof = PROFILES[sp]
    nu = normalize_unit(unit, cfg.unit_confirmed, (cfg.extra or {}).get("calibracion"))
    factor = nu["factor"] if nu["factor"] is not None else 1.0
    offset = nu.get("offset", 0.0)  # solo con calibración de dos puntos; sin ella, p = crudo × factor como siempre
    out_unit = "mmHg" if nu["estado"] == "determinada" else nu["unidad"]
    raw = np.asarray(x, dtype=np.float64)
    p = raw * factor + offset if offset else raw * factor
    pf, bad = _fill(p)
    warnings = []
    if nu["estado"] != "determinada":
        warnings.append(nu["nota"])
    if cfg.pressure_type == "aislados":
        return isolated_values(p, t0, fs, out_unit, nu, cfg)
    if pf.size < fs * 2:
        return {"version": VERSION, "filas": [], "resumen": {}, "unidad": nu, "avisos": ["Registro demasiado corto "
                                                                                       "para analizar pulsos."],
                "config": cfg.to_dict()}
    feet = detect_feet(pf, fs, sp)
    pm = _lowpass(pf, fs, prof["lp_measure"])
    dpdt = np.gradient(pm) * fs  # mmHg/s
    # meseta en el extremo (saturación o fuera de rango) y tramos planos
    flat = np.zeros(pf.size, dtype=bool)
    still = np.abs(np.diff(pf)) <= max(1e-9, np.nanstd(pf) * 1e-6)
    from .quality import _runs
    # sin variación durante más de un pulso típico de la especie = sin señal (una meseta diastólica cuantizada es
    # más corta)
    flat_min = 0.75 * 60.0 / float(np.mean(prof["hr_range"]))
    for a, b in _runs(still, max(int(flat_min * fs), 3)):
        flat[a:b + 1] = True
    # saturación: mesetas en el máximo o el mínimo absolutos del registro, aunque sean cortas (picos recortados)
    sat = np.zeros(pf.size, dtype=bool)
    fin = pf[np.isfinite(raw)] if np.isfinite(raw).any() else pf
    span = float(np.ptp(fin)) if fin.size else 0.0
    if span > 0 and len(feet) > 3:
        # el máximo absoluto lo tiene siempre un pulso; si lo comparten 3 o más pulsos, la señal está recortada
        for v in (float(np.max(fin)), float(np.min(fin))):
            at = np.abs(pf - v) <= span * 1e-4
            # V-PA2: el recorte se reconoce por MESETAS (3 o más muestras seguidas en el extremo) en 3 o más pulsos.
            # Un extremo de una sola muestra que se repite en varios pulsos (caminata limitada, cuantización) no es
            # saturación. Reconocido el recorte, se marcan todos los pulsos que tocan ese nivel, también los que lo
            # tocan una o dos muestras (su PAS o PAD también está recortada).
            plateau = np.zeros(pf.size, dtype=bool)
            for ra, rb in _runs(at, 3):
                plateau[ra:rb] = True
            touched = sum(1 for i in range(len(feet) - 1) if plateau[feet[i]:feet[i + 1]].any())
            if touched >= 3:
                sat |= at
    lostmask = bad | flat
    rows = []
    n = len(feet)
    ibis = np.diff(feet) / fs * 1000.0 if n > 1 else np.zeros(0)
    med_ibi = float(np.median(ibis)) if ibis.size else None

    def local_med_ibi(i: int):
        """V-PA2: mediana LOCAL del intervalo (5 intervalos a cada lado). Con la mediana de todo el registro, un
        cambio de frecuencia sostenido (por ejemplo, la respuesta a un fármaco) marcaba la mitad de los pulsos."""
        if not ibis.size:
            return None
        lo_i, hi_i = max(0, i - 5), min(ibis.size, i + 6)
        return float(np.median(ibis[lo_i:hi_i]))
    lo_ibi, hi_ibi = 60000.0 / prof["hr_range"][1], 60000.0 / prof["hr_range"][0]
    # plantilla de pulso (mediana de pulsos completos, normalizados a 50 muestras)
    shapes = []
    for i in range(n - 1):
        a, b = feet[i], feet[i + 1]
        if b - a > 8 and not lostmask[a:b].any():
            seg = pm[a:b]
            shapes.append(np.interp(np.linspace(0, 1, 50), np.linspace(0, 1, seg.size), seg))
    tpl = np.median(np.stack(shapes), axis=0) if len(shapes) >= 3 else None
    for i in range(n):
        a = int(feet[i])
        b = int(feet[i + 1]) if i + 1 < n else None
        row = {"n_pulso": measure(i + 1, ""), "t_pie_s": measure(t0 + a / fs, "s")}
        reasons_ne, reasons_rev = [], []
        if b is None:
            reasons_ne.append("pulso incompleto: no hay pie siguiente (final del registro)")
        elif bad[a:b].any():
            reasons_ne.append("faltan muestras dentro del pulso (pérdida de señal)")
        elif flat[a:b].mean() > 0.05:
            reasons_ne.append("meseta dentro del pulso (señal sin variación)")
        elif sat[a:b].any():
            reasons_ne.append("saturación: varios pulsos tocan exactamente el máximo o el mínimo del registro (PAS o "
                              "PAD recortadas)")
        ibi = (b - a) / fs * 1000.0 if b is not None else None
        if ibi is not None and not (lo_ibi <= ibi <= hi_ibi):
            reasons_ne.append(f"intervalo entre pulsos implausible para {sp} ({ibi:.0f} ms)")
        if b is not None and not reasons_ne:
            seg = pm[a:b]
            k_sys = a + int(np.argmax(seg))
            sbp = float(pm[k_sys])
            back = max(a - int(0.15 * (b - a)), int(feet[i - 1]) + 1 if i > 0 else 0)
            dbp = float(pm[_foot_min(pm, a, back)])
            mapv = float(np.mean(pf[a:b]))
            pp = sbp - dbp
            if nu["estado"] == "determinada" and pp < prof["min_pp"]:
                reasons_ne.append(f"presión de pulso mínima ({pp:.1f} mmHg): no hay pulso reconocible")
            if tpl is not None:
                shp = np.interp(np.linspace(0, 1, 50), np.linspace(0, 1, seg.size), seg)
                r = _corr(shp, tpl)
                row["correlacion_plantilla"] = measure(r, "")
                if r < cfg.template_r_min:
                    reasons_rev.append(f"forma distinta del pulso mediano (r = {r:.2f})")
            back = max(a - int(0.25 * (b - a)), 0)
            if bad[back:a].any():
                reasons_rev.append("pie junto a un tramo sin datos: su posición y la PAD son inciertas")
            m_loc = local_med_ibi(i)
            if m_loc and abs(ibi - m_loc) / m_loc * 100.0 > cfg.ibi_outlier_pct:
                reasons_rev.append(f"intervalo atípico ({ibi:.0f} ms frente a la mediana local {m_loc:.0f} ms)")
            if nu["estado"] == "determinada":
                plaus = VENTRICULAR_PLAUS if cfg.pressure_type == "ventricular" else prof["plaus"]
                for k, v in (("PAS", sbp), ("PAD", dbp)):
                    lo, hi = plaus[k]
                    if not (lo <= v <= hi):
                        reasons_rev.append(f"{k} fuera de los límites de plausibilidad ({v:.0f} mmHg): revise "
                                           "unidad y calibración")
            else:
                reasons_rev.append(nu["nota"])
        if reasons_ne:
            why = "; ".join(reasons_ne)
            for k, u in (("PAS", out_unit), ("PAD", out_unit), ("PAM", out_unit), ("PP", out_unit),
                         ("IBI", "ms"), ("FC_pulso", "lpm"), ("t_subida", "ms"), ("t_descenso", "ms"),
                         ("dPdt_max", f"{out_unit}/s"), ("dPdt_min", f"{out_unit}/s"), ("area", f"{out_unit}·s")):
                row[k] = {"valor": None, "unidad": u, "estado": NO_EVALUABLE if "incompleto" not in why or
                          i + 1 < n else NO_DISPONIBLE, "nota": why}
            row["calidad_pulso"] = "no evaluable"
            row["excluido"] = "control de calidad: " + why
            rows.append(row)
            continue
        st = PENDIENTE if reasons_rev else AUTOMATICA
        note = "; ".join(reasons_rev)
        t_sys = (k_sys - a) / fs * 1000.0
        t_dec = (b - k_sys) / fs * 1000.0
        row.update({
            "t_sistolica_s": measure(t0 + k_sys / fs, "s", st, note),
            "PAS": measure(sbp, out_unit, st, note), "PAD": measure(dbp, out_unit, st, note),
            "PAM": measure(mapv, out_unit, st, note), "PP": measure(pp, out_unit, st, note),
            "IBI": measure(ibi, "ms", st, note), "FC_pulso": measure(60000.0 / ibi, "lpm", st, note),
            "t_subida": measure(t_sys, "ms", st, note), "t_descenso": measure(t_dec, "ms", st, note),
            "dPdt_max": measure(float(np.max(dpdt[a:k_sys + 1])) if k_sys > a else None, f"{out_unit}/s", st, note),
            "dPdt_min": measure(float(np.min(dpdt[k_sys:b])) if b > k_sys else None, f"{out_unit}/s", st, note),
            "area": measure(float(np.sum(pf[a:b] - dbp) / fs), f"{out_unit}·s", st, note)})
        row["calidad_pulso"] = "requiere revisión" if reasons_rev else "aceptable"
        rows.append(row)
    summary = summarize(rows, out_unit)
    ptype, ptype_why = classify_type(rows, nu, cfg.pressure_type)
    summary["tipo_presion"] = ptype
    summary["tipo_presion_motivo"] = ptype_why
    summary["unidad"] = out_unit
    summary["estado_unidad"] = nu["estado"]
    if summary.get("n_validos", 0) == 0:
        warnings.append("NO EVALUABLE: ningún pulso válido (revise el canal, la especie y la unidad).")
    elif summary["pct_validos"] < 50:
        warnings.append(f"REQUIERE REVISIÓN: solo {summary['pct_validos']:.0f} % de los pulsos son válidos.")
    if ptype == "ventricular" and cfg.pressure_type == "arterial":
        warnings.append("La forma de la onda parece de presión ventricular (diastólica cercana a 0): revise el tipo de "
                        "presión elegido.")
    return {"version": VERSION, "filas": rows, "resumen": summary, "unidad": nu, "avisos": warnings,
            "config": cfg.to_dict(), "perfil": {k: v for k, v in prof.items()}, "especie": sp}


def summarize(rows, unit: str) -> dict:
    valid = [r for r in rows if not r.get("excluido") and isinstance(r.get("PAS"), dict)
             and r["PAS"].get("valor") is not None]
    out = {"n_pulsos": len(rows), "n_validos": len(valid),
           "pct_validos": (100.0 * len(valid) / len(rows)) if rows else 0.0,
           "n_requieren_revision": sum(1 for r in valid if r["PAS"]["estado"] == PENDIENTE)}

    def stats(key):
        v = np.array([r[key]["valor"] for r in valid if r.get(key, {}).get("valor") is not None], dtype=float)
        if v.size == 0:
            return None, None, None, 0
        return float(np.mean(v)), (float(np.std(v, ddof=1)) if v.size > 1 else None), float(np.median(v)), int(v.size)
    for k in ("PAS", "PAD", "PAM", "PP", "IBI", "FC_pulso", "t_subida", "t_descenso", "dPdt_max", "dPdt_min",
              "area"):
        m, sd, med, nn = stats(k)
        out[f"{k}_media"], out[f"{k}_de"], out[f"{k}_mediana"], out[f"{k}_n"] = m, sd, med, nn
        if m and sd is not None and k in ("PAS", "PAD", "PAM", "IBI"):
            out[f"{k}_cv_pct"] = 100.0 * sd / abs(m)
    # variabilidad del intervalo entre pulsos: solo pares de pulsos válidos y consecutivos
    pairs = []
    for i in range(1, len(rows)):
        a, b = rows[i - 1], rows[i]
        if (not a.get("excluido") and not b.get("excluido") and a.get("IBI", {}).get("valor") is not None
                and b.get("IBI", {}).get("valor") is not None):
            pairs.append(b["IBI"]["valor"] - a["IBI"]["valor"])
    out["IBI_rmssd"] = float(np.sqrt(np.mean(np.square(pairs)))) if len(pairs) >= 2 else None
    out["IBI_rmssd_pares"] = len(pairs)
    out["unidad"] = unit
    return out


def classify_type(rows, nu, chosen: str) -> tuple[str, str]:
    """«arterial» o «ventricular» según la forma (solo con unidad determinada); si no, el elegido por el usuario."""
    if chosen in ("ventricular", "no_invasiva", "aislados"):
        return chosen, "elegido por el usuario"
    if nu["estado"] != "determinada":
        return "no determinado", "unidad no determinada: no se puede distinguir arterial de ventricular"
    v = [(r["PAD"]["valor"], r["PP"]["valor"], r["PAS"]["valor"]) for r in rows
         if isinstance(r.get("PAD"), dict) and r["PAD"].get("valor") is not None]
    if len(v) < 3:
        return "no determinado", "pocos pulsos válidos"
    dbp = float(np.median([a for a, _, _ in v]))
    ratio = float(np.median([b / c for _, b, c in v if c]))
    if dbp < 15.0 and ratio > 0.75:
        return "ventricular", f"diastólica mediana {dbp:.1f} mmHg y PP/PAS {ratio:.2f}: forma de presión ventricular"
    return "arterial", f"diastólica mediana {dbp:.1f} mmHg y PP/PAS {ratio:.2f}"


def isolated_values(p, t0, fs, unit, nu, cfg) -> dict:
    """Valores aislados (p. ej., tomas no invasivas guardadas como canal): solo estadística descriptiva de las
    lecturas distintas; nunca se tratan como forma de onda."""
    p = np.asarray(p, dtype=np.float64)
    idx = np.flatnonzero(np.isfinite(p))
    if idx.size == 0:
        return {"version": VERSION, "filas": [], "resumen": {}, "unidad": nu, "config": cfg.to_dict(),
                "avisos": ["NO EVALUABLE: el canal no tiene valores."]}
    change = np.r_[True, np.diff(p[idx]) != 0]
    vals = p[idx][change]
    times = t0 + idx[change] / fs
    rows = [{"n_pulso": measure(i + 1, ""), "t_pie_s": measure(t, "s"),
             "PAM": measure(v, unit, AUTOMATICA, "lectura aislada")} for i, (t, v) in enumerate(zip(times, vals))]
    summ = {"n_lecturas": int(vals.size), "media": float(np.mean(vals)),
            "de": float(np.std(vals, ddof=1)) if vals.size > 1 else None, "unidad": unit,
            "tipo_presion": "aislados", "tipo_presion_motivo": "elegido por el usuario"}
    return {"version": VERSION, "filas": rows, "resumen": summ, "unidad": nu, "config": cfg.to_dict(),
            "avisos": ["Valores aislados: no se calculan PAS, PAD ni variabilidad latido a latido."]}


def summary_rows(res: dict, rid: str = "", registro: str = "", senal: str = "") -> list[dict]:
    """Fila de resumen para tablas y exportaciones (hoja PRESION_ARTERIAL)."""
    s = res.get("resumen") or {}
    u = s.get("unidad", "")
    row = {"registro_id": rid, "registro": registro, "senal": senal, "especie": res.get("especie"),
           "tipo_presion": s.get("tipo_presion"), "unidad": u, "estado_unidad": s.get("estado_unidad"),
           "n_pulsos": s.get("n_pulsos"), "n_validos": s.get("n_validos"),
           "pct_validos": s.get("pct_validos")}
    for k in ("PAS", "PAD", "PAM", "PP", "FC_pulso", "IBI"):
        row[f"{k}_media"] = s.get(f"{k}_media")
        row[f"{k}_de"] = s.get(f"{k}_de")
    row["IBI_rmssd"] = s.get("IBI_rmssd")
    row["avisos"] = " | ".join(res.get("avisos") or [])
    return [row]


def unavailable_row(reason: str) -> dict:
    return {"PAS": unavailable("mmHg", reason)}
