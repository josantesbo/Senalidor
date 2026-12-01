# Calidad de la señal del ECG

Señalidor no solo mide: evalúa si la señal permite medir. Lo hace al calcular el ECG de cada registro y canal.

## Por ventana

La señal se divide en ventanas de 10 s (humano), 5 s (rata) o 4 s (ratón). En cada una se miden:

| Medida | Qué detecta |
|---|---|
| Muestras ausentes | pérdida de señal (celdas vacías) |
| Tramo plano más largo que un latido | electrodo suelto o canal sin señal (una línea isoeléctrica cuantizada no cuenta) |
| Meseta en el extremo del registro | saturación o electrodo pegado al rango |
| Picos recortados | saturación de los R: los tiempos sirven, las amplitudes no |
| Ruido en la banda del QRS entre latidos | ruido blanco o muscular que compite con el QRS |
| Ruido de alta frecuencia | interferencia muscular o electrónica |
| Deriva de la línea de base | respiración, movimiento |
| Red de 50 o 60 Hz | interferencia eléctrica |
| Curtosis | un ECG con QRS reconocibles tiene curtosis alta; el ruido, cercana a 3 |
| Acuerdo entre dos detectores | el detector del programa y uno independiente (energía de la derivada) deben coincidir |
| RR atípicos o implausibles | latidos perdidos, extra o ritmo irregular |
| Correlación con la plantilla | consistencia de la forma de los latidos |

Con esas medidas cada ventana queda **Buena**, **Aceptable**, **Deficiente** o **No evaluable**, con el motivo
principal y su valor (por ejemplo «ruido de alta frecuencia (RMS 35 % de la amplitud del QRS)»).

## Por registro

El registro recibe el índice según el porcentaje de tiempo utilizable (ventanas Buenas o Aceptables) y los motivos más
frecuentes: «CALIDAD: DEFICIENTE. Motivo principal: ruido de alta frecuencia y pérdida intermitente de QRS.»

## Qué hace con los resultados (control de calidad, activado por defecto)

| Situación | Resultado |
|---|---|
| La señal permite medir | se mide (AUTOMÁTICO) |
| Confianza moderada | se mide y se avisa |
| Latido de confianza baja | RR y FC quedan REQUIERE REVISIÓN, con el motivo |
| Ruido que tapa el QRS o sin señal alrededor del latido | NO EVALUABLE: no hay número; el latido sale de resúmenes y HRV |
| RR que cruza un tramo sin señal | NO EVALUABLE para ese RR y su FC |
| Registro no evaluable en conjunto | los latidos con señal local quedan REQUIERE REVISIÓN |

El valor calculado de un latido retenido se guarda en el proyecto para auditoría, nunca en las tablas. El control se
puede desactivar en Análisis → «Control de calidad de resultados ECG»; entonces los valores son los mismos de P02-R1.

## Mensajes de acción

- «interferencia de red dentro de la banda del QRS: aplique el filtro notch de 50/60 Hz y vuelva a detectar»: el
  detector puede estar tomando la red por QRS (pasa en ratón, cuya banda de detección llega a 80 Hz).
- «el detector no encuentra QRS que un segundo detector sí encuentra: amplitud baja o cambiante»: revise los R; el
  detector usa un umbral global y pierde latidos cuando la amplitud baja mucho en un tramo.

## Límites

Los umbrales se fijaron con un corpus sintético (17 condiciones × 3 especies) y se comprobaron con semillas
independientes; no están validados con registros reales del laboratorio. La calidad es una ayuda para decidir si se
usa un valor, no un diagnóstico de la señal. Detalle en SEÑALIDOR_VALIDACION.md.
