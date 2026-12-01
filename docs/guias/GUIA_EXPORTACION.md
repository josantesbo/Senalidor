# Exportación

Archivo → «Exportar resultados…» (Ctrl+E), el botón «Exportar» de la barra o el espacio **Exportación** (Ctrl+9).

## Informe integrado del estudio

Archivo → «Informe integrado del estudio…». Reúne en un PDF o HTML los registros elegidos con su ECG completo, paneles
de detalle, latido representativo, presión y pulso representativo cuando existan, resultados y correcciones. Antes de
exportar muestra cuántos registros, canales, figuras, observaciones, no evaluables y excluidas tendrá.

Con «Limitar figuras a un periodo», las figuras y el latido o pulso representativo usan ese tramo; las tablas siguen
siendo del registro completo y el informe lo indica. «Anexos» crea una carpeta junto al informe con cada figura en SVG y
PNG, y `resultados.xlsx` y `resultados.csv` con una fila por registro, canal y variable. El `n` de esas tablas cuenta
latidos, pulsos o pares, no animales.

El latido y el pulso medianos son curvas calculadas, no observadas. Con menos de 8 válidos se muestra uno individual
identificado o se indica que no es evaluable. PAS, PAD y PAM del informe son las medidas pulso a pulso.

## 1 · Registros

| Opción | Qué entra |
|---|---|
| Registro actual | solo el registro activo (el que muestra la barra de contexto) |
| Registros seleccionados | los marcados en la lista (una casilla por registro, con Registro, ID, Especie, Canales y Estado) |
| Todos los registros | todos menos los excluidos de informes y exportaciones |

Todo se resuelve por el **identificador interno** del registro (`rec_…`), que no cambia al guardar y reabrir. Dos
registros con el mismo nombre se distinguen por su ID, también en el nombre del archivo propuesto. Un registro excluido
aparece en gris y no se puede marcar: inclúyalo antes desde el árbol del proyecto. «Canales…» limita los canales de
cada registro.

## 2 · Contenido y periodo

Módulos: ECG, HRV, calidad de señal, presión arterial, evocados, multicanal, anotaciones y comparación. Los que no
tienen resultados en los registros elegidos aparecen deshabilitados. Periodo: registro completo, intervalo visible,
una región o un intervalo personalizado. Con un periodo, las filas se limitan a ese tramo y los resúmenes siguen
siendo los del registro completo (el libro lo dice).

## 3 · Formatos

| Formato | Contenido |
|---|---|
| Excel científico | RESUMEN, REGISTROS, ECG, HRV, PRESION_ARTERIAL, EVOCADOS, MULTICANAL, CALIDAD_SEÑAL, ANOTACIONES, COMPARACION, METADATOS, BITACORA y LEYENDA |
| CSV | un archivo por tabla, con `registro_id` en cada fila |
| Informe completo (HTML o PDF) | portada, índice, identificación, metodología, registros, calidad, resultados, figuras, tablas, advertencias, parámetros, notas, trazabilidad y versión |
| Informe breve (HTML o PDF) | identificación, resultados principales, calidad, advertencias y figura |
| Señales (CSV) | un archivo por registro con los canales elegidos en el periodo |
| Texto para LabChart | un archivo por registro en el formato de texto de LabChart |
| Libro clásico | el libro de mediciones de versiones anteriores (valor, estado y nota de cada medida) |

Antes de exportar el diálogo dice «Se exportarán N registros, M canales y K módulos de análisis». «Vista previa»
muestra las primeras filas de la tabla principal con su `registro_id`.

## El Excel científico

Cada hoja de datos empieza con un bloque de identificación: producto y versión, fecha, alcance, registros, especie,
canales, frecuencia de muestreo, método y estado de revisión. Debajo, una fila de grupos y una de columnas con su
unidad; encabezado inmovilizado y filtros. Los números guardan la precisión completa; el formato solo fija los
decimales (ms con 1, s con 3, lpm con 1, mV con 3). El estado de cada medida va en texto en un bloque aparte que se
puede plegar: AUT, REV, COR, N/E, REQ, N/D. Una celda vacía es «sin valor», nunca cero.

## Privacidad

Ninguna salida lleva carpetas locales ni el nombre de la cuenta de Windows: del archivo de origen solo va el nombre, su
SHA-256 y el ID del registro. «Seudonimizar» sustituye registros, sujetos y proyecto por códigos y quita notas libres;
no es anonimizar (quien tenga los originales puede reidentificar).

## LabChart

Señalidor no lee ni escribe `.adicht`. Ruta: LabChart → Archivo → Exportar → texto (TXT) → Señalidor; y Señalidor →
«Texto para LabChart» → LabChart. La apertura en LabChart no se ha comprobado en esta versión.
