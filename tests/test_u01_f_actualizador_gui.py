"""U01 (GF): sin configuración autorizada, «Buscar actualizaciones» solo informa; no hay red ni instalación."""
import pytest


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_actualizaciones_desactivadas_por_defecto(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from PySide6 import QtWidgets
    from efanalyzer.gui import updates as U
    from efanalyzer.gui.main_window import MainWindow
    shown = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    monkeypatch.setattr(U.C, "check", lambda *a, **k: pytest.fail("no debía consultar la red"))
    w = MainWindow()
    try:
        assert U.load_config() is None
        assert w.check_updates() is None
        assert shown and "no están configuradas" in shown[0]
    finally:
        w.project.dirty = False
        w.close()
