# Preguntas frecuentes

**¿Puedo usar los resultados en una tesis o un artículo?**
Sí, como resultados de un análisis que usted revisó. Cite la versión del programa (está en cada exportación y en el informe), los criterios usados (hoja «Diccionario» y configuración de cada análisis) y el estado de cada medida. La mayoría de las funciones solo se han verificado con señales sintéticas; vea `MATRIZ_VALIDACION_N02.md`.

**¿Por qué no se abre mi archivo .adicht?**
Es un formato propietario de ADInstruments y no hay en el equipo una biblioteca de lectura verificada. Exporte el registro desde LabChart como texto.

**¿Los resultados coinciden con LabChart?**
La derivada por mínimos cuadrados (ventana 3) y la integral por rectángulos coincidieron con los canales calculados de LabChart en dos registros. Las demás medidas no se han comparado con una referencia, porque no se sabe con qué selección y criterio se midieron las hojas del laboratorio.

**¿Por qué la pendiente máxima no se llama «velocidad de despolarización»?**
En una señal extracelular la forma no permite asegurar qué proceso celular produce cada fase. Si su protocolo usa esos nombres, actívelos en Editar > «Nomenclatura de las mediciones».

**¿Por qué tantas celdas amarillas en el ECG?**
P, QRS y T asistidos usan criterios desarrollados para ECG humano. En rata no están validados, así que siempre quedan pendientes de revisión. Revise los marcadores o fíjelos sobre el latido promedio.

**¿Qué fórmula de QTc uso para rata?**
Ninguna está verificada para rata. El programa no corrige por defecto; si su protocolo pide una, elíjala y cítela.

**¿Puedo filtrar la señal antes de medir?**
Sí, creando un canal filtrado. Tenga en cuenta que el filtro cambia amplitudes, latencias, duraciones y áreas; el programa avisa si el rango cambia más de un 10 %. Compare con el original.

**¿Cómo quito un evento que es un artefacto?**
Clic derecho en su fila > «Excluir de los resúmenes…» con el motivo. No se borra: queda registrado y se puede volver a incluir.

**¿Por qué la estadística no da valores p?**
Los eventos o latidos de un mismo animal no son observaciones independientes. El programa resume por animal (n = animales) y deja la inferencia a un análisis que conozca el diseño experimental.

**¿Qué hace el programa con mis datos?**
Nada fuera del equipo: no se conecta a Internet. Los archivos de origen se leen sin modificarlos.

**Windows dice que el programa no es seguro.**
El ejecutable no está firmado digitalmente. Compruebe que la huella del paquete coincide con `SHA256SUMS.txt` (`verificar_instalacion.ps1`) y elija «Más información» > «Ejecutar de todas formas».

**El programa va lento con registros de horas.**
Guarde el proyecto y vuelva a abrirlo: con más de 512 MB de datos se abre con acceso parcial desde disco. Los filtros de fase cero se calculan en memoria; prefiera aplicarlos a tramos o a registros más cortos.
