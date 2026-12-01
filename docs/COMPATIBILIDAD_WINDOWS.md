# Compatibilidad con Windows 7, 8, 8.1, 10 y 11

Evaluación de N04 (5 de noviembre de 2026). **Ninguna de estas conclusiones se probó en Windows 7, 8 ni 8.1.** El equipo de desarrollo es Windows 11 x64 y no hay máquinas virtuales de esos sistemas. Lo que sigue es un análisis de dependencias, no una certificación.

## Estado de la edición actual (0.4.0b1 / N04)

| Componente | Versión fijada | Requisito de sistema |
|---|---|---|
| Python | 3.11.9 | Windows 8.1 o posterior por política de CPython; Python 3.8 fue la última versión con Windows 7 |
| PySide6 / Qt | 6.12.0 | Qt 6 solo da soporte oficial a Windows 10 (1809+) y 11, x86_64 (y ARM64) |
| NumPy | 2.4.6 | Python ≥ 3.11 en esta versión |
| SciPy | 1.17.1 | Python ≥ 3.11 en esta versión |
| pyqtgraph | 0.14.0 | Qt 6 / PySide6 |
| openpyxl | 3.1.5 | Python puro |
| PyInstaller | 6.22.3 | genera un ejecutable para el sistema de la máquina de construcción |

**Conclusión:** la edición moderna funciona en **Windows 10 (1809 o posterior) y Windows 11 de 64 bits**. Allí se construyó y se probó el instalador en N03. No funciona en Windows 7 ni en 8/8.1 (Qt 6 no los admite) ni en sistemas de 32 bits (Qt 6 no publica binarios x86 para Windows).

## Estado de soporte de los sistemas

- Windows 7: sin soporte de Microsoft desde el 14-ene-2020 (ESU de pago hasta enero de 2023).
- Windows 8.1: sin soporte desde el 10-ene-2023. Windows 8 se retiró antes, en 2016.
- Windows 10: soporte ordinario terminado el 14-oct-2025; las actualizaciones de seguridad extendidas (ESU) para consumidores llegan a octubre de 2026.
- Windows 11: con soporte.

Windows 7, 8 y 8.1 no reciben parches de seguridad. No deben usarse para datos humanos identificables ni conectados a la red del laboratorio sin aislamiento.

## ¿Es viable una edición heredada?

### Lo que ya favorece la separación

- El núcleo científico (`efanalyzer/analysis`, `dsp`, `io`, `core`, `synthetic`) no importa Qt. La única excepción es `io/report.py`, que imprime el PDF con Qt. La prueba `tests/test_n04_compat.py` mantiene esa separación.
- El código del núcleo pasa una comprobación de sintaxis de Python 3.8 (`ast.parse(..., feature_version=(3, 8))`). No usa funciones exclusivas de NumPy 2 ni de Python 3.9 en adelante (como `removeprefix` o `zip(strict=)`). Las anotaciones de tipos modernas van con `from __future__ import annotations`.

### Lo que haría falta

| Pieza | Edición heredada posible | Coste y riesgo |
|---|---|---|
| Python | 3.8.10 (último instalador para Windows 7; sin parches desde octubre de 2024) | intérprete sin soporte de seguridad |
| NumPy / SciPy | NumPy 1.24.x y SciPy 1.10.x, últimas con ruedas para 3.8 | sin parches; resultados numéricos a verificar contra la edición moderna |
| Interfaz | Qt 5.15 (PySide2 o PyQt5): 5.15 es la última rama con Windows 7 | **adaptación** de unas 10 000 líneas de interfaz (enums, `exec`, señales, pyqtgraph 0.13); doble mantenimiento |
| pyqtgraph | 0.13.x con Qt 5 | ramas antiguas |
| Ejecutable | PyInstaller 5.x con Python 3.8 | construir en una máquina o VM con Windows 7 |
| 32 bits | Python 3.8 x86 + Qt 5 x86 | memoria de 2–4 GB: registros largos (1 h, 3 canales) al límite |

### Alternativa de menor coste: núcleo sin interfaz

Se puede construir una herramienta de línea de órdenes para Python 3.8 con solo el núcleo (importar, analizar por lotes, exportar XLSX/CSV), sin Qt. Daría a un equipo antiguo los resultados numéricos, pero no la revisión visual ni la corrección de marcadores. Requiere sustituir `io/report.py` por un informe solo HTML y fijar dependencias antiguas en un entorno aparte.

## Decisión de N04

**Decisión del investigador (5-nov-2026): basta con Windows 10 en adelante.** Señalidor se distribuye solo para Windows 10 (1809 o posterior) y Windows 11 de 64 bits. La edición heredada queda descartada. Los puntos 2 a 4 y la lista de pruebas de abajo se conservan solo como referencia, por si la necesidad cambia.

1. La **edición moderna sigue siendo la principal**: Windows 10 (1809+) y 11, x64. No se rebaja ninguna dependencia.
2. **No se construye una edición heredada en esta ventana.** Sin un Windows 7 u 8.1 donde ejecutarla, no se podría afirmar que funciona. Además, la interfaz exigiría una migración a Qt 5 que compite con P1–P4.
3. Se deja preparado lo que no compromete la edición moderna: el núcleo sin Qt y compatible en sintaxis con 3.8, vigilado por pruebas.
4. Si el laboratorio necesita Windows 7/8.1, el siguiente paso recomendado es la **herramienta de línea de órdenes sobre Python 3.8**, probada en una VM aislada del sistema correspondiente, con datos sintéticos o anonimizados.

## Lo que hay que probar antes de afirmar compatibilidad

- [ ] VM Windows 7 SP1 x64 y x86 con Python 3.8.10 de python.org; instalar las dependencias fijadas antiguas; ejecutar las pruebas del núcleo.
- [ ] VM Windows 8.1 x64, igual.
- [ ] Comparar bit a bit (o con tolerancia documentada) los resultados de `tools/verificacion_sintetica.py` entre la edición moderna y la heredada.
- [ ] Construir y probar el ejecutable en la VM: arranque, memoria con un registro de 1 h, exportación.

## Fuentes

- Qt 6.8, plataformas admitidas: https://doc.qt.io/qt-6.8/supported-platforms.html y https://doc.qt.io/qt-6.8/windows.html
- Ciclo de vida de Python (3.8, última con Windows 7): https://endoflife.date/Python
- Ciclo de vida de Windows: páginas de Microsoft Lifecycle (Windows 7, 8.1, 10). Las fechas se tomaron de los avisos públicos de fin de soporte; conviene confirmarlas antes de citarlas.

## Señalidor 1.0.0 (S100, 20 de noviembre de 2026)

Comprobado de nuevo con los componentes de la compilación de 1.0.0: Python 3.11.9, PySide6 6.12.0 (Qt 6.12.0),
NumPy 2.4.6, SciPy 1.17.1, pyqtgraph 0.14.0, openpyxl 3.1.5, PyInstaller 6.22.3 e Inno Setup 7.

| Sistema | Estado en 1.0.0 | Motivo |
|---|---|---|
| Windows 7 | **No funciona** | CPython 3.9 y posteriores no admiten Windows 7, y Qt 6 tampoco |
| Windows 8.1 | **No funciona** | Qt 6 no admite Windows 8.1 |
| Windows 10 (1809 o posterior, 64 bits) | Admitido por los componentes; **no probado** en esta versión | Qt 6.12 admite Windows 10 1809 o posterior; es la última versión de Qt que lo admitirá |
| Windows 11 (64 bits) | Admitido y probado en el equipo de desarrollo: actualización sobre P02-R1, ciclo completo, desinstalación y escalas de 100 a 175 % | |

El instalador lleva `MinVersion=10.0`: en Windows 7 u 8.1 se niega a instalar con un mensaje de Inno Setup, en vez de
instalar un programa que no arrancaría. Mantener Windows 7 exigiría una edición aparte con Python 3.8 y Qt 5, sin
parches de seguridad (sección «¿Es viable una edición heredada?» de arriba; el investigador la descartó el 5 de
noviembre de 2026); no forma parte de 1.0.0.

Para versiones futuras: las versiones de Qt posteriores a la 6.12 dejarán de admitir Windows 10, así que una
actualización de Qt obligaría a exigir Windows 11.
