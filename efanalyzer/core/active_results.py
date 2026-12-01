"""P02: qué resultado (ECG o evocados) corresponde al registro y canal activos.

Defecto de P01: la tabla «Resultados ECG», su resumen y las herramientas de revisión leían `results["ecg"]`, que es
el **último** cálculo de cualquier registro. Al pasar de A (calculado) a B (sin calcular) la tabla seguía mostrando
A. Los informes y exportaciones ya leían la tabla por registro (`ecg_por_registro`).

Aquí se resuelve en un solo sitio, por `recording_id` (nunca por nombre ni por posición) y por canal. Solo lee: no
cambia, mueve ni borra ningún resultado guardado. La entrada por registro tiene preferencia sobre `results[kind]`
porque es la que va a los informes (tras reabrir un proyecto son copias distintas).
"""
from __future__ import annotations

PER = {"ecg": "ecg_por_registro", "evocados": "evocados_por_senal", "presion": "presion_por_senal"}


def _matches(r: dict, rid: str, sig_key: str | None, sig_label: str | None) -> bool:
    if not isinstance(r, dict) or r.get("recording_id") != rid:
        return False  # sin id de registro (proyectos muy antiguos) nunca se atribuye a ninguno
    if sig_key is not None and r.get("senal_clave") is not None:
        return r["senal_clave"] == sig_key
    return sig_label is not None and r.get("senal") == sig_label


def _per_entry(results: dict, kind: str, rid: str, sig_key, sig_label):
    for r in (results.get(PER[kind]) or {}).values():
        if _matches(r, rid, sig_key, sig_label):
            return r
    return None


def active_result(results: dict, kind: str, rid: str | None, sig_key: str | None = None,
                  sig_label: str | None = None, prefer_last: bool = False) -> dict | None:
    """Resultado de `kind` del registro `rid` en el canal (`sig_key` «orig:…»/«der:…» o, en resultados sin clave,
    su etiqueta). None si ese registro y canal no tienen resultado.

    prefer_last (evocados): si el último cálculo es de este registro se muestra ese canal aunque el panel apunte a
    otro (comportamiento anterior dentro de un registro); nunca el de otro registro.
    """
    if not rid:
        return None
    last = results.get(kind)
    last_ok = isinstance(last, dict) and last.get("recording_id") == rid
    if prefer_last and last_ok:
        return _per_entry(results, kind, rid, last.get("senal_clave"), last.get("senal")) or last
    r = _per_entry(results, kind, rid, sig_key, sig_label)
    if r is not None:
        return r
    if last_ok and _matches(last, rid, sig_key, sig_label):
        return last  # proyectos sin tabla por registro
    return None


def channels_with_results(results: dict, kind: str, rid: str | None) -> list[str]:
    """Etiquetas de los canales del registro que sí tienen resultado (para decir dónde están)."""
    if not rid:
        return []
    out = []
    for r in list((results.get(PER[kind]) or {}).values()) + [results.get(kind) or {}]:
        if isinstance(r, dict) and r.get("recording_id") == rid and r.get("senal") and r["senal"] not in out:
            out.append(r["senal"])
    return out


def record_status(results: dict, rid: str) -> tuple[str, str]:
    """E110 (rediseño, fase B): estado corto de un registro para el árbol del proyecto, sin recalcular nada.

    Devuelve (texto, nivel) con nivel «ok», «info» o «aviso». Cuenta los latidos con algún intervalo pendiente de
    revisión en todos los canales ECG del registro (la misma regla que la barra de contexto) y si alguno exige
    revisión por latidos incoherentes. Presión: solo si hay resultado."""
    ecg = [r for r in (results.get(PER["ecg"]) or {}).values()
           if isinstance(r, dict) and r.get("recording_id") == rid]
    last = results.get("ecg")
    if not ecg and isinstance(last, dict) and last.get("recording_id") == rid:
        ecg = [last]
    bp = any(isinstance(r, dict) and r.get("recording_id") == rid
             for r in (results.get(PER["presion"]) or {}).values())
    tail = ""  # la presión ya se ve en los canales del registro; el árbol es estrecho
    if not ecg:
        return ("presión calculada" if bp else "sin analizar"), "info"
    from ..analysis.availability import INTERVALS
    pend = sum(1 for r in ecg for f in r.get("filas") or []
               if any(isinstance(f.get(k), dict) and f[k].get("estado") == "pendiente_revision" for k in INTERVALS))
    must = any("REQUIERE REVISIÓN" in a for r in ecg for a in r.get("advertencias") or [])
    if must:
        return f"requiere revisión{tail}", "aviso"
    if pend:
        return f"{pend} por revisar{tail}", "aviso"
    return f"sin pendientes{tail}", "ok"


def unattributed(results: dict, kind: str, rec_ids) -> int:
    """Resultados sin registro identificable o de un registro que ya no está (no se muestran en ninguno)."""
    ids = set(rec_ids)
    seen, n = set(), 0
    for r in list((results.get(PER[kind]) or {}).values()) + [results.get(kind)]:
        if not isinstance(r, dict) or id(r) in seen or not r.get("filas"):
            continue
        seen.add(id(r))
        if r.get("recording_id") not in ids:
            n += 1
    return n
