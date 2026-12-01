"""S100 (S13, S15, S17): datos malos (sección 50 de la misión), duplicar registros sin mezclar resultados y
mensajes de error comprensibles. Archivos SINTÉTICOS creados aquí."""
import numpy as np
import pytest

CASES = {
    "vacio.txt": (b"", "rechaza"),
    "corrupto.txt": (bytes(range(256)) * 20, "rechaza"),
    "solo_encabezado.csv": (b"Tiempo,ECG\n", "rechaza"),
    "sin_frecuencia.csv": (b"ECG\n0.1\n0.2\n0.3\n0.4\n0.5\n", "rechaza"),
    "tiempos_inconsistentes.csv": (b"Tiempo,ECG\n0.000,0.1\n0.001,0.2\n0.0005,0.3\n0.003,0.4\n0.010,0.5\n", "rechaza"),
    "incompleto.csv": (b"Tiempo,ECG\n0.000,0.1\n0.001,0.2\n0.002\n0.003,0.4\n", "valores vacíos"),
    "nan.csv": (b"Tiempo,ECG\n0.000,0.1\n0.001,nan\n0.002,0.3\n0.003,0.4\n", "valores vacíos"),
    "infinito.csv": (b"Tiempo,ECG\n0.000,0.1\n0.001,inf\n0.002,0.3\n0.003,-inf\n", "infinitos"),
    "sin_unidad.csv": (b"Tiempo,ECG\n0.000,0.1\n0.001,0.2\n0.002,0.3\n0.003,0.4\n", "sin unidad"),
    "columnas_duplicadas.csv": (b"Tiempo,ECG,ECG\n0.000,0.1,1\n0.001,0.2,2\n0.002,0.3,3\n0.003,0.4,4\n",
                                "mismo nombre"),
    "canales_incompatibles.csv": (b"Tiempo,ECG,PA\n0.000,0.1,90\n0.001,0.2\n0.002,0.3,92\n", "valores vacíos"),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_datos_malos_se_rechazan_o_avisan(tmp_path, name):
    from efanalyzer.io import importers as I
    data, expect = CASES[name]
    p = tmp_path / name
    p.write_bytes(data)
    if expect == "rechaza":
        with pytest.raises(Exception) as ei:
            I.import_file(str(p))
        msg = str(ei.value)
        assert msg and "Traceback" not in msg and any(ch in msg for ch in "áéíóúñ") or "no " in msg.lower()
        return
    recs = I.import_file(str(p))
    warns = " | ".join(recs[0].source.warnings)
    assert expect in warns, warns
    if name == "columnas_duplicadas.csv":
        assert [c.name for c in recs[0].channels] == ["ECG", "ECG (2)"]
    for c in recs[0].channels:  # nunca se inventan valores: NaN e inf se conservan como tales
        assert c.data.size == recs[0].n_samples


def test_mensajes_comprensibles():
    from efanalyzer.core.errors import friendly, user_message
    assert friendly(IndexError("list index out of range")) == ("No fue posible analizar este segmento porque no "
                                                                "contiene suficientes muestras válidas.")
    assert "permiso" in user_message(PermissionError(13, "denied"))
    assert "memoria" in friendly(MemoryError())
    assert friendly(ValueError("La frecuencia de muestreo debe ser positiva y finita.")).startswith("La frecuencia")
    assert "errores.log" in friendly(TypeError("unsupported operand"))


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    MB = QtWidgets.QMessageBox
    for k in ("information", "warning", "critical"):
        monkeypatch.setattr(MB, k, staticmethod(lambda *a, **kw: MB.StandardButton.Ok))
    monkeypatch.setattr(MB, "question", staticmethod(lambda *a, **kw: MB.StandardButton.Yes))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.project.dirty = False
    w.close()


def test_duplicar_registro_no_mezcla(win, tmp_path):
    from efanalyzer.core.selection import ExportSelection
    from efanalyzer.io import importers as I
    from efanalyzer.synthetic.generators import synthetic_ecg, write_labchart_txt
    _, e, _ = synthetic_ecg(fs=1000.0, duration=6.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=2)
    p = tmp_path / "SINTETICO_DUP.txt"
    write_labchart_txt(str(p), np.arange(e.size) / 1000.0, {"ECG": e}, {"ECG": "mV"}, 1000.0)
    rec = I.import_file(str(p))[0]
    rec.experiment["especie"] = "rata"
    win.add_recordings([rec])
    win.rec_id = rec.id
    win.refresh_all(reset_view=True)
    win.auto_analyze(show=False, ask_species=False)
    new = win.duplicate_recording(rec.id)
    dup = win.project.recording(new)
    assert new != rec.id and dup.name.startswith(rec.name) and "copia" in dup.name
    assert {c.id for c in dup.channels}.isdisjoint({c.id for c in rec.channels})
    assert np.array_equal(dup.channels[0].data, rec.channels[0].data)
    assert win.active_result("ecg") is None  # la copia empieza sin análisis
    with win.exporting(ExportSelection(mode="todos")):
        ids = {r.get("registro_id") for r in win.measurement_tables().get("ecg", [])}
    assert ids == {rec.id}
    assert "duplicar_registro" in [x.action for x in win.project.log]
