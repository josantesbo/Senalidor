"""E101: reutilizar el desplazamiento de los latidos no afectados no cambia ningún resultado de la calidad. SINTÉTICO."""
import copy
import json

import numpy as np
import pytest

from efanalyzer.analysis import ecg_quality as EQ
from efanalyzer.synthetic import difficult_ecg as D
from efanalyzer.synthetic.generators import synthetic_ecg


def _txt(rep):
    return json.dumps(rep, sort_keys=True, default=str)


def _secuencia(x, fs, species, r):
    """Mueve R uno a uno, incluidos extremos, un R duplicado cercano y uno eliminado."""
    rng = np.random.default_rng(5)
    out = [r.copy()]
    cur = r.copy()
    for _ in range(12):
        k = int(rng.integers(0, cur.size))
        cur = cur.copy()
        cur[k] = np.clip(cur[k] + int(rng.integers(-4, 5)), 0, x.size - 1)
        cur = np.sort(cur)
        out.append(cur)
    out.append(np.delete(cur, cur.size // 2))
    out.append(np.sort(np.append(cur, min(int(cur[3]) + 3, x.size - 1))))
    return out


@pytest.mark.parametrize("species,hr", [("humano", 72), ("rata", 330), ("raton", 600)])
@pytest.mark.parametrize("noise", [0.005, 0.15])
def test_identico_con_y_sin_memoria(species, hr, noise):
    fs = 1000.0
    _, x, t = synthetic_ecg(fs=fs, duration=25.0, hr_bpm=hr, species=species, noise_sd=noise, rr_jitter_ms=4.0, seed=9)
    r = np.round(np.asarray(t["r_times_s"]) * fs).astype(np.int64)
    memoria = {}
    for idx in _secuencia(x, fs, species, r):
        assert _txt(EQ.assess(x, fs, 0.0, species, idx, shift_cache=memoria)) == _txt(EQ.assess(x, fs, 0.0, species, idx))


def test_identico_en_senal_dificil():
    g = D.generate("ruido_blanco_extremo", "rata", 33, duration=12.0)
    x, fs = g["x"], g["fs"]
    r = np.arange(int(0.2 * fs), x.size - int(0.2 * fs), int(0.17 * fs), dtype=np.int64)
    memoria = {}
    for idx in _secuencia(x, fs, "rata", r):
        assert _txt(EQ.assess(x, fs, 0.0, "rata", idx, shift_cache=memoria)) == _txt(EQ.assess(x, fs, 0.0, "rata", idx))


def test_mover_un_r_solo_recalcula_su_entorno(monkeypatch):
    fs = 1000.0
    _, x, t = synthetic_ecg(fs=fs, duration=40.0, hr_bpm=330, species="rata", noise_sd=0.005, seed=2)
    r = np.round(np.asarray(t["r_times_s"]) * fs).astype(np.int64)
    memoria = {}
    EQ.assess(x, fs, 0.0, "rata", r, shift_cache=memoria)
    real, n = EQ._compute_local_shift, []

    def contar(*a):
        n.append(1)
        return real(*a)
    monkeypatch.setattr(EQ, "_compute_local_shift", contar)
    r2 = copy.copy(r)
    r2[r.size // 2] += 1
    EQ.assess(x, fs, 0.0, "rata", r2, shift_cache=memoria)
    assert 0 < len(n) <= 9  # el latido movido y sus 4 vecinos a cada lado
