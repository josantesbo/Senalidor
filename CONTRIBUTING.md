# Cómo contribuir

## Reportar un error

Abra un issue e incluya la versión (Ayuda › Acerca de), el sistema operativo, los pasos para repetirlo y el resultado esperado. Puede usar la [plantilla de incidencia](docs/PLANTILLA_INCIDENCIA.md).

No suba registros de pacientes, nombres, fechas de nacimiento ni capturas que los muestren. Use los archivos de `datos_sinteticos` siempre que el error se pueda repetir con ellos.

## Proponer un cambio

1. Cree una rama a partir de `main`.
2. Si corrige un error, añada una prueba que falle antes del cambio.
3. Ejecute `python -m pytest -q` y `python -m pyflakes efanalyzer tools tests`.
4. Abra un pull request y explique el motivo.

Los cambios en la detección o en la delimitación alteran valores medidos. Deben indicar con qué datos se evaluaron y qué resultados cambian.
