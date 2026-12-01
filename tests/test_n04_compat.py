"""N04: el núcleo científico se mantiene separado de Qt y con sintaxis de Python 3.8 (base de una posible
edición heredada; ver docs/COMPATIBILIDAD_WINDOWS.md). No prueba compatibilidad con Windows 7."""
import ast
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1] / "efanalyzer"
CORE = ("analysis", "dsp", "io", "core", "synthetic")
QT_ALLOWED = {"io/report.py"}  # imprime el PDF con Qt; la edición heredada usaría solo HTML


def _core_files():
    for d in CORE:
        yield from sorted((ROOT / d).glob("*.py"))


def test_nucleo_sin_qt():
    for p in _core_files():
        rel = p.relative_to(ROOT).as_posix()
        if rel in QT_ALLOWED:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                     [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for n in names:
                assert not n.startswith(("PySide", "PyQt", "pyqtgraph")), f"{rel} importa {n}"
                assert ".gui" not in n and not n.startswith("gui"), f"{rel} importa la interfaz ({n})"


def test_nucleo_con_sintaxis_de_python_38():
    for p in _core_files():
        ast.parse(p.read_text(encoding="utf-8"), feature_version=(3, 8))


def test_importar_el_nucleo_no_carga_qt():
    code = ("import sys; import efanalyzer.analysis.ecg, efanalyzer.analysis.evoked, efanalyzer.analysis.auto, "
            "efanalyzer.io.importers, efanalyzer.io.export, efanalyzer.io.xlsx_export; "
            "print([m for m in sys.modules if m.startswith(('PySide6', 'pyqtgraph'))])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT.parent, check=True)
    assert out.stdout.strip() == "[]", out.stdout
