"""Importación de texto directa a disco y derivados por bloques desde la caché (N02)."""
import os
import threading

import numpy as np
import pytest

from efanalyzer.core.compute import DerivedCache, is_mapped
from efanalyzer.core.model import DerivedChannel, Operation, Project, new_id
from efanalyzer.io import importers as I
from efanalyzer.io import project_io as P
from efanalyzer.synthetic.generators import write_labchart_txt


def _txt(tmp_path, n=50_000, fs=1000.0, blocks=1, nan_at=(), extra=""):
    t = np.arange(n) / fs
    a = np.sin(2 * np.pi * 5 * t)
    b = np.cos(2 * np.pi * 0.5 * t) * 0.3
    p = tmp_path / "SINTETICO_largo.txt"
    write_labchart_txt(str(p), t, {"A": a, "B": b}, {"A": "mV", "B": "mV"}, fs)
    lines = p.read_text(encoding="utf-8").splitlines()
    head = [ln for ln in lines if "=" in ln.split("\t")[0]]
    data = [ln for ln in lines if ln not in head]
    for i in nan_at:
        parts = data[i].split("\t")
        parts[1] = ""
        data[i] = "\t".join(parts)
    out = list(head)
    per = len(data) // blocks
    for k in range(blocks):
        if k:
            out += head  # nuevo bloque LabChart
        chunk = data[k * per:(k + 1) * per if k < blocks - 1 else len(data)]
        if k == 0 and extra:
            chunk = chunk[:10] + [extra] + chunk[10:]
        out += chunk
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("blocks", [1, 3])
def test_disco_igual_que_memoria(tmp_path, blocks):
    path = _txt(tmp_path, blocks=blocks, nan_at=(5, 49_999 // 2), extra="#* comentario de prueba")
    cache = tmp_path / "cache"
    mem = I.read_table(path, to_disk=False)
    dsk = I.read_table(path, to_disk=True, disk_dir=str(cache))
    assert len(mem.blocks) == len(dsk.blocks) == blocks
    assert mem.column_names == dsk.column_names and mem.metadata == dsk.metadata
    for bm, bd in zip(mem.blocks, dsk.blocks):
        assert isinstance(bd.data, np.memmap) and not bd.data.flags.writeable
        np.testing.assert_array_equal(np.asarray(bd.data), bm.data)
        assert bm.comments == bd.comments
    rm = I.build_recordings(mem, I.suggest_spec(mem))
    rd = I.build_recordings(dsk, I.suggest_spec(dsk))
    assert I.suggest_spec(mem) == I.suggest_spec(dsk)
    for a, b in zip(rm, rd):
        assert a.t0 == b.t0 and a.fs == b.fs
        for ca, cb in zip(a.channels, b.channels):
            assert is_mapped(cb.data) and not cb.data.flags.writeable  # sin copia en memoria
            assert ca.sha256 == cb.sha256
        wa = [w for w in a.source.warnings]
        wb = [w for w in b.source.warnings if "directa a disco" not in w]
        assert wa == wb
    assert any("directa a disco" in w for w in dsk.warnings)


def test_disco_guardar_y_reabrir(tmp_path):
    path = _txt(tmp_path, n=20_000)
    raw = I.read_table(path, to_disk=True, disk_dir=str(tmp_path / "cache"))
    recs = I.build_recordings(raw, I.suggest_spec(raw))
    pr = Project(name="disco")
    pr.recordings += recs
    out = P.save_project(pr, str(tmp_path / "p.efproj"))
    q = P.load_project(out)
    for a, b in zip(pr.recordings[0].channels, q.recordings[0].channels):
        np.testing.assert_array_equal(np.asarray(a.data), np.asarray(b.data))


def test_disco_cancelacion_y_espacio(tmp_path, monkeypatch):
    path = _txt(tmp_path, n=120_000)
    cache = tmp_path / "cache"
    ev = threading.Event()

    def prog(f):
        if f > 0.3:
            ev.set()
    with pytest.raises(I.ImportCancelled):
        I.read_table(path, to_disk=True, disk_dir=str(cache), progress=prog, cancel=ev)
    assert os.listdir(cache) == []
    import collections
    import shutil
    Usage = collections.namedtuple("Usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(1, 1, 1000))
    with pytest.raises(I.ImportErrorEF, match="Espacio insuficiente"):
        I.read_table(path, to_disk=True, disk_dir=str(cache))
    assert os.listdir(cache) == []


def test_disco_automatico_por_tamano(tmp_path, monkeypatch):
    path = _txt(tmp_path, n=5_000)
    monkeypatch.setenv("EF_DISCO_UMBRAL_MB", "0.01")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    raw = I.read_table(path)
    assert isinstance(raw.blocks[0].data, np.memmap)
    monkeypatch.setenv("EF_DISCO_UMBRAL_MB", "1000")
    assert not isinstance(I.read_table(path).blocks[0].data, np.memmap)


def test_derivados_por_bloques_desde_canal_mapeado(tmp_path, monkeypatch):
    path = _txt(tmp_path, n=30_000)
    raw = I.read_table(path, to_disk=True, disk_dir=str(tmp_path / "imp"))
    rec = I.build_recordings(raw, I.suggest_spec(raw))[0]
    pr = Project(name="d")
    pr.recordings.append(rec)
    ch = rec.channels[0]
    ops = [Operation("derivada", {"method": "minimos_cuadrados", "window": 3}),
           Operation("integral", {"rule": "rectangulo", "reset": "cada_ciclo"})]
    d = DerivedChannel(new_id("der"), rec.id, ch.id, "d", ops)
    pr.derived.append(d)
    cache_dir = tmp_path / "der"
    mem = DerivedCache(str(cache_dir))
    monkeypatch.setenv("EF_BLOQUES_UMBRAL_MB", "1000")
    y_mem, u_mem = mem.get(pr, d)
    assert mem.last_mode[d.id] == "memoria"
    monkeypatch.setenv("EF_BLOQUES_UMBRAL_MB", "0")
    blk = DerivedCache(str(cache_dir))
    y_blk, u_blk = blk.get(pr, d)
    assert blk.last_mode[d.id] == "bloques" and is_mapped(y_blk) and u_blk == u_mem
    np.testing.assert_array_equal(np.asarray(y_blk), y_mem)
    again = DerivedCache(str(cache_dir))
    y2, _ = again.get(pr, d)
    assert again.last_mode[d.id] == "bloques (caché)"
    np.testing.assert_array_equal(np.asarray(y2), y_mem)
    # caché alterada: se detecta por la huella y se recalcula
    f = [p for p in os.listdir(cache_dir) if p.endswith(".npy")][0]
    del y_blk, y2
    again = blk = None
    with open(cache_dir / f, "r+b") as fh:
        fh.seek(-8, os.SEEK_END)
        fh.write(np.float64(12345.0).tobytes())
    third = DerivedCache(str(cache_dir))
    y3, _ = third.get(pr, d)
    assert third.last_mode[d.id] == "bloques"
    np.testing.assert_array_equal(np.asarray(y3), y_mem)
    # una cadena con filtro de fase cero sigue en memoria aunque el origen esté mapeado
    d2 = DerivedChannel(new_id("der"), rec.id, ch.id, "f", [Operation("pasabanda", {"low_hz": 1.0, "high_hz": 50.0})])
    pr.derived.append(d2)
    third.get(pr, d2)
    assert third.last_mode[d2.id] == "memoria"
