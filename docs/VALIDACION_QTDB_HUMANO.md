# Concordancia con la PhysioNet QT Database (ECG humano, 0.5.0b1)

> Documento de N04, conservado. La auditoría, la partición en desarrollo y prueba y los resultados de 0.6.0rc1 están en `docs/VALIDACION_ECG_N05.md`.

> **Aviso.** Concordancia de la delimitación asistida con las marcas manuales de un anotador sobre una base pública. Es el nivel «A» de la matriz (concordancia con anotaciones de referencia), no una validación clínica ni experimental. Solo vale para ECG humano, con estos parámetros y este tipo de registros.

- Señalidor 0.5.0b1; perfil «ECG humano — investigación» con los parámetros base, sin ajustes.
- Base: QT Database 1.0.0 (Laguna P et al., Computers in Cardiology 1997;24:673-676; Goldberger AL et al., Circulation 2000;101:e215-e220), 105 registros de 15 min a 250 Hz, 2 derivaciones. Referencia: anotaciones manuales del anotador 1 (.q1c). Licencia Open Data Commons Attribution 1.0.
- Error = Señalidor − referencia (ms). «Disponibilidad»: puntos de referencia para los que Señalidor dio un valor (en los demás lo informa como no disponible, que es lo que debe hacer cuando no hay onda clara).
- Tolerancia 2·σ_CSE: límites de la CSE Working Party tal como los tabula Martínez JP et al., IEEE Trans Biomed Eng 2004;51:570-581. Criterio habitual: DE del error ≤ 2·σ_CSE.
- Script: `tools/validar_qtdb.py` (52 s).

## Derivación 1 de cada registro (sola)

Latidos anotados: 3623 · emparejados con un R detectado (≤ 100 ms): 3581 (98.8 %).

| Punto | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) | 2·σ_CSE (ms) | DE ≤ 2·σ_CSE |
|---|---|---|---|---|---|---|
| P_inicio | 3169 | 90.5 % | 32.2 ± 37.4 | 23.2 / 86.0 | 10.2 | no |
| QRS_inicio | 3581 | 96.1 % | 7.9 ± 13.8 | 8.0 / 24.0 | 6.5 | no |
| QRS_fin | 3581 | 96.1 % | -8.3 ± 27.1 | 8.0 / 44.0 | 11.6 | no |
| T_pico | 3501 | 82.3 % | -4.2 ± 65.1 | 8.0 / 100.0 | — | — |
| T_fin | 3501 | 82.3 % | -23.6 ± 70.8 | 22.0 / 111.7 | 30.6 | no |

| Intervalo | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) |
|---|---|---|---|---|
| QRS | 3581 | 96.1 % | -16.1 ± 28.7 | 16.0 / 56.0 |
| QT | 3501 | 79.3 % | -30.9 ± 69.1 | 27.9 / 117.4 |
| PR | 3169 | 90.5 % | -24.3 ± 37.3 | 19.5 / 74.2 |
| TQ | 3082 | 80.1 % | 28.0 ± 65.0 | 27.4 / 113.4 |

## Derivación 2 de cada registro (sola)

Latidos anotados: 3623 · emparejados con un R detectado (≤ 100 ms): 3562 (98.3 %).

| Punto | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) | 2·σ_CSE (ms) | DE ≤ 2·σ_CSE |
|---|---|---|---|---|---|---|
| P_inicio | 3172 | 87.4 % | 29.0 ± 37.4 | 25.9 / 73.2 | 10.2 | no |
| QRS_inicio | 3562 | 93.5 % | 10.6 ± 14.9 | 12.0 / 28.0 | 6.5 | no |
| QRS_fin | 3562 | 93.5 % | -1.4 ± 25.2 | 12.0 / 36.0 | 11.6 | no |
| T_pico | 3481 | 89.5 % | -8.9 ± 64.9 | 12.0 / 104.0 | — | — |
| T_fin | 3481 | 89.5 % | -23.2 ± 81.6 | 25.7 / 144.1 | 30.6 | no |

| Intervalo | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) |
|---|---|---|---|---|
| QRS | 3562 | 93.5 % | -12.0 ± 27.7 | 12.0 / 48.0 |
| QT | 3481 | 83.1 % | -31.0 ± 76.4 | 32.6 / 132.3 |
| PR | 3172 | 87.4 % | -19.3 ± 38.2 | 22.3 / 64.7 |
| TQ | 3081 | 83.2 % | 27.9 ± 73.4 | 32.5 / 126.4 |

## Mejor derivación por latido y punto (optimista; solo para comparar con la bibliografía)

Latidos anotados: 3623 · emparejados con un R detectado (≤ 100 ms): 3608 (99.6 %).

| Punto | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) | 2·σ_CSE (ms) | DE ≤ 2·σ_CSE |
|---|---|---|---|---|---|---|
| P_inicio | 3194 | 97.0 % | 23.6 ± 32.3 | 17.3 / 58.9 | 10.2 | no |
| QRS_inicio | 3608 | 98.5 % | 6.5 ± 11.9 | 4.0 / 20.0 | 6.5 | no |
| QRS_fin | 3608 | 98.5 % | -6.3 ± 24.9 | 8.0 / 36.0 | 11.6 | no |
| T_pico | 3527 | 95.5 % | -6.5 ± 58.1 | 8.0 / 68.0 | — | — |
| T_fin | 3527 | 95.5 % | -20.7 ± 69.4 | 16.5 / 98.4 | 30.6 | no |

| Intervalo | n ref. | Disponibilidad | Media ± DE (ms) | |error| mediana / p90 (ms) |
|---|---|---|---|---|
| QRS | 3608 | 98.5 % | -13.1 ± 27.3 | 8.0 / 52.0 |
| QT | 3527 | 91.6 % | -29.4 ± 69.0 | 23.7 / 106.5 |
| PR | 3194 | 97.0 % | -15.9 ± 31.7 | 13.9 / 50.4 |
| TQ | 3134 | 91.6 % | 27.3 ± 65.5 | 23.8 / 103.9 |

## Interpretación

- **Detección de R:** el 98,3–98,8 % de los latidos anotados tiene un R detectado a ≤ 100 ms con una sola derivación (99,6 % con la mejor de las dos).
- **Delineación asistida:** ningún punto cumple el criterio CSE (DE del error ≤ 2·σ_CSE).
  - Inicio y fin del QRS: la mediana del error absoluto es baja (8–12 ms), pero una fracción de latidos tiene errores grandes (p90 de 24 a 44 ms).
  - Fin de T: mediana de 22–26 ms y p90 de más de 100 ms. El método de la tangente escoge a veces otro rasgo (una onda T bifásica o aplanada, la onda U).
  - Inicio de P: sale en promedio unos 30 ms más tarde que la referencia.
- **Sesgos sistemáticos frente a este anotador:** QT unos 31 ms más corto, QRS 12–16 ms más corto y PR 19–24 ms más corto. TQ resulta unos 28 ms más largo, consecuencia directa de un fin de T temprano.
- **Comparación con la bibliografía:** delineadores publicados, como el de ondículas de Martínez et al. 2004, logran errores mucho menores en esta misma base. La delineación asistida de Señalidor es más simple y **no** está a ese nivel.

### Consecuencias para el uso

1. En ECG humano, PR, QRS, QT, QTc, Tp–Te y TQ asistidos **no deben usarse sin revisar los marcadores latido a latido**. El programa ya los deja «pendiente de revisión»; esta validación muestra por qué.
2. El flujo recomendado es:
   - fijar los fiduciales sobre el latido promedio y trasladarlos (panel ECG › «Promedio de latidos y calidad…»);
   - revisar en la vista detallada con la bandeja de revisión;
   - corregir lo que haga falta.
   Los valores corregidos y marcados como revisados son los que deben informarse.
3. La frecuencia cardíaca y los RR dependen solo de R y son fiables en esta base.

### Lo que esta validación no permite

- No se ajustó ningún parámetro para acercarse a la referencia. Hacerlo con esta base y evaluar con la misma sería sobreajustar. Una mejora del algoritmo debería separar registros de desarrollo y de prueba y mantener la prueba sin tocar.
- La referencia es un único anotador (q1c), en tramos seleccionados por los autores de la base. Los registros son de bases clínicas antiguas (MIT-BIH, European ST-T y otras), no de los equipos del laboratorio.
- No dice nada de rata ni de ratón.

### Hallazgo corregido gracias a esta validación

A 250 Hz, la onda T asistida no daba ningún resultado. La ventana basal de 10 ms quedaba en 2 muestras y el criterio pedía 3. Corregido en N04 (`analysis/ecg.py`, mínimo de 3 muestras). A 1 kHz o más, como en los registros de rata, el resultado no cambia: el ECG real de rata de N02 da los mismos valores y la verificación sintética sigue en 94/94.

### Reproducir

1. Descargar `RECORDS` y, por registro, `.hea`, `.dat` y `.q1c` de https://physionet.org/files/qtdb/1.0.0/ en una carpeta fuera del repositorio (en este equipo: `%USERPROFILE%\efanalyzer_datos\physionet_qtdb`, con `SHA256SUMS.txt`).
2. Ejecutar `python tools/validar_qtdb.py CARPETA docs/VALIDACION_QTDB_HUMANO.md --json resultados.json`.
