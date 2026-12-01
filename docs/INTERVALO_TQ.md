# Intervalo TQ

Documento de N04. Describe cómo mide Señalidor el intervalo TQ, qué comprueba y cómo se revisa y exporta.

## Definición

TQ(i) = inicio del QRS del latido i+1 − fin de T del latido i.

- Se mide entre dos marcadores: `T_fin` del latido i y `QRS_inicio` del latido i+1. No hay un detector propio de TQ: sus extremos son los mismos que usan QT y QRS.
- El inicio de Q se usa como inicio del QRS solo si el marcador `QRS_inicio` está colocado en Q. Si no hay Q identificable se usa el inicio del QRS. El programa no infiere ni dibuja una onda Q que no esté marcada.
- Unidad: ms en tablas y exportaciones. La unidad de presentación (s, ms, µs) se puede cambiar; el dato guardado no cambia.
- Asignación de marcadores a latidos: es la misma regla que el resto de intervalos (`analysis/overlay.py:beat_fiducials`). `QRS_inicio` pertenece al primer R posterior y `T_fin` al último R anterior.

## Estados

| Situación | Resultado |
|---|---|
| Ambos extremos colocados a mano | valor, estado «manual» |
| Algún extremo asistido o automático | valor, «pendiente de revisión» |
| Falta `T_fin` o falta el QRS siguiente | «no disponible», con el marcador que falta en la nota |
| Último latido del segmento | «no disponible»: no hay QRS siguiente |
| QRS siguiente antes del fin de T (tiempo ≤ 0) | «no disponible»: orden de marcadores inconsistente |
| Faltan muestras (NaN) entre T_fin y el QRS siguiente | «no disponible» |
| Latido siguiente excluido | valor, «pendiente de revisión»; no cuenta en el resumen |
| RR siguiente atípico (posible latido perdido) | valor, «pendiente de revisión» |
| El latido i está excluido | valor en la tabla; no cuenta en el resumen |

Las comprobaciones están en `analysis/ecg.py` (`intervals_from_fiducials`, `tq_checks`, `tq_summary_values`).

## Comprobación con QT y RR

Con QR(i) = R(i) − QRS_inicio(i) se cumple, de forma exacta:

TQ(i) = RR(i→i+1) − QT(i) − [QR(i+1) − QR(i)]

Por eso RR − QT coincide con TQ solo si el tramo QR no cambia de un latido al siguiente. `tq_consistency` calcula por latido el TQ directo, RR − QT, la diferencia de QR y el residuo de la identidad, que debe ser 0 salvo error de redondeo. El resumen del ECG incluye:

- `TQ_media_ms`, `TQ_mediana_ms`, `TQ_de_ms`, `TQ_n`
- `TQ_RR_menos_QT_media_ms`: la aproximación RR − QT, como referencia
- `TQ_dif_QR_max_abs_ms`: el mayor cambio de QR entre latidos consecutivos. Si es grande, RR − QT no sirve como sustituto de TQ.
- `TQ_metodo`: la definición usada

El valor que se publica es siempre el TQ directo entre marcadores.

## En la interfaz

- **Panel ECG › «Ver TQ sobre la onda»** selecciona el primer latido con TQ (o el seleccionado, si lo tiene), activa la capa TQ y abre la vista detallada.
- **Anotaciones (tecla A)** tienen la capa «Intervalo TQ (fin de T → QRS siguiente)». Dibuja un punto en cada extremo y una flecha horizontal rotulada con el valor de la tabla. Se puede activar o desactivar en Vista › Anotaciones de medición.
- **Vista detallada (Ctrl+D)**: la ventana se amplía hasta el QRS siguiente. Se puede arrastrar la línea «T_fin» y la línea «QRS_inicio (siguiente)». Al soltar, TQ, QT, QRS y el resumen se recalculan; la señal original no cambia. Mover el inicio del QRS siguiente cambia también el QRS y el QT de ese latido, porque es el mismo marcador.
- La tabla de resultados ECG tiene la columna TQ con su estado y su nota. El resumen bajo la tabla muestra TQ medio y su n.

## Exportación

TQ se exporta con su valor, estado y nota en XLSX, CSV y TXT. Esto vale tanto para el centro de exportación como para «Exportar mediciones» y la exportación de texto con perfiles. Si TQ no está disponible, la celda queda vacía y la nota explica el motivo.

## Limitaciones

- La exactitud de TQ depende de la del fin de T (método de la tangente, asistido) y del inicio del QRS (pendiente baja sostenida, asistido). Ninguno está validado con anotaciones de especialistas.
- En rata y ratón, la T fusionada con el ST y la onda J complican el fin de T; muchas veces no habrá TQ definido.
- Con frecuencias altas el segmento TQ puede desaparecer: el QRS siguiente empieza antes de que termine T. En ese caso el programa informa orden inconsistente y no da un valor negativo.

## Pruebas

`tests/test_n04_tq_especies.py` cubre la definición, el último latido, el tiempo negativo, el extremo ausente, la identidad con RR − QT cuando QR cambia, el latido siguiente excluido, los huecos de datos, el RR atípico, que la anotación coincida con la tabla, y la corrección arrastrando el QRS siguiente en la ventana. También cubre la exportación de TQ desde el centro de exportación. Todas son pruebas sintéticas.
