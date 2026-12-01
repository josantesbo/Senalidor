"""Formato de proyecto 2 (.npy sin comprimir por canal) y apertura mapeada desde caché."""
import io
import json
import os
import zipfile

import numpy as np
import pytest

from efanalyzer.core.model import Channel, Project, Recording, SourceInfo, new_id
from efanalyzer.io import project_io as P


def make_project(n=50_000):
    rng = np.random.default_rng(3)
    chans = [Channel(new_id("ch"), f"C{i}", "mV", rng.standard_normal(n), "electrofisiologia") for i in range(2)]
    rec = Recording(new_id("rec"), "r", 1000.0, 5.0, chans, SourceInfo(synthetic=True))
    pr = Project(name="v2")
    pr.add_recording(rec)
    return pr, rec


def test_estructura_formato_2(tmp_path):
    pr, rec = make_project()
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    with zipfile.ZipFile(path) as z:
        man = json.loads(z.read("manifest.json"))
        assert man["format_version"] == 2
        for c in rec.channels:
            info = z.getinfo(f"originals/{rec.id}/{c.id}.npy")
            assert info.compress_type == zipfile.ZIP_STORED
    q = P.load_project(path, mmap_threshold=10 ** 12)  # sin caché: en memoria
    assert not isinstance(q.recordings[0].channels[0].data, np.memmap)
    assert np.array_equal(q.recordings[0].channels[1].data, rec.channels[1].data)


def test_apertura_mapeada_y_guardado_sobre_el_mismo_archivo(tmp_path):
    pr, rec = make_project()
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    cache = tmp_path / "cache"
    q = P.load_project(path, mmap_threshold=0, cache_dir=str(cache))
    d = q.recordings[0].channels[0].data
    assert isinstance(d, np.memmap) and not d.flags.writeable
    assert np.array_equal(d, rec.channels[0].data)
    assert sorted(os.listdir(cache)) == sorted(f"{c.sha256}.npy" for c in rec.channels)
    with pytest.raises(ValueError):
        d[0] = 1.0  # solo lectura
    # guardar encima del archivo abierto mientras los canales están mapeados (Windows bloquea archivos mapeados)
    P.save_project(q, path)
    r = P.load_project(path, mmap_threshold=0, cache_dir=str(cache))
    assert np.array_equal(r.recordings[0].channels[1].data, rec.channels[1].data)


def test_cache_alterada_se_reconstruye(tmp_path):
    pr, rec = make_project(5000)
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    cache = tmp_path / "cache"
    P.load_project(path, mmap_threshold=0, cache_dir=str(cache))
    f = cache / f"{rec.channels[0].sha256}.npy"
    data = bytearray(f.read_bytes())
    data[-8:] = b"\x00" * 8  # altera el último valor
    f.write_bytes(bytes(data))
    q = P.load_project(path, mmap_threshold=0, cache_dir=str(cache))
    assert np.array_equal(q.recordings[0].channels[0].data, rec.channels[0].data)


def test_huella_falsa_se_rechaza_en_modo_mapeado(tmp_path):
    pr, rec = make_project(5000)
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
        infos = {i.filename: i.compress_type for i in z.infolist()}
    man = json.loads(items["manifest.json"])
    man["recordings"][0]["channels"][0]["sha256"] = "0" * 64
    items["manifest.json"] = json.dumps(man).encode()
    with zipfile.ZipFile(path, "w") as z:
        for n, b in items.items():
            z.writestr(n, b, compress_type=infos[n])
    with pytest.raises(P.ProjectFileError, match="Integridad"):
        P.load_project(path, mmap_threshold=0, cache_dir=str(tmp_path / "cache"))


def test_compatibilidad_formato_1(tmp_path):
    pr, rec = make_project(1000)
    man = {"formato": "efanalyzer-proyecto", "format_version": 1, "name": "viejo",
           "recordings": [{"id": rec.id, "name": "r", "fs": 1000.0, "t0": 5.0,
                           "channels": [c.meta() for c in rec.channels], "source": {}}],
           "derived": [], "markers": [], "regions": [], "results": {}, "log": []}
    buf = io.BytesIO()
    np.savez(buf, **{c.id: c.data for c in rec.channels})
    path = tmp_path / "viejo.efproj"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"originals/{rec.id}.npz", buf.getvalue())
        z.writestr("manifest.json", json.dumps(man))
    q = P.load_project(str(path), mmap_threshold=0)  # el formato 1 nunca se mapea
    assert np.array_equal(q.recordings[0].channels[0].data, rec.channels[0].data)
    assert q.recordings[0].experiment["tipo_respuesta"] == "no_determinada"


def test_huella_por_tramos_igual_a_completa():
    from efanalyzer.core.model import array_sha256
    import hashlib
    a = np.random.default_rng(1).standard_normal(3_000_001)
    assert array_sha256(a, chunk=1000) == hashlib.sha256(a.tobytes()).hexdigest()


def test_cache_con_limite_borra_lo_mas_antiguo_y_conserva_el_proyecto_abierto(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    viejos = []
    for i in range(3):  # tres archivos ajenos de 1 MB, del más antiguo al más reciente
        f = cache / f"{i:064x}.npy"
        f.write_bytes(b"\0" * 2 ** 20)
        os.utime(f, (1000 + i, 1000 + i))
        viejos.append(f)
    (cache / "huerfano.npy.123.tmp").write_bytes(b"x")
    pr, rec = make_project()
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    os.environ["EF_CACHE_MAX_GB"] = str(2.5 / 1024)  # 2.5 MB
    try:
        q = P.load_project(path, mmap_threshold=0, cache_dir=str(cache))
    finally:
        del os.environ["EF_CACHE_MAX_GB"]
    quedan = set(os.listdir(cache))
    assert {f"{c.sha256}.npy" for c in rec.channels} <= quedan  # los del proyecto abierto no se tocan
    assert viejos[0].name not in quedan and viejos[2].name in quedan
    assert not any(n.endswith(".tmp") for n in quedan)
    assert any(e.action == "limpiar_cache" for e in q.log)
    assert np.array_equal(q.recordings[0].channels[0].data, rec.channels[0].data)
    # un límite de cero solo conserva lo protegido o en uso
    r = P.prune_cache(str(cache), 0, keep={c.sha256 for c in rec.channels})
    assert set(os.listdir(cache)) == {f"{c.sha256}.npy" for c in rec.channels} and r["total_final"] > 0
