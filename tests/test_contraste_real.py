"""Lógica de tools/contraste_labchart_real.py con exportaciones SIMULADAS en formato LabChart
(los datos reales no se guardan en el repositorio)."""
import os
import sys

import numpy as np
import pytest

from efanalyzer.dsp.transforms import integral, lsq_slope

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))


def write_export(path, k0, n, dt, title, unit, values, stamp="09/10/2025 10:53:44.146456", comment=None):
    lines = [f"Interval=\t{dt:g} s", f"ExcelDateTime=\t4.59394539831e+004\t{stamp}", "TimeFormat=\tStartOfBlock",
             "DateFormat=\t", f"ChannelTitle=\t{title}", f"Range=\t100.00 {unit}"]
    for i in range(n):
        row = f"{(k0 + i) * dt:.4f}\t{values[i]:.2f}"
        if comment and i == n - 4:
            row += f"\t#* {comment}"
        lines.append(row)
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))


@pytest.fixture
def carpeta(tmp_path):
    fs, dt = 10000.0, 1e-4
    t = np.arange(400) * dt
    x = -11 + 30 * np.exp(-0.5 * ((t - 0.02) / 0.0008) ** 2) - 12 * np.exp(-0.5 * ((t - 0.0235) / 0.0009) ** 2)
    d = lsq_slope(x, fs, 3)
    g = integral(x, fs, rule="rectangulo", reset="cada_ciclo")
    base = "R1 sintetico"
    write_export(tmp_path / f"{base} amplitud 0.01s.txt", 13106404 + 150, 94, dt, "Canal 1", "mV", x[150:244])
    write_export(tmp_path / f"{base} desp.txt", 13106404 + 146, 107, dt, "Canal 2", "mV/s", d[146:253], comment="1.5ms 20v")
    write_export(tmp_path / f"{base} der.txt", 13106404 + 149, 103, dt, "Canal 3", "mV.s", g[149:252])
    write_export(tmp_path / f"{base} der copia.txt", 13106404 + 149, 103, dt, "Canal 3", "mV.s", g[149:252])
    # registro de OTRA fecha con el mismo prefijo: no debe agruparse
    write_export(tmp_path / f"{base} ampl.txt", 13106404 + 150, 94, dt, "Canal 1", "mV", x[150:244],
                 stamp="20/02/2026 10:12:42.677775")
    return tmp_path


def test_herramienta_contraste(carpeta, tmp_path):
    import contraste_labchart_real as C
    out = tmp_path / "salida.md"
    res = C.main(str(carpeta), str(out))
    txt = out.read_text(encoding="utf-8")
    d = res["derivada"]["R1 sintetico"]
    w3 = next(r for r in d if r["ventana"] == 3)
    assert w3["estado"].startswith("concordante") and w3["desfase"] == 0
    assert all(r["estado"] == "discrepante" for r in d if r["ventana"] >= 7)
    rect = next(r for r in res["integral"]["R1 sintetico"] if r["regla"] == "rectangulo")
    assert rect["estado"].startswith("concordante") and rect["reinicio_detectado"]
    # el registro de otra fecha queda en un grupo aparte (los nombres no deciden el emparejamiento)
    assert "- **R1 sintetico** (2025-10-09" in txt
    assert "- **R1 sintetico ampl** (2026-02-20" in txt
    # el duplicado byte a byte se cuenta una vez y se informa
    assert "R1 sintetico der.txt" in txt and len(res["integral"]) == 1
