# Actualizaciones

## Cómo será para el usuario

Ayuda → Buscar actualizaciones → «Actualización disponible: versión, cambios» → Descargar → la firma y la huella se
comprueban → Instalar (con su confirmación) → Señalidor se cierra y el instalador sustituye el programa → al abrir de
nuevo, los proyectos y la configuración siguen ahí (viven en carpetas del usuario que el instalador no toca). Si algo
sale mal, se reinstala la versión anterior verificada que queda guardada.

## Estado en 1.0

**El servicio está desactivado**: esta versión no lleva claves públicas de producción, así que el menú dice
«Actualizaciones (desactivadas en esta versión)». Activarlo requiere acciones externas que el programa no puede hacer
por sí solo (informe de alojamiento del paquete de entrega, carpeta 07_RELEASE):

1. generar el par de claves de firma del canal «laboratorio» en un equipo de confianza y guardar la clave privada
   fuera del repositorio;
2. elegir y preparar el alojamiento HTTPS (por ejemplo, GitHub Releases de un repositorio del laboratorio);
3. compilar una versión con la clave pública integrada y publicar el manifiesto firmado.

## Qué comprueba el programa antes de instalar

Manifiesto firmado (ECDSA P-256 con la criptografía de Windows), canal correcto, versión mayor que la instalada (no se
vuelve a una anterior sin pedirlo), secuencia y caducidad del manifiesto, HTTPS (sin redirecciones a otro servidor),
nombre de archivo esperado, tamaño y SHA-256 del instalador al terminar la descarga y otra vez justo antes de
ejecutarlo. Una descarga interrumpida se reanuda; un paquete manipulado se borra y no se ejecuta. Nada se instala sin
consentimiento. Estas comprobaciones tienen 30 pruebas automáticas (U01, R1).
