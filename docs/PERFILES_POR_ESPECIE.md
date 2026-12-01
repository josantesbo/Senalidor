# Perfiles de ECG por especie: humano, rata y ratón

Documento de N04. Señalidor sigue siendo una herramienta de investigación: **no emite diagnósticos, no toma decisiones terapéuticas ni emite certificados**. Las mediciones de ECG humano requieren validación independiente antes de cualquier uso clínico.

## Selector de especie (panel ECG)

Arriba del panel ECG está **Especie y parámetros base** con tres opciones:

- Rata (opción por defecto, como en N03)
- Ratón
- ECG humano — investigación (adulto)

Al elegir una especie se cargan **todos** sus parámetros base:

- detección de R: banda, periodo refractario, refinamiento
- QRS: ventana de búsqueda, pendiente baja sostenida
- onda T: pasa bajos, búsqueda máxima tras el QRS, fracción máxima del RR
- onda P: media móvil, búsqueda antes del QRS, margen

La casilla **«Ajustar parámetros de la especie»** muestra esos valores para cambiarlos. Bajo el selector se indica cuántos parámetros difieren de la base y cuáles. «Restablecer los valores base de la especie» vuelve a la base.

- Cambiar de especie **no modifica resultados ya calculados**. Se aplica al pulsar «Detectar R» o «Calcular»; la barra de estado lo avisa.
- Los parámetros usados quedan en `config` del resultado y en la hoja «Parámetros» del XLSX. El resumen incluye `parametros_ajustados`, con la base y el valor usado de cada parámetro cambiado.
- La especie y los ajustes se guardan con el proyecto y en los perfiles de usuario.

### Valores base

| Parámetro | Humano | Rata | Ratón |
|---|---|---|---|
| Banda de detección de R (Hz) | 5–25 | 10–60 | 10–80 |
| Periodo refractario (ms) | 250 | 80 | 50 |
| Refinamiento de R, semiventana (ms) | 50 | 12 | 8 |
| QRS: ventana de búsqueda (ms) | 100 | 30 | 20 |
| QRS: pendiente baja sostenida (ms) | 8 | 2 | 1,5 |
| T: pasa bajos (Hz) | 30 | 100 | 120 |
| T: búsqueda máx. tras el QRS (ms) | 450 | 90 | 70 |
| T: fracción máx. del RR | 0,7 | 0,7 | 0,7 |
| P: media móvil (ms) | 8 | 2 | 1,5 |
| P: búsqueda antes del QRS (ms) | 250 | 50 | 40 |
| P: margen antes del QRS (ms) | 20 | 5 | 4 |

Son valores por defecto del programa, elegidos por escala temporal de cada especie. **No son ajustes óptimos ni están validados** con registros de ninguna especie. Las pruebas comprueban que rata y ratón tienen parámetros distintos.

## Perfiles integrados (Archivo › Perfiles de análisis)

Hay cinco perfiles: evocados, ECG de rata, ECG de ratón, ECG humano — investigación y exploratorio. Cada perfil de ECG lleva estos campos:

`nombre`, `especie`, `version` (2), `metodos` (R, QRS, T, P, TQ), `parametros_especie`, `unidades`, `referencias`, `limitaciones`, `estado_validacion` y `advertencias`.

El estado de validación de los tres es: *prueba sintética; sin validación experimental ni clínica en esta especie*.

## ECG humano — investigación

- Adultos. Los perfiles pediátricos quedan fuera hasta contar con metodología y referencias propias.
- Una o varias derivaciones, cada una con su nombre (panel Canales). Con una sola derivación los resultados son **de esa derivación**, no los globales de un ECG de 12 derivaciones. El programa no reconstruye ni sintetiza derivaciones que no se registraron.
- Mediciones: R, RR, FC, P (inicio), PR, segmento PR (con marcador P_fin), QRS, QT, QTc con la fórmula elegida, Tp–Te y TQ.
- **Intervalos de referencia**: no se aplican para clasificar valores. Los de adultos se definieron con ECG de 12 derivaciones en reposo, en ritmo sinusal y estratificados por edad y sexo, por ejemplo los umbrales de QTc de Rautaharju 2009. Las condiciones de un registro de investigación de una derivación no las cumplen. Las referencias están en el perfil para consulta.
- Datos personales: use identificadores anonimizados en nombres de archivo y metadatos. Todo se guarda en el equipo; el programa no envía señales ni metadatos a servicios externos.

### QTc

Fórmulas disponibles. Se elige una en el panel ECG y queda registrada en cada valor y en el resumen (`QTc_formula`):

| Fórmula | Expresión | Desarrollada en | Referencia |
|---|---|---|---|
| Bazett | QT / √RR(s) | humanos | Bazett HC, Heart 1920;7:353-370 |
| Fridericia | QT / ∛RR(s) | humanos | Fridericia LS, Acta Med Scand 1920;53:469-486 |
| Framingham | QT + 154 ms · (1 − RR(s)) | humanos (cohorte de Framingham) | Sagie A et al., Am J Cardiol 1992;70:797-801 |
| Hodges | QT + 1,75 ms · (FC − 60) | humanos | Hodges M et al., J Am Coll Cardiol 1983;1:694 (resumen) |
| Mitchell | QT / √(RR(ms)/100) | ratón | Mitchell GF et al., Am J Physiol 1998;274:H747-H751 |

**Fórmula por defecto** (decisión de N04, a petición del investigador):

- Humano: **Fridericia**. En los estudios de QT con fármacos (práctica de ICH E14) se considera la corrección fija más fiable, y Bazett sobrecorrige a frecuencias altas. Los organismos reguladores suelen pedir también Bazett para comparar: se elige en el panel ECG con un clic.
- Rata y ratón: ninguna. Mitchell se puede elegir en ratón.

Al elegir la especie se carga su fórmula por defecto. Si después se cambia, la elección se guarda con el proyecto y figura en cada valor.

Ninguna fórmula es universalmente óptima. Las cuatro humanas coinciden en RR = 1 s (60 lpm) y se separan lejos de ese valor. La nota de cada QTc añade avisos cuando:

- la fórmula se desarrolló en otra especie distinta de la elegida;
- en humano, la FC del latido está fuera de 60–100 lpm;
- el RR del latido es atípico (la corrección supone ritmo estable).

QTc es una medición corregida, no una interpretación clínica.

## Rata y ratón

- Perfiles separados, con parámetros base distintos (tabla anterior).
- Sin corrección de QT por defecto. Mitchell se ofrece para ratón, con la advertencia de que su validez se ha discutido.
- Morfología: onda J y T fusionada con el ST. En ratón el fin del QRS y el de T son difíciles de definir (Boukens 2014). Muchas veces QT, Tp–Te y TQ quedarán no disponibles o pendientes, y eso es lo esperado.
- No hay valores normativos en el programa: dependen de cepa, edad, anestesia, sujeción y derivación (Konopelski y Ufnal 2016).

## Referencias

- Kligfield P et al. Recommendations for the standardization and interpretation of the electrocardiogram. Part I. Circulation 2007;115:1306-1324.
- Rautaharju PM, Surawicz B, Gettes LS. AHA/ACCF/HRS Recommendations for the standardization and interpretation of the electrocardiogram. Part IV: the ST segment, T and U waves, and the QT interval. Circulation 2009;119:e241-e250 (PMID 19228821).
- Boukens BJ, Rivaud MR, Rentschler S, Coronel R. Misinterpretation of the mouse ECG: 'musing the waves of Mus musculus'. J Physiol 2014;592:4613-4626. doi:10.1113/jphysiol.2014.279380.
- Konopelski P, Ufnal M. Electrocardiography in rats: a comparison to human. Physiol Res 2016;65:717-725. doi:10.33549/physiolres.933270.
- Fórmulas de QTc: ver la tabla.

Pendiente: revisar las guías de la ESC y una base de ECG humano con anotaciones de especialistas, como las bases de PhysioNet con anotaciones de onda. Eso permitiría contrastar la delimitación asistida antes de cualquier afirmación de exactitud.
