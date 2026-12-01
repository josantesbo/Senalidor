"""P0-02 (fase 4): herramienta de concordancia manual–automática, solo con datos sintéticos."""
import csv
import os

import numpy as np
import pytest

from efanalyzer.validation import concordance as C

HDR = ",".join(C.COLUMNS)


def _row(**kw):
    d = {c: "" for c in C.COLUMNS}
    d.update({"registro": "R1", "sujeto": "S1", "canal": "II", "evaluador": "obs1", "sesion": "1", "estado": "medido",
              "condicion": "basal", "conjunto": "piloto"})  # C01: condición y conjunto obligatorios en la referencia
    d.update({k: str(v) for k, v in kw.items()})
    return ",".join(d[c] for c in C.COLUMNS)


def _beats(*rows, issues=None):
    return C.read_csv(HDR + "\n" + "\n".join(rows) + "\n", issues)


def test_plantilla_tiene_todas_las_columnas(tmp_path):
    p = C.write_template(str(tmp_path / "p.csv"))
    with open(p, encoding="utf-8") as f:
        assert next(csv.reader(f)) == C.COLUMNS


def test_validador_errores_y_avisos_de_unidades():
    issues = []
    b = _beats(_row(t_R_s="abc"), _row(t_R_s="1.0", estado="raro"), _row(t_R_s="2.0", QT_ms="0.39"),
               _row(t_R_s="3.0", T_fin_s="3390"), _row(t_R_s="4.0", QT_ms="NM"), issues=issues)
    assert [x.t_R for x in b] == [2.0, 3.0, 4.0]  # filas con error descartadas
    probs = [(i["fila"], i["nivel"], i["campo"]) for i in issues]
    assert (2, "error", "t_R_s") in probs and (3, "error", "estado") in probs
    assert (4, "rechazado", "QT_ms") in probs  # 0,39 ms: probablemente segundos (P0-03: rechazado, antes aviso)
    assert (5, "rechazado", "T_fin_s") in probs  # 3390 s: probablemente ms
    assert b[2].intervals["QT"] == C.NM


def test_intervalo_manual_sin_puntos_no_inventa_puntos():
    m = _beats(_row(t_R_s="1.0", QT_ms="400"))
    a = _beats(_row(evaluador="automatico", sesion="", t_R_s="1.002", QRS_inicio_s="0.96", T_fin_s="1.37"))
    res = C.compare(m, a)
    p = res["pares"][0]
    assert p["QT_fuente_ref"] == "intervalo" and p["QT_dif_ms"] == pytest.approx(10.0)
    assert p["QRS_inicio_ref"] == "" and "QRS_inicio_dif_ms" not in p and "T_fin_dif_ms" not in p


def test_emparejamiento_ambiguo_conflicto_y_sin_pareja():
    a = _beats(*[_row(evaluador="automatico", sesion="", t_R_s=t) for t in ("1.000", "1.030", "2.000", "3.000")])
    m = _beats(_row(t_R_s="1.015"), _row(t_R_s="2.004"), _row(t_R_s="2.010", evaluador="obs1", latido="dup"),
               _row(t_R_s="5.000"))
    est = [r["estado"] for r in C.match(m, a, tol_ms=20)]
    assert est == ["ambiguo", "conflicto", "conflicto", "sin pareja"]


def test_emparejamiento_tolerancia_por_defecto_depende_del_rr():
    a = _beats(*[_row(evaluador="automatico", sesion="", t_R_s=f"{0.15 * k:.3f}") for k in range(10)])  # RR 150 ms
    m = _beats(_row(t_R_s="0.33"))  # a 30 ms del R de 0,30: tolerancia = min(50, 0,4·150 = 60) = 50
    r = C.match(m, a)[0]
    assert r["estado"] == "emparejado" and r["tolerancia_ms"] == pytest.approx(50.0)


def test_no_medible_cuenta_aparte_y_no_entra_en_estadisticos():
    a = _beats(*[_row(evaluador="automatico", sesion="", t_R_s=t, QRS_inicio_s=f"{float(t) - 0.04}",
                      T_fin_s=f"{float(t) + 0.36}") for t in ("1.0", "2.0")])
    m = _beats(_row(t_R_s="1.0", estado="no_medible"), _row(t_R_s="2.0", QRS_inicio_s="1.96", T_fin_s="2.35"))
    s = {x["variable"]: x for x in C.compare(m, a)["estadisticos"]}["QT"]
    assert s["n_pares"] == 1 and s["n_ref_no_medible"] == 1


def test_demo_recupera_sesgo_conocido_y_no_trata_latidos_como_independientes(tmp_path):
    d = C.synthetic_demo(str(tmp_path / "demo"), n_sujetos=8)
    issues = []
    man = C.read_csv(d["manual"], issues)
    auto = C.read_csv(d["auto"], issues, require_subject=False)  # C01: fuente comparada
    assert not [i for i in issues if i["nivel"] == "error"]
    res = C.compare([b for b in man if b.evaluador == "obs1"], auto, n_boot=500)
    qt = {x["variable"]: x for x in res["estadisticos"]}["QT"]
    assert qt["sesgo_por_sujeto_ms"] == pytest.approx(d["sesgo_qt_esperado_ms"], abs=3.0)
    lo, hi = qt["ic95_sesgo_por_sujeto_t_ms"]  # P0-03: IC t sobre medias por sujeto (antes bootstrap)
    assert lo <= qt["sesgo_por_sujeto_ms"] <= hi and 0 < hi - lo < 10
    assert qt["limites_acuerdo"]["estimable"]
    assert res["emparejamiento"].get("sin pareja", 0) + res["emparejamiento"].get("ambiguo", 0) == 8


def test_pocos_sujetos_solo_descriptivos(tmp_path):
    d = C.synthetic_demo(str(tmp_path / "demo"), n_sujetos=3)
    man = [b for b in C.read_csv(d["manual"]) if b.evaluador == "obs1"]
    res = C.compare(man, C.read_csv(d["auto"], require_subject=False), n_boot=200)
    qt = {x["variable"]: x for x in res["estadisticos"]}["QT"]
    assert qt["n_pares"] > 0 and "ic95_sesgo_por_sujeto_t_ms" not in qt and "Sin IC del sesgo" in qt["nota"]


def test_loa_medidas_repetidas_frente_a_ingenua():
    """Con mucha variación entre sujetos, los límites de medidas repetidas no son los de tratar latidos como
    independientes con la media de cada sujeto; y con un solo latido por sujeto coinciden con Bland-Altman simple."""
    rng = np.random.default_rng(0)
    g = np.repeat(np.arange(10), 1)
    d = rng.normal(5, 3, 10)
    loa = C.repeated_measures_loa(d, g)
    assert not loa["estimable"]  # n == k: sin dentro de sujetos
    g = np.repeat(np.arange(10), 20)
    d = np.repeat(rng.normal(0, 10, 10), 20) + rng.normal(0, 2, 200)
    loa = C.repeated_measures_loa(d, g)
    assert loa["de_entre_sujetos_ms"] > 5 and loa["de_dentro_ms"] == pytest.approx(2, abs=0.5)


def test_entre_evaluadores_y_informe(tmp_path):
    d = C.synthetic_demo(str(tmp_path / "demo"))
    man = C.read_csv(d["manual"])
    inter = C.interobserver(man, n_boot=200)
    assert len(inter) == 1 and inter[0]["etiqueta"] == "obs1#1 − obs2#1"
    t_fin = {x["variable"]: x for x in inter[0]["estadisticos"]}["T_fin"]
    assert t_fin["mediana_dif_ms"] == pytest.approx(-4.0, abs=3.0)  # obs2 marca 4 ms más tarde
    with pytest.raises(ValueError):
        C.compare(man, C.read_csv(d["auto"], require_subject=False))  # dos evaluadores juntos: hay que separarlos
    per = C.compare_by_rater(man, C.read_csv(d["auto"], require_subject=False), n_boot=200)
    assert sorted(per) == ["obs1#1", "obs2#1"]
    res = per["obs1#1"]
    p = C.write_report(res, str(tmp_path / "inf"), [], inter)
    txt = open(p, encoding="utf-8").read()
    assert "no la verdad" in txt and "Entre evaluadores" in txt
    for f in ("pares.csv", "estadisticos.csv", "resultado.json", "acuerdo_II_basal_piloto_QT.svg"):  # P0-05/C01: por grupo
        assert os.path.exists(tmp_path / "inf" / f)


def test_linea_de_comandos_demo(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("concordancia_cli", os.path.join(
        os.path.dirname(__file__), "..", "tools", "concordancia.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--demo", str(tmp_path / "demo"), "--bootstrap", "100"]) == 0
    assert os.path.exists(tmp_path / "demo" / "informe" / "obs1_sesion1" / "INFORME_CONCORDANCIA.md")
    assert os.path.exists(tmp_path / "demo" / "informe" / "obs2_sesion1" / "INFORME_CONCORDANCIA.md")


def test_lectura_de_proyecto_sintetico_respeta_m02(tmp_path, monkeypatch):
    """auto_from_project lee solo manifest.json; intervalos de la tabla y puntos con la regla de la tabla."""
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from test_m02_asociacion import _add_r, _propagate, _setup, _t_peak
    w = MainWindow()
    rec, g = _setup(w, tmp_path)
    _add_r(w, rec, _t_peak(rec, g._r_markers(rec.channels[0].id)[5].time))
    _propagate(w, rec, g)
    w.project.path = str(tmp_path / "p.efproj")
    assert w.save_project()
    rows = w.project.results["ecg"]["filas"]
    ex = next(e for e in w.project.results["ecg"]["marcadores_excluidos"] if e["tipo"] == "T_fin")
    w.project.dirty = False
    w.close()
    beats = C.auto_from_project(str(tmp_path / "p.efproj"), registro="SINT", sujeto="S")
    assert len(beats) == len(rows)
    for b, r in zip(beats, rows):
        qt = r["QT"]["valor"]
        assert (b.intervals["QT"] == C.NM) if qt is None else b.intervals["QT"] == pytest.approx(qt)
    own = beats[ex["latido_propietario"] - 1]
    assert "T_fin" not in own.points  # excluido por M02: no se usa como punto


def test_rr_no_se_deriva_de_t_r_y_tq_solo_con_latido_consecutivo():
    m = _beats(_row(t_R_s="1.0", latido="1", T_fin_s="1.36"), _row(t_R_s="2.0", latido="2", QRS_inicio_s="1.96"),
               _row(t_R_s="5.0", latido="5", T_fin_s="5.36"), _row(t_R_s="7.0", latido="7", QRS_inicio_s="6.96"))
    v = C.beat_values(m)
    assert v[id(m[0])]["RR"][0] is None
    assert v[id(m[0])]["TQ"] == (pytest.approx(600.0), "derivado de puntos (latido consecutivo)")  # P0-05: fuente explícita
    assert v[id(m[2])]["TQ"][0] is None and "latido consecutivo" in v[id(m[2])]["TQ"][1]  # P0-05: texto más explícito


def test_proyecto_estratifica_por_procedencia(tmp_path, monkeypatch):
    """P0-03: los latidos automáticos leídos de un proyecto llevan la procedencia de sus marcadores y las
    métricas se separan en «con_copiado» y «latido_a_latido» (protocolo piloto, sección 9)."""
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from efanalyzer.gui.main_window import MainWindow
    from test_m02_asociacion import _propagate, _setup
    w = MainWindow()
    rec, g = _setup(w, tmp_path)
    _propagate(w, rec, g)
    w.project.path = str(tmp_path / "p.efproj")
    assert w.save_project()
    labels = {(m.group, m.kind): m.label for m in w.project.markers if m.kind == "T_fin"}
    rms = g._r_markers(rec.channels[0].id)
    w.project.dirty = False
    w.close()
    auto = C.auto_from_project(str(tmp_path / "p.efproj"), registro="SINT", sujeto="S")
    for b, r in zip(auto, rms):
        lab = labels.get((r.id, "T_fin"))
        if lab is not None:
            assert b.procedencia["T_fin"] == ("copiado" if lab.startswith("plantilla: copiado") else "ajustado")
    man = [C.Beat("SINT", "S", b.canal, "obs1", "1", b.latido, b.t_R, "medido",
                  {k: v + 0.002 for k, v in b.points.items()}) for b in auto]
    qt = {x["variable"]: x for x in C.compare(man, auto, n_boot=50)["estadisticos"]}["QT"]
    assert set(qt["por_procedencia"]) <= {"con_copiado", "latido_a_latido", "no_registrada"}
    assert sum(x["n_pares"] for x in qt["por_procedencia"].values()) == qt["n_pares"]
