# Detección por forma: caracterización con señales sintéticas

Algoritmo `morfologica-2` con sus parámetros por defecto ({'k': 8.0, 'detrend_ms': 200.0, 'merge_ms': 5.0, 'min_dur_ms': 0.3, 'max_dur_ms': 80.0, 'return_ms': 20.0, 'refractory_ms': 20.0, 'pre_ms': 2.0, 'sat_ms': 0.5, 'max_events': 100000}).
Señales: respuestas bifásicas de pico a pico 2 mV a 10000 Hz, 30 s, tiempos aleatorios irregulares (separación ≥ 60 ms), 5 semillas por caso. El ruido es gaussiano, en % del pico de una fase.
Un acierto es un evento detectado a ≤ 10 ms del inicio verdadero; un duplicado, un segundo evento cerca del mismo verdadero. En los pares a 8 ms solo el primero cuenta como verdadero: el segundo cae dentro del refractario (20 ms) y se une al primero; contarlo aparte sería un duplicado.
Lectura: con k = 8 se detecta lo que supera 8 veces el ruido robusto; con fases de 1 mV y ruido del 15 % (1/0,15 ≈ 6,7 veces) casi nada se detecta, por diseño (baje k si hace falta, con más riesgo de falsos positivos). Los artefactos aislados no crean eventos, pero si caen dentro de la ventana de una respuesta inflan su pico a pico (error máximo de la tabla): el control de calidad los marca como saltos. El pico a pico tiene sesgo positivo con ruido (máximo de una ventana ruidosa).
El error de inicio compara el comienzo detectado con el tiempo del estímulo del generador (la respuesta sintética empieza unos ms después), por eso es positivo: describe el desfase, no un error de detección.

| Caso | Verdaderos | Aciertos | Omisiones | Falsos positivos | Duplicados | Error medio del inicio (ms) | Error medio pico a pico (mV) | Error máx. pico a pico (mV) |
|---|---|---|---|---|---|---|---|---|
| ruido 1 % del pico | 273 | 273 | 0 | 0 | 0 | 2.700 | 0.0051 | 0.0469 |
| ruido 5 % | 273 | 273 | 0 | 0 | 0 | 3.238 | 0.0798 | 0.2449 |
| ruido 10 % | 273 | 273 | 0 | 0 | 0 | 3.628 | 0.2001 | 0.4924 |
| ruido 15 % | 273 | 7 | 266 | 0 | 0 | 4.059 | 0.6120 | 0.7399 |
| ruido 25 % | 273 | 0 | 273 | 0 | 0 | — | — | — |
| polaridad invertida, ruido 5 % | 273 | 273 | 0 | 0 | 0 | 3.235 | 0.0769 | 0.2251 |
| 20 artefactos de una muestra (20× el pico), ruido 5 % | 273 | 273 | 0 | 0 | 0 | 3.238 | 0.2153 | 19.0371 |
| 10 pares a 8 ms (dentro del refractario), ruido 5 % | 273 | 273 | 0 | 0 | 0 | 3.239 | 0.0871 | 0.2454 |
| sin eventos, ruido 5 % | 0 | 0 | 0 | 0 | 0 | — | — | — |

## Otras formas, amplitudes y densidades

Mismo detector y parámetros. Tolerancia de 12 ms respecto al estímulo del generador. El error de pico a pico compara la medida sobre la señal con ruido con la misma medida sobre la señal sin ruido en el mismo evento (aísla el efecto del ruido).

| Caso | Verdaderos | Aciertos | Omisiones | Falsos positivos | Duplicados | Error medio del inicio (ms) | Error medio pico a pico (mV) | Error máx. pico a pico (mV) |
|---|---|---|---|---|---|---|---|---|
| monofásica positiva, ruido 2 % | 274 | 274 | 0 | 0 | 0 | — | 0.0648 | 0.1130 |
| trifásica, ruido 2 % | 274 | 274 | 0 | 0 | 0 | — | 0.0292 | 0.1055 |
| larga (≈45 ms), ruido 2 % | 260 | 260 | 0 | 0 | 0 | — | 0.0718 | 0.1101 |
| trifásica con amplitudes variables (×e^N(0;0,6)), ruido 2 % | 274 | 274 | 0 | 0 | 0 | — | 0.0280 | 0.0947 |
| pocos eventos (3 en 30 s), monofásica | 15 | 15 | 0 | 0 | 0 | — | 0.0611 | 0.1047 |
| muchos eventos (≈1 cada 70 ms), monofásica | 1733 | 1733 | 0 | 0 | 0 | — | 0.0639 | 0.1338 |

Estas cifras describen el comportamiento con estas señales artificiales; no son una exactitud con respuestas reales, que siguen sin referencia.
