"""Plantilla Excel para que el médico registre mediciones manuales de ECG sin programar (P0-03).

uso: python tools/plantilla_medico.py salida.xlsx [--latidos-por-registro 10]

Hojas:
  instrucciones  qué medir, unidades, cómo marcar lo no medible; no escribir nombres ni datos personales
  mediciones     una fila por latido; columnas del formato común de efanalyzer/validation/concordance.py, con listas
                 desplegables (estado, confianza) y validación numérica (puntos en s, intervalos en ms)
  adquisicion    condiciones de registro y derivación de cada registro (equipo, fs, filtros, especie,
                 condición, conjunto piloto/validación, huella SHA-256 del original); sin datos personales
  latidos        (opcional) latidos preseleccionados por tiempo antes de ver resultados automáticos
La herramienta de concordancia lee el .xlsx directamente (hoja «mediciones»).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from efanalyzer.validation import concordance as C  # noqa: E402

ACQ_COLUMNS = ["registro", "sujeto", "derivacion", "equipo", "software_adquisicion", "fs_hz", "resolucion",
               "filtro_hardware", "filtro_software", "especie", "condicion_experimental", "fecha_registro",
               "duracion_min", "posicion_electrodos", "calidad_observada", "conjunto", "sha256_original", "notas"]

HELP = {
    "registro": "Seudónimo del registro (p. ej. ECG-V01). Nunca el nombre del paciente.",
    "sujeto": "OBLIGATORIO. Seudónimo del sujeto (p. ej. S01), escrito siempre igual. Varios registros del mismo "
              "sujeto llevan el mismo; un registro pertenece a un solo sujeto.",
    "canal": "OBLIGATORIO. Derivación exacta (p. ej. II). Cada derivación se analiza por separado.",
    "condicion": "OBLIGATORIO. Condición experimental del latido (p. ej. basal, valsalva), del cuaderno o de la "
                 "hoja «latidos»; si solo hay una, escríbala igualmente (p. ej. basal). Cada condición se analiza "
                 "por separado.",
    "conjunto": "OBLIGATORIO. piloto / validacion / desarrollo, según la partición registrada. No mezcle conjuntos.",
    "evaluador": "Sus iniciales o código de evaluador (p. ej. M1).",
    "sesion": "1 en la primera medición; 2 si repite el mismo latido otro día.",
    "latido": "Número de latido de la hoja «latidos».",
    "t_R_s": "Tiempo del pico R en segundos (solo para localizar el latido; basta con ±20 ms).",
    "estado": "medido / no_medible (todo el latido) / ambiguo.",
    "P_inicio_s": "Inicio de la onda P, en segundos.",
    "QRS_inicio_s": "Inicio del QRS (Q o R), en segundos.",
    "QRS_fin_s": "Fin del QRS (punto J), en segundos.",
    "T_pico_s": "Pico (o nadir) de la onda T, en segundos.",
    "T_fin_s": "Fin de la onda T, en segundos (indique el método en la hoja «instrucciones»).",
    "QRS_inicio_siguiente_s": "Inicio del QRS del latido REAL inmediatamente siguiente (aunque no esté en la hoja "
                              "«latidos»), en segundos. Con T_fin_s da TQ. En el piloto inicial se prefiere TQ_ms "
                              "directo: la herramienta no puede comprobar que sea el latido inmediatamente siguiente.",
    "RR_ms": "R de este latido − R del anterior, en milisegundos.",
    "PR_ms": "Si mide el intervalo directamente: PR en ms. Si ya puso los puntos, déjelo vacío.",
    "QRS_ms": "Si mide el intervalo directamente: QRS en ms.",
    "QT_ms": "Si mide el intervalo directamente: QT en ms.",
    "TQ_ms": "Si mide el intervalo directamente: fin de T de este latido → inicio del QRS del latido real "
             "inmediatamente siguiente, en ms. Puede ser negativo si el fin de T queda después de ese QRS (se "
             "revisará). Si también da los puntos, deben coincidir.",
    "TpTe_ms": "Si mide el intervalo directamente: pico de T → fin de T, en ms.",
    "confianza": "alta / media / baja.",
    "notas": "Motivo de no medible o ambiguo, artefacto, morfología. Sin datos personales.",
}

INSTRUCTIONS = [
    "Mediciones manuales de ECG para comparar con Señalidor (estudio piloto; protocolo PROTOCOLO_CONCORDANCIA_PILOTO.md).",
    "",
    "1. No escriba nombres, fechas de nacimiento ni otros datos personales. Use solo los seudónimos asignados.",
    "2. Mida los latidos de la hoja «latidos» (elegidos antes de ver los resultados automáticos). No mire la salida de "
    "Señalidor antes de terminar.",
    "3. Una fila por latido. Puntos en SEGUNDOS (columnas que terminan en _s); intervalos en MILISEGUNDOS (_ms).",
    "4. Puede dar los puntos, los intervalos o ambos. Si da puntos, el programa calcula los intervalos.",
    "5. Celda vacía = no medido. Escriba NM si ese punto o intervalo no se puede medir en ese latido.",
    "6. estado = no_medible si no puede medir nada del latido; ambiguo si duda de qué latido es o de su morfología.",
    "7. Fin de T: indique aquí el método que usa (tangente, umbral visual, otro): ______________________",
    "8. Derivación (canal), sujeto, condición y conjunto son obligatorios en cada fila. La derivación es la indicada "
    "en la hoja «latidos»; no la cambie sin anotarlo. Si solo hay una condición, escríbala igualmente (p. ej. basal).",
    "8b. TQ = inicio del QRS del latido REAL siguiente − fin de T de este latido. En el piloto inicial, mida TQ "
    "directamente en TQ_ms. Nunca use el siguiente latido seleccionado si hay latidos entre medias.",
    "9. Para la repetición (sesión 2), mida los mismos latidos días después sin mirar la sesión 1.",
    "10. Guarde el archivo con su código de evaluador y la fecha; no lo envíe por correo ni lo suba a servicios "
    "externos sin autorización.",
]


def write(path: str, n_beats: int = 10) -> str:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook()
    ins = wb.active
    ins.title = "instrucciones"
    for i, line in enumerate(INSTRUCTIONS, start=1):
        ins.cell(i, 1, line).alignment = Alignment(wrap_text=True)
    ins.column_dimensions["A"].width = 120
    ins.cell(len(INSTRUCTIONS) + 2, 1, "Columnas de la hoja «mediciones»:").font = Font(bold=True)
    for j, c in enumerate(C.COLUMNS):
        ins.cell(len(INSTRUCTIONS) + 3 + j, 1, f"{c}: {HELP[c]}")
    ws = wb.create_sheet("mediciones")
    head = PatternFill("solid", fgColor="DDE7F3")
    for j, c in enumerate(C.COLUMNS, start=1):
        cell = ws.cell(1, j, c)
        cell.font, cell.fill = Font(bold=True), head
        ws.column_dimensions[cell.column_letter].width = max(10, len(c) + 2)
    ws.freeze_panes = "A2"
    last = 2 + 2000
    col = {c: openpyxl.utils.get_column_letter(j) for j, c in enumerate(C.COLUMNS, start=1)}
    dv_estado = DataValidation(type="list", formula1='"medido,no_medible,ambiguo"', allow_blank=True)
    dv_conf = DataValidation(type="list", formula1='"alta,media,baja"', allow_blank=True)
    ws.add_data_validation(dv_estado)
    ws.add_data_validation(dv_conf)
    dv_estado.add(f"{col['estado']}2:{col['estado']}{last}")
    dv_conf.add(f"{col['confianza']}2:{col['confianza']}{last}")
    # una regla por columna: número o «NM». Intervalos en ms con los mismos límites que la herramienta
    # (C.LIMITS_MS; TQ admite negativos, que se revisan); puntos en s (P0-05)
    for c in [p + "_s" for p in C.POINTS] + [C.NEXT_QRS + "_s", "t_R_s"] + [k + "_ms" for k in C.INTERVALS]:
        x = f"{col[c]}2"
        if c.endswith("_ms"):
            lo, hi = C.LIMITS_MS[c[:-3]]
            f1 = f'OR(AND(ISNUMBER({x}),{x}>={lo:g},{x}<={hi:g}),{x}="NM")'
            msg = f"Milisegundos ({lo:g} a {hi:g}) o NM"
        else:
            f1, msg = f'OR(ISNUMBER({x}),{x}="NM")', "Segundos (número) o NM"
        dv = DataValidation(type="custom", formula1=f1, allow_blank=True, error=msg, errorTitle="Valor no válido",
                            showErrorMessage=True)
        ws.add_data_validation(dv)
        dv.add(f"{col[c]}2:{col[c]}{last}")
    adq = wb.create_sheet("adquisicion")  # P0-04: condiciones y derivaciones de cada registro
    for j, c in enumerate(ACQ_COLUMNS, start=1):
        cell = adq.cell(1, j, c)
        cell.font, cell.fill = Font(bold=True), head
        adq.column_dimensions[cell.column_letter].width = max(12, len(c) + 2)
    adq.cell(2, 1, "(una fila por registro y derivación; sin nombres, fechas de nacimiento ni otros datos personales)")
    lat = wb.create_sheet("latidos")
    for j, c in enumerate(["registro", "sujeto", "canal", "latido", "t_R_aprox_s", "motivo_de_seleccion"], start=1):
        lat.cell(1, j, c).font = Font(bold=True)
    lat.cell(2, 1, f"(la rellena el coordinador antes del estudio: {n_beats} latidos por registro, elegidos por tiempo)")
    wb.save(path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("salida")
    ap.add_argument("--latidos-por-registro", type=int, default=10)
    a = ap.parse_args()
    print("plantilla:", write(a.salida, a.latidos_por_registro))
