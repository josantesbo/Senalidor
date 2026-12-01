"""Señales SINTÉTICAS con solución conocida, para pruebas.

Estas señales NO son registros experimentales ni sustituyen la validación con
registros reales en animales. Todos los archivos generados llevan 'SINTETICO'
en el nombre y en los metadatos.
"""
from __future__ import annotations

import json
import os

import numpy as np

SYNTH_TAG = "SINTETICO"


def gaussian(t, center, sigma, amp):
    return amp * np.exp(-0.5 * ((t - center) / sigma) ** 2)


def add_gaussian(y, fs, center, sigma, amp, span=10.0):
    """Suma una gaussiana evaluándola solo en ±span·σ (contribución fuera < 2e-22·A)."""
    i0 = max(int(np.floor((center - span * sigma) * fs)), 0)
    i1 = min(int(np.ceil((center + span * sigma) * fs)) + 1, y.size)
    if i1 > i0:
        tt = np.arange(i0, i1) / fs
        y[i0:i1] += gaussian(tt, center, sigma, amp)


def biphasic_train(fs=10000.0, duration=2.0, event_times=(0.2, 0.7, 1.2, 1.7), amps_pos=(1.0, 0.5, 2.0, 1.5),
                   amps_neg=(-0.8, -0.4, -1.6, -1.2), lat_pos_ms=4.0, lat_neg_ms=8.0, sigma_ms=0.6,
                   offset=0.0, noise_sd=0.0, mains_hz=0.0, mains_amp=0.0, stim_artifact=0.0, seed=0,
                   drift_per_s=0.0):
    """Potenciales bifásicos: gaussiana positiva + gaussiana negativa por evento.

    Con separación ≥ 6σ los picos coinciden con los centros (error < 1e-6 relativo),
    y el área de cada fase es A·σ·√(2π).
    """
    rng = np.random.default_rng(seed)
    t = np.arange(int(round(duration * fs))) / fs
    y = np.zeros_like(t)
    stim = np.zeros_like(t)
    sig = sigma_ms / 1000.0
    truth = []
    for te, ap, an in zip(event_times, amps_pos, amps_neg):
        tp, tn = te + lat_pos_ms / 1000.0, te + lat_neg_ms / 1000.0
        add_gaussian(y, fs, tp, sig, ap)
        add_gaussian(y, fs, tn, sig, an)
        i = int(round(te * fs))
        stim[i:i + max(int(round(0.0002 * fs)), 1)] = 5.0
        if stim_artifact:
            y[i:i + max(int(round(0.0003 * fs)), 1)] += stim_artifact
        truth.append({
            "t_evento_s": te, "t_pico_positivo_s": tp, "t_pico_negativo_s": tn,
            "pico_positivo": ap, "pico_negativo": an, "pico_a_pico": ap - an,
            "duracion_entre_picos_ms": lat_neg_ms - lat_pos_ms,
            "area_positiva_mV_ms": ap * sigma_ms * np.sqrt(2 * np.pi),
            "area_negativa_mV_ms": an * sigma_ms * np.sqrt(2 * np.pi),
        })
    y = y + offset + drift_per_s * t
    if mains_hz and mains_amp:
        y = y + mains_amp * np.sin(2 * np.pi * mains_hz * t)
    if noise_sd:
        y = y + rng.normal(0, noise_sd, t.size)
    return t, y, stim, truth


def synthetic_ecg(fs=1000.0, duration=10.0, hr_bpm=360.0, rr_jitter_ms=0.0, species="rata", noise_sd=0.0,
                  mains_hz=0.0, mains_amp=0.0, wander_amp=0.0, wander_hz=0.3, seed=1, r_amp=1.0, invert=False):
    """ECG artificial como suma de gaussianas P, Q, R, S, T en tiempos conocidos.

    Devuelve los tiempos exactos de R y los centros de cada onda. Los "límites"
    de onda (inicio/fin) de un modelo gaussiano no están definidos de forma única,
    por lo que solo R y los intervalos entre centros son soluciones exactas.
    """
    rng = np.random.default_rng(seed)
    rr = 60.0 / hr_bpm
    if species == "humano":
        w = dict(P=(-0.16, 0.02, 0.12), Q=(-0.025, 0.008, -0.15), R=(0.0, 0.010, 1.0),
                 S=(0.025, 0.008, -0.25), T=(0.25, 0.04, 0.3))
    else:  # roedor: complejos más estrechos y QT corto
        w = dict(P=(-0.035, 0.004, 0.10), Q=(-0.006, 0.0018, -0.12), R=(0.0, 0.0025, 1.0),
                 S=(0.006, 0.0018, -0.30), T=(0.035, 0.007, 0.25))
    t = np.arange(int(round(duration * fs))) / fs
    y = np.zeros_like(t)
    r_times = []
    tr = 0.15 + rr / 2
    while tr < duration - 0.15:
        r_times.append(tr)
        tr += rr + (rng.normal(0, rr_jitter_ms / 1000.0) if rr_jitter_ms else 0.0)
    for tr in r_times:
        for name, (dt, sg, a) in w.items():
            add_gaussian(y, fs, tr + dt, sg, a * r_amp)
    if invert:
        y = -y
    if wander_amp:
        y += wander_amp * np.sin(2 * np.pi * wander_hz * t)
    if mains_hz and mains_amp:
        y += mains_amp * np.sin(2 * np.pi * mains_hz * t)
    if noise_sd:
        y += rng.normal(0, noise_sd, t.size)
    truth = {"r_times_s": r_times, "rr_nominal_ms": rr * 1000, "hr_nominal_bpm": hr_bpm,
             "centros_ondas_relativos_s": {k: v[0] for k, v in w.items()}, "especie_modelo": species}
    return t, y, truth


def write_labchart_txt(path, t, channels: dict, units: dict, fs: float, comment: str = "", decimals: int = 7,
                       comments=()):
    """Escribe un TXT con la estructura de la exportación de texto de LabChart
    (Interval=, ChannelTitle=, Range=, UnitName=) + columna de tiempo.

    comments: [(tiempo en s, texto)]; como en LabChart, «#* texto» al final de la fila de esa muestra."""
    names = list(channels)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"Interval=\t{1.0 / fs:.10g} s\n")
        f.write(f"{SYNTH_TAG}=\t{comment or 'señal sintética generada por efanalyzer'}\n")
        f.write("ChannelTitle=\t" + "\t".join(names) + "\n")
        f.write("Range=\t" + "\t".join(f"10.000 {units[n]}" for n in names) + "\n")
        f.write("UnitName=\t" + "\t".join(units[n] for n in names) + "\n")
        cols = [t] + [channels[n] for n in names]
        mat = np.column_stack(cols)
        fmt = ["%.7f"] + [f"%.{decimals}g"] * len(names)
        if not comments:
            np.savetxt(f, mat, delimiter="\t", fmt=fmt)
            return
        at = {}
        for tc, txt in comments:
            i = int(np.argmin(np.abs(np.asarray(t) - tc)))
            at[i] = at.get(i, "") + f"\t#* {txt}"
        line = "\t".join(fmt)
        for i, row in enumerate(mat):
            f.write(line % tuple(row) + at.get(i, "") + "\n")


def write_csv(path, t, channels: dict, units: dict, decimal_comma=False, sep=","):
    names = list(channels)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(sep.join(["Tiempo (s)"] + [f"{n} ({units[n]})" for n in names]) + "\n")
        mat = np.column_stack([t] + [channels[n] for n in names])
        for row in mat:
            s = sep.join(f"{v:.8g}" for v in row)
            if decimal_comma:
                s = s.replace(".", ",")
            f.write(s + "\n")


def curve_and_drug_example(outdir: str) -> tuple[str, dict]:
    """Curva entrada-salida (6 intensidades, Boltzmann I50 = 2,2 V, k = 0,35 V) y comentario «fármaco» a los 20 s que
    reduce la respuesta al 50 % y la FC de 360 a 300 lpm. Estímulo, respuesta y ECG a 2 kHz, 40 s."""
    fs, dur = 2000.0, 40.0
    n = int(fs * dur)
    t = np.arange(n) / fs
    rng = np.random.default_rng(21)
    stim = np.zeros(n)
    resp = rng.normal(0, 0.005, n)
    levels = (0.5, 1.0, 2.0, 2.5, 3.0, 5.0)
    events = []
    for k, te in enumerate(np.arange(0.5, dur - 0.5, 0.5)):
        lv = levels[k % len(levels)]
        i = int(round(te * fs))
        stim[i:i + 2] = lv
        amp = 1.0 / (1.0 + np.exp((2.2 - lv) / 0.35)) * (0.5 if te >= 20.0 else 1.0)
        add_gaussian(resp, fs, te + 0.004, 0.001, amp)
        add_gaussian(resp, fs, te + 0.010, 0.001, -0.8 * amp)
        events.append({"t_evento_s": float(te), "intensidad_V": lv, "pico_a_pico_aprox_mV": 1.8 * amp})
    _, e1, tr1 = synthetic_ecg(fs=fs, duration=20.0, hr_bpm=360.0, noise_sd=0.005, seed=4)
    _, e2, tr2 = synthetic_ecg(fs=fs, duration=20.0, hr_bpm=300.0, noise_sd=0.005, seed=5)
    ecg = np.concatenate([e1, e2])[:n]
    p = os.path.join(outdir, "SINTETICO_curva_y_farmaco.txt")
    write_labchart_txt(p, t, {"Estimulo": stim, "Respuesta": resp, "ECG": ecg},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs,
                       "curva entrada-salida y comentario «fármaco» que reduce la respuesta al 50 %", decimals=5,
                       comments=[(20.0, "fármaco")])
    truth = {"curva": {"modelo": "Boltzmann", "I50_V": 2.2, "k_V": 0.35, "intensidades_V": list(levels)},
             "periodos": {"comentario": "fármaco", "t_s": 20.0, "respuesta_relativa": 0.5,
                          "fc_lpm_antes": 360.0, "fc_lpm_despues": 300.0},
             "eventos_detalle": events}
    return p, truth


def paired_pulse_example(outdir: str) -> tuple[str, dict]:
    """Pares de pulsos a 30 ms cada 1 s con facilitación P2/P1 = 1,5. Estímulo y respuesta a 5 kHz, 12 s."""
    fs, dur = 5000.0, 12.0
    n = int(fs * dur)
    t = np.arange(n) / fs
    rng = np.random.default_rng(31)
    stim = np.zeros(n)
    resp = rng.normal(0, 0.005, n)
    for k in range(11):
        for dt, a in ((0.0, 1.0), (0.030, 1.5)):
            te = 0.5 + k + dt
            i = int(round(te * fs))
            stim[i:i + 2] = 5.0
            add_gaussian(resp, fs, te + 0.004, 0.001, a)
            add_gaussian(resp, fs, te + 0.010, 0.001, -0.8 * a)
    p = os.path.join(outdir, "SINTETICO_pares_facilitacion.txt")
    write_labchart_txt(p, t, {"Estimulo": stim, "Respuesta": resp}, {"Estimulo": "V", "Respuesta": "mV"}, fs,
                       "pares de pulsos a 30 ms con facilitación P2/P1 = 1,5", decimals=5)
    return p, {"pares": {"intervalo_ms": 30.0, "n_pares": 11, "P2_P1": 1.5}}


def generate_dataset(outdir: str, include_long: bool = False) -> list[str]:
    """Genera el conjunto de ejemplos sintéticos y sus soluciones (JSON)."""
    os.makedirs(outdir, exist_ok=True)
    made = []
    truth_all = {"AVISO": "Datos SINTÉTICOS. No son registros experimentales ni validación en animales."}

    def save(name, t, ch, un, fs, truth, comment):
        p = os.path.join(outdir, name)
        write_labchart_txt(p, t, ch, un, fs, comment)
        truth_all[name] = truth
        made.append(p)

    fs = 10000.0
    t, y, stim, tr = biphasic_train(fs=fs)
    save("SINTETICO_bifasicos_limpios_10kHz.txt", t, {"Estimulo": stim, "Respuesta": y, "Respuesta_b": 0.5 * y},
         {"Estimulo": "V", "Respuesta": "mV", "Respuesta_b": "mV"}, fs, tr, "bifásicos sin ruido, amplitudes variables")
    t, y, stim, tr = biphasic_train(fs=fs, offset=2.5, drift_per_s=0.2, seed=2)
    save("SINTETICO_bifasicos_basal_desplazada.txt", t, {"Estimulo": stim, "Respuesta": y},
         {"Estimulo": "V", "Respuesta": "mV"}, fs, tr, "basal desplazada 2.5 mV con deriva 0.2 mV/s")
    t, y, stim, tr = biphasic_train(fs=fs, noise_sd=0.05, mains_hz=60, mains_amp=0.2, stim_artifact=3.0, seed=3)
    save("SINTETICO_bifasicos_ruido_60Hz_artefacto.txt", t, {"Estimulo": stim, "Respuesta": y},
         {"Estimulo": "V", "Respuesta": "mV"}, fs, tr, "ruido gaussiano 0.05 mV, 60 Hz 0.2 mV, artefacto de estímulo")
    for fsv in (1000.0, 4000.0, 20000.0):
        t, y, stim, tr = biphasic_train(fs=fsv, sigma_ms=1.0, lat_pos_ms=5, lat_neg_ms=12)
        save(f"SINTETICO_bifasicos_fs{int(fsv)}Hz.txt", t, {"Estimulo": stim, "Respuesta": y},
             {"Estimulo": "V", "Respuesta": "mV"}, fsv, tr, f"variación de fs = {fsv:g} Hz")
    t, e, tr = synthetic_ecg(fs=2000.0, duration=20.0, hr_bpm=360.0, noise_sd=0.01)
    save("SINTETICO_ECG_rata_360lpm.txt", t, {"ECG": e}, {"ECG": "mV"}, 2000.0, tr, "ECG artificial tipo roedor, RR 166.7 ms")
    t, e, tr = synthetic_ecg(fs=1000.0, duration=30.0, hr_bpm=72.0, species="humano", noise_sd=0.02,
                             wander_amp=0.3, mains_hz=50, mains_amp=0.05)
    save("SINTETICO_ECG_humano_72lpm_ruido.txt", t, {"ECG": e}, {"ECG": "mV"}, 1000.0, tr,
         "ECG artificial tipo humano con deriva y 50 Hz")
    # tres canales mixtos (EF + derivada + ECG), útil para probar visualización
    fs = 4000.0
    t, y, stim, tr = biphasic_train(fs=fs, duration=5.0, event_times=(0.5, 1.5, 2.5, 3.5, 4.5),
                                    amps_pos=(1, 1, 1, 1, 1), amps_neg=(-1, -1, -1, -1, -1), noise_sd=0.02)
    _, e, tre = synthetic_ecg(fs=fs, duration=5.0, hr_bpm=300.0, noise_sd=0.01)
    save("SINTETICO_tres_canales.txt", t, {"Estimulo": stim, "Respuesta": y, "ECG": e},
         {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs, {"eventos": tr, "ecg": tre}, "tres canales")
    for fn in (curve_and_drug_example, paired_pulse_example):
        p, tr = fn(outdir)
        truth_all[os.path.basename(p)] = tr
        made.append(p)
    # CSV genérico con coma decimal y punto y coma
    t, y, stim, tr = biphasic_train(fs=5000.0, duration=1.0, event_times=(0.25, 0.75), amps_pos=(1, 2),
                                    amps_neg=(-1, -2))
    p = os.path.join(outdir, "SINTETICO_tabla_coma_decimal.csv")
    write_csv(p, t, {"Respuesta": y}, {"Respuesta": "mV"}, decimal_comma=True, sep=";")
    truth_all[os.path.basename(p)] = tr
    made.append(p)
    # S100 (sección 76): ECG de ratón y presión arterial de humano, rata y ratón, con solución conocida
    t, e, tr = synthetic_ecg(fs=4000.0, duration=10.0, hr_bpm=600.0, species="raton", noise_sd=0.01, seed=4)
    save("SINTETICO_ECG_raton_600lpm.txt", t, {"ECG": e}, {"ECG": "mV"}, 4000.0, tr,
         "ECG artificial tipo ratón, RR 100 ms")
    from .bp_signals import generate as bp_generate
    for sp, seed in (("humano", 11), ("rata", 12), ("raton", 13)):
        g = bp_generate("limpio", sp, seed=seed)
        pul = g["verdad"]["pulsos"]
        truth = {"especie": sp, "unidad": "mmHg", "condicion": "limpio", "semilla": seed, "n_pulsos": len(pul),
                 "PAS_media_mmHg": float(np.mean([r["PAS"] for r in pul])),
                 "PAD_media_mmHg": float(np.mean([r["PAD"] for r in pul])),
                 "PAM_media_mmHg": float(np.mean([r["PAM"] for r in pul])),
                 "FC_pulso_media_lpm": float(np.mean([60000.0 / r["IBI_ms"] for r in pul])),
                 "pulsos": pul}
        save(f"SINTETICO_presion_{sp}.txt", g["t"], {"Presion": g["p"]}, {"Presion": "mmHg"}, g["fs"], truth,
             f"presión arterial artificial tipo {sp} (mmHg)")
    if include_long:
        fs = 1000.0
        dur = 1800.0  # 30 min, 3 canales
        rng = np.random.default_rng(9)
        n = int(dur * fs)
        t = np.arange(n) / fs
        _, e, tre = synthetic_ecg(fs=fs, duration=dur, hr_bpm=350.0, noise_sd=0.01)
        ch = {"Canal1": rng.normal(0, 0.05, n) + np.sin(2 * np.pi * 1.0 * t), "Canal2": e,
              "Canal3": np.cumsum(rng.normal(0, 0.001, n))}
        os.makedirs(os.path.join(outdir, "largos"), exist_ok=True)
        save(os.path.join("largos", "SINTETICO_registro_largo_30min_1kHz.txt"), t, ch, {"Canal1": "mV", "Canal2": "mV", "Canal3": "mV"}, fs,
             {"n_muestras": n, "n_R": len(tre["r_times_s"])}, "registro largo de 30 min para rendimiento")
    with open(os.path.join(outdir, "SINTETICO_soluciones.json"), "w", encoding="utf-8") as f:
        json.dump(truth_all, f, indent=1, ensure_ascii=False, default=float)
    return made
