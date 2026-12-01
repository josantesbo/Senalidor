# Recuperación de proyectos y datos

## Si el programa se cerró sin guardar

Al volver a abrir Señalidor aparece «Se encontró una copia de recuperación del proyecto…» con la fecha de la copia y la ruta del proyecto.

- «Abrir la copia» carga el proyecto tal como estaba en la última copia (hasta 5 minutos antes del cierre). Queda marcado con cambios sin guardar y, si tenía ruta, al guardar se escribe sobre el proyecto original (el anterior queda como `.bak`).
- «Descartarla» la borra.
- «Decidir más tarde» la deja para el próximo inicio.

Las copias están en `%LOCALAPPDATA%\efanalyzer\recuperacion`. Si el proyecto ya estaba guardado, la copia no repite los datos de los canales: los lee del proyecto original y comprueba su huella. Por eso no debe mover, borrar ni editar el proyecto original antes de recuperar; si lo hizo, la copia no se puede abrir y el programa dice por qué.

## Si un proyecto no abre

| Mensaje | Qué hacer |
|---|---|
| «Integridad comprometida» | Un canal no coincide con su huella. Abra el `.bak` que está junto al proyecto (renómbrelo a `.efproj`) o la copia de recuperación. |
| «No es un proyecto válido» | El archivo está dañado o incompleto. Use el `.bak`. |
| «creado con una versión más reciente» | Actualice Señalidor. |
| «Falta el canal … proyecto base» | La copia de recuperación necesita el proyecto original, que se movió o se borró. Devuélvalo a su ruta. |

El guardado escribe primero en un archivo temporal y lo reemplaza al final. Si se interrumpe (corte de luz, disco lleno), el proyecto anterior queda intacto; los `.tmp` huérfanos se borran solos al iniciar el programa.

## Caché

`%LOCALAPPDATA%\efanalyzer\cache` guarda copias de trabajo de los canales de proyectos grandes y de los cálculos por bloques. Se puede vaciar sin perder nada (Archivo > «Vaciar caché de datos de proyectos grandes») con el programa cerrado o sin proyectos grandes abiertos: se reconstruye al abrir el proyecto. Una copia de caché alterada se detecta por su huella y se vuelve a generar.

## Configuración

Si la interfaz quedó en un estado extraño (paneles cerrados, disposición rota): Espacios > «Restablecer la disposición de este espacio». Para volver a la configuración inicial, cierre el programa y borre `%APPDATA%\efanalyzer\efanalyzer.ini`; los perfiles de usuario (`perfiles\`) y los proyectos no se afectan.

## Archivos de origen

Señalidor nunca modifica los archivos TXT, CSV o XLSX importados. Si se pierde un proyecto, los datos se pueden volver a importar desde el archivo de origen; su huella SHA-256 está en el informe y en la exportación de mediciones para comprobar que es el mismo.
