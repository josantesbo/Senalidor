"""Lectura por tramos y robustez ante líneas no reconocidas."""
import numpy as np
import pytest

from efanalyzer.io import importers as I


def test_muchas_lineas_no_reconocidas_no_cortan_la_lectura(tmp_path):
    lines = ["Interval=\t0.001 s", "ChannelTitle=\tA"]
    for i in range(300):
        lines.append(f"{i / 1000:.3f}\t{i}")
        if i % 3 == 0:
            lines.append("texto intercalado que no es dato")
    p = tmp_path / "ruidoso.txt"
    p.write_text("\n".join(lines), encoding="utf-8")
    raw = I.read_table(str(p))
    assert raw.blocks[0].data.shape[0] == 300  # antes se dejaba de leer tras 50 avisos
    assert sum(w.startswith("Línea no reconocida") for w in raw.warnings) == 50
    assert "100 líneas no reconocidas" in raw.warnings[-1]


def test_tramos_pequenos_equivalen_a_lectura_completa(tmp_path, monkeypatch):
    lines = ["Interval=\t0.001 s", "ChannelTitle=\tA\tB"]
    for i in range(1000):
        row = f"{i / 1000:.3f}\t{i}\t{-i}"
        if i == 7:
            row = f"{i / 1000:.3f}\t\t{-i}"  # celda vacía: fuerza la ruta lenta en ese tramo
        if i in (5, 523):
            row += f"\t#* com{i}"
        lines.append(row)
    p = tmp_path / "tramos.txt"
    p.write_text("\n".join(lines), encoding="utf-8")
    ref = I.read_table(str(p))
    monkeypatch.setattr(I, "CHUNK_ROWS", 64)
    raw = I.read_table(str(p))
    a, b = ref.blocks[0].data, raw.blocks[0].data
    assert a.shape == b.shape == (1000, 3)
    assert np.array_equal(np.isnan(a), np.isnan(b)) and np.allclose(np.nan_to_num(a), np.nan_to_num(b))
    assert [c[0] for c in raw.blocks[0].comments] == [5, 523]
    assert np.isnan(b[7, 1])


def test_cp1252(tmp_path):
    p = tmp_path / "ansi.txt"
    p.write_bytes("Tiempo;Señal (µV)\n0;1,5\n0,001;2,5\n0,002;3,5\n".encode("cp1252"))
    raw = I.read_table(str(p))
    spec = I.suggest_spec(raw)
    assert spec["channels"][0]["name"] == "Señal" and spec["channels"][0]["unit"] == "µV"
    assert spec["fs"] == pytest.approx(1000.0)


def test_progreso_y_cancelacion(tmp_path):
    import threading
    p = tmp_path / "largo.txt"
    with open(p, "w", encoding="utf-8") as f:
        f.write("Interval=\t0.001 s\nChannelTitle=\tA\n")
        for i in range(120000):
            f.write(f"{i / 1000:.3f}\t{i % 97}\n")
    vals = []
    raw = I.read_table(str(p), progress=vals.append)
    assert raw.blocks[0].data.shape[0] == 120000
    assert vals and all(0 <= v < 1 for v in vals) and vals == sorted(vals)
    ev = threading.Event()
    ev.set()
    with pytest.raises(I.ImportCancelled):
        I.read_table(str(p), cancel=ev)
