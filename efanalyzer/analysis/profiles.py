"""Perfiles de análisis reutilizables.

Un perfil guarda cómo se analiza un tipo de señal: tipo, especie, unidades esperadas, filtros
recomendados (lista de operaciones; vacía por defecto), parámetros de detección, criterios de duración,
línea basal, áreas, reglas de calidad y variables exportadas, más la configuración de los paneles.
Lleva versión y procedencia (autor, fecha, origen, versión del programa) y una huella SHA-256 de su
contenido que queda en la bitácora del proyecto al aplicarlo.

Los perfiles integrados recogen los valores por defecto del programa: no son ajustes óptimos ni
validados para ninguna preparación. Cada uno lo dice en sus advertencias.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re

from .. import __version__
from ..core.model import now_iso
from .ecg import QTC_DEFAULT, ECGConfig
from .evoked import EvokedConfig
from .quality import QCConfig

FORMAT = "senalidor-perfil"
FORMAT_VERSION = 1
SIGNAL_TYPES = ("respuesta_evocada", "ecg", "exploratoria")
WORKSPACE_OF = {"respuesta_evocada": "evocados", "ecg": "ecg", "exploratoria": "exploracion"}


class ProfileError(ValueError):
    pass


def _evoked_panel_state(c: EvokedConfig) -> dict:
    return {"w0": c.win_start_ms, "w1": c.win_end_ms, "bmode": c.baseline_mode, "b0": c.base_start_ms,
            "b1": c.base_end_ms, "dmethod": c.duration_method, "ksd": c.k_sd, "pct": c.pct_peak,
            "minrun": c.min_run_ms, "noisek": c.noise_k, "slopew": c.slope_window}


def _ecg_panel_state(c: ECGConfig) -> dict:
    return {"preset": c.preset, "low": c.low_hz, "high": c.high_hz, "refr": c.refractory_s * 1000.0,
            "pol": c.polarity, "rel": c.rel_threshold, "outl": c.rr_outlier_pct, "slope": c.slope_frac,
            "qtc": QTC_DEFAULT.get(c.preset, "ninguna"), "ppol": "auto",
            # «» = método base de la especie para el fin de T y el inicio de P (trapecio en humano). Sin esta clave
            # el panel lo trataba como un estado anterior a 0.6.0 y ponía la tangente (DEF-N06-01; perfiles v3).
            "fidm": ""}


def _base(name, tipo, descripcion, especie="", unidades="", advertencias=()) -> dict:
    return {"formato": FORMAT, "version_formato": FORMAT_VERSION, "nombre": name, "version": "1",
            "descripcion": descripcion, "tipo_senal": tipo, "especie": especie, "unidades_esperadas": unidades,
            "procedencia": {"origen": "integrado", "autor": "Señalidor", "creado": "2026-10-23",
                            "version_programa": __version__},
            "filtros": [], "deteccion": {}, "criterios_duracion": {}, "linea_basal": {}, "areas": {},
            "calidad": QCConfig().to_dict(), "variables_exportadas": [], "paneles": {},
            "advertencias": list(advertencias)}


def builtin_profiles() -> list[dict]:
    ev = EvokedConfig()
    p1 = _base("Respuesta evocada configurable", "respuesta_evocada",
               "Potenciales compuestos evocados por estímulo. Tipo de respuesta: no determinada.",
               unidades="mV", advertencias=[
                   "Valores por defecto del programa, no optimizados para ninguna preparación: ajuste ventanas, "
                   "basal y criterio de duración a su protocolo.",
                   "No se aplica ningún filtro. Un pasa bajos de 30–45 Hz redujo más de un 90 % la amplitud de "
                   "respuestas reales de ≈ 1,5 ms.",
                   "El tipo de respuesta (CNAP, CMAP u otra) no se deduce de la señal: documéntelo en los "
                   "metadatos del registro."])
    p1["deteccion"] = {"canal": "estímulo o respuesta, a elegir", "direccion": "subida", "tiempo_muerto_s": 0.01,
                       "umbral": "a fijar sobre el registro"}
    p1["criterios_duracion"] = {"metodo": ev.duration_method, "k_de": ev.k_sd, "porcentaje_pico": ev.pct_peak,
                                "tramo_minimo_ms": ev.min_run_ms}
    p1["linea_basal"] = {"modo": ev.baseline_mode, "inicio_ms": ev.base_start_ms, "fin_ms": ev.base_end_ms}
    p1["areas"] = {"regla": "trapecios", "limites": "inicio y fin de la respuesta", "respecto_a": "basal"}
    p1["variables_exportadas"] = ["pico_positivo", "pico_negativo", "pico_a_pico", "latencia_pico_positivo",
                                  "latencia_pico_negativo", "inicio_respuesta", "duracion_respuesta",
                                  "duracion_entre_picos", "area_neta", "area_absoluta", "area_positiva",
                                  "area_negativa", "relacion_senal_ruido"]
    p1["paneles"] = {"evocados": _evoked_panel_state(ev)}

    ec = ECGConfig.from_preset("rata")
    p2 = _base("ECG de rata, una derivación", "ecg",
               "ECG experimental de rata con una derivación: R, RR, FC; P, QRS y T asistidos o desde el promedio.",
               especie="rata", unidades="mV", advertencias=[
                   "Preajuste genérico de detección de R para rata; no validado con un conjunto de registros.",
                   "P, QRS y T asistidos quedan siempre pendientes de revisión. En el ECG real evaluado en N02 el "
                   "inicio de P y el del QRS formaron dos grupos de posiciones: revise o fíjelos sobre el promedio.",
                   "Sin corrección de QT: ninguna fórmula está verificada para rata.",
                   "La morfología del ECG de rata (onda J, T fusionada) no es la humana."])
    p2["deteccion"] = {"banda_hz": [ec.low_hz, ec.high_hz], "refractario_s": ec.refractory_s,
                       "umbral_relativo": ec.rel_threshold, "polaridad": ec.polarity}
    p2["criterios_duracion"] = {"qrs": f"pendiente < {ec.slope_frac:g}·máx durante {ec.sustain_s * 1000:g} ms",
                                "fin_T": "tangente de máxima pendiente ∩ basal", "qtc": "ninguna"}
    p2["linea_basal"] = {"T": "mediana de los 10 ms previos al QRS", "P": "mediana de los 10 ms previos a la ventana"}
    p2["variables_exportadas"] = ["t_R", "RR", "FC", "QRS", "PR_PQ", "segmento_PR_PQ", "QT", "Tp_Te", "TQ"]
    p2["paneles"] = {"ecg": _ecg_panel_state(ec)}
    _ecg_science(p2, "rata", [
        "Konopelski P, Ufnal M. Electrocardiography in rats: a comparison to human. Physiol Res 2016;65:717-725. "
        "doi:10.33549/physiolres.933270"],
        ["Sin valores normativos en el programa: dependen de cepa, edad, anestesia, sujeción y derivación.",
         "El fin de T y el QT de rata no tienen un criterio de delimitación consensuado."])

    hu = ECGConfig.from_preset("humano")
    p4 = _base("ECG humano — investigación", "ecg",
               "ECG humano de adulto para investigación, con una o varias derivaciones identificadas: R, RR, FC, "
               "P, QRS, T, PR, segmento PR, QRS, QT, QTc (fórmula elegida), Tp–Te y TQ.",
               especie="humano", unidades="mV", advertencias=[
                   "Herramienta de investigación: no emite diagnósticos ni sustituye la lectura clínica. Las "
                   "mediciones humanas requieren validación independiente antes de cualquier uso clínico.",
                   "Con una sola derivación los resultados son de esa derivación, no los globales de un ECG de 12 "
                   "derivaciones. El programa no reconstruye derivaciones no registradas.",
                   "Ninguna corrección de QT es universalmente óptima: se registra la fórmula elegida.",
                   "Solo adultos. Los perfiles pediátricos requieren metodología y referencias propias.",
                   "Evite datos personales en nombres de archivo y metadatos; use códigos de estudio (seudónimos)."])
    p4["deteccion"] = {"banda_hz": [hu.low_hz, hu.high_hz], "refractario_s": hu.refractory_s,
                       "umbral_relativo": hu.rel_threshold, "polaridad": hu.polarity}
    p4["criterios_duracion"] = {"qrs": f"pendiente < {hu.slope_frac:g}·máx durante {hu.sustain_s * 1000:g} ms",
                                "fin_T": "trapecio: máxima área tras la máxima pendiente (Vázquez-Seisdedos 2011)",
                                "qtc": "Fridericia por defecto (a elegir: Bazett, Fridericia, Framingham o Hodges)"}
    p4["linea_basal"] = p2["linea_basal"]
    p4["variables_exportadas"] = p2["variables_exportadas"] + ["QTc"]
    p4["paneles"] = {"ecg": _ecg_panel_state(hu)}
    _ecg_science(p4, "humano", [
        "Kligfield P et al. Recommendations for the standardization and interpretation of the electrocardiogram. "
        "Part I. Circulation 2007;115:1306-1324",
        "Rautaharju PM, Surawicz B, Gettes LS. AHA/ACCF/HRS Recommendations… Part IV: the ST segment, T and U waves, "
        "and the QT interval. Circulation 2009;119:e241-e250",
        "Bazett HC. Heart 1920;7:353-370 · Fridericia LS. Acta Med Scand 1920;53:469-486 · Sagie A et al. "
        "Am J Cardiol 1992;70:797-801 · Hodges M et al. J Am Coll Cardiol 1983;1:694",
        "Vázquez-Seisdedos CR, Neto JE, Marañón Reyes EJ, Klautau A, Limão de Oliveira RC. New approach for T-wave "
        "end detection on electrocardiogram: performance in noisy conditions. Biomed Eng Online 2011;10:77",
        "Laguna P et al. A database for evaluation of algorithms for measurement of QT and other waveform intervals "
        "in the ECG. Computers in Cardiology 1997;24:673-676 (PhysioNet QT Database)"],
        ["Los intervalos de referencia de adultos (p. ej. los umbrales de QTc de Rautaharju 2009) se definieron "
         "con ECG de 12 derivaciones en reposo y ritmo sinusal, y dependen de edad y sexo: el programa no los "
         "aplica para clasificar valores.",
         "Fin de T e inicio de P por el método del trapecio (desde 0.6.0; antes, la tangente). Otros métodos dan "
         "valores distintos; el elegido se registra con cada resultado.",
         "Concordancia con las marcas manuales de la PhysioNet QT Database (docs/VALIDACION_ECG_N05.md): ningún "
         "punto cumple las tolerancias CSE latido a latido; QT con sesgo de −9 a −1 ms y error absoluto mediano "
         "de 20 ms en registros no usados para elegir parámetros. No es una validación clínica."])

    mo = ECGConfig.from_preset("raton")
    p5 = _base("ECG de ratón, una derivación", "ecg",
               "ECG experimental de ratón: R, RR, FC; P, QRS y T asistidos o desde el promedio.",
               especie="raton", unidades="mV", advertencias=[
                   "Preajuste genérico de detección para ratón; no validado con un conjunto de registros.",
                   "Ratón y rata tienen frecuencias e intervalos distintos: no use este perfil para rata.",
                   "En el ratón la onda J y la repolarización temprana dificultan definir el fin del QRS y de T.",
                   "QTc: Mitchell (propuesta para ratón) está disponible, con su validez cuestionada."])
    p5["deteccion"] = {"banda_hz": [mo.low_hz, mo.high_hz], "refractario_s": mo.refractory_s,
                       "umbral_relativo": mo.rel_threshold, "polaridad": mo.polarity}
    p5["criterios_duracion"] = dict(p2["criterios_duracion"], qrs=f"pendiente < {mo.slope_frac:g}·máx durante "
                                    f"{mo.sustain_s * 1000:g} ms")
    p5["linea_basal"] = p2["linea_basal"]
    p5["variables_exportadas"] = list(p2["variables_exportadas"])
    p5["paneles"] = {"ecg": _ecg_panel_state(mo)}
    _ecg_science(p5, "raton", [
        "Boukens BJ, Rivaud MR, Rentschler S, Coronel R. Misinterpretation of the mouse ECG: 'musing the waves of "
        "Mus musculus'. J Physiol 2014;592:4613-4626. doi:10.1113/jphysiol.2014.279380",
        "Mitchell GF, Jeron A, Koren G. Am J Physiol 1998;274:H747-H751"],
        ["Sin valores normativos en el programa: dependen de cepa, edad, anestesia y derivación."])

    p3 = _base("Análisis exploratorio sin clasificación", "exploratoria",
               "Revisión de registros sin clasificar la señal: cursores A/B, regiones y marcadores.",
               advertencias=["No se detectan eventos ni se clasifica la señal.",
                             "Las mediciones de región (media, DE, RMS, áreas) no restan basal salvo que se elija."])
    p3["areas"] = {"regla": "trapecios", "limites": "región seleccionada", "respecto_a": "basal elegida o cero"}
    p3["variables_exportadas"] = ["media", "de", "rms", "maximo", "minimo", "pico_a_pico", "area_neta",
                                  "area_absoluta", "area_positiva", "area_negativa"]
    p3["paneles"] = {"regiones": {"base": "ninguna"}}
    return [p1, p2, p5, p4, p3]


def _ecg_science(p: dict, preset: str, refs: list, limits: list) -> None:
    """Campos científicos de un perfil de ECG (N04): métodos, parámetros, referencias, limitaciones, estado."""
    from .ecg import P_ONSET_METHOD, T_END_METHOD, TQ_METHOD, species_defaults
    p["version"] = "3"  # 3 (N06): el estado del panel lleva el método de fin de T e inicio de P («fidm»)
    p["metodos"] = {
        "R": "pasa banda + umbral relativo al p99,5 + refractario; refinado sobre la señal original",
        "QRS": "pendiente baja sostenida (asistido, pendiente de revisión)",
        "T": ("pico = máx |x − basal|; fin = " + ("máxima área del trapecio tras la máxima pendiente"
              if T_END_METHOD.get(preset) == "trapecio" else "tangente de máxima pendiente ∩ basal") + " (asistido)"),
        "P": ("inicio = " + ("máxima área del trapecio antes de la máxima pendiente de la rama ascendente"
              if P_ONSET_METHOD.get(preset) == "trapecio" else "tangente de máxima pendiente de la rama ascendente ∩ basal")
              + " (asistido)"),
        "TQ": TQ_METHOD,
    }
    p["parametros_especie"] = species_defaults(preset)
    p["unidades"] = {"tiempos": "s", "intervalos": "ms", "FC": "lpm", "amplitud": "unidad del canal"}
    p["referencias"] = list(refs)
    p["limitaciones"] = list(limits)
    p["estado_validacion"] = ("prueba sintética; concordancia (nivel A) con la PhysioNet QT Database, que no cumple "
                              "las tolerancias CSE; sin validación experimental ni clínica" if preset == "humano" else
                              "prueba sintética; sin validación experimental ni clínica en esta especie")


def fingerprint(profile: dict) -> str:
    body = {k: v for k, v in profile.items() if k != "huella"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def validate(profile: dict) -> dict:
    """Comprueba la estructura y devuelve una copia normalizada; lanza ProfileError si no es válida."""
    if not isinstance(profile, dict) or profile.get("formato") != FORMAT:
        raise ProfileError("El archivo no es un perfil de análisis de Señalidor.")
    if int(profile.get("version_formato", 0)) > FORMAT_VERSION:
        raise ProfileError("El perfil es de una versión más nueva del programa.")
    if not str(profile.get("nombre", "")).strip():
        raise ProfileError("El perfil no tiene nombre.")
    if profile.get("tipo_senal") not in SIGNAL_TYPES:
        raise ProfileError(f"Tipo de señal desconocido: {profile.get('tipo_senal')!r}.")
    from ..dsp.transforms import OPERATIONS
    for op in profile.get("filtros", []):
        if not isinstance(op, dict) or op.get("tipo") not in OPERATIONS:
            raise ProfileError(f"Filtro u operación desconocida en el perfil: {op!r}.")
    p = copy.deepcopy(profile)
    for k, v in _base("", "exploratoria", "").items():
        p.setdefault(k, copy.deepcopy(v))
    return p


def profiles_dir() -> str:
    base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "efanalyzer", "perfiles")
    os.makedirs(base, exist_ok=True)
    return base


def _slug(name: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE).strip("_")
    return s[:60] or "perfil"


def save_user_profile(profile: dict, directory: str | None = None) -> str:
    p = validate(profile)
    p["procedencia"] = dict(p.get("procedencia") or {}, origen="usuario",
                            version_programa=__version__, guardado=now_iso())
    p["huella"] = fingerprint(p)
    d = directory or profiles_dir()
    path = os.path.join(d, _slug(p["nombre"]) + ".json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def load_profile(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        p = validate(json.load(fh))
    if p.get("huella") and p["huella"] != fingerprint(p):
        p.setdefault("advertencias", []).append("La huella del archivo no coincide con su contenido: el perfil se "
                                               "modificó fuera del programa.")
    p["_ruta"] = path
    return p


def user_profiles(directory: str | None = None) -> list[dict]:
    d = directory or profiles_dir()
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            try:
                out.append(load_profile(os.path.join(d, f)))
            except (OSError, ValueError):
                continue
    return out


def from_panels(name: str, tipo: str, panels: dict, descripcion: str = "", autor: str = "", especie: str = "",
                unidades: str = "") -> dict:
    """Perfil de usuario a partir del estado de los paneles (los canales elegidos no se guardan)."""
    p = _base(name, tipo, descripcion, especie, unidades)
    p["procedencia"] = {"origen": "usuario", "autor": autor, "creado": now_iso(), "version_programa": __version__}
    p["paneles"] = {k: {kk: vv for kk, vv in (v or {}).items() if kk not in ("sig", "det_chan")}
                    for k, v in panels.items()}
    ev = p["paneles"].get("evocados") or {}
    if ev:
        p["criterios_duracion"] = {"metodo": ev.get("dmethod"), "k_de": ev.get("ksd"), "porcentaje_pico": ev.get("pct"),
                                   "tramo_minimo_ms": ev.get("minrun")}
        p["linea_basal"] = {"modo": ev.get("bmode"), "inicio_ms": ev.get("b0"), "fin_ms": ev.get("b1")}
    ec = p["paneles"].get("ecg") or {}
    if ec:
        p["deteccion"] = {"preajuste": ec.get("preset"), "banda_hz": [ec.get("low"), ec.get("high")],
                          "refractario_ms": ec.get("refr"), "polaridad": ec.get("pol")}
    p["advertencias"] = ["Perfil creado por el usuario a partir de la configuración de los paneles."]
    return p

