# Arquitectura

## Principio de datos

Los datos importados se copian en arreglos NumPy de solo lectura (`Channel.data`, `flags.writeable = False`). Ninguna función los modifica: cualquier intento lanza `ValueError`. Las transformaciones se guardan como canales derivados (`DerivedChannel`): un canal original más una lista ordenada de operaciones con sus parámetros. El resultado se recalcula desde el original y se guarda en caché (`core/compute.py`, clave = canal de origen + operaciones serializadas).

El archivo de origen tampoco se modifica. Se guarda su ruta, tamaño y SHA-256, la asignación de columnas usada y los avisos de importación (`SourceInfo`).

## Capas

| Capa | Módulo | Depende de |
|---|---|---|
| Modelo | `core/model.py` | NumPy |
| Cálculo de derivados | `core/compute.py` | modelo, dsp |
| Transformaciones | `dsp/transforms.py` | NumPy, SciPy |
| Mediciones | `analysis/common.py`, `evoked.py`, `ecg.py` | NumPy, SciPy, dsp |
| Entrada y salida | `io/importers.py`, `project_io.py`, `export.py` | modelo, openpyxl |
| Sintéticos | `synthetic/generators.py` | NumPy |
| Interfaz | `gui/*` | todo lo anterior, PySide6, pyqtgraph |

Las capas de cálculo no importan Qt; se prueban sin interfaz.

## Modelo (`core/model.py`)

- `Recording`: `fs`, `t0`, lista de `Channel`, `SourceInfo`. Un bloque de LabChart produce un registro.
- `Channel`: nombre, unidad, datos de solo lectura, función (`electrofisiologia`, `ecg`, `estimulo`, `otro`), columna de origen y SHA-256 de los datos.
- `DerivedChannel`: canal de origen + `Operation(kind, params)`. Encadenar sobre un derivado copia sus operaciones y añade la nueva; el origen sigue siendo el canal original.
- `Marker`: tiempo, tipo (`evento`, `pico_positivo`, `pico_negativo`, `inicio_respuesta`, `fin_respuesta`, `R`, `P_inicio`, `QRS_inicio`, `QRS_fin`, `T_pico`, `T_fin`, `nota`), canal, origen (`manual`, `automatico`, `asistido`, `corregido`, `importado`) y grupo (id del evento o del latido al que pertenece).
- `Region`: inicio, fin, tipo (`analisis` o `basal`).
- `Project`: registros, derivados, marcadores, regiones, resultados y bitácora (`LogEntry`, cada acción con fecha y parámetros).

## Importación (`io/importers.py`)

Dos pasos. `read_table` lee sin modificar: detecta codificación (UTF-8, UTF-16, cp1252), separador (tabulador, punto y coma, coma, espacios) y decimal (punto o coma); reconoce líneas `Clave=` de LabChart como metadatos y separa bloques cuando aparecen metadatos después de datos; extrae comentarios `#`; convierte celdas vacías o no numéricas en NaN. Lee el archivo línea a línea y convierte los datos por tramos de 200 000 filas con `np.loadtxt`; si un tramo tiene filas irregulares, ese tramo se analiza celda a celda. `suggest_spec` propone columna de tiempo, `fs` (de `Interval=` o de la mediana del paso temporal), nombres, unidades (`UnitName=`, `Range=` o "(unidad)" en el encabezado) y función por nombre. `build_recordings` aplica la asignación confirmada y avisa de muestreo no uniforme, tiempo no creciente, discrepancia entre `fs` indicada y deducida, y valores NaN.

Los `.adicht` nativos se rechazan con un mensaje que pide exportar a texto.

## Proyecto (`io/project_io.py`)

`.efproj` es un ZIP con `manifest.json` (todo menos los datos) y `originals/<id>.npz`. Al abrir se comprueba el SHA-256 de cada canal; si no coincide, la apertura falla con «Integridad comprometida». El guardado escribe en `.tmp` y reemplaza; la versión anterior queda como `.bak`. El estado de los paneles (umbrales, ventanas, preajustes, canales) se guarda en `results["ui_paneles"]` y se restaura al abrir.

## Transformaciones (`dsp/transforms.py`)

Registro `OPERATIONS` con, para cada operación, función, parámetros (tipo, rango, valor por defecto; la GUI construye el formulario a partir de ellos) y regla de unidades (`mV` → `mV/s` en la derivada, `mV·s` en la integral).

- Derivada: diferencias centrales (`np.gradient`) o hacia adelante; suavizado previo opcional.
- Integral: trapecios acumulados desde 0; basal a restar (ninguna, valor, media), rectificación, reinicio cada N s.
- Basal: media de una región, valor, mediana o polinomio de grado N.
- Pasa banda, pasa altos, pasa bajos: Butterworth en SOS con `sosfiltfilt` (fase cero, orden efectivo doble). Relleno por extensión impar de unas 3 constantes de tiempo del corte más bajo.
- Notch: `iirnotch` con `filtfilt`, en f0 y armónicos opcionales.
- Suavizado: media móvil centrada o Savitzky-Golay.
- Los NaN se interpolan para filtrar y se restituyen como NaN en la salida.

## Mediciones

Estados (`analysis/common.py`): `automatica` (criterio explícito), `corregida_manual` (marcadores del usuario), `pendiente_revision` (asistida o dudosa) y `no_disponible` (valor `None` con motivo en la nota).

Evocados (`analysis/evoked.py`): detección por cruce de umbral con tiempo muerto; basal pre-evento, por región o ninguna; picos positivo y negativo relativos a la basal, pico a pico, latencias, duración entre picos; duración de respuesta por umbral k·DE basal, por porcentaje del pico o ventana completa, con duración mínima sobre umbral; áreas neta y absoluta. Picos menores que `noise_k`·DE basal (5 por defecto) pasan a pendientes. Correcciones manuales por tiempos (`overrides`). `epochs` alinea respuestas a la muestra más cercana para superponer y promediar. `region_stats` calcula estadísticos de una región. Unidades de salida: ms y unidad·ms.

ECG (`analysis/ecg.py`): detección de R por pasa banda, umbral relativo al percentil 99,5 y periodo refractario, con refinamiento sobre la señal con pasa bajos de fase cero; RR, FC, DE, RMSSD y RR atípicos (diferencia mayor que un porcentaje de la mediana); QRS asistido por umbral de pendiente sostenido; onda T asistida (pico por máxima deflexión, fin por método de la tangente); inicio de P asistido (tangente sobre la rama ascendente, media móvil en lugar de Butterworth para no arrastrar oscilaciones del QRS, umbral de 5σ con σ estimada de la segunda diferencia); intervalos PR/PQ, QRS, QT, Tp–Te y TQ calculados solo desde marcadores presentes. Los fiduciales se asignan al latido así: P_inicio y QRS_inicio al primer R posterior; QRS_fin, T_pico y T_fin al último R anterior.

Comparación (`analysis/compare.py`): correlación, error RMS absoluto y relativo, error máximo, desfase entero que maximiza la correlación y ajuste lineal referencia ≈ a·prueba + b. Lo usa `tools/comparar_con_labchart.py`, que además barre un parámetro para encontrar el que mejor reproduce un canal calculado de LabChart.

Resultados por señal y por registro: `results["evocados_por_senal"]` y `results["ecg_por_registro"]` (clave «registro | señal»); `results["evocados"]` y `results["ecg"]` guardan la última medición, que es la que muestran las tablas. La exportación combina todas con una columna de señal o registro.

## Interfaz (`gui/`)

- `main_window.py`: pantalla inicial, árbol del proyecto, menús, barra de herramientas, proyecto, importación, canales derivados, deshacer, análisis en lote. Claves de canal como texto `orig:<id>` y `der:<id>` (PySide6 convierte tuplas en listas dentro de los widgets).
- `annotations.py` (mixin): regiones, marcadores, cursores A/B, espectro y tendencia.
- `results_export.py` (mixin): tablas y resúmenes de resultados, navegación por filas, exportaciones, informe HTML y plantillas.
- `signal_view.py`: una fila pyqtgraph por traza con eje X enlazado, submuestreo por picos y recorte a la vista. Regiones, marcadores y cursores sincronizados entre filas. Los marcadores se actualizan de forma incremental y solo se dibujan los cercanos a la vista (máximo 400).
- `import_dialog.py`: asignación de columnas.
- `panels.py`: paneles Evocados, ECG, Regiones, Marcadores y diálogo de promedio. Las acciones compuestas usan el decorador `grouped`, que las convierte en un solo paso de deshacer.
- `tools.py`: diálogos de espectro y de tendencia.
- `widgets.py`: formulario de parámetros genérico y tabla de mediciones basada en modelo (`QAbstractTableModel`).
- Deshacer: pila de 30 instantáneas de marcadores, regiones y derivados (copia superficial de marcadores y regiones; profunda de derivados). No restaura tablas de resultados: hay que volver a medir.
- La lectura de archivos y la apertura de proyectos corren en un hilo con diálogo de espera (`run_busy`).
- Errores no capturados: diálogo y registro en `%APPDATA%\efanalyzer\errores.log`. Recientes y última carpeta en `%APPDATA%\efanalyzer\efanalyzer.ini`.
- `io/report.py`: informe HTML autocontenido (figura en base64, tablas coloreadas por estado, procedencia y bitácora).

## Rendimiento medido (portátil del usuario, 30 min a 1 kHz, 3 canales)

Lectura del TXT de 82 MB: 5,3 a 5,8 s. Detección de 10 498 R: 0,5 s. Mostrar el registro: 0,7 s. Detectar R y llenar la tabla: 1,5 s. QRS asistido y tabla: 2,7 s. Redibujar marcadores tras zoom: 0,9 s. Guardar proyecto: 4,8 s (39 MB). Abrir: 0,9 s. Memoria máxima al importar: 158 MB (lectura por tramos; antes de esa optimización, 440 MB).

## Cambios de N01-B

| Área | Módulo | Qué añade |
|---|---|---|
| DSP | `dsp/transforms.py` | `lsq_slope` (derivada de LabChart: mínimos cuadrados, ventana impar, bordes = valor más cercano); `derivative(method="minimos_cuadrados", window)`; `integral(rule="rectangulo"/"trapecio", kind=estandar/absoluto/positivo/negativo, reset=ninguno/temporizado/cada_ciclo)`. Los parámetros antiguos conservan el resultado de N01. |
| Evocados | `analysis/evoked.py` | `velocidad_despolarizacion` y `velocidad_repolarizacion` (máximo/mínimo de la pendiente LSQ), `amplitud_max_menos_inicio`, integrales tipo Data Pad (`integral_ventana`, `_rel_minimo`, `_rel_inicio`, `_rel_linea`, en unidad·s), `relacion_senal_ruido`, rechazo de épocas por amplitud. |
| ECG | `analysis/ecg.py` | `segmento_PR_PQ` (P_fin → QRS_inicio), `QTC_FORMULAS` y `qtc()` (Bazett, Fridericia, Mitchell, con referencia y advertencia), `beat_quality()` (plantilla y correlación por latido). |
| Grupos | `analysis/groups.py` | `summarize_by_group` (eventos → registro → animal → grupo; n = animales) y `compare_segments` (descriptivo, sin p). |
| Modelo | `core/model.py` | `Recording.experiment` (metadatos; tipo de respuesta «no_determinada» por defecto), `EXPERIMENT_FIELDS`, marcador `P_fin`. Proyectos de N01 se abren con metadatos vacíos. |
| Importación | `io/importers.py` | `combine_recordings` (une exportaciones de un mismo registro alineando por tiempo; exige misma fs, ExcelDateTime a ±1 s y rejilla común; el nombre del archivo no interviene), progreso y cancelación (`ImportCancelled`), `UnitName=` prevalece sobre la unidad entre paréntesis del nombre. |
| Exportación | `io/export.py`, `io/report.py` | `export_labchart_txt`, `export_lab_sheet` (disposición de las hojas del laboratorio, correspondencia configurable), límite de filas de Excel, `report_to_pdf` (QTextDocument + QPdfWriter). |
| Proyecto | `io/project_io.py` | Formato 2: un `.npy` sin comprimir por canal; con datos ≥ 512 MB, memmap desde una caché por SHA-256 en `%LOCALAPPDATA%\efanalyzer\cache` (nunca se mapea el `.efproj`, así que guardar no choca con el bloqueo de Windows); límite de caché con borrado de lo usado hace más tiempo (`prune_cache`, 20 GB o `EF_CACHE_MAX_GB`); lectura del formato 1; huella SHA-256 por tramos y memorizada en `Channel`. |
| Interfaz | `gui/theme.py`, `gui/metadata_dialog.py` | tema claro/oscuro (paleta, gráficas, estados, trazas), icono propio, iconos estándar; diálogo de metadatos; recálculo automático al corregir marcadores (`annotations._auto_recalculate`, sin pasos extra de deshacer). |
| Resultados | `gui/results_export.py` | claves de resultados por id de registro (antes, dos registros con el mismo nombre se sobrescribían); hoja `resumen_por_grupo`; comparación de segmentos. |
| Herramientas | `tools/` | `extraer_registros.py`, `contraste_labchart_real.py`, `impacto_filtros_real.py`, `construir_ejecutable.ps1`, `memoria_importacion.py`. |
| Empaquetado | `packaging/` | spec de PyInstaller, generador de icono y versión, `instalar.ps1`/`desinstalar.ps1`. |

Datos experimentales: fuera del repositorio (`%USERPROFILE%\efanalyzer_datos\N01B\`). El repositorio solo guarda huellas y resultados derivados (`docs/CONTRASTE_LABCHART.*`, `docs/IMPACTO_FILTROS_REAL.md`, `docs/INSPECCION_DATOS_N01B.md`).

Rendimiento con 1 h a 1 kHz y 3 canales (161 MB de texto): lectura 5,2 s, pico de memoria 284 MB, 20 998 R en 0,5 s; interfaz con 63 000 marcadores: redibujar 0,45 s, mover un marcador 0,34 s.

## Cambios de N02

| Área | Módulo | Qué añade |
|---|---|---|
| Identidad | `__init__.py`, `resources/*.svg`, `gui/theme.py`, `gui/icons.py`, `__main__.py` | nombre Señalidor y subtítulo; símbolo SVG (normal, simplificado para < 32 px, monocromo); icono desde SVG; iconos de línea coloreados por tema; paletas de marca; pantalla de presentación; `resource_path` válido dentro del ejecutable |
| Interfaz | `gui/main_window.py`, `gui/workspaces.py` | barra lateral de espacios de trabajo con disposición guardada por espacio en `efanalyzer.ini`; paneles Procesamiento e Informes; rehacer; nomenclatura; autoguardado y recuperación; aviso de impacto de filtros |
| ECG | `analysis/ecg.py`, `gui/panels.py`, `gui/tools.py` | `quantization_step`, `p_polarity`, `fiducial_dispersion`, `propagate_fiducials`; coherencia en los resultados; fiduciales sobre el promedio |
| Evocados | `analysis/evoked.py`, `analysis/nomenclature.py` | áreas por signo, duración de fases; nombres morfológicos y del protocolo, definiciones; hoja Diccionario |
| Exclusiones | `analysis/exclusions.py`, `gui/results_export.py`, `gui/widgets.py` | exclusión por tiempo o id con motivo; menú contextual de tablas |
| Calidad y perfiles | `analysis/quality.py`, `analysis/profiles.py`, `gui/profiles_qc.py` | comprobaciones por tramos; perfiles versionados con huella |
| Registros largos | `dsp/blocks.py`, `core/compute.py`, `io/importers.py` | cálculo por bloques bit a bit igual al completo; derivados en caché verificada; importación de texto a disco en dos recorridos |
| Proyecto | `io/project_io.py` | escritor sin efectos (`_write_project`), copias de recuperación que reutilizan los canales del proyecto base, limpieza de temporales ante errores |
| Informe | `io/report.py` | identidad, descripción experimental, perfil, advertencias, métodos y referencias, nombres legibles |
| Distribución | `packaging/`, `tools/` | `senalidor.spec`, `senalidor.iss`, instalador PowerShell renombrado, `verificar_instalacion.ps1`, `prueba_instalacion.ps1`, autoprueba `EF_AUTOPRUEBA`, capturas reales |

Rendimiento medido en N02 (1 h a 1 kHz, 3 canales, 162 MB de texto): importación en memoria 5,1 s y +252 MB de memoria privada en el pico; a disco 7,2 s y +39 MB.

## Cambios de N03

| Área | Módulo | Qué añade |
|---|---|---|
| Anotaciones | `analysis/overlay.py`, `gui/measure_overlay.py` | primitivas de dibujo (segmento, punto, área, banda) por capas, sacadas de la fila sin volver a medir; dibujo en pyqtgraph, etiquetas compactas o completas |
| Revisión | `analysis/review.py`, `gui/event_review.py` | estados de revisión por tiempo del evento (`results["revision"]`); tabla ↔ gráfica; vista detallada con corrección; vista general; evento siguiente; recuentos; unidades de presentación |
| Unidades | `core/units.py` | análisis dimensional (V, A, s, Hz, prefijos), clases de magnitud, conversión reversible |
| Multicanal | `core/sync.py`, `gui/channels.py`, `gui/signal_view.py` | presentación por canal (`results["ui_canales"]`), superposición de un nivel, desplazamiento vertical, trazas de otros registros con su eje (`ext:<registro>:<canal>`), copia de eventos entre registros, lectura por traza (`Trace.value_at`) |
| Detección por forma | `analysis/morph.py` | tendencia robusta por bloques, umbral k·σ, rechazos con motivo, `score_detections` |
| Tablas | `gui/widgets.py` | `QSortFilterProxyModel` con API en índices de la lista original (`selectRow`, `selected_rows`, `current_source_row`), `TableBar` |
| Exportación | `io/xlsx_export.py`, `io/text_export.py`, `io/roundtrip.py`, `gui/export_dialog.py` | libro XLSX con formato y hojas derivadas; texto con perfiles por tramos a `.part`; comparación de ida y vuelta |
| Automático | `gui/automation.py`, `gui/main_window.py` | `progress` y `AutoCancelled` entre pasos; análisis al importar (`analisis/al_importar` en la configuración) |

El formato de proyecto sigue siendo el 2: lo nuevo va en `results` (`revision`, `ui_canales`, `deteccion_morfologica`, `senal_clave` y `revision` de cada resultado). Proyectos de 0.3 se abren sin cambios.

Rendimiento medido en N03 (1 h a 1 kHz, 3 canales, 124 MB de texto; `tools/rendimiento_automatico.py`): análisis automático 18 s; elegir una fila con anotaciones 0,18 s; vista detallada 0,34 s; ordenar 19 798 latidos con claves precalculadas; libro XLSX con formato 16,7 s; señales en texto por tramos 6,9 s. Escalabilidad de canales en `ESCALABILIDAD_MULTICANAL.md`.
