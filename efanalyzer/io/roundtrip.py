"""Comparación de ida y vuelta: un TXT exportado por Señalidor frente al mismo registro abierto en LabChart y
vuelto a exportar como texto (o frente a cualquier otra exportación del mismo registro).

Compara, canal por canal y por nombre: número de muestras, frecuencia, tiempo inicial, unidad, valores (error
máximo absoluto y relativo al rango del canal, contra la resolución decimal de la exportación) y comentarios.
No decide si LabChart «acepta» el archivo: eso solo lo dice abrirlo en LabChart. Esta comparación dice si lo que
LabChart leyó coincide con lo que se exportó.
"""
from __future__ import annotations

import numpy as np


def _decimals_step(x: np.ndarray) -> float:
    """Paso de cuantización aproximado de una columna exportada como texto (0 si no se puede estimar)."""
    v = np.unique(np.round(x[np.isfinite(x)][:20000], 12))
    if v.size < 3:
        return 0.0
    d = np.diff(v)
    d = d[d > 0]
    return float(np.min(d)) if d.size else 0.0


def compare_recordings(a, b, rel_tol: float = 1e-6) -> dict:
    """a: registro exportado; b: registro reimportado. Devuelve un informe con 'coinciden' y el detalle."""
    rep = {"canales": [], "problemas": [], "avisos": []}
    if abs(a.fs - b.fs) > 1e-9 * a.fs:
        rep["problemas"].append(f"frecuencia distinta: {a.fs:g} Hz frente a {b.fs:g} Hz")
    if abs(a.t0 - b.t0) > 0.5 / a.fs:
        rep["problemas"].append(f"tiempo inicial distinto: {a.t0:g} s frente a {b.t0:g} s")
    if a.n_samples != b.n_samples:
        rep["problemas"].append(f"número de muestras distinto: {a.n_samples} frente a {b.n_samples}")
    bnames = {c.name: c for c in b.channels}
    for ca in a.channels:
        cb = bnames.get(ca.name)
        if cb is None:
            rep["problemas"].append(f"falta el canal «{ca.name}» en la reimportación")
            continue
        info = {"canal": ca.name, "unidad_exportada": ca.unit, "unidad_reimportada": cb.unit}
        if (ca.unit or "") != (cb.unit or ""):
            rep["problemas"].append(f"«{ca.name}»: unidad {ca.unit!r} frente a {cb.unit!r}")
        n = min(ca.data.size, cb.data.size)
        x, y = np.asarray(ca.data[:n], float), np.asarray(cb.data[:n], float)
        nan_a, nan_b = ~np.isfinite(x), ~np.isfinite(y)
        info["nan_distintos"] = int((nan_a != nan_b).sum())
        ok = ~(nan_a | nan_b)
        d = np.abs(x[ok] - y[ok]) if ok.any() else np.array([0.0])
        rng = float(np.nanmax(x) - np.nanmin(x)) if np.isfinite(x).any() else 0.0
        step = max(_decimals_step(x), _decimals_step(y))
        info.update(error_max=float(d.max()), error_rel_rango=float(d.max() / rng) if rng > 0 else 0.0,
                    paso_de_exportacion=step, polaridad_invertida=bool(ok.sum() > 10 and
                                                                       np.corrcoef(x[ok], y[ok])[0, 1] < -0.99))
        tol = max(step, rel_tol * rng)
        info["coincide"] = bool(info["nan_distintos"] == 0 and info["error_max"] <= tol * 1.000001)
        if info["polaridad_invertida"]:
            rep["problemas"].append(f"«{ca.name}»: polaridad invertida")
        elif not info["coincide"]:
            rep["problemas"].append(f"«{ca.name}»: error máximo {info['error_max']:.3g} {ca.unit} "
                                    f"(tolerancia {tol:.3g}: paso de exportación o {rel_tol:g} del rango)")
        rep["canales"].append(info)
    extra = [c.name for c in b.channels if c.name not in {c.name for c in a.channels}]
    if extra:
        rep["avisos"].append("canales adicionales en la reimportación: " + ", ".join(extra))
    ca_, cb_ = a.source.metadata.get("comentarios", []), b.source.metadata.get("comentarios", [])
    rep["comentarios"] = {"exportados": len(ca_), "reimportados": len(cb_)}
    if len(ca_) != len(cb_):
        rep["avisos"].append(f"comentarios: {len(ca_)} exportados, {len(cb_)} reimportados")
    else:
        for (t1, s1), (t2, s2) in zip(ca_, cb_):
            if abs(float(t1) - float(t2)) > 1.0 / a.fs or str(s1).strip() != str(s2).strip():
                rep["avisos"].append(f"comentario distinto: «{s1}» a {t1} s frente a «{s2}» a {t2} s")
                break
    rep["coinciden"] = not rep["problemas"]
    return rep


def report_markdown(rep: dict, path_a: str, path_b: str) -> str:
    lines = ["# Comparación de ida y vuelta", "", f"- Exportado por Señalidor: `{path_a}`",
             f"- Reimportado (exportado de nuevo por LabChart u otro programa): `{path_b}`", "",
             f"**Resultado: {'coinciden' if rep['coinciden'] else 'NO coinciden'}**", ""]
    if rep["problemas"]:
        lines += ["Problemas:", ""] + [f"- {p}" for p in rep["problemas"]] + [""]
    if rep["avisos"]:
        lines += ["Avisos:", ""] + [f"- {p}" for p in rep["avisos"]] + [""]
    lines += ["| Canal | Unidad exportada | Unidad reimportada | Error máximo | Error / rango | Paso de exportación | "
              "Coincide |", "|---|---|---|---|---|---|---|"]
    for c in rep["canales"]:
        lines.append(f"| {c['canal']} | {c['unidad_exportada']} | {c['unidad_reimportada']} | {c['error_max']:.3g} | "
                     f"{c['error_rel_rango']:.2e} | {c['paso_de_exportacion']:.3g} | {'sí' if c['coincide'] else 'no'} |")
    return "\n".join(lines) + "\n"
