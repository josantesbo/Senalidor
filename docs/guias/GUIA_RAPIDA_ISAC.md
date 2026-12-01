# Señalidor 1.0 · Guía rápida

Señalidor es software de investigación y laboratorio. No es un dispositivo médico ni sirve para diagnosticar.
Antes de usar un valor, mire la calidad de la señal y el estado de la medida.

## 1. Instalar

1. Compruebe la huella del instalador: en PowerShell, en la carpeta del instalador,
   `Get-FileHash .\<nombre del instalador>.exe -Algorithm SHA256`. Debe coincidir con `SHA256_INSTALADOR.txt`.
2. Doble clic en el instalador. Se instala solo para su usuario, sin permisos de administrador.
3. El instalador no está firmado: Windows puede mostrar «Windows protegió su PC». No desactive protecciones; si la
   política del equipo no permite seguir, consulte a informática.
4. Si ya tenía un piloto (0.9.0a3, 0.9.0a4 o 0.9.0a5), 1.0 se instala encima y conserva proyectos y configuración.

## 2. Abrir un ejemplo

Espacio **Datos** (Ctrl+1) → «Importar registro…» (Ctrl+I) y elija un archivo de la carpeta de ejemplos (todos son
sintéticos). En el diálogo revise nombre, unidad y función de cada columna y la frecuencia de muestreo.

## 3. Elegir la especie

Botón derecho sobre el registro en el árbol → «Metadatos experimentales…» → especie (humano, rata o ratón). La especie
cambia los parámetros de detección, los umbrales NNx (humano NN50 y NN20, rata NN5 y NN10, ratón NN5 y NN6) y qué
intervalos se pueden delimitar. Siempre está a la vista en la barra de contexto, sobre la gráfica.

## 4. Elegir el registro

Con varios registros abiertos, el registro activo se elige en la barra de herramientas («Registro:») o con un clic en
el árbol. Todo lo que ve (tabla, resumen, barra de contexto) es del registro y canal activos, nunca del primero que
importó.

## 5. Analizar

Ctrl+R hace el análisis automático. También puede ir al espacio **ECG** (Ctrl+3): «Detectar R» y luego
«Calcular RR, FC e intervalos». Para presión arterial, espacio **Presión** (Ctrl+4): «Sugerir canal», confirme la
unidad si el programa lo pide y «Analizar presión».

## 6. Revisar la calidad

La primera línea del resumen dice **CALIDAD: BUENA, ACEPTABLE, DEFICIENTE o NO EVALUABLE** y el motivo. La barra de
contexto también lo muestra. Si dice DEFICIENTE o NO EVALUABLE, lea el motivo antes de seguir: los latidos sin
evidencia no entregan valores (NO EVALUABLE) y los dudosos quedan como REQUIERE REVISIÓN.

## 7. Revisar la tabla

- Las columnas están agrupadas (Identificación, Detección, Intervalos, HRV, Calidad, Revisión). El botón **Vista**
  cambia qué columnas se ven (Estándar, Esencial, Intervalos…) y el tamaño de letra; no cambia los datos.
- La columna **Estado** resume la fila. En cada celda, un código pequeño indica REQ (requiere revisión), COR (corregido),
  REV (revisado), N/E (no evaluable) o N/D (no disponible). Un hueco nunca es un cero.
- Pase el cursor por una celda: dice qué es, cómo se calcula, de qué canal y latido, con qué método y por qué tiene ese
  estado. Doble clic va al latido en la gráfica.

## 8. Exportar

Ctrl+E abre «Exportar resultados»: elija **Registro actual**, **Registros seleccionados** o **Todos**; qué contenido
(ECG, HRV, calidad, presión…); y el formato (Excel científico, CSV, informe HTML o PDF). Antes de exportar dice
«Se exportarán N registros, M canales y K módulos de análisis». El nombre del archivo propuesto es el del registro
exportado.

## 9. Comparar con sus mediciones

Espacio **Comparación** (Ctrl+8): «Añadir el registro actual» o «Añadir todos los registros» para el parámetro elegido,
escriba su valor manual y pulse «Calcular concordancia». Diferencia = Señalidor − manual. Si un animal tiene varios
registros, cuenta como un solo sujeto.

## 10. Guardar

Ctrl+S guarda el proyecto (`.efproj`): registros, marcadores, correcciones y resultados. Exportar no sustituye a
guardar. Cada 5 minutos se guarda una copia de recuperación.

Si algo no cuadra (la tabla y la barra de contexto no coinciden, un valor raro, un error), no use esos valores y
anótelo en la plantilla de incidencias con una captura.
