# Presión arterial

Espacio **Presión** (Ctrl+4). Analiza ondas de presión continua pulso a pulso en humano, rata y ratón.

## Pasos

1. **Canal.** «Sugerir canal» puntúa cada canal por su nombre (presión, BP, ABP, PA…), su unidad (mmHg, kPa, cmH2O) y la
   forma de la señal (pulsátil, suave) y propone el más probable con sus motivos. Compruebe la elección.
2. **Unidad.** mmHg, kPa (× 7,50062), cmH2O (× 0,735559) y Pa se convierten a mmHg. Si el canal no dice su unidad,
   aparece **UNIDAD NO DETERMINADA**: Señalidor no supone mmHg. Puede confirmar la unidad en «Confirmar unidad». Sin
   confirmar, calcula en la unidad del canal, sin límites fisiológicos, y todo queda como REQUIERE REVISIÓN.
   **Calibración de dos puntos (1.1):** si el canal está en V o mV, «Calibrar (2 puntos)…» pide dos lecturas
   conocidas del transductor (por ejemplo, 0 y 100 mmHg con el manómetro) y convierte con ganancia y desplazamiento.
   La señal guardada no cambia; la calibración se guarda con el proyecto, figura en cada resultado y en la bitácora, y
   se puede quitar. Una calibración mal hecha produce presiones falsas: anote cómo se obtuvo en «Nota».
3. **Especie y tipo.** La especie fija las ventanas de detección según la frecuencia esperada. El tipo distingue presión
   arterial continua invasiva, no invasiva continua, presión ventricular y valores aislados.
4. «Analizar presión». Resultados en la pestaña **Resultados presión** (un pulso por fila) y en el resumen del panel.

## Qué mide en cada pulso

| Medida | Definición |
|---|---|
| Pie | inicio de la subida: cruce de la tangente en la pendiente máxima con la horizontal del mínimo anterior |
| PAS | máximo de la onda entre un pie y el siguiente |
| PAD | mínimo justo antes de la subida (diastólica final) |
| PAM | media de la onda dentro del pulso (integral / duración), no la fórmula PAD + PP/3 |
| PP | PAS − PAD |
| Intervalo y FC de pulso | entre pies consecutivos; FC = 60 000 / intervalo (ms) |
| Tiempo de subida y de descenso | pie → PAS y PAS → pie siguiente |
| dP/dt máximo y mínimo | pendiente máxima de la subida y mínima del descenso (mmHg/s) |
| Área | área de la onda sobre la PAD del pulso (mmHg·s) |

El resumen da media, DE y mediana de cada medida (solo pulsos válidos), CV de PAS, PAD, PAM e intervalo, y la RMSSD
del intervalo entre pulsos (solo pares de pulsos válidos consecutivos).

## Pulsos no evaluables

Un pulso queda **NO EVALUABLE** (sin valores y fuera del resumen) si es incompleto (sin pie siguiente), tiene muestras
ausentes, una meseta más larga que un pulso, saturación, un intervalo implausible para la especie o una presión de
pulso menor de 5 mmHg. Hay saturación cuando 3 o más pulsos tienen una meseta (3 o más muestras seguidas) en el máximo
o en el mínimo exactos del registro; entonces se retiran todos los pulsos que tocan ese nivel. Queda **REQUIERE
REVISIÓN** si su forma difiere del pulso mediano, su intervalo difiere más de un 25 % de la mediana local (los 5
intervalos a cada lado), su pie está junto a un hueco o su PAS o PAD salen de los límites de plausibilidad (que solo
avisan de una unidad o calibración probablemente erróneas; no son rangos de normalidad). Un cambio de frecuencia
sostenido, por ejemplo tras un fármaco, no deja los pulsos en revisión.

## Arterial o ventricular

Con la unidad determinada, una diastólica mediana menor de 15 mmHg y una presión de pulso mayor del 75 % de la
sistólica indican presión ventricular: si eligió «arterial», el programa avisa. En presión ventricular, «PAS» es la
sistólica del ventrículo, «PAD» la telediastólica y dP/dt describe contracción y relajación. Con el tipo
«ventricular», los límites de plausibilidad son amplios (sistólica de 30 a 300 mmHg, telediastólica de −20 a 60
mmHg): solo detectan una unidad o una calibración erróneas.

## Verificación

Corpus sintético con verdad conocida por especie (limpio, ruido, deriva, saturación, pulsos incompletos, cambios de
frecuencia, amplitudes variables, ventricular). En validación: detección 1,0 de sensibilidad y 0,995 de VPP; error
medio de PAS, PAD y PAM de 0,68, 0,02 y 0,04 mmHg en señal limpia; ningún pulso malo entregado como automático;
ningún pulso bueno retenido ni marcado sin motivo. La PAS se mide sobre la señal suavizada (pasa bajos de 25, 60 y
90 Hz) y queda entre 0,5 y 0,9 mmHg por debajo de la verdadera en los ejemplos. No hay todavía validación con
registros reales del laboratorio.
