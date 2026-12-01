"""1.2.0: motor estadístico tipo Prism (analysis/stats.py) frente a bibliotecas independientes.

Los valores esperados se calcularon el 25-11-2026 con statsmodels 0.15.0, pingouin 0.7.0 y scikit-posthocs 0.18.0
en un entorno aparte (no son dependencias del programa). Datos inventados para la prueba."""
import numpy as np
import pytest

from efanalyzer.analysis import stats as ST

G = {"Control": [62.1, 58.4, 60.9, 65.2, 59.7, 61.3, 63.0],
     "Fructosa": [68.5, 71.2, 66.9, 73.4, 69.8, 70.1],
     "Fructosa+X": [64.0, 62.2, 66.8, 61.5, 65.9, 63.7, 67.1, 60.8]}
TWO = {"Control": G["Control"], "Fructosa": G["Fructosa"]}
M = np.array([[45, 50, 55, 70], [42, 42, 45, 60], [36, 41, 43, 62], [39, 35, 40, 51], [51, 55, 59, 77],
              [44, 49, 56, 69]], float)
RM = {f"T{j}": list(M[:, j]) for j in range(4)}
REL = 1e-6


def _pair(res, a, b):
    return next(c for c in res.comparaciones if {c.a, c.b} == {a, b})


def test_t_student_y_welch():
    r = ST.analyze_columns(TWO, "t_student")
    assert r.estadistico == pytest.approx(6.841595756800409, rel=REL)
    assert r.p == pytest.approx(2.795115849652365e-05, rel=REL)
    assert r.gl == "11"
    w = ST.analyze_columns(TWO, "t_welch")
    assert w.estadistico == pytest.approx(6.838298544406027, rel=REL)
    assert w.extra["gl"] == pytest.approx(10.675807144420226, rel=REL)
    assert w.p == pytest.approx(3.264025650982785e-05, rel=REL)
    # diferencia B − A e intervalo de confianza como Prism
    assert r.extra["diferencia"] == pytest.approx(np.mean(G["Fructosa"]) - np.mean(G["Control"]))
    assert r.extra["ic_inf"] < r.extra["diferencia"] < r.extra["ic_sup"]


def test_mann_whitney():
    r = ST.analyze_columns(TWO, "mann_whitney")
    assert r.p == pytest.approx(0.0011655011655011655, rel=REL)


def test_anova_y_tukey():
    r = ST.analyze_columns(G, "anova1", "tukey")
    assert r.estadistico == pytest.approx(22.822214452505502, rel=1e-9)
    assert r.gl == "2, 18"
    expected = {("Control", "Fructosa"): 9.416062355827037e-06, ("Control", "Fructosa+X"): 0.12076745187609594,
                ("Fructosa", "Fructosa+X"): 0.00038988980646115223}
    for (a, b), p in expected.items():
        assert _pair(r, a, b).p == pytest.approx(p, rel=1e-4)


def test_anova_welch_y_games_howell():
    r = ST.analyze_columns(G, "anova_welch")
    assert r.estadistico == pytest.approx(22.951070973535657, rel=REL)
    assert r.extra["gl_dentro"] == pytest.approx(11.67160512898659, rel=REL)
    assert r.p == pytest.approx(9.02071134610506e-05, rel=1e-5)
    for a, b, p in (("Control", "Fructosa", 8.852301131545559e-05), ("Control", "Fructosa+X", 0.13377463770255815),
                    ("Fructosa", "Fructosa+X", 0.0013651722135509248)):
        assert _pair(r, a, b).p == pytest.approx(p, rel=1e-3)


def test_kruskal_y_dunn():
    r = ST.analyze_columns(G, "kruskal")
    for (a, b), p in {("Control", "Fructosa"): 0.0007699831064175325, ("Control", "Fructosa+X"): 0.5087959483518709,
                      ("Fructosa", "Fructosa+X"): 0.04291387448536383}.items():
        assert _pair(r, a, b).p == pytest.approx(p, rel=REL)


def test_ajustes_sidak_y_holm_sidak():
    p0 = [0.01, 0.04, 0.03, 0.20]
    assert ST._adjust(p0, "sidak") == pytest.approx([0.03940399, 0.15065344, 0.11470719, 0.5904], rel=REL)
    assert ST._adjust(p0, "holm_sidak") == pytest.approx([0.03940399, 0.087327, 0.087327, 0.2], rel=REL)
    assert ST._adjust(p0, "bonferroni") == pytest.approx([0.04, 0.16, 0.12, 0.8])


def test_anova_medidas_repetidas_greenhouse_geisser():
    r = ST.analyze_columns(RM, "anova_mr")
    assert r.estadistico == pytest.approx(86.15763546798024, rel=REL)
    assert r.extra["p_sin_corregir"] == pytest.approx(1.1062023325212364e-09, rel=1e-5)
    assert r.extra["epsilon_gg"] == pytest.approx(0.4492178557802358, rel=REL)
    assert r.p == pytest.approx(2.7842995923449977e-05, rel=1e-5)


def test_friedman():
    r = ST.analyze_columns(RM, "friedman")
    assert r.estadistico == pytest.approx(16.93220338983051, rel=REL)
    assert r.p == pytest.approx(0.0007297984566897107, rel=REL)
    assert len(r.comparaciones) == 6 and all(0 <= c.p <= 1 for c in r.comparaciones)


def test_anova_dos_vias_tipo_iii_desbalanceada():
    rows = [("4 sem", "Control", v) for v in (60.1, 61.8, 59.2, 62.4)] + \
           [("4 sem", "Fructosa", v) for v in (64.0, 66.3, 63.1, 65.7, 67.2)] + \
           [("8 sem", "Control", v) for v in (61.0, 60.2, 63.5)] + \
           [("8 sem", "Fructosa", v) for v in (70.4, 72.8, 69.9, 74.1, 71.0, 73.3)]
    r = ST.anova_twoway(rows)
    t = {x["fuente"]: x for x in r["tabla"]}
    for name, ref in (("Factor de filas", (56.84000292397702, 20.682790963772902, 0.00045557723266912727)),
                      ("Factor de columnas", (228.54760526316116, 83.16330228292155, 2.8895069378934453e-07)),
                      ("Interacción", (37.45392105263131, 13.628634413360533, 0.0024167235501336617))):
        assert t[name]["SS"] == pytest.approx(ref[0], rel=1e-9)
        assert t[name]["F"] == pytest.approx(ref[1], rel=1e-9)
        assert t[name]["p"] == pytest.approx(ref[2], rel=1e-6)
    assert t["Residual"]["SS"] == pytest.approx(38.47449999999989, rel=1e-9)
    assert {c["fila"] for c in r["comparaciones"]} == {"4 sem", "8 sem"}


def test_anova_dos_vias_celda_vacia_se_explica():
    with pytest.raises(ValueError, match="Celdas sin datos"):
        ST.anova_twoway([("a", "x", 1.0), ("a", "x", 2.0), ("a", "y", 3.0), ("a", "y", 4.0), ("b", "x", 5.0),
                         ("b", "x", 6.0)])


def test_dunnett_frente_al_control():
    r = ST.analyze_columns(G, "anova1", "dunnett", control="Control")
    assert {(c.a, c.b) for c in r.comparaciones} == {("Control", "Fructosa"), ("Control", "Fructosa+X")}
    c = _pair(r, "Control", "Fructosa")
    assert c.diferencia == pytest.approx(np.mean(G["Control"]) - np.mean(G["Fructosa"]))
    assert c.ic_inf < c.diferencia < c.ic_sup and c.p < 0.001


def test_simbolos_y_formato_p():
    assert ST.stars(0.00005) == "****" and ST.stars(0.0005) == "***" and ST.stars(0.005) == "**"
    assert ST.stars(0.03) == "*" and ST.stars(0.2) == "ns" and ST.stars(0.2, show_ns=False) == ""
    assert ST.stars(0.00005, "apa") == "***"
    assert ST.stars(0.03, symbol="†") == "†"
    assert ST.fmt_p(0.00001) == "<0.0001" and ST.fmt_p(0.03123) == "0.0312"


def test_descriptivos_como_prism():
    d = ST.describe([1, 2, 3, 4, 5, 6, 7, 8])
    assert d["n"] == 8 and d["media"] == 4.5 and d["mediana"] == 4.5
    assert d["q1"] == pytest.approx(2.25) and d["q3"] == pytest.approx(6.75)  # percentiles de Prism (método 6)
    assert d["eem"] == pytest.approx(np.std(range(1, 9), ddof=1) / np.sqrt(8))
    assert ST.describe(["", None, "abc", "3,5"])["media"] == 3.5  # coma decimal y celdas vacías


def test_recomendacion():
    test, why = ST.recommend(G, paired_design=False)
    assert test == "anova1" and why
    skew = {"A": [1, 1.1, 1.2, 1.0, 1.1, 9.0, 1.05, 1.15], "B": [2, 2.1, 2.2, 2.0, 2.3, 2.1, 2.2, 2.05]}
    assert ST.recommend(skew, False)[0] == "mann_whitney"
    assert ST.recommend(RM, True)[0] in ("anova_mr", "friedman")


def test_pareado_descarta_filas_incompletas():
    r = ST.analyze_columns({"Antes": [1.0, 2.0, 3.0, 4.0, None], "Despues": [1.5, 2.6, 3.2, 4.9, 5.0]}, "t_pareada")
    assert r.descriptivos["Antes"]["n"] == 4
    assert any("1 fila" in a for a in r.avisos)


def test_errores_claros():
    with pytest.raises(ValueError, match="exactamente 2"):
        ST.analyze_columns(G, "t_student")
    with pytest.raises(ValueError, match="al menos 2 valores"):
        ST.analyze_columns({"A": [1.0], "B": [2.0, 3.0]}, "t_student")
