# Registro de cambios

## 1.2.1 (25 de noviembre de 2026), publicada en GitHub el 30 de noviembre

Correcciones de la revisión de código de 1.2.0 y de lo visto al hacer la guía completa. Cada una tiene una prueba que
falla con 1.2.0 (`tests/test_e121_revision.py`).

- **Estadística:**
  - Con grupos sin variación (por ejemplo 1,1,1 / 2,2,2 / 3,3,3), el ANOVA, el ANOVA de Welch, el de medidas
    repetidas y el de dos vías se detenían con una división entre cero. Ahora dan un aviso claro, y la elección
    automática pasa a una prueba no paramétrica.
  - Al cambiar los datos después de analizar, la gráfica mezclaba los datos nuevos con los grupos y los p del
    análisis anterior: los corchetes caían sobre otras barras, o salía un error si cambiaban los nombres. Ahora el
    análisis se anula y pide pulsar Analizar.
  - «Traer de Señalidor» con el mismo animal en varios niveles (diseño pareado) llenaba cada columna por separado. Si
    faltaba un animal en un nivel, se emparejaban animales distintos. Ahora hay una fila por animal, rotulada, con la
    celda vacía donde falta, y se avisa.
  - «Cada grupo frente al control» se ignoraba con el ANOVA de Welch.
  - Guardar sobre un archivo abierto en Excel daba el error genérico; ahora dice que se cierre el archivo.
- **Marcadores ECG:**
  - Entre dos marcadores manuales del mismo tipo en un latido, manda el último añadido. Antes ganaba el más cercano
    al R: un QRS_fin nuevo no cambiaba nada si ya había otro corregido más cerca.
  - Marcar el primer R a mano ya no muestra el aviso «no hay picos R».
  - En resultados de versiones anteriores, la fórmula QTc se deduce del propio resultado. Antes se tomaba del panel y
    los QTc podían cambiar sin aviso al corregir un marcador.
- **Comparación:** con un solo sujeto se mostraba «nan» en la DE y en los límites, y el gráfico fallaba. El fondo
  del gráfico de Bland y Altman sigue el tema (antes era negro con el tema claro).
- **Presión:** tras «Analizar presión», la barra de contexto seguía diciendo «Presión: sin calcular en este
  registro»; ahora se actualiza. También busca el resultado con el canal del panel de presión, no con el de
  evocados.
- **Ayuda:** nueva «Guía completa: cada sección paso a paso», con capturas de cada espacio. Capturas del manual
  rehechas. El PDF de una guía toma el título de su encabezado.

## 1.2.0 (noviembre de 2026), sin publicar

Corrige lo que Isac vio con 1.1.1 y añade el espacio «Estadística».

- **Corregido: el marcador ECG añadido a mano aparecía, pero la medición no.** Había tres causas:
  - En proyectos hechos con versiones anteriores (0.6 a 1.0), el resultado no guardaba la fórmula QTc ni los
    umbrales NNx. Por eso no se recalculaba y solo quedaba un aviso en la barra de estado. Ahora esos dos valores se
    toman del panel ECG y el resultado se recalcula con su configuración guardada.
  - Si el latido ya tenía un marcador asistido o automático del mismo tipo más cerca del R, el manual se ignoraba
    (el QRS seguía igual). Ahora el marcador puesto o corregido a mano manda sobre el asistido del mismo latido.
  - Con picos R en el canal pero sin cálculo ECG previo, no pasaba nada. Ahora se calcula el canal con los
    parámetros del panel.
- Al añadir o mover un marcador ECG, la barra de estado dice lo que se midió en su latido («Latido 12: QRS = 84 ms ·
  QT = N/D (falta T_fin)») y la tabla selecciona ese latido. Si no se puede medir (canal sin picos R, recálculo
  automático desactivado), un mensaje lo explica una vez y dice qué hacer.
- **Nuevo: espacio «Estadística»** (Ctrl+Shift+T), al estilo de GraphPad Prism:
  - Tabla de columnas (un factor) o agrupada (dos factores).
  - Los datos se escriben, se pegan desde Excel o se importan de CSV/Excel. También se pueden traer de los
    resultados del proyecto con una media por animal, sin los latidos excluidos.
  - Pruebas: t de Student, t de Welch, Mann-Whitney, t pareada, Wilcoxon, ANOVA de una vía, ANOVA de Welch,
    Kruskal-Wallis, ANOVA de medidas repetidas (Greenhouse-Geisser), Friedman y ANOVA de dos vías (tipo III).
  - Comparaciones múltiples: Tukey, Šidák, Holm-Šidák, Bonferroni, Dunnett, LSD de Fisher, Games-Howell y Dunn.
  - Elección automática de la prueba con sus motivos.
  - El informe incluye descriptivos, normalidad (Shapiro-Wilk), varianzas (Brown-Forsythe y prueba F) y un texto
    para métodos.
  - Gráficas de barras, puntos o cajas con EEM, DE o IC 95 % y corchetes con * ** *** **** o «ns» (el carácter es
    configurable, por ejemplo †). Se exportan a PNG o TIFF de 300 o 600 ppp, a SVG y a PDF, y se pueden copiar.
  - Exportación a Excel. Todo queda guardado en el proyecto.
  - Los resultados se comprobaron contra statsmodels, pingouin y scikit-posthocs (`tests/test_e120_estadistica.py`).
- Recorrido guiado nuevo: «Estadística: comparar grupos y graficar». Guía paso a paso y manual con la sección de
  Estadística.

## 1.1.1 (noviembre de 2026), sin publicar

Corrección pedida por Isac y ayuda nueva. Sin cambios en el cálculo de ningún valor: solo cambia cuándo se recalcula
tras añadir o eliminar un marcador a mano.

- **Corregido: no se podía elegir el tipo de marcador.** En 1.1.0 la lista del tipo estaba al final de la barra de
  herramientas; con el rediseño la barra dejó de caber y la lista pasó al botón de desbordamiento, que además casi no
  se veía (su regla de estilo usaba un nombre equivocado). Sin la lista no se podían añadir QRS_inicio, QRS_fin ni los
  demás tipos. Ahora el tipo se elige con la flecha ▾ del propio botón «Marcador», que muestra el tipo elegido, y en
  Editar › Añadir marcador.
- **Corregido:** añadir un marcador ECG con un clic o eliminarlo (menú del marcador o Supr en la lista) dejaba los
  resultados «pendientes de recalcular»; solo moverlo recalculaba. Ahora los tres recalculan el registro y canal del
  marcador con los parámetros de ese resultado. Deshacer o rehacer esas acciones también recalcula: antes, deshacer
  un QRS_fin añadido quitaba el marcador pero dejaba su QRS en la tabla.
- **Interfaz:** el botón «Deshacer» ya no alarga la barra con lo que deshace (sigue en el menú Editar y en la
  descripción emergente). Región, Basal y Marcador van antes de las herramientas de zoom; Cursores A/B solo con icono.
  El botón «»» de desbordamiento se ve.
- **Nuevo: recorridos guiados** con recuadros flotantes (general, ECG y exportación): resaltan cada parte de la
  ventana, que sigue siendo utilizable, y explican qué hacer. Ayuda › Recorridos guiados, espacio Ayuda o botón
  «Recorrido guiado» de la pantalla de inicio; la primera vez se muestra el general.
- **Nuevo: «Guía paso a paso con imágenes»** (`docs/guias/GUIA_PASO_A_PASO.md`), primera de la lista de Ayuda, con
  capturas de 1.1.1 hechas con datos sintéticos (`tools/capturas_guia_paso_a_paso.py`). Capturas del manual
  regeneradas con 1.1.1; manual y guía de corrección manual actualizados.

## 1.1.0 (noviembre de 2026), versión única para el laboratorio, sin publicar

Reúne en una sola versión todo lo hecho desde 1.0.0: las correcciones de 1.0.1 (de rc1 a rc4, abajo) y las mejoras
científicas y visuales de 1.1. Sin cambios en ningún valor medido: la regresión celda a celda da 0 valores distintos.
Las compilaciones internas 1.1.0a1 y 1.1.0a2 quedan sustituidas por esta.

- **Nuevo:** generador de figuras con el animal como unidad, calibración de presión de dos puntos e identificador de
  latido (`latido_id`) en cada fila.
- **Retirado:** la exportación para Kubios HRV, que estuvo en las compilaciones internas. Sin acceso a Kubios no se
  podía comprobar.
- **Corregido:** el manual instalado decía «Versión del programa: 1.0.1rc4». Una prueba exige ahora que coincida.
- **Interfaz (rediseño integral del aspecto):**
  - Superficies blancas sobre un gris casi blanco, líneas finas en lugar de cajas alrededor de cada grupo y un solo
    color de acento (el petróleo del logotipo). Tipografía Segoe UI Variable.
  - Barra lateral clara: el espacio activo se marca con una píldora de acento y su icono en color.
  - Pestañas subrayadas, botones y campos planos con esquinas redondeadas, menús y ayudas emergentes redondeados,
    barras de desplazamiento finas.
  - Tablas sin rejilla pesada: la fila elegida en un tono suave, los grupos de columnas con una línea fina de color
    en lugar de una franja rellena.
  - Gráficas con ejes discretos y cuadrícula más tenue; trazos en una paleta sobria.
  - Leyenda de estados en una sola línea corta; el significado de cada código está en la ayuda emergente.
  - El panel de resultados arranca algo más alto: se ven más filas de la tabla.
- **Interfaz (rediseño, fase B, segunda parte):**
  - Ficha «Latido elegido» en el panel ECG, con RR, FC, PR/PQ, QRS, QT, Tp–Te, TQ, confianza, estado de revisión y
    los botones «Marcar revisado» y «Vista detallada».
  - Los marcadores del ECG (R, P, QRS y T) solo se rotulan en el latido elegido; en los demás, el tipo sigue en el
    color, la línea y la ayuda emergente. Las medidas del latido ya no se escriben sobre el trazo: están en la ficha.
- **Interfaz (rediseño, fase C, espacio Presión):**
  - La gráfica muestra solo el canal de presión elegido (casilla «Mostrar solo este canal en la gráfica»); al salir
    del espacio vuelven todos los canales.
  - La tabla de pulsos arranca más alta.
  - El panel avisa si menos del 80 % de los pulsos son válidos, el criterio adoptado para incluir un registro
    (`E101/DECISIONES_PRESION.md`). Es solo un aviso: no cambia el resultado.
- **Interfaz (rediseño, fase A):**
  - Barra de contexto en etiquetas cortas, coloreadas por estado. El detalle completo sigue en la ayuda emergente.
  - Medias del ECG en tarjetas, cada una con su n. Las tarjetas solo aparecen si la tabla sigue mostrando al menos
    una fila.
  - Acento petróleo del logotipo en lugar del azul genérico, y foco del teclado visible en los botones.
  - Árbol del proyecto sin la cabecera repetida «Proyecto».
- **Interfaz (rediseño, fase B, primera parte):**
  - Cada registro del árbol muestra su estado: «sin analizar», «N por revisar», «requiere revisión» o «sin
    pendientes». La frecuencia y la duración pasan a la ayuda emergente.
  - Los pasos del flujo ECG se muestran en lista y marcan los hechos (✓) y los que tienen algo pendiente (⚠).
- **Atención para quien lea el Excel con programas propios:** cuatro columnas del ECG cambian de encabezado.
  - `marcadores_copiados` pasa a «Marcadores copiados del promedio».
  - `confianza_latido` pasa a «Confianza del latido».
  - `clase_latido` pasa a «Clase del latido».
  - `calidad_tramo` pasa a «Calidad del tramo».

  La clave interna sigue en la hoja «Diccionario».

## 1.0.1rc4 (E101, noviembre de 2026), candidata sin publicar

- **Mejorado (rendimiento):** al mover un R solo se recalcula el desplazamiento de ese latido y de sus vecinos. Con 15 792
  marcadores, de 0,66 a 0,84 s en rc3 a 0,40 a 0,66 s, con la evaluación de calidad idéntica.
- **Nuevo (informe integrado):** logotipo en la portada, periodo para las figuras y anexos con figuras SVG y PNG y tablas
  XLSX y CSV.
- **Identidad:** la cabecera de inicio ya no dibuja el trazo con plumilla del logotipo de 1.0.0.

## 1.0.1rc3 (E101, noviembre de 2026), candidata sin publicar

Igual que 1.0.1rc2, más una corrección: con el tema oscuro, la vista previa del informe integrado mostraba texto oscuro
sobre fondo oscuro. Ahora es una hoja blanca de ancho fijo, también con escalas altas.

## 1.0.1rc2 (E101, noviembre de 2026), candidata sin publicar

Igual que 1.0.1rc1, más una corrección: el diálogo del informe integrado abría con un tamaño fijo y no cabía en pantallas
habituales con escala alta (por ejemplo, 1920×1080 al 150 %). Ahora se ajusta a la pantalla, sus opciones se desplazan y
los botones siguen a la vista.

## 1.0.1rc1 (E101, noviembre de 2026), candidata sin publicar

Sin cambios en detección de R, delineación, RR, FC, intervalos, QTc, HRV, filtros, evocados ni presión.

- **Corregido (edición):** mover un marcador ECG recalculaba el canal elegido en el panel, aunque el marcador fuera de
  otro, y con los parámetros del panel. Ahora solo se recalculan los resultados del registro y canal del marcador, cada
  uno con sus parámetros guardados.
- **Corregido (deshacer):** deshacer y rehacer una corrección ECG restauran el marcador y las mediciones de su canal, y
  vuelven al registro donde ocurrió el cambio.
- **Mejorado (rendimiento):** corregir un fiducial tarda 0,21 a 0,29 s con 15 792 marcadores (antes, 0,54 a 0,81 s). Mover
  un R tarda 0,45 a 0,53 s (antes, 0,55 a 0,86 s).
- **Nuevo:** informe integrado del estudio (PDF y HTML): selección de registros, canales y módulos, resumen previo, vista
  previa, señal completa, paneles de detalle, latido y pulso representativos, resultados y trazabilidad.
- **Identidad:** se restaura el logotipo original del piloto P02-R1.

## 1.0.0 (S100, 20 de noviembre de 2026), versión de investigación y laboratorio

Código de la candidata 1.0.0-rc1 (`d61190e`) más tres correcciones halladas al validar su instalador:

- el proyecto de demostración que acompaña al programa (guardado con la versión de desarrollo 0.2.0.dev0) mostraba al abrirlo «versión no reconocida… trabaje sobre una copia», aunque es anterior; ahora una versión de desarrollo anterior no avisa y una posterior sí (el actualizador conserva su formato estricto);
- con escalas de Windows altas (150 y 175 % en 1920×1080, 125 % en 1366×768) la barra de espacios escondía los últimos tras un botón casi invisible; ahora, si no caben con rótulo, muestra solo iconos con el nombre en la ayuda emergente; con botones más compactos, la página de inicio a 125 % en 1920×1080 muestra los diez con rótulo (con un proyecto abierto, la barra de herramientas resta altura y se ven como iconos);
- el aviso de «Proyectos recientes» vacío se ajusta al ancho en vez de salir cortado.

Batería completa, regresión y validación del instalador repetidas sobre 1.0.0.

## 1.0.0rc1 (S100, noviembre de 2026), candidata a versión de investigación y laboratorio

Base: P02-R1 (código `9f55847`). Sin cambios en la detección de R, la delineación, RR, FC, intervalos, QTc, HRV,
umbrales NNx, filtros, evocados ni multicanal: las 16 hojas del libro de mediciones y las 20 tablas del informe
coinciden celda a celda con P02-R1 (solo se añaden columnas y hojas de calidad). H2 no se integra; A4 sigue abierto.
- **Corregido (exportación):** se elige qué exportar: registro actual, registros seleccionados o todos, por
  identificador interno, con canales, módulos y periodo opcionales, resumen previo y vista previa (Ctrl+E). El nombre
  propuesto es el del registro exportado (antes, el del primer archivo importado).
- **Corregido (privacidad y alcance):** la exportación de texto escribía mediciones de registros excluidos y sin
  `registro_id`.
- **Nuevo:** libro Excel científico (RESUMEN, REGISTROS, ECG, HRV, PRESION_ARTERIAL, EVOCADOS, MULTICANAL,
  CALIDAD_SEÑAL, ANOTACIONES, COMPARACION, METADATOS, BITACORA, LEYENDA) con bloque de identificación, encabezados
  agrupados e inmovilizados, filtros, decimales por unidad y estados en texto.
- **Nuevo:** informes completo y breve con portada, índice navegable, calidad de señal, presión arterial, parámetros,
  notas, trazabilidad y versión del software.
- **Nuevo:** tabla de resultados por grupos (Identificación, Detección, Intervalos, HRV, Calidad, Revisión), vistas,
  selector de columnas, columnas de identificación fijas, decimales por unidad, ayuda científica por celda y zoom.
- **Nuevo:** seis estados de resultado: AUTOMÁTICO, REVISADO, CORREGIDO MANUALMENTE, NO EVALUABLE, REQUIERE REVISIÓN
  y NO DISPONIBLE.
- **Nuevo:** calidad del ECG por ventana y por registro (Buena, Aceptable, Deficiente, No evaluable, con su motivo),
  confianza y clasificación de cada latido, y control de resultados: los latidos sin evidencia no entregan RR, FC ni
  intervalos y no entran en resúmenes ni en la HRV. Criterios prerregistrados cumplidos en desarrollo y validación
  sintéticos (S100/S7_calidad).
- **Nuevo:** presión arterial continua (humano, rata, ratón): canales candidatos, unidades con «UNIDAD NO
  DETERMINADA», pulso a pulso PAS, PAD, PAM, PP, FC de pulso, tiempos, dP/dt y área; tipo arterial o ventricular.
  Criterios prerregistrados cumplidos (S100/S10_presion). Enmienda V-PA2 (abstención): la saturación exige
  mesetas, el intervalo atípico se juzga frente a la mediana local y la presión ventricular tiene límites de
  plausibilidad propios; antes se retenía el 1,07 % de los pulsos buenos y quedaban en revisión el 40 % de los pulsos
  con un cambio de frecuencia y todos los ventriculares.
- **Nuevo:** comparación manual frente a Señalidor por registro, sujeto, especie y parámetro con Bland y Altman por
  sujeto.
- **Nuevo:** ejemplos sintéticos de ECG de ratón y de presión arterial de humano, rata y ratón, con solución conocida;
  «Acerca de» y el informe muestran el estado «Research/Laboratory Release».
- **Interfaz:** diez espacios (Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados, Comparación,
  Exportación, Ayuda; Ctrl+1 … Ctrl+0), página de ayuda con guías, panel multicanal, calidad en la barra de contexto,
  logotipo e identidad visual nuevos.
- Autoprueba del ejecutable: paso `candidata_s100`.

## 0.9.0a5 (P02-R1, 16 de noviembre de 2026), alfa de investigación — revisión de calidad del piloto

Base: P02 (código `17fee1d`). Sin cambios en detección de R, delineación, HRV, QTc, umbrales NNx, exclusiones ni
valores exportados (comparados celda a celda con 0.9.0a4); A4 sigue abierto; H2 no se integra; mismo AppId piloto.
- **Corregido (privacidad):** informes completos (HTML/PDF), metadatos de XLSX/CSV/texto, hoja «Procedencia» y paquete
  para publicación sin seudonimizar ya no escriben la carpeta de origen ni la del proyecto (revelaba la cuenta de
  Windows): solo el nombre del archivo, su SHA-256 y el identificador del registro (`io/shareable.py`). Las rutas en
  avisos de importación, descripción experimental y bitácora se sustituyen por «[carpeta local omitida]».
- **Corregido (figuras):** la figura representativa del informe completo es la del registro y canal activos (por
  identificador), no la del último cálculo del proyecto; pie con nombre, identificador y canal; aviso si no hay figura.
  Tabla de procedencia, descripción experimental y avisos con el identificador de cada registro.
- **Corregido (pantalla):** el resumen de «Resultados ECG» ya no se recorta con el panel bajo (150 %): prioridad de
  espacio, mínimo de dos líneas enteras y barra vertical si no cabe.
- Autoprueba del ejecutable: paso `candidata_p02r1` (salidas sin carpeta local, dos registros homónimos, figura del
  registro activo, PDF reales para leerlos desde fuera).

## 0.9.0a4 (P02, 15 de noviembre de 2026), alfa de investigación — piloto controlado de laboratorio

Base: P01 (código `ffb4e6e`/`60b7c63`). Sin cambios en detección de R, delineación, HRV, QTc, umbrales NNx,
exclusiones ni exportaciones; A4 sigue abierto; H2 no se integra.
- **Corregido (varios registros):** la pestaña «Resultados ECG», su resumen, la barra de contexto, la revisión de
  latidos, el filtro de marcadores excluidos y la recalculación automática usaban el último ECG calculado de
  cualquier registro. Ahora usan el del registro (identificador interno) y canal activos; si no hay, la tabla queda
  vacía con «sin calcular en este registro y canal» y dice en qué canal del registro sí hay resultados. Cambiar de
  registro no recalcula. Misma regla en «Resultados de evocados». Tras reabrir un proyecto, la vista usa la entrada
  por registro (la que va a los informes).
- Aviso «REQUIERE REVISIÓN» (latidos incoherentes) visible también en el resumen de «Resultados ECG» y en la barra.
- Autoprueba del ejecutable: paso `candidata_p02` (dos registros con el mismo nombre, uno sin calcular, alternancia,
  exportación por registro).
- `tools/prueba_instalador_inno.ps1`: la comprobación de «una sola entrada de desinstalación» al actualizar usaba el
  AppId histórico fijo; ahora usa el AppId probado.

## 0.9.0a3 (P01, 14 de noviembre de 2026), alfa de investigación — piloto controlado de laboratorio

Base: U01-R1 (código `17f523b`). Sin cambios en detección de R, delineación (P, QRS, T) ni cálculo de HRV; A4
sigue abierto; H2 (prototipo de ratón) no se integra. Corrige tres defectos hallados en los ensayos del piloto:
- **Exportar a una carpeta sin permiso de escritura colgaba el programa** (bucle sin fin al crear el temporal en
  Windows). Ahora se muestra «Sin permiso para escribir en la carpeta de destino» y el proyecto sigue intacto.
- **Control de revisión de coherencia de latidos (no cambia valores):** si los «R» detectados no se parecen entre sí
  (correlación mediana con el latido mediano < 0,6), el resultado ECG, la HRV (`advertencias_hrv`) y el informe del
  análisis automático dicen «REQUIERE REVISIÓN: … la señal puede no contener ECG evaluable». Antes, ruido puro
  (electrodo suelto) daba RR, FC y HRV sin un aviso específico. Umbral elegido con señales sintéticas, no validado
  con registros reales.
- **Rótulos:** en la hoja «Estadísticas» del XLSX y en el CSV de resumen, los índices de todos los RR (`rmssd_ms`,
  `rr_de_ms`) llevan su nombre («RMSSD de todos los RR», «DE de todos los RR») y entran en el diccionario, para no
  confundirlos con SDNN y RMSSD de NN. Los valores no cambian.
- Menú «Ayuda → Actualizaciones (desactivadas en esta versión)…»: el actualizador sigue sin servicio ni claves; el
  mensaje dice que no se contacta ningún servidor.
- Autoprueba del ejecutable: paso `candidata_p01` (tres especies, nombres duplicados con registro excluido y quitado,
  pNNx sin pares, cambio de especie, D1–D3).

## 0.9.0a2 (U01-R1, 13 de noviembre de 2026), alfa de investigación

Consolidación de U01 (0.9.0a1). Sin cambios en detección, delineación ni HRV (A4 sigue abierto).
- **Exportaciones:** prueba con PDF real (completo, breve y seudonimizado) y todas las salidas. Corregido: el centro
  de exportación con alcance «selección» exportaba filas de dos registros con el mismo nombre; en proyectos guardados
  por versiones anteriores tras quitar el primer registro, el título heredado de ese registro seguía en las salidas.
  Confirmación del alcance (registros, canales, excluidos) antes de exportar cuando hay varios registros.
- **Actualizador (sigue desactivado):** la raíz de confianza está en el programa, no en la configuración; no se
  siguen redirecciones; carga firmada validada (tipos, longitudes, claves repetidas); descargas con Range incorrecto
  o restos ajenos; una actualización a la vez; el instalador se lanza después de resolver los cambios sin guardar.
- **Compatibilidad:** aviso al abrir un proyecto guardado por una versión posterior; los proyectos con registros
  excluidos declaran la versión mínima (las versiones anteriores a 0.9.0a1 ignoran la exclusión).
- Rótulos distintos para los índices de todos los RR y los de NN.

## 0.9.0a1 (U01, 12 de noviembre de 2026), alfa de investigación

Base: M03 (`d8f4ac0`). Sin cambios en la detección ni en la delineación ECG (A4 sigue abierto).
- **Integridad de informes y exportaciones (cambia lo exportado):** un registro quitado del proyecto ya no aparece
  en ninguna salida (antes sus mediciones seguían en XLSX, CSV, informes, paquete y hoja del laboratorio, y el
  título podía conservar su nombre). Nueva opción por registro «Incluir en informes y exportaciones», que excluye
  sin borrar. Cada exportación lleva el alcance exacto (registros, canales, ids, huellas) y una columna
  `registro_id`. Con varios registros, la procedencia lista los metadatos de cada uno. El control de calidad ya no
  mezcla resultados de otros registros. Exportaciones atómicas.
- **HRV por especie:** NN, SDNN, RMSSD de NN y NNx/pNNx (humano NN50/NN20, rata NN5/NN10, ratón NN5/NN6; umbral
  elegible) con pares solo entre intervalos NN contiguos, denominadores, exclusiones por causa y «no evaluable» en
  lugar de 0. Sin especie confirmada no hay pNNx. Hojas `ecg_hrv` y `ecg_hrv_intervalos`. Los RR, FC y RMSSD de la
  tabla existente no cambian.
- **Cambio de especie:** invalida los resultados ECG del registro hasta recalcular (sin reetiquetar valores).
- **Actualizaciones (experimental, desactivado):** cliente con manifiesto firmado y dos canales; «Ayuda > Buscar
  actualizaciones…» solo informa mientras no haya un servicio autorizado.
- Advertencia de la corrección de Mitchell actualizada (Mulla et al. 2022).

## 0.8.0a2 (M03, 12 de noviembre de 2026), alfa de investigación

Base: M02 (`b7efe63`). Sin cambios en los valores por defecto del motor ECG (dos hipótesis de onda T se evaluaron y se
rechazaron según sus criterios prerregistrados; ver `M03/M03_EXPERIMENTOS_CIENTIFICOS.md`).
- **ECG humano: lectura estricta de investigación** (QRS, PR/PQ, QT, Tp–Te solo con latidos cuyos dos fiduciales
  coinciden con la medida del propio latido), con n y cobertura, en los informes y en la hoja
  «ecg_lectura_estricta». No cambia la lectura normal.
- **Paquete para publicación** y **PDF vectorial** de figuras.
- **Evocados superpuestos (cambia resultados respecto a 0.8.0a1):** las áreas e integrales quedan no disponibles
  también con límites manuales (no atribuibles a una sola respuesta); los valores corregidos a mano se conservan.
- Proyectos dañados: siempre un mensaje claro (antes, tres tipos de daño daban un error interno).
- Registro de errores sin rutas personales ni nombres de archivos de datos.
- Gráfica: etiquetas cortas de los fiduciales; la procedencia, en el tooltip (antes se solapaban).
- Créditos con la grafía literal del creador (se retiraron tildes añadidas por suposición en 0.8.0a1); confirmación
  pendiente.
- Investigación: EXP05 (pico de T con prominencia) rechazado; diagnóstico del pico de T en `M03/`.

## 0.8.0a1 (M02, 11 de noviembre de 2026), alfa de investigación

Base: M01 (`73dcc80`, código idéntico en `26a4d9f`). «a1» indica que es la primera alfa hacia 0.8.0: la misión M02 se
cerró con una parte de su alcance (ver `M02/M02_INFORME_FINAL.md`). Sin cambios en el motor ECG: el método por defecto
y el asistido dan exactamente los mismos resultados que M01 en LUDB y QTDB (desarrollo).
- **Lote (cambia el comportamiento por defecto):** exige especie confirmada en los ECG. El análisis exploratorio de
  ECG sin especie confirmada es ahora una casilla explícita («Modo exploratorio») o `--especie advertir`.
- **Evocados (corrección):** en una respuesta superpuesta, el inicio y el fin corregidos a mano se borraban sin aviso;
  ahora se conservan con el motivo, y las áreas entre esos límites quedan pendientes de revisión.
- Bandeja de revisión del análisis automático: guarda todas las incidencias (antes, como mucho 300 discrepancias por
  canal), carga incremental, filtros por texto, canal y categoría, orden de prioridad, total visible.
- Informe breve (HTML o PDF, una o dos páginas, seudonimizado por defecto).
- Identidad: símbolo nuevo de un solo trazo (latido y rata), con variantes pequeña y monocroma. El nombre no cambia.
- Investigación (sin cambios en el producto): EXP04, fin de T por el indicador de área de Zhang (2006), **rechazado**
  por sus criterios prerregistrados (mejora la cola, pero sesgo y disponibilidad fuera de margen en QTDB). Diagnóstico
  de la cola del fin de T en `M02/M02_BENCHMARK.md`.
- Benchmark: `metodo@fin_T` para evaluar otro método de fin de T sin tocar el producto.

## 0.7.0rc1 (M01, 11 de noviembre de 2026), candidata intermedia

Base: L01 (`a5398d5`). No es la 1.0: varias fases de M01 quedaron incompletas (ver `M01/M01_INFORME_FINAL.md`). El método ECG por defecto (automático clásico) y el asistido no cambian; la verificación sintética sigue en 93/94 (A4).
- Informe seudonimizado: la tabla «Registros y procedencia» ya no pierde el SHA-256, la fs ni las muestras (la expresión de rutas se comía las celdas hasta la primera coma). Las rutas conocidas se eliminan enteras aunque tengan espacios.
- Terminología: «seudonimizada (no es anónima)» en lugar de «anonimizada» en la interfaz, el informe y los metadatos de las exportaciones.
- Lote: estado de especie por archivo (confirmada, no confirmada, sin ECG) en el informe y en la hoja «archivos». Nuevo modo «exigir especie confirmada» (casilla del diálogo o `--especie exigir`): un archivo con ECG sin especie confirmada no se guarda ni se exporta y queda «bloqueado». El modo por defecto («advertir») analiza como antes y lo marca como procesamiento experimental.
- Informe: aviso «PENDIENTE DE RECALCULAR» si los marcadores del ECG cambiaron después del último cálculo (la exportación de mediciones ya lo indicaba).
- Importación: avisos nuevos cuando una columna no tiene valores numéricos y no se importa, cuando `Interval=` es 0 o negativo y se ignora, cuando una columna de tiempo no es creciente y se importa como canal, y cuando hay valores infinitos (antes se contaban como NaN). Los datos no cambian.
- **Evocados (cambia resultados):** si la ventana de respuesta de un evento contiene el evento siguiente, o su basal previa contiene la respuesta anterior, el inicio, el fin, las duraciones, las áreas y las integrales quedan **no disponibles** con el motivo, y picos, latencias y pendientes pasan a pendientes de revisión. Antes se daban límites que abarcaban dos respuestas como valores automáticos.
- ECG humano, análisis automático: nuevo motivo en la lista «revisar»: «discrepancia entre la medida del latido y la plantilla» o «sin medida propia del latido» (máximo 300 por canal). Respaldado por una evaluación con LUDB (conjunto de prueba, prerregistrada): en esos fiduciales el p90 del error es de 36 a 198 ms, frente a 6 a 38 ms en los demás. No cambia ningún valor. No se aplica en rata ni ratón.
- Experimental (sin interfaz): `analysis/ecg_individual.py`, delineación individual con control de consistencia. No se promovió: incumplió uno de sus criterios prerregistrados.
- Benchmark reproducible con QT Database 1.0.0 y LUDB 1.0.1 (`tools/benchmark_ecg_m01.py`, partición LUDB por sujeto congelada antes de evaluar).

## 0.6.0rc3 (L01, 11 de noviembre de 2026), candidata de laboratorio

Base científica: C01 (`ee5331e`) con la interfaz de `exp/ux-procedencia` (`5a40884`). Ningún algoritmo, filtro, parámetro ni umbral cambia: la verificación sintética da los mismos 93/94 criterios que C01 y el análisis automático de 14 escenarios sintéticos coincide exactamente.
- Versión y compilación: `0.6.0rc3 (L01, compilación xxxxxxxx)` en el título, la barra de contexto, «Acerca de», los informes, las exportaciones (`compilacion`) y los proyectos (`app_build`). El ejecutable lleva un sello con el commit, la rama y la fecha. `Iniciar_Senalidor_L01.bat` abre solo el código de su carpeta y se niega a abrir si `efanalyzer` viene de otro sitio.
- Especie visible: barra de contexto (registro, canal, especie, preajuste, estado del cálculo, latidos y n por intervalo, pendientes). El resultado ECG guarda la especie confirmada, su origen y el preajuste usado; el resumen avisa si la especie no está confirmada o no coincide. «Analizar todo» pregunta la especie cuando no está confirmada (solo con una persona delante); la respuesta va a los metadatos y a la bitácora. La especie no se deduce de la duración del QRS.
- Mediciones no disponibles: por intervalo, latidos con valor, no disponibles, pendientes, excluidos y motivo principal. El resumen dice por qué un intervalo entero quedó sin valores. Filtros nuevos de la tabla: alguna medición no disponible, PR/PQ, QT o TQ no disponible y marcadores copiados del promedio.
- Trazabilidad: cada análisis automático deja una copia congelada de su resultado ECG (`ecg_automatico_original`), que las correcciones no cambian. Mover un marcador registra también registro, canal, latido, origen anterior y variables afectadas. El informe compara automático y actual y lista las correcciones.
- Informe: versión y commit; especie y preajuste; tabla de disponibilidad y estadísticos con el n real de cada media (misma selección de latidos que el resumen); opción de informe seudonimizado (registro, sujeto y proyecto con códigos; sin rutas ni notas libres), que se ofrece por defecto al exportar desde la interfaz.
- Exportaciones: hoja «ecg_disponibilidad»; el resumen del análisis automático y del lote incluye `QRS_n`, `PR_PQ_n`, `QT_n`, `Tp_Te_n`, `TQ_n`, `TQ_RR_menos_QT_media_ms` y el aviso de especie (R02-D3).
- Figuras: PNG a 1600 px, 300 ppp (17 cm, 2008 px) o 600 ppp (4016 px) con la resolución escrita en el archivo. La exportación SVG fallaba siempre con pyqtgraph 0.14 y PySide6 6.12 (también en C01); ahora usa QSvgGenerator con el modo de exportación de pyqtgraph: trazados y texto vectoriales, sin mapas de bits, y sin los marcadores que quedan fuera del intervalo visible.
- Instalador: AppId, carpeta y grupo del menú Inicio configurables; la candidata se instala aparte («Señalidor L01») sin reemplazar otras versiones.
- Autoprueba del ejecutable: paso «candidata_l01» (sello de compilación, barra de contexto, n coherentes, SVG vectorial, PNG 300 ppp, informe seudonimizado).
- Capacitación: `capacitacion_L01/` (manual, guía rápida, guion, ejercicios sintéticos, hoja de evaluación, errores frecuentes, instalación y reversión), `tools/l01_ejercicios.py` y `tools/capturas_l01.py`.
- Sigue sin corregir el fallo conocido A4 (inicio de P con ruido y deriva; 93/94 criterios).

## 0.6.0rc2 (N06, 6 de noviembre de 2026), candidata experimental local

Correcciones del flujo ECG humano encontradas con 11 ECG reales del laboratorio (`ANALISIS_ECG_HUMANOS_N06.md`). Sin cambios en los parámetros de ninguna especie.
- Especie (DEF-N06-02): el análisis automático, el lote y el panel ECG usan la especie confirmada del registro: la de sus metadatos o, si están vacíos, la del perfil activo. Antes, con el perfil humano aplicado, la forma de la señal podía elegir el preajuste de rata (3 de 11 ECG humanos). Sin especie confirmada, la propuesta por la forma se mantiene pero va a «revisar» como «especie no confirmada». Si metadatos y perfil no coinciden, mandan los metadatos y se avisa. En el panel, detectar R, QRS, P o T carga los parámetros de la especie confirmada y lo registra; recalcular lo ya marcado no cambia el preajuste y solo avisa.
- Método de fin de T e inicio de P (DEF-N06-01): el análisis automático, el lote y el perfil humano usan el método base de la especie (trapecio en humano). Antes usaban la tangente porque el estado que pasaban al panel no llevaba el método y se tomaba por un proyecto anterior a 0.6.0. Los perfiles ECG integrados pasan a la versión 3. Un proyecto o perfil guardado antes de 0.6.0 sigue usando la tangente.
- Traslado desde el latido promedio: la comprobación de «tramo sin forma» medía la variabilidad entre latidos incluyendo el desplazamiento de basal de cada uno, que la correlación ignora. En los ECG del laboratorio eso dejaba todos los marcadores copiados de la plantilla y los intervalos idénticos en todos los latidos. Ahora se resta la media de cada tramo. Cada marcador dice si se ajustó al latido («plantilla: ajustado +x ms, r = …») o se copió («plantilla: copiado»); la nueva columna «marcadores_copiados» y la nota de cada intervalo lo indican. Con búsqueda de 0 ms la posición cuenta como copiada (antes, como ajustada).
- Exportación Windows-1252 (DEF-N06-03): fallaba con las notas de TQ («−») y QTc («∛»). Ahora los símbolos con un equivalente que conserva el significado se sustituyen según una tabla fija (`text_export.SUSTITUCIONES`) y se listan en la cabecera del archivo y en pantalla. Un símbolo sin equivalente detiene la exportación con un mensaje que lo nombra y recomienda UTF-8, sin dejar archivo.
- Calidad: una meseta en el extremo del canal que se explica por el redondeo de un pico liso ya no se informa como «posible saturación» («meseta por redondeo», informativo). Con el rango de adquisición conocido, una meseta lejos de él se informa como «meseta en el extremo» (posible artefacto). La saturación en el rango y las señales recortadas se siguen detectando.
- Posición de R: aviso cuando el R detectado está en una deflexión negativa con una onda positiva comparable cerca (posible S), y nota informativa si el complejo es predominantemente negativo (QS), que no es un error por sí mismo. En el automático, además: latido prematuro con forma distinta del promedio (posible R sobre T o artefacto) y R de baja amplitud o polaridad contraria.
- Herramientas: `tools/evaluar_traslado_qtdb.py --conjunto` (para no volver a usar los registros de prueba de N05).

## 0.6.0rc1 (N05, 5 y 6 de noviembre de 2026), candidata de investigación

Precisión del ECG humano comprobada con registros reservados, estados de revisión coherentes y atribución sin aval institucional.
- ECG humano:
  - el fin de T y el inicio de P usan el método del trapecio (Vázquez-Seisdedos 2011), antes la tangente;
  - el QRS usa una búsqueda de ±0,14 s y un tramo sostenido de 12 ms, antes ±0,10 s y 8 ms.

  Se eligió con 62 registros de desarrollo de la QT Database y se evaluó una sola vez con 43 registros reservados. Allí el sesgo del QT pasa de −35/−31 ms a −9/−1 ms y su |error| medio baja 13–16 ms (IC 95 % sin el cero). Ningún punto cumple aún las tolerancias CSE. `docs/VALIDACION_ECG_N05.md`.
- Rata y ratón sin cambios: los resultados son idénticos bit a bit a 0.5.0b1.
- Panel ECG: selector «Fin de T e inicio de P» (base de la especie, tangente o trapecio). Los proyectos guardados antes de 0.6.0 se abren con la tangente para reproducir sus resultados. Si el método difiere de la base, se avisa.
- Latido promedio en humano: la plantilla cubre de −0,45·RR a +0,65·RR. Con la ventana simétrica, el fin de T solo se podía trasladar en el 59–68 % de los latidos de la QT Database; ahora en el 100 %.
- Corrección: un latido con un marcador corregido a mano seguía como «pendiente» si otro de sus marcadores era asistido. Ahora figura como «corregido», y la nueva columna «Marcadores corregidos» dice cuáles. Los valores que dependen de un marcador asistido siguen con estado «pendiente_revision».
- Corrección: la onda T del último latido no se mide si el registro termina antes de completar su ventana. Antes daba un falso pico en el borde del filtro.
- Importación: un XLSX dañado y una frecuencia de muestreo no deducible dan un aviso que explica la causa. Antes salía un error interno (`BadZipFile`) o un mensaje genérico.
- Atribución: «desarrollado para el Laboratorio de Farmacia Clínica». El editor que muestran Windows y el instalador es «Señalidor, proyecto de investigación (sin aval institucional)». El aviso dice que el programa no está autorizado para uso clínico.
- Herramientas: `tools/particion_qtdb.py`, `tools/comparar_qtdb.py` (bootstrap de registros), `tools/evaluar_traslado_qtdb.py`, y `tools/validar_qtdb.py` con `--conjunto`, `--final`, `--cfg` y `--procesos`.

## 0.5.0b1 (N04, 5 de noviembre de 2026), candidata

TQ visible y corregible, exportación fácil de encontrar y especie elegible con parámetros ajustables.
- TQ: capa propia de anotación «Intervalo TQ» (puntos en el fin de T y en el inicio del QRS siguiente, flecha rotulada con el valor de la tabla); botón «Ver TQ sobre la onda» en el panel ECG; en la vista detallada se arrastra también el inicio del QRS siguiente y TQ se recalcula al soltar. El último latido da «no disponible: no hay QRS siguiente». Los huecos de datos dan «no disponible». El latido siguiente excluido o con RR atípico deja TQ pendiente de revisión, y el excluido además fuera del resumen. Resumen con media, mediana, DE y n, la comparación con RR − QT y el cambio máximo de QR. `docs/INTERVALO_TQ.md`.
- Especie en el panel ECG (rata, ratón, ECG humano — investigación): carga todos los parámetros base (R, QRS, onda T, onda P), que se pueden ajustar y restablecer. Los ajustes se ven bajo el selector y se registran en el resultado. Cambiar de especie no recalcula los resultados existentes. Rata sigue siendo la especie por defecto.
- QTc: Framingham y Hodges, con referencia. Cada valor avisa si la fórmula viene de otra especie, si la FC humana está fuera de 60–100 lpm o si el RR es atípico.
- Perfiles integrados «ECG humano — investigación» y «ECG de ratón». Los de ECG llevan métodos, parámetros, unidades, referencias, limitaciones y estado de validación. `docs/PERFILES_POR_ESPECIE.md`.
- Centro de exportación (Ctrl+E): tabla, columnas, filas (todas, incluidas, seleccionadas), formato XLSX/CSV/TXT, vista previa, ruta del archivo, abrir archivo o carpeta, configuración guardada. Accesible desde el menú Archivo, la barra de herramientas, las pestañas de resultados, los paneles ECG y Evocados, el informe automático y el espacio Informes. «Exportar mediciones (todo)» pasa a Ctrl+Shift+E. `docs/EXPORTACIONES_N04.md`.
- Corrección: el CSV de «Exportar mediciones» no protegía el texto que empieza por `=`, `+`, `-` o `@` contra su interpretación como fórmula.
- Concordancia del ECG humano con la PhysioNet QT Database (105 registros, 3623 latidos anotados por cardiólogos): detección de R del 98–99 %; la delimitación asistida no cumple las tolerancias CSE y debe revisarse latido a latido (`docs/VALIDACION_QTDB_HUMANO.md`, `tools/validar_qtdb.py`, lector WFDB en `tools/wfdb_lectura.py`).
- Corrección: la onda T asistida no daba resultado a 250 Hz (ventana basal de 2 muestras); a 1 kHz o más no cambia nada.
- QTc por defecto: Fridericia en humano; ninguna en rata y ratón.
- Compatibilidad Windows: evaluación documentada (`docs/COMPATIBILIDAD_WINDOWS.md`). Decisión del laboratorio: Windows 10 (1809+) y 11 x64; sin edición heredada. Pruebas que mantienen el núcleo científico sin Qt y con sintaxis de Python 3.8.

## 0.4.0b1 (N03, 26 y 27 de octubre de 2026)

Revisión de cada medición sobre la onda, número variable de canales y exportaciones profesionales.
- Anotaciones de medición sobre la onda al elegir una fila: basal y su ventana, picos, pico a pico, amplitud de cada fase, duración con su criterio, latencias, área positiva y negativa, pendientes; en ECG, ondas P/QRS/T, PR, QRS, QT, Tp–Te y RR. Capas conmutables (tecla A); se dibujan con los mismos valores de la tabla (pruebas de coincidencia).
- Gráfica → tabla: un clic sobre un evento o latido selecciona su fila. Evento siguiente/anterior (Alt+→/←).
- Vista detallada del evento (Ctrl+D): ventana no modal con anotaciones, medidas con estado y criterio, corrección arrastrando picos, inicio y fin, o R y fiduciales en el ECG (recalcula sin tocar el original), revisión y exclusión.
- Informe científico con el evento y el latido representativos anotados; aviso cuando los parámetros del panel no son los de la tabla; listar los eventos de una región.
- ECG con varias derivaciones: nombre de la derivación, derivación principal y R comunes («Usar los R de otra derivación», también en el análisis automático).
- Comparar condiciones (estadística por condición de los eventos incluidos).
- Lotes: cola con estado, filas medidas, elementos a revisar, avisos y errores por archivo; reintento de los fallidos en una subcarpeta.
- Estados de revisión por evento: detectado automáticamente, pendiente, corregido, revisado, no identificable, rechazado; se guardan y se exportan.
- Tablas: ordenar, buscar, filtrar por estado, columnas ocultables y movibles, copiar (Ctrl+C) y exportar la selección; columna «Condición».
- Unidades de presentación (V/mV/µV, s/ms/µs, derivadas, integrales, Hz/kHz) con análisis dimensional, en ejes, cursores, tablas, anotaciones y selección exportada; los datos no cambian.
- Vista general del registro con los eventos coloreados por estado y la ventana visible arrastrable.
- Multicanal: color, orden y superposición (misma magnitud) de canales; paneles con altura mínima y desplazamiento; pruebas con 1, 2, 3, 8, 16 y 32 canales; registros con otra frecuencia vistos junto al activo con su propio eje de tiempo, sin remuestrear; copiar eventos entre registros solo si los tiempos son comparables. Cursores A/B por traza.
- Detección de respuestas por su forma cuando no hay canal de estímulo (botón del panel y análisis automático), con rechazos explicados y caracterización sintética.
- Análisis automático al importar (activado por defecto, desactivable), con progreso y cancelación entre pasos que conserva lo medido; el informe resume recuentos reales y da accesos a mediciones, revisión de dudosos, exportación y guardado.
- Libro XLSX con formato: resumen del proyecto, mediciones con registro/animal/especie, por canal, por condición, estadísticas, excluidos, pendientes, parámetros, diccionario, correcciones y procedencia; solo hojas con contenido; texto nunca como fórmula. Las hojas «Procedencia» (metadatos del proyecto) y «Resumen» de 0.3 pasan a «Resumen del proyecto» y «Estadísticas».
- Exportación de texto con perfiles (separador, decimal, codificación) para mediciones, señales, eventos y metadatos; escritura por tramos con progreso, cancelación y sin archivos truncados.
- Comparación de ida y vuelta con LabChart (`tools/comparar_ida_vuelta_labchart.py`) e inspección de la interfaz COM de LabChart 7 (`tools/inspeccionar_com_labchart.ps1`, no ejecutada en el desarrollo); `docs/LABCHART_INTEROPERABILIDAD.md`.

## 0.3.0b2 (N02, 24 de octubre de 2026)

Análisis automático: más medidas sin cálculo manual y criterios más estrictos contra resultados inventados.
- Curva entrada-salida automática (media por intensidad, umbral y ajuste de Boltzmann solo si es válido) y diálogo para verla.
- Periodos delimitados por los comentarios del registro (fármaco, lavado…): cada medida de evocados y ECG por periodo y en % del primero; en lotes, «periodos_por_grupo» con n = animales.
- Tendencia de mediciones para todas las señales del registro, con comentarios y media de cada periodo.
- Umbral de estímulo: se detectan también los pulsos menores del 20 % del mayor si tienen forma de pulso de estimulador.
- Clasificación de ECG más estricta: rampas, derivas aleatorias, senoides y respiraciones ya no pasan por ECG; un ECG con deriva de la basal fuerte sí se reconoce. Prueba de robustez con señales aleatorias.
- Traslado de fiduciales vectorizado: análisis automático de 1 h a 1 kHz (3 canales) en 15 s (antes unos 25 s para 10 min).
- Curva entrada-salida por periodo y pico a pico por intensidad y periodo; umbral contra el ruido de la basal; ajuste rechazado si sus parámetros no están determinados, con error estándar si lo están.
- Informe HTML del lote con resumen por grupo, periodos por grupo y curvas.
- Pares de pulsos y trenes de estímulos detectados por los tiempos: P2/P1 y cambio del último pulso del tren; la ventana automática no llega al estímulo siguiente.
- Comparación entre grupos en lotes con el animal como unidad (Welch, Mann-Whitney, ANOVA, Kruskal-Wallis, tamaño del efecto y corrección de Holm), también del % de cada periodo.
- RMSSD por periodo; curso temporal por minuto en registros de 5 min o más (hoja «curso_temporal»).
- Extractos en los resúmenes por grupo y por animal; con tabla de diseño, los archivos que no están en ella no entran en los grupos.
- Ejemplo sintético `SINTETICO_curva_y_farmaco.txt` y su solución; validación sintética ampliada.
- Capturas de documentación sin rutas personales; los manuales instalados incluyen sus imágenes.

## 0.3.0b1 (N02, 23 a 26 de octubre de 2026), candidata a beta

Primera versión con el nombre Señalidor. El paquete interno sigue llamándose `efanalyzer` y conserva sus carpetas de configuración y caché.

Análisis automático (continuación de N02, 23 y 24 de octubre)
- «Analizar todo» (Ctrl+R): función de los canales por la forma de la señal, eventos sobre el estímulo, condiciones por amplitud medida del pulso, ventana de respuesta desde el promedio, evocados por condición, ECG con fiduciales desde el latido promedio y detección de onda P ambigua, control de calidad e informe con la lista de lo que hay que revisar.
- Análisis por lotes (Ctrl+Shift+R y `--lote`): proyecto y mediciones por archivo, `lote_resumen.xlsx` con resumen por registro, condición, grupo y animal, tabla de diseño experimental con plantilla, hoja «revisar».
- Traslado de fiduciales: en tramos sin forma (cola de T) se copia la posición del promedio en vez de rechazarla.
- Instalador convencional de Inno Setup compilado y probado (14 pasos).
- Correcciones: fallo del visor al importar tras pasar a un proyecto vacío desde uno con regiones; la ventana de trabajo de los lotes se reutiliza en lugar de destruirse.

Identidad e interfaz
- Símbolo original (rata de laboratorio cuya cola es un trazo de ECG, con jeringa) en SVG, variante simplificada para 16 a 24 px y monocromática; icono de Windows de 9 tamaños; pantalla de presentación e inicio rediseñadas.
- Siete espacios de trabajo en una barra lateral (Ctrl+1 a Ctrl+7); la disposición de paneles se recuerda por espacio como preferencia.
- Iconos de línea propios coloreados por tema; paletas clara y oscura con contraste de al menos 4,5:1 en botones principales y selección.
- Paneles nuevos Procesamiento e Informes. Exportación de la figura en SVG.
- Rehacer (Ctrl+Y). Leyenda de estados y colores de marcadores legibles en tema oscuro. Acerca de con identidad, avisos y licencias.

Evocados
- Nomenclatura morfológica por defecto («pendiente máx. de ascenso») y la del protocolo bajo elección; hoja «Diccionario» en las exportaciones con la definición de cada medida.
- Áreas positiva y negativa, duración de cada fase.
- Exclusión de eventos de los resúmenes con motivo, sin borrar la fila.

ECG
- Evaluación con un ECG real de rata (`docs/ECG_REAL_N02.md`).
- Cota de ruido por cuantización en P y T asistidos (con exportaciones redondeadas el estimador daba σ ≈ 0).
- Polaridad de P elegible; aviso cuando la posición de un fiducial forma dos grupos entre latidos.
- Fiduciales fijados sobre el latido promedio y trasladados a cada latido con ajuste por correlación local.
- Exclusión de latidos de los resúmenes; RMSSD con pares consecutivos incluidos.

Registros largos
- Importación de texto directa a disco desde 300 MB (1 h, 3 canales, 1 kHz: +39 MB de memoria frente a +252 MB).
- Derivadas, integrales y suavizados por bloques, idénticos bit a bit al cálculo completo, con caché verificada por huella.

Calidad, perfiles y proyecto
- Centro de control de calidad (saturación, muestras ausentes, saltos, tramos planos, ruido, deriva, medidas dudosas). Solo avisa.
- Perfiles de análisis versionados con procedencia y huella; tres integrados sin ajustes «óptimos».
- Aviso medido del impacto de los filtros (cambio de rango > 10 %).
- Copias de recuperación cada 5 minutos y oferta de recuperación al iniciar; escritura interrumpida sin daño al proyecto existente.
- Informe ampliado: descripción experimental, perfil, advertencias, métodos y referencias.

Distribución
- Ejecutable `Senalidor.exe` con información de versión, ejemplos sintéticos y documentación de usuario.
- Guion de Inno Setup (instalación por usuario, desinstalador, acceso opcional en el escritorio). Instalador de PowerShell con verificación de huellas y prueba del ciclo completo de instalación.
- Autoprueba del programa empaquetado (`EF_AUTOPRUEBA`).

## 0.2.0.dev0 (N01-B, 22 y 23 de octubre de 2026)

Derivada e integral con las convenciones de LabChart (contrastadas en dos registros reales), combinación de exportaciones, metadatos experimentales y resumen por grupo, etiquetas de condición, exportación con el formato de las hojas del laboratorio, proyectos grandes con acceso mapeado, tema oscuro, ejecutable e instalador de PowerShell. Detalle en `INFORME_TECNICO_N01B.md`.

## 0.1 (N01, 22 de octubre de 2026)

Primera versión: importación de TXT de LabChart, CSV y XLSX, canales derivados, evocados, ECG inicial, proyectos `.efproj`, exportaciones. Detalle en `INFORME_TECNICO_N01.md`.
