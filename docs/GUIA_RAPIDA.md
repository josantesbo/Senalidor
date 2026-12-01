# Guía rápida de Señalidor

Software de investigación; no es un dispositivo médico. Revise siempre el estado de cada medida.

## Primeros cinco minutos

1. Abra Señalidor desde el menú Inicio.
2. Inicio > «Datos sintéticos de demostración…» genera registros de ejemplo con solución conocida, o abra `ejemplos_sinteticos\SINTETICO_demo.efproj` de la carpeta del programa.
3. Para un registro propio: en LabChart, Archivo > Exportar > Texto. En Señalidor, «Importar registro…» (Ctrl+I), revise nombre, unidad y función de cada columna, y acepte.

## Análisis automático (Ctrl+R)

Al importar un registro el análisis empieza solo (desactívelo en Análisis > «Analizar automáticamente al importar»); también puede pulsar «Analizar todo». «Cancelar» lo detiene entre pasos y conserva lo medido. Sin canal de estímulo ni comentarios, las respuestas se detectan por su forma (revíselas). El programa reconoce los canales, detecta eventos y condiciones, mide evocados y ECG, y ejecuta el control de calidad. Revise la lista «Para revisar» del informe.

Según lo que tenga el registro, el informe añade:
- varias intensidades de estímulo: curva entrada-salida con umbral e I50 (Análisis > «Curva entrada-salida…»);
- comentarios de LabChart («fármaco», «lavado»): cada medida por periodo en % del primero, también FC y RMSSD;
- pares o trenes de pulsos: P2/P1 o cambio del último pulso;
- 5 minutos o más: curso temporal por minuto (hoja «curso_temporal»).

Para una carpeta completa: Ctrl+Shift+R, con una tabla de diseño (archivo, animal, grupo; «Crear plantilla…» la prepara). El lote da el resumen y la comparación entre grupos con el animal como unidad, y «Abrir el informe» muestra todo junto. Pruebe con `SINTETICO_curva_y_farmaco.txt` y `SINTETICO_pares_facilitacion.txt` de los ejemplos.

## Revisar sobre la onda

1. Elija una fila de Resultados: la gráfica va al evento y dibuja basal, picos, pico a pico, fases, duración y área (tecla A para ocultarlas). Un clic sobre un evento en la gráfica elige su fila.
2. Ctrl+D abre la vista detallada: arrastre picos, inicio o fin para corregir; «Marcar revisado» (Ctrl+Intro); Av Pág para el siguiente.
3. En la tabla, filtre «Con medidas pendientes» o use el botón «Revisar eventos dudosos» del informe. Alt+→ pasa al siguiente evento.
4. Vista > «Unidades de presentación…» para ver µV, ms, mV/ms…; los datos no cambian.

Lo siguiente describe los mismos pasos a mano.

## Potenciales evocados (Ctrl+3)

1. Canal de detección (estímulo), umbral y «Detectar eventos».
2. Señal a medir, ventana, basal y criterio de duración; «Medir eventos».
3. Revise las celdas amarillas (pendientes) y arrastre los marcadores que haga falta. Ctrl+Z deshace.
4. Si un evento es un artefacto: clic derecho en su fila > «Excluir de los resúmenes…» con el motivo.

## ECG (Ctrl+4)

1. Canal ECG, preajuste «Rata», «Detectar R». Revise los RR atípicos (Ctrl+← y Ctrl+→).
2. «QRS asistido», «Onda T asistida», «Inicio de P asistido». Todo queda pendiente de revisión.
3. Si el resumen avisa de «posiciones en dos grupos», abra «Promedio de latidos y calidad…», coloque los puntos sobre el promedio y pulse «Aplicar a todos los latidos».
4. QTc: ninguno por defecto; elija una fórmula solo si su protocolo la justifica.

## Antes de exportar

1. Ctrl+K: control de calidad (saturación, huecos, saltos, ruido, deriva, medidas dudosas).
2. Ctrl+S: guarde el proyecto. Cada 5 minutos se guarda además una copia de recuperación.
3. Espacio Informes (Ctrl+7): mediciones en XLSX (con hojas por canal, por condición, excluidos, pendientes, parámetros, correcciones, procedencia y diccionario), texto con perfiles (CSV o tabulado, coma o punto decimal), informe HTML o PDF, figura PNG o SVG.

## No olvide

- Un filtro cambia amplitudes, latencias y áreas. El programa avisa si el rango cambia más de un 10 %.
- Los nombres de las medidas describen la forma de la señal. La nomenclatura del protocolo (despolarización, repolarización) se elige en Editar > «Nomenclatura de las mediciones».
- Los `.adicht` no se leen: exporte a texto.
- Manual completo: F1.
