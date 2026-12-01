# Validación ECG N05: concordancia con la PhysioNet QT Database

> **Aviso.** Es concordancia con las marcas manuales de un anotador sobre una base pública: el nivel «A» de la matriz. No es una validación clínica ni experimental. Solo vale para ECG humano, a 250 Hz, con los tipos de registro de la base. No dice nada de rata ni de ratón.

Señalidor 0.6.0rc1 frente a 0.5.0b1. Base: QT Database 1.0.0 (Laguna P et al., Computers in Cardiology 1997;24:673-676; Goldberger AL et al., Circulation 2000;101:e215-e220; ODC-By 1.0).

Datos en `%USERPROFILE%\efanalyzer_datos\physionet_qtdb`, verificados con su `SHA256SUMS.txt` al empezar la misión. Los resultados (JSON, con huellas) están en `%USERPROFILE%\efanalyzer_datos\qtdb_N05` y no van en el repositorio.

## 1. Auditoría del contraste de N04

| Aspecto | Comprobado | Observación |
|---|---|---|
| Registros | 105 con anotaciones `.q1c` (anotador 1); 2 derivaciones, 250 Hz, 15 min | todos a 250 Hz: no se puede estratificar por frecuencia de muestreo |
| Latidos de referencia | 3623, unos 30 por registro, elegidos por los autores de la base | no son todos los latidos del registro |
| Emparejamiento | R detectado más cercano a ≤ 100 ms del pico QRS anotado | sin emparejar = R no detectado (98,3–98,8 % emparejados por derivación) |
| Exclusiones | ningún registro excluido; 0 fallos de lectura | — |
| Valores que Señalidor no da | cuentan como «no disponibles» y no como error | una versión que da menos valores podría parecer más exacta. Por eso en N05 se informa la disponibilidad y se compara sobre los mismos latidos (§4) |
| Ondas T bifásicas | pico = primera T anotada, fin = última | criterio de N04, conservado |
| Estadística de N04 | media ± DE sobre latidos agrupados | los latidos de un registro no son independientes: N05 añade IC 95 % por bootstrap de registros |
| «Mejor derivación» | elige la derivación con menor error, conociendo la referencia | optimista. No se usó para ninguna decisión |
| Ajuste en N04 | ninguno | correcto, pero solo con la base completa no se podía mejorar sin sobreajustar |
| Un solo anotador | `.q2c` solo existe en 11 registros | no se estimó la variabilidad entre anotadores |

**Sesgo QT de −31 ms (N04).** Es la suma de dos sesgos: fin de T unos 23 ms antes que el anotador e inicio de QRS unos 8 ms después (−23,6 − 7,9 ≈ −31,5).

En el conjunto de desarrollo, el fin de T se adelantaba unos 14 ms incluso cuando el pico de T estaba bien situado (|error| ≤ 20 ms). Es el sesgo conocido de la tangente, que corta la basal antes de que la onda vuelva a ella. El resto venía de errores groseros (|error| > 50 ms en el 23 % de los latidos), concentrados por registro y derivación: 20 pares registro-derivación suman el 77 % de los errores groseros del pico de T.

La revisión visual de los casos extremos mostró cuatro patrones:

- fin de QRS detenido en la muesca de la onda S, y la onda S tomada como T (sel308);
- T plana o de baja amplitud con una referencia ambigua (sel45, sele0114);
- ruido con T casi invisible (sel48).

## 2. Partición y protección del conjunto final

- `tools/particion_qtdb.py` → `docs/PARTICION_QTDB_N05.json`, guardada en Git (commit 5c11be3) **antes de cualquier ajuste**.
- La unidad es el grupo de posibles registros del mismo paciente:
  - European ST-T: misma edad y sexo en la cabecera, 9 grupos de 2–4 registros;
  - resto: un grupo por registro.
- 94 grupos, estratificados por base de origen; semilla 20261105. Desarrollo: 62 registros. Prueba: 43 (huella de la lista `0352fe0c…`).
- `tools/validar_qtdb.py --conjunto prueba` exige `--final` (lo comprueba `tests/test_n05_ecg.py`).
- El conjunto de prueba se evaluó **una sola vez**, con la candidata ya congelada (commit 1162ed5), y a la vez con el código exacto de 0.5.0b1 (worktree de 7e089d0). Después no se cambió ningún parámetro de la delimitación asistida.

## 3. Cambios ensayados en desarrollo

Siete configuraciones en total, todas en los 62 registros de desarrollo.

| Ensayo | Resultado en desarrollo (derivación 1) | Decisión |
|---|---|---|
| Tangente (0.5.0b1) | fin de T −21,4 ms; inicio de P +28,9 ms | referencia |
| Trapecio para fin de T e inicio de P (Vázquez-Seisdedos 2011) | fin de T +1,4; inicio de P +1,0 | aceptado |
| Tramo sostenido del QRS: 12, 16 o 24 ms | menos errores groseros en el fin de QRS (11,6 → 6,8 / 5,8 / 4,4 %), pero un 7–13 % menos de disponibilidad | solo combinado con la búsqueda ampliada |
| 12 ms + búsqueda ±0,14 s | fin de QRS con 8,2 % de errores groseros y más disponibilidad que la base | aceptado |
| Referencia del trapecio en P acotada a 80 ms | en el ECG sintético con deriva, error típico del inicio de P de 14 ms (p10) frente a 37 ms | aceptado |
| Máxima pendiente de P a ≤ 40 ms del pico | empeora en desarrollo (+8 → +12,5 ms) y no resuelve el sintético | descartado |

Además se añadió una regla general: si el registro termina antes de media ventana de T y no hay latido siguiente, la onda T queda no disponible. Antes salía un falso pico en el borde del filtro.

Rata y ratón conservan la tangente y sus parámetros. En el ECG real de rata de N02 y en ECG sintéticos de rata y ratón a 1, 2 y 4 kHz, los resultados son **idénticos bit a bit** a los de 0.5.0b1 (huella de R, QRS, T y P por latido).

## 4. Resultado en el conjunto de prueba (43 registros, evaluación única)

Lectura de la derivación 1 (las dos derivaciones están en la tabla anexa):

| Medida | 0.5.0b1: media ± DE (ms) | 0.6.0rc1: media ± DE (ms) | |error| mediano antes → después | |error| > 50 ms antes → después |
|---|---|---|---|---|
| QT | −34,7 ± 50,4 | −9,3 ± 49,0 | 28,3 → 20,0 | 30,7 % → 20,0 % |
| Fin de T | −26,7 ± 49,6 | −2,7 ± 49,0 | 22,6 → 16,0 | 25,2 % → 19,1 % |
| Inicio de P | 36,1 ± 40,0 | 14,7 ± 41,0 | 26,8 → 12,0 | 25,1 % → 16,8 % |
| PR | −28,5 ± 40,2 | −8,1 ± 41,2 | 22,8 → 16,0 | 20,4 % → 13,3 % |
| TQ | 34,4 ± 50,8 | 9,2 ± 50,3 | 29,1 → 20,0 | 29,2 % → 19,9 % |
| QRS | −11,8 ± 26,3 | −6,6 ± 22,8 | 12,0 → 12,0 | 8,2 % → 5,0 % |
| Tp–Te | −19,3 ± 34,5 | 5,4 ± 45,7 | 23,1 → 16,0 | 15,4 % → 14,2 % |

- **QT:** el sesgo baja de −35/−31 ms a −9/−1 ms (derivaciones 1/2). Sobre los mismos latidos, el |error| medio baja 13 ms (IC 95 % −18 a −8) y 16 ms (−23 a −9).
- **Disponibilidad:** la de la onda T sube de 82–85 % a 90–91 %. La mejora no viene de descartar latidos difíciles.
- **Tp–Te:** resultado mixto. La mediana del |error| mejora, pero el sesgo cambia de signo y en la derivación 2 empeora (−10 → +18 ms; p90 70 → 84 ms).
- **Pico de T:** sin cambios en los latidos comunes. Los nuevos latidos disponibles tienen más errores groseros (15 % → 18 % en la derivación 1).
- **Criterio CSE:** **ningún punto lo cumple** (DE ≤ 2·σ_CSE) en ninguna versión. Las colas, por otra onda o lóbulo elegido, siguen siendo grandes.

Por base de origen (derivación 1, QT):

- mejora clara en European ST-T, MIT-BIH Arritmias, Supraventricular, Largo plazo y Muerte súbita;
- en ritmo sinusal normal el sesgo pasa de −13 a +10 ms, con la misma mediana del |error|;
- en Cambio ST (2 registros) empeora la mediana del |error| (15 → 28 ms);
- 26 de 42 registros tienen el |error mediano de QT| ≤ 20 ms.

Tabla y registros extremos en el anexo B.

## 5. Flujo recomendado: fijar en el promedio y trasladar

`tools/evaluar_traslado_qtdb.py` simula a un usuario que coloca cada fiducial **una vez por registro** sobre el latido promedio. Lo pone en la mediana de las marcas del anotador, así que es un usuario ideal. Después, `propagate_fiducials` lo traslada a cada latido con los parámetros de la interfaz. No se ajustó nada, así que se evaluaron los 105 registros.

| Punto (derivación 1) | Disponibilidad | Media ± DE (ms) | |error| mediano / p90 | 2·σ_CSE |
|---|---|---|---|---|
| Inicio de P | 97,9 % | 0,1 ± 13,6 | 8 / 20 | 10,2 |
| Inicio de QRS | 100 % | 0,3 ± 10,2 | 4 / 16 | 6,5 |
| Fin de QRS | 99,9 % | −0,3 ± 13,7 | 4 / 16 | 11,6 |
| Fin de T (plantilla de 0.5.0b1) | **58,9 %** | −0,6 ± 18,3 | 8 / 28 | 30,6 |
| Fin de T (plantilla N05) | **100 %** | −0,2 ± 20,2 | 8 / 28 | 30,6 |

- **Defecto corregido:** en humano, la plantilla de 0.5.0b1 (±0,45·RR) no alcanzaba el fin de T en un tercio de los latidos. Ahora cubre de −0,45·RR a +0,65·RR. Rata y ratón no cambian.
- Con la plantilla bien colocada, el traslado da en el fin de T una DE dentro de la tolerancia CSE, y errores medianos de 4–8 ms en todos los puntos. La DE incluye la variación latido a latido del propio anotador.
- **Lo que no mide:** cuánto se equivoca un usuario real al colocar la plantilla. Lo que demuestra es que el traslado no añade errores grandes y que la revisión de **una plantilla por registro** es mucho más eficaz que aceptar la delimitación asistida latido a latido.

## 5 bis. Detección de R: sensibilidad y valor predictivo positivo

`tools/deteccion_r_qtdb.py`, 105 registros, sin ajustes. En 65 registros los latidos anotados son consecutivos (ningún intervalo supera 1,6 veces la mediana). En ellos, todo R detectado dentro del tramo anotado que no empareja con un QRS anotado cuenta como falso positivo.

| Derivación | Sensibilidad (105 registros) | Sensibilidad en tramos consecutivos | Falsos positivos | VPP |
|---|---|---|---|---|
| 1 | 98,8 % | 98,7 % (1951 latidos) | 47 (en sel42 y sele0111) | 97,6 % |
| 2 | 98,3 % | 99,9 % | 4 (en sele0116) | 99,8 % |

Los falsos positivos de la derivación 1 no son latidos de más, sino R colocados en otra onda del mismo latido: unos 100 ms tras el R anotado en sel42 (onda S) y unos 240 ms en sele0111 (onda T). Cada uno va con un falso negativo. El RR sigue siendo normal, así que ningún aviso lo detecta: hay que comprobar sobre la plantilla que el R esté en el QRS.

## 6. Conclusiones para el uso

1. La detección de R y los intervalos RR y FC son fiables en esta base (98,3–98,8 % por derivación).
2. La delimitación asistida humana de 0.6.0rc1 tiene un sesgo pequeño, pero colas grandes. Sigue siendo **pendiente de revisión** y no debe informarse sin revisar.
3. Flujo recomendado:
   - fijar P, QRS y T sobre el latido promedio de cada registro y derivación, y trasladarlos;
   - revisar los dudosos en la bandeja de revisión;
   - informar los valores corregidos o revisados.
4. Los proyectos de 0.5.0b1 se abren con la tangente para que sus resultados se reproduzcan al recalcular. El selector «Fin de T e inicio de P» permite elegir el método.
5. **Sin evidencia todavía:** concordancia en rata y ratón, en ECG de los equipos del laboratorio, a otras frecuencias de muestreo y con otros anotadores.

## 7. Reproducir

```powershell
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
$q = "$env:USERPROFILE\efanalyzer_datos\physionet_qtdb"
& $py -I tools\particion_qtdb.py $q docs\PARTICION_QTDB_N05.json            # misma partición (semilla fija)
& $py -I tools\validar_qtdb.py $q - --conjunto desarrollo --procesos 8 --json dev.json
& $py -I tools\validar_qtdb.py $q - --conjunto prueba --final --procesos 8 --json prueba.json   # solo evaluación final
& $py -I tools\comparar_qtdb.py antes.json despues.json --md comparacion.md
& $py -I tools\evaluar_traslado_qtdb.py $q traslado.json --procesos 8
```

## Anexo A. Conjunto de desarrollo (62 registros), 0.5.0b1 frente a 0.6.0rc1

En `%USERPROFILE%\efanalyzer_datos\qtdb_N05\dev_comparacion.md`. Resumen en §3.

## Anexo B. Conjunto de prueba: tablas completas

### Conjunto de prueba (43 registros), evaluación única

#### Derivación 1

| Medida | Versión | Disponibilidad | Media ± DE (ms) | |e| mediana / p90 (ms) | |e| > 50 ms | DE ≤ 2·σ_CSE |
|---|---|---|---|---|---|---|
| P_inicio | antes | 91.6 % | 36.1 ± 40.0 | 26.8 / 91.2 | 25.1 % | no |
| P_inicio | después | 91.8 % | 14.7 ± 41.0 | 12.0 / 68.0 | 16.8 % | no |
| QRS_inicio | antes | 99.9 % | 7.7 ± 12.7 | 8.0 / 28.0 | 0.5 % | no |
| QRS_inicio | después | 99.9 % | 6.5 ± 12.5 | 8.0 / 24.0 | 0.3 % | no |
| QRS_fin | antes | 99.9 % | -4.1 ± 24.4 | 12.0 / 36.0 | 4.6 % | no |
| QRS_fin | después | 99.9 % | -0.1 ± 20.4 | 8.0 / 28.0 | 2.5 % | no |
| T_pico | antes | 82.5 % | -7.4 ± 50.2 | 8.0 / 78.8 | 15.0 % | — |
| T_pico | después | 90.9 % | -8.2 ± 54.4 | 8.0 / 96.0 | 18.4 % | — |
| T_fin | antes | 82.5 % | -26.7 ± 49.6 | 22.6 / 92.6 | 25.2 % | no |
| T_fin | después | 90.9 % | -2.7 ± 49.0 | 16.0 / 84.0 | 19.1 % | no |
| PR | antes | 91.6 % | -28.5 ± 40.2 | 22.8 / 82.2 | 20.4 % | — |
| PR | después | 91.8 % | -8.1 ± 41.2 | 16.0 / 60.0 | 13.3 % | — |
| QRS | antes | 99.9 % | -11.8 ± 26.3 | 12.0 / 48.0 | 8.2 % | — |
| QRS | después | 99.9 % | -6.6 ± 22.8 | 12.0 / 40.0 | 5.0 % | — |
| QT | antes | 82.3 % | -34.7 ± 50.4 | 28.3 / 103.2 | 30.7 % | — |
| QT | después | 90.8 % | -9.3 ± 49.0 | 20.0 / 88.0 | 20.0 % | — |
| TQ | antes | 82.3 % | 34.4 ± 50.8 | 29.1 / 104.4 | 29.2 % | — |
| TQ | después | 91.6 % | 9.2 ± 50.3 | 20.0 / 92.0 | 19.9 % | — |

Latidos medidos por las dos versiones: diferencia de la media del |error| (después − antes; negativo = mejora).

| Medida | Latidos (registros) | Diferencia (ms) | IC 95 % (bootstrap de registros) |
|---|---|---|---|
| P_inicio | 1291 (41 reg.) | -12.4 | -15.3 a -9.5 |
| QRS_inicio | 1499 (43 reg.) | -0.7 | -1.2 a -0.2 |
| QRS_fin | 1499 (43 reg.) | -2.5 | -4.9 a -0.6 |
| T_pico | 1209 (42 reg.) | -0.0 | -0.0 a 0.0 |
| T_fin | 1209 (42 reg.) | -9.7 | -14.5 a -5.2 |
| PR | 1291 (41 reg.) | -7.5 | -10.5 a -4.7 |
| QRS | 1499 (43 reg.) | -3.3 | -5.8 a -1.4 |
| QT | 1207 (42 reg.) | -13.2 | -18.1 a -8.4 |
| TQ | 1048 (42 reg.) | -13.2 | -18.1 a -8.6 |

#### Derivación 2

| Medida | Versión | Disponibilidad | Media ± DE (ms) | |e| mediana / p90 (ms) | |e| > 50 ms | DE ≤ 2·σ_CSE |
|---|---|---|---|---|---|---|
| P_inicio | antes | 85.1 % | 27.0 ± 37.7 | 25.7 / 69.3 | 19.9 % | no |
| P_inicio | después | 86.9 % | 6.0 ± 37.4 | 16.0 / 56.0 | 12.1 % | no |
| QRS_inicio | antes | 95.3 % | 10.2 ± 13.9 | 8.0 / 28.0 | 2.3 % | no |
| QRS_inicio | después | 98.2 % | 7.8 ± 14.6 | 8.0 / 24.0 | 2.3 % | no |
| QRS_fin | antes | 95.3 % | 2.4 ± 20.3 | 12.0 / 28.0 | 2.7 % | no |
| QRS_fin | después | 98.2 % | 4.6 ± 20.6 | 12.0 / 28.0 | 3.3 % | no |
| T_pico | antes | 85.4 % | -9.9 ± 45.5 | 12.0 / 84.0 | 14.9 % | — |
| T_pico | después | 90.1 % | -10.9 ± 46.5 | 12.0 / 88.0 | 15.8 % | — |
| T_fin | antes | 85.4 % | -20.2 ± 64.7 | 24.6 / 122.1 | 25.9 % | no |
| T_fin | después | 90.1 % | 7.2 ± 55.9 | 16.0 / 92.0 | 20.2 % | no |
| PR | antes | 85.1 % | -19.0 ± 39.2 | 22.0 / 64.0 | 17.7 % | — |
| PR | después | 86.9 % | -0.2 ± 39.6 | 16.0 / 60.0 | 14.0 % | — |
| QRS | antes | 95.3 % | -7.8 ± 22.6 | 12.0 / 36.0 | 4.3 % | — |
| QRS | después | 98.2 % | -3.2 ± 24.3 | 12.0 / 36.0 | 4.7 % | — |
| QT | antes | 80.8 % | -31.3 ± 63.0 | 30.3 / 128.3 | 32.7 % | — |
| QT | después | 88.3 % | -0.9 ± 54.6 | 20.0 / 96.0 | 21.7 % | — |
| TQ | antes | 79.8 % | 31.7 ± 64.4 | 32.4 / 128.0 | 34.3 % | — |
| TQ | después | 88.1 % | 0.0 ± 54.1 | 20.0 / 94.8 | 23.4 % | — |

Latidos medidos por las dos versiones: diferencia de la media del |error| (después − antes; negativo = mejora).

| Medida | Latidos (registros) | Diferencia (ms) | IC 95 % (bootstrap de registros) |
|---|---|---|---|
| P_inicio | 1159 (40 reg.) | -10.2 | -13.6 a -6.6 |
| QRS_inicio | 1404 (42 reg.) | -0.9 | -1.8 a -0.1 |
| QRS_fin | 1404 (42 reg.) | -0.2 | -0.8 a 0.1 |
| T_pico | 1221 (42 reg.) | -0.3 | -1.0 a 0.0 |
| T_fin | 1221 (42 reg.) | -10.6 | -16.0 a -5.5 |
| PR | 1159 (40 reg.) | -5.4 | -8.6 a -2.2 |
| QRS | 1404 (42 reg.) | -0.6 | -1.5 a 0.2 |
| QT | 1161 (41 reg.) | -15.5 | -22.5 a -9.1 |
| TQ | 1007 (41 reg.) | -16.4 | -22.9 a -10.2 |


### Por base de origen y registros extremos (derivación 1)

| Base de origen | Registros | QT: media antes → después (ms) | QT: |e| mediana antes → después | T_fin |e|>50 ms antes → después |
|---|---|---|---|---|
| European ST-T | 15 | -39.0 → -22.4 | 32.2 → 20.0 | 28 % → 15 % |
| MIT-BIH Arritmias | 6 | -44.3 → -16.2 | 40.3 → 26.0 | 44 % → 26 % |
| MIT-BIH Cambio ST | 2 | -35.7 → -32.4 | 15.4 → 28.0 | 21 % → 46 % |
| MIT-BIH Largo plazo | 2 | -30.5 → -18.0 | 35.2 → 24.0 | 20 % → 0 % |
| MIT-BIH Ritmo sinusal normal | 4 | -13.3 → 10.1 | 12.0 → 12.0 | 1 % → 3 % |
| MIT-BIH Supraventricular | 5 | -19.8 → 8.8 | 21.2 → 16.0 | 4 % → 6 % |
| Muerte súbita (BIH) | 9 | -43.2 → 6.5 | 33.5 → 28.0 | 35 % → 38 % |

Registros con mayor error mediano de QT (derivación 1, N05):

| Registro | Base | Latidos | QT: error mediano (ms) |
|---|---|---|---|
| sel38 | Muerte súbita (BIH) | 12 | -148.0 |
| sele0116 | European ST-T | 14 | -148.0 |
| sel223 | MIT-BIH Arritmias | 31 | -112.0 |
| sel36 | Muerte súbita (BIH) | 27 | 112.0 |
| sel52 | Muerte súbita (BIH) | 19 | 112.0 |
| sel301 | MIT-BIH Cambio ST | 29 | -88.0 |
| sele0136 | European ST-T | 30 | -70.0 |
| sele0104 | European ST-T | 28 | -68.0 |

Registros con |error mediano de QT| ≤ 20 ms: 26 de 42.
