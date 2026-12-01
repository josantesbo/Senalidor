# Especificación de PyInstaller para Señalidor (modo carpeta, sin consola).
# Uso: tools\construir_ejecutable.ps1   (el destino no debe estar en OneDrive)
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # noqa: F821 (SPECPATH lo define PyInstaller)

# Módulos de Qt que la aplicación no usa: se excluyen para reducir tamaño.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtMultimedia",
    "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtNetworkAuth", "PySide6.QtLocation",
    "tkinter", "matplotlib", "pytest", "pyflakes", "PyQt5", "PyQt6",
]

DOCS = ["MANUAL_DE_USUARIO.md", "LIMITACIONES.md", "SEÑALIDOR_METODOLOGIA.md", "SEÑALIDOR_VALIDACION.md"]
datas = [(os.path.join(ROOT, "docs", d), "docs") for d in DOCS if os.path.exists(os.path.join(ROOT, "docs", d))]
# S100: guías de Ayuda (gui/help_page.GUIDES)
datas += [(os.path.join(ROOT, "docs", "guias"), os.path.join("docs", "guias")),
          (os.path.join(ROOT, "docs", "img"), os.path.join("docs", "img")),
          (os.path.join(ROOT, "efanalyzer", "resources"), os.path.join("efanalyzer", "resources")),
          (os.path.join(ROOT, "LICENCIAS_TERCEROS.md"), ".")]

a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "efanalyzer_launch.py")],  # noqa: F821
    pathex=[ROOT],
    datas=datas,
    hiddenimports=["scipy.signal", "scipy.special", "scipy.optimize", "scipy.stats", "openpyxl", "PySide6.QtSvg"],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="Senalidor", console=False,
    icon=os.path.join(SPECPATH, "senalidor.ico"),  # noqa: F821
    version=os.path.join(SPECPATH, "version_info.txt"),  # noqa: F821
)
coll = COLLECT(exe, a.binaries, a.datas, name="Senalidor")  # noqa: F821
