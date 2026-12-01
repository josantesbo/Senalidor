# Señalidor

Aplicación de escritorio para Windows que analiza registros electrofisiológicos: ECG (humano, rata y ratón), variabilidad de la frecuencia cardiaca, respuestas evocadas y presión arterial. Importa texto exportado desde LabChart 7, CSV y XLSX. La interfaz y la documentación están en español.

> **Software de investigación.** No es un dispositivo médico ni una herramienta de diagnóstico, y no está autorizado para uso clínico.

![ECG analizado en Señalidor](docs/guias/img/g03_ecg_analizado.png)

## Qué hace

- **ECG:** detección de R, delimitación asistida de P, QRS y T, intervalos, variabilidad de RR y control de calidad de la señal. Los marcadores se corrigen a mano y la medición se recalcula.
- **Evocados:** medición por evento, promedios, curvas de entrada-salida y vista de varios canales.
- **Presión arterial:** medidas por pulso.
- **Estadística:** pruebas paramétricas y no paramétricas, comparaciones múltiples y gráficas exportables.
- **Exportación:** XLSX, CSV, texto, figuras e informes con la procedencia de cada valor.

Cada medición lleva un estado: `automatica`, `corregida_manual`, `pendiente_revision` o `no_disponible`. Un valor no disponible se exporta como celda vacía.

## Estado: versión 1.2.1

Las mediciones se verificaron con señales sintéticas y con bases públicas de PhysioNet. **Falta la validación con registros de laboratorio frente a mediciones manuales.** La delimitación automática de ondas requiere revisión manual. Antes de usarlo, lea [Limitaciones](docs/LIMITACIONES.md) y [Validación](docs/SEÑALIDOR_VALIDACION.md).

## Instalación

Descargue el instalador de [Releases](../../releases). Es para Windows x64 y no está firmado, así que Windows puede mostrar un aviso de SmartScreen. Compruebe el archivo con el SHA-256 publicado en la misma página.

## Documentación

- [Guía completa](docs/guias/GUIA_COMPLETA.md), [Guía paso a paso](docs/guias/GUIA_PASO_A_PASO.md) y [Manual de usuario](docs/MANUAL_DE_USUARIO.md)
- [Requisitos del sistema](docs/REQUISITOS_DEL_SISTEMA.md), [Instalación](docs/MANUAL_DE_INSTALACION.md) y [Preguntas frecuentes](docs/PREGUNTAS_FRECUENTES.md)
- [Manual científico](docs/MANUAL_CIENTIFICO.md) y [Metodología](docs/SEÑALIDOR_METODOLOGIA.md)
- [Arquitectura](docs/ARQUITECTURA.md) y [Manual técnico](docs/MANUAL_TECNICO.md)
- [Registro de cambios](CHANGELOG.md), [Créditos](CREDITOS.md) y [Licencias de terceros](LICENCIAS_TERCEROS.md)

Algunos documentos citan informes internos de desarrollo o resultados del laboratorio que no se publican aquí.

## Ejecutar desde el código

Requiere Windows y Python 3.11.

```powershell
powershell -ExecutionPolicy Bypass -File tools\crear_entorno.ps1
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
& $py -m efanalyzer datos_sinteticos\SINTETICO_demo.efproj
& $py -m pytest -q
```

Todos los datos de `datos_sinteticos` son sintéticos: no hay registros de personas ni de animales. El paquete de Python se llama `efanalyzer` por compatibilidad con proyectos anteriores.

## Licencia

[MIT](LICENSE). Las bibliotecas de terceros conservan sus licencias: [LICENCIAS_TERCEROS.md](LICENCIAS_TERCEROS.md).
