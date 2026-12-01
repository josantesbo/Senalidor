# Señalidor 1.0.0: notas de la versión

Versión de investigación y laboratorio (Research/Laboratory Release). Software de investigación: no es un dispositivo
médico ni una herramienta de diagnóstico clínico, y no está validado clínicamente.

## Novedades

- **Exportar lo que se elige.** Ctrl+E: registro actual, registros seleccionados o todos, por identificador interno;
  canales, módulos y periodo; resumen previo («Se exportarán N registros, M canales y K módulos») y vista previa.
  Excel científico (RESUMEN, REGISTROS, ECG, HRV, PRESION_ARTERIAL, EVOCADOS, MULTICANAL, CALIDAD_SEÑAL,
  ANOTACIONES, COMPARACION, METADATOS, BITACORA y LEYENDA), CSV, informes completo y breve en PDF y HTML, señales y
  texto para LabChart.
- **Tabla de resultados legible:** grupos de columnas, vistas, columnas fijas, unidades en el encabezado, decimales
  por tipo de medida, ayuda por celda y una columna de estado con seis códigos (AUT, REV, COR, N/E, REQ, N/D).
- **Calidad del ECG** por ventana y por registro, confianza por latido y control de resultados: un ECG malo se
  reconoce como malo y no entrega números sin evidencia.
- **Presión arterial** pulso a pulso en humano, rata y ratón (PAS, PAD, PAM, PP, FC de pulso, tiempos, dP/dt y área),
  con unidad comprobada y tipo arterial o ventricular.
- **Comparación manual frente a Señalidor** por registro y por sujeto, con Bland y Altman.
- **Diez espacios de trabajo** (Datos, Señal, ECG, Presión, Evocados, Multicanal, Resultados, Comparación,
  Exportación y Ayuda) con Ctrl+1 a Ctrl+0, panel multicanal, guías de ayuda y nueva identidad visual.
- Ejemplos sintéticos nuevos (ECG de ratón y presión de las tres especies) con solución conocida.

## Correcciones

- La exportación de texto escribía mediciones de registros excluidos y sin `registro_id`.
- El nombre propuesto al exportar era el del primer archivo importado, no el del registro exportado.
- Un error inesperado mostraba el rastreo técnico; ahora un mensaje comprensible (el detalle va a `errores.log`).
- Dos columnas con el mismo nombre en un archivo importado mezclaban resultados; ahora se renombran con aviso.
- El proyecto de demostración que acompaña al programa mostraba al abrirlo «versión no reconocida… trabaje sobre una
  copia», aunque es de una versión anterior.
- Con escalas de Windows altas la barra de espacios escondía los últimos; ahora, si no caben con su nombre, se ven
  como iconos (el nombre aparece al pasar el ratón). El aviso de proyectos recientes se ajusta al ancho.

## Cálculos

Sin cambios en detección de R, delimitación, RR, FC, intervalos, QTc, HRV, umbrales NNx, filtros ni evocados: el
libro de mediciones y el informe del proyecto de regresión coinciden celda a celda con la versión piloto P02-R1. El
control de calidad, activado por defecto, deja vacíos (con su motivo) los valores de tramos sin evidencia; se puede
desactivar en el menú Análisis. La presión arterial es nueva.

## Limitaciones principales

Sin validación con registros del laboratorio; inicio de P con ruido (A4) abierto; detector con umbral global;
actualizaciones desactivadas; programa sin firma Authenticode; Windows 10 (1809 o posterior) y 11 de 64 bits. Lista
completa: `LIMITACIONES.md`.

## Instalar o actualizar

El instalador se instala por usuario, sin permisos de administrador, y actualiza encima de la versión piloto
conservando proyectos y configuración. Compruebe antes su huella SHA-256 (`01_INSTALADOR/VERIFICAR_INTEGRIDAD.txt`).
