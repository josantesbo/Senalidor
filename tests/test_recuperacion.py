"""Copias de recuperación y escritura protegida del proyecto (N02)."""
import os
import zipfile

import numpy as np
import pytest

from efanalyzer.core.model import Channel, Marker, Project, Recording, SourceInfo, new_id
from efanalyzer.io import project_io as P


def _project(n=5000):
    rng = np.random.default_rng(0)
    ch = Channel(new_id("ch"), "A", "mV", rng.normal(0, 1, n))
    rec = Recording(new_id("rec"), "r", 1000.0, 0.0, [ch], SourceInfo(path="x.txt", sha256="0"))
    return Project(name="p", recordings=[rec])


def test_copia_sin_duplicar_datos_y_recuperacion(tmp_path):
    p = _project()
    saved = P.save_project(p, str(tmp_path / "a.efproj"))
    p.markers.append(Marker(new_id("mk"), p.recordings[0].id, 1.25, "nota", None, "cambio sin guardar"))
    p.dirty = True
    rec_path = P.autosave(p, str(tmp_path / "rec"))
    assert p.path == saved and p.dirty  # la copia no cambia el estado del proyecto
    with zipfile.ZipFile(rec_path) as z:
        assert not [n for n in z.namelist() if n.startswith("originals/")]  # los datos están en el base
    assert os.path.getsize(rec_path) < os.path.getsize(saved) / 5
    info = P.list_recoveries(str(tmp_path / "rec"))
    assert len(info) == 1 and info[0]["base"] == saved and info[0]["nombre"] == "p"
    q = P.load_project(rec_path)
    assert q.path == saved and q.dirty
    assert [m.label for m in q.markers] == ["cambio sin guardar"]
    np.testing.assert_array_equal(q.recordings[0].channels[0].data, p.recordings[0].channels[0].data)
    assert q.log[-1].action == "recuperar_proyecto"


def test_registro_nuevo_tras_guardar_va_dentro_de_la_copia(tmp_path):
    p = _project()
    P.save_project(p, str(tmp_path / "a.efproj"))
    p.recordings.append(_project(300).recordings[0])
    rec_path = P.autosave(p, str(tmp_path / "rec"))
    with zipfile.ZipFile(rec_path) as z:
        orig = [n for n in z.namelist() if n.startswith("originals/")]
    assert len(orig) == 1 and p.recordings[1].id in orig[0]
    q = P.load_project(rec_path)
    assert len(q.recordings) == 2


def test_proyecto_sin_guardar_lleva_todos_los_datos(tmp_path):
    p = _project()
    rec_path = P.autosave(p, str(tmp_path / "rec"))
    q = P.load_project(rec_path)
    assert q.path is None and q.dirty
    np.testing.assert_array_equal(q.recordings[0].channels[0].data, p.recordings[0].channels[0].data)


def test_base_alterado_o_ausente(tmp_path):
    p = _project()
    saved = P.save_project(p, str(tmp_path / "a.efproj"))
    rec_path = P.autosave(p, str(tmp_path / "rec"))
    # sustituir el proyecto base por otro con datos distintos (mismos ids)
    p2 = _project()
    p2.recordings[0].id = p.recordings[0].id
    p2.recordings[0].channels[0].id = p.recordings[0].channels[0].id
    p2.recordings[0].channels[0] = Channel(p.recordings[0].channels[0].id, "A", "mV", np.zeros(5000))
    P.save_project(p2, saved)
    with pytest.raises(P.ProjectFileError, match="Integridad"):
        P.load_project(rec_path)
    os.remove(saved)
    with pytest.raises(P.ProjectFileError, match="proyecto base"):
        P.load_project(rec_path)


def test_escritura_interrumpida_no_toca_el_proyecto(tmp_path, monkeypatch):
    p = _project()
    saved = P.save_project(p, str(tmp_path / "a.efproj"))
    before = open(saved, "rb").read()

    def boom(*a, **k):
        raise OSError("disco lleno (simulado)")
    monkeypatch.setattr(P.np.lib.format, "write_array", boom)
    with pytest.raises(OSError):
        P.save_project(p, saved)
    assert open(saved, "rb").read() == before
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_descartar(tmp_path):
    p = _project()
    d = str(tmp_path / "rec")
    P.autosave(p, d)
    assert len(P.list_recoveries(d)) == 1
    P.discard_recovery(p, d)
    assert P.list_recoveries(d) == []
