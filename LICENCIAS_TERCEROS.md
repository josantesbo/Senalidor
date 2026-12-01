# Componentes de terceros

Señalidor usa las siguientes bibliotecas. El ejecutable de Windows las incluye sin modificar, como bibliotecas dinámicas o módulos separados.

| Componente | Versión fijada | Licencia | Origen |
|---|---|---|---|
| Python | 3.11.9 | PSF License | https://www.python.org |
| PySide6 / Qt for Python (Qt 6) | 6.12.0 | LGPL v3 (GPL v2/v3 y comercial también disponibles) | https://www.qt.io/qt-for-python |
| pyqtgraph | 0.14.0 | MIT | https://www.pyqtgraph.org |
| NumPy | 2.4.6 | BSD-3-Clause | https://numpy.org |
| SciPy | 1.17.1 | BSD-3-Clause | https://scipy.org |
| openpyxl | 3.1.5 | MIT | https://openpyxl.readthedocs.io |
| PyInstaller (solo para construir) | 6.22.3 | GPL v2 o posterior con excepción para el cargador, que permite distribuir programas construidos con él | https://pyinstaller.org |
| pytest, pyflakes (solo desarrollo) | 9.1.1, 4.0.3 | MIT | https://pytest.org, https://github.com/PyCQA/pyflakes |

LGPL v3 de Qt/PySide6: las bibliotecas de Qt se distribuyen como archivos DLL independientes en la carpeta del programa y pueden sustituirse por otras versiones compatibles. El texto de la licencia está en https://www.gnu.org/licenses/lgpl-3.0.html y el código fuente de Qt en https://download.qt.io.

Los textos completos de las licencias de cada paquete están en sus metadatos de instalación (carpetas `*.dist-info`).

Iconos y símbolo: diseño original del proyecto (`efanalyzer/resources/*.svg` y `efanalyzer/gui/icons.py`); no proceden de colecciones de terceros.

Herramientas de construcción no incluidas en el programa: Inno Setup (jrsoftware.org, licencia propia de Inno Setup; revise sus condiciones antes de cualquier uso comercial), usado solo para generar el instalador.

No se incluye ningún componente de ADInstruments.
