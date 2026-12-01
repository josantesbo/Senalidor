"""M03 (fase 2, método híbrido): lectura estricta de investigación de los intervalos ECG humanos.

Para cada latido y fiducial, el análisis automático compara la posición colocada (trasladada desde el promedio) con
la medida individual del propio latido (`ecg_individual.assisted_beats`) y la clasifica como «coincide» (diferencia
≤ 2·σ_CSE), «discrepa» o «sin_medida». La lectura estricta de un intervalo solo usa los latidos en los que **sus dos
fiduciales coinciden**; los demás no cuentan (ni como cero ni como valor).

No cambia ningún marcador ni ningún valor de la lectura normal: es un resumen adicional, etiquetado como lectura de
investigación. Evidencia (ver M03_BENCHMARK_ECG.md): en LUDB y QTDB desarrollo, el p90 del error del QT baja de 66 a
38 ms y de 88 a 48 ms con una cobertura del 62–64 % (frente al 83–84 %); en LUDB prueba (M01, EXP03) los fiduciales
«coincide» tienen errores mucho menores que los «discrepa». No es una validación clínica.
"""
from __future__ import annotations

import numpy as np

STRICT_INTERVALS = {"QRS": ("QRS_inicio", "QRS_fin"), "PR_PQ": ("P_inicio", "QRS_inicio"),
                    "QT": ("QRS_inicio", "T_fin"), "Tp_Te": ("T_pico", "T_fin")}
COINCIDE, DISCREPA, SIN_MEDIDA = "coincide", "discrepa", "sin_medida"
NOTE = ("Lectura estricta de investigación: solo latidos cuyos dos fiduciales coinciden entre la medida del propio "
        "latido y la posición trasladada desde el promedio (≤ 2·σ_CSE). Menos cobertura y menos error que la lectura "
        "normal en las bases de desarrollo (LUDB, QTDB); no es una validación clínica. Solo ECG humano.")


def _key(t) -> float | None:
    return None if t is None else round(float(t), 6)


def strict_summary(rows: list[dict], status_by_r_time: dict) -> dict:
    """rows: filas del resultado ECG (con «t_R» y los intervalos); status_by_r_time: {t_R (s): {fiducial: estado}}.

    Devuelve {intervalo: {n_estricto, n_lectura_normal, cobertura_pct, media, de, mediana, unidad}} y la nota."""
    st = {_key(t): v for t, v in status_by_r_time.items()}
    out = {"nota": NOTE, "intervalos": {}}
    for iv, (a, b) in STRICT_INTERVALS.items():
        normal, strict = [], []
        unit = "ms"
        for r in rows:
            cell = r.get(iv)
            if r.get("excluido") is not None or not isinstance(cell, dict) or cell.get("valor") is None:
                continue
            unit = cell.get("unidad", unit) or unit
            normal.append(float(cell["valor"]))
            s = st.get(_key((r.get("t_R") or {}).get("valor")), {})
            if s.get(a) == COINCIDE and s.get(b) == COINCIDE:
                strict.append(float(cell["valor"]))
        d = {"n_estricto": len(strict), "n_lectura_normal": len(normal), "unidad": unit,
             "cobertura_pct": 100.0 * len(strict) / len(normal) if normal else None,
             "media": None, "de": None, "mediana": None}
        if strict:
            v = np.asarray(strict)
            de = float(v.std(ddof=1)) if v.size > 1 else None
            if de is not None and de < 1e-9 * max(abs(float(v.mean())), 1e-300):
                de = 0.0
            d.update(media=float(v.mean()), de=de, mediana=float(np.median(v)))
        out["intervalos"][iv] = d
    return out


def strict_html(summary: dict | None, esc) -> str:
    """Tabla HTML de la lectura estricta (esc = función de escape). Vacío si no hay lectura."""
    if not summary or not summary.get("intervalos"):
        return ""

    def f(v):
        return "—" if v is None else f"{v:.4g}"
    rows = []
    for iv, d in summary["intervalos"].items():
        cov = "—" if d["cobertura_pct"] is None else f"{d['cobertura_pct']:.0f} %"
        rows.append(f"<tr><td style='text-align:left'>{esc(iv.replace('_', '/', 1) if iv == 'PR_PQ' else iv)}</td>"
                    f"<td>{esc(d['unidad'])}</td><td>{f(d['media'])}</td><td>{f(d['de'])}</td><td>{f(d['mediana'])}</td>"
                    f"<td>{d['n_estricto']}</td><td>{d['n_lectura_normal']}</td><td>{cov}</td></tr>")
    return ("<p><b>Lectura estricta (investigación)</b></p><table><tr><th style='text-align:left'>Intervalo</th>"
            "<th>Unidad</th><th>Media</th><th>DE</th><th>Mediana</th><th>n estricto</th><th>n lectura normal</th>"
            "<th>Cobertura</th></tr>" + "".join(rows) + f"</table><p><small>{esc(summary['nota'])}</small></p>")
