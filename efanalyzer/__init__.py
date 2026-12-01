"""Señalidor: analizador electrofisiológico desarrollado para el Laboratorio de Farmacia Clínica.

Software de investigación; no es un dispositivo médico ni una herramienta de diagnóstico.
El paquete interno conserva el nombre `efanalyzer` (y sus carpetas de configuración y caché)
por compatibilidad con los proyectos y la configuración de versiones anteriores.
Ver docs/LIMITACIONES.md.
"""

__version__ = "1.2.1"
APP_NAME = "Señalidor"
APP_SUBTITLE = "Analizador electrofisiológico desarrollado para el Laboratorio de Farmacia Clínica"
# S100 (sección 72): estado de publicación. No es «diagnóstico», ni «clínicamente validado», ni «certificado».
APP_RELEASE_STATE = "Research/Laboratory Release"
# Créditos de autoría indicados por el creador (M02). Son atribución, no aval institucional ni validación clínica.
# M03: grafía literal del mensaje del creador (sin tildes añadidas por suposición); confirmación pendiente de la
# grafía oficial de cada nombre y del título abreviado (ver CREDITOS.md).
APP_CREATOR = "Jose Antonio Espinosa Bolaños"
APP_LAB = "Laboratorio de Farmacia Clínica del Dr. Jose Gustavo Lopez y Lopez"
APP_REVIEWER = "M.C. Fausto Atonal Flores"
APP_CREDITS = ((("Creador", APP_CREATOR), ("Laboratorio", APP_LAB), ("Revisión del programa", APP_REVIEWER)))
APP_CREDITS_LINE = f"Creador: {APP_CREATOR} · {APP_LAB} · Revisión del programa: {APP_REVIEWER}"
APP_NOTICE = ("Software de investigación. No es un dispositivo médico ni una herramienta de diagnóstico clínico, "
              "y no está autorizado para uso clínico.")


def resource_path(name: str) -> str:
    """Ruta de un recurso del paquete (SVG del logotipo, etc.), también dentro del ejecutable."""
    import os
    import sys
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = os.path.join(base, "efanalyzer", "resources", name)
        if os.path.exists(p):
            return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", name)
