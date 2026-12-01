"""S100 (S1–S4): motor de la exportación guiada.

Recibe una `ExportSelection` (registros, canales, módulos, periodo) y una lista de formatos, y escribe cada salida
dentro de `host.exporting(selección)`: todas las funciones de exportación existentes leen entonces exactamente
esos registros (por identificador), y las nuevas (libro científico) usan el mismo paquete de datos.

No muestra diálogos: lo usan el diálogo de exportación, las pruebas y la autoprueba.
"""
from __future__ import annotations

import json
import os

from ..core import selection as SEL

FORMATS = (("xlsx", "Excel científico (.xlsx)"), ("csv", "CSV (un archivo por tabla)"),
           ("html", "Informe completo HTML"), ("pdf", "Informe completo PDF"), ("pdf_breve", "Informe breve PDF"),
           ("html_breve", "Informe breve HTML"), ("xlsx_clasico", "Libro de mediciones clásico (.xlsx)"),
           ("senales", "Señales (CSV, un archivo por registro)"), ("labchart", "Texto para LabChart (un archivo por "
                                                                                  "registro)"))
FORMAT_LABELS = dict(FORMATS)

# tablas de measurement_tables() por módulo (las que no están aquí cuentan como «multicanal»)
MODULE_TABLES = {
    "ecg": ("ecg", "ecg_procedencia", "ecg_avisos_asociacion", "ecg_disponibilidad", "ecg_lectura_estricta",
            "ecg_confianza"),
    "hrv": ("ecg_hrv", "ecg_hrv_intervalos"),
    "calidad": ("calidad_ecg", "calidad_ecg_ventanas", "control_calidad"),
    "presion": ("presion", "presion_resumen"),
    "evocados": ("evocados", "evocados_promedio", "resumen_por_grupo"),
    "anotaciones": ("regiones", "anotaciones"),
    "comparacion": ("comparacion_manual",),
}
_KNOWN = {t for v in MODULE_TABLES.values() for t in v}


def table_module(name: str) -> str:
    for m, names in MODULE_TABLES.items():
        if name in names:
            return m
    return "multicanal"


def available_modules(host) -> list[str]:
    """Módulos con contenido en la vista vigente (respeta la selección activa)."""
    tables = host.measurement_tables()
    mods = {table_module(k) for k, rows in tables.items() if rows}
    P = host.export_view()
    if P.markers or P.regions:
        mods.add("anotaciones")
    return [m for m in SEL.MODULES if m in mods]


# ------------------------------------------------------------------------------------------- paquete de datos
def _species(rec) -> str:
    return (rec.experiment or {}).get("especie") or ""


def _channels_text(project, rec) -> str:
    parts = [f"{c.name} ({c.unit or 'sin unidad'}; {c.role})" for c in rec.channels]
    parts += [f"{d.name} (derivado)" for d in project.derived if d.recording_id == rec.id]
    return "; ".join(parts)


def _record_state(P, rid) -> tuple[str, list[str]]:
    res = P.results
    done, warns = [], []
    for k, lab in (("ecg_por_registro", "ECG"), ("evocados_por_senal", "evocados"), ("presion_por_senal", "presión"),
                   ("calidad_ecg_por_senal", "calidad")):
        entries = [r for r in (res.get(k) or {}).values() if isinstance(r, dict) and r.get("recording_id") == rid]
        if entries:
            done.append(lab)
        for r in entries:
            if r.get("invalidado"):
                warns.append(f"{lab} invalidado: {r['invalidado'].get('motivo', '')}")
            for a in r.get("advertencias") or []:
                if a not in warns:
                    warns.append(str(a))
    return ("analizado: " + ", ".join(done)) if done else "sin análisis", warns


def _quality_label(P, rid) -> str:
    per = [r for r in (P.results.get("ecg_por_registro") or {}).values()
           if isinstance(r, dict) and r.get("recording_id") == rid and r.get("calidad_ecg")]
    if not per:
        return "no evaluada"
    return "; ".join(f"{r.get('senal', '')}: {r['calidad_ecg']['calidad']} ({r['calidad_ecg']['porcentaje_utilizable']:g} % "
                     f"utilizable)" for r in per)


def _ecg_summary(P):
    cols = [("registro_id", "ID del registro", "Identificación", ""), ("registro", "Registro", "Identificación", ""),
            ("canal", "Canal", "Identificación", ""), ("especie", "Perfil de especie", "Identificación", ""),
            ("n_latidos", "Latidos", "Detección", ""), ("fc_media_lpm", "FC media", "Intervalos", "lpm"),
            ("rr_media_ms", "RR medio", "Intervalos", "ms"), ("rr_de_ms", "DE de RR", "Intervalos", "ms"),
            ("PR_PQ_media_ms", "PR medio", "Intervalos", "ms"), ("QRS_media_ms", "QRS medio", "Intervalos", "ms"),
            ("QT_media_ms", "QT medio", "Intervalos", "ms"), ("QTc_media_ms", "QTc medio", "Intervalos", "ms"),
            ("QTc_formula", "Fórmula de QTc", "Intervalos", ""), ("Tp_Te_media_ms", "Tp-Te medio", "Intervalos", "ms"),
            ("TQ_media_ms", "TQ medio", "Intervalos", "ms"), ("calidad", "Calidad de señal", "Calidad", ""),
            ("estado", "Estado", "Revisión", ""),
            ("advertencias", "Advertencias", "Revisión", "")]
    rows = []
    for r in (P.results.get("ecg_por_registro") or {}).values():
        s = r.get("resumen") or {}
        warn = list(r.get("advertencias") or [])
        if r.get("invalidado"):
            warn.insert(0, "INVALIDADO: " + r["invalidado"].get("motivo", ""))
        q = r.get("calidad_ecg") or {}
        state = "NO EVALUABLE" if q.get("calidad") == "No evaluable" else (
            "REQUIERE REVISIÓN" if warn or q.get("calidad") == "Deficiente" else "AUTOMÁTICO")
        row = {"registro_id": r.get("recording_id"), "registro": r.get("registro"), "canal": r.get("senal"),
               "especie": (r.get("config") or {}).get("preset", ""), "estado": state,
               "calidad": (f"{q['calidad']} ({q['porcentaje_utilizable']:g} % utilizable)" if q else "no evaluada"),
               "advertencias": " | ".join(warn)}
        for k in ("n_latidos", "fc_media_lpm", "rr_media_ms", "rr_de_ms", "PR_PQ_media_ms", "QRS_media_ms",
                  "QT_media_ms", "QTc_media_ms", "QTc_formula", "Tp_Te_media_ms", "TQ_media_ms"):
            v = s.get(k)
            row[k] = v if not (isinstance(v, float) and v != v) else None
        rows.append(row)
    return rows, cols


def _hrv_summary(tables):
    cols = [("registro_id", "ID del registro", "Identificación", ""), ("registro", "Registro", "Identificación", ""),
            ("senal", "Canal", "Identificación", ""), ("especie_hrv", "Especie (umbrales)", "Identificación", ""),
            ("n_NN", "NN", "HRV", ""), ("SDNN_ms", "SDNN", "HRV", "ms"), ("RMSSD_ms", "RMSSD", "HRV", "ms")]
    rows = []
    nnx_seen = []
    for h in tables.get("ecg_hrv") or []:
        row = {k: h.get(k) for k, *_ in cols}
        for k in h:
            if k.startswith("pNN") and k.endswith("_pct"):
                lab = k[1:-4]
                if lab not in nnx_seen:
                    nnx_seen.append(lab)
                pct, den, num = h.get(k), h.get(f"p{lab}_denominador"), h.get(lab)
                thr = lab[2:]
                if pct is None:
                    row[f"p{lab}"] = "NO EVALUABLE"
                    row[f"p{lab}_detalle"] = (f"NO EVALUABLE: {h.get(f'p{lab}_motivo') or 'sin pares elegibles'}; "
                                              f"umbral > {thr} ms; especie {h.get('especie_hrv', '')}")
                else:
                    row[f"p{lab}"] = pct
                    row[f"p{lab}_detalle"] = (f"{num} de {den} pares sucesivos NN; umbral > {thr} ms; especie "
                                              f"{h.get('especie_hrv', '')}")
        rows.append(row)
    for lab in nnx_seen:
        cols += [(f"p{lab}", f"p{lab}", "HRV", "%"), (f"p{lab}_detalle", f"p{lab}: numerador, denominador y criterio",
                                                       "Criterio", "")]
    return rows, cols


def _evoked_summary(P):
    cols = [("registro_id", "ID del registro", "Identificación", ""), ("registro", "Registro", "Identificación", ""),
            ("senal", "Canal", "Identificación", ""), ("medida", "Medida", "Resultado", ""),
            ("media", "Media", "Resultado", ""), ("de", "DE", "Resultado", ""), ("n", "n con valor", "Resultado", ""),
            ("n_no_disponible", "n sin valor", "Resultado", ""), ("unidad", "Unidad", "Resultado", "")]
    from ..analysis.nomenclature import display_name
    rows = []
    for r in (P.results.get("evocados_por_senal") or {}).values():
        for k, v in (r.get("resumen") or {}).items():
            if not isinstance(v, dict):
                continue
            rows.append({"registro_id": r.get("recording_id"), "registro": r.get("registro"),
                         "senal": r.get("senal"), "medida": display_name(k), "media": v.get("media"),
                         "de": v.get("de"), "n": v.get("n"), "n_no_disponible": v.get("n_no_disponible"),
                         "unidad": v.get("unidad")})
    return rows, cols


def _annotations(P, period):
    names = {}
    for r in P.recordings:
        for c in r.channels:
            names[(r.id, c.id)] = c.name
    rec_name = {r.id: r.name for r in P.recordings}
    rows = []
    for m in sorted(P.markers, key=lambda m: (m.recording_id, m.time)):
        if not SEL.in_period(m.time, period):
            continue
        rows.append({"registro_id": m.recording_id, "registro": rec_name.get(m.recording_id, ""),
                     "tipo": m.kind, "tiempo_s": m.time,
                     "canal": names.get((m.recording_id, m.channel_id), "todos") if m.channel_id else "todos",
                     "origen": m.origin, "etiqueta": m.label, "grupo": m.group, "marcador_id": m.id})
    for g in P.regions:
        if period is not None and (g.t_end < period[0] or g.t_start > period[1]):
            continue
        rows.append({"registro_id": g.recording_id, "registro": rec_name.get(g.recording_id, ""),
                     "tipo": f"región ({g.kind})", "tiempo_s": g.t_start, "canal": "todos", "origen": "usuario",
                     "etiqueta": g.label, "grupo": f"fin {g.t_end:.6g} s", "marcador_id": g.id})
    return rows


def _bitacora(host, P):
    from ..io.shareable import strip_paths
    keep = {r.id for r in P.recordings}
    all_ids = {e.details.get("recording_id") for e in host.project.log if e.details.get("recording_id")}
    out_ids = all_ids - keep
    out_names = {r.name for r in host.project.recordings if r.id not in keep}
    known = [host.project.path] + [r.source.path for r in host.project.recordings]
    rows = []
    for e in host.project.log:
        rid = e.details.get("recording_id")
        txt = json.dumps(e.details, ensure_ascii=False, default=str)
        if rid is not None and rid not in keep:
            continue
        if any(o in txt for o in out_ids) or any(len(n) >= 3 and n in txt for n in out_names):
            continue  # menciona un registro fuera del alcance
        rows.append([e.time, e.action, rid or "", strip_paths(txt, known)[:2000]])
    return rows


def _filter_tables(tables: dict, modules, period) -> dict:
    out = {}
    for name, rows in tables.items():
        if modules is not None and table_module(name) not in modules:
            continue
        out[name] = SEL.filter_rows_by_period(rows, period) if period is not None and rows and \
            SEL.row_time(rows[0]) is not None else rows
    return out


def build_bundle(host, modules=None, anonymize: bool = False) -> dict:
    """Paquete de datos de la exportación guiada (lo que contiene el libro científico). Usa la selección vigente."""
    from ..buildinfo import version_label
    from ..core.model import now_iso
    from ..core.scope import manifest_of, manifest_rows
    from ..io.shareable import file_label, strip_paths
    sel = host.export_selection()
    P = host.export_view()
    period = sel.period if sel is not None else None
    mods = list(modules) if modules is not None else (list(sel.modules) if sel is not None and sel.modules
                                                     else available_modules(host))
    tables = _filter_tables(host.measurement_tables(), set(mods), period)
    if "anotaciones" in mods:
        an = _annotations(P, period)
        if an:
            tables["anotaciones"] = an
    regs = []
    known = [host.project.path] + [r.source.path for r in P.recordings]
    for r in P.recordings:
        ex = r.experiment or {}
        state, warns = _record_state(P, r.id)
        warns = [strip_paths(w, known) for w in list(r.source.warnings or []) + warns]
        if not _species(r):
            warns.insert(0, "especie no indicada en los metadatos del registro")
        md = r.source.metadata or {}
        regs.append({"registro_id": r.id, "registro": r.name, "alias": ex.get("alias", ""),
                     "animal": ex.get("animal_id", ""), "especie": _species(r), "sexo": ex.get("sexo", ""),
                     "grupo": ex.get("grupo", ""), "condicion": ex.get("condicion", ""),
                     "fecha_registro": md.get("fecha") or md.get("fecha_hora") or md.get("ExcelDateTime") or "",
                     "fs_hz": r.fs, "duracion_s": round(float(r.duration), 6), "muestras": int(r.n_samples),
                     "canales": _channels_text(P, r), "archivo": file_label(r.source.path),
                     "sha256_origen": r.source.sha256, "sintetico": "sí" if r.source.synthetic else "no",
                     "calidad": _quality_label(P, r.id), "estado": state, "advertencias": " | ".join(warns)})
    ecg_rows, ecg_cols = _ecg_summary(P) if "ecg" in mods else ([], [])
    hrv_rows, hrv_cols = _hrv_summary(tables) if "hrv" in mods else ([], [])
    evo_rows, evo_cols = _evoked_summary(P) if "evocados" in mods else ([], [])
    meta = []
    for k, v in host._export_meta().items():
        if k == "huella_alcance" or isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False, default=str)
        meta.append(["Exportación", k, strip_paths(str(v), known)])
    if sel is not None:
        meta += [["Selección", "modo", SEL.MODE_LABELS.get(sel.mode, sel.mode)],
                 ["Selección", "registros (id)", ", ".join(sel.recording_ids)],
                 ["Selección", "módulos", ", ".join(SEL.MODULE_LABELS.get(m, m) for m in mods)],
                 ["Selección", "periodo", "registro completo" if period is None else
                  f"de {period[0]:.6g} a {period[1]:.6g} s {sel.period_label}".strip()]]
        if sel.channels is not None:
            meta.append(["Selección", "canales (claves)", json.dumps(sel.channels, ensure_ascii=False)])
    extras = host.export_extras()
    meta += [["Parámetro", " · ".join(str(x) for x in r[:4] if x not in ("", None)),
              r[4] if not isinstance(r[4], (dict, list)) else json.dumps(r[4], ensure_ascii=False)]
             for r in extras.get("parameters") or []]
    man = manifest_of(P)
    if man:
        meta += [["Alcance", f"{rid} {k}".strip(), v] for rid, _name, k, v in manifest_rows(man)]
    for d in P.derived:
        from ..core.compute import describe_operations
        meta.append(["Canal derivado", f"{d.name} [{d.recording_id}]", describe_operations(d)])
    for r in P.recordings:
        for k, v in (r.experiment or {}).items():
            if v:
                meta.append(["Metadato experimental", f"{r.name} [{r.id}] · {k}", strip_paths(str(v), known)])
    warnings = []
    if host.ecg_results_stale():
        warnings.append("Los marcadores del ECG cambiaron después del último cálculo: los valores exportados son los "
                        "del cálculo anterior. Recalcule antes de usar estos resultados.")
    bundle = {
        "producto": "Señalidor", "version": version_label(), "fecha": now_iso(),
        "alcance_texto": SEL.summary_text(host.project, sel, mods) if sel is not None else "",
        "periodo": (period[0], period[1], sel.period_label) if period is not None else None,
        "seudonimizado": bool(anonymize), "registros": regs, "tablas": tables, "modulos": mods,
        "resumen_ecg": ecg_rows, "resumen_ecg_columnas": ecg_cols,
        "resumen_hrv": hrv_rows, "resumen_hrv_columnas": hrv_cols,
        "resumen_evocados": evo_rows, "resumen_evocados_columnas": evo_cols,
        "metadatos": meta, "bitacora": _bitacora(host, P), "advertencias": warnings,
        "notas_resumen": (["Con un periodo elegido, las filas se limitan a ese periodo; los resúmenes de ECG, HRV y "
                           "evocados son los del análisis del registro completo."] if period is not None else []),
        "notas_metodologicas": [
            "FC (lpm) = 60 000 / RR (ms). Un RR atípico (difiere de la mediana más del umbral del perfil) queda "
            "como REQUIERE REVISIÓN; no se elimina.",
            "QTc solo se calcula con perfil humano (Fridericia por defecto). En rata y ratón queda desactivado.",
            "pNNx = 100 · NNx / pares sucesivos NN elegibles; NNx cuenta |ΔNN| > x ms.",
            "La unidad experimental es el sujeto o animal: los latidos de un registro no son observaciones "
            "independientes."],
    }
    for k in ("presion_resumen",):
        if tables.get(k):
            bundle["resumen_presion"] = tables[k]
            bundle["resumen_presion_columnas"] = [(c, c, "Presión", "") for c in tables[k][0].keys()]
    if tables.get("calidad_ecg"):
        q = tables["calidad_ecg"]
        bundle["resumen_calidad"] = q
        bundle["resumen_calidad_columnas"] = [(c, c, "Calidad", "") for c in q[0].keys()]
    if anonymize:
        bundle = anonymize_bundle(bundle, host.project.name, known)
    return bundle


def anonymize_bundle(bundle: dict, project_name: str, paths=()) -> dict:
    """Seudonimiza el paquete: registros y sujetos por códigos, sin rutas ni notas libres. Los valores no cambian."""
    from ..io.anonymize import Anonymizer
    an = Anonymizer(project_name)
    for p in paths:
        an.path(p)
    for x in bundle.get("registros") or []:
        an.record(x.get("registro"))
        an.subject(x.get("animal"))
    for rows in (bundle.get("tablas") or {}).values():
        for r in rows:
            an.record(r.get("registro"))
            an.subject(r.get("animal"))

    def walk(v, key=None):
        if key == "registro":
            return an.record(v) if v else v
        if key == "animal":
            return an.subject(v) if v else v
        if key in ("archivo", "notas", "alias"):
            return "" if v else v
        if isinstance(v, dict):
            return {k: walk(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, tuple):
            return tuple(walk(x) for x in v)
        if isinstance(v, str):
            return an.text(v)
        return v
    out = walk(bundle)
    out["seudonimizado"] = True
    out["metadatos"] = [r for r in out.get("metadatos") or []
                        if "notas" not in str(r[1]) and "archivo" not in str(r[1]) and "proyecto_archivo" != r[1]]
    return out


# ------------------------------------------------------------------------------------------- escritura
def _signal_of(host, rec, key):
    """(datos, unidad, etiqueta) de una clave de canal de cualquier registro (no solo del activo)."""
    kind, ident = key.split(":", 1)
    if kind == "orig":
        ch = rec.channel(ident)
        return ch.data, ch.unit, ch.name
    d = next(d for d in host.project.derived if d.id == ident)
    y, u = host.cache.get(host.project, d)
    return y, u, d.name


def _channel_keys(host, rec, sel):
    keys = SEL.recording_channel_keys(host.project, rec)
    if sel.channels is not None:
        keys = [k for k in keys if k in set(sel.channels.get(rec.id, ()))]
    return keys


def _write_signals(host, sel, folder, base, labchart: bool) -> list[str]:
    import numpy as np
    from ..io.atomic import atomic_target
    out = []
    for rid in sel.recording_ids:
        rec = host.project.recording(rid)
        i0, i1 = 0, rec.n_samples
        if sel.period is not None:
            i0 = rec.index_of_time(sel.period[0])
            i1 = rec.index_of_time(sel.period[1]) + 1
        cols, units = {}, {}
        for k in _channel_keys(host, rec, sel):
            y, u, lab = _signal_of(host, rec, k)
            lab = lab.replace("\t", " ")
            while lab in cols:
                lab += "'"
            cols[lab], units[lab] = np.asarray(y)[i0:i1], u
        if not cols:
            continue
        name = SEL.safe_name(rec.name)
        if sum(1 for r in host.project.recordings if r.name == rec.name) > 1 or len(sel.recording_ids) > 1:
            name = f"{name}_{rec.id}"
        if labchart:
            from ..io.export import export_labchart_txt
            path = os.path.join(folder, f"{base}_{name}_labchart.txt")
            com = [(m.time, m.label or m.kind) for m in host.project.markers_for(rec.id)
                   if m.kind in ("nota", "evento") and rec.t0 + i0 / rec.fs <= m.time <= rec.t0 + (i1 - 1) / rec.fs]
            with atomic_target(path) as tgt:
                export_labchart_txt(tgt.path, rec.t0 + i0 / rec.fs, rec.fs, cols, units, com)
                tgt.commit()
        else:
            from ..io.export import export_channels
            path = os.path.join(folder, f"{base}_{name}_senales.csv")
            t = rec.t0 + np.arange(i0, i1) / rec.fs
            meta = host._export_meta()
            meta.update(registro=rec.name, registro_id=rec.id, fs_hz=rec.fs)
            with atomic_target(path) as tgt:
                export_channels(tgt.path, t, cols, units, meta)
                tgt.commit()
        out.append(path)
    return out


def run_export(host, selection, formats, folder: str, base: str | None = None, anonymize: bool = False,
               modules=None) -> dict:
    """Escribe los formatos pedidos en `folder`. Devuelve {"archivos": [...], "seleccion": {...}, "errores": [...]}.

    Cada formato se escribe por separado: si uno falla, los demás siguen y el error se informa (nada a medias: cada
    escritura es atómica)."""
    from ..io.atomic import atomic_target
    os.makedirs(folder, exist_ok=True)
    files, errors = [], []
    with host.exporting(selection) as sel:
        base = SEL.safe_name(base) if base else host.export_basename("resultados")
        mods = list(modules) if modules is not None else (list(sel.modules) if sel.modules else
                                                          available_modules(host))
        for fmt in formats:
            try:
                if fmt == "xlsx":
                    from ..io.xlsx_scientific import write_scientific_workbook
                    bundle = build_bundle(host, mods, anonymize)
                    path = os.path.join(folder, f"{base}.xlsx")
                    with atomic_target(path) as tgt:
                        write_scientific_workbook(tgt.path, bundle)
                        tgt.commit()
                    files.append(path)
                elif fmt in ("xlsx_clasico", "csv"):
                    tables = _filter_tables(host.measurement_tables(), set(mods), sel.period)
                    if not tables:
                        errors.append(f"{FORMAT_LABELS[fmt]}: no hay mediciones en la selección")
                        continue
                    ext = ".xlsx" if fmt == "xlsx_clasico" else ".csv"
                    suffix = "_clasico" if fmt == "xlsx_clasico" else ""
                    got = host.write_measurements(os.path.join(folder, f"{base}{suffix}{ext}"), dict(tables),
                                                  anonymize=anonymize)
                    if got:
                        files += list(got)
                    else:
                        errors.append(f"{FORMAT_LABELS[fmt]}: no se pudo escribir")
                elif fmt in ("html", "pdf", "pdf_breve", "html_breve"):
                    modality = "breve" if fmt.endswith("_breve") else "completo"
                    ext = ".pdf" if fmt.startswith("pdf") else ".html"
                    path = os.path.join(folder, f"{base}_informe{'_breve' if modality == 'breve' else ''}{ext}")
                    got = host.export_report(path, anonymize=anonymize, modality=modality)
                    if got:
                        files.append(got)
                    else:
                        errors.append(f"{FORMAT_LABELS[fmt]}: no se pudo escribir")
                elif fmt in ("senales", "labchart"):
                    files += _write_signals(host, sel, folder, base, labchart=fmt == "labchart")
                else:
                    errors.append(f"formato desconocido: {fmt}")
            except Exception as e:  # noqa: BLE001 — se informa por formato y se sigue con los demás
                from ..core.errors import friendly
                errors.append(f"{FORMAT_LABELS.get(fmt, fmt)}: {friendly(e)}")
        host.project.add_log("exportacion_guiada", registros=list(sel.recording_ids), modo=sel.mode,
                             formatos=list(formats), modulos=mods, seudonimizada=bool(anonymize),
                             periodo=list(sel.period) if sel.period else None,
                             archivos=[os.path.basename(f) for f in files], errores=errors)
        return {"archivos": files, "seleccion": sel.to_dict(), "errores": errors,
                "resumen": SEL.summary_text(host.project, sel, mods)}
