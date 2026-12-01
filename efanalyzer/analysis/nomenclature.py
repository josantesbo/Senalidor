"""Nombres y definiciones de las mediciones.

Cada medida tiene una clave interna estable (la que se guarda en el proyecto y encabeza las columnas
exportadas), un nombre morfológico, que describe la forma de la señal sin interpretarla y es el que se
muestra por defecto, y, solo en algunas, un nombre del protocolo del laboratorio, que se muestra si el
usuario lo elige. Los nombres del protocolo atribuyen un significado fisiológico (despolarización,
repolarización) que una señal extracelular no permite asegurar: por eso se marcan como tales.
"""
from __future__ import annotations

MODES = ("morfologica", "protocolo")
_mode = "morfologica"

# clave: (nombre morfológico, nombre del protocolo o None, definición operacional)
TERMS: dict[str, tuple[str, str | None, str]] = {
    # --- evocados
    "n_evento": ("Evento", None, "Número de orden del evento en el registro."),
    "t_evento_s": ("Tiempo del evento", None, "Instante del cruce de umbral (o del marcador) que define el evento."),
    "etiqueta_evento": ("Condición", None, "Etiqueta del evento: condición o intensidad asignada por el usuario o "
                        "por el análisis automático."),
    "estado_revision": ("Estado de revisión", None, "detectado automáticamente, pendiente, corregido, revisado, no "
                        "identificable o rechazado. «Revisado» es una decisión del usuario, no una validación."),
    "marcadores_corregidos": ("Marcadores corregidos", None, "Marcadores del latido corregidos o colocados a mano "
                              "(N05). Si hay alguno, el latido figura como «corregido» aunque sus intervalos sigan "
                              "pendientes por usar otro marcador asistido sin confirmar."),
    "latido_id": ("ID del latido", None, "Identificador interno del marcador R del latido. No cambia al guardar, al "
                  "reabrir ni al corregir otros latidos; el número de latido sí puede cambiar si se añade o quita un R."),
    "excluido": ("Excluido", None, "Motivo de la exclusión de los resúmenes (la fila se conserva)."),
    "basal": ("Basal", None, "Media de la señal en la ventana basal elegida (pre-evento o región)."),
    "de_basal": ("DE de la basal", None, "Desviación estándar de la señal en la ventana basal."),
    "pico_positivo": ("Pico positivo", None, "Máximo de (x − basal) en la ventana de respuesta."),
    "pico_negativo": ("Pico negativo", None, "Mínimo de (x − basal) en la ventana de respuesta."),
    "pico_a_pico": ("Amplitud pico a pico", "Amplitud global",
                    "Pico positivo − pico negativo (equivale a máximo − mínimo de la ventana)."),
    "latencia_pico_positivo": ("Tiempo hasta el pico positivo", None, "Desde el evento hasta el pico positivo."),
    "latencia_pico_negativo": ("Tiempo hasta el pico negativo", None, "Desde el evento hasta el pico negativo."),
    "duracion_entre_picos": ("Intervalo entre picos", None,
                             "Tiempo entre el pico positivo y el negativo; no es la duración de la respuesta."),
    "inicio_respuesta": ("Latencia de inicio", None,
                         "Desde el evento hasta el primer tramo que cumple el criterio de duración."),
    "fin_respuesta": ("Fin de la respuesta", None, "Desde el evento hasta el final del último tramo que cumple el "
                      "criterio (retorno a la basal según ese criterio)."),
    "duracion_respuesta": ("Duración de la respuesta", None, "Fin − inicio de la respuesta según el criterio elegido."),
    "duracion_fase_positiva": ("Duración de la fase positiva", None,
                               "Tramo contiguo alrededor del pico positivo con (x − basal) por encima del umbral "
                               "del criterio de duración."),
    "duracion_fase_negativa": ("Duración de la fase negativa", None,
                               "Tramo contiguo alrededor del pico negativo con −(x − basal) por encima del umbral "
                               "del criterio de duración."),
    "area_neta": ("Área neta", "Área bajo la curva", "Integral (trapecios) de x − basal entre inicio y fin de la "
                  "respuesta, con signo."),
    "area_absoluta": ("Área absoluta", None, "Integral de |x − basal| entre inicio y fin."),
    "area_positiva": ("Área positiva", None, "Integral de la parte positiva de x − basal entre inicio y fin."),
    "area_negativa": ("Área negativa", None, "Integral de la parte negativa de x − basal entre inicio y fin."),
    "relacion_senal_ruido": ("Relación señal/ruido", None, "Pico a pico / DE de la basal. Indicador de calidad."),
    "velocidad_despolarizacion": ("Pendiente máx. de ascenso", "Velocidad de despolarización (protocolo)",
                                  "Máximo de la pendiente por mínimos cuadrados en la ventana de respuesta."),
    "velocidad_repolarizacion": ("Pendiente máx. de descenso", "Velocidad de repolarización (protocolo)",
                                 "Mínimo de la pendiente por mínimos cuadrados en la ventana de respuesta."),
    "amplitud_max_menos_inicio": ("Máximo − valor inicial", None,
                                  "Máximo de la ventana menos su primer valor, sin restar basal."),
    "integral_ventana": ("Integral de la ventana", None, "Σ puntos × intervalo en la ventana (Integral del Data Pad)."),
    "integral_rel_minimo": ("Integral respecto al mínimo", None, "Σ (x − mínimo) × intervalo en la ventana."),
    "integral_rel_inicio": ("Integral respecto al inicio", None, "Σ (x − primer valor) × intervalo en la ventana."),
    "integral_rel_linea": ("Integral respecto a la recta", None,
                           "Σ (x − recta entre los extremos de la ventana) × intervalo."),
    # --- ECG
    "n": ("Latido", None, "Número de orden del latido."),
    "t_R": ("Tiempo de R", None, "Instante del pico R (máximo local refinado o marcador del usuario)."),
    "RR": ("Intervalo RR", None, "Tiempo desde el R anterior."),
    "FC": ("Frecuencia cardíaca", None, "60 000 / RR (ms)."),
    "QRS": ("Duración del QRS", None, "QRS_fin − QRS_inicio."),
    "PR_PQ": ("Intervalo PR/PQ", None, "QRS_inicio − P_inicio (intervalo, incluye la onda P)."),
    "segmento_PR_PQ": ("Segmento PR/PQ", None, "QRS_inicio − P_fin (segmento, sin la onda P)."),
    "QT": ("Intervalo QT", None, "T_fin − QRS_inicio."),
    "Tp_Te": ("Tp–Te", None, "T_fin − T_pico."),
    "TQ": ("Intervalo TQ", None, "QRS_inicio del latido siguiente − T_fin."),
    "perfil_especie": ("Especie del perfil de ECG", None,
                       "Especie cuyos parámetros base se usaron para medir (rata, raton, humano); la columna "
                       "«especie» es la de los metadatos del registro."),
    "QTc": ("QT corregido", None, "Solo con la fórmula elegida por el usuario; ninguna es universal."),
    # --- R1: índices de variabilidad. Los de RR (heredados, resumen ECG) incluyen RR atípicos y ectópicos; los de
    # NN (bloque HRV de U01) solo intervalos elegibles y pares contiguos. No son intercambiables.
    "rmssd_ms": ("RMSSD de todos los RR", None,
                 "Raíz de la media de los cuadrados de las diferencias entre RR consecutivos, con TODOS los RR "
                 "(incluidos atípicos y ectópicos; solo se excluyen RR ≤ 0). No es el RMSSD de NN (hoja ecg_hrv)."),
    "rr_de_ms": ("DE de todos los RR", None,
                 "Desviación estándar de todos los RR positivos (incluidos atípicos). No es SDNN (hoja ecg_hrv)."),
    "RMSSD_ms": ("RMSSD de NN", None,
                 "RMSSD solo con pares de intervalos NN contiguos (sin RR excluidos entre ellos); exige un mínimo de "
                 "pares. Ver hrv_version y politica_hrv."),
    "SDNN_ms": ("SDNN", None, "Desviación estándar muestral (n−1) de los NN elegibles; exige un mínimo de NN."),
    "AVNN_ms": ("NN medio (AVNN)", None, "Media de los NN elegibles."),
    "FC_media_NN_lpm": ("FC media de NN", None, "60 000 / AVNN, en latidos por minuto."),
    # --- regiones
    "inicio_s": ("Inicio", None, "Inicio de la región."),
    "fin_s": ("Fin", None, "Fin de la región."),
    "duracion": ("Duración", None, "Fin − inicio de la región."),
    "n_muestras": ("Muestras", None, "Número de muestras de la región."),
    "basal_restada": ("Basal restada", None, "Constante restada antes de calcular RMS y áreas."),
    "media": ("Media", None, "Media de la región."),
    "de": ("DE", None, "Desviación estándar de la región."),
    "rms": ("RMS", None, "Raíz cuadrática media de x − basal."),
    "maximo": ("Máximo", None, "Valor máximo."),
    "minimo": ("Mínimo", None, "Valor mínimo."),
    "t_maximo": ("Tiempo del máximo", None, "Instante del máximo."),
    "t_minimo": ("Tiempo del mínimo", None, "Instante del mínimo."),
    "t_maximo_rel": ("Tiempo del máximo desde el inicio", None, "Instante del máximo menos el inicio del extracto (ms)."),
    "t_minimo_rel": ("Tiempo del mínimo desde el inicio", None, "Instante del mínimo menos el inicio del extracto (ms)."),
    "valor_final": ("Valor final", None, "Último valor del extracto; en un canal integral, la integral acumulada."),
    "RMSSD": ("RMSSD", None, "Raíz de la media de las diferencias al cuadrado entre intervalos RR consecutivos."),
    # --- E110 (rediseño, fase A): columnas que se mostraban con su clave interna
    "marcadores_copiados": ("Marcadores copiados del promedio", None, "Marcadores del latido con la posición copiada "
                            "de la plantilla, sin ajuste a ese latido (N06)."),
    "confianza_latido": ("Confianza del latido", None, "0 a 1. Combina la calidad del tramo, el parecido con la "
                         "plantilla, la confirmación por un segundo detector, el RR y la amplitud. Ayuda a revisar; no "
                         "es una probabilidad de acierto."),
    "clase_latido": ("Clase del latido", None, "Correcto probable, dudoso, posible falso positivo, posible latido "
                     "perdido o posible R desplazado."),
    "calidad_tramo": ("Calidad del tramo", None, "Calidad de la ventana que contiene el latido: buena, aceptable, "
                      "deficiente o no evaluable."),
    "n_pulso": ("Pulso", None, "Número de orden del pulso."),
    "t_pie_s": ("Pie del pulso", None, "Inicio de la subida: tangente en la pendiente máxima cruzada con la "
                "horizontal del mínimo anterior."),
    "t_sistolica_s": ("Tiempo de la PAS", None, "Instante del máximo del pulso."),
    "PAS": ("PAS", None, "Máximo de la onda entre un pie y el siguiente (señal suavizada)."),
    "PAD": ("PAD", None, "Mínimo justo antes de la subida (diastólica final)."),
    "PAM": ("PAM", None, "Media de la onda dentro del pulso (integral / duración), no PAD + PP/3."),
    "PP": ("Presión de pulso", None, "PAS − PAD."),
    "IBI": ("Intervalo entre pulsos", None, "Tiempo entre pies consecutivos."),
    "FC_pulso": ("Frecuencia de pulso", None, "60 000 / intervalo entre pulsos (ms)."),
    "t_subida": ("Tiempo de subida", None, "Del pie a la PAS."),
    "t_descenso": ("Tiempo de descenso", None, "De la PAS al pie siguiente."),
    "dPdt_max": ("dP/dt máximo", None, "Pendiente máxima de la subida (señal suavizada); sin validación propia."),
    "dPdt_min": ("dP/dt mínimo", None, "Pendiente mínima del descenso (señal suavizada); sin validación propia."),
    "area": ("Área del pulso", None, "Área de la onda sobre la PAD del pulso."),
    "calidad_pulso": ("Calidad del pulso", None, "Aceptable, requiere revisión o no evaluable, con su motivo."),
    "correlacion_plantilla": ("Parecido con el pulso mediano", None, "Correlación con la plantilla de pulsos del "
                              "registro; por debajo del umbral, requiere revisión."),
}


def set_mode(mode: str):
    global _mode
    if mode not in MODES:
        raise ValueError(f"Nomenclatura desconocida: {mode}")
    _mode = mode


def mode() -> str:
    return _mode


def display_name(key: str, mode_: str | None = None) -> str:
    """Nombre visible de una clave; las claves sin entrada se muestran tal cual."""
    m = mode_ or _mode
    t = TERMS.get(key)
    if t is None:
        return key
    morph, proto, _ = t
    return proto if (m == "protocolo" and proto) else morph


def definition(key: str) -> str:
    t = TERMS.get(key)
    return t[2] if t else ""


def dictionary_rows(keys) -> list[list[str]]:
    """Filas [clave, nombre morfológico, nombre del protocolo, definición] para las exportaciones."""
    rows = []
    for k in keys:
        if k in TERMS:
            morph, proto, d = TERMS[k]
            rows.append([k, morph, proto or "", d])
    return rows
