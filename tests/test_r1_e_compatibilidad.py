"""R1-E: protección de la interpretación entre versiones (versión mínima declarada y aviso al abrir un proyecto de
una versión posterior). Solo datos SINTÉTICOS."""
import json
import zipfile

import numpy as np
import pytest

from efanalyzer.core import scope as S
from efanalyzer.core.model import Channel, Project, Recording


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _project(excluded=False):
    recs = [Recording(f"r{k}", f"SINTETICO_{k}", 1000.0, 0.0, [Channel(f"c{k}", "ECG", "mV", np.zeros(50), "ecg")])
            for k in (1, 2)]
    p = Project(name="compat", recordings=recs)
    if excluded:
        S.set_excluded(p.results, "r1", True)
    return p


def _manifest(path):
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("manifest.json"))


def _rewrite_manifest(path, **changes):
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    man = json.loads(items["manifest.json"])
    man.update(changes)
    items["manifest.json"] = json.dumps(man).encode()
    with zipfile.ZipFile(path, "w") as z:
        for n, d in items.items():
            z.writestr(n, d)


def test_version_minima_solo_con_exclusiones(tmp_path):
    from efanalyzer.io.project_io import save_project
    a = save_project(_project(excluded=True), str(tmp_path / "con.efproj"))
    b = save_project(_project(excluded=False), str(tmp_path / "sin.efproj"))
    assert _manifest(a)["requiere_version_minima"]["version"] == "0.9.0a1"
    assert "requiere_version_minima" not in _manifest(b)


@pytest.mark.parametrize("changes,expect", [
    ({"app_version": "9.9.9"}, "posterior a esta versión"),
    ({"requiere_version_minima": {"version": "9.0.0", "motivo": "prueba"}}, "requiere la versión 9.0.0"),
    ({"app_version": "0.8.0a2"}, None),
    # S100 (validación del instalador 1.0.0-rc1): el proyecto de demostración que acompaña al programa se guardó con
    # «0.2.0.dev0» (versión de desarrollo, PEP 440) y al abrirlo salía «versión no reconocida… trabaje sobre una
    # copia», aunque es ANTERIOR. Una versión de desarrollo antigua no avisa; una posterior sí; un texto sin versión,
    # también (ledger S100 n.º 41)
    ({"app_version": "0.2.0.dev0"}, None),
    ({"app_version": "9.9.9.dev0"}, "posterior a esta versión"),
    ({"app_version": "basura"}, "no reconocida"),
])
def test_aviso_al_abrir_segun_la_version(app, tmp_path, monkeypatch, changes, expect):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io.project_io import save_project
    path = save_project(_project(), str(tmp_path / "p.efproj"))
    _rewrite_manifest(path, **changes)
    w = MainWindow()
    try:
        w.open_project(path)
        avisos = [e for e in w.project.log if e.action == "aviso_version_proyecto"]
        if expect is None:
            assert not avisos
        else:
            assert avisos and expect in avisos[-1].details["texto"]
        assert not w.project.dirty  # el aviso no inventa cambios sin guardar
    finally:
        w.project.dirty = False
        w.close()
