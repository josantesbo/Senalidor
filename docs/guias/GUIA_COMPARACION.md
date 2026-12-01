# Comparación: medición manual frente a Señalidor

Espacio **Comparación** (Ctrl+8).

## Por registro (resúmenes)

1. Elija el parámetro (RR, FC, PR, QRS, QT, QTc, Tp-Te, TQ, SDNN, RMSSD, PAS, PAD, PAM o FC de pulso).
2. «Añadir el registro actual» o «Añadir todos los registros». El valor de Señalidor se toma del resultado de ese
   mismo registro (nunca de otro). «Rellenar valores de Señalidor» los actualiza si recalculó.
3. Escriba su valor manual en la columna «Manual» (o importe un CSV; «Plantilla CSV…» crea uno con las columnas
   registro_id, registro, sujeto, especie, parametro, unidad, manual, programa).
4. Compruebe la columna «Sujeto»: el animal o la persona. Se rellena con el identificador del animal de los metadatos.
5. «Calcular concordancia».

## Qué calcula

- Por fila: diferencia (Señalidor − manual), diferencia absoluta y error porcentual (100 · diferencia / manual).
- Por parámetro y especie (nunca mezclados): número de registros y de sujetos, sesgo por registro y por sujeto, DE de
  las diferencias y límites de acuerdo de Bland y Altman, con su gráfico.
- **La unidad experimental es el sujeto.** Si un sujeto tiene varios registros, el sesgo por sujeto da a cada sujeto el
  mismo peso y los límites usan el método de Bland y Altman (2007) para medidas repetidas. Con un registro por sujeto,
  Bland y Altman clásico (1986) con IC 95 % del sesgo y de los límites.
- Con menos de 5 sujetos los límites se marcan como orientativos.

«Exportar comparación…» escribe un libro con los pares y la concordancia. Las filas también van a la hoja COMPARACION
del Excel científico.

## Latido a latido

Para comparar puntos fiduciales latido a latido entre evaluadores (P, QRS, T de cada latido) está el formato de P0-02
y su herramienta (`tools/concordancia.py`), que calcula por derivación, condición y conjunto, con medidas repetidas por
sujeto. Los latidos nunca se tratan como observaciones independientes.
