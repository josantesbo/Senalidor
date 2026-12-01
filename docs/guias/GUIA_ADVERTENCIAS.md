# Estados y advertencias

## Los seis estados de un resultado

| Estado | Código | Significado |
|---|---|---|
| AUTOMÁTICO | AUT | calculado por el programa con un criterio definido; nadie lo ha revisado; no significa validado |
| REVISADO | REV | el usuario revisó la fila y acepta el valor |
| CORREGIDO MANUALMENTE | COR | calculado con marcadores corregidos o puestos a mano |
| NO EVALUABLE | N/E | la señal o la evidencia no bastan para medir; no se entrega un número |
| REQUIERE REVISIÓN | REQ | medido con un criterio débil o asistido, o con confianza baja; revíselo antes de usarlo |
| NO DISPONIBLE | N/D | no existe por una razón estructural (primer latido, marcador ausente, no aplica a la especie) |

Un valor N/E o N/D es una celda vacía con su motivo, nunca un cero. La columna «Estado» de la tabla resume la fila con
el estado más restrictivo de sus medidas.

## Advertencias frecuentes

| Advertencia | Qué hacer |
|---|---|
| CALIDAD: DEFICIENTE o NO EVALUABLE | lea el motivo; revise los tramos señalados antes de usar resúmenes |
| REQUIERE REVISIÓN: latidos incoherentes | el canal puede no tener ECG (ruido, electrodo suelto o canal equivocado); confirme los R en la gráfica |
| Resultados INVALIDADOS | cambió la especie después de calcular; recalcule |
| Pendientes de recalcular | cambió marcadores después del último cálculo; recalcule |
| Interferencia de red dentro de la banda del QRS | aplique el filtro notch de 50/60 Hz y vuelva a detectar |
| El detector no encuentra QRS que un segundo detector sí encuentra | revise los R del tramo; la amplitud cae o cambia |
| UNIDAD NO DETERMINADA | confirme la unidad de la presión; sin ella no hay mmHg |
| PAS o PAD fuera de los límites de plausibilidad | revise la unidad y la calibración del transductor |
| Forma de presión ventricular con tipo «arterial» | revise el tipo de presión elegido |
| Solapamiento R-T | un R detectado puede ser una T; revise ese latido |
| Especie no confirmada | indíquela en los metadatos del registro |
| Marcadores copiados del promedio | el valor de cada latido puede servir, pero su variación entre latidos no es fisiológica |
