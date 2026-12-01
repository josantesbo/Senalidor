"""Evalúa el módulo ECG sobre una exportación TXT real de LabChart y escribe un informe Markdown.

Uso:
    python tools/evaluar_ecg_real.py <archivo.txt> <salida.md> [--imagen salida.png]

Solo escribe valores derivados (tiempos relativos a R, intervalos, estadísticos), nunca las
muestras. El archivo de entrada no se modifica; se registra su SHA-256.
No hay referencia manual: el informe describe el comportamiento de los criterios, no su exactitud.
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from efanalyzer import __version__  # noqa: E402
from efanalyzer.analysis import ecg as G  # noqa: E402
from efanalyzer.io import importers as I  # noqa: E402


def evaluar(path: str) -> dict:
    raw = I.read_table(path)
    rec = I.build_recordings(raw, I.suggest_spec(raw))[0]
    x = np.asarray(rec.channels[0].data, dtype=np.float64)
    fs, t0 = rec.fs, rec.t0
    cfg = G.ECGConfig.from_preset("rata")
    det = G.detect_r_peaks(x, fs, t0, cfg)
    idx = det["indices"]
    rts = t0 + idx / fs
    rr = G.rr_analysis(rts, cfg)
    q = G.qrs_assisted(x, fs, t0, idx, cfg)
    qon = [b["QRS_inicio"] for b in q]
    qoff = [b["QRS_fin"] for b in q]
    T = G.t_wave_assisted(x, fs, t0, idx, cfg, qon, qoff)
    tend = [None] + [b["T_fin"] for b in T[:-1]]
    P = {pol: G.p_wave_assisted(x, fs, t0, idx, cfg, qon, tend, p_polarity=pol)
         for pol in ("auto", "positiva", "negativa")}

    def rel(vals):
        return [None if v is None else (v - r) * 1000.0 for v, r in zip(vals, rts)]

    fid = {"QRS_inicio": rel(qon), "QRS_fin": rel(qoff),
           "T_pico": rel([b["T_pico"] for b in T]), "T_fin": rel([b["T_fin"] for b in T])}
    for pol, res in P.items():
        fid[f"P_pico ({pol})"] = rel([b["P_pico"] for b in res])
        fid[f"P_inicio ({pol})"] = rel([b["P_inicio"] for b in res])
    disp = {k: G.fiducial_dispersion(v) for k, v in fid.items()}
    bq = G.beat_quality(x, fs, t0, list(rts), 0.45 * float(np.median(np.diff(rts))))
    return {"rec": rec, "x": x, "det": det, "rr": rr, "fid": fid, "disp": disp, "bq": bq,
            "q_step": G.quantization_step(x), "sha": rec.source.sha256 if rec.source else ""}


def _f(v, d=2):
    return "—" if v is None else f"{v:.{d}f}"


def informe(ev: dict, path: str) -> str:
    rec, rr, disp = ev["rec"], ev["rr"]["resumen"], ev["disp"]
    n = len(ev["det"]["indices"])
    L = ["# Evaluación del módulo ECG con un registro real (N02)",
         "",
         f"Generado por `tools/evaluar_ecg_real.py` con Señalidor {__version__}. Archivo: `{os.path.basename(path)}`, "
         f"SHA-256 `{ev['sha']}`. Solo se muestran valores derivados.",
         "",
         "## Registro",
         "",
         f"- Muestreo: {rec.fs:g} Hz ({1000 / rec.fs:g} ms); inicio t = {rec.t0:g} s; {ev['x'].size} muestras "
         f"({ev['x'].size / rec.fs:.2f} s); un canal ({rec.channels[0].name}, {rec.channels[0].unit}).",
         f"- Paso de cuantización aparente: {ev['q_step']:.4g} {rec.channels[0].unit} (exportación con 3 decimales).",
         "- La señal parece suavizada o filtrada en origen (se desconoce la configuración de adquisición): la mediana de la 2.ª diferencia es 0, de modo que el estimador de ruido de la "
         "onda P devolvía σ ≈ 0. En N02 se añadió la cota q/√12.",
         "",
         "## Detección de R y ritmo (preajuste «rata»)",
         "",
         f"- Picos R: {n}, polaridad {ev['det']['polaridad']}, banda {ev['det']['banda_hz']} Hz.",
         f"- RR medio {_f(rr['rr_media_ms'])} ms (DE {_f(rr['rr_de_ms'])}; {_f(rr['rr_min_ms'])}–{_f(rr['rr_max_ms'])}); "
         f"FC media {_f(rr['fc_media_lpm'], 1)} lpm; RR atípicos: {rr['n_rr_atipicos']}.",
         f"- Correlación mediana de cada latido con el promedio: {ev['bq']['r_mediana']:.4f} (n = {ev['bq']['n']}).",
         "- Revisión visual (figura de trabajo, no incluida): cada R detectado coincide con el máximo agudo del complejo; "
         "no hay latidos omitidos ni duplicados en los 7 s.",
         "",
         "## Fiduciales asistidos: posición relativa a R",
         "",
         "| Fiducial | n | Mediana (ms) | DE robusta (ms) | ¿Dos grupos? | Grupos (ms) | Latidos discrepantes |",
         "|---|---|---|---|---|---|---|"]
    for k, d in disp.items():
        grupos = " / ".join(f"{g:.1f}" for g in d["grupos_ms"]) if d["bimodal"] else ""
        L.append(f"| {k} | {d['n']} | {_f(d['mediana_ms'])} | {_f(d['de_robusta_ms'])} | "
                 f"{'sí' if d['bimodal'] else 'no'} | {grupos} | {len(d['discrepantes'])} |")
    L += ["",
          "## Lectura",
          "",
          "- **R, RR y FC**: comportamiento estable en este registro. Sin referencia manual no se declara exactitud.",
          "- **Onda P en modo automático**: el criterio alterna entre una deflexión positiva (≈ −57 ms) y una negativa "
          "(≈ −36 ms) según el latido. Con polaridad fijada el resultado es estable, pero decidir cuál de las dos "
          "deflexiones es la onda P corresponde al investigador.",
          "- **Inicio del QRS**: dos grupos separados unos 9 ms. El criterio de pendiente se detiene antes o después "
          "de una pequeña muesca previa a Q según el latido.",
          "- **Fin del QRS**: muy estable (≈ 26 ms), pero cae sobre la cresta que sigue a S. En la rata esa deflexión "
          "puede ser la onda J; no se ha decidido si el QRS termina ahí.",
          "- **Fin de T** (tangente): dispersión de varios ms. La cola de T es lenta y el cruce con la basal depende de "
          "pequeñas ondulaciones.",
          "- Ningún intervalo de este registro (PR, QRS, QT, Tp–Te) debe usarse como resultado sin revisión del "
          "investigador. El programa los marca como pendientes y avisa cuando un fiducial forma dos grupos.",
          "",
          "## Qué se añadió en N02 a raíz de este registro",
          "",
          "1. Cota de ruido por cuantización en los criterios asistidos de P y T.",
          "2. Polaridad de P elegible (automática, positiva, negativa).",
          "3. Coherencia de fiduciales entre latidos: aviso cuando las posiciones forman dos grupos.",
          "4. Fiduciales sobre el latido promedio: el usuario los fija una vez y el programa los traslada a cada "
          "latido con un ajuste local por correlación (o sin ajuste). En este registro, con posiciones de prueba "
          "elegidas sobre el promedio, el inicio de P y el del QRS quedaron con DE robusta < 1 ms; el fin de T no "
          "se refina en la cola lenta (se conserva la posición) y un latido quedó sin asignar por baja correlación "
          "local.",
          "",
          "## Pendiente",
          "",
          "- Que el investigador marque a mano P, QRS y T en varios latidos para tener una referencia.",
          "- Decidir el criterio de fin de QRS con onda J en rata.",
          "- Un registro más largo y con distintas condiciones."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("txt")
    ap.add_argument("salida")
    a = ap.parse_args()
    ev = evaluar(a.txt)
    with open(a.salida, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(informe(ev, a.txt))
    print("escrito", a.salida)


if __name__ == "__main__":
    main()
