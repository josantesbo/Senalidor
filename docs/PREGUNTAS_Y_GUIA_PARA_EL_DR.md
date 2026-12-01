# Preguntas y guía para el Dr.

Señalidor 1.0.0 es una versión de investigación y laboratorio (Research/Laboratory Release). Sus cálculos están
verificados con señales sintéticas, con bases públicas (QT Database, MIT-BIH Noise Stress Test Database y presión de
ratas Dahl de PhysioNet) y celda a celda frente a la versión anterior, pero **no con registros del laboratorio**. Ese
paso necesita su criterio: esta guía dice qué revisar, qué comparar, qué decidir antes y cómo informar lo que no
cuadre.

## 1. Preguntas pendientes (sin respuesta inventada)

El programa las muestra como pendientes en la sección «Notas» del informe completo.

| Pregunta | Por qué importa |
|---|---|
| Unidad de «FC 0,9» en la hoja del laboratorio: ¿Hz o lpm? | 0,9 Hz son 54 lpm; 0,9 lpm no es fisiológico. El programa usa lpm (60 000 / RR en ms) y no convierte nada del laboratorio por suposición |
| ¿Qué es el segundo «QT» de la hoja? | Puede ser QTc, QT de otra derivación o una segunda medición; según cuál sea, se compara con una columna distinta |
| Definición de Tp-Te que usa el laboratorio | El programa mide del pico al final de T; si el laboratorio mide otra cosa, la comparación no es válida |
| Definición de QRS | El programa usa inicio y fin del QRS por pendiente (10 % de la máxima local) |
| Definición de TQ | El programa usa del final de T de un latido al inicio del QRS siguiente |
| Derivación utilizada | La detección y los intervalos dependen de la derivación; en roedores, sobre todo |
| Criterios de aceptación de la comparación manual frente a programa | Deben fijarse antes de comparar (sección 4) |

Decisiones científicas que también quedan abiertas:

- **Inicio de P con ruido (A4).** El delineador puede situarlo lejos (peor caso sintético 67 ms frente a 20 ms de
  tolerancia). ¿Se informa PR solo tras revisión manual, o se excluye PR en registros con calidad Deficiente?
- **QTc en roedores.** Por defecto no se calcula. ¿El laboratorio usa alguna corrección (por ejemplo, Mitchell en
  ratón) y con qué justificación?
- **Umbrales NNx.** Por defecto: rata NN5 y NN10; ratón NN5 y NN6. ¿Coinciden con los del laboratorio?
- **Presión arterial.** ¿Qué medidas importan (PAS, PAD, PAM, FC de pulso, dP/dt)? ¿Telemetría o catéter? ¿En qué
  unidad exporta LabChart los canales de presión?
- **Latidos dudosos en tramos Deficientes.** Con ruido real, algunos RR erróneos de ventanas Deficientes salen como
  automáticos con confianza moderada (`SEÑALIDOR_VALIDACION.md`, sección 3). ¿Prefiere que pasen a REQUIERE REVISIÓN
  aunque eso aumente el trabajo de revisión?

## 2. Qué revisar en cada registro

1. **Especie y derivación** en la barra de contexto. La especie cambia parámetros y umbrales.
2. **Calidad del registro** (Buena, Aceptable, Deficiente, No evaluable) y su motivo. Con Deficiente, revise los
   tramos señalados antes de usar cualquier resumen.
3. **Estados** de la tabla: AUT (sin revisar, no validado), REQ (revíselo), N/E y N/D (sin valor, nunca cero), REV
   y COR (revisado o corregido por una persona).
4. **Marcadores** sobre la onda: Bandeja de revisión (Ctrl+Shift+D) y vista detallada (Ctrl+D).
5. **Presión:** la unidad (nunca se supone mmHg) y el tipo, arterial o ventricular.

## 3. Qué comparar

- **Unidad experimental: el animal (o la persona).** Varios registros del mismo animal no son independientes, y los
  latidos tampoco. El programa calcula por sujeto y usa Bland y Altman para medidas repetidas cuando un sujeto tiene
  varios registros.
- **Al menos 5 sujetos por especie**; con menos, los límites de acuerdo salen como orientativos.
- **Mismo tramo y mismos latidos.** Indique en la medición manual el registro (ID que muestra el programa), el tramo
  de tiempo y la derivación.
- **Medición manual sin ver antes el resultado del programa** (ciega).
- **Incluya registros malos.** Si solo se comparan registros limpios, no se sabe cómo se comporta el programa con lo
  difícil.
- Parámetros: RR, FC, PR, QRS, QT, QTc (solo humano), Tp-Te, TQ, SDNN, RMSSD; PAS, PAD, PAM y FC de pulso.

Procedimiento: espacio **Comparación** (Ctrl+8) → «Plantilla CSV…» → rellenar la columna «manual» → «Importar
CSV…» → «Calcular concordancia» → «Exportar comparación…». Guía: «Comparación manual frente a Señalidor».

## 4. Criterios que debe registrar antes de comparar

El programa no trae criterios de aceptación: deben fijarse antes de ver los datos. Plantilla:

| Parámetro | Especie | Unidad | Sesgo aceptable | Límites de acuerdo aceptables | Justificación o referencia |
|---|---|---|---|---|---|
| RR | | ms | | | |
| FC | | lpm | | | |
| PR | | ms | | | |
| QRS | | ms | | | |
| QT | | ms | | | |
| Tp-Te | | ms | | | |
| TQ | | ms | | | |
| PAS, PAD, PAM | | mmHg | | | |

Registre también: quién mide, con qué programa o método (cursores de LabChart, papel), la derivación, cuántos
latidos por registro y cómo se eligen.

## 5. Cómo informar una discrepancia

Use `PLANTILLA_INCIDENCIA.md`. Lo mínimo: versión (Ayuda → Acerca de), ID del registro, especie, canal, tiempo del
latido o del tramo, valor manual, valor del programa y una captura. No envíe el archivo original ni datos
identificables: si hace falta el proyecto, use el informe o la exportación **seudonimizados**.
