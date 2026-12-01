# Señalidor 1.2.1 · Guía completa, sección por sección

Esta guía recorre **todo** el programa, una parte detrás de otra, con los pasos exactos y una imagen de cada pantalla.
Está pensada para alguien que abre Señalidor por primera vez. No hace falta leerla entera: el índice lleva a cada
parte. Si solo quiere analizar un ECG y corregir marcadores, la **Guía paso a paso con imágenes** es más corta.

Todas las imágenes se hicieron con registros **sintéticos** (generados por el programa; no son de ningún animal ni
paciente). Los valores manuales de la sección de comparación y los de estadística están inventados.

Señalidor es software de investigación y laboratorio. No es un dispositivo médico ni sirve para diagnosticar.

## Índice

1. Antes de empezar: tres ideas que conviene tener claras
2. Instalar y abrir
3. La ventana principal: qué es cada parte
4. Datos: proyectos, importar registros y datos del experimento
5. Señal: ver, navegar, filtrar, regiones y marcadores
6. Análisis automático y por lotes
7. ECG
8. Presión arterial
9. Potenciales evocados
10. Multicanal
11. Resultados: tablas, bitácora y procedencia
12. Comparación: sus mediciones manuales frente a Señalidor
13. Estadística: comparar grupos y hacer la gráfica
14. Exportación: Excel, informes y figuras
15. Ayuda y recorridos guiados
16. Atajos de teclado
17. Problemas frecuentes
18. Glosario

## 1. Antes de empezar: tres ideas que conviene tener claras

**Proyecto y registro.** Un *registro* es un archivo exportado del equipo de adquisición (por ejemplo LabChart), con
uno o varios canales. Un *proyecto* (archivo `.efproj`) guarda uno o varios registros junto con todo lo que usted
hace sobre ellos: marcadores, correcciones, resultados y la estadística. Se trabaja siempre dentro de un proyecto y se
guarda con Ctrl+S.

**Automático no es validado.** El programa mide solo, pero cada valor lleva un estado: **AUT** (automático, nadie lo
ha revisado), **REQ** (requiere revisión), **COR** (corregido a mano), **REV** (revisado), **N/E** (no evaluable, la
señal no basta) y **N/D** (no disponible, por ejemplo porque falta un marcador). Una celda vacía nunca es un cero.

**La unidad es el animal.** Mil latidos de una rata son una rata. Para comparar grupos, cada animal aporta un valor
(el programa lo hace así en Comparación, Figuras y Estadística).

## 2. Instalar y abrir

1. Compruebe la huella del instalador (opcional, recomendado): en PowerShell, en la carpeta del instalador,
   escriba `Get-FileHash .\Senalidor-1.2.1-instalador-x64.exe -Algorithm SHA256` y compare con
   `VERIFICAR_INTEGRIDAD.txt`.
2. Doble clic en el instalador. Se instala solo para su usuario, sin permisos de administrador. Windows puede mostrar
   «Windows protegió su PC» porque el instalador no tiene firma digital: pulse «Más información» y «Ejecutar de
   todas formas» solo si la huella coincide.
3. Marque «Crear un acceso directo en el escritorio» si lo quiere.
4. Abra **Señalidor** desde el escritorio o el menú Inicio.

Si tenía la 1.1.0, la 1.1.1 o la 1.2.0, la 1.2.1 se instala encima y conserva proyectos y configuración. Si tenía la 0.6, la
1.2.1 se instala aparte (quedan las dos) y abre sus proyectos.

La primera vez aparece una pantalla que ofrece el **recorrido guiado general**: recuadros sobre la ventana que
señalan cada parte. Esc lo cierra; se puede repetir desde Ayuda.

## 3. La ventana principal: qué es cada parte

![Ventana con un ECG analizado](img/g03_ecg_analizado.png)

De arriba abajo y de izquierda a derecha:

1. **Menús** (Archivo, Editar, Señal, Análisis, Vista, Ayuda, Espacios). Todo lo que hace el programa está en algún
   menú; los botones son atajos.
2. **Barra de herramientas**: Importar, Guardar, Deshacer, Analizar todo, Exportar, el selector **Registro** (qué
   registro está viendo), Región, Basal, **Marcador** (con su flecha ▾ para elegir el tipo) y las herramientas de
   vista (ajustar, acercar, alejar, escala vertical, zoom con rectángulo, cursores). Si la ventana es estrecha, los
   botones que no caben pasan al botón **»** del extremo derecho.
3. **Barra de espacios** (a la izquierda): Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados, Comparación,
   Estadística, Exportación y Ayuda. Cada espacio muestra los paneles de esa tarea. También con Ctrl+1 … Ctrl+0.
4. **Proyecto** (árbol): los registros del proyecto y sus canales. Clic en un registro para activarlo; clic derecho
   para sus opciones (metadatos, duplicar, quitar, incluir en informes).
5. **Barra de contexto** (sobre la gráfica): nombre del registro, canal analizado, especie, estado del análisis,
   calidad y número de latidos o pulsos. Lo que ve aquí es siempre del registro activo.
6. **Gráfica**: arriba, la vista general del registro (el recuadro azul es la parte ampliada); abajo, la señal.
7. **Análisis** (a la derecha): pestañas Evocados, ECG, Presión, Regiones, Marcadores, Procesamiento, Multicanal e
   Informes. Cada espacio abre la que le corresponde.
8. **Resultados** (abajo): tablas de evocados, ECG, regiones y presión, la bitácora y la procedencia.
9. **Barra de estado** (la última línea): mensajes del programa. Después de cada acción dice qué hizo; vale la pena
   mirarla.

Los paneles se pueden mover, cerrar o hacer flotantes. **Espacios › Restablecer la disposición de este espacio**
los devuelve a su sitio. **Vista › Tema oscuro** cambia los colores.

## 4. Datos: proyectos, importar registros y datos del experimento

Espacio **Datos** (Ctrl+1). Es la pantalla de inicio.

![Pantalla de inicio](img/g01_inicio.png)

Botones: **Nuevo proyecto**, **Abrir proyecto…**, **Importar registro…**, **Análisis automático por lotes…**,
**Datos sintéticos de demostración…** (registros de ejemplo para practicar) y **Recorrido guiado**. Debajo, los
proyectos recientes (doble clic para abrir).

### 4.1 Crear, abrir y guardar un proyecto

1. **Archivo › Nuevo proyecto** (Ctrl+N) o el botón de inicio.
2. Importe uno o varios registros (4.2).
3. **Archivo › Guardar** (Ctrl+S). La primera vez pide nombre y carpeta. **Guardar como…** (Ctrl+Shift+S) hace una
   copia con otro nombre.
4. Para seguir otro día: **Abrir proyecto…** (Ctrl+O) o la lista de recientes.

Cada 5 minutos el programa guarda una copia de recuperación. Si se cierra sin guardar (corte de luz, error), al
abrirlo de nuevo ofrece recuperarla.

Importante: **exportar no guarda el proyecto**. Si cierra sin guardar, las correcciones se pierden aunque haya
exportado.

### 4.2 Importar un registro

1. **Importar** (barra de herramientas) o **Archivo › Importar registro…** (Ctrl+I).
2. Elija el archivo: texto exportado de LabChart (TXT o CSV), CSV, tabla con coma decimal o Excel (XLSX). Señalidor no
   lee los archivos nativos `.adicht`: en LabChart use Archivo › Exportar › texto.
3. Se abre el diálogo de importación. Revise:
   - la **frecuencia de muestreo** (muestras por segundo);
   - el **nombre** y la **unidad** de cada columna;
   - la **función** de cada canal: electrofisiología, estímulo, ECG, presión, o ignorar.
4. Pulse **Importar**.

![Diálogo de importación](../img/02_importar.png)

Si exportó varias veces el mismo registro con canales distintos, **Archivo › Importar exportaciones de un mismo
registro (combinar canales)…** los junta en uno.

### 4.3 Datos del experimento (metadatos): especie, animal y grupo

Esto es lo más importante después de importar: la **especie** cambia cómo se detecta y mide el ECG, y el **animal** y
el **grupo** se usan en Comparación y Estadística.

1. Clic derecho sobre el registro en el árbol **Proyecto** › **Metadatos experimentales…** (o **Archivo › Metadatos
   experimentales del registro…**).
2. Rellene al menos **Identificador del animal**, **Especie** y **Grupo experimental**. Lo demás es opcional (cepa,
   sexo, tratamiento, edad o tiempo, condición, notas).
3. **Guardar**.

![Metadatos experimentales](img/c01_metadatos.png)

El programa no inventa estos datos: deje vacío lo que no conste. La especie se ve siempre en la barra de contexto; si
dice «no confirmada», confírmela aquí.

### 4.4 Varios registros en un proyecto

- Cambie de registro con el selector **Registro** de la barra de herramientas o con un clic en el árbol.
- Clic derecho sobre un registro: **Duplicar registro** (para analizarlo con otra configuración), **Quitar registro
  del proyecto…**, **Incluir en informes y exportaciones** (desmarcado, el registro no sale en las exportaciones).
- Clic derecho sobre un canal: **Editar nombre, unidad y función…** e **Información del canal**.

## 5. Señal: ver, navegar, filtrar, regiones y marcadores

Espacio **Señal** (Ctrl+2).

### 5.1 Moverse por la gráfica

| Para | Haga |
|---|---|
| Acercar o alejar en el tiempo | rueda del ratón sobre la gráfica, o + y − |
| Desplazarse | arrastrar con el ratón, o las flechas ← → (Re Pág / Av Pág por páginas) |
| Ver todo el registro | F (o el botón Ajustar) |
| Ajustar la escala vertical | Y |
| Ampliar una zona concreta | botón de zoom con rectángulo y arrastrar |
| Ir a un instante | Ctrl+G y escribir el tiempo en segundos |
| Medir tiempo y amplitud entre dos puntos | C (cursores A y B): arrástrelos; la diferencia aparece arriba |
| Volver a un sitio | clic en la vista general de arriba |

![Cursores A y B](../img/09_exploracion_cursores.png)

Las casillas del árbol muestran u ocultan cada canal. **Vista › Anotaciones de medición** (A) dibuja sobre la onda
qué se midió (basal, picos, áreas, intervalos).

### 5.2 Filtros y canales derivados (Procesamiento)

Menú **Señal** o pestaña **Procesamiento**: derivada, integral, corrección de línea basal, filtro pasa banda / pasa
bajos / pasa altos, notch 50/60 Hz (red eléctrica), suavizado, invertir polaridad, valor absoluto, escalar y
desplazar.

1. Elija el canal en el árbol.
2. Pulse la operación, ajuste sus parámetros y acepte.
3. Aparece un **canal derivado** nuevo debajo del original. **El original nunca se modifica.**

![Procesamiento](../img/11_procesamiento.png)

Cuidado: los filtros cambian amplitudes, duraciones y áreas, sobre todo en respuestas rápidas. Si el filtro cambia
el rango de la señal más de un 10 %, el programa avisa. Ningún filtro se aplica por defecto. **Señal › Mostrar
original de referencia en canales filtrados** dibuja el original en gris debajo.

### 5.3 Calidad, espectro y tendencia

- **Señal › Control de calidad del registro…** (Ctrl+K): revisa muestras ausentes, saturación, tramos planos, ruido y
  red eléctrica por canal.
- **Señal › Espectro de potencia…** (Ctrl+P): qué frecuencias tiene la señal (útil para ver la interferencia de 50/60
  Hz antes de usar el notch).
- **Señal › Tendencia de mediciones…** (Ctrl+T): una medida a lo largo del tiempo (por ejemplo la FC) con los
  comentarios del registro como líneas verticales y la media de cada periodo.

![Tendencia por periodos](../img/22_tendencia_periodos.png)

### 5.4 Regiones

Una región es un tramo de tiempo. Hay dos tipos: **de análisis** (para medir o limitar un análisis) y **basal** (de
referencia).

1. Coloque la gráfica en la zona que le interesa.
2. Botón **Región** o **Basal** de la barra (o en la pestaña **Regiones**: «+ Región de análisis», «+ Región basal»).
   Aparece una franja en el centro de la vista.
3. Arrastre sus bordes para ajustarla.
4. En **Medir región seleccionada**, elija la señal y, si quiere, la basal a restar; pulse **Medir** (o «Medir en
   todas las señales visibles»). El resultado sale en **Resultados › Mediciones de región**.

![Regiones](img/c02_regiones.png)

**Comparar evocados entre dos regiones** da medias, DE y n de cada región y su diferencia (sin valor p: los eventos
de un mismo animal no son independientes; para eso use Estadística con un valor por animal).

### 5.5 Marcadores

Un marcador es una marca en un instante: un pico R, el inicio o fin de una onda, un estímulo, una nota.

**Añadir:**

1. Pulse la **flecha ▾** del botón **Marcador** y elija el tipo (también en **Editar › Añadir marcador**).
2. El botón queda activo y dice el tipo («Marcador: QRS_fin»).
3. Haga clic sobre el trazo en el punto exacto. Se ajusta a la muestra más cercana.
4. Pulse el botón otra vez para terminar.

El tipo **nota** pide un texto: sirve para comentarios, no mide nada.

**Mover:** arrastre el marcador. **Confirmar o eliminar:** clic derecho sobre él. **Deshacer:** Ctrl+Z (Ctrl+Y
rehace).

La pestaña **Marcadores** lista todos los del registro, con un filtro por tipo, y los botones **Confirmar
seleccionados** y **Eliminar seleccionados** (o la tecla Supr).

![Panel de marcadores](img/c03_panel_marcadores.png)

## 6. Análisis automático y por lotes

**Analizar todo** (barra) o **Análisis › Análisis automático del registro** (Ctrl+R) hace en un paso lo que se
puede hacer a mano en cada espacio: identifica los canales, detecta R y delimita P, QRS y T, mide evocados y presión,
evalúa la calidad y deja la lista de lo que hay que revisar.

![Tras el análisis automático](../img/18_tras_analisis_automatico.png)

1. Antes, confirme la especie (4.3). Si falta, el programa la pregunta.
2. Pulse **Analizar todo**.
3. Lea el informe que aparece (también en **Análisis › Ver el último informe automático**): qué encontró y cuántos
   elementos quedan para revisar.
4. Revise lo pendiente (7.5).

**Análisis › Analizar automáticamente al importar** lo hace solo al importar cada registro.

**Por lotes:** **Análisis › Análisis automático por lotes…** (Ctrl+Shift+R) analiza muchos archivos de una carpeta
y deja un resumen por archivo. Puede añadir una tabla de diseño (archivo, animal, grupo) para que el resumen salga por
grupo.

![Análisis por lotes](../img/20_lotes.png)

## 7. ECG

Espacio **ECG** (Ctrl+3). Hay recorrido guiado: Ayuda › Recorridos guiados › «ECG: analizar y corregir marcadores».

![ECG](../img/05_ecg.png)

### 7.1 Preparar

1. En la pestaña **ECG**, apartado **2. Especie y parámetros base**, compruebe la **especie** (humano, rata, ratón).
   Cambia la banda de detección, los tiempos de búsqueda de las ondas, los umbrales NNx (humano NN50/NN20, rata
   NN5/NN10, ratón NN5/NN6) y qué intervalos se pueden medir.
2. En **3. Detección de picos R**, elija el **Canal ECG** y, si hace falta, sobre qué señal se mide (original o
   filtrada).

**Ajustar parámetros de la especie** abre los parámetros finos (ventanas de búsqueda del QRS, la T y la P). Si los
cambia, **Restablecer los valores base de la especie** los devuelve.

### 7.2 Detectar y calcular

1. **Detectar R**. Aparecen los picos R sobre el trazo.
2. **QRS asistido (inicio/fin)**, **Onda T asistida (pico y fin)** e **Inicio de P asistido** colocan esos
   marcadores en cada latido. «Asistido» significa que el programa propone y usted revisa.
3. Elija la **corrección QT** (Bazett, Fridericia, etc., o ninguna).
4. **Calcular RR, FC e intervalos**. La tabla **Resultados ECG** se llena.

**Analizar todo** hace los cuatro pasos de una vez. **Detectar R y calcular en todos los registros** lo repite en
cada registro del proyecto. **Usar los R de otra derivación…** copia los R de otro canal (útil si una derivación es
mala).

### 7.3 La tabla de latidos

Una fila por latido: tiempo del R, RR, FC, PR/PQ, QRS, QT, QTc, Tp-Te, TQ, confianza, calidad y estado.

- Clic en una fila: la gráfica va a ese latido y a la derecha aparece su **ficha** (RR, PR, QRS, QT, Tp-Te, TQ y los
  botones **Marcar revisado** y **Vista detallada**).
- Al pasar el cursor por una celda se explica qué es, cómo se calcula y por qué tiene ese estado.
- **Vista** cambia qué columnas se ven (estándar, esencial, intervalos…) y el tamaño de letra. **Buscar en la
  tabla…** y el filtro «Todas las filas / con pendientes…» limitan las filas.
- La primera línea del resumen da la **CALIDAD** del registro (BUENA, ACEPTABLE, DEFICIENTE, NO EVALUABLE) con su
  motivo, y los resúmenes de HRV (SDNN, RMSSD, pNNx).

### 7.4 Corregir y añadir marcadores

Qué marcador usa cada medida:

| Medida | Necesita |
|---|---|
| RR, FC | dos R seguidos |
| PR/PQ | P_inicio y QRS_inicio |
| QRS | QRS_inicio y QRS_fin |
| QT | QRS_inicio y T_fin |
| Tp-Te | T_pico y T_fin |
| TQ | T_fin y el QRS_inicio del latido siguiente |

- **Mal puesto:** arrástrelo a su sitio. El latido se recalcula solo.
- **Falta:** flecha ▾ del botón Marcador › elija el tipo › clic en el punto exacto. La barra de estado dice lo que
  se midió («Latido 12: QRS = 84 ms») o qué falta todavía («QT = N/D (falta T_fin)»), y la tabla selecciona el
  latido. El marcador que usted pone manda sobre el asistido del mismo latido.
- **Sobra:** clic derecho › Eliminar (o Supr en la pestaña Marcadores).
- **Un R falso o perdido:** añada o elimine el R; los latidos vecinos se recalculan.

Ponga cada marcador dentro de su latido, entre su R y los R vecinos. Un marcador separado de su latido por otro R no
se usa, y el programa lo explica.

**Recalcular intervalos al corregir un marcador** (activado por defecto) es lo que hace que todo se recalcule solo.
Si lo desactiva, pulse «Calcular RR, FC e intervalos» después de corregir.

### 7.5 Revisar lo pendiente

- **Vista detallada** (Ctrl+D): el latido ampliado, con cada marcador para arrastrar; Alt+← y Alt+→ pasan al
  anterior y al siguiente.
- **Ctrl+→ / Ctrl+←**: saltan entre latidos con RR atípico.
- **Análisis › Bandeja de revisión** (Ctrl+Shift+D): filtra la tabla a lo pendiente y lo recorre en la vista
  detallada.
- **Marcar revisado** en la ficha pasa el latido a REV.

![Vista detallada](../img/24_vista_detallada.png)

### 7.6 Promedio de latidos, calidad y TQ

- **Promedio de latidos y calidad…** superpone los latidos y calcula el latido mediano. Puede fijar P, QRS y T sobre
  el promedio y copiarlos a todos los latidos: el valor sirve, pero su variación entre latidos ya no es fisiológica
  (el programa lo marca).
- **Ver TQ sobre la onda** dibuja el segmento TQ.
- **Análisis › Control de calidad de resultados ECG** (activado) retiene los latidos sin evidencia (N/E) o dudosos
  (REQ). Detalle en la guía «Calidad de señal».

![Fiduciales sobre el promedio](../img/10_ecg_fiduciales_promedio.png)

**Exportar resultados de ECG (Excel, CSV, TXT)…** exporta solo esta tabla. Para todo junto, vea la sección 14.

## 8. Presión arterial

Espacio **Presión** (Ctrl+4).

![Presión arterial](img/c04_presion.png)

1. **Canal:** pulse **Sugerir canal**. El programa propone el canal más probable y explica por qué (nombre, unidad,
   forma). Compruébelo. «Mostrar solo este canal en la gráfica» oculta los demás.
2. **Unidad:** si el canal está en mmHg, kPa, cmH2O o Pa, se convierte a mmHg. Si el canal no dice su unidad aparece
   **UNIDAD NO DETERMINADA**: confírmela en «Confirmar unidad». Sin confirmar, todo queda en REQ.
3. **Calibración** (solo si el canal está en voltios): **Calibrar (2 puntos)…** pide dos lecturas conocidas del
   transductor (por ejemplo 0 y 100 mmHg con el manómetro). **Quitar** la deshace. La señal guardada no cambia.
4. **Especie y tipo:** humano, rata o ratón; arterial invasiva, no invasiva continua, ventricular o valores aislados.
5. **Analizar presión**.

La tabla **Resultados presión** tiene un pulso por fila: pie, PAS, PAD, PAM (media de la onda, no la fórmula),
presión de pulso, intervalo y FC de pulso, tiempos de subida y descenso, dP/dt y área. El resumen da media, DE y
mediana de los pulsos válidos. Un pulso incompleto, saturado o con huecos queda N/E y no entra en el resumen.

Si la presión parece ventricular (diastólica muy baja) y eligió «arterial», el programa avisa. Detalle en la guía
«Presión arterial».

## 9. Potenciales evocados

Espacio **Evocados** (Ctrl+5).

![Evocados](../img/03_evocados.png)

### 9.1 Detectar los estímulos (eventos)

1. En **1. Eventos (estímulos)**, elija el **Canal de detección** (normalmente el del estímulo).
2. Deje el umbral en **Auto** o escriba uno; elija la dirección y el tiempo muerto entre estímulos.
3. **Detectar eventos**. Aparecen marcas «evento» en cada estímulo.

Si no hay canal de estímulo: **Usar comentarios/notas como eventos** o **Detectar respuestas por su forma (sin
estímulo)…**. También puede añadir eventos a mano con el marcador de tipo «evento». «Solo dentro de la región
seleccionada» limita la búsqueda a una región.

### 9.2 Medir las respuestas

1. En **2. Medición de la respuesta**, elija la **Señal a medir**.
2. Ajuste la **ventana** (desde / hasta, en ms tras el evento) y la **línea basal** (antes del estímulo).
3. **Medir eventos**.

Por cada evento se mide: basal, pico positivo y negativo, pico a pico, latencias, inicio, fin y duración de la
respuesta, áreas (neta, absoluta, positiva y negativa) y velocidades de despolarización y repolarización. Sin
respuesta reconocible, los valores quedan vacíos con el motivo.

![Evento ampliado](../img/04_evento_ampliado.png)

**Corregir:** arrastre los marcadores del pico, inicio o fin (mejor en la vista detallada, Ctrl+D). Con «Recalcular
automáticamente al corregir un marcador», el evento se vuelve a medir.

Otras opciones: **Medir en todas las señales de electrofisiología**, **Detectar y medir en todos los registros**,
**Superposición y promedio…** (promedio de respuestas), y en el menú Análisis **Comparar condiciones…** y **Curva
entrada-salida…** (respuesta frente a intensidad, con ajuste de Boltzmann).

![Curva entrada-salida](../img/21_curva_entrada_salida.png)

## 10. Multicanal

Espacio **Multicanal** (Ctrl+6). Para registros con varios canales o varios registros a la vez.

![Multicanal](img/c05_multicanal.png)

| Acción | Para qué |
|---|---|
| Casillas de cada canal | mostrar u ocultar (solo cambia la vista) |
| Subir / Bajar | orden de los canales en la gráfica |
| Superponer / Separar | dibujar un canal encima de otro con la misma unidad |
| Referencia ECG | la derivación principal que usan los análisis |
| Sincronizar con | dibujar los canales de otro registro con sus propios tiempos |
| Exportar por canal… | la exportación guiada con la lista de canales |

Nada de esto cambia los datos.

![Registros sincronizados](../img/27_registros_sincronizados.png)

## 11. Resultados: tablas, bitácora y procedencia

Espacio **Resultados** (Ctrl+7). Las pestañas de abajo:

- **Resultados evocados**, **Resultados ECG**, **Resultados presión**, **Mediciones de región**: las tablas de cada
  análisis.
- **Bitácora**: cada acción con fecha, hora y parámetros (importar, detectar, mover un marcador, calcular). Sirve para
  saber qué se hizo y cuándo.
- **Procedencia y avisos**: archivos de origen con su huella, versión del programa y avisos de importación.

![Bitácora](img/c06_resultados_bitacora.png)

Leer los estados: AUT, REV, COR, REQ, N/E, N/D (sección 1 y glosario). La línea de colores de arriba de cada tabla
los recuerda. **Exportar…** en cada tabla abre el centro de exportación de esa tabla.

## 12. Comparación: sus mediciones manuales frente a Señalidor

Espacio **Comparación** (Ctrl+8). Sirve para comprobar el programa contra lo que usted mide a mano (Bland y Altman).

![Comparación](img/c07_comparacion.png)

1. Elija el **Parámetro** (RR, FC, PR, QRS, QT, QTc, Tp-Te, TQ, SDNN, RMSSD, PAS, PAD, PAM o FC de pulso).
2. **Añadir el registro actual** o **Añadir todos los registros**. La columna «Señalidor» se llena con el valor de
   ese mismo registro.
3. Escriba su valor en la columna **Manual** (o **Importar CSV…**; **Plantilla CSV…** crea el archivo con sus
   columnas).
4. Compruebe la columna **Sujeto** (sale del identificador del animal).
5. **Calcular concordancia**.

Resultado: diferencia (Señalidor − manual), error %, sesgo por sujeto, DE y límites de acuerdo, por parámetro y
especie, con su gráfico. Si un animal tiene varios registros, cuenta como uno. Con menos de 5 sujetos los límites son
orientativos; con un solo sujeto no hay límites. **Exportar comparación…** guarda un Excel.

## 13. Estadística: comparar grupos y hacer la gráfica

Espacio **Estadística** (Ctrl+Shift+T). Funciona como GraphPad Prism. Hay recorrido guiado: Ayuda › Recorridos
guiados › «Estadística».

![Estadística: resultados](img/g13_estadistica_resultados.png)

### 13.1 Poner los datos

En la tabla de **Columnas**, **una columna por grupo** y **un animal por celda**. Tres maneras:

- **Escribir.** Doble clic en el encabezado para poner el nombre del grupo. **+ Grupo** y **− Grupo** añaden o
  quitan columnas.
- **Pegar desde Excel.** Copie en Excel las columnas (con los nombres en la primera fila), haga clic en la primera
  celda de la tabla y pulse Ctrl+V.
- **Traer de Señalidor…** Elija resultados de (ECG, Evocados o Presión), la señal, la **medida** (por ejemplo QT) y
  **Grupos según** (normalmente «Grupo experimental»). Cada valor será la media de un animal. Para esto cada
  registro necesita animal y grupo en sus metadatos (4.3).

**Importar…** lee un CSV o Excel con los nombres de los grupos en la primera fila. **Vaciar** borra la tabla.

Para **dos factores** (por ejemplo dieta y semanas), cambie **Tabla** a «Agrupada»: una fila por animal con el factor
de filas, el de columnas y el valor.

### 13.2 Elegir el análisis

1. **Diseño:** «Independientes» si cada grupo tiene animales distintos; «Pareados» si cada fila es el mismo animal
   (antes y después, varias semanas).
2. **Prueba:** déjela en **Automática** (el programa elige según la normalidad y las varianzas y explica por qué) o
   elija una:

| Datos | Si son normales | Si no |
|---|---|---|
| 2 grupos independientes | t de Student (o Welch si las varianzas difieren) | Mann-Whitney |
| 2 grupos pareados | t pareada | Wilcoxon |
| 3 o más independientes | ANOVA de una vía (o Welch) | Kruskal-Wallis |
| 3 o más pareados | ANOVA de medidas repetidas | Friedman |
| Dos factores | ANOVA de dos vías | |

3. **Comparaciones:** con 3 o más grupos, qué parejas comparar y cómo corregir (Tukey por defecto; Šidák, Bonferroni,
   Holm-Šidák, Fisher; Dunnett si elige **Comparar: cada grupo frente al control** y el **Control**).
4. **Analizar**.

### 13.3 Leer el informe

- **Prueba, estadístico, grados de libertad y valor p.** Si p < 0.05, la diferencia es significativa.
- **Resumen:** ns, *, **, ***, ****.
- **Comparaciones múltiples:** cada pareja con su diferencia, IC 95 % y p ajustado.
- **Descriptivos:** n, media, DE, EEM, IC 95 %, mediana, cuartiles, mínimo y máximo.
- **Supuestos:** normalidad de cada grupo (Shapiro-Wilk) y varianzas (Brown-Forsythe). Con pocos animales estas
  pruebas dicen poco: no demuestran que los supuestos se cumplan.
- **Texto para métodos y pie de figura:** listo para copiar (**Copiar texto de métodos**).

**Exportar a Excel…** guarda datos, prueba, comparaciones, descriptivos, supuestos y métodos en hojas separadas.

### 13.4 La gráfica

Pestaña **Gráfica**:

![Gráfica](img/g14_estadistica_grafica.png)

| Opción | Qué cambia |
|---|---|
| Tipo | barras con puntos, puntos con media, cajas (mediana) o barras solas |
| Error | media ± EEM, ± DE o IC 95 % |
| Título, Eje Y, Eje X | los rótulos |
| Mostrar | solo las comparaciones significativas, todas (con «ns») o ninguna |
| Símbolos y Carácter | estilo Prism (hasta ****) o APA (hasta ***); otro carácter, por ejemplo † |
| Escribir el valor p | p = 0.0123 en lugar de asteriscos |
| Eje Y desde 0, Leyenda de símbolos al pie | lo que dicen |
| Colores, Color de un grupo… | paleta y color de cada grupo |
| Tamaño, Letra, Resolución | tamaño de la figura, de la letra y ppp de la imagen |

**Exportar figura…** guarda PNG o TIFF (300 o 600 ppp), SVG o PDF. **Copiar figura** la deja para pegarla en Word o
PowerPoint. Lo que se ve es lo que se exporta.

![Figura exportada](img/g15_figura_exportada.png)

Todo (datos, opciones y gráfica) se guarda en el proyecto.

## 14. Exportación: Excel, informes y figuras

Espacio **Exportación** (Ctrl+9) o el botón **Exportar** (Ctrl+E). Hay recorrido guiado: «Exportar resultados».

![Espacio Exportación](img/c08_espacio_exportacion.png)

### 14.1 Exportar resultados (lo habitual)

1. **Exportar** (Ctrl+E).
2. **1 · Registros:** el actual, los seleccionados en la lista o todos.
3. **2 · Contenido:** ECG, HRV, calidad, presión, evocados, multicanal, anotaciones, comparación; y el **periodo**
   (registro completo, intervalo visible, una región o un intervalo).
4. **3 · Formatos:** Excel científico, CSV, informe completo o breve (HTML o PDF), libro de mediciones clásico,
   señales en CSV, texto para LabChart. **Seudonimizar** cambia nombres de registro, sujeto y proyecto por códigos.
5. **4 · Destino:** carpeta y nombre.
6. Lea el resumen («Se exportará 1 registro, 1 canal y 5 módulos de análisis») y pulse **Exportar**.

![Exportar resultados](img/c09_exportar_resultados.png)

Ninguna salida lleva carpetas de su equipo ni su usuario de Windows.

### 14.2 Informe integrado del estudio

**Archivo › Informe integrado del estudio (PDF o HTML)…**: reúne varios registros con su ECG completo, latido
representativo, presión, resultados y correcciones. «Anexos» añade cada figura en SVG y PNG y las tablas en Excel y
CSV.

![Informe integrado](img/c10_informe_integrado.png)

### 14.3 Figuras científicas

**Archivo › Generador de figuras científicas…** (Ctrl+Shift+G): tacograma RR, gráfico de Poincaré y comparación
entre grupos (un punto por animal). Cada figura se guarda en PNG, SVG y con sus datos en CSV. Para pruebas
estadísticas con asteriscos use **Estadística** (sección 13).

![Figuras científicas](img/c11_figuras.png)

### 14.4 Otras salidas (menú Archivo)

Centro de exportación por tabla (eligiendo columnas y filas), mediciones en XLSX o CSV, canales visibles en CSV,
marcadores en CSV, informe completo, informe breve, paquete para publicación, texto con perfiles, canales como texto
tipo LabChart, hoja de evocados con el formato del laboratorio y figura de la vista (PNG o SVG).

**Perfiles de análisis** (Ctrl+Shift+P) guarda una configuración (especie, ventanas, filtros) para aplicarla igual a
otros registros.

## 15. Ayuda y recorridos guiados

Espacio **Ayuda** (Ctrl+0) o F1.

![Ayuda](img/g11_ayuda.png)

- A la izquierda, las guías: esta guía, la guía paso a paso, el manual completo y guías por tema (ECG por especie,
  HRV, calidad, presión, evocados, exportación, corrección manual, figuras, comparación, advertencias, metodología y
  limitaciones).
- **Recorridos guiados**: general, ECG, exportar y estadística. Recuadros sobre la ventana real: lo resaltado se puede
  usar mientras lee. Siguiente / Anterior (o las flechas) y Terminar (o Esc).
- **Atajos y uso del visor**, **Acerca de y limitaciones**.

## 16. Atajos de teclado

| Atajo | Acción |
|---|---|
| Ctrl+N / Ctrl+O / Ctrl+S | nuevo, abrir, guardar proyecto |
| Ctrl+I | importar registro |
| Ctrl+E | exportar resultados |
| Ctrl+R | análisis automático del registro |
| Ctrl+Shift+R | análisis por lotes |
| Ctrl+Z / Ctrl+Y | deshacer / rehacer |
| Ctrl+1 … Ctrl+9, Ctrl+0 | espacios (Datos … Exportación, Ayuda) |
| Ctrl+Shift+T | Estadística |
| F / Y | ver todo / escala vertical automática |
| + / − | acercar / alejar |
| ← → / Re Pág, Av Pág | desplazar / página anterior y siguiente |
| Ctrl+G | ir a un tiempo |
| C | cursores A y B |
| A | anotaciones del evento seleccionado |
| Ctrl+D | vista detallada del latido o evento |
| Alt+← / Alt+→ | evento anterior / siguiente |
| Ctrl+← / Ctrl+→ | RR atípico anterior / siguiente |
| Ctrl+Shift+D | bandeja de revisión |
| Ctrl+K / Ctrl+P / Ctrl+T | calidad del registro / espectro / tendencia |
| Ctrl+Shift+G | generador de figuras |
| Ctrl+Shift+P | perfiles de análisis |
| F1 | manual |

## 17. Problemas frecuentes

**No encuentro dónde elegir QRS_inicio, QRS_fin u otro tipo de marcador.** En la flecha ▾ del botón «Marcador» y en
Editar › Añadir marcador. Si la ventana es estrecha, puede estar en el botón **»** de la barra.

**Hago clic y me pide un texto.** El tipo elegido es «nota». Cambie el tipo con la flecha ▾.

**Añadí un marcador y no aparece la medición.** Lea la barra de estado: dice lo medido o qué falta. Compruebe que el
marcador está dentro de su latido y en el canal analizado, y que el canal tiene picos R. Sección 7.4.

**La tabla dice «Resultados pendientes de recalcular».** Cambió marcadores con el recálculo automático desactivado:
pulse «Calcular RR, FC e intervalos».

**Resultados INVALIDADOS.** Cambió la especie después de calcular. Vuelva a calcular.

**La especie dice «no confirmada».** Confírmela en los metadatos (4.3).

**CALIDAD: DEFICIENTE o NO EVALUABLE.** Lea el motivo en el resumen. Si es interferencia de red, aplique el filtro
notch y vuelva a detectar.

**La presión dice UNIDAD NO DETERMINADA.** Confirme la unidad en el espacio Presión (sección 8).

**En Estadística, «Traer de Señalidor» no da grupos.** Los registros no tienen «Grupo experimental» en sus
metadatos.

**Faltan botones en la barra.** Pulse **»** al final de la barra o maximice la ventana.

**Cerré sin guardar.** Abra el programa: si hay una copia de recuperación, la ofrece.

**Un valor no cuadra o aparece un error.** No use ese valor. Anótelo en la plantilla de incidencias con una captura,
el ID del latido y lo que dice la barra de estado.

## 18. Glosario

| Término | Significado |
|---|---|
| AUT / REV / COR | automático / revisado por usted / corregido a mano |
| REQ | requiere revisión: medido con un criterio débil o con confianza baja |
| N/E | no evaluable: la señal no permite medir; no hay número |
| N/D | no disponible: falta un marcador, es el primer latido o no aplica a la especie |
| Asistido | marcador propuesto por el programa que usted debe revisar |
| Canal derivado | canal nuevo calculado a partir de otro (filtro, derivada…); el original no cambia |
| Región | tramo de tiempo para medir o como referencia (basal) |
| Evento | instante de un estímulo; las respuestas evocadas se miden desde él |
| RR, FC | tiempo entre dos R; frecuencia cardiaca (60 000 / RR en ms) |
| QTc | QT corregido por la frecuencia (Bazett, Fridericia…) |
| HRV, SDNN, RMSSD, pNNx | variabilidad de la frecuencia cardiaca y sus índices |
| PAS, PAD, PAM | presión sistólica, diastólica y media |
| EEM, DE, IC 95 % | error estándar de la media, desviación estándar, intervalo de confianza del 95 % |
| ns, *, **, ***, **** | p ≥ 0.05; p < 0.05; p < 0.01; p < 0.001; p < 0.0001 |
| Unidad experimental | lo que cuenta como una observación independiente: el animal, no el latido |
