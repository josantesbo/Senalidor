# Potenciales evocados y multicanal

## Evocados (Ctrl+5)

Por evento (estímulo detectado en el canal de estímulo o comentario): basal previa, pico positivo y negativo,
pico a pico, latencias, inicio, fin y duración de la respuesta, duraciones de fase, áreas (neta, absoluta, positiva,
negativa), integrales y velocidades de despolarización y repolarización, por canal.

- Ventanas, marcadores y corrección manual: en la vista detallada (Ctrl+D) se arrastra cada punto; el valor pasa a
  CORREGIDO MANUALMENTE y la posición anterior queda en la bitácora.
- Superposición y comparación: promedio de respuestas, comparación de condiciones y curva entrada-salida (menú Análisis).
- Sin respuesta reconocible, los valores quedan vacíos con el motivo; no se inventan respuestas. Las respuestas
  superpuestas no se separan.
- La tabla agrupa Identificación, Amplitudes, Latencias y duraciones, Áreas, Velocidades, Tiempos y Revisión.

## Multicanal (Ctrl+6)

El panel **Multicanal** reúne lo que antes estaba en menús contextuales:

| Acción | Efecto |
|---|---|
| Casillas de canal | mostrar u ocultar (solo presentación) |
| Subir y Bajar | orden de dibujo |
| Superponer y Separar | dibuja un canal sobre otro de unidad compatible |
| Referencia ECG | derivación principal del registro (la que usan los análisis por defecto) |
| Sincronizar con | dibuja canales de otro registro con sus propios tiempos, sin remuestrear |
| Exportar por canal | abre la exportación guiada con la lista de canales |

Cada canal conserva su escala y su unidad; la superposición se niega si las unidades no son compatibles. Nada de esto
cambia los datos.
