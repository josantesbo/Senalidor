# ECG en humano, rata y ratón

Valores tomados del código de 1.0 (`analysis/ecg.py`, `analysis/hrv.py`). Son valores de partida del programa, no
ajustes validados con registros del laboratorio. Se cambian en el espacio **ECG** (Ctrl+3); cada resultado guarda la
configuración con la que se midió.

## Especie

Confírmela siempre (botón derecho sobre el registro → «Metadatos experimentales…»). Nunca se aplican parámetros
humanos a roedores. Si cambia la especie de un registro ya analizado, sus resultados quedan «INVALIDADO» hasta
recalcular. La especie está siempre a la vista en la barra de contexto.

## Parámetros por especie

| Parámetro | Humano | Rata | Ratón |
|---|---|---|---|
| Banda del detector de R | 5 a 25 Hz | 10 a 60 Hz | 10 a 80 Hz |
| Periodo refractario | 250 ms | 80 ms | 50 ms |
| Refinamiento de R (semiventana) | 50 ms | 12 ms | 8 ms |
| Búsqueda del QRS | 140 ms | 30 ms | 20 ms |
| Corrección del QT por defecto | Fridericia | ninguna | ninguna |
| Umbrales NNx por defecto | NN50 y NN20 | NN5 y NN10 | NN5 y NN6 |
| Ventana de calidad | 10 s | 5 s | 4 s |

## Qué mide

| Especie | Medidas |
|---|---|
| Humano | R, RR, FC, PR, QRS, QT, QTc, Tp-Te, TQ, HRV |
| Rata | R, RR, FC, HRV (NN5, NN10) e intervalos cuando la señal permite delimitarlos |
| Ratón | R, RR, FC, HRV (NN5, NN6) e intervalos cuando la señal permite delimitarlos |

- RR = R de este latido − R del anterior; FC (lpm) = 60 000 / RR (ms). Un RR que difiere más del 20 % de la mediana
  queda REQUIERE REVISIÓN.
- Los intervalos salen de marcadores fiduciales (asistidos o manuales) y solo existen si están los dos extremos.
  Los asistidos quedan siempre REQUIERE REVISIÓN.
- QTc solo con perfil humano o por elección explícita: Bazett, Fridericia, Framingham, Hodges y Mitchell (ratón). En
  roedores informe también el QT sin corregir.

## Límites conocidos

- **Humano.** En la QT Database la detección de R tiene una sensibilidad del 98 al 99 % y un VPP del 97,6 al 99,8 %;
  en 2 registros, una derivación coloca el R en la S o en la T de cada latido sin que ningún aviso lo marque
  (compruebe sobre la plantilla que el R esté en el QRS). La delimitación asistida no alcanza las tolerancias CSE.
  Inicio de P con ruido (A4): el delineador puede situarlo lejos; sigue abierto.
- **Rata.** No hay referencia anotada real comparada. A frecuencias altas P y T se solapan con latidos vecinos y muchos
  intervalos quedan vacíos (es lo correcto).
- **Ratón.** Con dos valles en el QRS, el R puede desplazarse unos milisegundos. El prototipo H2 no está integrado.
- **Detector.** Usa un umbral relativo global: si la amplitud cae a un tercio en un tramo, pierde latidos ahí (la
  calidad lo avisa: «el detector no encuentra QRS que un segundo detector sí encuentra»). En ratón, una red de 60 Hz
  dentro de su banda puede tomarse por QRS: aplique el notch y vuelva a detectar.
- Con baja frecuencia de muestreo los umbrales NNx cortos ocupan pocas muestras (pNN5 a 200 Hz = 1 muestra). Para
  ratón conviene registrar a 1000 Hz o más.
