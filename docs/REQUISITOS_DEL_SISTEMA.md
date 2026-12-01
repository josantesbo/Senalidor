# Requisitos del sistema

| Elemento | Requisito | Base |
|---|---|---|
| Sistema operativo | Windows 11 de 64 bits | único sistema probado (build 26300) |
| Windows 10 x64 (1809 o posterior) | admitido; no probado en un equipo con Windows 10 | Qt 6.12 y Python 3.11 lo admiten |
| Windows 7, 8 y 8.1; 32 bits | no admitidos | decisión del laboratorio (N04): Windows 10 en adelante; ver `COMPATIBILIDAD_WINDOWS.md` |
| Procesador | x64 | probado en Intel Core i5-1335U |
| Memoria | sin mínimo medido | probado con 7,7 GB; 1 h a 1 kHz y 3 canales usó unos 40 MB adicionales al importar a disco y unos 250 MB en memoria |
| Disco para el programa | unos 250 MB | 461 archivos, 238 MB |
| Disco para datos | proyecto ≈ 8 bytes por muestra y canal; la caché de proyectos grandes hasta 20 GB (configurable) | |
| Pantalla | 1366 × 768 o más | probado a 1536 × 864 lógicos con escalado del 125 % |
| Software adicional | ninguno | no requiere Python, LabChart ni conexión a Internet |
| Permisos | usuario normal | instalación por usuario, sin administrador |

No se ha probado en otro equipo. El ejecutable no está firmado digitalmente: Windows SmartScreen puede advertir la primera vez.
