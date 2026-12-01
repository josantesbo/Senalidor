"""M03, fase 7: fiabilidad, privacidad del registro de errores y recuperación. Solo datos SINTÉTICOS."""


def test_registro_de_errores_sin_rutas_ni_nombres_de_archivos_de_datos():
    from efanalyzer.core.log_privacy import redact
    home = r"C:\Users\fulano"
    msg = ("Traceback (most recent call last):\n"
           r'  File "C:\Program Files\Senalidor\_internal\efanalyzer\io\importers.py", line 10, in import_file'
           "\nImportErrorEF: No se encontraron filas en "
           r"C:\Users\fulano\Documents\ECG Perez\PerezGomez Juan 2026.txt y D:/datos/Lopez Maria.csv "
           r"proyecto 'C:\Users\fulano\estudio_rata07.efproj' respaldo rata08_copia.bak")
    out = redact(msg, home)
    for leak in ("fulano", "PerezGomez", "Juan", "Perez", "rata07", "rata08", "Lopez", "Maria"):
        assert leak not in out, (leak, out)
    assert r"efanalyzer\io\importers.py" in out and "line 10" in out  # el diagnóstico se conserva
    assert "<archivo>.txt" in out and "<archivo>.efproj" in out and "<archivo>.bak" in out


def test_el_gancho_de_errores_usa_el_registro_seudonimizado():
    import inspect

    from efanalyzer import __main__ as M
    src = inspect.getsource(M)
    assert "redact(msg)" in src and "log_privacy" in src


# ------------------------------------------------------------------ proyectos dañados: siempre ProjectFileError
import io
import json
import zipfile

import numpy as np
import pytest

from efanalyzer.core.model import Channel, Project, Recording, SourceInfo, new_id
from efanalyzer.io import project_io as P


def _saved(tmp_path):
    ch = Channel(new_id("ch"), "A", "mV", np.random.default_rng(0).normal(0, 1, 4000))
    rec = Recording(new_id("rec"), "r", 1000.0, 0.0, [ch], SourceInfo(path="x.txt", sha256="0"))
    return P.save_project(Project(name="p", recordings=[rec]), str(tmp_path / "p.efproj"))


def _rewrite(src, dst, change):
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w") as zo:
        for it in zi.infolist():
            data = change(it.filename, zi.read(it.filename))
            if data is not None:
                zo.writestr(it.filename, data)
    return dst


@pytest.mark.parametrize("caso", ["truncado", "aleatorio", "vacio", "manifiesto_json_roto", "sin_manifiesto",
                                  "manifiesto_sin_claves", "canal_ausente", "npy_corrupto", "version_futura",
                                  "huella_alterada"])
def test_proyecto_danado_da_un_error_claro(tmp_path, caso):
    good = _saved(tmp_path)
    bad = str(tmp_path / f"{caso}.efproj")
    raw = open(good, "rb").read()
    if caso == "truncado":
        open(bad, "wb").write(raw[: len(raw) // 2])
    elif caso == "aleatorio":
        open(bad, "wb").write(np.random.default_rng(3).bytes(5000))
    elif caso == "vacio":
        open(bad, "wb").close()
    elif caso == "manifiesto_json_roto":
        _rewrite(good, bad, lambda n, d: d[:-10] if n == "manifest.json" else d)
    elif caso == "sin_manifiesto":
        _rewrite(good, bad, lambda n, d: None if n == "manifest.json" else d)
    elif caso == "manifiesto_sin_claves":
        _rewrite(good, bad, lambda n, d: json.dumps({"formato": "efanalyzer-proyecto", "format_version": 2}).encode()
                 if n == "manifest.json" else d)
    elif caso == "canal_ausente":
        _rewrite(good, bad, lambda n, d: None if n.endswith(".npy") else d)
    elif caso == "npy_corrupto":
        _rewrite(good, bad, lambda n, d: d[:40] if n.endswith(".npy") else d)
    elif caso == "version_futura":
        def ch(n, d):
            if n != "manifest.json":
                return d
            m = json.loads(d)
            m["format_version"] = 99
            return json.dumps(m).encode()
        _rewrite(good, bad, ch)
    elif caso == "huella_alterada":
        def ch(n, d):
            if not n.endswith(".npy"):
                return d
            a = np.lib.format.read_array(io.BytesIO(d))
            a = a.copy()
            a[10] += 1.0
            b = io.BytesIO()
            np.lib.format.write_array(b, a)
            return b.getvalue()
        _rewrite(good, bad, ch)
    with pytest.raises(P.ProjectFileError) as ei:
        P.load_project(bad, mmap_threshold=10 ** 12)
    assert str(ei.value)  # mensaje no vacío
    # el original intacto se sigue abriendo
    assert P.load_project(good).recordings[0].channels[0].data.size == 4000
