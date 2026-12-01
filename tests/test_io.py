"""Pruebas de importación, proyecto y exportación (archivos SINTÉTICOS temporales)."""
import os

import numpy as np
import pytest

from efanalyzer.core.compute import DerivedCache
from efanalyzer.core.model import DerivedChannel, Marker, Operation, Project, Region, new_id
from efanalyzer.io import importers as I
from efanalyzer.io import project_io as P
from efanalyzer.io.export import export_measurements, flatten_rows, export_channels
from efanalyzer.synthetic.generators import biphasic_train, write_csv, write_labchart_txt


@pytest.fixture
def labchart_txt(tmp_path):
    fs = 4000.0
    t, y, stim, truth = biphasic_train(fs=fs, duration=1.0, event_times=(0.2, 0.6), amps_pos=(1, 2),
                                       amps_neg=(-1, -2))
    p = tmp_path / "SINTETICO_lc.txt"
    write_labchart_txt(str(p), t, {"Estimulo": stim, "Respuesta": y, "ECG": 0.1 * y},
                       {"Estimulo": "V", "Respuesta": "mV", "ECG": "mV"}, fs)
    return str(p), t, y, stim


def test_lectura_labchart(labchart_txt):
    p, t, y, stim = labchart_txt
    raw = I.read_table(p)
    assert raw.delimiter == "\t"
    assert raw.column_names == ["Tiempo", "Estimulo", "Respuesta", "ECG"]
    spec = I.suggest_spec(raw)
    assert spec["time_column"] == 0
    assert spec["fs"] == pytest.approx(4000.0)
    assert [c["unit"] for c in spec["channels"]] == ["V", "mV", "mV"]
    assert [c["role"] for c in spec["channels"]] == ["estimulo", "electrofisiologia", "ecg"]
    recs = I.build_recordings(raw, spec)
    assert len(recs) == 1
    r = recs[0]
    assert r.source.synthetic is True
    assert r.n_samples == t.size
    assert np.allclose(r.channels[1].data, y, rtol=1e-6, atol=1e-9)
    assert r.source.sha256 == I.file_sha256(p)


def test_originales_inmutables(labchart_txt):
    r = I.import_file(labchart_txt[0])[0]
    with pytest.raises(ValueError):
        r.channels[0].data[0] = 99.0


def test_importar_no_modifica_archivo(labchart_txt):
    p = labchart_txt[0]
    h0, m0 = I.file_sha256(p), os.path.getmtime(p)
    I.import_file(p)
    assert I.file_sha256(p) == h0 and os.path.getmtime(p) == m0


def test_csv_coma_decimal(tmp_path):
    t = np.arange(1000) / 1000.0
    y = np.sin(2 * np.pi * 5 * t)
    p = tmp_path / "x.csv"
    write_csv(str(p), t, {"Señal": y}, {"Señal": "µV"}, decimal_comma=True, sep=";")
    raw = I.read_table(str(p))
    assert raw.delimiter == ";" and raw.decimal == ","
    spec = I.suggest_spec(raw)
    assert spec["time_column"] == 0 and spec["fs"] == pytest.approx(1000.0)
    assert spec["channels"][0]["name"] == "Señal" and spec["channels"][0]["unit"] == "µV"
    r = I.build_recordings(raw, spec)[0]
    assert np.allclose(r.channels[0].data, y, atol=1e-7)


def test_txt_sin_encabezado_con_fs_manual(tmp_path):
    p = tmp_path / "plano.txt"
    data = np.column_stack([np.arange(10.0), np.arange(10.0) * 2])
    np.savetxt(p, data, delimiter=" ")
    raw = I.read_table(str(p))
    spec = I.suggest_spec(raw)
    assert spec["fs"] is None or spec["time_column"] == 0
    spec.update(time_column=None, fs=500.0,
                channels=[{"column": 0, "name": "A", "unit": "mV", "role": "otro"},
                          {"column": 1, "name": "B", "unit": "mV", "role": "otro"}])
    r = I.build_recordings(raw, spec)[0]
    assert r.fs == 500.0 and r.duration == pytest.approx(10 / 500.0)


def test_bloques_labchart_y_comentarios(tmp_path):
    p = tmp_path / "bloques.txt"
    lines = ["Interval=\t0.001 s", "ChannelTitle=\tA\tB", "Range=\t10 V\t2 mV"]
    lines += [f"{i / 1000:.3f}\t{i}\t{-i}" for i in range(5)]
    lines[-1] += "\t#* estimulo"
    lines += ["Interval=\t0.001 s", "ChannelTitle=\tA\tB", "Range=\t10 V\t2 mV"]
    lines += [f"{i / 1000:.3f}\t{i * 10}\t{-i}" for i in range(7)]
    p.write_text("\n".join(lines), encoding="utf-8")
    raw = I.read_table(str(p))
    assert len(raw.blocks) == 2
    assert raw.blocks[0].comments and "estimulo" in raw.blocks[0].comments[0][1]
    spec = I.suggest_spec(raw)
    assert [c["unit"] for c in spec["channels"]] == ["V", "mV"]
    recs = I.build_recordings(raw, spec)
    assert [r.n_samples for r in recs] == [5, 7]
    com = recs[0].source.metadata["comentarios"]
    assert com == [[0.004, "estimulo"]]
    from efanalyzer.core.model import Project
    mk = Project().comment_markers(recs[0])
    assert mk[0].kind == "nota" and mk[0].label == "estimulo" and mk[0].time == 0.004


def test_valores_faltantes_se_conservan_como_nan(tmp_path):
    p = tmp_path / "huecos.csv"
    p.write_text("t,a\n0,1\n0.001,\n0.002,3\n", encoding="utf-8")
    r = I.import_file(str(p))[0]
    assert np.isnan(r.channels[0].data[1])
    assert any("NaN" in w for w in r.source.warnings)


def test_xlsx(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Tiempo (s)", "EF (mV)", "ECG (mV)"])
    for i in range(200):
        ws.append([i / 1000, np.sin(i / 10), np.cos(i / 10)])
    p = tmp_path / "datos.xlsx"
    wb.save(p)
    raw = I.read_table(str(p))
    spec = I.suggest_spec(raw)
    assert spec["fs"] == pytest.approx(1000.0)
    assert [c["role"] for c in spec["channels"]] == ["electrofisiologia", "ecg"]
    r = I.build_recordings(raw, spec)[0]
    assert r.n_samples == 200


def test_adicht_mensaje_claro(tmp_path):
    p = tmp_path / "x.adicht"
    p.write_bytes(b"\x00" * 10)
    with pytest.raises(I.ImportErrorEF, match="adicht"):
        I.read_table(str(p))


def test_proyecto_ida_y_vuelta(labchart_txt, tmp_path):
    rec = I.import_file(labchart_txt[0])[0]
    pr = Project(name="Prueba")
    pr.add_recording(rec)
    ch = rec.channels[1]
    d = DerivedChannel(new_id("dv"), rec.id, ch.id, "Derivada", [Operation("derivada", {"method": "central"})])
    pr.add_derived(d)
    pr.markers.append(Marker(new_id("mk"), rec.id, 0.25, "pico_positivo", ch.id))
    pr.regions.append(Region(new_id("rg"), rec.id, 0.3, 0.1, "basal"))
    pr.results["evocados"] = {"filas": [{"a": 1}]}
    path = P.save_project(pr, str(tmp_path / "proy"))
    assert path.endswith(".efproj")
    q = P.load_project(path)
    assert q.name == "Prueba" and len(q.recordings) == 1
    assert np.array_equal(q.recordings[0].channels[1].data, ch.data)
    assert q.regions[0].t_start == pytest.approx(0.1)
    cache = DerivedCache()
    y1, u1 = cache.get(q, q.derived[0])
    assert u1 == "mV/s"
    assert np.allclose(y1, np.gradient(ch.data, 1 / rec.fs))
    assert q.recordings[0].source.sha256 == rec.source.sha256
    assert any(e.action == "crear_canal_derivado" for e in q.log)


def test_proyecto_corrupto_detectado(labchart_txt, tmp_path):
    import zipfile, json
    rec = I.import_file(labchart_txt[0])[0]
    pr = Project()
    pr.add_recording(rec)
    path = P.save_project(pr, str(tmp_path / "p.efproj"))
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    man = json.loads(items["manifest.json"])
    man["recordings"][0]["channels"][0]["sha256"] = "0" * 64
    items["manifest.json"] = json.dumps(man).encode()
    with zipfile.ZipFile(path, "w") as z:
        for n, b in items.items():
            z.writestr(n, b)
    with pytest.raises(P.ProjectFileError, match="Integridad"):
        P.load_project(path)


def test_exportacion_csv_xlsx(tmp_path):
    rows = [{"n": 1, "amp": {"valor": 1.5, "unidad": "mV", "estado": "automatica", "nota": ""}},
            {"n": 2, "amp": {"valor": None, "unidad": "mV", "estado": "no_disponible", "nota": "x"}}]
    h, data = flatten_rows(rows)
    assert h == ["n", "amp (mV)", "amp estado", "amp nota"]
    assert data[1][1] is None and data[1][2] == "no_disponible"
    out = export_measurements(str(tmp_path / "m.csv"), {"evocados": rows}, {"registro": "x"})
    txt = open(out[0], encoding="utf-8-sig").read()
    assert "no_disponible" in txt and "sintéticas" in txt
    out = export_measurements(str(tmp_path / "m.xlsx"), {"evocados": rows}, {"registro": "x"},
                              {"amp": {"media": 1.5, "de": None, "n": 1, "n_no_disponible": 1, "unidad": "mV"}})
    import openpyxl
    wb = openpyxl.load_workbook(out[0])
    # «n» tiene entrada en la nomenclatura: aparece la hoja Diccionario (N02); «amp» no, y no se inventa
    assert set(wb.sheetnames) == {"Procedencia", "evocados", "Resumen", "Diccionario"}
    dic = list(wb["Diccionario"].iter_rows(values_only=True))
    assert dic[0][0] == "clave" and [r[0] for r in dic[1:]] == ["n"]
    rows2 = [{"velocidad_despolarizacion": {"valor": 1.0, "unidad": "mV/s", "estado": "automatica", "nota": ""}}]
    out = export_measurements(str(tmp_path / "v.xlsx"), {"evocados": rows2}, {})
    dic = {r[0]: r for r in openpyxl.load_workbook(out[0])["Diccionario"].iter_rows(values_only=True)}
    assert dic["velocidad_despolarizacion"][1] == "Pendiente máx. de ascenso"
    assert "protocolo" in dic["velocidad_despolarizacion"][2]
    p = export_channels(str(tmp_path / "c.csv"), np.arange(3) / 10, {"a": np.ones(3)}, {"a": "mV"}, {"x": "y"})
    assert "Tiempo (s),a (mV)" in open(p, encoding="utf-8-sig").read()


def test_xlsx_varias_hojas(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "Notas"
    wb.active.append(["texto sin datos"])
    ws = wb.create_sheet("Datos")
    ws.append(["t", "x (mV)"])
    for i in range(50):
        ws.append([i / 100, float(i)])
    p = tmp_path / "h.xlsx"
    wb.save(p)
    assert I.xlsx_sheets(str(p)) == ["Notas", "Datos"]
    with pytest.raises(I.ImportErrorEF):
        I.read_table(str(p))  # primera hoja sin filas numéricas
    raw = I.read_table(str(p), "Datos")
    assert I.suggest_spec(raw)["fs"] == pytest.approx(100.0)


LABCHART_HEAD = ["Interval=\t0.0001 s", "ExcelDateTime=\t4.5123456789E+04\t10/22/2026 12:00:00.000000",
                 "TimeFormat=\tStartOfBlock", "DateFormat=\t", "ChannelTitle=\tChannel 1\tChannel 2\tChannel 3",
                 "Range=\t2.000 V\t500.0 mV\t10.00 mV", "UnitName=\tV\tmV\tmV",
                 "TopValue=\t2.000\t500.0\t10.00", "BottomValue=\t-2.000\t-500.0\t-10.00"]


def test_labchart_variante_completa_crlf(tmp_path):
    rows = [f"{i * 0.0001:.4f}\t{i * 0.001:.4f}\t{-i:.1f}\t{0.5:.2f}" for i in range(100)]
    rows[10] += "\t#1 Estimulo 1"
    rows[20] = f"{20 * 0.0001:.4f}\tNaN\t-20.0\t0.50"
    p = tmp_path / "lc_completo.txt"
    p.write_bytes("\r\n".join(LABCHART_HEAD + rows).encode("cp1252"))
    raw = I.read_table(str(p))
    assert raw.column_names == ["Tiempo", "Channel 1", "Channel 2", "Channel 3"]
    spec = I.suggest_spec(raw)
    assert spec["time_column"] == 0 and spec["fs"] == pytest.approx(10000.0)
    assert [c["unit"] for c in spec["channels"]] == ["V", "mV", "mV"]
    r = I.build_recordings(raw, spec)[0]
    assert r.n_samples == 100 and np.isnan(r.channels[0].data[20])
    assert r.source.metadata["comentarios"] == [[pytest.approx(0.001), "1 Estimulo 1"]]
    assert not any("no reconocida" in w for w in r.source.warnings)


def test_labchart_sin_columna_de_tiempo(tmp_path):
    rng = np.random.default_rng(0)
    rows = ["\t".join(f"{v:.5f}" for v in rng.normal(0, 1, 3)) for _ in range(50)]
    p = tmp_path / "lc_sin_tiempo.txt"
    p.write_text("\n".join(LABCHART_HEAD + rows), encoding="utf-8")
    raw = I.read_table(str(p))
    assert raw.column_names == ["Channel 1", "Channel 2", "Channel 3"]
    spec = I.suggest_spec(raw)
    assert spec["time_column"] is None and spec["fs"] == pytest.approx(10000.0)
    assert len(spec["channels"]) == 3
    r = I.build_recordings(raw, spec)[0]
    assert r.duration == pytest.approx(50 / 10000.0)


def test_utf16_con_bom(tmp_path):
    rows = [f"{i / 1000:.3f}\t{i}" for i in range(20)]
    p = tmp_path / "u16.txt"
    p.write_bytes("\n".join(["Interval=\t1 ms", "ChannelTitle=\tCanal µ"] + rows).encode("utf-16"))
    raw = I.read_table(str(p))
    spec = I.suggest_spec(raw)
    assert spec["fs"] == pytest.approx(1000.0)
    assert spec["channels"][0]["name"] == "Canal µ"


def test_csv_con_comillas(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text('"t","a (mV)"\n' + "".join(f'"{i / 1000}","{i * 2}"\n' for i in range(10)), encoding="utf-8")
    r = I.import_file(str(p))[0]
    assert r.fs == pytest.approx(1000.0) and r.channels[0].data[3] == 6.0 and r.channels[0].unit == "mV"
