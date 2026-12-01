"""Exportaciones de texto con perfiles: precisión, separadores, codificación, cancelación sin truncar."""
import csv
import os

import numpy as np
import pytest

from efanalyzer.io import text_export as T


@pytest.mark.parametrize("prof", sorted(T.PROFILES))
def test_mediciones_por_perfil(tmp_path, prof):
    p = T.PROFILES[prof]
    path = str(tmp_path / ("m" + p["ext"]))
    rows = [[1, 0.1234567890123456, "=SUMA(A1)", None], [2, -3.5e-9, "a;b,c", float("nan")]]
    n = T.write_rows(path, ["n", "valor (mV)", "etiqueta", "nada"], rows, prof, {"perfil": prof}, digits=17)
    assert n == 2 and not os.path.exists(path + ".part")
    with open(path, encoding=p["encoding"], newline="") as f:
        data = [r for r in csv.reader(f, delimiter=p["sep"]) if r and not r[0].startswith("# ")]
    assert data[0][1] == "valor (mV)"
    v = float(data[1][1].replace(",", ".")) if p["decimal"] == "," else float(data[1][1])
    assert v == 0.1234567890123456  # sin redondeo destructivo
    assert data[1][2] == "'=SUMA(A1)" and data[2][2] == "a;b,c" and data[1][3] == "" and data[2][3] == "NaN"


def test_perfil_invalido():
    with pytest.raises(ValueError):
        T.check_profile({"sep": ",", "decimal": ",", "encoding": "utf-8"})
    with pytest.raises(LookupError):
        T.check_profile({"sep": ";", "decimal": ",", "encoding": "no-existe"})


def test_senales_por_tramos_igual_que_de_una_vez(tmp_path):
    fs = 1000.0
    n = 123_457
    t = 10.0 + np.arange(n) / fs
    rng = np.random.default_rng(0)
    cols = {"A": rng.normal(size=n), "B": np.where(np.arange(n) % 1000 == 0, np.nan, rng.normal(size=n))}
    a = str(tmp_path / "a.txt")
    b = str(tmp_path / "b.txt")
    calls = []
    assert T.write_signals(a, t, cols, {"A": "mV", "B": "V"}, "tab_es", chunk=10_000,
                           progress=lambda d, tot: calls.append(d)) == n
    T.write_signals(b, t, cols, {"A": "mV", "B": "V"}, "tab_es", chunk=10 ** 9)
    assert open(a, encoding="utf-8").read() == open(b, encoding="utf-8").read()
    assert calls[-1] == n and len(calls) == 13
    assert T.read_back_rows(a, "tab_es") == n
    with open(a, encoding="utf-8") as f:
        f.readline()
        first = f.readline().rstrip("\n").split("\t")
    assert first[0] == "10" and float(first[1].replace(",", ".")) == pytest.approx(cols["A"][0], rel=1e-9)
    assert "NaN" in open(a, encoding="utf-8").read().split("\n")[1]


def test_cancelar_no_deja_archivo_truncado_ni_toca_el_existente(tmp_path):
    n = 100_000
    t = np.arange(n) / 1000.0
    path = str(tmp_path / "s.txt")
    with open(path, "w") as f:
        f.write("anterior")
    k = {"i": 0}

    def cancel():
        k["i"] += 1
        return k["i"] >= 3
    with pytest.raises(T.ExportCancelled):
        T.write_signals(path, t, {"A": np.zeros(n)}, {}, "tab", chunk=10_000, cancel=cancel)
    assert open(path).read() == "anterior" and not os.path.exists(path + ".part")


def test_codificacion_que_no_admite_un_caracter(tmp_path):
    path = str(tmp_path / "x.txt")
    # N06: un símbolo sin equivalente detiene la exportación sin dejar archivo
    with pytest.raises(T.ExportEncodingError):
        T.write_rows(path, ["☃ basal"], [[1.0]], "tab_ansi")
    assert not os.path.exists(path) and not os.path.exists(path + ".part")
    # N06: uno con equivalente que conserva el significado se sustituye y se lista en la cabecera
    T.write_rows(path, ["σ basal"], [[1.0]], "tab_ansi")
    txt = open(path, encoding="cp1252").read()
    assert "sigma basal" in txt and "U+03C3" in txt
    os.remove(path)
    T.write_rows(path, ["µV basal"], [[1.0]], "tab_ansi")  # µ sí existe en Windows-1252
    assert open(path, encoding="cp1252").read().startswith("µV basal")


def test_longitudes_distintas():
    with pytest.raises(ValueError):
        T.write_signals("nada.txt", np.arange(10.0), {"A": np.zeros(9)}, {}, "tab")
