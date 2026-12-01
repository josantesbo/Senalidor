# Manual técnico de Señalidor

Para mantener, construir y distribuir el programa. La arquitectura por módulos está en `ARQUITECTURA.md`; las definiciones de las medidas, en `MANUAL_CIENTIFICO.md`.

## 1. Estructura del repositorio

```
analizador-electrofisiologico/
├── efanalyzer/            paquete Python (nombre interno conservado por compatibilidad)
│   ├── core/              modelo de datos, canales derivados con caché (compute.py)
│   ├── dsp/               transformaciones (transforms.py) y cálculo por bloques (blocks.py)
│   ├── analysis/          evocados, ECG, grupos, comparación, calidad, perfiles, nomenclatura, exclusiones
│   ├── io/                importación, proyecto .efproj, exportaciones, informe
│   ├── gui/               interfaz PySide6 + pyqtgraph, iconos, tema, espacios de trabajo
│   ├── synthetic/         generadores de señales sintéticas
│   └── resources/         símbolo de Señalidor en SVG (normal, simplificado, monocromo)
├── tests/                 pruebas automatizadas (pytest)
├── tools/                 construcción, verificación, contraste con LabChart, capturas, watchdog
├── packaging/             PyInstaller (senalidor.spec), Inno Setup (senalidor.iss), instalador PowerShell
├── datos_sinteticos/      ejemplos SINTÉTICOS de solución conocida (se distribuyen)
└── docs/                  manuales, informes de verificación, capturas
```

Los datos experimentales nunca entran en el repositorio ni en el paquete. Se guardan fuera (`%USERPROFILE%\efanalyzer_datos\`) y el repositorio solo contiene resultados derivados y huellas.

## 2. Entorno y dependencias

Python 3.11.9 en el entorno virtual `%USERPROFILE%\.venvs\analizador-ef`. Versiones fijadas en `requirements-lock.txt`. Dependencias de ejecución: PySide6 6.12.0, pyqtgraph 0.14.0, NumPy 2.4.6, SciPy 1.17.1, openpyxl 3.1.5. Construcción: PyInstaller 6.22.3. Desarrollo: pytest 9.1.1, pyflakes 4.0.3. N02 no añadió dependencias de Python. Licencias en `LICENCIAS_TERCEROS.md`.

Crear el entorno en otro equipo: `tools\crear_entorno.ps1`.

## 3. Carpetas de usuario

| Carpeta | Contenido | Se borra al desinstalar |
|---|---|---|
| `%LOCALAPPDATA%\Programs\Senalidor` | programa instalado | sí |
| `%APPDATA%\efanalyzer\efanalyzer.ini` | preferencias (tema, recientes, disposición de espacios) | no (salvo `-BorrarConfiguracion`) |
| `%APPDATA%\efanalyzer\perfiles\` | perfiles de análisis del usuario | no |
| `%APPDATA%\efanalyzer\errores.log` | errores no previstos | no |
| `%LOCALAPPDATA%\efanalyzer\cache\` | canales mapeados (`<sha256>.npy`), derivados por bloques (`der_*.npy`), importaciones a disco (`imp_*.tmp`) | no (salvo `-BorrarCache`) |
| `%LOCALAPPDATA%\efanalyzer\recuperacion\` | copias de recuperación | no |

La caché tiene un límite de 20 GB (`EF_CACHE_MAX_GB`). Al abrir un proyecto mapeado y al iniciar el programa se borran los archivos usados hace más tiempo y los temporales huérfanos (`*.tmp`); Windows impide borrar los que estén en uso.

## 4. Variables de entorno

| Variable | Efecto | Valor por defecto |
|---|---|---|
| `EF_DISCO_UMBRAL_MB` | tamaño de texto a partir del cual se importa a disco | 300 |
| `EF_BLOQUES_UMBRAL_MB` | tamaño de canal mapeado a partir del cual los derivados se calculan por bloques | 256 |
| `EF_MMAP_UMBRAL_MB` | datos de proyecto a partir de los cuales se abre mapeado | 512 |
| `EF_CACHE_MAX_GB` | límite de la caché | 20 |
| `EF_AUTOGUARDADO_MIN` | intervalo de la copia de recuperación | 5 |
| `EF_AUTOPRUEBA=<informe.json>` | ejecuta la autoprueba del programa y cierra | — |
| argumentos `--lote … --salida … [--perfil …] [--diseno …] [--resumen …]` | análisis por lotes sin ventana; salida 0 correcto, 1 algún archivo falló, 2 argumentos inválidos | — |
| `EF_AUTOCERRAR_MS`, `EF_CAPTURA` | cierra tras ese tiempo y guarda una captura | — |
| `EF_SIN_PRESENTACION` | no muestra la pantalla de presentación | — |

## 5. Algoritmos y su código

| Tema | Archivo | Pruebas |
|---|---|---|
| Derivada, integral, filtros | `dsp/transforms.py` | `test_dsp.py`, `test_convenciones_labchart.py`, `test_contraste_real.py` |
| Cálculo por bloques | `dsp/blocks.py`, `core/compute.py` | `test_bloques.py`, `test_importacion_disco.py` |
| Evocados | `analysis/evoked.py` | `test_evoked.py` |
| ECG | `analysis/ecg.py` | `test_ecg.py`, `test_ecg_n02.py` |
| Calidad | `analysis/quality.py` | `test_calidad.py` |
| Perfiles | `analysis/profiles.py` | `test_perfiles.py` |
| Exclusiones | `analysis/exclusions.py` | `test_exclusiones.py` |
| Importación | `io/importers.py` | `test_io.py`, `test_io_tramos.py`, `test_combinar.py`, `test_importacion_disco.py` |
| Proyecto y recuperación | `io/project_io.py` | `test_proyecto_v2.py`, `test_recuperacion.py` |
| Análisis automático y lotes | `analysis/auto.py`, `gui/automation.py`, `gui/automation_dialogs.py` | `test_automatico.py` |
| Interfaz | `gui/*` | `test_gui_smoke.py`, `test_gui_dialogos.py`, `test_estres_gui.py`, `fugas_widgets.py` |

## 6. Pruebas y verificaciones

```powershell
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
& $py -m pytest -q                                   # batería completa
& $py -m pyflakes efanalyzer tools tests             # sin avisos
& $py tools\verificacion_sintetica.py                # 94/94 criterios
$env:EF_ESTRES_SEMILLAS="4-15"; $env:EF_ESTRES_PASOS=150; & $py -m pytest tests\test_estres_gui.py
& $py tools\contraste_labchart_real.py "<carpeta de TXT reales>"
& $py tools\impacto_filtros_real.py "<carpeta de TXT reales>"
& $py tools\evaluar_ecg_real.py "<ECG.txt>" docs\ECG_REAL_N02.md
& $py tools\memoria_importacion.py "<archivo.txt>" [--disco]
& $py tools\capturas_doc.py                          # capturas reales de docs/img
```

Las pruebas de la interfaz corren sin pantalla (`QT_QPA_PLATFORM=offscreen`, en `tests/conftest.py`) y con un `APPDATA` temporal.

## 7. Construcción

```powershell
powershell -ExecutionPolicy Bypass -File tools\construir_ejecutable.ps1
```

1. `packaging/generar_recursos.py` genera desde los SVG el icono `senalidor.ico` (9 tamaños, de 16 a 256 px, en PNG), las imágenes del asistente de instalación y `version_info.txt`.
2. PyInstaller construye la carpeta `%USERPROFILE%\efanalyzer_build\dist\Senalidor` (fuera de OneDrive) con `Senalidor.exe`.
3. Se copian la documentación de usuario y `verificar_instalacion.ps1`, se escribe `SHA256SUMS.txt` con la huella de cada archivo y `BUILD_INFO.json` con versión, commit, rama, versiones de Python y PyInstaller, número de archivos, tamaño y huella del ejecutable.

El programa construido en N02 ocupa unos 240 MB en 461 archivos.

Autoprueba del ejecutable: `EF_AUTOPRUEBA=<carpeta>\informe.json Senalidor.exe` genera un TXT sintético, lo importa, crea un derivado, mide evocados y ECG, guarda, exporta XLSX e informe y reabre el proyecto comparando los datos. Escribe el resultado de cada paso en el JSON.

## 8. Instaladores

### Inno Setup (instalador convencional)

`packaging/senalidor.iss`, para Inno Setup 6 o 7. Instalación por usuario sin administrador (`PrivilegesRequired=lowest`), Windows 10 o posterior x64, carpeta `{autopf}\Senalidor` (para el usuario, `%LOCALAPPDATA%\Programs\Senalidor`), acceso en el menú Inicio, acceso opcional en el escritorio, desinstalador registrado, aviso de uso como página de licencia, identificador fijo (`AppId`) para detectar y actualizar instalaciones anteriores y aviso si existe la instalación antigua «AnalizadorElectrofisiologico». Compilar:

```powershell
& "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe" /DVersion=0.3.0 /DVersionCompleta=0.3.0b1 `
  /DFuente="$env:USERPROFILE\efanalyzer_build\dist\Senalidor" /DSalida="$env:USERPROFILE\efanalyzer_build\instalador" `
  packaging\senalidor.iss
```

Estado en N02: Inno Setup 7.1.0 se descargó de su página oficial (firma Authenticode válida de «Pyrsys B.V.») y se instaló solo para el usuario en `%LOCALAPPDATA%\Programs\Inno Setup 7`, sin administrador, tras la autorización del investigador (el primer intento lo bloqueó la política de la sesión). `Senalidor-<versión>-instalador-x64.exe` se compila con el comando anterior y `tools\prueba_instalador_inno.ps1 -Instalador <exe>` recorre su ciclo en silencio: instalar, acceso en Inicio y no en el escritorio, entrada de desinstalación, integridad, autoprueba del programa instalado, actualizar encima, desinstalar con los datos del usuario intactos, reinstalar y volver a probar.

### Instalador de PowerShell (probado)

`instalar.ps1`, `desinstalar.ps1` y `verificar_instalacion.ps1`. Comprueban `SHA256SUMS.txt` antes y después de copiar. `tools\prueba_instalacion.ps1` recorre el ciclo completo en este equipo (instalar, verificar, autoprueba del instalado, desinstalar, comprobar que los datos del usuario siguen, reinstalar, abrir el proyecto anterior, rechazar un paquete alterado) y escribe un informe JSON.

## 9. Formato de proyecto y migración

`.efproj` es un ZIP con `manifest.json` y `originals/<rec>/<canal>.npy` sin comprimir. Formato 2 desde la versión 0.2; el formato 1 (0.1, `originals/<rec>.npz`) se sigue leyendo. N02 no cambió la estructura: añadió claves en `results` (`nomenclatura`, `exclusiones`, `perfil_activo`, `control_calidad`, `impacto_filtros`, `ecg_plantilla_fiduciales`, `coherencia` en los resultados de ECG) que las versiones anteriores ignoran.

Política de compatibilidad:
- Una versión lee todos los formatos anteriores. Abrir un proyecto no lo modifica; al guardar, el archivo anterior queda como `.bak`.
- Un proyecto con `format_version` mayor que el que entiende el programa no se abre (mensaje explícito).
- Un cambio incompatible de estructura exige subir `FORMAT_VERSION`, un lector del formato anterior y una prueba con un proyecto antiguo (`test_proyecto_v2.py` hace esto con el formato 1).

Copias de recuperación: mismo formato con la clave `recuperacion` (`base`, `guardado`, `nombre`). Los canales que ya están idénticos (misma huella) en el proyecto base no se copian; al abrir la copia se leen del base y se verifica su huella.

### Lotes y ventanas de trabajo

El análisis por lotes usa una ventana principal oculta, creada una vez por proceso y reutilizada. No se destruye durante la sesión: pyqtgraph guarda referencias globales a sus vistas y forzar la destrucción de ventanas a mitad de sesión produjo una corrupción de memoria en las pruebas. Por la misma razón, la prueba de fugas de widgets (`tests/fugas_widgets.py`) corre en un proceso aparte.

## 10. Seguridad y privacidad

- El programa no se conecta a ningún servicio ni envía datos.
- No ejecuta código externo ni DLL de terceros: no hay lector de `.adicht`.
- Los archivos de origen se abren solo para lectura.
- El registro de errores guarda la traza de Python, sin datos de señales.
- El ejecutable no está firmado. La integridad del paquete se comprueba con `SHA256SUMS.txt`; el instalador rechaza un paquete con un archivo alterado.
- El paquete distribuible no contiene datos experimentales ni rutas personales: `datos_sinteticos/` solo tiene señales generadas (marcadas como SINTÉTICO en el nombre y en los metadatos).

## 11. Mantenimiento

- Todo cambio de un algoritmo necesita una prueba con solución conocida (sintética) y, si existe, el contraste con datos reales. Comprobar que la prueba falla sin el cambio.
- Antes de distribuir: batería completa, pyflakes, `verificacion_sintetica.py`, prueba de estrés larga, construcción, `prueba_instalacion.ps1` y capturas nuevas si cambió la interfaz.
- Documentación: describir el comportamiento actual; la historia va en `CHANGELOG.md`.
- Editar archivos de PowerShell y de Inno Setup con BOM UTF-8: Windows PowerShell 5.1 lee como ANSI los archivos sin BOM y rompe los acentos.

## 12. Reproducir resultados

Cada exportación y cada informe registran la versión del programa, la fecha, la huella del archivo de origen, la configuración de cada análisis, el perfil aplicado, las exclusiones y la bitácora. Con el mismo archivo de origen, la misma versión (`BUILD_INFO.json` → commit de Git) y la configuración registrada, el resultado se repite: los cálculos son deterministas.
