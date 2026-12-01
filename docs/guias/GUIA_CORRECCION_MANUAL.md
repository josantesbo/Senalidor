# Corrección manual de mediciones

## Mover un marcador

Arrastre un R o un fiducial (inicio y fin de P, QRS, pico y fin de T) en la gráfica, o use la vista detallada del
latido (Ctrl+D). Al soltarlo:

- cambia solo ese marcador, que pasa a «corregido»;
- se recalculan solo las mediciones del **mismo registro y canal**, con los parámetros con los que ese resultado se
  calculó, aunque el panel ECG muestre otro canal u otros parámetros;
- los demás latidos, canales y registros no cambian.

Si un resultado antiguo no guarda sus parámetros, no se recalcula solo: la tabla muestra «Resultados pendientes de
recalcular» y usted decide desde el panel ECG.

## Añadir o eliminar un marcador

Para añadir: pulse la flecha ▾ del botón «Marcador» de la barra de herramientas (o Editar › Añadir marcador), elija
el tipo (R, P_inicio, P_fin, QRS_inicio, QRS_fin, T_pico o T_fin) y haga clic en el trazo, dentro del latido que quiere
completar. Para eliminar: clic derecho sobre el marcador › «Eliminar marcador», o Supr en la pestaña Marcadores.

Desde 1.1.1, añadir o eliminar un marcador ECG recalcula las mediciones de su registro y canal igual que moverlo. Un
latido que decía «N/D · falta QRS_fin» tiene QRS en cuanto se añade su QRS_fin.

## Deshacer y rehacer

Ctrl+Z deshace la última corrección (mover, añadir o eliminar) y Ctrl+Y la rehace. Si la corrección era de otro registro, el programa vuelve a ese
registro para que vea el cambio. Las mediciones de su canal vuelven a los valores anteriores.

Cada movimiento, deshacer y rehacer queda en la bitácora del proyecto (marcador, latido, valor anterior y nuevo, fecha),
también después de guardar. El historial de deshacer, en cambio, se pierde al cerrar el programa.

## Identificar un latido

Cada fila de la tabla ECG lleva el «ID del latido», que es el de su marcador R. El número de latido puede cambiar si se
añade o se quita un R; el ID no. Úselo para citar un latido en una incidencia o en una revisión.

## Estados

AUT: automático sin revisar. COR: corregido por una persona. REV: revisado y aceptado. REQ: requiere revisión. N/E: no
evaluable. N/D: no disponible. «Revisado» es una decisión del usuario, no una validación.

## Operaciones sobre varios registros

Ninguna corrección se propaga sola a otros registros. Las operaciones globales (análisis automático por lotes,
propagar fiduciales desde el promedio) se lanzan expresamente y dicen a qué registros y latidos afectarán.
