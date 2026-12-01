# Caracterización con señales sintéticas

> **Aviso.** Simulación con los modelos sintéticos del proyecto. Describe cómo se degradan los algoritmos con el ruido en esos modelos; no sustituye la validación con registros reales.

- Generado: 2026-10-22T22:39:36 · efanalyzer 0.1.0.dev0 · Python 3.11.9 · NumPy 2.4.6
- Script: `tools/caracterizacion_sintetica.py` · semillas (11, 12, 13) · duración de cálculo 2 s

## Detección de R (preajuste rata)

ECG gaussiano tipo rata, 360 lpm con variación de RR (DE 8 ms), fs 2 kHz, R = 1 mV, deriva 0,2 mV a 0,3 Hz y 60 Hz de 0,05 mV, 30 s por semilla. Acierto si el R detectado está a ≤ 10 ms del verdadero.

| Ruido DE (mV) | Sensibilidad | VPP | Error mediano (ms) | Error P95 (ms) | R verdaderos |
|---:|---:|---:|---:|---:|---:|
| 0.01 | 1.0000 | 1.0000 | 0.142 | 0.375 | 533 |
| 0.05 | 1.0000 | 1.0000 | 0.142 | 0.373 | 533 |
| 0.1 | 1.0000 | 1.0000 | 0.154 | 0.414 | 533 |
| 0.2 | 1.0000 | 0.9981 | 0.194 | 0.583 | 533 |
| 0.3 | 1.0000 | 0.9944 | 0.285 | 0.731 | 533 |
| 0.5 | 0.9681 | 0.9117 | 0.434 | 1.229 | 533 |

## Fin de T e inicio de P asistidos (modelo rata)

fs 4 kHz, 360 lpm, 10 s por semilla. Referencias analíticas: fin de T = R + 49 ms; inicio de P = R − 43 ms. Disponibles = fracción de latidos con valor (el resto queda como no disponible).

| Ruido DE (mV) | T disponibles | T error mediano (ms) | T error P95 (ms) | P disponibles | P error mediano (ms) | P error P95 (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.005 | 1.000 | 0.170 | 0.452 | 1.000 | 0.197 | 0.564 |
| 0.01 | 1.000 | 0.190 | 0.584 | 1.000 | 0.419 | 1.021 |
| 0.02 | 1.000 | 0.328 | 0.982 | 1.000 | 0.897 | 1.925 |
| 0.05 | 1.000 | 0.806 | 2.000 | 0.937 | 1.990 | 10.651 |

## Sesgo del pico a pico en evocados

Potencial bifásico de 2 mV pico a pico (σ = 0,6 ms), fs 10 kHz, 30 eventos × 3 semillas. Sesgo = media de (medido − 2 mV). «Pasa bajos» aplica Butterworth de 1 kHz antes de medir; «promedio» mide la media de las 30 respuestas alineadas.

| Ruido DE (mV) | Sesgo sin filtrar | DE sin filtrar | Sesgo con pasa bajos | DE con pasa bajos | Sesgo del promedio |
|---:|---:|---:|---:|---:|---:|
| 0 | -0.0000 | 0.0000 | -0.0037 | 0.0000 | -0.0000 |
| 0.02 | +0.0182 | 0.0210 | -0.0043 | 0.0117 | -0.0018 |
| 0.05 | +0.0762 | 0.0470 | -0.0047 | 0.0293 | -0.0016 |
| 0.1 | +0.1935 | 0.0871 | -0.0002 | 0.0584 | +0.0029 |
| 0.2 | +0.4691 | 0.1702 | +0.0232 | 0.1124 | +0.0211 |

Lectura: el máximo y el mínimo tomados sobre ruido sesgan el pico a pico hacia arriba; filtrar o promediar reduce ese sesgo. Las cifras dependen del modelo sintético y no deben trasladarse sin más a registros reales.
