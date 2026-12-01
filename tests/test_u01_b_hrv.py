"""U01 (puerta GB): núcleo HRV temporal (`analysis/hrv.py`), sin interfaz.

Casos canónicos calculados a mano (en el comentario de cada prueba) y propiedades frente a una implementación de
referencia escrita aparte, con bucles explícitos sobre los índices originales.
"""
import math

import numpy as np
import pytest

from efanalyzer.analysis import hrv as H

# RR = 200, 206, 205, 200, 206 ms (rata, fs = 1000 Hz)
R_BASE = [0.000, 0.200, 0.406, 0.611, 0.811, 1.017]
LOOSE = H.HRVPolicy(min_nn_sdnn=2, min_pairs_rmssd=1)


def test_caso_canonico_rata():
    # |ΔNN| = 6, 1, 5, 6 → NN5 = 2 (el 5 exacto no cuenta), pares = 4, pNN5 = 50 %; NN10 = 0 → 0 %
    h = H.analyze(R_BASE, fs=1000.0, species="rata", policy=LOOSE)
    assert h["n_RR"] == 5 and h["n_NN"] == 5 and h["n_pares_elegibles"] == 4
    assert h["NNx"]["NN5"]["NNx"] == 2 and h["NNx"]["NN5"]["pNNx_pct"] == 50.0
    assert h["NNx"]["NN10"]["NNx"] == 0 and h["NNx"]["NN10"]["pNNx_pct"] == 0.0
    assert h["AVNN_ms"] == pytest.approx(203.4)
    assert h["SDNN_ms"] == pytest.approx(math.sqrt(39.2 / 4))
    assert h["RMSSD_ms"] == pytest.approx(math.sqrt(98 / 4))
    assert h["FC_media_lpm"] == pytest.approx(60000 / 203.4)
    assert h["umbrales_ms"] == [5.0, 10.0] and h["n_segmentos_validos"] == 1


def test_igualdad_exacta_al_umbral_no_cuenta_aunque_la_coma_flotante_diga_5_000000001():
    # 0.611 − 0.406 = 0.20500000000000002 en coma flotante: en muestras la diferencia es exactamente 5
    h = H.analyze([0.0, 0.200, 0.405, 0.610], fs=1000.0, species="rata", policy=LOOSE)
    # RR = 200, 205, 205 → |Δ| = 5, 0 → NN5 = 0
    assert h["NNx"]["NN5"]["NNx"] == 0
    # sin fs se compara en ms redondeados a 1e-6
    assert H.analyze([0.0, 0.200, 0.405, 0.610], species="rata", policy=LOOSE)["NNx"]["NN5"]["NNx"] == 0


@pytest.mark.parametrize("species,x", [("humano", 50.0), ("raton", 6.0), ("rata", 10.0)])
def test_por_encima_igual_y_por_debajo(species, x):
    fs = 1000.0
    for delta, expected in ((x + 1, 1), (x, 0), (x - 1, 0)):
        rr0 = 1000.0 if species == "humano" else 150.0
        rr = [rr0, rr0 + delta]
        r = np.concatenate([[0.0], np.cumsum(rr) / 1000.0])
        h = H.analyze(r, fs=fs, species=species, policy=H.HRVPolicy(min_pairs_rmssd=1, ectopic_pct=90))
        assert h["NNx"][f"NN{x:g}"]["NNx"] == expected, (delta, h["NNx"])


def test_latido_excluido_no_une_intervalos_no_adyacentes():
    # latido 3 excluido → RR 3 (205) y RR 4 (200) fuera; NN = 200, 206, 206 (este último tras el hueco)
    h = H.analyze(R_BASE, fs=1000.0, species="rata", excluded_beats=[3], policy=LOOSE)
    assert h["n_NN"] == 3 and h["n_pares_elegibles"] == 1 and h["n_segmentos_validos"] == 2
    # solo el par (200, 206): NN5 = 1 de 1. «dropna() y diferenciar» daría 2 pares y pNN5 = 50 %
    assert h["NNx"]["NN5"]["NNx"] == 1 and h["NNx"]["NN5"]["pNNx_pct"] == 100.0
    assert h["excluidos_por_causa"] == {H.C_LATIDO_EXCLUIDO: 2}


def test_sin_latidos_uno_y_dos_intervalos():
    for r in ([], [0.1], [0.1, 0.3]):
        h = H.analyze(r, fs=1000.0, species="rata")
        assert h["n_pares_elegibles"] == 0
        assert h["NNx"]["NN5"]["pNNx_pct"] is None and h["NNx"]["NN5"]["NNx"] is None
        assert h["NNx"]["NN5"]["motivo_no_evaluable"] == "sin pares sucesivos elegibles"
        assert h["RMSSD_ms"] is None and h["SDNN_ms"] is None
    h = H.analyze([0.1, 0.3, 0.5], fs=1000.0, species="rata")
    assert h["n_pares_elegibles"] == 1 and h["NNx"]["NN5"]["pNNx_pct"] == 0.0  # cero medido, no ausencia


def test_minimos_explicitos_de_datos():
    h = H.analyze(R_BASE, fs=1000.0, species="rata")  # mínimos por defecto: 10 NN y 10 pares
    assert h["SDNN_ms"] is None and "mínimo 10" in h["motivos_no_disponible"]["SDNN_ms"]
    assert h["RMSSD_ms"] is None and "mínimo 10" in h["motivos_no_disponible"]["RMSSD_ms"]
    assert h["NNx"]["NN5"]["pNNx_pct"] == 50.0  # pNNx sí (con aviso de pocos pares)
    assert any("pares sucesivos elegibles" in w for w in h["advertencias"])


def test_especie_no_confirmada_bloquea_nnx_salvo_umbral_explicito():
    h = H.analyze(R_BASE, fs=1000.0, species=None, policy=LOOSE)
    assert h["NNx"] == {} and h["umbrales_ms"] == []
    assert any("Especie no confirmada" in w for w in h["advertencias"])
    assert h["AVNN_ms"] == pytest.approx(203.4)  # lo que no depende de la especie sí se calcula
    pol = H.HRVPolicy(thresholds_ms=(5.0,), min_pairs_rmssd=1)
    h = H.analyze(R_BASE, fs=1000.0, species=None, policy=pol)
    assert h["NNx"]["NN5"]["NNx"] == 2 and "usuario" in h["origen_umbrales"]


def test_umbrales_por_especie():
    assert H.species_thresholds("humano") == (50.0, 20.0)
    assert H.species_thresholds("rata") == (5.0, 10.0)
    assert H.species_thresholds("raton") == (5.0, 6.0)
    assert H.species_thresholds(None) is None and H.species_thresholds("perro") is None


def test_discontinuidad_corta_la_adyacencia():
    h = H.analyze(R_BASE, fs=1000.0, species="rata", gaps=[(0.50, 0.55)], policy=LOOSE)
    assert h["excluidos_por_causa"] == {H.C_DISCONTINUIDAD: 1}
    assert h["n_pares_elegibles"] == 2 and h["n_segmentos_validos"] == 2


def test_duplicados_y_no_finitos():
    r = [0.0, 0.2, 0.2, 0.4, float("nan"), 0.8, 1.0]
    h = H.analyze(r, fs=1000.0, species="rata", policy=LOOSE)
    c = h["excluidos_por_causa"]
    assert c[H.C_NO_POSITIVO] == 1 and c[H.C_NO_FINITO] == 2 and h["n_R_no_finitos"] == 1
    assert all(it["rr_ms"] is None or it["rr_ms"] > 0 for it in h["intervalos"] if it["nn"])


def test_latido_faltante_y_ectopico():
    rr = [200] * 6 + [400] + [200] * 6          # un R no detectado
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0
    h = H.analyze(r, fs=1000.0, species="rata", policy=LOOSE)
    assert h["excluidos_por_causa"] == {H.C_FALTANTE: 1} and h["n_segmentos_validos"] == 2
    rr = [200] * 6 + [140, 260] + [200] * 6    # extrasístole con pausa compensadora
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0
    h = H.analyze(r, fs=1000.0, species="rata", policy=LOOSE)
    assert h["excluidos_por_causa"] == {H.C_ATIPICO: 2}
    assert h["NNx"]["NN5"]["NNx"] == 0  # ningún par cruza la extrasístole


def test_frecuencia_alta_y_ruido_no_rompen_el_calculo():
    rng = np.random.default_rng(3)
    rr = 100 + rng.normal(0, 4, 3000)            # ratón ~600 lpm, 5 min
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0
    h = H.analyze(r, fs=2000.0, species="raton")
    assert h["n_NN"] > 2900 and 0 <= h["NNx"]["NN5"]["pNNx_pct"] <= 100
    assert h["NNx"]["NN6"]["NNx"] <= h["NNx"]["NN5"]["NNx"]


def test_ventanas_y_ventana_incompleta():
    rr = [200, 203] * 25                         # 10,075 s
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0
    h = H.analyze(r, fs=1000.0, species="rata", policy=H.HRVPolicy(window_s=4.0, min_pairs_rmssd=1),
                  t_start=0.0, t_end=float(r[-1]))
    wins = h["ventanas"]
    assert [w["ventana"] for w in wins] == [1, 2, 3] and [w["completa"] for w in wins] == [True, True, False]
    assert all(w["NNx"]["NN5"]["NNx"] == 0 for w in wins)  # |Δ| = 3 ms
    assert sum(w["n_pares_elegibles"] for w in wins) <= h["n_pares_elegibles"]
    assert any("incompleta" in w for w in h["advertencias"])


def test_frecuencias_de_muestreo_distintas_y_cuantizacion():
    r = np.array(R_BASE)
    a = H.analyze(r, fs=1000.0, species="rata", policy=LOOSE)
    b = H.analyze(r, fs=2000.0, species="rata", policy=LOOSE)
    assert a["NNx"]["NN5"] == b["NNx"]["NN5"]
    c = H.analyze(np.round(r * 200) / 200, fs=200.0, species="rata", policy=LOOSE)
    assert any("cuantización" in w for w in c["advertencias"]) and c["resolucion_ms"] == 5.0


def test_aviso_de_intervalo_orientativo_no_excluye():
    rr = [150.0] * 12                             # 400 lpm: fuera del orientativo humano
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0
    h = H.analyze(r, fs=1000.0, species="humano")
    assert h["n_NN"] == 12 and any("orientativo" in w for w in h["advertencias"])


def test_fila_resumen_y_huecos_nan():
    h = H.analyze(R_BASE, fs=1000.0, species="rata", policy=LOOSE)
    row = H.summary_row(h)
    assert row["pNN5_pct"] == 50.0 and row["pNN5_denominador"] == 4 and row["n_NN"] == 5
    assert row["hrv_version"] == H.HRV_VERSION
    y = np.ones(100)
    y[10:20] = np.nan
    (g,) = H.nan_gaps(y, 100.0, 0.0)
    assert g[0] == pytest.approx(0.09) and g[1] == pytest.approx(0.20)


# --------------------------------------------------------------------- propiedades
def _reference(rr_ms, nn_mask, x):
    """Implementación independiente: pares por índice original, comparación en enteros (ms enteros)."""
    pairs = cnt = 0
    for i in range(len(rr_ms) - 1):
        if nn_mask[i] and nn_mask[i + 1]:
            pairs += 1
            if abs(rr_ms[i + 1] - rr_ms[i]) > x:
                cnt += 1
    return cnt, pairs


@pytest.mark.parametrize("seed", range(25))
def test_propiedad_frente_a_referencia(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(0, 60))
    rr = rng.integers(150, 260, n).astype(int)        # ms enteros, fs = 1000 → muestras exactas
    r = np.concatenate([[0], np.cumsum(rr)]) / 1000.0 if n else np.array([0.0])
    excl = set(rng.choice(np.arange(n + 1), size=min(3, n + 1), replace=False).tolist()) if n else set()
    pol = H.HRVPolicy(ectopic_pct=1000.0, missing_factor=1000.0, min_pairs_rmssd=1)  # solo exclusiones del usuario
    h = H.analyze(r, fs=1000.0, species="rata", excluded_beats=excl, policy=pol)
    mask = [not (i in excl or (i + 1) in excl) for i in range(n)]
    for x in (5.0, 10.0):
        cnt, pairs = _reference(list(rr), mask, x)
        d = h["NNx"][f"NN{x:g}"]
        assert d["denominador"] == pairs
        assert d["NNx"] == (cnt if pairs else None)
        assert d["pNNx_pct"] == (100.0 * cnt / pairs if pairs else None)
    assert h["NNx"]["NN10"]["NNx"] is None or h["NNx"]["NN10"]["NNx"] <= h["NNx"]["NN5"]["NNx"]
    assert h["n_NN"] == sum(mask)
