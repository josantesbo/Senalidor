# Señalidor 1.0 · Validación

Qué se comprobó en la versión 1.0.0, con qué datos, con qué criterio y con qué resultado. Lo que no está aquí no está
validado. Ninguna de estas pruebas usa registros del laboratorio: la validación con datos reales de Isac y del doctor
queda pendiente (sección 8).

## 1. Diseño

- Plan prerregistrado en `S100/S100_PLAN.md` antes de evaluar: métricas, tolerancias y criterios de aceptación de las
  variantes V-SQA (calidad del ECG y control de resultados) y V-PA (presión arterial).
- Particiones por semilla del generador: desarrollo 1000 a 1009 (lo único que se miró para ajustar), validación 2000
  a 2009 (sin tocar umbrales) y reserva 3000 a 3004 (se miró una sola vez, al final, con todo congelado).
- Umbrales del ECG congelados en `0ffc392` y de presión en `e2a1689`. La única desviación posterior (tramo plano
  mínimo, bitácora S100 n.º 20) se aplicó repitiendo desarrollo y validación, con resultados idénticos.
- Corpus sintético de ECG difícil (`efanalyzer/synthetic/difficult_ecg.py`): 17 condiciones en humano, rata y ratón,
  con la posición verdadera de cada R y la verdad de evaluabilidad por ventana. Corpus de presión
  (`synthetic/bp_signals.py`): 8 condiciones por especie con PAS, PAD y PAM verdaderas por pulso.

## 2. Detección de R y HRV en el corpus difícil (validación, 510 registros)

Detector del programa sin cambios desde P02-R1. Tolerancia de coincidencia: 150 ms en humano, 25 ms en rata y 20 ms en
ratón. Los errores de SDNN y RMSSD comparan la HRV de los R detectados con la de los R verdaderos, con la misma
política y sin el control de calidad.

| Condición | Se | VPP | F1 | Desfase mediano de R (ms) | Error de SDNN (ms, mediana) | Error de RMSSD (ms, mediana) |
|---|---|---|---|---|---|---|
| limpio | 1,000 | 1,000 | 1,000 | 0,00 | 0,01 | 0,03 |
| ruido blanco | 1,000 | 1,000 | 1,000 | 0,00 | 0,02 | 0,03 |
| ruido blanco extremo | 0,537 | 0,392 | 0,453 | 10,50 | 14,86 | 12,10 |
| ruido de alta frecuencia | 1,000 | 1,000 | 1,000 | 0,25 | 0,03 | 0,07 |
| EMG extremo | 0,890 | 0,779 | 0,831 | 0,00 | 16,48 | 2,53 |
| deriva de línea de base | 1,000 | 1,000 | 1,000 | 0,00 | 0,01 | 0,02 |
| red de 50/60 Hz | 0,905 | 0,905 | 0,905 | 0,50 | 0,23 | 0,46 |
| amplitud baja | 1,000 | 1,000 | 1,000 | 0,00 | 0,02 | 0,03 |
| QRS deformado | 1,000 | 1,000 | 1,000 | 1,00 | 0,02 | 0,02 |
| pérdida de señal | 1,000 | 1,000 | 1,000 | 0,00 | 0,02 | 0,03 |
| saturación | 1,000 | 0,992 | 0,996 | 0,00 | 0,06 | 0,05 |
| ectópicos | 1,000 | 1,000 | 1,000 | 0,00 | 0,01 | 0,02 |
| pausas | 1,000 | 1,000 | 1,000 | 0,00 | 0,01 | 0,02 |
| cambios de amplitud | 0,744 | 1,000 | 0,853 | 0,00 | 0,06 | 0,08 |
| parcialmente perdida | 1,000 | 1,000 | 1,000 | 0,00 | 0,02 | 0,03 |
| QRS doble | 1,000 | 1,000 | 1,000 | 0,00 | 0,01 | 0,02 |
| artefactos | 0,985 | 0,978 | 0,981 | 0,00 | 0,55 | 0,61 |

Por especie: F1 0,932 en humano, 0,935 en rata y 0,932 en ratón (incluye las condiciones extremas). Hallazgos del
detector, que no se modificó en 1.0: con red de 60 Hz en ratón toma la red por QRS (banda 10 a 80 Hz), y con una caída
de amplitud a un tercio pierde latidos en ese tramo (umbral global). En ambos casos el control de calidad avisa.

## 3. Calidad del ECG y control de resultados (V-SQA)

Criterios prerregistrados: reducir al menos un 50 % los RR erróneos entregados como automáticos frente a P02-R1;
abstención innecesaria (valores correctos retenidos) por debajo del 2 %; ningún valor cambiado en registros limpios;
especificidad de «no evaluable» en ventanas evaluables de 0,98 o más; sensibilidad en ventanas no evaluables de 0,90 o
más.

| Partición | Registros | RR erróneos entregados P02-R1 → 1.0 | Reducción | Abstención innecesaria | Limpios cambiados | Especificidad | Sensibilidad |
|---|---|---|---|---|---|---|---|
| desarrollo (1000 a 1009) | 510 | 4093 → 76 | 98,1 % | 0,13 % | 0 | 0,987 | 1,0 |
| validación (2000 a 2009) | 510 | 3812 → 64 | 98,3 % | 0,58 % | 0 | 0,986 | 1,0 |
| reserva (3000 a 3004) | 255 | 1890 → 36 | 98,1 % | 0,55 % | 0 | 0,988 | 1,0 |

Las tres particiones cumplen los cinco criterios. Resultados completos: `S100/S7_calidad/vsqa_*.json`.

**Ruido real (MIT-BIH Noise Stress Test Database).** Prueba independiente hecha después de congelar los umbrales:
registros 118 y 119 con ruido de movimiento de electrodo a 24, 18, 12, 6, 0 y −6 dB (12 registros de 30 min, latidos
de referencia del registro limpio). En los tramos con ruido, los RR erróneos entregados como automáticos bajan de 1940
(P02-R1) a 447 (−77 %), con 8 RR correctos retenidos de 5785. En los tramos limpios bajan de 142 a 88, con 8 correctos
retenidos de 13 135. La calidad del registro sigue a la relación señal/ruido: a 24 y 18 dB, Buena en el 118 y
Aceptable en el 119 (que tiene extrasístoles ventriculares frecuentes); a 12 dB, Aceptable y Deficiente; a 6 y 0 dB,
Deficiente; a −6 dB, No evaluable. A −6 dB el detector falla también en los tramos limpios del registro (sensibilidad
0,25 y 0,72), porque el umbral global se calcula con el registro entero: la calidad lo marca y el control no entrega
esos RR.

La reducción es menor que en el corpus sintético (77 % frente a 98 %). Diagnóstico (`diagnostico_nstdb.py`, sin
ajustar nada): de los 447 RR erróneos que siguen saliendo como automáticos en los tramos con ruido, 341 vienen de un R
falso o de un latido perdido y 106 de un R desplazado más de 20 ms; 400 están en ventanas Deficientes y 47 en
Aceptables; sus latidos tienen confianza moderada (416) o alta (31), y el control solo baja a REQUIERE REVISIÓN los de
confianza baja. Con ruido real de movimiento de electrodo, los indicadores por latido (parecido con la plantilla y
confirmación del segundo detector) no bastan para separar esos latidos. En la tabla, cada una de esas filas muestra su
ventana «Deficiente» y el registro entero aparece como Deficiente. Mejora candidata para después de 1.0, con una
evaluación nueva prerregistrada: pasar a REQUIERE REVISIÓN los latidos de confianza moderada en ventanas Deficientes.
No se aplicó en 1.0 porque se habría ajustado con la misma prueba que debía ser independiente. Detalle:
`S100/S7_calidad/vsqa_nstdb.json`.

## 4. Presión arterial (V-PA)

Criterios: detección de pulsos con sensibilidad y VPP de 0,99 o más en señal limpia; error absoluto medio de PAS, PAD
y PAM de 2 mmHg o menos en señal limpia y de 5 mmHg o menos con ruido; error de la FC de pulso por debajo del 1 %;
ningún pulso malo (incompleto, saturado, con huecos) entregado como automático; presión ventricular reconocida.

| Partición | Detección limpia (Se / VPP) | Error limpio PAS / PAD / PAM (mmHg) | Error con ruido PAS / PAD / PAM (mmHg) | Error FC | Pulsos malos automáticos |
|---|---|---|---|---|---|
| desarrollo | 1,0 / 0,995 | 0,55 / 0,02 / 0,03 | 0,66 / 0,53 / 0,12 | 0,18 % | 0 |
| validación | 1,0 / 0,995 | 0,68 / 0,02 / 0,04 | 0,77 / 0,51 / 0,13 | 0,06 % | 0 |
| reserva | 1,0 / 0,995 | 0,61 / 0,02 / 0,04 | 0,71 / 0,50 / 0,12 | 0,08 % | 0 |

Las tres particiones cumplen. La reserva destapó un defecto del generador sintético (el último pulso del registro
podía ser más largo que su forma); se corrigió el generador, no el módulo, y desarrollo y validación dieron lo mismo.

**Enmienda V-PA2: abstención.** El plan V-PA no medía cuántos pulsos buenos se retenían o se marcaban sin motivo. Al
medirlo en desarrollo (`S100/S10_presion/abstencion_presion.py`) aparecieron tres defectos: «saturación» con extremos
de una sola muestra (1,07 % de los pulsos buenos retenidos), intervalo atípico frente a la mediana de todo el registro
(del 39 al 41 % de los pulsos en revisión con un cambio de frecuencia) y límites de PAD arterial aplicados a la presión
ventricular (el 100 % en revisión). La enmienda se registró en el plan antes de evaluar, con dos criterios nuevos
(abstención < 1 % y degradación < 5 % en condiciones evaluables) y una reserva nueva, porque la anterior ya se había
mirado. Las pruebas de `tests/test_s100_s10b_presion_abstencion.py` fallaban antes de la corrección.

| V-PA2 | Detección limpia (Se / VPP) | Error limpio PAS / PAD / PAM (mmHg) | Error con ruido PAS / PAD / PAM (mmHg) | Error FC | Pulsos malos automáticos | Abstención | Degradación |
|---|---|---|---|---|---|---|---|
| desarrollo (1000 a 1009) | 1,0 / 0,995 | 0,55 / 0,02 / 0,03 | 0,66 / 0,53 / 0,12 | 0,05 % | 0 de 3436 | 0,004 % (antes 1,07 %) | 0 % (antes 23,8 %) |
| validación (2000 a 2009) | 1,0 / 0,995 | 0,69 / 0,02 / 0,04 | 0,77 / 0,51 / 0,13 | 0,01 % | 0 de 3716 | 0 % | 0 % |
| reserva nueva (4000 a 4004) | 1,0 / 0,995 | 0,58 / 0,02 / 0,04 | 0,68 / 0,51 / 0,12 | 0,06 % | 0 de 1806 | 0,008 % | 0 % |

V-PA2 cumple los ocho criterios en las tres particiones y es la versión integrada (`S100-presion-2`). El único pulso
bueno retenido en desarrollo y en la reserva es una meseta diastólica de presión ventricular humana.

**Presión real de rata (PhysioNet, Dahl SS y SS.13BN).** 30 registros de telemetría de 120 s a 100 Hz en mmHg, sin
anotaciones: no mide exactitud, solo plausibilidad. Los 30 tienen FC de pulso entre 250 y 500 lpm y PAS y PAD
fisiológicas; pulsos válidos 99,8 % (mediana); tipo arterial en todos. PAM media por grupo: SS con dieta alta en sal
171,5 mmHg, SS con dieta baja 117,8, SS.13BN alta 136,9 y SS.13BN baja 109,4 (sin contraste estadístico). 100 Hz es
poco para la presión de rata (unas 17 muestras por pulso). Con V-PA2 los resultados son los mismos. Detalle:
`S100/S10_presion/vpa2_bpssrat.json`.

## 4 bis. Ejemplos del programa

Los ejemplos sintéticos de «Datos sintéticos de demostración…» (ECG de humano, rata y ratón; presión de humano, rata
y ratón; evocados; tres canales) se importan por la misma ruta que el diálogo de importación y se analizan con los
parámetros por defecto (`S100/S21_ejemplos/verificar_ejemplos.py`). ECG: todos los R encontrados (36, 118 y 97) con
desfase medio de 0,64, 0,11 y 0,00 ms y RR medio exacto a 0,01 ms. Presión: PAD, PAM y FC de pulso con error de 0,04
mmHg o 0,01 lpm como máximo, y PAS entre 0,57 y 0,90 mmHg por debajo de la verdadera; el último pulso, cortado por el
fin del registro, queda NO DISPONIBLE. Evocados: 4 de 4 respuestas con el pico a pico exacto; con ruido de 0,02 mV,
error máximo de 0,07 mV. Tabla completa: `S100/S21_ejemplos/resultados_esperados.md`.

## 5. Regresión numérica frente a P02-R1

`S100/S0_linea_base/comparar_por_columna.py` compara celda a celda, con columnas emparejadas por nombre e
identificadores aleatorios normalizados, el libro de mediciones (16 hojas) y las 20 tablas del informe del proyecto de
regresión de P02-R1: 0 valores distintos. Solo cambian la etiqueta de versión y las columnas y hojas nuevas de calidad.
Con el control de calidad activado, los registros limpios no cambian (sección 3).

## 6. Validaciones heredadas que siguen vigentes

| Qué | Resultado | Documento |
|---|---|---|
| Detección de R humana (QT Database, 105 registros) | sensibilidad 98 a 99 %, VPP 97,6 a 99,8 %; 2 registros con el R en S o T en una derivación | `docs/VALIDACION_ECG_N05.md` |
| Delimitación asistida humana (QT Database) | no alcanza las tolerancias CSE; QT unos 31 ms más corto en promedio | `docs/VALIDACION_QTDB_HUMANO.md` |
| Inicio de P con ruido (A4) | peor caso sintético 67 ms frente a 20 ms de tolerancia | **abierto** |
| Rata y ratón | sin referencia anotada real | pendiente |

## 7. Pruebas automáticas

Batería completa por archivo (`M03/F8_candidata/ejecutar_bateria_por_archivo.py`) sobre una copia limpia del código de
1.0.0 (`8c3a893`): 1045 de 1045 pruebas (`S100/S19_bateria/bateria_resumen_8c3a893.json`). Validación del
instalador de 1.0.0: `S100/S20_release/validacion_instalacion_100.json`.

## 8. No validado

- Registros reales del laboratorio (humano, rata y ratón) frente a mediciones manuales de Isac y del doctor: la página
  «Comparación» está lista para hacerlo; con menos de 5 sujetos por especie los límites serán orientativos.
- Exactitud de la presión con registros reales anotados (la base de rata no tiene anotaciones).
- Apertura en LabChart del texto exportado.
- Windows 7 y 8.1 (sección de compatibilidad del informe final).
- Prototipo H2 (congelado, no integrado).
