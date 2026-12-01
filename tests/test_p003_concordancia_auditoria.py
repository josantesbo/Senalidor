"""P0-03 (fase 1): auditoría de la herramienta de concordancia con valores esperados calculados de forma
independiente (a mano o tomados del artículo de referencia), no con el propio módulo."""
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


def _csv(*rows, issues=None):
    return C.read_csv(HDR + "\n" + "\n".join(rows) + "\n", issues)


def _qt_pairs(spec):
    """spec: {sujeto: [dif_ms, ...]} → (manual, auto) con QT_ms; automático = 400 + dif."""
    man, auto = [], []
    for s, difs in spec.items():
        for i, dd in enumerate(difs):
            t = f"{1.0 + i:.3f}"
            man.append(_row(registro=s, sujeto=s, t_R_s=t, latido=i + 1, QT_ms=400))
            auto.append(_row(registro=s, sujeto=s, evaluador="automatico", sesion="", t_R_s=t, latido=i + 1,
                             QT_ms=400 + dd))
    return _csv(*man), _csv(*auto)


def _qt(res):
    return {x["variable"]: x for x in res["estadisticos"]}["QT"]


# --------------------------------------------------------------------------- sesgo, medianas y percentiles
def test_sesgo_por_latido_y_por_sujeto_con_tamanos_muy_desiguales():
    """A: 10, 12, 14 ms; B: 0 ms. Por latido: 36/4 = 9. Por sujeto: (12 + 0)/2 = 6.
    Percentiles (interpolación lineal, numpy por defecto) de [0, 10, 12, 14]: mediana 11; P90 = 12 + 0,7·2 = 13,4."""
    m, a = _qt_pairs({"A": [10, 12, 14], "B": [0]})
    q = _qt(C.compare(m, a, n_boot=100))
    assert q["sesgo_por_latido_ms"] == pytest.approx(9.0)
    assert q["sesgo_por_sujeto_ms"] == pytest.approx(6.0)
    assert q["mediana_dif_ms"] == pytest.approx(11.0)
    assert q["p90_dif_ms"] == pytest.approx(13.4)
    assert q["mediana_abs_ms"] == pytest.approx(11.0)
    assert q["limites_acuerdo"]["centro_ms"] == pytest.approx(9.0)  # Bland y Altman 2007: media de todas las difs


def test_ic_t_del_sesgo_por_sujeto():
    """Medias por sujeto 1, 2, 3, 6 (dos latidos iguales cada uno): media 3; DE = √(14/3) = 2,160247;
    t(0,975; 3) = 3,182446 → semiancho = 3,182446·2,160247/2 = 3,437435 → IC −0,437435 a 6,437435."""
    m, a = _qt_pairs({"A": [1, 1], "B": [2, 2], "C": [3, 3], "D": [6, 6]})
    q = _qt(C.compare(m, a, min_sujetos=3, n_boot=100))
    lo, hi = q["ic95_sesgo_por_sujeto_t_ms"]
    assert lo == pytest.approx(-0.437435, abs=1e-5) and hi == pytest.approx(6.437435, abs=1e-5)


def test_sin_ic_con_pocos_sujetos_y_limites_orientativos():
    m, a = _qt_pairs({"A": [1, 2, 3], "B": [5, 6]})
    q = _qt(C.compare(m, a, min_sujetos=5, n_boot=100))
    assert "ic95_sesgo_por_sujeto_t_ms" not in q and "ic95_mediana_abs_bootstrap_sujetos_ms" not in q
    assert q["limites_acuerdo"]["orientativo"] is True and "orientativ" in q["nota"]


# --------------------------------------------------------------------------- Bland y Altman (2007)
def test_bland_altman_2007_ejemplo_a_mano():
    """A: 1, 3; B: 4, 6, 8; C: 0. n = 6, k = 3. Media 22/6. SC dentro = 2 + 8 = 10 → CM = 10/3.
    SC entre = 2(2 − 11/3)² + 3(6 − 11/3)² + (0 − 11/3)² = 106/3 → CM = 53/3. Divisor = (36 − 14)/(2·6) = 11/6.
    Var. entre = (53/3 − 10/3)/(11/6) = 86/11. Var. total = 86/11 + 10/3 = 368/33. DE = √(368/33)."""
    d = np.array([1, 3, 4, 6, 8, 0], dtype=float)
    g = np.array(["A", "A", "B", "B", "B", "C"])
    loa = C.repeated_measures_loa(d, g)
    sd = (368 / 33) ** 0.5
    assert loa["de_total_ms"] == pytest.approx(sd)
    assert loa["de_dentro_ms"] == pytest.approx((10 / 3) ** 0.5)
    assert loa["de_entre_sujetos_ms"] == pytest.approx((86 / 11) ** 0.5)
    assert loa["lim_inf_ms"] == pytest.approx(22 / 6 - 1.96 * sd)
    assert loa["lim_sup_ms"] == pytest.approx(22 / 6 + 1.96 * sd)


def test_bland_altman_2007_ejemplo_publicado():
    """Ejemplo resuelto del artículo (fracción de eyección, RV − IC): 12 sujetos, Σm = 60, Σm² = 312,
    CM sujetos = 4,209085624, CM residual = 0,170714026, media = 0,6021667 → divisor 4,9818182,
    componente entre 0,81062203, DE 0,99062408, límites −1,3394565 a 2,5437899."""
    m = np.array([7, 3, 6, 4, 6, 4, 5, 5, 5, 5, 5, 5], dtype=float)
    assert m.sum() == 60 and (m ** 2).sum() == 312
    r = C.loa_from_components(4.209085624, 0.170714026, m, 0.6021667)
    assert r["divisor"] == pytest.approx(4.9818182, abs=1e-7)
    assert r["var_entre"] == pytest.approx(0.81062203, abs=1e-8)
    assert r["de_total_ms"] == pytest.approx(0.99062408, abs=1e-8)
    assert r["lim_inf_ms"] == pytest.approx(-1.3394565, abs=1e-6)
    assert r["lim_sup_ms"] == pytest.approx(2.5437899, abs=1e-6)


# --------------------------------------------------------------------------- bootstrap por sujeto
def test_bootstrap_cuenta_cada_sujeto_remuestreado_por_separado():
    """En cada réplica hay tantos sujetos como en la muestra, aunque uno salga repetido."""
    d = np.arange(12, dtype=float)
    g = np.repeat(np.array(["A", "B", "C", "D"]), 3)
    lo, hi = C.cluster_bootstrap(d, g, lambda x, gg: float(len(set(gg.tolist()))), 300, seed=3)
    assert lo == hi == 4.0


# --------------------------------------------------------------------------- validación de la entrada
def test_filas_duplicadas_se_rechazan_y_se_informan():
    issues = []
    b = _csv(_row(t_R_s="1.000", latido=1, QT_ms=400), _row(t_R_s="1.000", latido=1, QT_ms=401),
             _row(t_R_s="1.0004", latido="", QT_ms=402), issues=issues)
    assert len(b) == 1 and b[0].intervals["QT"] == 400.0
    dup = [i for i in issues if "duplicad" in i["problema"]]
    assert [i["fila"] for i in dup] == [3, 4] and all(i["nivel"] == "error" for i in dup)


def test_unidad_equivocada_no_entra_en_los_estadisticos():
    issues = []
    m = _csv(_row(t_R_s="1.0", latido=1, QT_ms="0.39"), _row(t_R_s="2.0", latido=2, QRS_inicio_s="1.96",
             T_fin_s="2350"), issues=issues)
    a = _csv(_row(evaluador="automatico", sesion="", t_R_s="1.0", latido=1, QT_ms=390, T_fin_s="1.35"),
             _row(evaluador="automatico", sesion="", t_R_s="2.0", latido=2, QRS_inicio_s="1.96", T_fin_s="2.35"))
    res = C.compare(m, a, n_boot=50)
    q = _qt(res)
    tf = {x["variable"]: x for x in res["estadisticos"]}["T_fin"]
    assert q["n_pares"] == 0 and tf["n_pares"] == 0
    assert q["n_ref_rechazados"] == 2 and tf["n_ref_rechazados"] == 1
    assert {(i["fila"], i["campo"]) for i in issues if i["nivel"] == "rechazado"} == {(2, "QT_ms"), (3, "T_fin_s")}


def test_latidos_ambiguos_se_cuentan():
    m = _csv(_row(t_R_s="1.0", estado="ambiguo"), _row(t_R_s="2.0", QT_ms=400))
    a = _csv(*[_row(evaluador="automatico", sesion="", t_R_s=t, QT_ms=405) for t in ("1.0", "2.0")])
    q = _qt(C.compare(m, a, n_boot=50))
    assert q["n_ref_ambiguo"] == 1 and q["n_pares"] == 1


def test_derivacion_sin_correspondencia_no_se_empareja_con_otra():
    m = _csv(_row(canal="V5", t_R_s="1.0", QT_ms=400))
    a = _csv(_row(canal="II", evaluador="automatico", sesion="", t_R_s="1.0", QT_ms=405))
    r = C.match(m, a)[0]
    assert r["estado"] == "derivación sin correspondencia" and r["test"] is None


def test_latido_perdido_y_latido_adicional():
    """Automático con un R adicional a +300 ms y sin el R de 3 s: el manual de 3 s queda sin pareja; el adicional
    no se empareja con nada."""
    m = _csv(*[_row(t_R_s=f"{t:.3f}", QT_ms=400) for t in (1.0, 2.0, 3.0)])
    a = _csv(*[_row(evaluador="automatico", sesion="", t_R_s=f"{t:.3f}", QT_ms=404) for t in (1.0, 1.3, 2.0, 4.0)])
    est = [r["estado"] for r in C.match(m, a)]
    assert est == ["emparejado", "emparejado", "sin pareja"]


def test_sesiones_del_mismo_evaluador_y_signo():
    rows = [_row(t_R_s="1.0", QRS_inicio_s="0.96", T_fin_s="1.36"),
            _row(t_R_s="1.0", sesion="2", QRS_inicio_s="0.96", T_fin_s="1.37")]
    inter = C.interobserver(_csv(*rows), n_boot=50)
    assert inter[0]["etiqueta"] == "obs1#1 − obs1#2"
    tf = {x["variable"]: x for x in inter[0]["estadisticos"]}["T_fin"]
    assert tf["sesgo_por_latido_ms"] == pytest.approx(-10.0)


# --------------------------------------------------------------------------- plantilla Excel del médico
def test_plantilla_excel_se_lee_sin_depender_del_separador_decimal(tmp_path):
    import importlib.util
    import os
    import openpyxl
    spec = importlib.util.spec_from_file_location("plantilla_medico", os.path.join(
        os.path.dirname(__file__), "..", "tools", "plantilla_medico.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = mod.write(str(tmp_path / "plantilla.xlsx"))
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["instrucciones", "mediciones", "adquisicion", "latidos"]  # P0-04: hoja de adquisición
    assert "derivacion" in [c.value for c in wb["adquisicion"][1]]
    ws = wb["mediciones"]
    assert [c.value for c in ws[1]] == C.COLUMNS
    col = {c: i + 1 for i, c in enumerate(C.COLUMNS)}
    for r, vals in enumerate(({"registro": "ECG-V01", "sujeto": "S01", "canal": "II", "condicion": "basal",
                               "conjunto": "piloto", "evaluador": "M1", "sesion": 1,
                               "latido": 3, "t_R_s": 12.5, "estado": "medido", "QRS_inicio_s": 12.46,
                               "T_fin_s": 12.85, "QT_ms": "NM"},
                              {"registro": "ECG-V01", "sujeto": "S01", "canal": "II", "condicion": "basal",
                               "conjunto": "piloto", "evaluador": "M1", "sesion": 1,
                               "latido": 9, "t_R_s": 18.25, "estado": "no_medible", "notas": "artefacto"}), start=2):
        for k, v in vals.items():
            ws.cell(r, col[k], v)
    wb.save(p)
    issues = []
    b = C.read_table(p, issues)
    assert not [i for i in issues if i["nivel"] in ("error", "rechazado")], issues
    assert len(b) == 2 and b[0].points["QRS_inicio"] == pytest.approx(12.46) and b[0].intervals["QT"] == C.NM
    assert b[0].latido == "3" and b[0].sesion == "1" and b[1].estado == "no_medible"


def test_umbrales_por_variable():
    m, a = _qt_pairs({"A": [12, 25]})
    res = C.compare(m, a, umbral_ms={"QT": 10.0}, n_boot=50)
    assert _qt(res)["n_discordantes"] == 2 and _qt(res)["umbral_discordancia_ms"] == 10.0
    assert _qt(C.compare(m, a, umbral_ms=20.0, n_boot=50))["n_discordantes"] == 1
