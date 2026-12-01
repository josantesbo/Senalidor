"""Sensibilidad y valor predictivo positivo de la detección de R en la QT Database (N05).

Uso: python -I tools/deteccion_r_qtdb.py CARPETA_QTDB salida.json

El anotador marcó unos 30 latidos por registro. Donde esos latidos son consecutivos (ningún intervalo entre
QRS anotados supera 1,6 veces la mediana), todo R detectado dentro del tramo anotado que no empareja (≤ 100 ms)
con un QRS anotado es un falso positivo: así se estima el VPP en esos tramos. Fuera de ellos solo se puede medir
la sensibilidad. Perfil humano, parámetros base, cada derivación por separado. Sin ajustes.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from efanalyzer.analysis import ecg as G  # noqa: E402
import wfdb_lectura as W  # noqa: E402


def main(argv):
    folder, out = argv[0], argv[1]
    recs = [r.strip() for r in open(os.path.join(folder, "RECORDS")) if r.strip()]
    recs = [r for r in recs if os.path.exists(os.path.join(folder, r + ".q1c"))]
    cfg = G.ECGConfig.from_preset("humano")
    rows = []
    for r in recs:
        path = os.path.join(folder, r)
        h, x = W.read_signals(path)
        fs = h["fs"]
        q = np.array(sorted(w["pico"] / fs for w in W.waves(W.read_annotations(path + ".q1c")) if w["tipo"] == "QRS"))
        if q.size < 3:
            continue
        d = np.diff(q)
        consecutive = bool(np.max(d) <= 1.6 * np.median(d))
        for j in range(x.shape[1]):
            rt = G.detect_r_peaks(x[:, j], fs, 0.0, cfg)["times"]
            tp = int(sum(np.min(np.abs(rt - t)) <= 0.100 for t in q)) if rt.size else 0
            row = {"registro": r, "derivacion": j + 1, "anotados": int(q.size), "detectados_emparejados": tp,
                   "consecutivos": consecutive}
            if consecutive:
                inside = rt[(rt >= q[0] - 0.1) & (rt <= q[-1] + 0.1)]
                fp = int(sum(np.min(np.abs(q - t)) > 0.100 for t in inside))
                row.update(detectados_en_tramo=int(inside.size), falsos_positivos=fp)
            rows.append(row)
    summ = {}
    for j in (1, 2):
        rr = [x for x in rows if x["derivacion"] == j]
        cc = [x for x in rr if x["consecutivos"]]
        tp_c = sum(x["detectados_emparejados"] for x in cc)
        fp_c = sum(x["falsos_positivos"] for x in cc)
        summ[f"derivacion_{j}"] = {
            "registros": len(rr), "sensibilidad_pct": 100.0 * sum(x["detectados_emparejados"] for x in rr) / sum(x["anotados"] for x in rr),
            "registros_consecutivos": len(cc), "latidos_en_tramos": sum(x["anotados"] for x in cc),
            "sensibilidad_tramos_pct": 100.0 * tp_c / max(sum(x["anotados"] for x in cc), 1),
            "falsos_positivos": fp_c, "vpp_tramos_pct": 100.0 * tp_c / max(tp_c + fp_c, 1),
            "registros_con_fp": sorted({x["registro"] for x in cc if x["falsos_positivos"]})}
    json.dump({"resumen": summ, "filas": rows}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summ, ensure_ascii=True, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
