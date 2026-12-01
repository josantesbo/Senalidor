# Señalidor 1.0: lo que necesitas para empezar

Lo nuevo desde la versión piloto: eliges qué registros exportar (ya no sale todo junto), la tabla de resultados se
lee mejor (grupos de columnas, vistas y una columna de estado), el programa dice si un ECG es malo en vez de dar
números falsos, mide presión arterial y compara tus mediciones manuales con las suyas.

En 1.1.0 (incluye todo lo de 1.0.1):
- Al mover un marcador solo cambia su canal.
- Puedes exportar un **informe integrado** con el ECG completo, el latido y el pulso representativos, los resultados y
  tus correcciones (Archivo → «Informe integrado del estudio…»).
- Al elegir un latido, su **ficha** en el panel ECG muestra todas sus medidas y tiene «Marcar revisado». Solo ese latido
  lleva rótulos en la gráfica, así ya no se tapan.
- El espacio **Presión** muestra solo el canal de presión, con la tabla de pulsos más grande.
- **Atención si lees el Excel con tus propios programas:** cuatro columnas del ECG cambiaron de nombre
  («Marcadores copiados del promedio», «Confianza del latido», «Clase del latido» y «Calidad del tramo»). La clave
  interna sigue en la hoja «Diccionario».

## 1. Instalar

Ejecuta el instalador `Senalidor-<versión>-instalador-x64.exe` de la carpeta 01_INSTALADOR. Se instala solo para tu usuario, sin permisos de administrador. Si Windows
avisa de un programa desconocido (no está firmado digitalmente), comprueba la huella SHA-256 del paquete con la del
archivo `SHA256SUMS.txt` y elige «Ejecutar de todas formas». Tus proyectos de versiones anteriores siguen
funcionando.

## 2. Abrir un ejemplo

En **Datos** (Ctrl+1), «Datos sintéticos de demostración…» (o Archivo → «Generar datos sintéticos…») → elige una carpeta. Luego «Importar registro…»
(Ctrl+I) → por ejemplo `SINTETICO_ECG_rata_360lpm.txt`. La solución de cada ejemplo está en
`SINTETICO_soluciones.json`.

## 3. Elegir la especie

Botón derecho sobre el registro → «Metadatos experimentales…» → humano, rata o ratón. Siempre se ve arriba, en la
barra de contexto. Si la cambias después de analizar, los resultados quedan «INVALIDADO» hasta recalcular.

## 4. Elegir el registro

Haz clic en el registro en el árbol de la izquierda. La barra de contexto dice cuál está activo (nombre e ID). Las
tablas muestran solo ese registro. A la derecha de cada registro del árbol se ve cuántos latidos le quedan por
revisar.

## 5. Analizar

**ECG** (Ctrl+3) → «Detectar R» → «Calcular RR, FC e intervalos»; o Análisis → «Análisis automático del registro» (Ctrl+R). **Presión** (Ctrl+4) →
«Sugerir canal» → revisa la unidad → «Analizar presión».

## 6. Revisar la calidad

Arriba de los resultados del ECG aparece la calidad: Buena, Aceptable, Deficiente o No evaluable, con el motivo y qué
hacer (por ejemplo, «aplique el filtro notch»). Con Deficiente, mira los tramos señalados antes de usar promedios.

## 7. Revisar la tabla

Botón **Vista**: Estándar, Esencial, Intervalos, Detección y calidad, Revisión, Completa o Personalizada (la tuya). La columna **Estado** dice:
AUT (calculado, sin revisar), REV (revisado), COR (corregido a mano), N/E (no evaluable), REQ (revísalo) y N/D (no
existe). Una celda vacía es «sin valor», nunca cero. Pasa el ratón por encima de un valor para ver cómo se calculó.

## 8. Exportar

**Ctrl+E** → elige registro actual, registros seleccionados o todos → qué módulos y qué periodo → formato (Excel
científico, CSV, informe completo o breve, señales, texto para LabChart). Antes de exportar dice cuántos registros,
canales y módulos van a salir, y muestra una vista previa.

## 9. Comparar con tus mediciones

**Comparación** (Ctrl+8) → «Añadir todos los registros» → escribe tus valores en «Manual» (o «Plantilla CSV…» y
luego «Importar CSV…») → revisa la columna «Sujeto» → «Calcular concordancia». Cuenta el animal, no el latido.

Guía completa: Ayuda (Ctrl+0) → «Guía rápida (Isac)». Si algo falla: `PLANTILLA_INCIDENCIA.md`.
