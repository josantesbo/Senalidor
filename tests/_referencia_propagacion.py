"""Implementación anterior (bucle por desplazamiento con np.corrcoef) de propagate_fiducials, conservada solo
como referencia para comprobar que la versión vectorizada da los mismos resultados."""
import numpy as np


def propagate_fiducials_ref(x, fs: float, t0: float, r_indices, template_t_ms, template, offsets_ms: dict,
                        search_ms: float = 5.0, window_ms: float = 12.0, min_r: float = 0.8,
                        min_gain: float = 0.002, template_sd=None, flat_k: float = 4.0) -> list[dict]:
    """Traslada a cada latido los fiduciales que el usuario fijó sobre el latido promedio.

    template_t_ms/template: plantilla alineada en R (p. ej. la media de `beat_quality`).
    offsets_ms: {tipo de marcador: posición relativa a R en la plantilla (ms)}.
    Para cada latido y fiducial se toma el tramo de la plantilla de ±window_ms alrededor del fiducial y
    se busca, con un desplazamiento de hasta ±search_ms, la posición del latido con mayor correlación
    (sin interpolar: resolución de una muestra). Con search_ms = 0 se copia la posición tal cual.
    Si la correlación máxima es menor que min_r, o el tramo sale del registro, el fiducial de ese
    latido queda sin asignar (con su motivo): no se coloca un punto que la forma local no respalda.
    Si el máximo cae en el borde de la búsqueda o mejora r en menos de min_gain respecto a no
    desplazar, se conserva la posición de la plantilla y la nota lo indica (en tramos casi lineales la
    correlación no localiza nada).
    template_sd (DE entre latidos en cada punto de la plantilla, opcional): si el tramo de la plantilla tiene un
    rango menor que flat_k veces esa DE, no hay forma que comparar; se copia la posición y la nota lo dice.
    """
    x = np.asarray(x, dtype=np.float64)
    tt = np.asarray(template_t_ms, dtype=np.float64)
    tpl = np.asarray(template, dtype=np.float64)
    tsd = None if template_sd is None else np.asarray(template_sd, dtype=np.float64)
    if tsd is not None and tsd.size != tpl.size:
        raise ValueError("La DE de la plantilla debe tener el tamaño de la plantilla.")
    if tt.size != tpl.size or tt.size < 3:
        raise ValueError("Plantilla vacía o con ejes de distinto tamaño.")
    dt_ms = 1000.0 / fs
    i_r_tpl = int(np.argmin(np.abs(tt)))
    hw = max(int(round(window_ms / dt_ms)), 2)
    sw = max(int(round(search_ms / dt_ms)), 0)
    out = []
    for r in np.asarray(r_indices, dtype=np.int64):
        beat = {"R_idx": int(r)}
        for kind, off in offsets_ms.items():
            j = i_r_tpl + int(round(off / dt_ms))  # índice del fiducial en la plantilla
            if j - hw < 0 or j + hw >= tpl.size:
                beat[kind] = {"t": None, "r": None, "desplazamiento_ms": None,
                              "nota": "el fiducial está demasiado cerca del borde de la plantilla"}
                continue
            seg_t = tpl[j - hw:j + hw + 1]
            c = int(r) + (j - i_r_tpl)  # posición equivalente en el latido
            best = (None, -np.inf)
            rho0 = -np.inf
            for lag in range(-sw, sw + 1):
                a, b = c + lag - hw, c + lag + hw + 1
                if a < 0 or b > x.size:
                    continue
                seg = x[a:b]
                if not np.isfinite(seg).all():
                    continue
                if np.std(seg) == 0 or np.std(seg_t) == 0:
                    rho = 1.0 if np.allclose(seg - seg.mean(), seg_t - seg_t.mean()) else 0.0
                else:
                    rho = float(np.corrcoef(seg, seg_t)[0, 1])
                if lag == 0:
                    rho0 = rho
                if rho > best[1] + 1e-12 or (abs(rho - best[1]) <= 1e-12 and best[0] is not None
                                             and abs(lag) < abs(best[0])):
                    best = (lag, rho)
            note_extra = ""
            if best[0] is not None and best[0] != 0 and (sw == 0 or abs(best[0]) == sw or best[1] - rho0 < min_gain):
                # en tramos casi lineales (p. ej. la cola de T) la correlación apenas cambia con el
                # desplazamiento: un máximo en el borde de la búsqueda o una mejora mínima no son evidencia
                note_extra = ("; sin refinamiento: la correlación no tiene un máximo interior claro"
                              if abs(best[0]) == sw else
                              f"; sin refinamiento: mejora de r < {min_gain:g}")
                best = (0, rho0)
            flat = template_sd is not None and \
                float(np.ptp(seg_t)) < flat_k * float(np.nanmean(tsd[j - hw:j + hw + 1]))
            if best[0] is None:
                beat[kind] = {"t": None, "r": None, "desplazamiento_ms": None,
                              "nota": "el tramo de comparación sale del registro"}
            elif flat:
                # el tramo de la plantilla no varía más que los latidos entre sí: la correlación mide ruido y no
                # puede confirmar ni rechazar la forma; se copia la posición de la plantilla
                beat[kind] = {"t": t0 + c / fs, "r": rho0 if np.isfinite(rho0) else None, "desplazamiento_ms": 0.0,
                              "nota": f"plantilla; tramo sin forma distinguible (rango < {flat_k:g}·DE entre latidos): "
                                      "se copia la posición, sin refinamiento ni comprobación de forma"}
            elif best[1] < min_r:
                beat[kind] = {"t": None, "r": best[1], "desplazamiento_ms": best[0] * dt_ms,
                              "nota": f"forma local distinta de la plantilla (r = {best[1]:.2f} < {min_r:g})"}
            else:
                beat[kind] = {"t": t0 + (c + best[0]) / fs, "r": best[1], "desplazamiento_ms": best[0] * dt_ms,
                              "nota": f"plantilla; desplazamiento {best[0] * dt_ms:+.2f} ms, r = {best[1]:.3f}"
                                      + note_extra}
        out.append(beat)
    return out
