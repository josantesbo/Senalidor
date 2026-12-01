"""Genera los ejercicios SINTÉTICOS de la capacitación L01 (ningún dato humano).

Uso: python tools/l01_ejercicios.py <carpeta_salida>

Escribe archivos de texto tipo LabChart (un canal «Canal 1», mV, 500 Hz, 60 s) y `SOLUCIONES_EJERCICIOS.json` con lo que
se espera observar en cada uno. Las señales son sumas de gaussianas (P, Q, R, S, T): sirven para aprender el flujo
y para reconocer situaciones, no para validar mediciones clínicas.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt  # noqa: E402

FS = 500.0
DUR = 60.0


def ecg(rr_ms=850.0, p_amp=0.12, t_amp=0.3, spikes_every=0, noise=0.01, seed=11, p_dt=-0.16):
    rng = np.random.default_rng(seed)
    w = dict(P=(p_dt, 0.02, p_amp), Q=(-0.03, 0.008, -0.15), R=(0.0, 0.010, 1.0), S=(0.03, 0.008, -0.25),
             T=(0.27, 0.04, t_amp))
    n = int(DUR * FS)
    t = np.arange(n) / FS
    y = np.zeros(n)
    r_t, tr = [], 0.5
    while tr < DUR - 0.8:
        r_t.append(tr)
        tr += rr_ms / 1000.0 + rng.normal(0, 0.015)
    spikes = []
    for k, tr in enumerate(r_t):
        for _, (dt, sg, a) in w.items():
            if a:
                add_gaussian(y, FS, tr + dt, sg, a)
        if spikes_every and k % spikes_every == 0 and k + 1 < len(r_t):
            ts = tr + 0.75 * (r_t[k + 1] - tr)
            add_gaussian(y, FS, ts, 0.006, 1.1)
            spikes.append(round(ts, 3))
    y += rng.normal(0, noise, n)
    return t, y, {"latidos_reales": len(r_t), "rr_nominal_ms": rr_ms, "artefactos_s": spikes}


EXERCISES = [
    ("SINTETICO_E1_ECG_normal.txt", dict(rr_ms=850.0), "humano",
     "ECG normal de demostración. Con la especie «humano» deben medirse RR, QRS, PR, QT, Tp–Te y TQ en casi todos "
     "los latidos. Los marcadores salen del latido promedio: el resumen avisa de variabilidad limitada por el método."),
    ("SINTETICO_E2_PR_sin_onda_P.txt", dict(rr_ms=850.0, p_amp=0.0), "humano",
     "No hay onda P. PR/PQ debe quedar «no disponible» en todos los latidos, con la causa; nunca un 0 ni un valor "
     "inventado. El ejercicio es comprobar la causa, no colocar una P."),
    ("SINTETICO_E3_TQ_artefacto_en_TP.txt", dict(rr_ms=985.0, spikes_every=3), "humano",
     "Cada 3 latidos hay un artefacto agudo en el segmento TP que el detector toma como R. Aparecen R de más, RR "
     "atípicos, TQ y QRS no disponibles alrededor del artefacto y marcadores «fuera de su latido» (aviso M02). El "
     "ejercicio es localizarlos con los filtros y decidir si el R es falso (se elimina y se recalcula) o si el latido "
     "se excluye."),
    ("SINTETICO_E4_especie_sin_confirmar.txt", dict(rr_ms=708.0), None,
     "ECG humano sin especie en los metadatos: «Analizar todo» pregunta la especie. Elija primero «Rata» para ver el "
     "efecto de un preajuste equivocado: en esta señal no se obtiene ningún QRS, PR, QT, Tp–Te ni TQ (en un ECG con "
     "QRS más estrecho el QRS puede salir, pero acortado), con aviso en la barra de contexto y en el resumen. Después corrija la especie a «humano» en los metadatos y repita el análisis."),
    ("SINTETICO_E5_PR_onda_P_baja.txt", dict(rr_ms=850.0, p_amp=0.03, noise=0.02), "humano",
     "Onda P de baja amplitud con más ruido. El inicio de P se fija en el latido promedio y se copia a cada latido: el "
     "PR sale idéntico en todos (DE 0) y no refleja variación entre latidos. Además, el QRS queda no disponible en "
     "parte de los latidos por el ruido. El inicio de P es la medición menos fiable (fallo conocido A4 de las "
     "verificaciones sintéticas): revisar los PR en la señal antes de usarlos."),
]


def main(out: str):
    os.makedirs(out, exist_ok=True)
    sol = {"aviso": "Datos SINTÉTICOS de capacitación. No son registros de personas ni sirven como validación.",
           "fs_hz": FS, "duracion_s": DUR, "ejercicios": []}
    for name, kw, especie, txt in EXERCISES:
        t, y, truth = ecg(**kw)
        write_labchart_txt(os.path.join(out, name), t, {"Canal 1": y}, {"Canal 1": "mV"}, FS,
                           comment="SINTETICO capacitacion L01")
        sol["ejercicios"].append({"archivo": name, "especie_a_confirmar": especie or "no indicada (parte del ejercicio)",
                                  "que_observar": txt, **truth})
    with open(os.path.join(out, "SOLUCIONES_EJERCICIOS.json"), "w", encoding="utf-8") as f:
        json.dump(sol, f, ensure_ascii=False, indent=1)
    print(f"{len(EXERCISES)} ejercicios en {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "salidas", "ejercicios_L01"))
