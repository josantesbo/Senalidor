"""M03, fase 4: demostración reproducible del análisis automático completo de un registro multicanal SINTÉTICO.

Escenario (solución conocida): 1 canal de estímulo y 4 de respuesta durante 120 s a 5 kHz, 60 estímulos a 2 s.
- «Nervio A»: respuesta bifásica de 1,0 mV en todos los eventos.
- «Nervio B»: respuesta de 0,4 mV con latencia 2 ms mayor.
- «Ruido»: solo ruido (no debe inventar respuestas: picos pendientes por señal/ruido baja).
- «Hueco»: como A, pero con 1 s de NaN (pérdida de datos) que cubre el evento 30.
- El estímulo 45 no tiene respuesta en ningún canal (fallo del estimulador sin pulso visible: se omite el pulso).
"""
import numpy as np
import pytest

from efanalyzer.synthetic.generators import add_gaussian, write_labchart_txt

FS = 5000.0
DUR = 120.0
EVENTS = [1.0 + 2.0 * k for k in range(60)]
MISSING = 45  # sin pulso ni respuesta
GAP_EVENT = 30


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _write(path):
    rng = np.random.default_rng(42)
    n = int(DUR * FS)
    t = np.arange(n) / FS
    stim = np.zeros(n)
    sig = {k: rng.normal(0, 0.01, n) for k in ("Nervio A", "Nervio B", "Ruido", "Hueco")}
    for k, te in enumerate(EVENTS):
        if k == MISSING:
            continue
        i = int(te * FS)
        stim[i:i + int(0.0002 * FS) + 1] = 5.0
        for name, amp, lat in (("Nervio A", 1.0, 0.004), ("Nervio B", 0.4, 0.006), ("Hueco", 1.0, 0.004)):
            add_gaussian(sig[name], FS, te + lat, 0.0008, amp)
            add_gaussian(sig[name], FS, te + lat + 0.003, 0.0012, -0.6 * amp)
    g0 = int((EVENTS[GAP_EVENT] - 0.5) * FS)
    sig["Hueco"][g0:g0 + int(FS)] = np.nan
    chans = {"Estimulo": stim, **sig}
    write_labchart_txt(str(path), t, chans, {k: ("V" if k == "Estimulo" else "mV") for k in chans}, FS, decimals=5)
    return str(path)


def test_analisis_automatico_multicanal_completo(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from efanalyzer.io import importers as I
    w = MainWindow()
    try:
        recs = I.import_file(_write(tmp_path / "SINTETICO_multicanal_120s.txt"))
        w.add_recordings(recs)
        rep = w.auto_analyze(show=False)
        rep = rep if isinstance(rep, dict) else w.project.results["analisis_automatico"][w.rec_id]
        per = w.project.results["evocados_por_senal"]
        by_sig = {r["senal"].split(" [")[0]: r for r in per.values()}
        # todos los canales de respuesta analizados; el estímulo no se mide como respuesta
        assert {"Nervio A", "Nervio B", "Ruido", "Hueco"} <= set(by_sig)
        n_ev = len(EVENTS) - 1
        for name in ("Nervio A", "Nervio B", "Ruido", "Hueco"):
            rows = by_sig[name]["filas"]
            assert len(rows) == n_ev, name  # el estímulo omitido no genera evento
            # cada fila vinculada a su estímulo (tiempo del evento a menos de 1 muestra)
            got = [r["t_evento_s"]["valor"] for r in rows]
            exp = [te for k, te in enumerate(EVENTS) if k != MISSING]
            assert np.max(np.abs(np.asarray(got) - np.asarray(exp))) <= 1.5 / FS
        a = [r["pico_a_pico"]["valor"] for r in by_sig["Nervio A"]["filas"]]
        b = [r["pico_a_pico"]["valor"] for r in by_sig["Nervio B"]["filas"]]
        assert np.median(a) == pytest.approx(1.6 * 1.0, rel=0.1) and np.median(b) == pytest.approx(1.6 * 0.4, rel=0.15)
        # el canal de ruido no inventa respuestas: ninguna medida automática aceptada como buena
        rz = by_sig["Ruido"]["filas"]
        assert all(r["pico_a_pico"]["estado"] != "automatica" for r in rz)
        # el evento del hueco: sin valores inventados en ese canal; los demás eventos sí medidos
        rh = by_sig["Hueco"]["filas"]
        gap = rh[GAP_EVENT]
        assert gap["pico_a_pico"]["valor"] is None or gap["pico_a_pico"]["estado"] != "automatica"
        assert sum(r["pico_a_pico"]["valor"] is not None for r in rh) >= n_ev - 1
        # aislamiento entre canales: el hueco no cambia nada en «Nervio A»
        assert all(r["pico_a_pico"]["estado"] == "automatica" for r in by_sig["Nervio A"]["filas"])
        assert rep["revisar"]  # el ruido y el hueco aparecen en la bandeja
    finally:
        w.project.dirty = False
        w.close()


def test_correccion_manual_solo_cambia_su_evento():
    from efanalyzer.analysis import evoked as E
    rng = np.random.default_rng(1)
    fs = 10000.0
    ev = [0.1, 0.3, 0.5, 0.7]
    y = rng.normal(0, 0.005, int(0.9 * fs))
    for te in ev:
        add_gaussian(y, fs, te + 0.004, 0.0008, 1.0)
        add_gaussian(y, fs, te + 0.007, 0.0012, -0.6)
    cfg = E.EvokedConfig(win_start_ms=1, win_end_ms=20, base_start_ms=-10, base_end_ms=-1)
    before = E.analyze_events(y, fs, 0.0, ev, cfg, "mV")
    after = E.analyze_events(y, fs, 0.0, ev, cfg, "mV", overrides={2: {"t_pos": 0.5041}})
    assert after[2]["pico_positivo"]["estado"] == "corregida_manual"
    for k in (0, 1, 3):
        assert repr(after[k]) == repr(before[k])  # bit a bit iguales
    # en el evento corregido solo cambian las magnitudes que dependen del pico positivo
    changed = {key for key in before[2] if repr(before[2][key]) != repr(after[2][key])}
    assert changed and changed <= {"pico_positivo", "t_pico_positivo_s", "latencia_pico_positivo", "pico_a_pico",
                                   "duracion_entre_picos", "amplitud_max_menos_inicio", "duracion_fase_positiva",
                                   "relacion_senal_ruido"}, changed
