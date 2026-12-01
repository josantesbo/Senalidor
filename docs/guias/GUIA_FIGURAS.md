# Figuras científicas

Archivo → «Generador de figuras científicas…» (Ctrl+Shift+G). Cada figura se exporta en PNG, en SVG (vectorial, para
editar o publicar) y con sus datos en CSV.

| Figura | Qué muestra | Notas |
|---|---|---|
| Tacograma RR | RR a lo largo del registro activo | Línea: NN consecutivos. Cruces: RR que no son NN (excluidos, atípicos o junto a un hueco) |
| Poincaré | NN i frente a NN i+1 | Solo pares de NN sucesivos. SD1 y SD2 descriptivos (Brennan et al., 2001) |
| Comparación entre grupos | Un punto por sujeto, mediana y rango intercuartílico | n = sujetos, no latidos ni registros |

## La unidad experimental

Si 10 ratas tienen 500 latidos cada una, hay 10 animales, no 5000. En la comparación entre grupos cada registro aporta su
valor, los registros de un mismo animal se promedian y el grupo se describe con un valor por animal: media ± DE, IC 95 %
(t de Student), mediana y rango intercuartílico.

Para que funcione, cada registro debe tener «Identificador del animal» y «Grupo experimental» en sus metadatos. Un
registro sin animal cuenta como un animal aparte y la figura lo avisa.

## Pruebas estadísticas

Esta figura no calcula valores p. Para comparar grupos con una prueba (t, ANOVA, no paramétricas, comparaciones
múltiples) y hacer la gráfica con los asteriscos de significancia, use el espacio **Estadística** (Ctrl+Shift+T,
desde 1.2.0): «Traer de Señalidor…» toma la misma medida con un valor por animal. La prueba depende del diseño
(independiente o pareado, medidas repetidas, número de grupos) y conviene decidirla antes de ver los datos.

Si un registro tiene varias señales ECG, la comparación usa la primera por nombre; la figura y el CSV dicen cuál.

Informe integrado y figuras de señal: Archivo → «Informe integrado del estudio…» (guía «Exportación»).
