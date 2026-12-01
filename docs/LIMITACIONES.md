# Limitaciones conocidas (actualizado en N03)

## Niveles de verificación

Ninguna función está validada en sentido experimental. Cada una está en uno de estos niveles; el detalle por función está en `MATRIZ_VALIDACION_N03.md`.

| Nivel | Significado |
|---|---|
| 1. Implementada | existe y se ejecuta |
| 2. Verificada con datos sintéticos | recupera valores construidos en señales artificiales |
| 3. Contrastada con registros reales | se ejecutó sobre exportaciones reales, sin referencia con la que comparar |
| 4. Concordante con una referencia | coincide con LabChart dentro de la resolución de exportación |
| 5. Pendiente | sin referencia real todavía |
| 6. Discrepante | difiere de una referencia |

Las señales sintéticas demuestran que el código recupera lo que se construyó en ellas, no que los criterios sean adecuados para respuestas reales.

## Lectura de datos

- Los `.adicht` no se leen. LabChart 7 instalado aquí es de 32 bits y no trae la biblioteca de acceso a archivos de ADInstruments (llega con LabChart 8.0.7 o posterior, que no se instaló). En N02 una sonda de solo lectura no encontró las muestras del registro almacenadas en claro (correlación máxima ≈ 0,59 con la exportación TXT): el formato está comprimido o codificado. No se intentó ingeniería inversa.
- Las exportaciones con hora del día (`TimeFormat=TimeOfDay`) no están soportadas.
- En la importación a disco, el número de columnas se estima con las 1000 primeras filas de cada bloque; las columnas sobrantes de filas posteriores se descartan con un aviso. La propuesta de asignación de columnas usa las primeras 200 000 filas.
- La exportación de texto «tipo LabChart» se reimporta en Señalidor sin pérdidas, pero no se ha probado en LabChart (procedimiento de ida y vuelta en el manual, §12).

- LabChart 7.3.8 registra una interfaz COM (`ADIChart.Application`, `ADIChart.Document`); no se ha inspeccionado su contenido ni hay prototipo (`docs/LABCHART_INTEROPERABILIDAD.md`).
- La exportación de texto tipo LabChart lleva un único intervalo de muestreo: solo exporta juntos canales de un mismo registro.

## Multicanal y registros con distinta frecuencia (N03)

- Dentro de un registro todos los canales comparten frecuencia y tiempo inicial (así llegan de LabChart). Canales con otra frecuencia van en otro registro: se ven juntos por tiempo y se pueden copiar eventos entre ellos, pero cada análisis se hace sobre un solo registro.
- La alineación entre registros solo se da por segura con exportaciones hechas a ≤ 1 s (ExcelDateTime); no se estima ningún desfase a partir de las señales.
- Probado con hasta 32 canales sintéticos (60 s a 4 kHz: 727 MB de memoria máxima del proceso). Con muchos canales largos, las unidades de presentación en los ejes crean una copia escalada de lo que se dibuja.
- Derivaciones del ECG: se nombran y se elige una principal cuyos R se usan en las demás; cada derivación se mide por separado (no hay medidas combinadas entre derivaciones, como el QT máximo o la dispersión del QT). Solo probado con señales sintéticas.

## Revisión de eventos y anotaciones (N03)

- Se anota un evento cada vez (el elegido); no hay vista con las anotaciones de todos los eventos a la vez.
- En la vista detallada solo se corrigen puntos que ya existen (picos, inicio y fin de evocados; R y fiduciales de un latido); un fiducial que falta se añade como marcador en la gráfica principal.
- Cambiar parámetros del panel no invalida las tablas ya calculadas: hay que volver a medir (la tabla guarda la configuración con que se midió).

## Detección por la forma (N03)

- Solo detecta lo que supera k = 8 veces el ruido robusto (ajustable); con señales sintéticas deja de detectar fases de 1 mV con ruido del 15 %. Sin estímulo la latencia se mide desde 2 ms antes del inicio detectado.
- Un artefacto dentro de la ventana de una respuesta altera sus medidas aunque no cree un evento.
- Respuestas idénticas y estrictamente periódicas pueden clasificarse como ECG en el análisis automático.
- No hay referencia real: ninguna cifra de exactitud con respuestas reales.

## Análisis automático y exportaciones (N03)

- El análisis automático se ejecuta en el hilo de la interfaz: la ventana de progreso se actualiza entre pasos y la cancelación actúa al terminar el paso en curso, no dentro de él.
- La exportación de texto tipo LabChart y la de texto con perfiles no se han abierto en LabChart.

## Comparación con LabChart y con las hojas del laboratorio

- La derivada (mínimos cuadrados, ventana 3) y la integral (rectángulos, reinicio por ciclo) concordaron en dos registros, sobre selecciones de unos 10 ms exportadas con dos decimales. En uno de ellos el redondeo no permite distinguir rectángulo de trapecio.
- Las hojas Excel del laboratorio tienen valores tecleados sin eventos ni límites; no sirven como referencia directa. Las filas con pasa bajos de 30 a 45 Hz no son comparables con las filas sin filtro.
- Sigue sin saberse cómo se midieron las réplicas, qué era el «área bajo la curva» ni cómo se definió la duración (preguntas en `NEXT_AGENT_BRIEF_N01B.md` §7).

## Potenciales evocados

- El programa no clasifica las respuestas: el tipo (CNAP, CMAP u otro) es un metadato y queda «no determinado».
- La nomenclatura del protocolo (despolarización, repolarización) es una interpretación que la señal extracelular no garantiza; por defecto se usan nombres morfológicos.
- El pico tomado como máximo de la ventana está sesgado hacia arriba con ruido; conviene promediar.
- La basal es una constante; con deriva queda un residuo de área.
- La duración depende del criterio elegido; el del laboratorio no está documentado. La duración de fase usa el mismo umbral y no existe con «ventana completa».
- La relación señal/ruido es un indicador sin umbral validado.

## ECG

- Un solo ECG real evaluado (rata, 4 kHz, 7 s, 18 latidos). Sin marcas manuales del investigador no hay referencia para P, QRS ni T.
- En ese registro el inicio de P (modo automático) y el del QRS asistidos formaron dos grupos de posiciones según el latido; el fin del QRS cae sobre la deflexión que sigue a S (posible onda J) y el fin de T tuvo varios ms de dispersión (`ECG_REAL_N02.md`).
- Los criterios asistidos proceden del ECG humano y quedan siempre pendientes de revisión.
- El traslado de fiduciales desde el promedio no localiza nada en tramos casi lineales (cola de T): ahí copia la posición de la plantilla y lo indica.
- QTc: ninguna fórmula verificada para rata; Mitchell se propuso para ratón y ha sido cuestionada.
- Los preajustes de rata y ratón son genéricos.

## Filtros y procesamiento

- Los filtros de fase cero y la basal por mediana o tendencia no se calculan por bloques: con registros de horas usan memoria proporcional a la duración.
- El aviso de impacto de un filtro mide el rango total; no sustituye a comparar las medidas sobre el original y sobre el canal filtrado.
- El programa calcula en doble precisión y LabChart en simple; en los datos disponibles la diferencia quedó por debajo del redondeo.

## Análisis automático

- La función de los canales se propone por criterios de forma comprobados en 20 registros (11 reales); un estímulo con una basal muy ruidosa o pulsos redondeados, o un ECG muy irregular, pueden clasificarse mal. El informe muestra la propuesta y su motivo; corríjala si hace falta.
- La ventana automática depende de que el promedio muestre la respuesta; con muy pocos eventos o respuestas que cambian mucho entre eventos, puede quedar corta o larga. Los umbrales (5 EE, margen de 1 ms) son valores de partida no validados.
- Las condiciones se agrupan por amplitud medida del pulso (5 %); no se agrupan por duración ni por frecuencia del estímulo.
- Los fiduciales desde el promedio suponen que todos los latidos tienen la misma forma; un latido anómalo queda sin asignar o con baja correlación en la lista de revisión.
- La onda P ambigua no se resuelve: hace falta la decisión del investigador.
- El resumen por grupo del lote depende de la tabla de diseño; sin ella, cada registro cuenta como un animal.
- Una onda periódica con un flanco muy agudo (por ejemplo una respiración con una esquina) puede pasar por ECG con el preajuste humano; en un barrido de 332 ondas lisas ocurrió una vez. Un ECG humano con ruido alto (DE de 0,1 veces R) y deriva de la basal fuerte puede no reconocerse como ECG.
- La curva entrada-salida usa el pico a pico; en intensidades sin respuesta el pico a pico mide ruido, no cero. El ajuste de Boltzmann es descriptivo y se omite si no describe la curva.
- La curva entrada-salida de un registro con periodos reúne los eventos de todos los periodos (el informe lo avisa).
- Los periodos dependen de dónde están los comentarios: si el comentario se puso tarde o temprano respecto a la administración, el periodo incluye eventos de antes o después. No hay ventana de equilibrio: se promedia el periodo completo.
- En el resumen por grupo los periodos se emparejan por su orden; con protocolos distintos entre archivos la tabla no es válida.

## Control de calidad

Los umbrales (saturación 2 ms, salto 25 DE, tramo plano 0,5 s, ruido 5 %, deriva 25 %) son valores de partida no validados. En canales de estímulo solo se revisan las muestras ausentes.

## Interfaz

- Deshacer y rehacer cubren marcadores, regiones y canales derivados (30 pasos), no las tablas de resultados: hay que volver a medir.
- Dentro de la vista se dibujan como máximo 400 marcadores.
- Con escalado del 200 % la ventana necesita unos 1200 píxeles lógicos de ancho; por debajo, algunas herramientas pasan al menú de desbordamiento de la barra.

## Distribución

- Probado solo en este equipo (Windows 11 Home 64 bits, build 26300, Core i5-1335U, 7,7 GB). No se ha probado en otro equipo ni en Windows 10.
- El ejecutable no está firmado digitalmente.
- Los dos instaladores (Inno Setup y PowerShell) están probados solo en este equipo, para el usuario actual. El instalador tampoco está firmado.
- El nombre «Señalidor» no se ha revisado frente a marcas registradas.

## N04: TQ, especies, exportación y compatibilidad

- TQ depende del fin de T y del inicio del QRS asistidos, que no están validados con anotaciones de especialistas. En rata y ratón muchas veces no habrá TQ definido.
- Los parámetros base de humano, rata y ratón son valores por defecto del programa, no ajustes optimizados ni validados. El perfil «ECG humano — investigación» tiene concordancia con la PhysioNet QT Database: la detección de R es buena, pero la delimitación asistida (P, QRS, T) no alcanza las tolerancias CSE, con un QT unos 31 ms más corto en promedio y errores grandes en un 10 % de los latidos. Los intervalos humanos solo deben informarse tras revisar los marcadores (`docs/VALIDACION_QTDB_HUMANO.md`).
- Intervalos de referencia humanos: no se aplican para clasificar valores. Una derivación no equivale a un ECG de 12 derivaciones.
- QTc: los avisos de aplicabilidad (otra especie, FC fuera de 60–100 lpm, RR atípico) son orientativos; ninguna fórmula es universal.
- La exportación **seudonimizada** (antes llamada «anonimizada») sustituye registro, sujeto y proyecto y quita rutas y notas. No es anónima: conserva especie, sexo, edad, grupo, condición, nombres de canal y etiquetas, que pueden identificar a alguien, y quien tenga los originales puede reidentificar los datos. El informe HTML/PDF se puede seudonimizar (L01); el proyecto guardado no.
- Windows 7, 8 y 8.1: no admitidos (decisión del laboratorio: Windows 10 en adelante). Windows 10 no se ha probado en un equipo con ese sistema.
- Comparación de dos métodos de delimitación sobre la misma señal, EDF/BDF y WFDB: no implementados (`docs/EVALUACION_MEJORAS_N04.md`).

## N05: precisión ECG humana y candidata 0.6.0rc1

- **Ninguna validación clínica.** Señalidor es una herramienta de investigación y no está autorizado para diagnóstico ni para decisiones clínicas.
- **Delimitación humana asistida (trapecio desde 0.6.0).** Frente a la QT Database (43 registros reservados) el sesgo del QT es pequeño (−9 a −1 ms), pero:
  - ningún punto cumple las tolerancias CSE;
  - un 20 % de los latidos tiene |error de QT| > 50 ms;
  - el pico de T no mejoró;
  - Tp–Te cambió de signo de sesgo, y en la derivación 2 empeoró;
  - en los registros de cambio del ST (2) empeoró la mediana del error.

  Los intervalos humanos siguen exigiendo revisión manual (`docs/VALIDACION_ECG_N05.md`).
- **Detección de R humana.** Sensibilidad del 98–99 % y VPP del 97,6–99,8 % en la QT Database. En 2 registros, una derivación coloca el R en la onda S o en la T de cada latido. El RR sale normal y ningún aviso lo marca: compruebe sobre la plantilla que el R esté en el QRS.
- **Alcance de la evidencia humana.** Solo 250 Hz, bases clínicas antiguas, un único anotador y latidos elegidos por los autores de la base. No se probó con ECG de los equipos del laboratorio.
- **Rata y ratón.** Conservan la tangente y sus parámetros (resultados idénticos a 0.5.0b1) y no tienen anotaciones de referencia. No se sabe si el trapecio sería mejor o peor en esas especies.
- **Verificación sintética.** 93 de 94 criterios. Con el trapecio, en el ECG humano sintético con deriva de 0,3 mV, 2 de 36 latidos tienen el inicio de P a más de 20 ms de la solución del modelo (peor latido: 67 ms). El trapecio es más sensible que la tangente al ruido latido a latido de la línea basal; el error mediano es de 0 ms.
- **Traslado desde el promedio.** Evaluado con un usuario ideal que coloca la plantilla en la mediana del anotador. No mide el error de un usuario real.
- **Atribución.** La atribución legal definitiva sigue pendiente. El editor que muestra Windows ya no es el laboratorio.
- **Pendiente.** No se ha probado en un segundo equipo ni en Windows 10, ni la actualización desde 0.5.0b1 en un equipo con datos reales del usuario.

## Añadido en M01 (0.7.0rc1)

- Benchmark con LUDB 1.0.1 (101 sujetos de prueba, evaluación única) y QT Database: ningún fiducial cumple DE del error ≤ 2·σ_CSE. Fin de T: sesgo +17 ms, p90 del error 76 ms (asistido). Inicio de P: mediana 6 ms, p90 55 ms. Inicio de QRS: sesgo +6 ms. Detalle: `M01/M01_BENCHMARK_ECG.md`. Solo ECG humano; en rata y ratón no hay base pública anotada verificada.
- A4 (inicio de P con ruido y deriva) sigue fallando en la verificación sintética (93/94). La corrección probada empeoraba los datos reales y se rechazó (`M01/D_experimentos/EXP01_RESULTADO.md`).
- El automático clásico copia de la plantilla, sin ajustarlos al latido, la mayoría de los fiduciales de T y P (LUDB: 81 % y 87 %). La variabilidad entre latidos de PR, QT, Tp–Te y TQ está limitada por el método; cada valor copiado lo dice en su nota.
- El motivo de revisión «discrepancia entre la medida del latido y la plantilla» solo se evalúa en ECG humano y no cambia valores: indica dónde mirar primero, no qué valor es correcto.
- Las respuestas evocadas superpuestas no se separan: sus límites y áreas quedan no disponibles.
- El análisis por lotes necesita una ventana oculta de la interfaz (no es un proceso independiente de Qt).

## Añadido en P01 (0.9.0a3, piloto controlado de laboratorio)

- **Piloto de investigación, no validación.** Todo lo probado en P01 es sintético o de Windows en un solo equipo. Ninguna
  medida se ha validado frente a lecturas manuales ciegas del laboratorio (estudio pendiente de autorización, protocolo
  V03). La comparación que haga el laboratorio durante el piloto es exploratoria y no ciega.
- **El detector de R siempre encuentra picos.** Con ruido (electrodo suelto, canal equivocado) coloca «R» y calcula RR,
  FC y HRV. Desde 0.9.0a3 un control de coherencia avisa «REQUIERE REVISIÓN» si los latidos no se parecen entre sí
  (umbral 0,6 elegido con señales sintéticas, no validado con registros reales); un ECG real muy irregular o con muchos
  artefactos podría activarlo, y un artefacto periódico podría no activarlo. Mire siempre la gráfica.
- **Inicio de P (A4).** En el ECG humano sintético con ruido y deriva, 2 de 36 latidos tienen el inicio de P a más de
  20 ms (peor 67 ms). El delineador no se abstiene aunque la P no sea visible: revise PR y P en registros ruidosos.
- **Ratón.** Con morfologías de dos valles el R puede desplazarse unos ms (V02); el prototipo H2 no está integrado ni
  validado. A 200 Hz, pNN5 y pNN6 están limitados por la cuantización (el programa lo avisa).
- **Rata.** Sin ninguna referencia anotada real; parámetros base genéricos.
- **Evocados superpuestos.** No se separan: límites y área quedan no disponibles.
- **Lote.** El análisis por lotes usa una ventana oculta de la interfaz; no es un proceso independiente.
- **LabChart.** Se importa el texto exportado por LabChart (tiempo relativo, canales). No se escriben `.adicht`/`.adidat`
  ni se ha comprobado la ida y vuelta abriendo en LabChart el texto que exporta Señalidor.
- **Actualizaciones.** Desactivadas: sin servicio, sin claves y sin conexión. Las versiones nuevas se instalan a mano
  sobre la anterior (mismo identificador del canal piloto).
- **Firma.** El instalador no está firmado (Authenticode): Windows SmartScreen puede advertir. No desactive las
  protecciones de Windows; si la política del laboratorio impide instalarlo, consulte a su servicio de informática.
- **Otro equipo.** Solo probado en el equipo de desarrollo (Windows 11, 8 GB). La compatibilidad con el equipo del
  laboratorio forma parte del piloto.

## Añadido en P02 (0.9.0a4, piloto controlado de laboratorio)

- **Corregido:** con varios registros, «Resultados ECG», su resumen, la barra de contexto y las herramientas de
  revisión mostraban el último ECG calculado aunque el registro activo fuera otro. Ahora siguen al registro (por su
  identificador interno, no por el nombre) y al canal activos. Los informes y exportaciones ya iban por registro y no
  cambian. Comprobado con datos sintéticos y en el programa instalado; la prueba con usuarios del laboratorio está
  pendiente.
- **Figuras representativas del informe completo:** siguen la regla anterior (solo si el último cálculo es del
  registro activo); con varios registros puede faltar la figura del registro activo. No es una fuga ni un error de
  valores. *(Corregido en P02-R1.)*
- **Aviso «REQUIERE REVISIÓN» (latidos incoherentes):** ahora también en el resumen de «Resultados ECG» y en la barra
  superior. Ningún valor cambia; el umbral sigue sin validar con registros reales.
- Resultados de proyectos muy antiguos sin identificador de registro no se muestran en ningún registro (la barra lo
  avisa); recalcule en el registro que corresponda.
- Sin cambios científicos: A4, ratón (PR/QT/Tp–Te/TQ no delimitados en el sintético de 600 lpm), rata sin referencia
  anotada, evocados superpuestos y lote con ventana oculta siguen como en P01.

## Añadido en P02-R1 (0.9.0a5, revisión de calidad del piloto)

- **Corregido (privacidad):** el informe completo (HTML y PDF), los metadatos de las exportaciones XLSX, CSV y de
  texto, la hoja «Procedencia» y el paquete para publicación sin seudonimizar escribían la **ruta completa** del
  archivo de origen y del proyecto, que incluye el nombre de la cuenta de Windows y carpetas personales. Ahora solo
  aparece el **nombre del archivo**, con su SHA-256 y el identificador del registro. La ruta completa sigue en el
  proyecto (`.efproj`) y en «Propiedades del registro», dentro del equipo. Las rutas dentro de avisos de importación,
  de la descripción experimental o de la bitácora se sustituyen por «[carpeta local omitida]» y el nombre del archivo.
- **Qué sigue visible en una exportación sin seudonimizar:** nombres de registro, nombres de archivo, nombres de canal,
  metadatos experimentales y fechas de generación y de importación. Si alguno puede identificar a una persona o a un
  animal, comparta el informe **seudonimizado** (no es anónimo) y revise los nombres de canal: un archivo cuya
  cabecera tiene una línea de títulos con texto libre (por ejemplo, una ruta) la convierte en nombre de canal, y los
  nombres de canal se exportan tal cual.
- **Corregido (figuras):** la figura representativa del informe completo es la del registro y canal **activos** al
  exportar, aunque el último cálculo del proyecto sea de otro registro; su pie dice nombre, identificador y canal. Si
  el registro activo no tiene resultados o está excluido del informe, no hay figura y el informe lo indica. La figura
  de la vista también dice de qué registro es.
- **Corregido (pantalla):** con el panel «Resultados» bajo (por ejemplo, escala de Windows al 150 %), la tercera línea
  del resumen de «Resultados ECG» salía cortada. Ahora el resumen tiene prioridad de espacio sobre el hueco de la
  tabla; si aun así no cabe, se ven al menos dos líneas enteras (nunca media línea) y una barra de desplazamiento
  vertical.
- Con escalas muy altas (175 % en una pantalla de portátil) la ventana tiene poco espacio útil: la gráfica central
  puede quedar casi sin altura con los paneles por defecto. Cierre o reduzca los paneles laterales (se recuperan con
  «Espacios → Restablecer la disposición de este espacio») o use una escala menor. No se ha cambiado la disposición.
- En el PDF, el título «Figura» o «Evento representativo» aparece debajo de su imagen (maquetación del motor de PDF,
  igual que en versiones anteriores); el pie va justo después de la imagen a la que corresponde.
- Sin cambios científicos: ningún archivo de `analysis/` ni `dsp/` cambia; en `io/` solo cambian campos de procedencia
  y presentación del informe (valores comprobados idénticos a 0.9.0a4). A4, ratón, rata sin referencia anotada,
  evocados superpuestos, LF/HF y `.adicht` siguen como en P02.

## Añadido en 1.0.1 (E101, candidata sin publicar)

- La edición independiente y el informe integrado están probados con datos sintéticos, no con registros del laboratorio.
- El latido y el pulso representativos usan umbrales de diseño (8 válidos, correlación 0,8), sin validar con señal real.
- En señal sintética limpia, la PAS queda entre 0,57 y 0,74 mmHg por debajo de la verdad por el suavizado de medición.
- Mover un R puede bloquear la interfaz cerca de 0,5 s con unos 16 000 marcadores.

## Añadido en 1.0.0 (S100, versión de investigación y laboratorio)

- **Sin validación con registros del laboratorio.** Todo lo nuevo (calidad del ECG, control de resultados, presión
  arterial, comparación) está verificado con señales sintéticas con verdad conocida y con bases públicas de
  PhysioNet, no con registros de Isac ni del doctor. La página «Comparación» está lista para hacerlo
  (`PREGUNTAS_Y_GUIA_PARA_EL_DR.md`).
- **Calidad del ECG con ruido real.** Con ruido de movimiento de electrodo (MIT-BIH Noise Stress Test Database), el
  control reduce un 77 % los RR erróneos entregados como automáticos (98 % en el corpus sintético). Los que quedan
  están casi todos en ventanas marcadas «Deficiente» y con confianza moderada: en un registro Deficiente, revise los
  tramos señalados aunque la fila diga AUT.
- **Detector de R sin cambios.** Usa un umbral relativo de todo el registro: si la amplitud cae a un tercio en un
  tramo, pierde latidos ahí, y con ruido muy alto (−6 dB) falla también en los tramos limpios del mismo registro. En
  ratón, una red de 60 Hz sin filtrar puede tomarse por QRS. La calidad avisa en los tres casos («el detector no
  encuentra QRS que un segundo detector sí encuentra», «aplique el filtro notch»).
- **A4 sigue abierto:** el inicio de P con ruido puede quedar lejos del verdadero; el delineador no se abstiene.
- **Presión arterial.** La PAS se mide sobre la señal suavizada y sale entre 0,5 y 0,9 mmHg por debajo de la
  verdadera en los ejemplos sintéticos. Sin unidad en el canal no hay mmHg («UNIDAD NO DETERMINADA»). Con telemetría
  de 100 Hz en rata (unas 17 muestras por pulso) los tiempos de subida y dP/dt son poco precisos. No hay presión real
  anotada con la que medir exactitud.
- **Comparación:** con menos de 5 sujetos por especie los límites de acuerdo son orientativos; la comparación latido a
  latido usa la herramienta de P0-02.
- **Actualizaciones desactivadas** (sin claves ni servidor de producción) y **programa sin firma Authenticode** (no
  hay certificado): Windows puede avisar al instalar. Compruebe la huella SHA-256 del instalador.
- **Windows 10 1809 o posterior y Windows 11, de 64 bits.** No funciona en Windows 7 ni 8.1. En Windows 10 no se ha
  probado esta versión; en Windows 11 se probó el ciclo completo de instalación, actualización y desinstalación en
  el equipo de desarrollo. No se probó en un equipo limpio distinto.
- **LabChart:** la ida y vuelta del texto exportado no se ha comprobado en LabChart; `.adicht` no se lee.
- **Sin cambios numéricos frente a P02-R1** en el libro de mediciones y el informe del proyecto de regresión; con el
  control de calidad activado (por defecto), los registros con tramos sin evidencia dejan esos valores vacíos con su
  motivo y fuera de los resúmenes (se puede desactivar en el menú Análisis).
