"""Combinación de exportaciones de canales de un mismo registro (formato de LabChart, datos simulados)."""
import numpy as np
import pytest

from efanalyzer.io import importers as I


def write(path, k0, vals, dt=1e-4, title="Canal 1", unit="mV", stamp="09/10/2025 10:53:44.146456"):
    lines = [f"Interval=\t{dt:g} s", f"ExcelDateTime=\t4.59e+004\t{stamp}", "TimeFormat=\tStartOfBlock",
             "DateFormat=\t", f"ChannelTitle=\t{title}", f"Range=\t100.00 {unit}"]
    lines += [f"{(k0 + i) * dt:.4f}\t{v:.2f}" for i, v in enumerate(vals)]
    path.write_text("\r\n".join(lines), encoding="ascii")
    return str(path)


def test_combina_alineando_por_tiempo(tmp_path):
    a = write(tmp_path / "a.txt", 13106404, np.arange(10.0))
    b = write(tmp_path / "b.txt", 13106396, np.arange(20.0) * 100, title="Canal 2", unit="mV/s",
              stamp="09/10/2025 10:53:44.145657")
    recs = [I.import_file(a)[0], I.import_file(b)[0]]
    r = I.combine_recordings(recs)
    assert r.t0 == pytest.approx(1310.6396) and r.n_samples == 20
    c1, c2 = r.channels
    assert np.all(np.isnan(c1.data[:8])) and c1.data[8] == 0.0 and c1.data[17] == 9.0
    assert np.isnan(c1.data[18]) and c2.data[0] == 0.0 and c2.unit == "mV/s"
    assert r.source.format == "combinado" and len(r.source.metadata["exportaciones"]) == 2


def test_rechaza_otra_fecha_o_frecuencia(tmp_path):
    a = I.import_file(write(tmp_path / "a.txt", 100, np.zeros(5)))[0]
    otra = I.import_file(write(tmp_path / "b.txt", 100, np.zeros(5), title="Canal 2",
                               stamp="20/02/2026 10:12:42.677775"))[0]
    with pytest.raises(I.ImportErrorEF, match="diferencia"):
        I.combine_recordings([a, otra])
    fs4k = I.import_file(write(tmp_path / "c.txt", 100, np.zeros(5), dt=0.00025, title="Canal 3"))[0]
    with pytest.raises(I.ImportErrorEF, match="frecuencia"):
        I.combine_recordings([a, fs4k])
    mismo = I.import_file(write(tmp_path / "d.txt", 100, np.zeros(5)))[0]
    with pytest.raises(I.ImportErrorEF, match="mismo nombre"):
        I.combine_recordings([a, mismo])
