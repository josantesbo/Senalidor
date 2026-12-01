"""Caracterización del detector por forma (analysis/morph.py) con señales SINTÉTICAS de verdad conocida.

Uso: python tools/validar_morfologica.py [salida.md]
Mide aciertos, omisiones, falsos positivos, duplicados, error temporal del inicio y error de la amplitud pico a
pico medida en los eventos detectados, frente a: nivel de ruido, artefactos de una muestra, polaridad invertida,
eventos muy próximos y señal sin eventos. Estas cifras describen el comportamiento con estas señales; no son una
exactitud con respuestas reales.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np  # noqa: E402

from efanalyzer.analysis import evoked as E  # noqa: E402
from efanalyzer.analysis import morph as M  # noqa: E402
from efanalyzer.synthetic.generators import biphasic_train  # noqa: E402

FS = 10000.0
AMP = 1.0  # pico a pico verdadero = 2·AMP


def make(n_ev, noise, seed, polarity=1.0, artifacts=0, close_pairs=0, dur=30.0):
    rng = np.random.default_rng(seed)
    times = np.sort(rng.uniform(0.3, dur - 0.3, n_ev))
    # separación mínima de 60 ms entre eventos independientes
    if times.size:
        times = times[np.concatenate([[True], np.diff(times) > 0.06])]
    if close_pairs:
        extra = times[:close_pairs] + 0.008  # segundo evento a 8 ms: dentro del refractario
        times_all = np.sort(np.concatenate([times, extra]))
    else:
        times_all = times
    t, y, _, _ = biphasic_train(fs=FS, duration=dur, event_times=tuple(times_all),
                                amps_pos=tuple(AMP for _ in times_all), amps_neg=tuple(-AMP for _ in times_all),
                                noise_sd=0.0)
    y = polarity * y + rng.normal(0, noise, y.size)
    for _ in range(artifacts):
        y[rng.integers(0, y.size)] += rng.choice([-1, 1]) * 20 * AMP
    return t, y, times


def run_case(name, n_ev=60, noise=0.02, seeds=range(5), **kw):
    agg = {"verdaderos": 0, "aciertos": 0, "omisiones": 0, "falsos_positivos": 0, "duplicados": 0}
    terr, aerr = [], []
    for s in seeds:
        t, y, truth = make(n_ev, noise, s, **kw)
        r = M.detect_responses(y, FS, t[0])
        det = [e["t_inicio_s"] for e in r["eventos"]]
        sc = M.score_detections(det, truth, tol_s=0.01)
        for k in agg:
            agg[k] += sc[k]
        if sc["error_medio_ms"] is not None:
            terr.append(sc["error_medio_ms"])
        cfg = E.EvokedConfig(win_start_ms=0.0, win_end_ms=15.0, base_start_ms=-6.0, base_end_ms=-0.5)
        for e in r["eventos"]:
            m = E.measure_response(y, FS, t[0], e["t_s"], cfg, "mV")
            if m["pico_a_pico"]["valor"] is not None:
                aerr.append(m["pico_a_pico"]["valor"] - 2 * AMP)
    return {"caso": name, **agg, "error_inicio_ms": float(np.mean(terr)) if terr else None,
            "error_pp_medio": float(np.mean(aerr)) if aerr else None,
            "error_pp_max": float(np.max(np.abs(aerr))) if aerr else None}


SHAPES = {
    # forma: (lista de (retardo s, sigma s, amplitud), ventana de medida ms)
    "monofásica positiva": ([(0.004, 0.0008, 1.0)], 15.0),
    "trifásica": ([(0.003, 0.0006, 0.5), (0.0055, 0.0008, -1.0), (0.008, 0.0007, 0.4)], 15.0),
    "larga (≈45 ms, dos fases lentas)": ([(0.015, 0.006, 1.0), (0.035, 0.008, -0.6)], 60.0),
}


def make_shape(shape, n_ev, noise, seed, dur=30.0, min_sep=0.06, amp_sd=0.0):
    from efanalyzer.synthetic.generators import add_gaussian
    rng = np.random.default_rng(seed)
    comps, _ = SHAPES[shape]
    span = max(d + 4 * s for d, s, _ in comps)
    times = np.sort(rng.uniform(0.3, dur - 0.3 - span, n_ev))
    if times.size:
        keep = [times[0]]
        for t in times[1:]:
            if t - keep[-1] > max(min_sep, span + 0.02):
                keep.append(t)
        times = np.asarray(keep)
    clean = np.zeros(int(dur * FS))
    for te in times:
        a = float(np.exp(rng.normal(0, amp_sd))) if amp_sd else 1.0
        for d, s, amp in comps:
            add_gaussian(clean, FS, te + d, s, a * amp)
    return clean, clean + rng.normal(0, noise, clean.size), times


def run_shape(name, shape, n_ev=60, noise=0.02, seeds=range(5), **kw):
    agg = {"verdaderos": 0, "aciertos": 0, "omisiones": 0, "falsos_positivos": 0, "duplicados": 0}
    aerr = []
    win = SHAPES[shape][1]
    for s in seeds:
        clean, y, truth = make_shape(shape, n_ev, noise, s, **kw)
        r = M.detect_responses(y, FS, 0.0)
        sc = M.score_detections([e["t_inicio_s"] for e in r["eventos"]], truth, tol_s=0.012)
        for k in agg:
            agg[k] += sc[k]
        cfg = E.EvokedConfig(win_start_ms=0.0, win_end_ms=win, base_start_ms=-6.0, base_end_ms=-0.5)
        for e in r["eventos"]:
            m = E.measure_response(y, FS, 0.0, e["t_s"], cfg, "mV")["pico_a_pico"]["valor"]
            m0 = E.measure_response(clean, FS, 0.0, e["t_s"], cfg, "mV")["pico_a_pico"]["valor"]
            if m is not None and m0 is not None:
                aerr.append(m - m0)
    return {"caso": name, **agg, "error_inicio_ms": None,
            "error_pp_medio": float(np.mean(aerr)) if aerr else None,
            "error_pp_max": float(np.max(np.abs(aerr))) if aerr else None}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    cases = [
        run_case("ruido 1 % del pico", noise=0.01),
        run_case("ruido 5 %", noise=0.05),
        run_case("ruido 10 %", noise=0.10),
        run_case("ruido 15 %", noise=0.15),
        run_case("ruido 25 %", noise=0.25),
        run_case("polaridad invertida, ruido 5 %", noise=0.05, polarity=-1.0),
        run_case("20 artefactos de una muestra (20× el pico), ruido 5 %", noise=0.05, artifacts=20),
        run_case("10 pares a 8 ms (dentro del refractario), ruido 5 %", noise=0.05, close_pairs=10),
        run_case("sin eventos, ruido 5 %", n_ev=0, noise=0.05),
    ]
    shapes = [
        run_shape("monofásica positiva, ruido 2 %", "monofásica positiva"),
        run_shape("trifásica, ruido 2 %", "trifásica"),
        run_shape("larga (≈45 ms), ruido 2 %", "larga (≈45 ms, dos fases lentas)"),
        run_shape("trifásica con amplitudes variables (×e^N(0;0,6)), ruido 2 %", "trifásica", amp_sd=0.6),
        run_shape("pocos eventos (3 en 30 s), monofásica", "monofásica positiva", n_ev=3),
        run_shape("muchos eventos (≈1 cada 70 ms), monofásica", "monofásica positiva", n_ev=2000, min_sep=0.07),
    ]
    head = ("| Caso | Verdaderos | Aciertos | Omisiones | Falsos positivos | Duplicados | Error medio del inicio (ms) "
            "| Error medio pico a pico (mV) | Error máx. pico a pico (mV) |\n|---|---|---|---|---|---|---|---|---|\n")
    f = lambda v, d=3: "—" if v is None else f"{v:.{d}f}"  # noqa: E731
    lines = [f"| {c['caso']} | {c['verdaderos']} | {c['aciertos']} | {c['omisiones']} | {c['falsos_positivos']} | "
             f"{c['duplicados']} | {f(c['error_inicio_ms'])} | {f(c['error_pp_medio'], 4)} | {f(c['error_pp_max'], 4)} |"
             for c in cases]
    shape_lines = [f"| {c['caso']} | {c['verdaderos']} | {c['aciertos']} | {c['omisiones']} | {c['falsos_positivos']} | "
                   f"{c['duplicados']} | — | {f(c['error_pp_medio'], 4)} | {f(c['error_pp_max'], 4)} |" for c in shapes]
    txt = ("# Detección por forma: caracterización con señales sintéticas\n\n"
           f"Algoritmo `{M.ALGORITHM_VERSION}` con sus parámetros por defecto ({M.MorphConfig().to_dict()}).\n"
           f"Señales: respuestas bifásicas de pico a pico {2 * AMP:g} mV a {FS:g} Hz, 30 s, tiempos aleatorios "
           "irregulares (separación ≥ 60 ms), 5 semillas por caso. El ruido es gaussiano, en % del pico de una fase.\n"
           "Un acierto es un evento detectado a ≤ 10 ms del inicio verdadero; un duplicado, un segundo evento cerca "
           "del mismo verdadero. En los pares a 8 ms solo el primero cuenta como verdadero: el segundo cae dentro del "
           "refractario (20 ms) y se une al primero; contarlo aparte sería un duplicado.\n"
           "Lectura: con k = 8 se detecta lo que supera 8 veces el ruido robusto; con fases de 1 mV y ruido del 15 % "
           "(1/0,15 ≈ 6,7 veces) casi nada se detecta, por diseño (baje k si hace falta, con más riesgo de falsos "
           "positivos). Los artefactos aislados no crean eventos, pero si caen dentro de la ventana de una respuesta "
           "inflan su pico a pico (error máximo de la tabla): el control de calidad los marca como saltos. El pico a "
           "pico tiene sesgo positivo con ruido (máximo de una ventana ruidosa).\n"
           "El error de inicio compara el comienzo detectado con el tiempo del estímulo del generador (la respuesta "
           "sintética empieza unos ms después), por eso es positivo: describe el desfase, no un error de detección.\n\n"
           + head + "\n".join(lines)
           + "\n\n## Otras formas, amplitudes y densidades\n\nMismo detector y parámetros. Tolerancia de 12 ms respecto "
           "al estímulo del generador. El error de pico a pico compara la medida sobre la señal con ruido con la misma "
           "medida sobre la señal sin ruido en el mismo evento (aísla el efecto del ruido).\n\n"
           + head + "\n".join(shape_lines) + "\n\nEstas cifras describen el comportamiento con estas señales artificiales; "
           "no son una exactitud con respuestas reales, que siguen sin referencia.\n")
    print(txt)
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(txt)


if __name__ == "__main__":
    main()
