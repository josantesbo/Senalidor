# Interoperabilidad con LabChart (estado en N03, 26-oct-2026)

Tres vías distintas. Señalidor no se presenta como integración nativa: hoy solo importa y exporta texto.

| Vía | Estado | Comprobado |
|---|---|---|
| A. Leer `.adicht` con el Simple Data File SDK de ADInstruments | no disponible en este equipo | el SDK no está instalado |
| B. Interactuar con LabChart 7 instalado (COM) | interfaz registrada; sin prototipo | registro de Windows, sin ejecutar LabChart |
| C. Intercambio por texto (TXT de LabChart) | importación contrastada; exportación sin probar en LabChart | importación con registros reales; ida y vuelta en Señalidor |

## A. Simple Data File SDK

Según la página de ADInstruments «Can I read raw data from recorded LabChart data files in another company's software?» (consultada el 26-oct-2026): el SDK es una DLL de Windows para leer los datos registrados de `.adicht` y `.adidat`, con interfaz C y una interfaz COM de tablas virtuales (sin IDispatch); se instala con LabChart desde archivos `.msi` de la carpeta «LabChart8 Extras»; LabChart 8.0.7 y posteriores traen versiones de 32 y 64 bits, y 8.0.6 y anteriores solo de 32 bits. Los canales calculados no se guardan en el archivo y no se pueden leer. La página no indica las condiciones de licencia ni si se leen los comentarios.

En este equipo hay LabChart 7.3.8 (32 bits) en `C:\Program Files (x86)\ADInstruments\LabChart7`, sin carpeta Extras ni el SDK. Señalidor es de 64 bits: necesitaría la DLL de 64 bits (LabChart ≥ 8.0.7) o un proceso auxiliar de 32 bits. En N02 una sonda de solo lectura no encontró las muestras en claro dentro del `.adicht` (correlación máxima ≈ 0,59 con la exportación TXT); no se hizo ingeniería inversa ni se hará.

Para avanzar hace falta: (1) el instalador del SDK obtenido de ADInstruments o de una instalación de LabChart 8 con licencia del laboratorio; (2) confirmar sus condiciones de uso y redistribución (Señalidor no la incluiría en su instalador: el usuario la instalaría aparte); (3) leer con ella el `.adicht` real de N02 y compararlo con su exportación TXT (`tools/comparar_ida_vuelta_labchart.py` sirve para ello: muestras, fs, t0, unidades, valores, polaridad y comentarios). Los canales calculados de LabChart habría que reconstruirlos con las operaciones de Señalidor a partir de sus parámetros.

## B. LabChart 7 instalado (COM)

El registro de Windows tiene las clases `ADIChart.Application`, `ADIChart.Document`, `ADIChart.ChartData`, `ADIChart.Selection`, `ADIChart.Services` y `ADIChart.Settings` (servidor local `LabChart7.exe`, biblioteca de tipos `{FC155B23-0BC4-11d2-B325-008048C36FE8}` «ADInstruments LabChart 1.0 Type Library», incrustada en el ejecutable). Es la interfaz que usan las macros y los ejemplos `LabChart8Scripts` de ADInstruments, que están escritos para LabChart 8: no se ha comprobado qué métodos existen en la 7.3.8.

`tools/inspeccionar_com_labchart.ps1` lista los objetos y métodos leyendo la biblioteca de tipos como datos (no ejecuta LabChart). En esta sesión el entorno de desarrollo no permitió ejecutarlo; puede hacerlo el investigador:

```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\inspeccionar_com_labchart.ps1 -Out labchart_com.txt
```

Si la interfaz permite abrir un documento y leer las muestras de un canal, un prototipo opcional de solo lectura podría importar `.adicht` a través de LabChart. Reglas para ese prototipo: abrir los documentos en modo lectura, no grabar, no controlar el estimulador ni el hardware, no modificar ni guardar documentos abiertos, y validar contra la exportación TXT antes de usarlo.

## C. Texto

- Importación de TXT de LabChart 7 (metadatos, bloques, comentarios): contrastada con registros reales de N01-B y N02.
- Exportación «texto tipo LabChart» (`Interval=`, `ChannelTitle=`, `UnitName=`, tiempo desde el inicio del bloque, comentarios `#*`): se reimporta en Señalidor sin pérdidas (`test_ida_vuelta.py`). No se ha abierto en LabChart 7: falta la prueba manual descrita en `MANUAL_DE_USUARIO.md` §12. Hasta hacerla, no se afirma que LabChart la acepte.
- Canales con distinta frecuencia: el texto tipo LabChart lleva un único `Interval=`; Señalidor solo exporta juntos canales de un mismo registro (misma fs) y no remuestrea para exportar.
- Un TXT no equivale a un `.adicht` y no se puede insertar en uno existente. Señalidor no escribe `.adicht`.
