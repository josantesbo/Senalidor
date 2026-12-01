# Señalidor 1.0 · Metodología

Software de investigación y laboratorio. Este documento describe cómo calcula cada resultado la versión 1.0.0. El
detalle histórico de cada algoritmo está en MANUAL_CIENTIFICO.md; aquí va lo necesario para interpretar y citar.

## 1. Datos y unidades

- Los canales importados son de solo lectura. Cada filtro crea un canal derivado (ORIGINAL frente a DERIVADO) con su
  cadena de operaciones y parámetros; el original nunca se modifica.
- Cada registro tiene un identificador interno estable (`rec_…`); cada canal, el suyo (`ch_…`). Todas las operaciones,
  resultados y exportaciones se resuelven por esos identificadores, nunca por nombre ni por posición.
- Tiempos absolutos en segundos (s); intervalos en milisegundos (ms); frecuencia cardiaca y de pulso en latidos por
  minuto (lpm = 60 000 / intervalo en ms); presión en mmHg (1 kPa = 7,50062 mmHg; 1 cmH2O = 0,735559 mmHg). Una
  frecuencia expresada en Hz es lpm / 60. Ninguna unidad se supone: un canal sin unidad se marca y la presión sin
  unidad queda «UNIDAD NO DETERMINADA».

## 2. Filtros

Butterworth de fase cero (ida y vuelta, `scipy.signal.sosfiltfilt`; el orden efectivo es el doble del indicado):
pasa banda, pasa bajos y pasa altos. Notch IIR de 2.º orden (`iirnotch`), también de fase cero, en 50 o 60 Hz y,
si se pide, en sus armónicos. Corrección de línea de base: resta de la media de una región, de un valor constante,
de la mediana del canal o de una tendencia polinómica ajustada por mínimos cuadrados. Suavizado: media móvil o
Savitzky-Golay. Los filtros de fase cero no desplazan picos, pero cambian amplitudes, duraciones y áreas; al crear
un canal filtrado se compara su rango (máximo menos mínimo) con el de su entrada y se avisa si cambia más de un
10 %. Ningún filtro se aplica por defecto.

## 3. ECG

**Detección de R.** Pasa banda Butterworth de fase cero de la especie (humano 5 a 25 Hz, rata 10 a 60 Hz, ratón
10 a 80 Hz); polaridad automática (la del extremo dominante del filtrado) salvo que se fije; umbral = 0,4 · percentil
99,5 de la señal filtrada con esa polaridad (o un umbral absoluto si el usuario lo da); picos separados al menos por
el periodo refractario de la especie (250, 80 y 50 ms). Cada candidato se refina al extremo de la señal original
pasada por un pasa bajos de fase cero (corte en el doble del borde alto de la banda) dentro de ± 50, 12 y 8 ms, y se
vuelve a imponer el refractario conservando el mayor.

**RR y FC.** RR(i) = t_R(i) − t_R(i−1); FC(i) = 60 000 / RR(i). Un RR que difiere más del 20 % de la mediana queda
REQUIERE REVISIÓN. RR = 0 (dos R en el mismo instante) no es un intervalo: queda no disponible con su causa.

**Fiduciales e intervalos.** Inicio y fin del QRS por criterio de pendiente (primer punto en que la pendiente queda
por debajo del 10 % de la máxima local durante 12, 2 y 1,5 ms); fin de T e inicio de P por el método del trapecio en
humano y de la tangente en rata y ratón; o marcadores manuales. Los asistidos quedan siempre REQUIERE REVISIÓN. PR(PQ) = inicio QRS −
inicio P; segmento PR = inicio QRS − fin P; QRS = fin QRS − inicio QRS; QT = fin T − inicio QRS; Tp-Te = fin T − pico
T; TQ(i) = inicio QRS(i+1) − fin T(i). Un intervalo sin uno de sus fiduciales queda NO DISPONIBLE con el motivo.

**QTc** solo con perfil humano o elección explícita: Fridericia QT / (RR/1 s)^(1/3) por defecto; Bazett, Framingham,
Hodges y Mitchell (ratón, RR/100 ms) disponibles.

**Especies.** Nunca se aplican parámetros humanos a roedores; cambiar la especie después de calcular invalida los
resultados hasta recalcular.

## 4. HRV (dominio temporal)

NN = RR elegibles: se excluyen los que cruzan un hueco, tocan un latido excluido (usuario o control de calidad), vienen
de un R duplicado, sugieren un latido no detectado o son atípicos frente a la mediana local. AVNN, SDNN (10 NN o más),
RMSSD de NN (10 pares o más), NNx (pares con |ΔNN| > x ms) y pNNx = 100 · NNx / pares elegibles. Sin pares, pNNx es
NO EVALUABLE. Umbrales por defecto: humano NN50 y NN20; rata NN5 y NN10; ratón NN5 y NN6. LF/HF no se calcula.

## 5. Calidad del ECG y control de resultados

Por ventana (10 s humano, 5 s rata, 4 s ratón) se calculan: fracción de muestras ausentes; fracción en tramos sin
variación más largos que max(0,5 s; 1,2 · RR mediano); fracción en mesetas en el extremo del registro (≥ 80 ms) y en
picos recortados; amplitud del QRS (pico a pico del filtrado ± semiventana del QRS); ruido RMS robusto en la banda del
QRS fuera de los QRS y por encima de la banda (45, 150 y 200 Hz), relativos a esa amplitud; deriva (rango de la
mediana móvil) relativa al QRS; red de 50/60 Hz (dB sobre el fondo de 40 a 70 Hz); curtosis del filtrado; acuerdo
entre el detector del programa y un segundo detector independiente (energía de la derivada integrada, umbral adaptativo
por tramos de 5 s), bSQI = coincidencias / (N1 + N2 − coincidencias) con tolerancia de 150, 30 y 20 ms; RR atípicos
o implausibles para la especie; y correlación de cada latido con la mediana de la ventana.

Reglas (umbrales en `analysis/ecg_quality.QualityConfig`, registrados con cada resultado):

| Índice | Condición (cualquiera) |
|---|---|
| No evaluable | > 50 % sin datos o plano; > 30 % pegado al extremo; < 2 R con ambos detectores; QRS tapados (curtosis < 4,5 y correlación < 0,65 o bSQI < 0,7); ruido de alta frecuencia > 60 % del QRS con correlación < 0,75; ruido en banda > 60 % |
| Deficiente | > 5 % sin datos; > 10 % plano; > 2 % pegado; > 5 % de picos recortados; bSQI < 0,8; el detector principal no ve QRS que el segundo sí; ruido de alta frecuencia > 30 %; ruido en banda > 25 %; morfología o RR inestables sin acuerdo entre detectores; red en la banda del QRS con detectores en desacuerdo |
| Aceptable | bSQI < 0,95; picos recortados; ruido moderado; deriva > 1 vez el QRS; red > 10 dB; ritmo irregular o morfología distinta con detectores de acuerdo (ectópicos) |
| Buena | ninguna de las anteriores |

Registro: utilizable = tiempo en ventanas Buenas o Aceptables. Buena si utilizable ≥ 95 % y Buena ≥ 80 %; Aceptable si
utilizable ≥ 80 %; Deficiente si ≥ 30 %; No evaluable por debajo o con menos de 3 R.

Confianza por latido = factor de la ventana (1; 0,9; 0,6; 0,2) × (0,35 · correlación con la plantilla + 0,25 ·
confirmación del segundo detector + 0,2 · plausibilidad de RR + 0,2 · amplitud típica), × 0,7 si el R parece desplazado.
Alta ≥ 0,75; moderada ≥ 0,5; baja por debajo.

Control V-SQA: un latido con ruido que tapa el QRS o sin señal alrededor no entrega RR, FC ni intervalos (NO
EVALUABLE) y se excluye de resúmenes y HRV con el motivo; un RR que cruza un tramo sin señal no se entrega; los de
confianza baja y los de un registro no evaluable en conjunto pasan a REQUIERE REVISIÓN. Los valores retenidos se
guardan en el proyecto para auditoría.

## 6. Presión arterial

Pies por función de suma de pendientes (Zong et al., 2003): pasa bajos de la especie (16, 40 y 60 Hz), suma de las
diferencias positivas en una ventana de 128, 40 y 25 ms, picos con periodo refractario de la especie y umbral del 25 %
de la mediana de los 5 últimos pulsos aceptados; pie = cruce de la tangente en la pendiente máxima con la horizontal del
mínimo anterior. Medición sobre un pasa bajos de 25, 60 y 90 Hz: PAS = máximo del pulso; PAD = mínimo antes de la
subida; PAM = media de la onda entre pies; PP = PAS − PAD; intervalo entre pies; FC de pulso = 60 000 / intervalo;
tiempo de subida y de descenso; dP/dt máximo y mínimo (diferencias centradas, mmHg/s); área sobre la PAD (mmHg·s).
Variabilidad: DE y CV de PAS, PAD, PAM e intervalo; RMSSD del intervalo con pares válidos consecutivos. Saturación:
3 o más pulsos con una meseta (3 o más muestras seguidas) en el máximo o el mínimo exactos del registro (tolerancia
del 0,01 % del rango); reconocida, se retiran todos los pulsos que tocan ese nivel. Intervalo atípico: difiere más de
un 25 % de la mediana local (5 intervalos a cada lado). Límites de plausibilidad por especie para presión arterial y
amplios para la ventricular (sistólica 30 a 300 mmHg, telediastólica −20 a 60 mmHg). Resto de criterios de NO
EVALUABLE y REQUIERE REVISIÓN: GUIA_PRESION_ARTERIAL.md. Tipo ventricular: diastólica mediana < 15 mmHg y PP/PAS
> 0,75. Versión del algoritmo registrada con cada resultado: `S100-presion-2`.

## 7. Potenciales evocados y multicanal

Por evento: basal previa al estímulo, picos, latencias, inicio, fin y duración de la respuesta, fases, áreas e
integrales y velocidades, por canal (MANUAL_CIENTIFICO.md). Sin respuesta reconocible no se inventan valores; las
respuestas superpuestas no se separan. Multicanal: cada canal con su escala y unidad; superposición solo entre unidades
compatibles; sincronización por tiempo sin remuestrear.

## 8. Comparación manual frente a programa

Diferencia = Señalidor − manual; error porcentual = 100 · diferencia / manual. Por parámetro y especie: con un registro
por sujeto, Bland y Altman (1986) con IC 95 % del sesgo (t) y de los límites (√(3·DE²/n)); con varios registros por
sujeto, sesgo por sujeto y límites de Bland y Altman (2007) para medidas repetidas. Menos de 5 sujetos: límites
orientativos. Los latidos nunca cuentan como observaciones independientes.

## 9. Criterios de no evaluabilidad (resumen)

Un resultado es NO EVALUABLE cuando la señal o la evidencia no bastan para medir: ventana o latido sin evidencia (sección
5), pulso incompleto, con huecos, meseta o saturación (sección 6), pNNx sin pares, o fila marcada no identificable por
el usuario. NO DISPONIBLE es estructural: primer latido, marcador ausente, medida que no aplica a la especie.

## Referencias

Bland JM, Altman DG. Lancet 1986;1:307-310. Bland JM, Altman DG. J Biopharm Stat 2007;17:571-582. Li Q, Mark RG,
Clifford GD. Physiol Meas 2008;29:15-32. Zong W, Heldt T, Moody GB, Mark RG. Comput Cardiol 2003;30:259-262.
Fridericia LS. Acta Med Scand 1920;53:469-486. Bazett HC. Heart 1920;7:353-370. Vázquez-Seisdedos CR et al. Biomed
Eng Online 2011;10:77.
