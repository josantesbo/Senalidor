# Variabilidad de la frecuencia cardiaca (HRV)

Dominio temporal sobre intervalos NN (los RR elegibles). Hoja HRV del Excel científico y sección del informe.

## Qué se informa

| Índice | Definición |
|---|---|
| NN medio (AVNN) | media de los NN |
| SDNN | DE de los NN; necesita 10 NN o más |
| RMSSD | raíz de la media de los cuadrados de las diferencias entre NN sucesivos; necesita 10 pares o más |
| NNx | número de pares sucesivos con diferencia mayor que x ms (igual a x no cuenta) |
| pNNx | 100 · NNx / pares sucesivos elegibles |

pNNx siempre se presenta con su numerador, su denominador, el umbral y la especie, por ejemplo:

> pNN5 = 12,4 % · 31 de 250 pares sucesivos NN · umbral > 5 ms · especie rata

Sin pares elegibles: **NO EVALUABLE: número insuficiente de intervalos NN**, nunca 0 %.

## Qué RR son NN

Un RR deja de ser NN si cruza un hueco de datos, toca un latido excluido (por el usuario o por el control de calidad),
viene de un R duplicado, sugiere un latido no detectado (mucho más largo que la mediana local) o es atípico frente a la
mediana local (posible ectópico o artefacto). La hoja de intervalos dice para cada RR si es NN y por qué no.

## RR frente a NN

La «DE de todos los RR» y la «RMSSD de todos los RR» del resumen del ECG usan todos los RR positivos, incluidos
atípicos y ectópicos. SDNN y la RMSSD de NN usan solo NN y pares contiguos. No son intercambiables.

## Especie

Umbrales por defecto: humano NN50 y NN20; rata NN5 y NN10; ratón NN5 y NN6. Se pueden cambiar en el panel ECG; el
resultado guarda los usados.

## Lo que no se calcula

LF, HF y LF/HF no se calculan: no hay todavía una implementación defendible para las especies y condiciones del
laboratorio.
