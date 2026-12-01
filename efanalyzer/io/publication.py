"""M03 (fase 6): texto de métodos y procedencia del paquete para publicación (sin Qt).

El texto de métodos se genera a partir de la configuración realmente usada en cada resultado del proyecto (no de
valores por defecto) y de la versión del programa. Es un borrador para que el investigador lo revise; no sustituye
la descripción del protocolo experimental.
"""
from __future__ import annotations

import json

from .. import APP_NAME, __version__
from ..buildinfo import build_record

REFERENCES = {
    "trapecio": "Vázquez-Seisdedos CR et al. Biomed Eng Online 2011;10:77",
    "tangente": "cruce con la basal de la recta tangente en el punto de máxima pendiente",
    "cse": "Martínez JP et al. IEEE Trans Biomed Eng 2004;51:570-581 (tolerancias 2·σ_CSE)",
    "ludb": "Kalyakulina AI et al. IEEE Access 2020;8:186181-186190",
    "qtdb": "Laguna P et al. Comput Cardiol 1997;24:673-676",
}


def _fmt(v, nd=1):
    return "—" if v is None else f"{v:.{nd}f}"


def methods_text(project) -> str:
    """Borrador de la sección de métodos (Markdown) con los parámetros usados."""
    b = build_record()
    res = project.results
    out = [f"# Métodos (borrador generado por {APP_NAME})", "",
           f"Software: {APP_NAME} {__version__} (candidata {b.get('candidata')}, commit {str(b.get('commit'))[:8]}). "
           "Software de investigación; no es un dispositivo médico.", ""]
    ecg = res.get("ecg_por_registro") or {}
    if ecg:
        out += ["## ECG", ""]
        for key, r in ecg.items():
            cfg = r.get("config") or {}
            preset = cfg.get("preset", "?")
            t_m = cfg.get("t_end_method") or ("trapecio" if preset == "humano" else "tangente")
            p_m = cfg.get("p_onset_method") or ("trapecio" if preset == "humano" else "tangente")
            s = r.get("resumen") or {}
            out.append(
                f"- Señal «{r.get('senal', '')}» (preajuste {preset}): detección de R con paso banda "
                f"{cfg.get('low_hz', '?')}–{cfg.get('high_hz', '?')} Hz, umbral relativo {cfg.get('rel_threshold', '?')} "
                f"y periodo refractario {cfg.get('refractory_s', '?')} s. Fin de T: {t_m} "
                f"({REFERENCES.get(t_m, t_m)}); inicio de P: {p_m}. Fiduciales colocados sobre el latido promedio y "
                f"trasladados a cada latido; los valores asistidos quedan pendientes de revisión. Latidos: "
                f"{s.get('n_latidos', '?')}, excluidos {s.get('n_excluidos', 0)}.")
            if r.get("lectura_estricta"):
                out.append("  Lectura estricta de investigación: solo latidos cuyos dos fiduciales coinciden entre la "
                           "medida del propio latido y la posición trasladada (≤ 2·σ_CSE; " + REFERENCES["cse"] + ").")
        out += ["", "Los intervalos se calculan entre marcadores presentes; un intervalo sin sus marcadores es «no "
                "disponible» y no cuenta como cero. Las medias usan solo latidos incluidos con valor; cada media se "
                "acompaña de su n.", ""]
    evk = res.get("evocados_por_senal") or {}
    if evk:
        out += ["## Potenciales evocados", ""]
        for key, r in evk.items():
            c = r.get("config") or {}
            out.append(
                f"- Señal «{r.get('senal', '')}»: ventana de respuesta {c.get('win_start_ms', '?')}–"
                f"{c.get('win_end_ms', '?')} ms tras el evento; basal {c.get('baseline_mode', '?')} "
                f"({c.get('base_start_ms', '?')} a {c.get('base_end_ms', '?')} ms); duración por "
                f"{c.get('duration_method', '?')}. Picos relativos a la basal; áreas por trapecios en unidad·ms. "
                "Respuestas superpuestas: límites, duraciones y áreas no disponibles (no atribuibles a una sola "
                "respuesta).")
        out.append("")
    out += ["## Estadística", "",
            "Descriptiva por registro (media, DE, mediana y n). Los valores excluidos por el usuario constan con su "
            "motivo y no entran en los resúmenes. La revisión manual queda trazada (valor automático, valor nuevo, "
            "procedencia).", "",
            "## Limitaciones declaradas", "",
            "- Concordancia de la delimitación ECG humana evaluada con bases públicas (LUDB, QT Database); no cumple "
            "las tolerancias CSE y no constituye validación clínica.",
            "- Rata y ratón sin anotaciones de referencia: parámetros por especie sin validación externa.", ""]
    return "\n".join(out)


def provenance(project, anonymizer=None) -> dict:
    """Versión, configuración y huellas de los registros del proyecto (seudonimizados si se da un anonimizador)."""
    name = (lambda s: anonymizer.record(s)) if anonymizer is not None else (lambda s: s)
    recs = []
    for r in project.recordings:
        recs.append({"registro": name(r.name), "fs_hz": r.fs, "muestras": r.n_samples,
                     "sha256_origen": r.source.sha256,
                     "canales": [{"nombre": c.name, "unidad": c.unit, "funcion": c.role, "sha256": c.sha256}
                                 for c in r.channels]})
    cfgs = {}
    for key in ("ecg_por_registro", "evocados_por_senal"):
        for k, r in (project.results.get(key) or {}).items():
            cfgs[f"{key}:{len(cfgs) + 1}"] = {"senal": r.get("senal", ""), "config": r.get("config") or {}}
    return {"programa": build_record(), "registros": recs, "configuraciones": cfgs,
            "acciones_en_bitacora": len(project.log)}


def provenance_json(project, anonymizer=None) -> str:
    return json.dumps(provenance(project, anonymizer), ensure_ascii=False, indent=1, default=str)
