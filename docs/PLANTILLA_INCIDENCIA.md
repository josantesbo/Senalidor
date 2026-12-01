# Plantilla de incidencia

Copie esta plantilla en un archivo nuevo por cada problema (por ejemplo, `INCIDENCIA_2026-11-20_rec_ab12.md`).

| Campo | Valor |
|---|---|
| Fecha | |
| Quién informa | |
| Versión | (Ayuda → Acerca de: versión y compilación) |
| Registro | (nombre e ID interno `rec_…` de la barra de contexto) |
| Especie | humano / rata / ratón |
| Canal | (nombre y unidad) |
| Módulo | ECG / HRV / calidad / presión / evocados / multicanal / exportación / informe / otro |
| Problema | (qué pasó, en una o dos frases) |
| Pasos para reproducirlo | 1. … 2. … 3. … |
| Resultado esperado | (valor, comportamiento o archivo esperado; si es una medición manual, cómo se midió) |
| Resultado obtenido | (valor, estado AUT/REV/COR/N/E/REQ/N/D, mensaje exacto) |
| Captura | (nombre del archivo de imagen) |
| Gravedad | **Crítica**: resultado incorrecto entregado como válido o datos mezclados entre registros · **Alta**: impide trabajar · **Media**: hay una forma de evitarlo · **Baja**: estética o redacción |
| Reproducibilidad | siempre / a veces / una vez |
| errores.log | (si hubo un error inesperado: las últimas líneas de `%APPDATA%\efanalyzer\errores.log`; no contienen rutas personales) |

Antes de enviar:

- No adjunte archivos originales con datos de personas ni el nombre real de sujetos. Si hace falta el proyecto, use
  la exportación o el informe **seudonimizados** (no es anonimización: revise nombres de canales y notas).
- Una captura con el nombre del registro está bien si ese nombre no identifica a nadie.
