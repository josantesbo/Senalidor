"""Trazabilidad automático → revisado (L01). Solo compara resultados ya calculados; no mide nada.

- `snapshot(res)`: copia congelada de un resultado ECG automático (filas, resumen, configuración, especie,
  disponibilidad y compilación). Se guarda en `results["ecg_automatico_original"][clave]` como lista: cada
  análisis automático añade una entrada y ninguna se sobrescribe.
- `compare(auto, current, corrections)`: medias y n del automático frente al resultado actual, por variable.
  Un resultado actual cuenta como «revisado» solo si después del automático hubo correcciones de marcadores.
"""
from __future__ import annotations

import copy

VARIABLES = ("RR", "QRS", "PR_PQ", "QT", "Tp_Te", "TQ")
CORRECTION_ACTIONS = ("mover_marcador", "añadir_marcador", "eliminar_marcadores", "confirmar_marcador",
                      "excluir_fila", "incluir_fila", "estado_revision")
# variables que dependen de cada tipo de marcador (misma definición que ecg.INTERVALS, más RR)
AFFECTS = {"R": ("RR",), "P_inicio": ("PR_PQ",), "P_fin": ("segmento_PR_PQ",), "QRS_inicio": ("QRS", "PR_PQ", "QT", "TQ"),
           "QRS_fin": ("QRS",), "T_pico": ("Tp_Te",), "T_fin": ("QT", "Tp_Te", "TQ")}


ECG_KINDS = ("R", "P_inicio", "P_fin", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")


def marker_signature(markers, rec_id, ch_id) -> str:
    """Huella de los marcadores que entran en el cálculo ECG de un canal (id, tipo, tiempo, origen, propietario).
    P0-03; función pura desde M01 para que el informe pueda comprobarla sin la interfaz."""
    import hashlib
    items = sorted((m.id, m.kind, round(m.time, 9), m.origin, m.group) for m in markers
                   if m.recording_id == rec_id and m.channel_id == ch_id and m.kind in ECG_KINDS)
    return hashlib.sha1(repr(items).encode("utf-8")).hexdigest()


def results_stale(project, res: dict | None):
    """True si los marcadores cambiaron después del cálculo de `res`; False si coinciden; None si no se puede saber
    (resultado sin huella, anterior a P0-03)."""
    if not res or "firma_marcadores" not in res or "canal_id" not in res:
        return None
    return marker_signature(project.markers, res.get("recording_id"), res["canal_id"]) != res["firma_marcadores"]


def snapshot(res: dict, build: dict | None = None) -> dict:
    keep = ("recording_id", "registro", "senal", "senal_clave", "canal_id", "config", "fecha", "filas", "resumen",
            "especie", "disponibilidad", "procedencia", "firma_marcadores")
    out = {k: copy.deepcopy(res.get(k)) for k in keep if k in res}
    out["compilacion"] = build or {}
    return out


def _mean_n(res: dict, var: str):
    s = (res or {}).get("resumen") or {}
    if var == "RR":
        return s.get("rr_media_ms"), s.get("n_rr", max((s.get("n_latidos") or 1) - 1, 0))
    return s.get(f"{var}_media_ms"), s.get(f"{var}_n")


def compare(auto: dict | None, current: dict | None, corrections: list[dict]) -> dict:
    """{"revisado": bool, "correcciones": n, "variables": [{variable, auto_media, auto_n, rev_media, rev_n}]}"""
    rows = []
    for v in VARIABLES:
        am, an = _mean_n(auto, v)
        rm, rn = _mean_n(current, v)
        rows.append({"variable": v, "automatico_media_ms": am, "automatico_n": an,
                     "revisado_media_ms": rm, "revisado_n": rn})
    return {"revisado": bool(corrections), "correcciones": len(corrections), "variables": rows}


def corrections_after(log, recording_id: str, since: str | None) -> list[dict]:
    """Entradas de bitácora de corrección de ese registro posteriores a `since` (fecha ISO del automático)."""
    out = []
    for e in log:
        if e.action not in CORRECTION_ACTIONS:
            continue
        d = e.details or {}
        rid = d.get("recording_id") or (d.get("marker") or {}).get("recording_id")
        if rid not in (None, recording_id):
            continue
        if since and e.time < since:
            continue
        out.append({"fecha": e.time, "accion": e.action, **{k: v for k, v in d.items() if k != "marker"},
                    **({"tipo": (d.get("marker") or {}).get("kind")} if d.get("marker") else {})})
    return out
