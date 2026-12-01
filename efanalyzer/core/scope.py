"""U01 (puerta GA): alcance de los resultados por registro.

Tres operaciones distintas, con efectos distintos:

- **Ocultar** un canal o cambiar de registro en la vista: no toca datos ni resultados.
- **Excluir un registro de informes y exportaciones**: el registro y sus resultados se conservan en el proyecto,
  pero ninguna salida los incluye mientras siga excluido (`results["alcance_exportacion"]["excluidos"]`).
- **Quitar un registro del proyecto**: se eliminan del proyecto sus datos, derivados, marcadores, regiones y
  **todos sus resultados** (`purge_recording`). El archivo de origen no se toca.

Además, toda exportación trabaja sobre una vista filtrada (`scoped_project`): aunque un proyecto guardado con una
versión anterior contenga resultados huérfanos (de registros ya quitados), esos resultados no llegan a ninguna
salida. Este módulo no importa Qt.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

SCOPE_KEY = "alcance_exportacion"

# secciones de resultados con una entrada por registro y clave «<registro>|<señal>»
_KEY_RID_FIRST = ("ecg_por_registro", "evocados_por_senal", "series", "ecg_automatico_original",
                  "presion_por_senal", "calibracion_presion")
# clave «<tipo>|<registro>|<señal>»
_KEY_RID_SECOND = ("revision", "exclusiones")
# clave = id del registro
_KEY_RID = ("extractos", "analisis_automatico")
# un único resultado (el último medido) con campo recording_id
_SINGLE = ("ecg", "evocados", "ecg_deteccion", "ecg_promedio", "ecg_plantilla_fiduciales", "comparacion_segmentos",
           "evocados_promedio", "control_calidad", "presion")
# filas acumuladas de varios registros (cada fila lleva recording_id desde U01)
_ROWS = ("regiones", "comparacion_manual")


def _rid_from_key(section: str, key: str) -> str | None:
    parts = str(key).split("|")
    if section in _KEY_RID_FIRST:
        return parts[0] if len(parts) >= 2 else None
    if section in _KEY_RID_SECOND:
        return parts[1] if len(parts) >= 3 else None
    if section in _KEY_RID:
        return str(key)
    return None


def _entry_rid(section: str, key: str, value) -> str | None:
    if isinstance(value, dict) and value.get("recording_id"):
        return value["recording_id"]
    if isinstance(value, list) and value and isinstance(value[0], dict) and value[0].get("recording_id"):
        return value[0]["recording_id"]
    return _rid_from_key(section, key)


def invalidate_species_results(results: dict, rid: str, old, new) -> int:
    """U01 (GB): marca como invalidados los resultados ECG del registro calculados con otra especie. No cambia ningún
    valor: añade `invalidado` con el motivo; el siguiente cálculo lo sustituye. Devuelve cuántos se marcaron."""
    norm = lambda s: str(s or "").strip().lower()  # noqa: E731
    if norm(old) == norm(new):
        return 0
    from .model import now_iso
    n = 0
    motivo = (f"especie cambiada de «{old or 'no indicada'}» a «{new or 'no indicada'}» después del cálculo: "
              "recalcule con los parámetros de la nueva especie")
    seen = set()  # «ecg» (último cálculo) suele ser el mismo objeto que su entrada por registro
    for r in list((results.get("ecg_por_registro") or {}).values()) + [results.get("ecg") or {}]:
        if id(r) in seen:
            continue
        seen.add(id(r))
        if r.get("recording_id") == rid and not r.get("invalidado"):
            r["invalidado"] = {"motivo": motivo, "fecha": now_iso()}
            n += 1
    return n


def excluded_ids(results: dict) -> set[str]:
    return set((results.get(SCOPE_KEY) or {}).get("excluidos") or [])


def set_excluded(results: dict, rid: str, excluded: bool) -> bool:
    """Marca o desmarca un registro como excluido de informes y exportaciones. Devuelve si cambió algo."""
    sc = results.setdefault(SCOPE_KEY, {})
    cur = list(sc.get("excluidos") or [])
    if excluded and rid not in cur:
        cur.append(rid)
    elif not excluded and rid in cur:
        cur.remove(rid)
    else:
        return False
    sc["excluidos"] = cur
    return True


def _filter_results(results: dict, keep: set[str], single_recording: str | None,
                    derived_rid: dict | None = None) -> tuple[dict, dict]:
    """Copia superficial de `results` con solo lo que pertenece a `keep`. Devuelve (resultados, recuento de lo
    omitido por sección). `single_recording`: id del único registro del proyecto (resultados antiguos sin id se
    atribuyen a él); con varios registros, un resultado sin id no es atribuible y se omite."""
    out, dropped = {}, {}

    def ok(rid):
        if rid is None:
            return single_recording is not None and single_recording in keep
        return rid in keep

    for section, val in results.items():
        if section in _KEY_RID_FIRST + _KEY_RID_SECOND + _KEY_RID and isinstance(val, dict):
            kept = {k: v for k, v in val.items() if ok(_entry_rid(section, k, v))}
            if len(kept) != len(val):
                dropped[section] = len(val) - len(kept)
            out[section] = kept
        elif section in _SINGLE and isinstance(val, dict):
            if ok(val.get("recording_id")):
                out[section] = val
            else:
                dropped[section] = 1
        elif section in _ROWS and isinstance(val, dict):
            rows = [r for r in val.get("filas") or [] if ok(r.get("recording_id"))]
            if len(rows) != len(val.get("filas") or []):
                dropped[section] = len(val.get("filas") or []) - len(rows)
            out[section] = {**val, "filas": rows}
        elif section == "impacto_filtros" and isinstance(val, dict):
            kept = {k: v for k, v in val.items()
                    if ok(v.get("recording_id") or (derived_rid or {}).get(k))}
            if len(kept) != len(val):
                dropped[section] = len(val) - len(kept)
            out[section] = kept
        else:
            out[section] = val
    return out, dropped


def purge_recording(results: dict, rid: str, derived_ids=()) -> dict:
    """Elimina EN EL SITIO todos los resultados del registro `rid` (y del impacto de sus derivados). Los resultados
    de otros registros no cambian. Devuelve {sección: número de entradas eliminadas}."""
    removed = {}
    derived_ids = set(derived_ids)
    for section in list(results):
        val = results[section]
        if section in _KEY_RID_FIRST + _KEY_RID_SECOND + _KEY_RID and isinstance(val, dict):
            gone = [k for k, v in val.items() if _entry_rid(section, k, v) == rid]
            for k in gone:
                del val[k]
            if gone:
                removed[section] = len(gone)
        elif section in _SINGLE and isinstance(val, dict):
            if val.get("recording_id") == rid:
                del results[section]
                removed[section] = 1
        elif section in _ROWS and isinstance(val, dict):
            rows = val.get("filas") or []
            kept = [r for r in rows if r.get("recording_id") != rid]
            if len(kept) != len(rows):
                val["filas"] = kept
                removed[section] = len(rows) - len(kept)
        elif section == "impacto_filtros" and isinstance(val, dict):
            gone = [k for k, v in val.items() if k in derived_ids or v.get("recording_id") == rid]
            for k in gone:
                del val[k]
            if gone:
                removed[section] = len(gone)
    if rid in excluded_ids(results):
        set_excluded(results, rid, False)
    return removed


def included_recordings(project, include=None) -> list:
    """Registros que entran en una salida: los del proyecto, menos los excluidos, e intersección con `include`."""
    excl = excluded_ids(project.results)
    inc = None if include is None else set(include)
    return [r for r in project.recordings if r.id not in excl and (inc is None or r.id in inc)]


def _out_of_scope_names(project, keep: set) -> set:
    """Nombres de registros fuera del alcance: excluidos o del proyecto, y quitados según la bitácora
    (`quitar_registro` guarda el nombre desde N01; así se reconocen también los proyectos guardados por M03)."""
    names = {r.name for r in project.recordings if r.id not in keep}
    for e in project.log:
        if e.action == "quitar_registro" and e.details.get("recording_id") not in keep and e.details.get("name"):
            names.add(e.details["name"])
    src = project.results.get("nombre_proyecto_desde_registro")
    if src and src not in keep:
        try:
            names.add(project.recording(src).name)
        except KeyError:
            pass
    return names


# S100 (S1): secciones con un resultado por señal; cada entrada dice de qué registro y de qué canal es
_PER_SIGNAL = ("ecg_por_registro", "evocados_por_senal", "presion_por_senal", "calidad_ecg_por_senal")
_PER_SIGNAL_SINGLE = ("ecg", "evocados", "presion", "calidad_ecg")


def _entry_channel_key(v: dict) -> str | None:
    """Clave «orig:…»/«der:…» del canal de un resultado, o None si el resultado no lo guarda (versiones antiguas)."""
    if not isinstance(v, dict):
        return None
    if v.get("senal_clave"):
        return v["senal_clave"]
    if v.get("canal_id"):
        return f"orig:{v['canal_id']}"
    return None


def _filter_channels(results: dict, channels: dict, dropped: dict) -> dict:
    """S100 (S1): deja solo los resultados de los canales elegidos de cada registro. `channels` = {registro_id:
    claves}; un registro sin entrada conserva todos sus canales. Un resultado sin canal identificable no se atribuye a
    ningún canal elegido y se omite (se cuenta en `dropped`)."""
    out = dict(results)

    def ok(v):
        rid = v.get("recording_id") if isinstance(v, dict) else None
        if rid not in channels:
            return True
        key = _entry_channel_key(v)
        return key is not None and key in set(channels[rid])

    for section in _PER_SIGNAL:
        val = results.get(section)
        if isinstance(val, dict):
            kept = {k: v for k, v in val.items() if ok(v)}
            if len(kept) != len(val):
                dropped[f"{section} (otros canales)"] = len(val) - len(kept)
            out[section] = kept
    for section in _PER_SIGNAL_SINGLE:
        val = results.get(section)
        if isinstance(val, dict) and not ok(val):
            del out[section]
    return out


def scoped_project(project, include=None, channels: dict | None = None):
    """Vista de solo lectura del proyecto para exportar: solo los registros incluidos, con sus derivados,
    marcadores, regiones y resultados. Comparte los arreglos de datos (no copia señales). No se debe guardar.

    channels (S100): {registro_id: claves «orig:…»/«der:…»} para limitar canales; None = todos."""
    recs = included_recordings(project, include)
    keep = {r.id for r in recs}
    single = project.recordings[0].id if len(project.recordings) == 1 else None
    results, dropped = _filter_results(project.results, keep, single, {d.id: d.recording_id for d in project.derived})
    derived = [d for d in project.derived if d.recording_id in keep]
    markers = [m for m in project.markers if m.recording_id in keep]
    if channels:
        channels = {rid: set(v) for rid, v in channels.items() if rid in keep}
        results = _filter_channels(results, channels, dropped)
        derived = [d for d in derived if d.recording_id not in channels or f"der:{d.id}" in channels[d.recording_id]]
        new_recs = []
        for r in recs:
            sel = channels.get(r.id)
            if sel is None:
                new_recs.append(r)
                continue
            # un original entra si se eligió o si es el origen de un derivado elegido (procedencia)
            sources = {d.source_channel_id for d in derived if d.recording_id == r.id}
            chs = [c for c in r.channels if f"orig:{c.id}" in sel or c.id in sources]
            new_recs.append(dataclasses.replace(r, channels=chs) if len(chs) != len(r.channels) else r)
        recs = new_recs
        kept_ch = {r.id: {c.id for c in r.channels} for r in recs}
        markers = [m for m in markers if m.channel_id is None or m.recording_id not in channels
                   or m.channel_id in kept_ch.get(m.recording_id, set())]
    view = dataclasses.replace(
        project, recordings=list(recs),
        derived=derived,
        markers=markers,
        regions=[r for r in project.regions if r.recording_id in keep],
        results=results, log=list(project.log))
    # el nombre automático del proyecto es el del primer archivo importado: si ese registro queda fuera del
    # alcance, el título de la salida no puede seguir siendo el suyo
    if project.name in _out_of_scope_names(project, keep) and project.name not in {r.name for r in recs}:
        view.name = recs[0].name if recs else "Proyecto sin título"
    view.__dict__["_u01_scope"] = scope_manifest(project, recs, dropped)
    return view


def scope_manifest(project, recs, dropped: dict | None = None) -> dict:
    """Conjunto exacto de registros y canales de una salida, con sus ids, y huella reproducible del conjunto."""
    excl = excluded_ids(project.results)
    inc = []
    for r in recs:
        ex = r.experiment or {}
        inc.append({"registro_id": r.id, "registro": r.name, "fs_hz": r.fs, "t0_s": r.t0,
                    "duracion_s": round(float(r.duration), 6), "muestras": int(r.n_samples),
                    "especie": ex.get("especie") or "", "sha256_origen": r.source.sha256,
                    "canales": [{"canal_id": c.id, "canal": c.name, "unidad": c.unit, "funcion": c.role,
                                 "sha256": c.sha256} for c in r.channels]})
    out = {"incluidos": inc,
           "excluidos_del_informe": [{"registro_id": r.id, "registro": r.name} for r in project.recordings
                                     if r.id in excl],
           "resultados_omitidos": dict(dropped or {})}
    ident = [(x["registro_id"], x["sha256_origen"], [c["sha256"] for c in x["canales"]]) for x in inc]
    out["huella_alcance"] = hashlib.sha256(json.dumps(ident, sort_keys=True).encode()).hexdigest()
    return out


def manifest_of(view) -> dict:
    """Manifiesto de alcance de una vista creada con `scoped_project` (o None si no lo es)."""
    return view.__dict__.get("_u01_scope")


def scope_summary_text(man: dict) -> tuple[str, str]:
    """R1: texto para confirmar el alcance antes de exportar: (resumen, detalle con canales e ids)."""
    inc = man["incluidos"]
    lines = [f"Entrarán {len(inc)} registro(s):"] + [f"  • {x['registro']}" + (f" ({x['especie']})" if x["especie"]
                                                                             else "") for x in inc]
    exc = man["excluidos_del_informe"]
    if exc:
        lines += [f"Quedan fuera {len(exc)} registro(s) excluidos de informes y exportaciones:"]
        lines += [f"  • {x['registro']}" for x in exc]
    om = man["resultados_omitidos"]
    if om:
        lines.append("Se omiten resultados que no pertenecen a ningún registro incluido: "
                     + ", ".join(f"{k} ({n})" for k, n in sorted(om.items())) + ".")
    detail = []
    for x in inc:
        detail.append(f"{x['registro']} [{x['registro_id']}] · fs {x['fs_hz']:g} Hz · {x['duracion_s']:g} s")
        detail += [f"    canal {c['canal']} ({c['unidad']}; {c['funcion']}) [{c['canal_id']}]" for c in x["canales"]]
    detail.append(f"Huella del alcance: {man['huella_alcance']}")
    return "\n".join(lines), "\n".join(detail)


def manifest_rows(man: dict) -> list[list]:
    """Filas [registro_id, registro, campo, valor] para la hoja «alcance» y los CSV."""
    rows = []
    for x in man["incluidos"]:
        rows.append([x["registro_id"], x["registro"], "incluido", "sí"])
        for k in ("especie", "fs_hz", "t0_s", "duracion_s", "muestras", "sha256_origen"):
            rows.append([x["registro_id"], x["registro"], k, x[k]])
        for c in x["canales"]:
            rows.append([x["registro_id"], x["registro"], f"canal {c['canal_id']}",
                         f"{c['canal']} ({c['unidad']}; {c['funcion']}); SHA-256 {c['sha256']}"])
    for x in man["excluidos_del_informe"]:
        rows.append([x["registro_id"], "", "incluido", "no (excluido de informes y exportaciones)"])
    for sec, n in man["resultados_omitidos"].items():
        rows.append(["", "", f"resultados omitidos: {sec}", n])
    rows.append(["", "", "huella del alcance (SHA-256)", man["huella_alcance"]])
    return rows
