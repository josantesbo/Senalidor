# Informe de exportaciones (N04)

## Lo que había en N03 (verificado en N04, sin regresiones)

- Archivo › «Exportar mediciones (XLSX/CSV)»: libro con resumen del proyecto, mediciones con registro, animal y especie, estadísticas, excluidos, pendientes, parámetros, diccionario, correcciones y procedencia. Un CSV por tabla.
- Archivo › «Exportar texto con perfiles»: mediciones, señales, eventos y metadatos, con separador, decimal y codificación a elegir.
- Texto tipo LabChart, canales visibles (CSV), marcadores (CSV), informe HTML/PDF y hoja del laboratorio.
- TQ ya estaba en tablas y exportaciones, con valor, estado y nota.

El problema era encontrarlas: había ocho entradas sueltas en el menú Archivo y ninguna vista previa.

## Cambios de N04

### Centro de exportación (Ctrl+E)

Accesos:

- menú Archivo
- botón «Exportar» de la barra de herramientas
- botón «Exportar…» de cada pestaña de resultados (evocados, ECG, regiones)
- botones de los paneles ECG y Evocados
- «Exportar resultados…» del informe del análisis automático
- primera entrada del espacio Informes

Funciones:

- **Tabla**: ECG, evocados, regiones u otras que existan (series, promedios, comparación).
- **Columnas**: lista con casillas y el nombre visible de cada medida. Las columnas de identificación (registro, animal, especie, señal, n, tiempo, condición, estado de revisión, excluido) se incluyen siempre.
- **Filas**: todas, solo las incluidas en los resúmenes, o solo las seleccionadas en la tabla de resultados.
- **Formato**: Excel XLSX (libro completo o solo la tabla elegida), CSV internacional, CSV para Excel en español (punto y coma, coma decimal), texto tabulado (punto o coma decimal) o tabulado Windows-1252 para programas antiguos.
- **Vista previa** de las 50 primeras filas, con el encabezado real (unidad, estado y nota de cada medida).
- Al terminar muestra la **ruta del archivo** y permite **abrir el archivo** con la aplicación predeterminada de Windows o **abrir la carpeta**.
- **Guardar esta configuración**: columnas, filas y formato por tabla, en las preferencias del usuario. Se recuperan al abrir el centro.
- Da acceso, con su explicación, a las exportaciones que no son de mediciones: señales y eventos, texto para LabChart, informe y hoja del laboratorio.

### Seguridad de los CSV

Corregido: el CSV de «Exportar mediciones» (`io/export.py:write_csv`) escribía tal cual el texto que empieza por `=`, `+`, `-` o `@`, y Excel podía interpretarlo como fórmula. Ahora se antepone un apóstrofo, igual que en la exportación de texto con perfiles. Los números no se tocan.

### Principios que se mantienen

- Las medidas no disponibles quedan **vacías**: no se rellenan con 0 ni con texto. En el centro de exportación una columna que no se eligió no aparece.
- Los números van como números en XLSX y con la precisión pedida en texto (15 cifras para mediciones).
- Los archivos de texto se escriben primero como `.part` y solo toman su nombre al terminar.

## LabChart: qué es cada cosa

| Exportación | Qué contiene | Uso |
|---|---|---|
| Mediciones (centro de exportación) | una fila por evento o latido, con unidades, estado y nota | Excel, estadística |
| Señales (texto con perfiles) | tiempo + muestras de los canales visibles | otros programas |
| Texto tipo LabChart | canales en el formato de texto de LabChart | importar en LabChart; Señalidor lo reimporta sin pérdidas |
| Lectura de `.adicht` | no implementada | ver `docs/LABCHART_INTEROPERABILIDAD.md` |

Señalidor **no inserta mediciones dentro de un archivo `.adicht`**: no se ha comprobado ningún mecanismo compatible. La prueba de ida y vuelta con LabChart 7 sigue pendiente de que el investigador abra un TXT exportado en LabChart (pregunta abierta desde N03).

## Pruebas

`tests/test_n04_tq_especies.py` (centro de exportación):

- elección de columnas y efecto en la vista previa
- XLSX con valores numéricos
- TXT con solo las filas seleccionadas
- CSV con todas las filas
- configuración guardada y recuperada
- selección sin inventar celdas
- CSV sin fórmulas

Las pruebas de N03 de XLSX, texto con perfiles e ida y vuelta siguen pasando.
