# Manual de usuario de Señalidor

Versión del programa: 1.2.1 (versión de investigación y laboratorio, sin publicar). Este manual se escribió para 0.3.0b1 y se ha ampliado por partes; las capturas de `img/` se regeneraron con 1.1.1. Si es la primera vez que usa Señalidor, empiece por la **Guía paso a paso con imágenes** (Ayuda, Ctrl+0) o por un recorrido guiado (Ayuda › Recorridos guiados). En 1.0.1, corregir un marcador solo recalcula su registro y su canal, con los parámetros de ese resultado. Lo nuevo de 1.0 está en la sección «Señalidor 1.0» y en las guías de Ayuda (Ctrl+0): guía rápida, ECG por especie, HRV, calidad de señal, presión arterial, evocados y multicanal, exportación, comparación, advertencias y actualizaciones.

Señalidor es software de investigación. No es un dispositivo médico ni una herramienta de diagnóstico clínico. La mayoría de las mediciones solo se han verificado con señales sintéticas; el estado de cada una aparece en la tabla de resultados y en `MATRIZ_VALIDACION_N02.md`.

## Novedades de 1.2.1

- Ayuda trae la **Guía completa**, con cada sección del programa paso a paso.
- Correcciones en Estadística (grupos sin variación, datos cambiados después de analizar, diseño pareado traído de
  Señalidor, Welch frente al control), en marcadores (el último manual añadido manda en su latido), en Comparación
  (un solo sujeto) y en la barra de contexto de Presión. Detalle en el registro de cambios.

## Novedades de 1.2.0

- **El marcador añadido a mano siempre entra en la medición.** En 1.1.1, en proyectos de versiones anteriores, el
  marcador aparecía pero la medición no. Tampoco cambiaba si el latido ya tenía uno asistido del mismo tipo. Ahora
  el marcador manual manda en su latido, y la barra de estado dice lo que se midió («Latido 12: QRS = 84 ms»). Si
  no se puede medir (por ejemplo, el canal no tiene picos R), un mensaje explica qué hacer.
- **Espacio Estadística** (sección 11 bis): pruebas entre grupos y gráficas con asteriscos de significancia, al
  estilo de GraphPad Prism.

## Novedades de 1.1.1

- **Tipo de marcador en el propio botón.** El tipo (R, P_inicio, P_fin, QRS_inicio, QRS_fin, T_pico, T_fin, evento,
  nota…) se elige con la flecha ▾ del botón «Marcador» de la barra de herramientas, que muestra el tipo elegido
  («Marcador: QRS_fin»). También en Editar › Añadir marcador. En 1.1.0 la lista estaba al final de la barra y, con
  el rediseño, quedaba escondida en muchas pantallas: no se podían añadir QRS_inicio, QRS_fin ni los demás.
- **Añadir o eliminar un marcador ECG recalcula su latido**, igual que moverlo. Antes el resultado quedaba
  «pendiente de recalcular» hasta pulsar «Calcular RR, FC e intervalos».
- **Recorridos guiados:** recuadros sobre la ventana que señalan cada paso (general, ECG y exportación). Ayuda ›
  Recorridos guiados, el espacio Ayuda o el botón «Recorrido guiado» de la pantalla de inicio. La primera vez que se
  abre esta versión se muestra el general; Esc lo cierra.
- **Guía paso a paso con imágenes** en Ayuda (primera de la lista).
- La barra de herramientas ya no se alarga al corregir: el botón dice «Deshacer» y lo que se deshace está en su
  descripción emergente y en el menú Editar. Región, Basal y Marcador van antes de las herramientas de zoom; si la
  barra no cabe, lo que pasa al botón **»** del extremo derecho son las de zoom, que tienen atajo de teclado.

## Señalidor 1.0: lo esencial

- **Diez espacios de trabajo** en la barra izquierda (Ctrl+1 a Ctrl+0): Datos, Señal, ECG, Presión, Evocados,
  Multicanal, Resultados, Comparación, Exportación y Ayuda. Si con la escala de Windows no caben con su nombre, la
  barra muestra solo los iconos: el nombre aparece al pasar el ratón y todos están también en el menú «Espacios». La barra de contexto muestra siempre registro, canal,
  especie, estado y calidad.
- **Exportar resultados (Ctrl+E):** registro actual, registros seleccionados o todos (siempre por el identificador
  interno del registro), canales, módulos, periodo y formato, con resumen y vista previa antes de escribir. Guía:
  «Exportación».
- **Tabla legible:** grupos de columnas, vistas (Estándar, Esencial, Intervalos… y Personalizada), columnas fijas,
  unidades en el encabezado, decimales por tipo de medida y una columna «Estado» con seis códigos: AUT, REV, COR, N/E,
  REQ y N/D. Guía: «Interpretación de advertencias y estados».
- **Calidad del ECG** por ventana y por registro (Buena, Aceptable, Deficiente, No evaluable), confianza por latido y
  control de resultados activado por defecto: los latidos sin evidencia no entregan valores y los dudosos quedan
  REQUIERE REVISIÓN. Guía: «Calidad de señal».
- **Presión arterial** pulso a pulso (PAS, PAD, PAM, PP, FC de pulso, dP/dt, área) con unidad comprobada; sin unidad
  conocida dice «UNIDAD NO DETERMINADA». Guía: «Presión arterial».
- **Comparación manual frente a Señalidor** por registro y por sujeto, con Bland y Altman. Guía: «Comparación».
- Errores inesperados: un mensaje comprensible; el detalle técnico va a `errores.log`.

## 0. Piloto de laboratorio (P01–P02-R1): lo esencial

- **Uso exclusivo de investigación: verifique las mediciones.** Nada de lo que muestra el programa está validado
  frente a lecturas manuales ciegas del laboratorio.
- **Confirme la especie** (humano, rata o ratón) antes de analizar: cambia los parámetros, los umbrales NNx
  (humano NN50/NN20, rata NN5/NN10, ratón NN5/NN6) y qué intervalos se pueden delimitar. Si cambia la especie
  después, los resultados anteriores quedan «INVALIDADO» hasta recalcular.
- **Revise los marcadores** en la gráfica: los intervalos asistidos (P, QRS, T) están «pendientes de revisión». Si
  aparece «REQUIERE REVISIÓN: los latidos detectados no son coherentes», el canal puede no tener ECG.
- **RR frente a NN:** «RMSSD de todos los RR» y «DE de todos los RR» incluyen RR atípicos; SDNN y «RMSSD de NN» (hoja
  `ecg_hrv`) solo intervalos NN elegibles. Un pNNx sin pares elegibles es «no evaluable», no 0.
- **Varios registros (P02):** «Resultados ECG», su resumen y la barra superior muestran el registro y el canal
  **activos**. Si no tienen cálculo, la tabla queda vacía y dice «sin calcular en este registro y canal». Cambiar de
  registro no recalcula nada. En 0.9.0a3 la tabla podía seguir mostrando el último registro calculado.
- **Compartir informes (P02-R1):** ningún informe ni exportación escribe ya la carpeta de los archivos (que
  incluye el nombre de su cuenta de Windows): solo el nombre del archivo, su SHA-256 y el identificador del registro.
  Los nombres de registro, de archivo y de canal sí se ven; para enviar a otra persona, use el informe
  **seudonimizado** (no es anónimo) y revise esos nombres.
- **Ocultar ≠ excluir ≠ quitar:** cambiar de registro solo cambia la vista; «Incluir en informes y exportaciones»
  excluye sin borrar; «Quitar registro del proyecto…» lo saca del proyecto (el archivo original no se toca).
- **Guarde el proyecto** (`.efproj`) antes de cerrar; las exportaciones no sustituyen al proyecto.
- **Actualizaciones:** desactivadas en esta versión; el programa no se conecta a internet.
- Límites conocidos: «Ayuda → Acerca de y limitaciones» y `LIMITACIONES.md` (secciones P01, P02 y P02-R1).

## 1. Instalación

Requisitos: Windows 11 de 64 bits (es el único sistema en que se ha probado), unos 250 MB de disco para el programa más el espacio de los proyectos y de la caché. No hace falta Python ni LabChart. Las pruebas se hicieron en un portátil con 7,7 GB de memoria; no se ha medido un mínimo. Detalle en `REQUISITOS_DEL_SISTEMA.md`.

Hay dos formas de instalar, ambas para el usuario actual y sin permisos de administrador:

- Instalador `Senalidor-<versión>-instalador-x64.exe` (Inno Setup, recomendado). Muestra el aviso de uso, pregunta la carpeta, ofrece un acceso directo en el escritorio (desmarcado por defecto) y registra un desinstalador en «Aplicaciones instaladas» de Windows. Si ya hay una versión instalada, la actualiza en la misma carpeta.
- Instalador de PowerShell incluido en la carpeta de entrega:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1            # menú Inicio
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Escritorio # además, acceso en el escritorio
```

El script comprueba la huella SHA-256 de cada archivo antes y después de copiar e instala en `%LOCALAPPDATA%\Programs\Senalidor`. Si una huella no coincide, no instala nada. Para comprobar una instalación existente: `verificar_instalacion.ps1` dentro de la carpeta del programa.

El ejecutable no está firmado digitalmente. La primera vez Windows SmartScreen puede mostrar «Windows protegió su PC»; si el paquete viene del laboratorio y su huella coincide con `SHA256SUMS.txt`, elija «Más información» y «Ejecutar de todas formas».

Desinstalar: desde «Aplicaciones instaladas» (instalador de Inno Setup) o con `desinstalar.ps1` en la carpeta del programa. Los proyectos `.efproj`, la configuración (`%APPDATA%\efanalyzer`) y la caché (`%LOCALAPPDATA%\efanalyzer`) no se borran.

## 2. Primer inicio y pantalla principal

![Pantalla de inicio](img/01_inicio.png)

La barra lateral izquierda tiene los espacios de trabajo. Cada uno muestra los paneles que necesita una tarea; la disposición que usted ajuste se recuerda por espacio (Espacios > «Restablecer la disposición de este espacio» la devuelve a la original). Atajos: Ctrl+1 a Ctrl+7.

| Espacio | Para qué sirve |
|---|---|
| Inicio | Crear o abrir un proyecto, importar un registro, generar los datos sintéticos de demostración, proyectos recientes |
| Exploración | Recorrer registros, cursores A/B, regiones y marcadores |
| Evocados | Detectar eventos, medir respuestas evocadas, corregirlas y promediarlas |
| ECG | Picos R, RR y FC; P, QRS y T asistidos o fijados sobre el promedio; intervalos |
| Procesamiento | Crear canales derivados (derivada, integral, filtros, basal) y ver su efecto |
| Resultados | Tablas de mediciones, bitácora y procedencia, con más espacio |
| Informes | Control de calidad y todas las exportaciones |

En los espacios con registro, el centro es el visor (una fila por canal, todas con el mismo eje de tiempo), a la izquierda está el árbol del proyecto, a la derecha el panel de análisis y abajo los resultados. Los paneles se pueden mover, separar y redimensionar.

Varias partes de la pantalla resumen el estado del trabajo:

- **Árbol del proyecto.** Cada registro lleva su estado a la derecha: «sin analizar», «N por revisar», «requiere revisión» o «sin pendientes». La frecuencia de muestreo y la duración aparecen al pasar el cursor.
- **Barra de contexto.** Sobre la gráfica, muestra en etiquetas cortas el registro, el canal, la especie, si el ECG está al día, la calidad, los latidos y lo que falta revisar. Las etiquetas en ámbar piden atención. El detalle completo aparece al pasar el cursor.
- **Panel ECG.** Los pasos del análisis están en lista. Los hechos llevan ✓ y los que tienen algo pendiente, ⚠.
- **Latido elegido.** Al elegir un latido en la tabla o con un clic en la gráfica, la ficha del panel ECG muestra su
  RR, FC, PR/PQ, QRS, QT, Tp–Te, TQ, confianza y estado de revisión, con «Marcar revisado» y «Vista detallada». En la
  gráfica, solo los marcadores de ese latido llevan rótulo (Pon, QRSon, Tpk…); en los demás, el tipo se reconoce por
  el color y aparece al pasar el cursor. Las medidas no se escriben sobre el trazo.
- **Espacio Presión.** La gráfica muestra solo el canal de presión elegido (casilla «Mostrar solo este canal en la
  gráfica», en el panel) y la tabla de pulsos tiene más altura. Si menos del 80 % de los pulsos son válidos, el panel
  lo avisa: es el mínimo adoptado para incluir un registro en un análisis.
- **Resultados ECG.** Las medias (RR, FC, QRS, PR/PQ, QT, Tp–Te, TQ, SDNN y RMSSD) aparecen en tarjetas con su n cuando el panel tiene altura suficiente. Si el panel es bajo, se ocultan para dejar sitio a la tabla y a los avisos. Sus valores siguen en la ayuda emergente del resumen.

El aspecto es sobrio a propósito: un solo color de acento (el petróleo del logotipo) para lo activo y lo principal,
ámbar para lo que pide atención y gris para lo secundario. La leyenda de estados de las tablas (AUT, REV, COR, REQ,
N/E, N/D) explica cada código al pasar el cursor.

Vista > «Tema oscuro» cambia la interfaz y las gráficas; la preferencia se guarda.

![ECG en tema oscuro](img/17_ecg_tema_oscuro.png)

## 2 bis. Análisis automático

La forma más rápida de trabajar: importe el registro. Con Análisis > «Analizar automáticamente al importar» activado (lo está por defecto), el análisis empieza solo al aceptar la importación y el informe se abre sin bloquear la ventana. También puede lanzarlo cuando quiera con «Analizar todo» en la barra (Ctrl+R) o Análisis > «Análisis automático del registro». El programa hace en un paso lo que en las secciones siguientes se describe a mano, con los mismos métodos y los mismos estados de cada medida. Su trabajo pasa a ser revisar.

Mientras analiza, una ventana muestra el último paso terminado. «Cancelar» lo detiene al acabar ese paso: lo ya medido se conserva y el informe dice dónde se detuvo.

![Tras el análisis automático](img/18_tras_analisis_automatico.png)

Qué hace, en orden:

1. Función de cada canal. Si el nombre del canal ya la dice (ECG, EKG, estímulo, stim), se respeta. Si no (por ejemplo «Canal 1»), la propone por la forma de la señal: estímulo = pulsos breves, monofásicos y de techo plano sobre una basal estable; ECG = complejos periódicos de forma repetida; el resto, respuesta electrofisiológica. Si unos «complejos periódicos» caen casi todos en los 50 ms posteriores a un estímulo, son respuestas evocadas repetidas y no un ECG.
2. Eventos: sobre el canal de estímulo, con umbral = basal + 20 % de la altura del mayor pulso. Si además hay pulsos más pequeños que también tienen forma de pulso de estimulador (breves, de techo plano y monofásicos), el umbral baja a la mitad del menor, para que entren todas las intensidades de una curva entrada-salida. Sin canal de estímulo, usa los comentarios del registro como eventos. Sin estímulo ni comentarios ni eventos manuales, detecta las respuestas por su forma en el primer canal de electrofisiología (ver 6 bis): el informe lo avisa y cada evento detectado así entra en la lista «Para revisar».
3. Condiciones: mide la amplitud de cada pulso y agrupa los eventos con amplitudes iguales a menos de un 5 %. Cada evento automático sin etiqueta recibe «estímulo 20 V», «estímulo 30 V», etc. Son valores medidos; el significado experimental lo decide usted.
4. Evocados: para cada señal calcula la ventana de respuesta a partir del promedio de todas las respuestas: el tramo, después del pulso más 0,5 ms (mínimo 1 ms), en que el promedio supera la basal en más de 5 veces su error estándar, con 1 ms de margen. Si el promedio no muestra respuesta, usa la ventana del panel y lo avisa. Después mide con la configuración del panel o del perfil y resume por condición.
   Si la señal tiene interferencia de red clara (un pico a 50 o 60 Hz muy por encima de sus vecinos), mide además una copia con notch en esa frecuencia y sus armónicos, que aparece como canal derivado «… · notch 60 Hz (automático)». La medida del original sigue siendo la principal: compare las dos antes de elegir.
4 bis. Curva entrada-salida: si hay dos o más intensidades de estímulo, da la media ± DE del pico a pico por intensidad, el umbral (menor intensidad cuya respuesta supera el pico a pico que da el ruido solo, medido antes de cada estímulo) y, con cuatro o más intensidades, un ajuste de Boltzmann (I50, pendiente k y mesetas). El ajuste solo se da si describe bien la curva (R² ≥ 0,9) y si I50 cae dentro de las intensidades probadas; si no, se dice por qué. Análisis > «Curva entrada-salida…» la dibuja. Si además hay periodos (ver 4 ter), da una curva por periodo, que es la que muestra si un tratamiento desplaza I50 o baja la meseta; la curva global mezcla los periodos y el informe lo avisa.

![Curva entrada-salida por periodo](img/21_curva_entrada_salida.png)
4 ter. Periodos: si el registro tiene comentarios (por ejemplo «fármaco», «lavado») y un canal de estímulo, los comentarios no se usan como eventos sino como límites de periodos. Cada medida se resume por periodo (media, DE, n) y en porcentaje del primero. En el ECG se hace lo mismo con FC, RR, QRS, PR, QT y QTc, y se añade la RMSSD de cada periodo (variabilidad entre latidos consecutivos; la DE del RR del periodo es la SDNN). Con varias intensidades, el pico a pico se da también por intensidad y periodo: es ahí donde se lee el efecto, porque en las intensidades sin respuesta el pico a pico es ruido y diluye el porcentaje global. El archivo de ejemplo `SINTETICO_curva_y_farmaco.txt` tiene seis intensidades y un comentario «fármaco» que reduce la respuesta a la mitad.

![Tendencia con periodos](img/22_tendencia_periodos.png)
4 bis b. Pares de pulsos y trenes: si los estímulos llegan en grupos (pares a 20 a 100 ms, trenes de varios pulsos a 3 Hz…) separados por pausas largas, el programa los reconoce por los tiempos y da la respuesta de cada pulso del tren dividida por la del primero: P2/P1 en pares (> 1 facilitación, < 1 depresión) y el cambio del último pulso en trenes (negativo = decremento). La ventana de respuesta automática nunca llega al estímulo siguiente.
4 ter b. Curso temporal: en registros de 5 minutos o más, cada medida de evocados y de ECG (con la RMSSD) se resume por minuto en la hoja «curso_temporal» de las mediciones, lista para graficar la evolución.
4 quater. Extractos: un registro de 0,5 s o menos sin estímulo (la exportación de una sola respuesta desde LabChart) se mide completo: máximo y mínimo con su tiempo, pico a pico, áreas y valor final. Los comentarios de un extracto no se tratan como estímulos.
5. ECG: detecta R y coloca P, QRS y T aplicando los criterios asistidos una sola vez sobre el latido promedio, y los traslada a cada latido. Si antes del QRS hay una deflexión positiva y otra negativa de tamaño parecido, marca la onda P como ambigua y da el intervalo PR con las dos interpretaciones: la elección es suya (panel ECG > «Polaridad de P»).
6. Control de calidad.

Lo que no hace: no descarta correcciones ni marcadores manuales, no elige interpretaciones fisiológicas, no excluye eventos y no convierte en definitivo nada asistido: P, QRS y T siguen pendientes de revisión. Todo queda en la bitácora y se deshace con un solo Ctrl+Z (salvo el cambio de función de los canales, que se corrige con clic derecho sobre el canal > «Editar nombre, unidad y función…»).

Al terminar aparece el informe con los pasos, los resultados por señal y condición, los avisos y la **bandeja de revisión** (eventos con medidas pendientes o con señal/ruido < 5, RR atípicos, latidos poco parecidos al promedio, onda P ambigua, discrepancias entre la medida del latido y la plantilla, avisos de calidad). Doble clic en una fila lleva el visor a ese momento.

Bandeja de revisión (0.8.0a1): se guardan **todas** las incidencias (antes, como mucho 300 discrepancias por canal). La tabla pinta 300 filas y carga más al desplazarse o con «Cargar más» / «Cargar todas»; el pie dice cuántas se muestran de cuántas. Se puede filtrar por texto, canal y categoría, y ordenar por prioridad (por defecto), tiempo, canal o categoría. La prioridad es: especie sin confirmar → discrepancias latido–plantilla (mayor magnitud primero) → posición de R y asociación R–T → onda P ambigua, RR atípico y morfología del latido → eventos → calidad de señal. Filtrar no borra nada: quitar el filtro devuelve todas. Análisis > «Ver el último informe automático» lo vuelve a abrir.

![Informe del análisis automático](img/19_informe_automatico.png)

### Análisis por lotes

Inicio > «Análisis automático por lotes…» (Ctrl+Shift+R) analiza una carpeta o varios archivos sin tocar el proyecto abierto.

![Análisis por lotes](img/20_lotes.png)

- Elija los archivos o la carpeta, la carpeta de salida y, si quiere, un perfil de análisis.
- Tabla de diseño (opcional, recomendada): «Crear plantilla…» genera un CSV con una fila por archivo y columnas para animal, grupo, tratamiento, condición, etc. Rellénela (por ejemplo en Excel) y elíjala. El programa no deduce nada de los nombres de archivo: solo usa lo que usted escribe en la tabla.
- Por cada archivo se guarda un proyecto `.efproj` y un libro de mediciones. Al final, `lote_resumen.xlsx` reúne: archivos (con errores, si los hubo), resumen por registro, señal y condición, resumen por grupo y por animal (n = número de animales; eventos y latidos se promedian primero por registro y luego por animal), curvas entrada-salida y su ajuste, periodos de cada registro, «periodos_por_grupo» (porcentaje del primer periodo por grupo, n = animales), avisos y la hoja «revisar». `lote_informe.html` resume el lote. Un archivo dañado no detiene el lote.
- Ponga en la carpeta solo registros: el programa intenta importar cada TXT, CSV o XLSX que encuentra, y una hoja de cálculo de resultados también se importaría como registro. Con tabla de diseño, los archivos que no están en ella se analizan y exportan, pero no entran en los resúmenes por grupo (el aviso lo dice); así una hoja de resultados en la carpeta no altera los grupos.
- Los extractos (exportaciones de una sola respuesta) también se resumen por grupo y por animal: máximo, mínimo, pico a pico, área neta, tiempo del máximo y valor final, por canal y unidad (la amplitud, la derivada y la integral exportadas en archivos distintos no se mezclan).
- Comparación entre grupos (hoja «comparacion_grupos» y sección del informe del lote): con el animal como unidad, t de Welch y U de Mann-Whitney con g de Hedges para dos grupos, o ANOVA de una vía y Kruskal-Wallis con η² para más; también para el porcentaje de cada periodo (por ejemplo, fármaco frente a vehículo). Si todos los animales reciben el tratamiento (cada uno su propio control), la misma hoja compara dentro de cada grupo el porcentaje de cada periodo con el 100 % de la basal. Hace falta un mínimo de 3 animales por grupo. Es exploratoria: el programa compara todas las medidas, así que use la columna «p_holm» (corregida por todas las comparaciones del lote) y no sustituye a un análisis planificado.
- En «periodos_por_grupo» los periodos se emparejan por orden (1.º, 2.º…), no por el texto del comentario, porque el texto puede variar entre archivos; la columna «periodo» muestra los textos encontrados y cuántas veces. Si los registros no tienen el mismo protocolo, esta tabla no tiene sentido.

- Especie (0.8.0a1): la especie de cada ECG se confirma con la tabla de diseño (columna «especie»), los metadatos o un perfil de esa especie; nunca se deduce de la forma del QRS. **Por defecto el lote exige especie confirmada**: un archivo con algún ECG sin especie confirmada **no se guarda ni se exporta** y aparece como «bloqueado» con el motivo; el lote sigue con los demás. Los archivos sin ECG no se ven afectados. Para analizarlos igualmente, marque «Modo exploratorio» (o `--especie advertir`): se analizan con el preajuste propuesto por la forma de la señal, quedan marcados «⚠ NO CONFIRMADA» y el modo queda escrito en cada archivo, en la hoja «archivos» y en el informe. (Hasta 0.7.0rc1 el modo exploratorio era el predeterminado.)

Por línea de comandos (útil para programar análisis):

```
Senalidor.exe --lote CARPETA --salida CARPETA_SALIDA [--perfil "ECG de rata, una derivación"] [--diseno tabla.csv] [--especie advertir|exigir]
```

`--especie exigir` es el valor por defecto desde 0.8.0a1; `--especie advertir` activa el modo exploratorio.

## 2 ter. Revisar cada medición sobre la onda

Cada fila de las tablas de evocados y de ECG está vinculada a la gráfica.

![Anotaciones de medición del evento seleccionado](img/23_anotaciones_medicion.png)

- Tabla → gráfica: al elegir una fila (clic o flechas del teclado), la gráfica va a ese evento y dibuja cómo se obtuvo cada valor: basal y su ventana (banda gris y línea discontinua), picos (triángulos), amplitud pico a pico (barra vertical con flechas entre los dos picos, con guías punteadas), amplitud de cada fase desde la basal (flechas roja y azul), duración (líneas en el inicio y el fin y una llave debajo, con el criterio en la ayuda emergente), latencias desde el evento, área sombreada (rojo la parte positiva, azul la negativa) y pendientes máxima y mínima (tangentes). En el ECG: bandas de P, QRS y T, barras de PR/PQ, QRS, QT y Tp–Te, y el RR.
- Las etiquetas usan los mismos valores y unidades que la tabla; si una medida está pendiente o corregida, la etiqueta lo dice.
- Gráfica → tabla: con la herramienta de marcadores desactivada, un clic sobre un evento o un latido selecciona su fila (la vista no se mueve).
- Vista > «Anotaciones de medición»: mostrar u ocultar todo (tecla A) o cada capa por separado; «Visualización limpia» deja solo los picos. Solo se anota el evento elegido: el registro completo no se llena de etiquetas.
- Vista > «Evento siguiente» y «Evento anterior» (Alt+→ y Alt+←) recorren las filas en el orden y con el filtro de la tabla.

Vista detallada (Ctrl+D, o clic derecho en una fila): ventana redimensionable con el evento ampliado en milisegundos desde el evento, todas las anotaciones, la señal original en gris si la medida es de un canal filtrado, y la lista de medidas con valor, unidad, estado y criterio.

![Vista detallada de un evento](img/24_vista_detallada.png)

- Arrastre las líneas de pico positivo, pico negativo, inicio o fin para corregirlas: el programa crea o mueve el marcador corregido y vuelve a medir el evento; las medidas que dependen de ese punto se recalculan y el registro original no cambia. Ctrl+Z lo deshace. En un latido de ECG se arrastran R y sus fiduciales (inicio de P, inicio y fin del QRS, pico y fin de T): los intervalos se recalculan.
- «Marcar revisado» (Ctrl+Intro), «No identificable», «Quitar marca», «Rechazar…» (excluye con motivo, sin borrar) y «Volver a incluir». Re Pág y Av Pág pasan al evento anterior o siguiente.

Estado de revisión de cada fila (columna «Estado de revisión», también en las exportaciones):

| Estado | Significado |
|---|---|
| detectado automáticamente | medido por el programa; nadie lo ha revisado |
| pendiente | alguna medida quedó pendiente de revisión |
| corregido | alguna medida sale de un marcador corregido a mano |
| revisado | usted lo marcó como revisado |
| no identificable | usted indicó que no se puede identificar |
| rechazado | excluido de los resúmenes, con su motivo |

«Revisado» es su decisión: una detección de buena calidad no convierte una medida en validada. Las marcas se guardan por el tiempo del evento y se conservan si vuelve a medir.

Tabla de resultados: clic en una cabecera ordena; la barra de arriba busca texto en cualquier columna y filtra por estado («Con medidas pendientes», «Revisadas», «Rechazadas»…). Clic derecho en la cabecera: elegir columnas visibles (se recuerda) y volver al orden original; las columnas se pueden arrastrar. Ctrl+C copia las filas elegidas tal como se ven; clic derecho en las filas: revisar, excluir, copiar o «Exportar la selección…» (CSV o texto tabulado). Ordenar o filtrar no cambia los datos.

![Tabla filtrada y unidades de presentación](img/25_tabla_filtrada_unidades.png)

Vista general del registro (Vista > «Vista general del registro»): franja sobre las gráficas con el registro entero, un triángulo por evento coloreado por su estado (gris detectado, ámbar pendiente, azul corregido, verde revisado, rojo rechazado; en el ECG solo los latidos que no están en «detectado») y un recuadro con la parte visible. Arrastre el recuadro o haga clic fuera de él para ir a otra parte.

Unidades de presentación (Vista > «Unidades de presentación…»): amplitud en V, mV o µV; duraciones en s, ms o µs; derivadas en V/s, mV/s, mV/ms o µV/ms; integrales y áreas en V·s, mV·s, mV·ms o µV·ms; frecuencia en Hz o kHz. Cambian ejes, cursores, tablas, anotaciones, vista detallada y la exportación de una selección. Los datos y los cálculos no cambian; solo se convierten unidades que el programa reconoce (V, A, s, Hz y prefijos), nunca una derivada en amplitud ni una integral en tiempo, y los tiempos absolutos siguen en segundos.

## 3. Importar un registro

En LabChart 7: Archivo > Exportar > Texto, con la columna de tiempo y los comentarios si se quieren usar como eventos. En Señalidor: «Importar registro…» (Ctrl+I).

![Diálogo de importación](img/02_importar.png)

El diálogo muestra el separador, el separador decimal, el número de bloques, los metadatos de LabChart y una vista previa. Revise cada columna:

- Uso: Tiempo, Canal o Ignorar. Solo una columna puede ser de tiempo.
- Nombre y Unidad: vienen de `ChannelTitle=` y `UnitName=` (o de `Range=` o del texto entre paréntesis del encabezado).
- Función: Electrofisiología, ECG, Estímulo u Otro. Los paneles la usan para preseleccionar canales y el control de calidad para elegir las comprobaciones.
- Frecuencia de muestreo: sale de `Interval=` o de la columna de tiempo. Si el archivo no trae ninguna de las dos, escríbala.

Cada bloque de LabChart se importa como un registro distinto. Los avisos (muestreo no uniforme, valores vacíos, líneas no reconocidas) quedan en Resultados > «Procedencia y avisos». El archivo de origen no se modifica; el proyecto guarda su ruta, tamaño y huella SHA-256.

Archivos grandes: a partir de 300 MB de texto el programa importa directamente a disco. Lee el archivo dos veces (la primera para contar filas) y guarda cada canal en la caché local, de modo que la memoria usada no crece con la duración del registro. En una prueba con 1 h a 1 kHz y 3 canales, el pico de memoria pasó de unos 250 MB a unos 40 MB, con un tiempo de lectura 40 % mayor. La lectura muestra el progreso y puede cancelarse sin dejar archivos a medias.

Varias exportaciones de un mismo registro (un canal por archivo): Archivo > «Importar exportaciones de un mismo registro (combinar canales)…». Solo se combinan si tienen la misma frecuencia de muestreo, se exportaron con menos de 1 s de diferencia y sus tiempos caen en la misma rejilla. El nombre de los archivos no interviene.

Los archivos `.adicht` no se leen. Exporte el registro como texto desde LabChart.

Número de canales: no hay un máximo fijo. Se probó con 1, 2, 3, 8, 16 y 32 canales sintéticos (importar, mostrar, ocultar, derivar desde cualquier canal y análisis automático completo; con 32 canales y 60 s a 4 kHz, 19 s de análisis y 1860 filas medidas, docs/ESCALABILIDAD_MULTICANAL.md). El límite real lo ponen la memoria y el tamaño del archivo.

Registros con otra frecuencia de muestreo (por ejemplo, el estímulo en un archivo a 1 kHz y la respuesta en otro a 10 kHz): impórtelos como registros distintos del mismo proyecto. Clic derecho sobre el otro registro:
- «Mostrar sus canales junto al registro activo»: sus canales se dibujan debajo, cada uno con su propio eje de tiempo y sus muestras, sin remuestrear. El programa dice en qué basa la alineación: exportaciones hechas con menos de 1 s de diferencia (ExcelDateTime) se consideran del mismo registro; bloques distintos de un mismo archivo no (cada bloque tiene su propio origen de tiempo); en otro caso avisa de que no puede confirmarlo. No calcula ningún desplazamiento a partir de las señales.
- «Copiar sus eventos al registro activo (por tiempo)…»: copia los eventos detectados en el otro registro (por ejemplo, sobre su canal de estímulo) para medir las respuestas del activo. Se niega si los tiempos no son comparables y pide conformidad si no se puede confirmar.

![Registros con distinta frecuencia vistos juntos](img/27_registros_sincronizados.png)

Metadatos experimentales: clic derecho sobre el registro > «Metadatos experimentales…». Animal, especie, grupo, nervio, tejido, electrodo, estímulo, etc. El tipo de respuesta queda «no determinada» mientras usted no lo documente.

## 4. Visualización y navegación

![Exploración con cursores A/B](img/09_exploracion_cursores.png)

- Rueda del ratón: ampliar (sobre un eje, solo ese eje). Arrastrar: desplazar.
- F ajusta todo, Y autoescala vertical, + y − cambian la escala temporal, Av Pág y Re Pág pasan de página, Ctrl+G va a un tiempo.
- «Zoom rectángulo»: arrastre para ampliar un área.
- «Cursores A/B» (tecla C): Δt, 1/Δt y la diferencia de cada canal entre los dos cursores.
- «Región» y «Basal» crean regiones de análisis o de basal sobre la vista.
- «Marcador» (añadir marcador): la flecha ▾ elige el tipo y activa el botón; con el botón activo, cada clic en la gráfica añade un marcador de ese tipo en la muestra más cercana. Se desactiva pulsándolo otra vez. El mismo control está en Editar › Añadir marcador; la casilla «Añadir con clic (activo)» de ese submenú lo activa o desactiva. El tipo «nota» pide un texto: es un comentario, no un marcador de medición.
- En canales filtrados se dibuja el original en gris para comparar (Señal > «Mostrar original de referencia»).

Los marcadores automáticos o asistidos se dibujan con línea discontinua; los manuales o corregidos, con línea continua. En el ECG solo se rotulan los del latido elegido (Pon, QRSon, R, QRSoff, Tpk, Tend); en los demás latidos el tipo se ve por el color y la línea, y en la ayuda emergente al pasar el ratón.

Presentación de canales (clic derecho sobre un canal del árbol > «Presentación»): color, subir o bajar en el orden de los paneles, «Superponer en el panel de…» (solo canales de la misma magnitud; un canal en µV se dibuja convertido en un panel en mV) y «Restablecer». Casillas del árbol: mostrar u ocultar. Con muchos canales cada panel conserva una altura mínima y la vista se desplaza en vertical. Nada de esto cambia los datos ni su orden en el registro; se guarda con el proyecto.

![Dieciséis canales con desplazamiento vertical y vista general](img/26_dieciseis_canales.png)

## 5. Procesamiento: canales derivados y filtros

![Procesamiento](img/11_procesamiento.png)

Espacio Procesamiento, menú Señal o clic derecho sobre un canal: derivada, integral, corrección de basal, pasa banda, notch, suavizado, valor absoluto, inversión y escala. Cada operación crea un canal nuevo con sus parámetros guardados; aplicar otra sobre un derivado encadena las dos. El original nunca cambia.

- Derivada con la convención de LabChart: método «minimos_cuadrados», ventana 3. Con esa configuración coincidió con el canal de derivada de LabChart en dos registros reales.
- Integral como el Data Pad de LabChart: regla «rectangulo» (suma de puntos × intervalo); si en LabChart se usó «Reset Each Cycle», reinicio «cada_ciclo».
- Filtros: Butterworth o notch aplicados en ida y vuelta (sin desfase de los picos). Ensanchan las respuestas rápidas y cambian amplitudes, latencias de inicio, duraciones y áreas. Al crear un canal filtrado el programa compara su rango (máximo − mínimo) con el de la entrada y avisa si cambia más de un 10 %; el cambio aparece en la columna «Cambio de rango» y en el informe. En respuestas evocadas reales de unos 1,5 ms, un pasa bajos de 30 a 45 Hz redujo la amplitud más de un 90 %.

Registros largos: si el canal de origen está en la caché de disco (proyectos grandes o importación a disco), las derivadas, integrales, suavizados y escalas se calculan por bloques y el resultado también queda en disco; la columna «Cálculo» lo indica. Los filtros de fase cero y la basal por mediana o por tendencia necesitan todo el registro y se calculan en memoria.

## 6. Potenciales evocados

![Evocados](img/03_evocados.png)

1. Detección: elija el canal de detección (normalmente el de estímulo), el umbral (o «Auto») y el tiempo muerto, y pulse «Detectar eventos». También puede convertir comentarios de LabChart en eventos o añadirlos a mano. Sin canal de estímulo, marque «Detectar sobre la pendiente del canal» y use como umbral una pendiente en mV/s.
2. Medición: elija la señal, la ventana de respuesta, la basal (pre-evento, región o ninguna) y el criterio de duración (umbral en DE de la basal, porcentaje del pico o ventana completa). «Medir eventos» llena la tabla y crea los marcadores P+, P−, Ini y Fin de cada evento.
3. Revisión: pase el cursor sobre una celda para ver el criterio aplicado. Azul = corregida a mano; amarillo = pendiente de revisión; «—» = no disponible.

Mediciones por evento: picos positivo y negativo respecto a la basal, amplitud pico a pico, tiempos hasta cada pico, intervalo entre picos, latencia de inicio, fin y duración de la respuesta, duración de cada fase, áreas neta, absoluta, positiva y negativa, pendientes máximas de ascenso y de descenso, integrales tipo Data Pad, relación señal/ruido y DE de la basal. Las definiciones operacionales están en el Manual científico y en la hoja «Diccionario» de cada exportación.

![Evento ampliado con sus marcadores](img/04_evento_ampliado.png)

Corrección: arrastre un marcador (pasa a línea continua y su origen a «corregido»). Con «Recalcular automáticamente al corregir un marcador», las mediciones dependientes se actualizan solas; si no, pulse «Recalcular con correcciones manuales». La señal no cambia al mover marcadores. Ctrl+Z deshace y Ctrl+Y rehace.

Nomenclatura: Editar > «Nomenclatura de las mediciones». Por defecto los nombres describen la forma de la señal («Pendiente máx. de ascenso»). La opción «Del protocolo del laboratorio» muestra los nombres del protocolo («Velocidad de despolarización (protocolo)»), que atribuyen un significado fisiológico que una señal extracelular no garantiza. La elección se guarda en el proyecto; las columnas exportadas usan siempre la clave interna.

Respuestas superpuestas (0.7.0rc1): si la ventana de respuesta de un evento contiene el evento siguiente, o la basal previa contiene la respuesta del evento anterior, el programa no separa las dos respuestas. El inicio, el fin, las duraciones, las áreas y las integrales de esos eventos quedan «—» (no disponibles) con el motivo, y los picos, latencias y pendientes quedan pendientes de revisión. Para medir cada respuesta por separado, acorte la ventana de respuesta o la basal al intervalo del protocolo. Si usted fija a mano el inicio y el fin de una respuesta superpuesta, esa corrección **se conserva** (0.8.0a1; antes se borraba) con el motivo en la nota. Las áreas e integrales siguen no disponibles aunque haya límites manuales (desde 0.8.0a2): el tramo puede contener parte de la otra respuesta y no se pueden atribuir a una sola.

Superposición y promedio: alinea las respuestas, dibuja media ± DE y mide el promedio.

![Promedio de respuestas](img/06_promedio.png)

### 6 bis. Respuestas sin canal de estímulo: detección por la forma

Panel Evocados > «Detectar respuestas por su forma (sin estímulo)…», con el canal de respuesta como canal de detección. El programa resta la tendencia lenta, estima el ruido del canal y marca como respuesta cada tramo que supera k veces ese ruido (8 por defecto; se pregunta). Las fases de una misma respuesta cuentan una sola vez; entre dos respuestas debe haber al menos 20 ms. Se rechazan, con su motivo, los picos de una sola muestra, los tramos que no vuelven a su nivel previo (escalones), los que duran más de 80 ms y los que tocan el valor extremo del canal (saturación). El evento se coloca 2 ms antes del inicio detectado, de modo que la basal pre-evento queda antes de la respuesta. Los motivos de rechazo y los parámetros quedan en el proyecto y en la bitácora.

Sin estímulo no hay referencia temporal: las latencias se miden desde ese punto, no desde un estímulo, y una deflexión que no es una respuesta puede detectarse. Revise los eventos. Con señales sintéticas detecta todas las respuestas hasta un ruido del 10 % del pico y ninguna falsa (docs/VALIDACION_MORFOLOGICA_SINTETICA.md); con más ruido baje k, con más riesgo de detecciones falsas.

Condiciones (por ejemplo 20, 30 y 40 V): cree una región sobre cada bloque de estímulos y pulse «Etiquetar eventos dentro de la región seleccionada…» en la pestaña Regiones, o use clic derecho sobre un marcador > «Editar etiqueta…». Después vuelva a medir: cada fila lleva la etiqueta. Las etiquetas son metadatos; el programa no deduce su significado físico.

## 7. ECG

![ECG](img/05_ecg.png)

1. Elija la **especie** arriba del panel («Especie y parámetros base»): rata, ratón o «ECG humano — investigación (adulto)». Se cargan todos los parámetros base de esa especie (detección de R, QRS, onda T y onda P). Para cambiarlos, marque «Ajustar parámetros de la especie»; debajo del selector se indica qué parámetros difieren de la base, y «Restablecer los valores base de la especie» los devuelve. Cambiar de especie no recalcula lo que ya está medido: se aplica al pulsar «Detectar R» o «Calcular». Elija después el canal y, si hace falta, el umbral o la polaridad. Valores, referencias y limitaciones de cada especie: `docs/PERFILES_POR_ESPECIE.md`.
2. «Detectar R» marca los picos y calcula RR y FC. Revise los RR atípicos con los botones de navegación o con Ctrl+← y Ctrl+→. Arrastre un R para corregirlo, clic derecho para eliminarlo, y añada los que falten con la flecha ▾ del botón «Marcador» y el tipo «R».
3. «QRS asistido», «Onda T asistida (pico y fin)» e «Inicio de P asistido» proponen QRS_inicio, QRS_fin, T_pico, T_fin y P_inicio. Son siempre pendientes de revisión.
   - «Polaridad de P» elige si la onda P es la deflexión positiva, la negativa o la mayor en valor absoluto.
   - «Fin de T e inicio de P» elige el método: el base de la especie (trapecio en humano, tangente en rata y ratón), la tangente o el trapecio. El usado consta en la nota de cada valor.
   - Los proyectos guardados con versiones anteriores a 0.6.0 se abren con la tangente, para que al recalcular salgan los mismos resultados que entonces.
4. Para completar un latido que dice «N/D · falta QRS_fin» (u otro marcador), elija el latido en la tabla, elija el tipo con la flecha ▾ del botón «Marcador» y haga clic en el punto exacto del trazo, dentro de ese latido. Las mediciones del latido se recalculan al momento. Si ya existe un marcador de ese tipo mal puesto, arrástrelo en lugar de añadir otro. Paso a paso con imágenes: guía «Guía paso a paso con imágenes», sección 6.
4. Intervalos: PR/PQ (P_inicio → QRS_inicio), segmento PR/PQ (P_fin → QRS_inicio), QRS, QT, Tp–Te y TQ solo se calculan en los latidos que tienen los marcadores necesarios. Sin marcador, el valor es «no disponible».

   **ECG humano: revise siempre los marcadores.** Frente a las anotaciones manuales de la PhysioNet QT Database (registros reservados, no usados para elegir parámetros):
   - Señalidor detecta bien los R (98–99 %);
   - desde 0.6.0 el QT asistido apenas tiene sesgo (−9 a −1 ms; antes −31 a −35 ms);
   - pero una parte de los latidos sigue con errores grandes, por otra onda o lóbulo elegido: un 20 % con |error de QT| > 50 ms.

   Flujo recomendado:
   1. Fije los fiduciales una vez sobre el latido promedio de cada registro y derivación, y aplíquelos a todos los latidos. En la QT Database, con la plantilla bien colocada, el error mediano del traslado es de 4–8 ms.
   2. Revise los dudosos con la bandeja de revisión (Ctrl+Shift+D).
   3. Corrija en la vista detallada antes de informar PR, QRS, QT, QTc, Tp–Te o TQ.

   Un latido con algún marcador corregido figura como «corregido», y la columna «Marcadores corregidos» dice cuáles. Detalles: `docs/VALIDACION_ECG_N05.md`.

   **TQ** (fin de T de un latido → inicio del QRS del siguiente): pulse «Ver TQ sobre la onda» en el panel ECG. Se selecciona el primer latido con TQ, se muestra la flecha verde de TQ con su valor y se abre la vista detallada. Allí puede arrastrar «T_fin» y «QRS_inicio (siguiente)»; TQ se recalcula al soltar. El último latido no tiene TQ (no hay QRS siguiente). Si el latido siguiente está excluido o su RR es atípico, TQ queda pendiente de revisión. Detalles: `docs/INTERVALO_TQ.md`.

Varias derivaciones: cada derivación es un canal con función ECG y se ven sincronizadas (mismo registro). Clic derecho sobre el canal > «Derivación de ECG»: nombre (I, II, III, aVR, aVL, aVF, V1–V6 u otro) y «Usar como derivación principal». Con una principal elegida, el análisis automático detecta los R en ella y usa esos mismos R en las demás derivaciones (los latidos son los mismos); los fiduciales y los intervalos se buscan en cada derivación. A mano: panel ECG > «Usar los R de otra derivación…». Los algoritmos se probaron con una derivación cada vez; la combinación de derivaciones no está validada.
5. Corrección QT: al elegir la especie se carga su fórmula por defecto: Fridericia en humano, ninguna en rata y ratón. Bazett, Fridericia, Framingham, Hodges (desarrolladas en humanos) o Mitchell (ratón), solo si usted las elige. Cada valor lleva la fórmula, la referencia y avisos si la fórmula es de otra especie, si la FC humana está fuera de 60–100 lpm o si el RR es atípico. Ninguna es universal ni está verificada para rata. QTc es una medición corregida, no un diagnóstico.

Coherencia entre latidos: si la posición de un fiducial respecto a R forma dos grupos separados (el criterio tomó rasgos distintos según el latido), el resumen lo marca con «⚠ posiciones en dos grupos». En el ECG real de rata evaluado en N02 ocurrió con el inicio de P y el del QRS.

Fiduciales sobre el promedio: «Promedio de latidos y calidad…» muestra la plantilla media ± DE y la correlación de cada latido con ella. En humano, la plantilla va de 0,45·RR antes de R a 0,65·RR después, para que incluya el fin de T; en rata y ratón, ±0,45·RR. En el panel derecho puede fijar cada fiducial sobre el promedio (arrastre la línea o escriba los ms desde R) y pulsar «Aplicar a todos los latidos».

![Fiduciales sobre el promedio](img/10_ecg_fiduciales_promedio.png)

Cada latido se ajusta por correlación local con la plantilla (hasta ± 5 ms por defecto). Si la forma local no se parece (r < 0,80), el punto de ese latido queda sin asignar. Si la correlación no tiene un máximo claro, como en la cola lenta de la onda T, se conserva la posición de la plantilla y la nota lo dice. Los marcadores que usted colocó a mano se respetan. Todo queda como «asistido», es decir, pendiente de revisión.

### 7 bis. Lectura estricta de investigación (ECG humano, 0.8.0a2)

Tras el análisis automático de un ECG humano, el programa compara cada fiducial colocado desde el latido promedio
con la medida del propio latido. Si los dos fiduciales de un intervalo coinciden (diferencia ≤ 2·σ_CSE), ese latido
entra en la **lectura estricta** del intervalo (QRS, PR/PQ, QT, Tp–Te). La tabla «Lectura estricta (investigación)»
del informe automático, del informe breve y del completo, y la hoja «ecg_lectura_estricta» de las mediciones dan la
media, la DE, la mediana, el n estricto, el n de la lectura normal y la cobertura.

- No cambia ningún marcador ni la lectura normal: es un resumen adicional.
- En las bases públicas de desarrollo (LUDB, QT Database), la lectura estricta tuvo mucho menos error (p90 del QT
  38–48 ms frente a 66–88 ms) con menos cobertura (62–64 % de los latidos frente a 83–84 %). Es un intercambio:
  menos latidos, más fiables. No es una validación clínica.
- No se calcula en rata ni ratón (no hay referencias para comprobarlo).

En la gráfica, los marcadores llevan su nombre corto (Pon, QRSon, QRSoff, Tpk, Tend…); la procedencia completa
(«ajustado a este latido desde el latido promedio…») aparece al pasar el cursor.

## 8. Excluir eventos o latidos de los resúmenes

Clic derecho sobre una o varias filas de las tablas de evocados o de ECG > «Excluir de los resúmenes…». Se pide un motivo. La fila sigue en la tabla (atenuada y tachada) y en las exportaciones, con la columna «excluido» y su motivo; solo deja de contar en medias, DE y n. «Volver a incluir» la recupera. Ambas acciones quedan en la bitácora.

## 9. Control de calidad

Señal > «Control de calidad del registro…» (Ctrl+K), o el primer botón del espacio Exportación.

![Control de calidad](img/15_control_calidad.png)

Comprueba cada canal (posible saturación, muestras ausentes, saltos bruscos, tramos sin variación, ruido de alta frecuencia y deriva de la basal) y las mediciones (medidas pendientes o no disponibles, eventos que tocan el borde del registro y relación señal/ruido baja). En los canales de estímulo solo revisa las muestras ausentes. Cada hallazgo indica su criterio; doble clic lleva al primer tiempo listado. Son avisos para revisar: el programa no elimina ni corrige nada. El resultado se incluye en el informe.

## 10. Perfiles de análisis

Archivo > «Perfiles de análisis…» (Ctrl+Shift+P).

![Perfiles de análisis](img/14_perfiles.png)

Un perfil guarda cómo se analiza un tipo de señal: parámetros de detección, basal, criterio de duración, áreas, reglas de calidad y variables exportadas. Hay tres integrados (respuesta evocada configurable, ECG de rata de una derivación y análisis exploratorio). Contienen los valores por defecto del programa, no ajustes óptimos para ninguna preparación, y no aplican filtros. «Guardar configuración actual como perfil…» crea uno propio con nombre, autor y descripción; se puede exportar e importar como archivo `.json`. Al aplicar un perfil, el proyecto registra su nombre, versión y huella.

## 11. Resultados, estadísticas y tendencias

![Resultados](img/12_resultados.png)

- Resultados > Bitácora: cada acción con fecha y parámetros.
- Procedencia y avisos: archivos de origen, huellas y avisos de importación.
- Señal > «Tendencia de mediciones…» (Ctrl+T): una medida frente al tiempo, para cualquier señal medida del registro; un clic en un punto lleva el visor a ese momento. Si el registro tiene comentarios, se dibujan como líneas verticales y la media de cada periodo como trazo rojo discontinuo; debajo se da la media de cada periodo y su porcentaje del primero.
- Análisis > «Curva entrada-salida…»: media ± DE por intensidad de estímulo y la curva de Boltzmann si el ajuste es válido (ver sección 2 bis).

![Tendencia](img/08_tendencia.png)

- Señal > «Espectro de potencia…» (Ctrl+P): densidad espectral por Welch del intervalo visible, de una región o del registro completo.

![Espectro](img/07_espectro.png)

Resumen por grupo: al exportar mediciones se añade la hoja «resumen_por_grupo». Los eventos se promedian por registro, los registros por animal y el grupo se resume con n = número de animales. Regiones > «Comparar evocados entre dos regiones» da medias, DE y n de cada región y su diferencia, sin valores p: los eventos de un mismo animal no son independientes.

## 11 bis. Estadística entre grupos (1.2.0)

Espacio **Estadística** en la barra de la izquierda (Ctrl+Shift+T). También hay un recorrido guiado en Ayuda ›
Recorridos guiados.

![Estadística: resultados](guias/img/g13_estadistica_resultados.png)

**Datos.** En la tabla de columnas, cada columna es un grupo y cada celda un animal. Hay tres maneras de llenarla:

- Escribir los valores. Doble clic en el encabezado para renombrar el grupo.
- Pegar desde Excel con Ctrl+V. Si la primera fila son nombres, se usan como grupos.
- Pulsar **Traer de Señalidor…**. Elige una medida de los resultados (ECG, evocados o presión) y la convierte en
  una media por animal. Los grupos salen de Datos › Experimento («Grupo experimental» u otro campo) y los latidos
  excluidos no cuentan. Sin «Identificador del animal», cada registro cuenta como un animal, con aviso.

**Importar…** lee CSV o Excel con los nombres de los grupos en la primera fila. Para dos factores (por ejemplo dieta
y semanas), elija la tabla **Agrupada**: una fila por animal con el factor de filas, el de columnas y el valor.

**Diseño.** Independientes: animales distintos en cada grupo. Pareados: el mismo sujeto en cada fila (antes y
después, varias semanas); las filas incompletas se excluyen con aviso.

**Pruebas.** Con «Automática», el programa elige y explica el motivo:

- Paramétrica si Shapiro-Wilk no rechaza la normalidad en ningún grupo.
- Welch si Brown-Forsythe indica varianzas distintas.
- No paramétrica en otro caso.

Con pocos animales esas pruebas tienen poca potencia; juzgue también por la gráfica y por lo que se sabe de la
variable, y elija la prueba a mano si lo decidió de antemano.

| Datos | Paramétrica | No paramétrica | Comparaciones múltiples |
|---|---|---|---|
| 2 grupos independientes | t de Student o t de Welch | Mann-Whitney | (no aplica) |
| 2 grupos pareados | t pareada | Wilcoxon | (no aplica) |
| 3 o más independientes | ANOVA de una vía o de Welch | Kruskal-Wallis | Tukey, Šidák, Holm-Šidák, Bonferroni, Dunnett, Fisher; Games-Howell tras Welch; Dunn |
| 3 o más pareados | ANOVA de medidas repetidas | Friedman | Las del ANOVA; Dunn |
| Dos factores | ANOVA de dos vías (tipo III) | | Šidák, Tukey, Bonferroni, Holm-Šidák o Fisher dentro de cada fila |

«Comparar: cada grupo frente al control» limita las comparaciones a las del control elegido (Dunnett tras el ANOVA).

**Informe.** Prueba, estadístico, grados de libertad, p, resumen con símbolos, diferencia e IC 95 % (dos grupos), R²
y tamaño del efecto, comparaciones múltiples con p ajustado, descriptivos (n, media, DE, EEM, IC 95 %, mediana,
cuartiles, mínimo y máximo), supuestos y un texto para métodos y pie de figura. «Exportar a Excel…» guarda datos,
prueba, comparaciones, descriptivos, supuestos y métodos en hojas separadas.

![Estadística: gráfica](guias/img/g14_estadistica_grafica.png)

**Gráfica.** Barras con puntos, puntos con media, cajas (mediana y cuartiles) o barras solas; error como EEM, DE o IC
95 %; qué comparaciones marcar (solo las significativas, todas con «ns», o ninguna); símbolos de Prism (* p < 0.05,
** p < 0.01, *** p < 0.001, **** p < 0.0001) o de APA (hasta ***), otro carácter (por ejemplo †) o el valor p
escrito; colores, tamaño y letra. «Exportar figura…» guarda PNG o TIFF a 300 o 600 ppp, SVG o PDF; «Copiar figura»
la deja lista para pegar en Word o PowerPoint. Lo que se ve en pantalla es lo que se exporta.

Todo (datos, opciones y estilo) se guarda en el proyecto. Al volver a abrirlo, el análisis se recalcula a partir de
los datos.

## 12. Exportar e informes

![Informes](img/13_informes.png)

- **Exportar resultados (Ctrl+E, 1.0)**: el diálogo guiado de la guía «Exportación» (registros, contenido, periodo y formato). El centro por tabla que se describe a continuación sigue disponible en Archivo > «Centro de exportación por tabla (columnas y filas)…» y en el botón «Exportar…» de cada tabla de resultados.
- **Informe integrado del estudio (1.0.1)**: Archivo > «Informe integrado del estudio…» o el espacio Exportación. Elija registros, canales y contenido, revise el resumen y la vista previa, y exporte a PDF o HTML. Incluye la señal completa, paneles de detalle, latido y pulso representativos, resultados y trazabilidad. Puede limitar las figuras a un periodo y crear una carpeta de anexos con cada figura en SVG y PNG y una tabla en Excel y CSV. La morfología mediana es una curva calculada, no un latido observado.
- **Centro de exportación por tabla**: botones de los paneles ECG y Evocados, informe automático y espacio Exportación. Elija la tabla, las columnas, las filas (todas, solo las incluidas o solo las seleccionadas en la tabla) y el formato (Excel XLSX, CSV o texto tabulado). Revise la vista previa y pulse «Exportar…». Al terminar se muestra la ruta del archivo, con botones para abrir el archivo o la carpeta. «Guardar esta configuración» recuerda la elección para la próxima vez. Detalles: `docs/EXPORTACIONES_N04.md`.
- Mediciones (XLSX): «Resumen del proyecto» (metadatos, filas por hoja, recuento de estados de revisión y la unidad experimental), una hoja por tabla (evocados, ecg, regiones…; una fila por evento o latido con registro, animal, especie, señal, tiempo, condición, estado de revisión y, para cada medida, valor, estado y nota), «Por canal» y «Por condición» (n, media, DE, mediana, mínimo y máximo de los eventos incluidos de cada registro; describen eventos de un mismo animal, no animales), «Estadísticas», «Excluidos» (con motivo), «Pendientes» (cada medida pendiente con su motivo), «Parámetros», «Diccionario», «Correcciones» (bitácora de marcadores movidos, exclusiones y estados) y «Procedencia» (archivo, huella, fs, canales, metadatos y avisos por registro). Solo se crean las hojas con contenido. Encabezados con filtro, paneles inmovilizados, formatos numéricos que no redondean el valor guardado y celdas coloreadas por estado. Un texto que empiece por «=» se guarda como texto, nunca como fórmula. Si una tabla supera el límite de filas de Excel, el programa lo avisa: exporte a CSV.
- Texto con perfiles (Archivo > «Exportar texto con perfiles…»): mediciones, señales visibles (registro completo o intervalo visible), eventos y marcadores, y metadatos con parámetros, en archivos separados. Formatos: CSV internacional (coma, punto decimal), CSV para Excel en español (punto y coma, coma decimal), tabulado con punto o con coma decimal y tabulado Windows-1252 para programas antiguos. Se escribe primero un «.part» que solo toma el nombre final al terminar y comprobar el número de filas: si cancela o falla, no queda un archivo a medias.

![Exportar texto con perfiles](img/28_exportar_texto.png)

- Texto tipo LabChart (Archivo > «Exportar canales como texto tipo LabChart…»): elija los canales (originales o derivados, visibles o no), el intervalo (registro completo, vista o región seleccionada) y si las notas y los eventos van como comentarios «#*». Todos los canales salen con la frecuencia del registro.
- Ida y vuelta con LabChart 7: exporte con «Exportar canales como texto tipo LabChart…», ábralo en LabChart 7 (File > Open, tipo texto), guárdelo de nuevo como texto y compare los dos con `tools\comparar_ida_vuelta_labchart.py exportado.txt reexportado.txt informe.md` (muestras, frecuencia, tiempo inicial, unidades, valores frente a la resolución de la exportación, polaridad y comentarios). Esta prueba aún no se ha hecho en LabChart: hasta entonces, la compatibilidad del archivo con LabChart no está comprobada. Exportar texto no es escribir un archivo .adicht.
- Hoja con el formato del laboratorio (XLSX): una fila por registro y condición, con tres réplicas y su promedio en las unidades de las hojas del laboratorio; usted elige qué medida va en cada columna.
- Seudonimización (0.7.0rc1, antes llamada «anonimización»): sustituye registro, sujeto y proyecto por códigos y quita rutas y notas libres. **No es una anonimización**: quien tenga los originales o la correspondencia de códigos puede reidentificar los datos, y especie, sexo, edad, grupo, condición, nombres de canal y etiquetas se conservan.
- Paquete para publicación (0.8.0a2): Archivo > «Exportar paquete para publicación…» o centro de exportación. Pide una carpeta **vacía** y escribe: `figuras/` (figura de la vista actual en SVG y PDF vectoriales, sin mapas de bits, y PNG a 300 y 600 ppp para 17 cm de ancho), `tablas/` (mediciones en XLSX con diccionario y trazabilidad, y un CSV por tabla), `metodos_borrador.md` (borrador de métodos con los parámetros realmente usados: revíselo antes de publicarlo), `procedencia.json` (versión, commit, configuración y huellas) y `SHA256SUMS.txt`. Seudonimizado por defecto.
- Informe breve (HTML o PDF, 0.8.0a1): una o dos páginas, seudonimizado por defecto. Por registro: especie, grupo, condición y duración; por señal ECG y de evocados: media, DE, mediana, número real de valores medidos, latidos o eventos incluidos, disponibilidad y cuántos siguen pendientes o fueron corregidos; figura de la vista actual y las advertencias principales. Las cifras siguen la misma regla que el resumen del programa (sin los excluidos y sin contar los no disponibles como cero). Archivo > «Exportar informe breve…», centro de exportación o espacio Exportación.
- Informe científico completo (HTML o PDF): si los marcadores del ECG cambiaron después del último cálculo, el informe lo dice al principio y en la sección del ECG («PENDIENTE DE RECALCULAR»). Contenido: proyecto, registros con huellas, descripción experimental, perfil aplicado, figura, tablas coloreadas por estado, advertencias (filtros, fiduciales incoherentes, control de calidad), métodos con referencias y bitácora. No es un certificado clínico.
- Figura de la vista (PNG o SVG), canales visibles (CSV), canales como texto tipo LabChart y marcadores (CSV).

## 13. Proyectos, copias de recuperación y respaldo

- Guardar (Ctrl+S) escribe un `.efproj` con los datos originales y su huella SHA-256, los canales derivados (como operaciones), marcadores, regiones, resultados, configuración de paneles y bitácora. El guardado escribe primero un temporal y lo reemplaza al final; la versión anterior queda como `.bak`. Si el disco se llena o algo falla a mitad, el proyecto anterior no cambia.
- Al abrir se comprueba la huella de cada canal; si no coincide, la apertura falla con «Integridad comprometida».
- Un proyecto dañado (truncado, con el manifiesto roto o con un canal incompleto) no se abre y el mensaje lo dice; el archivo no se modifica. Pruebe con el `.bak` o con la copia de recuperación (0.8.0a2: antes algunos daños daban un error interno sin explicación).
- El registro de errores (`%APPDATA%\efanalyzer\errores.log`) no guarda la carpeta personal ni los nombres de los archivos de datos: se sustituyen por `%USERPROFILE%` y `<archivo>.ext` (0.8.0a2).
- Copia de recuperación: cada 5 minutos, si hay cambios sin guardar, el programa guarda una copia en `%LOCALAPPDATA%\efanalyzer\recuperacion`. Si el programa se cierra de forma inesperada, al iniciarlo de nuevo ofrece abrirla. Al guardar, o al descartar los cambios a propósito, la copia se elimina. Detalle en `RECUPERACION.md`.
- Los proyectos de versiones anteriores (0.1 y 0.2) se abren sin modificarlos; al guardarlos, la versión anterior queda como `.bak`.

## 14. Errores frecuentes

| Mensaje o síntoma | Causa probable | Qué hacer |
|---|---|---|
| «Los archivos .adicht no se leen directamente» | Formato propietario | Exportar como texto desde LabChart |
| «Debe indicar una frecuencia de muestreo válida» | El archivo no tiene `Interval=` ni columna de tiempo | Escribir la frecuencia en el diálogo de importación |
| «Integridad comprometida» al abrir | El proyecto o la caché se modificó fuera del programa | Usar el `.bak` o la copia de recuperación |
| «Espacio insuficiente…» | Poco espacio para la importación a disco o un cálculo por bloques | Liberar espacio o vaciar la caché (Archivo > «Vaciar caché…») |
| Ningún R detectado o demasiados | Polaridad, banda o umbral inadecuados | Cambiar la polaridad o el umbral relativo y volver a detectar |
| Celdas amarillas en P, QRS o T | Criterio asistido, siempre pendiente de revisión | Revisar los marcadores o fijarlos sobre el promedio |
| «⚠ posiciones en dos grupos» | El criterio toma rasgos distintos según el latido | Fijar la polaridad de P o los fiduciales sobre el promedio |
| Aviso de SmartScreen | Ejecutable sin firma digital | Comprobar la huella del paquete y elegir «Ejecutar de todas formas» |
| La tabla no cambia tras deshacer | Deshacer revierte marcadores, regiones y derivados, no las tablas | Volver a medir |

Los errores no previstos se registran en `%APPDATA%\efanalyzer\errores.log`; el mensaje indica que el proyecto en disco no se modificó.

## 15. Atajos de teclado

| Atajo | Acción |
|---|---|
| Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S | Nuevo, abrir, guardar, guardar como |
| Ctrl+I | Importar registro |
| Ctrl+E | Exportar resultados (registros, contenido, periodo y formato) |
| Ctrl+Shift+E | Exportar todas las mediciones (XLSX o CSV) |
| Ctrl+Z, Ctrl+Y | Deshacer, rehacer |
| Ctrl+1 … Ctrl+9, Ctrl+0 | Espacios de trabajo: Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados, Comparación, Exportación, Ayuda |
| Ctrl+R, Ctrl+Shift+R | Análisis automático del registro, por lotes |
| Ctrl+K | Control de calidad |
| Ctrl+Shift+P | Perfiles de análisis |
| Ctrl+P, Ctrl+T | Espectro, tendencia |
| F, Y, +, −, ←, →, Av Pág, Re Pág | Ajustar, autoescala, zoom y desplazamiento |
| C | Cursores A/B |
| Ctrl+G | Ir a un tiempo |
| Ctrl+← / Ctrl+→ | Latido anterior o siguiente con RR atípico (el resto de lo pendiente: Bandeja de revisión, Ctrl+Shift+D) |
| Alt+← / Alt+→ | Evento anterior o siguiente de la tabla de resultados |
| A | Mostrar u ocultar las anotaciones de medición |
| Ctrl+D | Vista detallada del evento elegido |
| Ctrl+Intro, Re Pág, Av Pág (en la vista detallada) | Marcar revisado, evento anterior, siguiente |
| Ctrl+C (en una tabla) | Copiar las filas elegidas |
| F1 | Este manual |
| Esc, ←, → (en un recorrido guiado) | Cerrar el recorrido, paso anterior, paso siguiente |
