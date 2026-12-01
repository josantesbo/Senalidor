"""P0-05: integridad de la herramienta de concordancia antes del piloto (datos sintéticos y seudónimos).

Defectos de D01: (1) mezcla de derivaciones y condiciones; (2) sujeto ausente sustituido por el registro;
(3) TQ sin el QRS_inicio del latido siguiente y TQ negativo rechazado por Excel. La herramienta debe separar los
grupos o fallar de forma explícita, nunca dar un resultado engañoso.
"""
import pytest

from efanalyzer.validation import concordance as C

BASE = {"registro": "R1", "sujeto": "S1", "canal": "II", "evaluador": "M1", "sesion": "1", "estado": "medido",
        "condicion": "basal", "conjunto": "piloto"}  # C01: condición y conjunto obligatorios en la referencia


def _csv(rows, issues=None, **kw):
    cols = list(C.COLUMNS)
    for r in rows:  # columnas que el código anterior no conocía: se añaden para reproducir el defecto
        for k in r:
            if k not in cols:
                cols.append(k)
    lines = [",".join(cols)]
    for r in rows:
        d = {**BASE, **{k: str(v) for k, v in r.items()}}
        lines.append(",".join(d.get(c, "") for c in cols))
    return C.read_csv("\n".join(lines) + "\n", issues, **kw)


def _auto(rows):
    return _csv([{**r, "evaluador": "automatico", "sesion": ""} for r in rows], require_subject=False) \
        if "require_subject" in C.read_csv.__code__.co_varnames else \
        _csv([{**r, "evaluador": "automatico", "sesion": ""} for r in rows])


def _groups(res):
    return {(g["clave"]["canal"], g["clave"]["condicion"]): {s["variable"]: s for s in g["estadisticos"]}
            for g in res["grupos"]}


# --------------------------------------------------------------------------- 1. derivaciones y condiciones
def _two_leads():
    man, aut = [], []
    for canal, dd in (("II", 10.0), ("V5", -10.0)):
        for k in range(1, 7):
            t = f"{k}.0"
            man.append({"canal": canal, "latido": k, "t_R_s": t, "QT_ms": 400})
            aut.append({"canal": canal, "latido": k, "t_R_s": t, "QT_ms": 400 + dd})
    return man, aut


def test_derivaciones_con_sesgos_opuestos_no_se_mezclan():
    man, aut = _two_leads()
    res = C.compare(_csv(man), _auto(aut), n_boot=50)
    g = _groups(res)
    assert g[("II", "basal")]["QT"]["sesgo_por_latido_ms"] == pytest.approx(10.0)
    assert g[("V5", "basal")]["QT"]["sesgo_por_latido_ms"] == pytest.approx(-10.0)
    assert res["estadisticos"] == []  # con varios grupos no hay un «global» que pueda leerse como resultado


def test_condiciones_no_se_mezclan():
    man, aut = [], []
    for cond, dd in (("basal", 8.0), ("valsalva", -6.0)):
        for k in range(1, 6):
            t = f"{k + (10 if cond == 'valsalva' else 0)}.0"
            n = k + (10 if cond == "valsalva" else 0)  # números de latido únicos en el registro
            man.append({"condicion": cond, "latido": n, "t_R_s": t, "QT_ms": 400})
            aut.append({"latido": n, "t_R_s": t, "QT_ms": 400 + dd})
    g = _groups(C.compare(_csv(man), _auto(aut), n_boot=50))
    assert g[("II", "basal")]["QT"]["sesgo_por_latido_ms"] == pytest.approx(8.0)
    assert g[("II", "valsalva")]["QT"]["sesgo_por_latido_ms"] == pytest.approx(-6.0)


def test_derivacion_o_condicion_ausentes_bloquean_con_diagnostico():
    issues = []
    b = _csv([{"canal": "", "t_R_s": "1.0", "QT_ms": 400}, {"t_R_s": "2.0", "QT_ms": 400, "condicion": "basal"},
              {"t_R_s": "3.0", "QT_ms": 400, "condicion": ""}], issues)
    probs = {(i["fila"], i["campo"]) for i in issues if i["nivel"] == "error"}
    assert (2, "canal") in probs and (4, "condicion") in probs
    assert [x.t_R for x in b] == [2.0]


def test_separacion_entre_archivos():
    man, aut = _two_leads()
    a = _csv([r for r in man if r["canal"] == "II"])
    b = _csv([r for r in man if r["canal"] == "V5"])
    g = _groups(C.compare(a + b, _auto(aut), n_boot=50))
    assert set(g) == {("II", "basal"), ("V5", "basal")}


def test_conjuntos_no_se_mezclan():
    man = [{"conjunto": "piloto", "t_R_s": "1.0", "QT_ms": 400}, {"conjunto": "validacion", "registro": "R2",
                                                                     "sujeto": "S2", "t_R_s": "1.0", "QT_ms": 400}]
    aut = [{"t_R_s": "1.0", "QT_ms": 405}, {"registro": "R2", "t_R_s": "1.0", "QT_ms": 405}]
    res = C.compare(_csv(man), _auto(aut), n_boot=50)
    assert {g["clave"]["conjunto"] for g in res["grupos"]} == {"piloto", "validacion"}
    assert any("conjunto" in a for a in res["avisos"])


# --------------------------------------------------------------------------- 2. identidad del sujeto
def _five_records_two_subjects(subject=True):
    man, aut = [], []
    for i, (reg, suj) in enumerate((("R1", "S1"), ("R2", "S1"), ("R3", "S1"), ("R4", "S2"), ("R5", "S2"))):
        for k in range(1, 4 + i):  # cantidades desiguales de latidos
            man.append({"registro": reg, "sujeto": suj if subject else "", "latido": k, "t_R_s": f"{k}.0",
                        "QT_ms": 400})
            aut.append({"registro": reg, "latido": k, "t_R_s": f"{k}.0", "QT_ms": 405 + (i % 2)})
    return man, aut


def test_sujeto_ausente_no_se_sustituye_por_el_registro():
    man, aut = _five_records_two_subjects(subject=False)
    issues = []
    b = _csv(man, issues)
    assert b == [] and all(i["campo"] == "sujeto" for i in issues if i["nivel"] == "error")


def test_cinco_registros_de_dos_sujetos_son_dos_sujetos_y_sin_ic():
    man, aut = _five_records_two_subjects()
    q = _groups(C.compare(_csv(man), _auto(aut), n_boot=50))[("II", "basal")]["QT"]
    assert q["n_sujetos"] == 2 and q["n_registros"] == 5
    assert "ic95_sesgo_por_sujeto_t_ms" not in q


def test_registro_con_dos_sujetos_distintos_se_bloquea():
    issues = []
    b = _csv([{"registro": "R1", "sujeto": "S1", "t_R_s": "1.0", "QT_ms": 400},
              {"registro": "R1", "sujeto": "S2", "t_R_s": "2.0", "QT_ms": 400}], issues)
    assert b == [] and any("R1" in i["problema"] and "sujeto" in i["campo"] for i in issues)


def test_identificadores_que_solo_difieren_en_formato_se_bloquean():
    issues = []
    b = _csv([{"registro": "R1", "sujeto": "S01", "t_R_s": "1.0", "QT_ms": 400},
              {"registro": "R2", "sujeto": "s01 ", "t_R_s": "1.0", "QT_ms": 400}], issues)
    assert b == [] and any("formato" in i["problema"] for i in issues)


def test_mismo_sujeto_en_varios_archivos_conserva_su_identidad():
    man, aut = _five_records_two_subjects()
    a, b = _csv(man[:7]), _csv(man[7:])
    q = _groups(C.compare(a + b, _auto(aut), n_boot=50))[("II", "basal")]["QT"]
    assert q["n_sujetos"] == 2


def test_conflicto_de_sujeto_entre_archivos_se_detecta():
    a = _csv([{"registro": "R1", "sujeto": "S1", "t_R_s": "1.0", "QT_ms": 400}])
    b = _csv([{"registro": "R1", "sujeto": "S9", "t_R_s": "2.0", "QT_ms": 400}])
    issues = []
    ok = C.check_identities(a + b, issues)
    assert ok == [] and issues and "R1" in issues[0]["problema"]


def test_varios_evaluadores_y_sesiones_cuentan_sujetos_no_mediciones():
    man, aut = _five_records_two_subjects()
    rows = man + [{**r, "evaluador": "M2"} for r in man] + [{**r, "sesion": "2"} for r in man]
    per = C.compare_by_rater(_csv(rows), _auto(aut), n_boot=50)
    assert sorted(per) == ["M1#1", "M1#2", "M2#1"]
    for res in per.values():
        assert _groups(res)[("II", "basal")]["QT"]["n_sujetos"] == 2


# --------------------------------------------------------------------------- 3. TQ
def test_tq_desde_qrs_del_latido_siguiente_real():
    m = _csv([{"latido": 4, "t_R_s": "4.0", "T_fin_s": "4.36", "QRS_inicio_siguiente_s": "4.96"}])
    assert C.beat_values(m)[id(m[0])]["TQ"] == (pytest.approx(600.0), "derivado de puntos (QRS siguiente)")


def test_tq_falta_un_punto_no_disponible():
    m = _csv([{"latido": 4, "t_R_s": "4.0", "QRS_inicio_siguiente_s": "4.96"},
              {"latido": 9, "t_R_s": "9.0", "T_fin_s": "9.36"}])
    v = C.beat_values(m)
    assert v[id(m[0])]["TQ"][0] is None and v[id(m[1])]["TQ"][0] is None


def test_tq_no_usa_el_siguiente_seleccionado_con_latidos_intermedios():
    m = _csv([{"latido": 4, "t_R_s": "4.0", "T_fin_s": "4.36"}, {"latido": 9, "t_R_s": "9.0", "QRS_inicio_s": "8.96"}])
    assert C.beat_values(m)[id(m[0])]["TQ"][0] is None


def test_tq_directo_y_derivado_consistentes_o_contradictorios():
    ok = _csv([{"t_R_s": "4.0", "T_fin_s": "4.36", "QRS_inicio_siguiente_s": "4.96", "TQ_ms": 601}])
    assert C.beat_values(ok)[id(ok[0])]["TQ"] == (601.0, "intervalo (coincide con los puntos)")
    issues = []
    bad = _csv([{"t_R_s": "4.0", "T_fin_s": "4.36", "QRS_inicio_siguiente_s": "4.96", "TQ_ms": 640}], issues)
    assert C.beat_values(bad)[id(bad[0])]["TQ"][0] == C.REJ
    assert any(i["campo"] == "TQ_ms" and "contradic" in i["problema"] for i in issues)


def test_qrs_siguiente_anterior_al_fin_de_t_o_al_r_se_rechaza_o_avisa():
    issues = []
    b = _csv([{"t_R_s": "4.0", "QRS_inicio_siguiente_s": "3.9"}], issues)
    assert any(i["campo"] == "QRS_inicio_siguiente_s" and i["nivel"] == "rechazado" for i in issues)
    assert C.beat_values(b)[id(b[0])]["TQ"][0] in (None, C.REJ)


def test_tq_negativo_se_admite_con_revision_y_no_como_normal():
    issues = []
    m = _csv([{"t_R_s": "4.0", "TQ_ms": -20}, {"latido": 2, "t_R_s": "5.0", "T_fin_s": "5.36",
                                               "QRS_inicio_siguiente_s": "5.35"}], issues)
    assert m[0].intervals["TQ"] == -20.0
    rev = [i for i in issues if i["nivel"] == "revision" and "TQ negativo" in i["problema"]]  # C01: hay otro aviso
    assert len(rev) == 2 and all("no se asume fisiológico" in i["problema"] for i in rev)
    a = _auto([{"t_R_s": "4.0", "TQ_ms": -15}, {"latido": 2, "t_R_s": "5.0", "TQ_ms": 5}])
    tq = _groups(C.compare(m, a, n_boot=50))[("II", "basal")]["TQ"]
    assert tq["n_pares"] == 2 and tq["n_ref_tq_negativo"] == 2


def test_tq_absurdo_sigue_rechazandose_como_unidad():
    issues = []
    _csv([{"t_R_s": "4.0", "TQ_ms": -5000}], issues)
    assert any(i["campo"] == "TQ_ms" and i["nivel"] == "rechazado" for i in issues)


def test_excel_admite_tq_negativo_y_usa_los_limites_de_la_herramienta(tmp_path):
    import importlib.util
    import os
    import openpyxl
    spec = importlib.util.spec_from_file_location("plantilla_medico", os.path.join(
        os.path.dirname(__file__), "..", "tools", "plantilla_medico.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = mod.write(str(tmp_path / "plantilla.xlsx"))
    ws = openpyxl.load_workbook(p)["mediciones"]  # lector independiente: openpyxl directo, no read_table
    head = [c.value for c in ws[1]]
    for c in ("condicion", "conjunto", "QRS_inicio_siguiente_s"):
        assert c in head
    col = {c: openpyxl.utils.get_column_letter(i + 1) for i, c in enumerate(head)}
    rules = {str(dv.sqref).split(":")[0]: dv.formula1 for dv in ws.data_validations.dataValidation}
    tq = rules[f"{col['TQ_ms']}2"]
    lo, hi = C.LIMITS_MS["TQ"]
    assert f">={lo:g}" in tq and f"<={hi:g}" in tq and lo < 0
    assert f"{col['QRS_inicio_siguiente_s']}2" in rules


# --------------------------------------------------------------------------- 5. extremo a extremo
def test_demo_integridad_grupos_sujetos_e_incidencias(tmp_path):
    d = C.synthetic_demo_integridad(str(tmp_path / "demo"))
    issues = []
    man = C.read_table(d["manual"], issues)
    aut = C.read_table(d["auto"], issues, require_subject=False)
    errs = {(i["campo"], i["nivel"]) for i in issues}
    assert ("sujeto", "error") in errs and ("canal", "error") in errs and ("fila", "error") in errs
    assert any(i["nivel"] == "revision" and "TQ negativo" in i["problema"] for i in issues)
    per = C.compare_by_rater(man, aut, metodo="A", n_boot=50)
    assert sorted(per) == ["M1#1", "M2#1"]
    for rater, res in per.items():
        g = _groups(res)
        assert set(g) == {("II", "basal"), ("V5", "basal"), ("II", "valsalva"), ("V5", "valsalva")}
        off = 2.0 if rater == "M2#1" else 0.0  # M2 marca el fin de T 2 ms más tarde
        for key, b in d["sesgo_qt_esperado_ms"].items():
            q = g[key]["QT"]
            assert q["sesgo_por_latido_ms"] == pytest.approx(b - off, abs=1.0), (rater, key)
            assert q["n_sujetos"] == 2 and q["n_registros"] == 5 and "ic95_sesgo_por_sujeto_t_ms" not in q
        assert res["estadisticos"] == []
    m1 = _groups(per["M1#1"])
    assert m1[("II", "basal")]["TQ"]["n_ref_tq_negativo"] == 1
    assert m1[("V5", "basal")]["TQ"]["n_ref_rechazados"] == 1
    assert any("TQ rechazado en R4 · V5 · latido 4" in a for a in per["M1#1"]["avisos"])
    assert sum(g["QT"]["n_ref_no_medible"] for g in m1.values()) == 1
    inter = C.interobserver(man, n_boot=50)
    assert len(inter) == 1 and len(inter[0]["grupos"]) == 4
    p = C.write_report(per["M1#1"], str(tmp_path / "inf"), issues, inter)
    txt = open(p, encoding="utf-8").read()
    for lab in ("derivación II · condición basal", "derivación V5 · condición valsalva", "2 sujeto(s)"):
        assert lab in txt
    import csv as _csv
    rows = list(_csv.DictReader(open(tmp_path / "inf" / "estadisticos.csv", encoding="utf-8")))
    assert {(r["grupo_canal"], r["grupo_condicion"]) for r in rows} == set(m1)


def test_control_negativo_datos_validos_sin_falsos_errores(tmp_path):
    d = C.synthetic_demo(str(tmp_path / "demo"))
    issues = []
    man = C.read_table(d["manual"], issues)
    aut = C.read_table(d["auto"], issues, require_subject=False)
    assert not [i for i in issues if i["nivel"] in ("error", "rechazado", "revision")]
    res = C.compare([b for b in man if b.evaluador == "obs1"], aut, n_boot=200)
    assert len(res["grupos"]) == 1 and res["estadisticos"]
    qt = {s["variable"]: s for s in res["estadisticos"]}["QT"]
    assert qt["n_sujetos"] == 6 and qt["sesgo_por_sujeto_ms"] == pytest.approx(d["sesgo_qt_esperado_ms"], abs=3.0)
    assert not res["avisos"]


def test_linea_de_comandos_varios_archivos_y_demo_integridad(tmp_path):
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("concordancia_cli", os.path.join(
        os.path.dirname(__file__), "..", "tools", "concordancia.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--demo-integridad", str(tmp_path / "di"), "--bootstrap", "50"]) == 0
    assert os.path.exists(tmp_path / "di" / "informe" / "M1_sesion1" / "INFORME_CONCORDANCIA.md")
    man, aut = _five_records_two_subjects()
    for name, rows in (("a.csv", man[:7]), ("b.csv", man[7:])):
        C._write_rows(str(tmp_path / name), [{**BASE, **r} for r in rows])
    C._write_rows(str(tmp_path / "auto.csv"), [{**BASE, **r, "evaluador": "automatico", "sesion": ""} for r in aut])
    assert mod.main(["--manual", str(tmp_path / "a.csv"), "--manual", str(tmp_path / "b.csv"), "--auto",
                     str(tmp_path / "auto.csv"), "--salida", str(tmp_path / "out"), "--bootstrap", "50"]) == 0
    txt = open(tmp_path / "out" / "INFORME_CONCORDANCIA.md", encoding="utf-8").read()
    assert "2 sujeto(s) y 5 registro(s)" in txt
