# Validación sintética del análisis automático

Generado por `tools/validar_automatico_sintetico.py` con Señalidor 0.4.0b1. Lote sin perfil ni tabla de diseño sobre `datos_sinteticos/`, comparado con `SINTETICO_soluciones.json`. Son señales sintéticas: demuestran que la cadena automática recupera valores construidos, no que sea válida en registros reales.

## Evocados

| Archivo | Eventos detectados / esperados | Falsos | Error máx. pico + | Error máx. pico − | Error máx. pico a pico |
|---|---|---|---|---|---|
| SINTETICO_bifasicos_basal_desplazada.txt | 4 / 4 | 0 | 0.0019 | 0.0027 | 0.0008 |
| SINTETICO_bifasicos_fs1000Hz.txt | 4 / 4 | 0 | 3.05e-09 | 3.05e-09 | 0 |
| SINTETICO_bifasicos_fs20000Hz.txt | 4 / 4 | 0 | 6.35e-10 | 6.35e-10 | 0 |
| SINTETICO_bifasicos_fs4000Hz.txt | 4 / 4 | 0 | 1.05e-09 | 1.05e-09 | 0 |
| SINTETICO_bifasicos_limpios_10kHz.txt | 4 / 4 | 0 | 0 | 0 | 0 |
| SINTETICO_bifasicos_ruido_60Hz_artefacto.txt | 4 / 4 | 0 | 0.399 | 0.174 | 0.391 |
| SINTETICO_bifasicos_ruido_60Hz_artefacto.txt · notch automático | 4 / 4 | 0 | 0.0809 | 0.125 | 0.201 |
| SINTETICO_tabla_coma_decimal.csv | sin canal de estímulo ni comentarios: no medible automáticamente (esperado) | | | | |
| SINTETICO_tres_canales.txt | 5 / 5 | 0 | 0.0286 | 0.0646 | 0.0679 |

## ECG

| Archivo | R emparejados / esperados (±2 ms) | R de más | FC media (lpm) | FC nominal |
|---|---|---|---|---|
| SINTETICO_ECG_humano_72lpm_ruido.txt | 36 / 36 | 0 | 72.0 | 72 |
| SINTETICO_ECG_rata_360lpm.txt | 118 / 118 | 0 | 360.0 | 360 |
| SINTETICO_tres_canales.txt | 23 / 23 | 0 | 300.0 | 300 |

## Pares de pulsos

| Archivo | Pares detectados / construidos | Intervalo (ms) medido / construido | P2/P1 medido / construido |
|---|---|---|---|
| SINTETICO_pares_facilitacion.txt | 11 / 11 | 30 / 30 | 1.502 / 1.5 |

## Curva entrada-salida y periodos

| Archivo | I50 (V) medido / construido | k (V) medido / construido | 2.º periodo, % del 1.º (todas las intensidades) | ídem, intensidad mayor | FC por periodo (lpm) medida / construida |
|---|---|---|---|---|---|
| SINTETICO_curva_y_farmaco.txt | 2.19 / 2.2 | 0.362 / 0.35 | 56.3 | 50.1 (construido 50) | 360 → 298 / 360 → 300 |

Sobre todas las intensidades el porcentaje queda por encima del construido: en las intensidades sin respuesta el pico a pico es ruido, que el «fármaco» no reduce. El efecto se lee en cada intensidad (tabla «periodos» por condición).

Resultado: sin discrepancias en la detección.

Con interferencia de red el programa mide además un canal con notch automático (fila «notch automático»); el error del original refleja la interferencia de 0,2 mV construida en esa señal.
