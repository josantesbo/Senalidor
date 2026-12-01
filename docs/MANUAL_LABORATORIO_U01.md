# Señalidor 0.9.0a1 (U01) · Manual breve para el laboratorio

Software de investigación. No es un dispositivo médico ni ha tenido validación clínica. Revise siempre los
marcadores y los valores pendientes antes de usar un resultado.

## 1. Flujo de trabajo

Importar → confirmar especie y adquisición → análisis → revisar incidencias → corregir marcadores → aceptar →
exportar o guardar el proyecto.

1. **Archivo > Importar** (TXT de LabChart, CSV, XLSX). Revise la asignación de columnas, la frecuencia de
   muestreo y las unidades.
2. **Especie**: botón derecho sobre el registro > «Metadatos experimentales…» > especie (humano, rata, ratón). Sin
   especie confirmada, el programa no calcula pNNx y lo dice; tampoco la deduce de la frecuencia cardiaca.
3. **Análisis automático** o paneles ECG / Evocados.
4. **Bandeja de revisión** y tabla de resultados: los valores amarillos están pendientes; los grises, no disponibles
   (con el motivo en la nota).
5. Corrija arrastrando los marcadores; los intervalos se recalculan solos.
6. Exporte (Archivo > Exportar) o guarde el proyecto (.efproj).

## 2. Varios registros en un proyecto (nuevo en U01)

Botón derecho sobre un registro en el árbol:

- **Incluir en informes y exportaciones** (casilla): desmarcada, el registro y sus resultados siguen en el proyecto
  pero no aparecen en ninguna exportación ni informe. El árbol lo indica («fuera de informes y exportaciones»).
- **Quitar registro del proyecto…**: elimina del proyecto el registro con todos sus resultados (el archivo original
  no se toca). Ya no aparece en ningún informe.

Cada exportación lleva en la hoja de procedencia la lista exacta de registros y canales incluidos (con su
identificador, fs, duración y huellas) y los identificadores de los excluidos. Las tablas tienen una columna
`registro_id`: dos registros con el mismo nombre se distinguen por ella.

Si abre con esta versión un proyecto guardado con una versión anterior después de quitar un registro, los resultados
que quedaron de ese registro ya no se exportan.

Desde 0.9.0a2, con varios registros, antes de exportar aparece la lista de registros (y sus canales, en «Mostrar
detalles») que entrarán; puede cancelar.

**Atención:** las versiones anteriores a 0.9.0a1 no conocen la exclusión: si abren un proyecto con registros
excluidos, los exportan. Exporte siempre con la versión con la que trabajó; si el programa avisa de que el proyecto se
guardó con una versión posterior, trabaje sobre una copia.

## 3. ECG por especie

- Rata y ratón: sin corrección QT por defecto; si elige Mitchell (ratón), informe también el QT sin corregir.
- Humano: Fridericia por defecto.
- Al **cambiar la especie** de un registro ya analizado, sus resultados quedan **invalidados** (aviso en la tabla,
  en cada fila exportada y en los informes). Vuelva a detectar R y recalcule.

### Variabilidad (HRV, nuevo en U01)

Panel ECG > «Umbral NNx/pNNx». Por defecto: humano NN50 (y NN20), rata NN5 (y NN10), ratón NN5 (y NN6).

- NNx: pares de intervalos NN **consecutivos** cuya diferencia es **mayor** que x ms (igual a x no cuenta).
- pNNx = NNx / pares elegibles × 100. «No evaluable» si no hay pares; no es 0.
- Un intervalo excluido (latido excluido, R duplicado, hueco de datos, latido no detectado, RR atípico) corta la
  secuencia: no se comparan intervalos separados por él.
- Resultados en la línea de resumen, en las hojas `ecg_hrv` y `ecg_hrv_intervalos` y en el informe.
- SDNN y RMSSD de NN necesitan al menos 10 NN / 10 pares; dependen de la duración del registro.
- Con frecuencias de muestreo bajas (≤ 400 Hz), pNN5 se basa en una o dos muestras: el programa lo avisa.
- No hay índices espectrales (LF/HF).

## 4. Potenciales evocados

Panel Evocados: canal de detección y umbral, señal a medir, basal. Revise las respuestas marcadas como superpuestas:
sus límites y áreas no se calculan salvo que los corrija a mano. Con varios registros, el promedio y las mediciones
de región guardan a qué registro pertenecen.

## 5. Exportar

- Mediciones: XLSX (con diccionario, procedencia y alcance) o un CSV por tabla. Se escriben primero en una carpeta
  temporal y solo sustituyen al archivo de destino si todo terminó bien.
- Informe completo o breve (HTML/PDF), seudonimizado si lo va a compartir (no es anónimo).
- Paquete para publicación (carpeta vacía).
- Celdas vacías = no disponible; 0 = cero medido.

### LabChart

Archivo > «Exportar canales como texto tipo LabChart…» escribe un TXT con `Interval=`, `ChannelTitle=`, `UnitName=`. La apertura en
LabChart **no está verificada**. Para comprobarlo a mano: en LabChart 7, File > Open, tipo «Text», elegir el TXT;
comparar número de canales, nombres, unidades, frecuencia de muestreo, duración y algunos valores (también
negativos) con Señalidor. Anote el resultado para el equipo de desarrollo.

## 6. Actualizaciones

«Ayuda > Buscar actualizaciones…» está desactivado en esta versión: el servicio de actualizaciones aún no está
autorizado. Las versiones nuevas se instalan con su instalador. Sus proyectos (.efproj) y su configuración están en
sus carpetas de usuario y no se borran al desinstalar.

## 7. Ejemplos

Use los ejemplos sintéticos de `ejemplos_sinteticos\` (carpeta del programa). No use registros de pacientes ni
datos identificables para pruebas.
