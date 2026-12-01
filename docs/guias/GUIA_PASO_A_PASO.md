# Señalidor 1.2.1 · Guía paso a paso

Esta guía sigue el trabajo completo con un ECG: abrir el programa, importar, analizar, revisar, corregir o añadir
marcadores, guardar y exportar, y al final cómo comparar grupos con estadística (sección 11). Las imágenes son de la
versión 1.2.0 con un ECG humano **sintético** (generado por el programa, no es de ningún paciente) y, en la sección
11, con valores de ejemplo inventados.

Señalidor es software de investigación y laboratorio. No es un dispositivo médico ni sirve para diagnosticar.

Si prefiere que el programa le vaya señalando cada paso sobre la pantalla, use los **recorridos guiados** (sección 10).

## 1. La pantalla de inicio

![Pantalla de inicio](img/g01_inicio.png)

Al abrir Señalidor aparece el espacio **Datos**. Desde aquí puede crear o abrir un proyecto, importar un registro,
analizar una carpeta completa por lotes, generar datos sintéticos de prueba o iniciar el **Recorrido guiado**.

La barra de la izquierda cambia de espacio de trabajo: Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados,
Comparación, Exportación y Ayuda. También se cambia con Ctrl+1 a Ctrl+0.

La primera vez que abre esta versión, el recorrido general se muestra solo. Para cerrarlo pulse **Terminar** o Esc.

## 2. Importar un registro

Pulse **Importar** en la barra de arriba (o Ctrl+I) y elija el archivo: texto exportado de LabChart (TXT o CSV) o un
XLSX. En el diálogo revise el nombre, la unidad y la función de cada columna y la frecuencia de muestreo.

![Registro importado](img/g02_registro_importado.png)

Encima de la gráfica, la **barra de contexto** dice qué registro y canal está viendo, la especie y el estado del
análisis. Con varios registros abiertos, el activo se elige en **Registro:** de la barra de herramientas.

**Especie.** Cambia los parámetros de detección y qué intervalos se miden. Para fijarla: clic derecho sobre el registro
en el árbol del proyecto › «Metadatos experimentales…» › especie (humano, rata o ratón). Si la barra de contexto dice
«no confirmada», confírmela antes de usar los valores.

## 3. Analizar

Pulse **Analizar todo** (o Ctrl+R). Hace en un paso la detección de R, los fiduciales (P, QRS y T), las mediciones y
el control de calidad, y deja la lista de lo que hay que revisar.

![ECG analizado](img/g03_ecg_analizado.png)

Lo que se ve después del análisis:

- **Gráfica (centro).** Los marcadores del latido elegido llevan su rótulo: Pon (inicio de P), QRSon (inicio del QRS),
  R, QRSoff (fin del QRS), Tpk (pico de T) y Tend (fin de T). En los demás latidos el marcador está, pero sin rótulo,
  para no tapar la onda. Las flechas de colores debajo son los intervalos medidos.
- **Ficha del latido (derecha).** RR, FC, PR/PQ, QRS, QT, Tp-Te, TQ y confianza del latido elegido, con los botones
  «Marcar revisado» y «Vista detallada».
- **Tabla de resultados (abajo).** Una fila por latido. Un clic en una fila lleva la gráfica a ese latido.

«Automática» no significa validada. Revise siempre lo marcado como pendiente.

### Cómo leer la tabla

| Código | Significado |
| --- | --- |
| AUT | automático, sin revisar |
| REQ (amarillo) | requiere revisión |
| COR (azul) | corregido a mano |
| REV | revisado y aceptado por usted |
| N/E | no evaluable (señal sin evidencia suficiente) |
| N/D | no disponible; la celda dice por qué, por ejemplo «falta QRS_fin» |

Un hueco nunca es un cero. Pase el cursor sobre una celda para ver cómo se calculó y de qué marcadores sale.

## 4. Qué marcador usa cada medición

| Marcador | Qué es | Mediciones que dependen de él |
| --- | --- | --- |
| R | pico R del QRS | RR y FC |
| P_inicio | inicio de la onda P | PR/PQ |
| P_fin | fin de la onda P | segmento PR/PQ |
| QRS_inicio | inicio del QRS (onda Q) | QRS, PR/PQ, QT y TQ |
| QRS_fin | fin del QRS (punto J) | QRS |
| T_pico | pico de la onda T | Tp-Te |
| T_fin | fin de la onda T | QT, Tp-Te y TQ |

Las fórmulas: QRS = QRS_fin − QRS_inicio; QT = T_fin − QRS_inicio; PR/PQ = QRS_inicio − P_inicio;
Tp-Te = T_fin − T_pico; TQ = QRS_inicio del latido siguiente − T_fin del latido.

Por eso, si la tabla dice «N/D · falta QRS_fin», ese latido no tiene QRS hasta que usted ponga el QRS_fin.

## 5. Corregir un marcador que está mal puesto

- **Moverlo:** arrástrelo con el ratón hasta el punto correcto. Pasa a «corregido» y las mediciones del latido se
  recalculan al soltarlo.
- **Eliminarlo:** clic derecho sobre el marcador › «Eliminar marcador». También desde la pestaña **Marcadores** del
  panel de análisis, eligiendo la fila y pulsando Supr. Las mediciones se recalculan.
- **Confirmarlo sin moverlo:** clic derecho › «Confirmar (marcar como revisado)».

Para ver un latido con más detalle use «Vista detallada» en la ficha del latido (o Ctrl+D).

## 6. Añadir un marcador que falta (por ejemplo QRS_inicio o QRS_fin)

**Paso 1.** Elija el latido en la tabla. La gráfica se coloca sobre él.

**Paso 2.** En la barra de herramientas, pulse la **flecha ▾** del botón **Marcador** y elija el tipo.

![Menú del tipo de marcador](img/g04b_menu_tipo_marcador_detalle.png)

El menú tiene todos los tipos: evento, pico_positivo, pico_negativo, inicio_respuesta, fin_respuesta, R, P_inicio,
P_fin, **QRS_inicio**, **QRS_fin**, T_pico, T_fin y nota.

**Paso 3.** Al elegir el tipo, el botón queda activo (resaltado) y dice el tipo elegido, por ejemplo
«Marcador: QRS_inicio». La barra de estado, abajo a la izquierda, también lo indica.

**Paso 4.** Haga clic sobre el trazo, en el punto exacto. El marcador se coloca en la muestra más cercana al clic y las
mediciones del latido se recalculan en ese momento. La barra de estado, abajo a la izquierda, dice lo que se midió en
ese latido, por ejemplo «Latido 7: QRS = 92 ms», o qué marcador falta todavía («QRS = N/D (falta QRS_fin)»). La tabla
selecciona ese latido.

El marcador que usted pone manda: si el latido ya tenía uno asistido del mismo tipo, la medición usa el suyo.

![QRS_inicio añadido](img/g05_qrs_inicio_anadido.png)

**Paso 5.** Para añadir otro del mismo tipo, haga otro clic. Para cambiar de tipo, vuelva a la flecha ▾. Para terminar,
pulse el botón (deja de estar resaltado) y los clics en la gráfica vuelven a servir para elegir latidos.

Recomendaciones:

- Ponga el marcador dentro del latido que quiere completar, entre su R y los R vecinos. Un marcador que queda separado
  de su latido por otro R no se usa para ese latido.
- Si el latido ya tiene un marcador de ese tipo mal puesto, arrástrelo en vez de añadir otro.
- El tipo **nota** no es un marcador de medición: al hacer clic pide un texto y deja un comentario en ese instante.
  Si al hacer clic le aparece una ventana pidiendo texto, el tipo elegido es «nota»: cambie el tipo con la flecha ▾.

**La misma opción está en el menú Editar.** Si la ventana es estrecha y el botón no se ve, use
**Editar › Añadir marcador** y elija el tipo: eso activa el modo. La casilla «Añadir con clic (activo)», arriba del
mismo submenú (y del menú de la flecha ▾), lo activa o desactiva.

![Menú Editar con el tipo de marcador](img/g06_menu_editar_tipo.png)

Cuando la barra de herramientas no cabe en la ventana, los botones que sobran pasan al botón **»** del extremo derecho
de la barra. Púlselo para verlos.

## 7. Deshacer

Ctrl+Z deshace la última corrección (mover, añadir o eliminar un marcador) y Ctrl+Y la rehace. El menú Editar y la
descripción emergente del botón **Deshacer** dicen qué se va a deshacer. Las mediciones vuelven a los valores
anteriores.

Cada corrección queda en la **Bitácora** (pestaña de Resultados) con el marcador, el latido, el valor anterior y el
nuevo. El historial de deshacer se pierde al cerrar el programa; la bitácora se guarda con el proyecto.

## 8. Recorrer lo pendiente

- **Ctrl+→ y Ctrl+←** saltan al latido siguiente o anterior con RR atípico.
- **Bandeja de revisión** (Ctrl+Shift+D, menú Análisis): filtra todas las filas pendientes, incompletas o de baja
  calidad y las recorre una por una.
- «Marcar revisado» en la ficha del latido deja constancia de que usted lo revisó. Es una decisión suya, no una
  validación del programa.

## 9. Ver resultados, guardar y exportar

![Resultados](img/g09_resultados.png)

El espacio **Resultados** muestra las tablas completas, la bitácora y la pestaña «Procedencia y avisos».

**Guardar** (Ctrl+S) guarda el proyecto (`.efproj`) con los registros, marcadores, correcciones y resultados, para
seguir otro día. Cada 5 minutos se guarda una copia de recuperación.

**Exportar** (Ctrl+E) crea archivos para usar fuera de Señalidor: Excel científico, CSV, informe HTML o PDF, figuras.

![Exportación](img/g10_exportacion.png)

Exportar no guarda el proyecto. Si cierra sin guardar, las correcciones se pierden aunque haya exportado.

## 10. Recorridos guiados y ayuda

Los recorridos guiados oscurecen la ventana y resaltan, paso a paso, la parte de la que hablan, con un recuadro que
explica qué hacer. La parte resaltada se puede usar mientras lee.

![Recorrido guiado: añadir marcadores](img/g07_recorrido_guiado.png)

- **Siguiente** o la flecha → avanzan; **Anterior** o ← retroceden; **Terminar** o Esc cierran.
- Hay tres: «Recorrido general de la pantalla», «ECG: analizar y corregir marcadores» y «Exportar resultados».
- Se abren desde **Ayuda › Recorridos guiados**, desde el espacio **Ayuda** o con el botón «Recorrido guiado» de la
  pantalla de inicio.
- Un recorrido solo explica: no cambia datos ni resultados.

![Recorrido guiado: tabla de latidos](img/g08_recorrido_tabla.png)

El espacio **Ayuda** (Ctrl+0) reúne esta guía, el manual completo, las guías por tema y los recorridos. F1 abre el
manual desde cualquier parte.

![Espacio Ayuda](img/g11_ayuda.png)

## 11. Comparar grupos: estadística y gráficas

El espacio **Estadística** (barra de la izquierda, o Ctrl+Shift+T) compara grupos como GraphPad Prism y hace la
gráfica con los asteriscos de significancia. Hay un recorrido guiado: Ayuda › Recorridos guiados › «Estadística».

**Paso 1. Los datos.** Una **columna por grupo** y un **animal por celda**. Puede escribirlos, pegarlos desde Excel con
Ctrl+V (si la primera fila son los nombres, se usan como grupos) o pulsar **Traer de Señalidor…**. Esta opción toma
una medida de los resultados (por ejemplo QT o FC) y deja una media por animal. Los grupos salen de Datos ›
Experimento. Así el n es el número de animales y no el de latidos.

**Paso 2. El diseño.** «Independientes» si cada grupo tiene animales distintos. «Pareados» si cada fila es el mismo
animal (antes y después, varias semanas).

**Paso 3. La prueba.** Déjela en **Automática** o elija una. Con dos grupos: t de Student, t de Welch o Mann-Whitney
(o t pareada y Wilcoxon). Con tres o más: ANOVA o Kruskal-Wallis (o medidas repetidas y Friedman), con comparaciones
múltiples (Tukey, Šidák, Bonferroni, Dunnett frente al control, Dunn...). Pulse **Analizar**.

![Resultados de la estadística](img/g13_estadistica_resultados.png)

El informe da la prueba, el valor p, el resumen con asteriscos, cada comparación con su p ajustado, los descriptivos
(n, media, DE, EEM...), la normalidad de cada grupo y un texto para métodos.

**Paso 4. La gráfica.** En la pestaña **Gráfica** elija el tipo (barras con puntos, puntos, cajas), la barra de error
(EEM, DE o IC 95 %) y qué comparaciones marcar. Los símbolos son los de Prism: ns, p ≥ 0.05; * p < 0.05; ** p < 0.01;
*** p < 0.001; **** p < 0.0001. Puede usar otro carácter (por ejemplo †) o escribir el valor p.

![Gráfica con significancia](img/g14_estadistica_grafica.png)

**Paso 5. Exportar.** «Exportar figura…» guarda PNG o TIFF (300 o 600 ppp), SVG o PDF. «Copiar figura» la deja para
pegarla en Word. «Exportar a Excel…» guarda todas las tablas. Todo queda guardado en el proyecto.

![Figura exportada](img/g15_figura_exportada.png)

Para dos factores (por ejemplo dieta y semanas) elija **Tabla: Agrupada**: una fila por animal con los dos factores y
el valor. El análisis es un ANOVA de dos vías y la gráfica agrupa las barras.

## 12. Problemas frecuentes

**No encuentro dónde elegir QRS_inicio, QRS_fin u otro tipo de marcador.**
Está en la flecha ▾ del botón «Marcador» de la barra de herramientas y en Editar › Añadir marcador (sección 6). En
la versión 1.1.0 la lista estaba al final de la barra y en muchas pantallas quedaba escondida; desde 1.1.1 está en el
propio botón.

**Hago clic y me pide un texto, como si fuera un comentario.**
El tipo elegido es «nota». Elija el tipo correcto con la flecha ▾.

**Añadí el marcador pero no aparece la medición.**
Lea la barra de estado: dice lo que se midió en ese latido o qué marcador falta. Para el QRS hacen falta QRS_inicio y
QRS_fin en el mismo latido; para el QT, QRS_inicio y T_fin. Compruebe también que el marcador quedó dentro del
latido correcto (entre su R y los R vecinos) y en el canal ECG analizado. Si el canal no tiene picos R, el programa lo
avisa: detecte los R en el panel ECG o márquelos con el tipo «R». En la versión 1.1.1 esto fallaba en proyectos de
versiones anteriores; desde 1.2.0 se recalcula siempre.

**Faltan botones en la barra de herramientas.**
La ventana es más estrecha que la barra. Pulse **»** en el extremo derecho, o maximice la ventana.

**La especie dice «no confirmada».**
Confírmela en los metadatos experimentales del registro (sección 2). Los umbrales y las mediciones dependen de ella.

**Un valor no cuadra o aparece un error.**
No use ese valor. Anótelo en la plantilla de incidencias con una captura de la pantalla y el ID del latido (columna
«ID del latido» de la tabla).
