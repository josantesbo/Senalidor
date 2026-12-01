# Verificación con señales sintéticas

> **Aviso.** Señales artificiales con solución conocida. Esto comprueba la implementación, no constituye validación experimental ni equivalencia con LabChart.

- Generado: 2026-11-11T19:13:01
- Señalidor 0.7.0rc1 · Python 3.11.9 · NumPy 2.4.6
- Script: `tools/verificacion_sintetica.py` · Datos: `datos_sinteticos/`
- Resultado: **93/94 criterios cumplidos**

| Archivo | Medida | Esperado | Obtenido | Tolerancia | Unidad | Resultado | Nota |
|---|---|---:|---:|---:|---|---|---|
| bifasicos_limpios_10kHz.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_limpios_10kHz.txt | ev1 pico a pico | 1.8 | 1.8 | 0.0001 | mV | PASA |  |
| bifasicos_limpios_10kHz.txt | ev1 duración entre picos | 4 | 4 | 0.1 | ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev1 área neta | 0.300795 | 0.300795 | 0.001 | mV·ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev2 pico a pico | 0.9 | 0.9 | 0.0001 | mV | PASA |  |
| bifasicos_limpios_10kHz.txt | ev2 duración entre picos | 4 | 4 | 0.1 | ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev2 área neta | 0.150398 | 0.150397 | 0.001 | mV·ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev3 pico a pico | 3.6 | 3.6 | 0.0001 | mV | PASA |  |
| bifasicos_limpios_10kHz.txt | ev3 duración entre picos | 4 | 4 | 0.1 | ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev3 área neta | 0.601591 | 0.60159 | 0.001 | mV·ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev4 pico a pico | 2.7 | 2.7 | 0.0001 | mV | PASA |  |
| bifasicos_limpios_10kHz.txt | ev4 duración entre picos | 4 | 4 | 0.1 | ms | PASA |  |
| bifasicos_limpios_10kHz.txt | ev4 área neta | 0.451193 | 0.451192 | 0.001 | mV·ms | PASA |  |
| bifasicos_basal_desplazada.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_basal_desplazada.txt | ev1 pico a pico | 1.8 | 1.7992 | 0.001 | mV | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev1 duración entre picos | 4 | 4 | 0.1 | ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev1 área neta | 0.338595 | 0.338594 | 0.001 | mV·ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV); esperado incluye residuo analítico de la deriva |
| bifasicos_basal_desplazada.txt | ev2 pico a pico | 0.9 | 0.8992 | 0.001 | mV | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev2 duración entre picos | 4 | 4 | 0.1 | ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev2 área neta | 0.188198 | 0.188198 | 0.001 | mV·ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV); esperado incluye residuo analítico de la deriva |
| bifasicos_basal_desplazada.txt | ev3 pico a pico | 3.6 | 3.5992 | 0.001 | mV | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev3 duración entre picos | 4 | 4 | 0.1 | ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev3 área neta | 0.639391 | 0.63939 | 0.001 | mV·ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV); esperado incluye residuo analítico de la deriva |
| bifasicos_basal_desplazada.txt | ev4 pico a pico | 2.7 | 2.6992 | 0.001 | mV | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev4 duración entre picos | 4 | 4 | 0.1 | ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV) |
| bifasicos_basal_desplazada.txt | ev4 área neta | 0.488993 | 0.488992 | 0.001 | mV·ms | PASA | desplazamiento 2,5 mV + deriva 0,2 mV/s; basal pre-evento constante (pico a pico: error de deriva ≤ 0,2 mV/s × 4 ms = 0,8 µV); esperado incluye residuo analítico de la deriva |
| bifasicos_ruido_60Hz_artefacto.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_ruido_60Hz_artefacto.txt | ev1 pico a pico | 1.8 | 1.89758 | 0.2 | mV | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev1 duración entre picos | 4 | 4.1 | 0.3 | ms | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev2 pico a pico | 0.9 | 0.900858 | 0.2 | mV | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev2 duración entre picos | 4 | 4 | 0.3 | ms | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev3 pico a pico | 3.6 | 3.56638 | 0.2 | mV | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev3 duración entre picos | 4 | 4 | 0.3 | ms | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev4 pico a pico | 2.7 | 2.62005 | 0.2 | mV | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_ruido_60Hz_artefacto.txt | ev4 duración entre picos | 4 | 4 | 0.3 | ms | PASA | notch 60 Hz + pasa bajos 1 kHz; ruido DE 0,05 mV: el máximo sobre ruido sesga el pico a pico hacia arriba, tolerancia ±0,2 mV y ±0,3 ms |
| bifasicos_fs1000Hz.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_fs1000Hz.txt | ev1 pico a pico | 1.8 | 1.8 | 0.002 | mV | PASA |  |
| bifasicos_fs1000Hz.txt | ev1 duración entre picos | 7 | 7 | 1 | ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev1 área neta | 0.501326 | 0.501154 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev2 pico a pico | 0.9 | 0.9 | 0.002 | mV | PASA |  |
| bifasicos_fs1000Hz.txt | ev2 duración entre picos | 7 | 7 | 1 | ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev2 área neta | 0.250663 | 0.250577 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev3 pico a pico | 3.6 | 3.6 | 0.002 | mV | PASA |  |
| bifasicos_fs1000Hz.txt | ev3 duración entre picos | 7 | 7 | 1 | ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev3 área neta | 1.00265 | 1.00231 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev4 pico a pico | 2.7 | 2.7 | 0.002 | mV | PASA |  |
| bifasicos_fs1000Hz.txt | ev4 duración entre picos | 7 | 7 | 1 | ms | PASA |  |
| bifasicos_fs1000Hz.txt | ev4 área neta | 0.751988 | 0.751731 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs4000Hz.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_fs4000Hz.txt | ev1 pico a pico | 1.8 | 1.8 | 0.002 | mV | PASA |  |
| bifasicos_fs4000Hz.txt | ev1 duración entre picos | 7 | 7 | 0.25 | ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev1 área neta | 0.501326 | 0.501239 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev2 pico a pico | 0.9 | 0.9 | 0.002 | mV | PASA |  |
| bifasicos_fs4000Hz.txt | ev2 duración entre picos | 7 | 7 | 0.25 | ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev2 área neta | 0.250663 | 0.25062 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev3 pico a pico | 3.6 | 3.6 | 0.002 | mV | PASA |  |
| bifasicos_fs4000Hz.txt | ev3 duración entre picos | 7 | 7 | 0.25 | ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev3 área neta | 1.00265 | 1.00248 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev4 pico a pico | 2.7 | 2.7 | 0.002 | mV | PASA |  |
| bifasicos_fs4000Hz.txt | ev4 duración entre picos | 7 | 7 | 0.25 | ms | PASA |  |
| bifasicos_fs4000Hz.txt | ev4 área neta | 0.751988 | 0.751859 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs20000Hz.txt | n eventos detectados | 4 | 4 | 0 |  | PASA | umbral 2,5 V en canal de estímulo |
| bifasicos_fs20000Hz.txt | ev1 pico a pico | 1.8 | 1.8 | 0.002 | mV | PASA |  |
| bifasicos_fs20000Hz.txt | ev1 duración entre picos | 7 | 7 | 0.05 | ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev1 área neta | 0.501326 | 0.501246 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev2 pico a pico | 0.9 | 0.9 | 0.002 | mV | PASA |  |
| bifasicos_fs20000Hz.txt | ev2 duración entre picos | 7 | 7 | 0.05 | ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev2 área neta | 0.250663 | 0.250623 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev3 pico a pico | 3.6 | 3.6 | 0.002 | mV | PASA |  |
| bifasicos_fs20000Hz.txt | ev3 duración entre picos | 7 | 7 | 0.05 | ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev3 área neta | 1.00265 | 1.00249 | 0.002 | mV·ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev4 pico a pico | 2.7 | 2.7 | 0.002 | mV | PASA |  |
| bifasicos_fs20000Hz.txt | ev4 duración entre picos | 7 | 7 | 0.05 | ms | PASA |  |
| bifasicos_fs20000Hz.txt | ev4 área neta | 0.751988 | 0.751869 | 0.002 | mV·ms | PASA |  |
| ECG_rata_360lpm.txt | n picos R | 118 | 118 | 0 |  | PASA | preajuste rata |
| ECG_rata_360lpm.txt | error máx. tiempo R | 0 | 0.166667 | 1 | ms | PASA |  |
| ECG_rata_360lpm.txt | FC media | 360 | 360 | 0.5 | lpm | PASA |  |
| ECG_humano_72lpm_ruido.txt | n picos R | 36 | 36 | 0 |  | PASA | preajuste humano |
| ECG_humano_72lpm_ruido.txt | error máx. tiempo R | 0 | 1 | 2 | ms | PASA |  |
| ECG_humano_72lpm_ruido.txt | FC media | 72 | 71.9992 | 0.5 | lpm | PASA |  |
| ECG_rata_360lpm.txt | fin de T (tangente): latidos disponibles | 118 | 118 | 5 |  | PASA | tolerancia: 5 % de latidos |
| ECG_rata_360lpm.txt | fin de T (tangente): error mediano | 0 | 0.0370463 | 0.5 | ms | PASA | ruido DE 0,01 mV; asistido (pendiente de revisión) |
| ECG_rata_360lpm.txt | fin de T (tangente): error máximo por latido | 0 | 1.26768 | 2 | ms | PASA | ruido DE 0,01 mV; asistido (pendiente de revisión) |
| ECG_rata_360lpm.txt | inicio de P (tangente): latidos disponibles | 118 | 118 | 5 |  | PASA | tolerancia: 5 % de latidos |
| ECG_rata_360lpm.txt | inicio de P (tangente): error mediano | 0 | 0.00155319 | 0.5 | ms | PASA | ruido DE 0,01 mV; asistido (pendiente de revisión) |
| ECG_rata_360lpm.txt | inicio de P (tangente): error máximo por latido | 0 | 1.51282 | 2 | ms | PASA | ruido DE 0,01 mV; asistido (pendiente de revisión) |
| ECG_humano_72lpm_ruido.txt | fin de T (trapecio): latidos disponibles | 36 | 35 | 1 |  | PASA | tolerancia: 5 % de latidos |
| ECG_humano_72lpm_ruido.txt | fin de T (trapecio): error mediano | 0 | -1 | 5 | ms | PASA | notch 50 Hz + pasa altos 1 Hz previos; ruido DE 0,02 mV y deriva 0,3 mV: errores por latido de hasta ~15 ms |
| ECG_humano_72lpm_ruido.txt | fin de T (trapecio): error máximo por latido | 0 | 18 | 20 | ms | PASA | notch 50 Hz + pasa altos 1 Hz previos; ruido DE 0,02 mV y deriva 0,3 mV: errores por latido de hasta ~15 ms |
| ECG_humano_72lpm_ruido.txt | inicio de P (trapecio): latidos disponibles | 36 | 36 | 1 |  | PASA | tolerancia: 5 % de latidos |
| ECG_humano_72lpm_ruido.txt | inicio de P (trapecio): error mediano | 0 | -7.21645e-13 | 5 | ms | PASA | notch 50 Hz + pasa altos 1 Hz previos; ruido DE 0,02 mV y deriva 0,3 mV: errores por latido de hasta ~15 ms |
| ECG_humano_72lpm_ruido.txt | inicio de P (trapecio): error máximo por latido | 0 | 67 | 20 | ms | FALLA | notch 50 Hz + pasa altos 1 Hz previos; ruido DE 0,02 mV y deriva 0,3 mV: errores por latido de hasta ~15 ms |
| tabla_coma_decimal.csv | fs deducida | 5000 | 5000 | 1e-06 | Hz | PASA | separador ';', decimal ',' |
| tabla_coma_decimal.csv | ev2 pico a pico | 4 | 4 | 0.0001 | mV | PASA | 8 cifras significativas en el CSV |
