# Manual científico de Señalidor

Describe cómo calcula el programa cada medida, con qué supuestos y hasta dónde se ha comprobado. El código de referencia está en `efanalyzer/analysis/` y `efanalyzer/dsp/`. Los niveles de verificación se definen en `LIMITACIONES.md` y el estado de cada función está en `MATRIZ_VALIDACION_N03.md`.

## 1. Señales, unidades y tiempo

- Un registro tiene una frecuencia de muestreo fs constante, un tiempo inicial t0 (el del primer dato de la exportación) y uno o varios canales de la misma longitud. La muestra k está en t0 + k/fs.
- Los datos importados se guardan como float64 de solo lectura. Ninguna operación los modifica: las transformaciones crean canales derivados que se recalculan desde el original.
- Unidades de salida: tiempos, latencias y duraciones en ms; amplitudes en la unidad del canal (normalmente mV); áreas de evocados en unidad·ms; integrales tipo Data Pad en unidad·s (como LabChart); derivadas en unidad/s.
- Las exportaciones de texto de LabChart redondean los valores (por ejemplo, 3 decimales en mV, un paso de 0,001 mV). Ese paso limita cualquier comparación y se usa como cota inferior del ruido (sección 9.3).

### 1.1 Unidades de presentación (N03)

`core/units.py` descompone cada unidad en un factor respecto al SI y unos exponentes de V, A y s (Hz = s⁻¹; prefijos G, M, k, c, m, µ/u, n, p; min y h). Solo convierte entre unidades de las mismas dimensiones. Las magnitudes se clasifican por sus dimensiones, no por su nombre: amplitud (V), duración (s), derivada (V·s⁻¹), integral o área (V·s) y frecuencia (s⁻¹). Así mV/s nunca se presenta como amplitud ni mV·ms como tiempo. Una unidad que no reconoce (lpm, %, mmHg, «u.a.») se deja como está: no se inventan factores.

Las preferencias cambian solo la presentación (ejes, cursores, tablas, anotaciones, vista detallada y exportación de una selección): el valor guardado, los cálculos y las exportaciones completas conservan la unidad de origen. Los tiempos absolutos (claves t_…) siguen en segundos. Las conversiones son reversibles a precisión doble (pruebas `test_unidades.py`).

### 1.2 Registros con distinta frecuencia (N03)

Un registro tiene una sola fs. Dos registros con frecuencias distintas se pueden ver juntos: cada canal se dibuja con su propio eje t0 + k/fs y sus muestras, sin remuestrear ni interpolar. El programa solo declara comparables sus tiempos si son el mismo registro o exportaciones con ExcelDateTime a ≤ 1 s; bloques distintos de un mismo archivo no lo son, y en el resto de casos lo dice como desconocido (`core/sync.py`). No se estima ningún desfase a partir de la forma de las señales. Copiar eventos de un registro a otro usa la misma regla.

## 2. Estado de cada medida

| Estado | Significado |
|---|---|
| automatica | calculada con un criterio explícito |
| corregida_manual | calculada a partir de marcadores colocados o movidos por el usuario |
| pendiente_revision | criterio asistido o dudoso (pico débil, ventana en el borde, RR atípico, fiducial asistido) |
| no_disponible | no puede determinarse; el valor queda vacío con el motivo, nunca un número sustituto |

## 3. Derivada

Tres métodos:

- central: diferencias centrales de segundo orden, (x[n+1] − x[n−1])·fs/2; en los extremos, diferencias de primer orden.
- adelante: (x[n+1] − x[n])·fs; el último valor se repite.
- minimos_cuadrados: pendiente de la recta ajustada por mínimos cuadrados a una ventana impar de w puntos centrada en n. Con j = −h…h (h = (w−1)/2), la pendiente es Σ j·x[n+j] / (Σ j² / fs). Donde la ventana no cabe, se repite el valor calculado más cercano.

El método de mínimos cuadrados es la definición de la ayuda de LabChart 7 («Derivative Calculation»). Con ventana 3 coincide con las diferencias centrales y reprodujo el canal de derivada de LabChart en dos registros reales dentro del redondeo de la exportación; las ventanas 5 a 11 no coincidieron (`CONTRASTE_LABCHART.md`). LabChart calcula en precisión simple y Señalidor en doble; la diferencia quedó por debajo del redondeo.

Suavizado previo opcional: media móvil centrada de la duración indicada.

## 4. Integral

- rectangulo: I[n] = dt·Σ x[k] desde el inicio del segmento hasta n, incluida la muestra actual («suma de los puntos multiplicada por el intervalo», ayuda de LabChart 7).
- trapecio: I[inicio] = 0 e I[n] = Σ (x[k] + x[k−1])·dt/2.
- Tipo: estándar, absoluto (|x|), positivo (solo x > 0) o negativo (solo x < 0).
- Basal a restar antes de integrar: ninguna, un valor o la media del canal.
- Reinicio: ninguno, temporizado (cada reset_s) o cada_ciclo (cuando la señal con la basal restada pasa de ≤ 0 a > 0; la muestra positiva inicia el ciclo, como «Reset Each Cycle»).

La integral por rectángulos con reinicio por ciclo concordó con LabChart en dos registros reales. En uno de ellos el redondeo no permitió distinguir entre rectángulo y trapecio.

## 5. Cálculo por bloques en registros largos

Para canales en la caché de disco, la cadena de operaciones se aplica por bloques de 2^20 muestras:

- Operaciones locales (derivadas, suavizados, escala, inversión, valor absoluto, basal por valor o por región): cada bloque se calcula con un margen de muestras vecinas igual al radio de la operación. Si el borde del margen toca un NaN, el margen se amplía hasta que su borde cae en un tramo de 2r+1 muestras finitas, porque los NaN se interpolan con los vecinos finitos más cercanos.
- Integral: se arrastran entre bloques la suma acumulada, la muestra anterior y la fase del reinicio. La suma es secuencial en ambos casos.

Resultado: idéntico bit a bit al cálculo completo para todas las cadenas probadas (bloques de 997, 4096 y 50 000 muestras, con tramos NaN en los límites; `tests/test_bloques.py`). Única excepción: la integral con basal «media», cuya media global se suma por tramos (diferencias del orden de 1e−16 relativo). Los filtros de fase cero y la basal por mediana o tendencia no son locales y se calculan en memoria.

## 6. Filtros y suavizado

- Pasa banda, pasa bajos y pasa altos: Butterworth en secciones de segundo orden aplicado en ida y vuelta (`scipy.signal.sosfiltfilt`). Fase cero y orden efectivo doble del indicado. Relleno por extensión impar de unas 3 constantes de tiempo del corte más bajo para reducir transitorios de borde.
- Notch: filtro IIR de segundo orden (`scipy.signal.iirnotch`) en ida y vuelta, en f0 y armónicos opcionales.
- Suavizado: media móvil centrada (ventana impar) o Savitzky-Golay.
- Los NaN se interpolan para filtrar y se restituyen como NaN.

Efectos: un filtro de fase cero no desplaza los picos, pero ensancha las respuestas, produce oscilaciones antes y después de ellas y cambia amplitudes, latencias de inicio, duraciones y áreas. En respuestas evocadas reales de unos 1,5 ms, los pasa bajos de 30 a 45 Hz que aparecen en las hojas del laboratorio redujeron la amplitud más de un 90 % (`IMPACTO_FILTROS_REAL.md`). Al crear un canal filtrado, el programa calcula el cambio del rango total (máximo − mínimo) respecto a la entrada y avisa si supera ±10 %. Se usa el rango total y no percentiles porque una respuesta de 1 a 2 ms ocupa una fracción mínima de las muestras.

## 7. Potenciales evocados

### 7.1 Detección

Cruce de umbral (subida, bajada o |x|) con tiempo muerto: tras cada detección se ignoran cruces durante dead_time_s. Solo cuentan los cruces: si la señal empieza por encima del umbral, ese inicio no es un evento. Umbral automático: mediana ± k·DE robusta (1,4826·MAD).

### 7.1 bis Detección por la forma, sin estímulo (N03, `analysis/morph.py`, versión morfologica-2)

1. Tendencia lenta robusta: mediana de bloques de detrend_ms/8 (200 ms → 25 ms), mediana móvil de 9 bloques con reflexión impar en los bordes e interpolación lineal entre centros. Es lineal en coste, reproduce exactamente una rampa y una respuesta o un artefacto más breve que unos 100 ms no la desplaza (una media móvil sí: una meseta de 3 ms de 8 mV desplazaba la media lo bastante para crear un tramo de 200 ms).
2. Ruido σ = 1,4826·MAD del residuo. Umbral = k·σ (k = 8).
3. Tramos de |residuo| > umbral; los separados por < merge_ms (5 ms) se unen: una respuesta bifásica es un evento.
4. Rechazos con motivo: < min_dur_ms (0,3 ms) sobre el umbral (pico aislado); > max_dur_ms (80 ms); mediana de return_ms (20 ms) antes y después que difiere más que el umbral (escalón); ≥ sat_ms (0,5 ms) en el máximo o mínimo del canal (saturación).
5. Refractario de 20 ms: entre dos candidatos más próximos se conserva el de mayor amplitud.
6. Tiempo del evento = inicio del tramo − pre_ms (2 ms).

Caracterización con señales sintéticas de verdad conocida (`tools/validar_morfologica.py`, 5 semillas por caso, 273 respuestas bifásicas de 2 mV pico a pico): 273/273 aciertos, 0 falsos positivos y 0 duplicados con ruido del 1 al 10 % del pico, con polaridad invertida, con 20 artefactos de una muestra y con pares a 8 ms; con ruido del 15 % solo 7/273 (el pico de una fase queda por debajo de 8σ) y con 25 % ninguno; sin respuestas, ninguna detección. Con otras formas (monofásica, trifásica, respuestas lentas de unos 45 ms), amplitudes variables y densidades de 3 a unos 1700 eventos por registro, todas detectadas sin falsos positivos ni duplicados con ruido del 2 %. Un artefacto que cae dentro de la ventana de una respuesta infla su pico a pico. Son cifras con señales artificiales, no una exactitud con respuestas reales. Una serie de respuestas idénticas y estrictamente periódicas puede clasificarse como ECG por el análisis automático (es una ambigüedad de la propia señal); con intervalos irregulares no ocurre.

### 7.2 Mediciones por evento

Basal: media de la ventana pre-evento (por defecto −10 a −1 ms), de una región o ninguna. Ventana de respuesta: por defecto 1 a 20 ms tras el evento. y = x − basal.

| Medida | Definición |
|---|---|
| Pico positivo / negativo | máximo / mínimo de y en la ventana; no disponible si no hay deflexión de esa polaridad |
| Amplitud pico a pico | pico positivo − pico negativo (amplitud global) |
| Tiempo hasta cada pico | desde el evento |
| Intervalo entre picos | tiempo entre los dos picos; no es la duración de la respuesta |
| Latencia de inicio y fin de respuesta | primer y último tramo de al menos min_run_ms con \|y\| > umbral del criterio |
| Duración de la respuesta | fin − inicio |
| Duración de cada fase | tramo contiguo alrededor de cada pico con y (o −y) > umbral del criterio |
| Áreas neta, absoluta, positiva, negativa | trapecios de y, \|y\|, max(y,0), min(y,0) entre inicio y fin |
| Pendiente máx. de ascenso / descenso | máximo / mínimo de la derivada por mínimos cuadrados (ventana configurable, 3 por defecto) en la ventana |
| Integrales tipo Data Pad | Σ x·dt en la ventana, respecto a 0, al mínimo, al primer valor o a la recta entre extremos |
| Relación señal/ruido | pico a pico / DE de la basal (indicador, sin umbral validado) |

Criterios de duración: umbral = k·DE de la basal (por defecto k = 3) o porcentaje del pico absoluto (10 %), o ventana completa. Si la respuesta ya supera el umbral al inicio de la ventana o sigue por encima al final, la duración queda pendiente de revisión. Con «ventana completa» no hay umbral y la duración de fase no se calcula.

Picos menores que noise_k·DE de la basal (5 por defecto) quedan pendientes de revisión: con 3·DE, el máximo del ruido en unas 100 muestras supera el umbral alrededor del 15 % de las veces.

### 7.3 Definiciones del laboratorio y nomenclatura

Las definiciones operacionales del esquema del laboratorio (amplitud global = máximo positivo − mínimo negativo; componentes positivo y negativo respecto a la basal; duración desde el inicio de la respuesta hasta el retorno a la basal; intervalo entre picos distinto de la duración) se implementan como se indica arriba. Son propuestas operacionales: el criterio de inicio y de retorno a la basal usado en las hojas del laboratorio no está documentado.

Las medidas se muestran con nombres morfológicos («pendiente máx. de ascenso»). La nomenclatura del protocolo («velocidad de despolarización») solo aparece si el usuario la elige. En una señal extracelular el pico positivo no equivale a la despolarización celular ni el negativo a la repolarización. El tipo de respuesta (CNAP, CMAP u otra) es un metadato; el programa no lo deduce.

### 7.4 Promedio

Las respuestas se alinean a la muestra más cercana al evento (desfase ≤ 0,5 muestra, sin interpolación). Las épocas con algún |x − media pre-evento| mayor que el umbral de rechazo se excluyen del promedio y se cuentan.

### 7.5 Estadística

Los resúmenes son media, DE y n de las filas incluidas (sin «no disponible» ni filas excluidas por el usuario). El resumen por grupo promedia eventos por registro, registros por animal y resume el grupo con n = número de animales. La comparación de segmentos es descriptiva y no da valores p, porque los eventos o latidos de un mismo animal no son observaciones independientes.

## 8. ECG

### 8.1 Picos R, RR y FC

Pasa banda (rata: 10 a 60 Hz; ratón: 10 a 80 Hz; humano: 5 a 25 Hz, Butterworth de orden 2 en ida y vuelta), polaridad automática por los percentiles 99,5 y 0,5, umbral = 0,4 × percentil 99,5 de la señal filtrada, periodo refractario (rata 80 ms). Cada candidato se refina al extremo de la señal con un pasa bajos de fase cero en ±refine_s. RR en ms, FC = 60 000/RR, DE, RMSSD y RR atípico si difiere más de un 20 % de la mediana (queda pendiente de revisión). RMSSD con latidos excluidos se calcula solo con pares consecutivos incluidos.

### 8.2 Fiduciales asistidos

- QRS (humano desde 0.6.0: búsqueda ±0,14 s y pendiente baja sostenida 12 ms, antes ±0,10 s y 8 ms; a 250 Hz, 8 ms eran 2 muestras y el fin del QRS se detenía en la muesca de la onda S): sobre la pendiente absoluta de la señal filtrada en ±qrs_search_s alrededor de R; umbral = 0,10 × pendiente máxima local. Inicio: desde la máxima pendiente previa a R hacia atrás, primer punto con pendiente bajo el umbral durante sustain_s. Fin: análogo hacia delante.
- Onda T: señal pasa banda 0,5 Hz a t_lowpass_hz; basal = mediana de los 10 ms previos al QRS. Pico T = máxima |x − basal| tras el QRS (hasta min(t_window_s, 0,7·RR siguiente)). Fin de T, según el método (selector «Fin de T e inicio de P» del panel ECG; desde 0.6.0 la base es el trapecio en humano y la tangente en rata y ratón):
  - Tangente: recta tangente en el punto de máxima pendiente de la rama descendente; fin = su cruce con la basal.
  - Trapecio (Vázquez-Seisdedos CR et al., Biomed Eng Online 2011;10:77): con x_m = punto de máxima pendiente y x_r = x_m + 150 ms (humano; rata 30 ms, ratón 25 ms, sin pasar del final de la ventana), fin = el x_i de [x_m, x_r] que maximiza A(x_i) = ½·(y_m − y_i)·(2·x_r − x_i − x_m), con el signo de la rama. Es la «rodilla» donde la onda vuelve a la línea basal. Sobre una gaussiana cae a unas 2,5σ del pico, frente a las 2σ de la tangente.
  - Si no hay latido siguiente y el registro termina antes de media ventana de T, la onda T queda no disponible (estaría incompleta).
- Inicio de P: media móvil de p_smooth_ms (no Butterworth: el pasa bajos IIR hace oscilar el QRS hacia atrás y esas oscilaciones se confundían con P). Ventana [QRS_inicio − p_window_s, QRS_inicio − p_guard_s], sin cruzar el fin de T anterior ni la mitad del RR previo. Pico P = mayor deflexión según la polaridad elegida (automática = mayor |x − basal|, o positiva o negativa). Inicio por la tangente de la rama ascendente o, con el trapecio, como el punto que maximiza el área del trapecio en espejo, con la referencia a 80 ms antes del punto de máxima pendiente (rata 15 ms, ratón 12 ms) y sin salir de la ventana.
- Criterio de ruido: la deflexión debe superar 5σ (P) o 3σ (T). σ se estima con la segunda diferencia (DE robusta / √6, corregida por la media móvil) y nunca baja del ruido de cuantización q/√12, donde q es el paso aparente de los datos. Sin esa cota, en exportaciones suavizadas y redondeadas σ valía casi 0 y un solo escalón de redondeo pasaba por onda P.

Los tres criterios proceden del ECG humano. Todos sus resultados quedan pendientes de revisión.

### 8.3 Coherencia entre latidos

Para cada fiducial se calcula su posición relativa a R en cada latido, la mediana y la DE robusta. Un latido es discrepante si se aparta de la mediana más de max(3 ms, 3·DE robusta). Se declaran dos grupos si, al ordenar las posiciones, hay un salto mayor que 6 ms que deja al menos el 20 % de los latidos a cada lado. Es una ayuda de revisión, no un criterio validado.

### 8.4 Fiduciales desde el latido promedio

El usuario fija cada fiducial sobre la plantilla (media de los latidos alineados en R, excluidos los RR atípicos). Para cada latido se compara el tramo de la plantilla de ±12 ms alrededor del fiducial con el del latido, desplazado hasta ±search_ms (5 ms por defecto), y se toma el desplazamiento de mayor correlación (resolución de una muestra, sin interpolar). Reglas:

- Correlación máxima < r mínima (0,80 por defecto): el fiducial de ese latido no se asigna.
- Máximo en el borde de la búsqueda o mejora < 0,002 respecto a no desplazar: se conserva la posición de la plantilla. En tramos casi lineales, como la cola de T, la correlación no localiza nada.
- Los marcadores manuales o corregidos de ese tipo y latido se respetan.

### 8.5 Intervalos y QTc

PR/PQ = QRS_inicio − P_inicio; segmento PR/PQ = QRS_inicio − P_fin; QRS = QRS_fin − QRS_inicio; QT = T_fin − QRS_inicio; Tp–Te = T_fin − T_pico; TQ = QRS_inicio del latido siguiente − T_fin. Sin el marcador necesario, el intervalo es «no disponible». Con algún marcador asistido o automático, el intervalo queda pendiente de revisión.

QTc solo bajo elección explícita: Bazett, QT/√RR(s) (Bazett 1920); Fridericia, QT/∛RR(s) (Fridericia 1920); Mitchell, QT/√(RR(ms)/100), propuesta para ratón consciente (Mitchell et al. 1998) y cuestionada después. Ninguna está verificada para rata y ninguna es universal; cada valor exportado lleva la fórmula, la referencia y la advertencia.

### 8.6 Limitaciones por especie

La morfología del ECG de rata no es la humana. La onda J que sigue a S complica decidir dónde terminan el QRS y la T, y la T puede quedar fusionada con el final del QRS. Los preajustes de rata y ratón son genéricos. En el único ECG real evaluado (rata, 4 kHz, 7 s; `ECG_REAL_N02.md`) la detección de R fue estable (18 latidos, RR 387 ± 5 ms), pero el inicio de P y el del QRS asistidos formaron dos grupos de posiciones y el fin de T tuvo varios ms de dispersión.

## 8 bis. Análisis automático

El análisis automático encadena los métodos de las secciones 7 y 8 con parámetros elegidos por criterios explícitos. No introduce mediciones nuevas: cada valor se calcula con las mismas funciones y conserva su estado. Código en `analysis/auto.py` y `gui/automation.py`.

### Función de los canales

Solo se propone para canales cuyo nombre no la indica.

| Función | Criterio |
|---|---|
| Estímulo | máximo (o mínimo) respecto a la mediana ≥ 20 veces el ruido; ≤ 5 % de las muestras por encima del umbral; ≥ 90 % de las muestras a menos del 5 % de la altura de la basal; excursión en sentido contrario < 25 % de la altura; ancho mediano de pulso ≤ 20 ms; techo plano (mediana de cada pulso respecto a su máximo ≥ 0,90) |
| ECG | detección de R con el preajuste preferido (especie) o el humano: ≥ 5 latidos, FC entre 20 y 900 lpm, CV del RR ≤ 0,25 y, con cada latido (±0,4 RR) sin su recta de mínimos cuadrados: correlación mediana con el promedio ≥ 0,8, rango del promedio ≥ 6 veces la DE mediana entre latidos, τ ≤ 15 ms (rata), 50 ms (humano) o 12 ms (ratón) y autocorrelación de la señal filtrada dentro del RR ≤ 0,6 (ver abajo) |
| Corrección conjunta | si existe un canal de estímulo y ≥ 80 % de los «R» de un canal caen en los 50 ms posteriores a un pulso, el canal es una respuesta evocada repetida |
| Respuesta electrofisiológica | el resto |

Comprobación: en los 20 registros disponibles (10 extractos evocados reales de N01-B, el ECG real de N02 y 9 archivos sintéticos) la propuesta coincidió con la función conocida, sin usar los nombres. Es una comprobación limitada, no una validación.

Criterios contra falsos ECG. Un barrido con señales aleatorias (ruido blanco y 1/f, derivas aleatorias, rampas, escalones, saturación, cuantización, escalas de 1e-9 a 1e6) encontró que 12 de 150 señales sin estructura pasaban por ECG: el detector de R, por su periodo refractario, devuelve máximos del ruido casi regulares, y en una rampa todos los tramos «se parecen» (r ≈ 1) por la tendencia común. Por eso la semejanza se mide con cada latido sin su recta, y se exige además:

- Rango del latido promedio ≥ 6 veces la DE mediana entre latidos. En derivas aleatorias alineadas en sus máximos el cociente fue de 3,1 a 5,1; en ECG sintéticos que cumplen los demás criterios, ≥ 7; en el ECG real de rata, 69.
- τ = rango del promedio / su pendiente máxima (medida en 2 ms tras un pasa bajos al doble del límite superior de la banda del preajuste). Es el tiempo que tardaría el complejo en recorrer su rango a la velocidad del QRS: 4 a 6 ms en ECG sintético de rata y ratón, 17 a 19 ms en humano, a cualquier FC; 5 ms en el ECG real de rata. Una senoide da 1/(π·f) y una respiración unos 80 ms.
- Autocorrelación de la señal en la banda de detección, entre su primer cruce por cero y 0,8 RR, ≤ 0,6. Una onda periódica rápida que el detector toma cada 2 o 3 ciclos da ≈ 1; el ECG sintético y el real, ≤ 0,4.

Tras los cambios: 0 de 900 señales sin estructura y 0 o 1 de 332 ondas lisas periódicas (senoides de 0,5 a 40 Hz y respiraciones) se aceptan como ECG; los 11 registros reales y los ECG sintéticos se clasifican igual que antes, y un ECG de rata con deriva de la basal de 3 veces la amplitud de R, que antes se rechazaba, ahora se reconoce. El caso aceptado fue una onda artificial con una esquina aguda a 210 ciclos/min con el preajuste humano (τ ≈ 48 ms frente al límite de 50 ms); el límite humano no se bajó para no rechazar ECG humanos de QRS ancho. Pruebas: `tests/test_automatico_robustez.py`.

### Eventos, condiciones y ventana

- Umbral de estímulo: mediana + 20 % de la altura del mayor pulso (como mínimo 10 veces el ruido). Con varios niveles de estímulo, la mitad de la altura perdería los pulsos pequeños. Después se buscan salidas por encima de máx(10 × DE robusta, 3 % de la altura) que sean pulsos de estimulador (≤ 20 ms, mediana/máximo ≥ 0,9, sin deflexión contraria > 25 % en ±2 ms); si hay alguna, el umbral baja a la mitad de la meseta del menor. Una curva entrada-salida de 0,2 a 5 V se detecta completa; las ondas R de un ECG acoplado al canal de estímulo no bajan el umbral porque no tienen techo plano.
- Amplitud de cada pulso: extremo en los 5 ms siguientes al evento menos la mediana de los 5 ms previos. Grupos: amplitudes ordenadas que difieren menos de un 5 %.
- Ventana de respuesta: promedio de las respuestas alineadas (−10 a +50 ms), basal [−10, −0,5] ms. Umbral = 5 × DE media de la basal de cada respuesta / √n (5 veces el error estándar del promedio). Respuesta = primer y último instante, después de (ancho del pulso + 0,5 ms, mínimo 1 ms), con |promedio − basal| por encima del umbral; ventana = esa respuesta ± 1 ms. Sin respuesta distinguible se usa la ventana configurada y se avisa.
- Resumen por condición: media, DE y n de los eventos de cada etiqueta dentro del registro (descriptivo).

- Interferencia de red: densidad espectral (Welch, segmentos de 1 s) de los primeros 20 s; potencia en 50 o 60 Hz (±1 Hz) ≥ 20 veces la mediana de f0 ± 3 a 10 Hz, sin otros máximos locales de ≥ 10 % del pico a menos de 10 Hz (eso sería la serie armónica de una señal periódica, como un ECG a 360 lpm). Necesita ≥ 2 s de registro y fs ≥ 150 Hz. Si se detecta, se crea un canal derivado con notch (Q = 30, fundamental y 3 armónicos) y se mide también; para clasificar los canales se usa una copia con notch.
- Extractos: registro de 0,5 s o menos, sin canal de estímulo ni eventos: medidas sobre el extracto completo (máximo, mínimo y su tiempo desde el inicio, pico a pico, áreas, valor final), sin basal. Los comentarios de un extracto no se convierten en eventos.

### Curva entrada-salida y periodos

Código en `analysis/series.py`.

- Curva entrada-salida (≥ 2 intensidades): media, DE y EE del pico a pico por intensidad. Umbral: menor intensidad cuya mediana de pico a pico supera el percentil 95 del pico a pico medido en un tramo de la misma duración que la ventana, terminado 1 ms antes de cada estímulo (solo ruido). Se descartó el criterio «señal/ruido ≥ 5»: el pico a pico del ruido solo crece con el número de muestras (unas 4 DE con 20 muestras, más de 5 con 200), así que con ventanas largas o fs alta el ruido solo lo alcanzaba. En el ejemplo sintético el umbral queda en 1 V en los dos periodos (respuesta construida de 0,014 mV a 0,5 V, por debajo del percentil 95 de la basal, 0,024 mV). Ajuste (≥ 4 intensidades) del modelo de Boltzmann y = abajo + (arriba − abajo)/(1 + exp((I50 − x)/k)) por mínimos cuadrados sobre todos los eventos (`scipy.optimize.curve_fit`, I50 acotado a ±1 rango alrededor de las intensidades). Se acepta solo si R² sobre las medias ≥ 0,9, I50 cae dentro de las intensidades probadas y los parámetros están determinados (covarianza estimable, k por encima de su cota inferior y error estándar de I50 menor que la mitad del intervalo de intensidades); si no, todos quedan «no disponible» con el motivo. Una respuesta todo o nada entre dos intensidades consecutivas no determina I50. Cada parámetro aceptado lleva su error estándar del ajuste. Con datos sintéticos de solución conocida (I50 = 2,0, k = 0,3) el ajuste da I50 con error < 0,03 y k < 0,03. Es un modelo descriptivo: sin las dos mesetas, I50 y k no están determinados aunque el ajuste converja.
- Periodos: los comentarios del registro, ordenados (los separados por menos de 1 s se unen), dividen el tiempo en periodos: el primero va del inicio al primer comentario. Cada medida se resume por periodo (media, DE, mediana, n) y como porcentaje de la media del primero, solo si este tiene ≥ 3 valores y media distinta de cero. Sin valores p. Con un canal de estímulo, los comentarios delimitan periodos; sin él, siguen siendo eventos.
- Con intensidades y periodos a la vez: curva entrada-salida de cada periodo (mismos criterios de ajuste) y pico a pico por intensidad y periodo. En el ejemplo sintético (I50 = 2,2 V, k = 0,35 V, meseta 1,8 mV reducida a la mitad): I50 2,20 y 2,21 V, k 0,35 y 0,34 V, meseta 1,8 y 0,9 mV; a 5 V, 50,1 % del primer periodo.
- Trenes y pares de pulsos (`detect_trains`): los intervalos entre eventos, ordenados, se parten en el mayor salto relativo; si ese salto es ≥ 3 (intervalos cortos dentro del tren, largos entre trenes), los cortos tienen CV ≤ 0,1 y hay ≥ 3 trenes con el mismo número de pulsos (≥ 2), se forman los trenes; los de otro tamaño se excluyen y se cuentan. Por posición k: media del pico a pico y media de P_k/P_1 de cada tren. Pares: P2/P1; trenes: (P_n/P_1 − 1) × 100. Con estimulación regular (un solo tipo de intervalo) no se forman trenes; en 80 protocolos aleatorios regulares no apareció ninguno. Con pares sintéticos a 30 ms y facilitación de 1,5, P2/P1 = 1,5 ± 0,03. La búsqueda de la ventana automática termina 1 ms antes del estímulo más próximo.
- RMSSD por periodo: raíz de la media de (RR_{i+1} − RR_i)² con pares consecutivos dentro del periodo; un latido excluido corta la serie. La SDNN del periodo es la DE de RR de la misma tabla.
- Curso temporal (`binned_summary`): en registros ≥ 300 s, media, DE y n de cada medida en intervalos de 60 s desde el inicio (el último, incompleto, con su duración real); en ECG, también la RMSSD de cada intervalo.
- Comparación entre grupos (`compare_groups`): la unidad es el animal (media de sus registros). Dos grupos: t de Welch (`scipy.stats.ttest_ind`, `equal_var=False`), U de Mann-Whitney bilateral y g de Hedges (diferencia B − A en DE combinadas, con la corrección 1 − 3/(4(n_A + n_B) − 9)); más de dos: ANOVA de una vía, Kruskal-Wallis y η² = SC entre / SC total. Sin prueba con menos de 3 animales en algún grupo o sin variación. Se compara cada medida, señal y condición, y el porcentaje de cada periodo; los p se corrigen por Holm-Bonferroni sobre todas las comparaciones del lote. Dentro de cada grupo (`compare_to_reference`): t de una muestra del porcentaje de cada periodo por animal frente a 100, rangos con signo de Wilcoxon y dz de Cohen (diferencia media / DE). Exploratorio. Con n = 3 por grupo, la U de Mann-Whitney no puede dar p < 0,1 ni Wilcoxon p < 0,25.
- Por grupo (lotes): cada registro aporta su porcentaje de cada periodo; se promedia por animal y por grupo con la función de la sección 7.5 (n = animales). Los periodos se emparejan por orden.
- Con datos sintéticos en que el «fármaco» reduce la respuesta al 50 %: 53 % sobre todas las intensidades (en las bajas el pico a pico es sobre todo ruido, que no se reduce); por grupo, 50 % ± 2 y 100 % ± 2 para el grupo sin efecto. La FC por periodo se recupera con error < 3 lpm.

### Fiduciales del ECG desde el promedio

La plantilla es la media de los latidos alineados en R (±0,45 RR, sin los RR atípicos). Sobre ella se aplican una vez los criterios asistidos de QRS, T y P (sección 8.2) y sus posiciones relativas a R se trasladan a cada latido como en la sección 8.4, pasando además la DE entre latidos: en un tramo cuyo rango es menor que 4 veces esa DE no hay forma que comparar y se copia la posición de la plantilla (nota «sin forma distinguible»).

Onda P ambigua: en la ventana de búsqueda de P sobre la plantilla se miden la mayor deflexión positiva y la mayor negativa respecto a la basal; si la menor es al menos la mitad de la mayor, se marca la onda P como ambigua, se usa la polaridad configurada y el informe da P_inicio y PR para las dos polaridades.

En el ECG real de rata, el traslado desde el promedio eliminó los dos grupos de posiciones de P y del inicio del QRS que producía el criterio latido a latido (DE robusta entre 0 y 3 ms en todos los fiduciales), y la onda P quedó marcada como ambigua (deflexiones de +0,074 y −0,076 mV; PR 53,5 ms con la positiva y 33,3 ms con la negativa). Sin marcas manuales no se sabe cuál de las dos es correcta.

### Lotes y estadística

La tabla de diseño asigna metadatos por nombre exacto de archivo escrito por el investigador; con tabla, los archivos que no figuran en ella no entran en los resúmenes por grupo. Los extractos entran como una fila por canal (señal = canal y unidad) con máximo, mínimo, pico a pico, área neta, tiempo del máximo y valor final. Con los 10 TXT reales de N01-B y una tabla escrita para la comprobación (SD2 en SD; taiep2 y taieptau, dos fechas, en TAIEP), el lote resume Canal 1 (mV), Canal 2 (mV/s) y Canal 3 (mV·s) por grupo; las dos hojas de cálculo de la carpeta quedaron fuera (una no es un registro importable y la otra no está en la tabla). El resumen por grupo usa la función de la sección 7.5 por señal, condición y medida (n = animales), para evocados (pico a pico, duración, área neta, latencia del pico positivo) y ECG (RR, FC, QRS, PR/PQ, QT), sin valores p.

## 8 ter. Anotaciones de medición y estado de revisión (N03)

`analysis/overlay.py` convierte cada fila de resultados en primitivas de dibujo sin volver a medir: los extremos de la barra pico a pico son (t_pico+, basal + pico+) y (t_pico−, basal + pico−); las flechas de fase van de la basal a cada pico; la llave de duración va de t_inicio a t_fin; el área sombreada usa las muestras del canal a resolución completa entre esos límites (o la ventana completa si no hay duración), separando la parte positiva y la negativa respecto a la basal; la tangente de pendiente pasa por la muestra del instante de pendiente máxima con la pendiente de la fila. Las pruebas comprueban que la altura de la barra es el pico a pico de la tabla, que el área de trapecios sobre las muestras sombreadas reproduce el área neta y que la pendiente dibujada es la medida. En el ECG solo se dibujan ondas e intervalos cuyos fiduciales existen, asignados a cada latido con la misma regla que el cálculo de intervalos.

Estado de revisión (`analysis/review.py`): rechazado (excluido), o la marca del usuario (revisado, no identificable), o corregido (alguna medida de marcadores corregidos), o pendiente (alguna medida pendiente), o detectado automáticamente. Ninguno equivale a «validado».

## 9. Control de calidad

Umbrales de partida, no validados, registrados con cada informe:

| Comprobación | Criterio |
|---|---|
| Posible saturación | ≥ 2 ms seguidos en el máximo o mínimo del canal, o \|x\| ≥ 0,995 × rango de adquisición (Range=). Un extremo que comparten más del 10 % de las muestras se trata como línea de base |
| Muestras ausentes | NaN (celdas vacías o no numéricas) |
| Discontinuidad | \|Δx\| > 25 × DE robusta de Δx (o del paso de cuantización) |
| Tramo plano | Δx = 0 durante ≥ 0,5 s |
| Ruido de alta frecuencia | DE robusta de la 2.ª diferencia / √6 (mínimo q/√12); aviso si > 5 % del rango total |
| Deriva de la basal | pendiente de la mediana de cada segundo; aviso si el cambio total supera el 25 % del rango total |
| Medidas de baja confianza, eventos incompletos, señal/ruido < 5 | a partir del estado y las notas de cada medida |

En canales de estímulo solo se comprueban las muestras ausentes.

## 10. Integridad y trazabilidad

Cada canal original lleva su SHA-256 (float64 contiguo, calculado por tramos). Al abrir un proyecto, una huella distinta impide la apertura. El proyecto guarda la ruta, el tamaño y la huella del archivo de origen, la asignación de columnas, los avisos de importación, las operaciones de cada derivado, el origen de cada marcador (automático, asistido, manual, corregido, importado), las exclusiones con su motivo, el perfil aplicado con su huella y una bitácora con fecha y parámetros de cada acción.

## 11. Qué está validado y qué no

| Nivel | Funciones |
|---|---|
| Concordante con referencia (2 registros reales) | derivada por mínimos cuadrados (ventana 3); integral por rectángulos con reinicio por ciclo |
| Contrastada con datos reales, sin referencia | importación de TXT de LabChart; detección de R y RR en un ECG de rata; fiduciales asistidos en ese ECG (con incoherencias documentadas) |
| Verificada con señales sintéticas (N03) | detección por la forma sin estímulo; geometría de las anotaciones frente a la tabla; conversiones de unidades; análisis automático con 1 a 32 canales; exportación de texto por tramos |
| Verificada con señales sintéticas | amplitudes, latencias, áreas, duraciones y fases de evocados; P y T asistidos; traslado desde la plantilla; cálculo por bloques; control de calidad; ventana automática, amplitudes y grupos de estímulo, fiduciales desde el promedio, resumen por grupo del lote |
| Contrastada con datos reales, sin referencia (N02) | propuesta de función de canal (20 registros); análisis automático del ECG real |
| Pendiente | todas las medidas de evocados frente a las réplicas del laboratorio (falta saber cómo se midieron); intervalos ECG frente a marcas manuales del investigador; QTc en rata |

Que una medida pueda calcularse no la valida. La matriz completa con valores y evidencias está en `MATRIZ_VALIDACION_N03.md` (la de N02 se conserva).

## 12. Referencias

- ADInstruments. LabChart 7 Help: «Derivative Calculation», «Integral», Data Pad «Integral». Archivo `LabChartHelp.chm` de la instalación local.
- Bazett HC. An analysis of the time-relations of electrocardiograms. Heart. 1920;7:353-370.
- Fridericia LS. Die Systolendauer im Elektrokardiogramm bei normalen Menschen und bei Herzkranken. Acta Med Scand. 1920;53:469-486.
- Mitchell GF, Jeron A, Koren G. Measurement of heart rate and Q-T interval in the conscious mouse. Am J Physiol. 1998;274:H747-H751.
- Roussel J, et al. PMC4853711 (2016), citado en el código por la forma de la fórmula de Mitchell. [Completar la referencia bibliográfica.]
- Virtanen P, et al. SciPy 1.0: fundamental algorithms for scientific computing in Python. Nat Methods. 2020;17:261-272 (filtros Butterworth en SOS, `sosfiltfilt`, `iirnotch`, Welch).
- Savitzky A, Golay MJE. Smoothing and differentiation of data by simplified least squares procedures. Anal Chem. 1964;36:1627-1639.
