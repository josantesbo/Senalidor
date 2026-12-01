"""S100 (S10): presión arterial sintética con verdad conocida (humano, rata, ratón).

Cada pulso va de un pie al siguiente: subida rápida (medio coseno) hasta la sistólica, descenso con muesca dícrota y
caída exponencial hacia la diastólica del pulso siguiente. Verdad por pulso: tiempo del pie, PAS, PAD (presión en el
pie), PAM (media numérica de la onda generada entre pies) e intervalo. Condiciones: limpio, ruido, deriva,
saturación, pulsos incompletos (pérdida), cambios de frecuencia, amplitudes variables y presión ventricular.
Todo sintético.
"""
from __future__ import annotations

import numpy as np

CONDITIONS = ("limpio", "ruido", "deriva", "saturacion", "pulsos_incompletos", "cambios_frecuencia",
              "amplitudes_variables", "ventricular")
MODEL = {
    "humano": dict(fs=250.0, hr=(60.0, 85.0), sbp=(110.0, 135.0), dbp=(65.0, 85.0), duration=60.0, up=0.15),
    "rata": dict(fs=1000.0, hr=(320.0, 420.0), sbp=(105.0, 130.0), dbp=(70.0, 90.0), duration=30.0, up=0.22),
    "raton": dict(fs=2000.0, hr=(480.0, 650.0), sbp=(95.0, 120.0), dbp=(65.0, 85.0), duration=20.0, up=0.25),
}


def _pulse_shape(n: int, up_frac: float, ventricular: bool = False) -> np.ndarray:
    """Forma normalizada de un pulso (0 en el pie y al final, 1 en la sistólica)."""
    u = np.linspace(0.0, 1.0, n, endpoint=False)
    y = np.zeros(n)
    nu = max(int(up_frac * n), 2)
    y[:nu] = 0.5 - 0.5 * np.cos(np.pi * u[:nu] / up_frac)
    if ventricular:
        # meseta sistólica y relajación rápida hasta ~0 (diástole larga y plana)
        plateau = max(int(0.18 * n), 1)
        y[nu:nu + plateau] = 1.0 - 0.08 * np.linspace(0, 1, plateau)
        k = nu + plateau
        fall = max(int(0.12 * n), 2)
        y[k:k + fall] = (1.0 - 0.08) * (0.5 + 0.5 * np.cos(np.pi * np.linspace(0, 1, fall)))
        y[k + fall:] = 0.02 * np.linspace(0, 1, n - k - fall) if n - k - fall > 0 else y[k + fall:]
        return y
    rest = u[nu:]
    tau = 0.30
    span = 1.0 - up_frac
    z = (rest - up_frac) / span                      # 0 → 1 a lo largo del descenso
    decay = (np.exp(-z * span / tau) - np.exp(-span / tau)) / (1.0 - np.exp(-span / tau))
    env = 1.0 - z                                    # la muesca y la onda dícrota se anulan en el pie siguiente
    notch = 0.10 * np.exp(-0.5 * ((z - 0.30) / 0.04) ** 2) * env
    bump = 0.06 * np.exp(-0.5 * ((z - 0.40) / 0.06) ** 2) * env
    y[nu:] = np.minimum(decay - notch + bump, 0.97)
    return np.clip(y, -0.02, 1.0)


def generate(condition: str = "limpio", species: str = "rata", seed: int = 1, duration: float | None = None,
             unit: str = "mmHg") -> dict:
    if condition not in CONDITIONS:
        raise ValueError(f"condición desconocida: {condition}")
    m = MODEL[species]
    rng = np.random.default_rng(seed)
    fs = m["fs"]
    dur = float(duration or m["duration"])
    n = int(round(dur * fs))
    t = np.arange(n) / fs
    hr = rng.uniform(*m["hr"])
    ventricular = condition == "ventricular"
    feet, sbps, dbps = [], [], []
    tf = 0.2 + rng.uniform(0, 60.0 / hr)
    k = 0
    while tf < dur:
        feet.append(tf)
        rr = 60.0 / hr * (1 + 0.03 * np.sin(2 * np.pi * 0.25 * tf) + 0.01 * rng.normal())
        if condition == "cambios_frecuencia" and tf > dur / 2:
            rr *= 0.75  # la frecuencia sube un 33 % en la segunda mitad
        sb = rng.uniform(*m["sbp"]) if k == 0 else np.clip(sbps[-1] + rng.normal(0, 1.5), m["sbp"][0] - 10,
                                                            m["sbp"][1] + 10)
        db = rng.uniform(*m["dbp"]) if k == 0 else np.clip(dbps[-1] + rng.normal(0, 1.0), m["dbp"][0] - 8,
                                                            m["dbp"][1] + 8)
        sb = max(sb, db + 25.0)  # las dos caminatas aleatorias no pueden cruzarse: presión de pulso ≥ 25 mmHg
        if condition == "amplitudes_variables":
            f = 1.0 + 0.4 * np.sin(2 * np.pi * tf / max(dur / 3, 1))
            sb = db + (sb - db) * f
        if ventricular:
            db = rng.uniform(2.0, 8.0)
        sbps.append(float(sb))
        dbps.append(float(db))
        tf += rr
        k += 1
    feet = np.asarray(feet)
    p = np.zeros(n)
    idx = np.round(feet * fs).astype(int)
    truth_rows = []
    for i in range(len(idx)):
        a = idx[i]
        b = idx[i + 1] if i + 1 < len(idx) else n
        if a >= n:
            break
        L = b - a
        # el último pulso del registro puede quedar cortado (o ser más largo que un pulso nominal)
        shape = _pulse_shape(L if i + 1 < len(idx) else max(L, int(round(fs * 60.0 / hr))), m["up"], ventricular)[:L]
        d_next = dbps[i + 1] if i + 1 < len(dbps) else dbps[i]
        base = np.linspace(dbps[i], d_next, L, endpoint=False)
        p[a:b] = base + (sbps[i] - dbps[i]) * shape
        if i + 1 < len(idx) and b <= n:
            seg = p[a:b]
            truth_rows.append({"t_pie_s": a / fs, "PAS": float(seg.max()), "PAD": float(seg[0]),
                               "PAM": float(seg.mean()), "IBI_ms": (b - a) / fs * 1000.0})
    p[: idx[0]] = np.linspace(dbps[0] + 8.0, dbps[0], idx[0])  # final del pulso anterior al registro
    if condition == "deriva":
        # deriva lenta de la presión (parte de la señal medida): la verdad se calcula después de añadirla
        p += 6.0 * np.sin(2 * np.pi * 0.05 * t)
        for r in truth_rows:
            i0 = int(round(r["t_pie_s"] * fs))
            i1 = i0 + int(round(r["IBI_ms"] / 1000.0 * fs))
            seg = p[i0:i1]
            r.update(PAS=float(seg.max()), PAD=float(seg[0]), PAM=float(seg.mean()))
    lost = np.zeros(n, dtype=bool)
    if condition == "ruido":
        p += rng.normal(0, 2.0, n)
    elif condition == "saturacion":
        top = np.percentile(p, 90)
        p = np.minimum(p, top)  # amplificador saturado: recorta las sistólicas (la verdad de PAS ya no se ve)
        lost[p >= top - 1e-9] = True
    elif condition == "pulsos_incompletos":
        a0, a1 = int(0.45 * n), int(0.55 * n)
        p[a0:a1] = np.nan
        lost[a0:a1] = True
    keep = []
    for r in truth_rows:
        i0 = int(round(r["t_pie_s"] * fs))
        i1 = i0 + int(round(r["IBI_ms"] / 1000.0 * fs))
        r["sin_senal"] = bool(lost[i0:i1].any())
        keep.append(r)
    if unit == "kPa":
        p = p / 7.50062
    return {"t": t, "p": p, "fs": fs, "unidad": unit,
            "verdad": {"condicion": condition, "especie": species, "semilla": seed, "fc_lpm": hr, "pulsos": keep,
                       "pies_s": feet.tolist(), "ventricular": ventricular}}
