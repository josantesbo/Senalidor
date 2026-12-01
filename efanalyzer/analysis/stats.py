"""1.2.0: análisis estadístico al estilo de GraphPad Prism, sin interfaz (la página está en gui/stats_page.py).

Diseños:
- Columnas (un factor): k grupos de valores independientes, o pareados / medidas repetidas (cada fila es un sujeto).
- Agrupado (dos factores): tabla larga (factor de filas, factor de columnas, valor), ANOVA de dos vías ordinaria.

Pruebas (nombres como en Prism):
- 2 grupos independientes: t de Student no pareada, t de Welch, U de Mann-Whitney.
- 2 grupos pareados: t pareada, rangos con signo de Wilcoxon.
- k grupos independientes: ANOVA de una vía, ANOVA de Welch, Kruskal-Wallis.
- k grupos pareados: ANOVA de medidas repetidas (con épsilon de Greenhouse-Geisser), Friedman.
- Comparaciones múltiples: Tukey, Šidák, Holm-Šidák, Bonferroni, Dunnett (frente al control), LSD de Fisher (sin
  corregir), Games-Howell (tras Welch), Dunn (tras Kruskal-Wallis o Friedman).
- Descriptivos: n, media, DE, EEM, IC 95 %, mediana, cuartiles, mín., máx., CV; normalidad de Shapiro-Wilk;
  igualdad de varianzas de Brown-Forsythe (y prueba F para 2 grupos).

Los valores se verifican contra statsmodels, pingouin y scikit-posthocs en tests/test_e120_estadistica.py.
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np

ALPHA = 0.05
NO_VAR = ("No hay variación dentro de los grupos (todos los valores de cada grupo son iguales): la prueba no se "
          "puede calcular.")

TESTS = {
    # clave: (nombre visible, diseño, grupos mínimos, grupos máximos (None = sin límite), paramétrica)
    "t_student": ("t de Student no pareada", "independiente", 2, 2, True),
    "t_welch": ("t de Welch no pareada (sin suponer varianzas iguales)", "independiente", 2, 2, True),
    "mann_whitney": ("U de Mann-Whitney", "independiente", 2, 2, False),
    "t_pareada": ("t pareada", "pareado", 2, 2, True),
    "wilcoxon": ("Rangos con signo de Wilcoxon", "pareado", 2, 2, False),
    "anova1": ("ANOVA de una vía", "independiente", 2, None, True),
    "anova_welch": ("ANOVA de Welch", "independiente", 2, None, True),
    "kruskal": ("Kruskal-Wallis", "independiente", 2, None, False),
    "anova_mr": ("ANOVA de una vía de medidas repetidas", "pareado", 2, None, True),
    "friedman": ("Friedman", "pareado", 3, None, False),
}

POSTHOC = {
    "tukey": "Tukey",
    "sidak": "Šidák",
    "holm_sidak": "Holm-Šidák",
    "bonferroni": "Bonferroni",
    "dunnett": "Dunnett (frente al control)",
    "fisher": "LSD de Fisher (sin corregir)",
    "games_howell": "Games-Howell",
    "dunn": "Dunn",
}

# comparaciones múltiples que admite cada prueba ómnibus (la primera es la predeterminada, como en Prism)
POSTHOC_FOR = {
    "anova1": ("tukey", "sidak", "holm_sidak", "bonferroni", "dunnett", "fisher"),
    "anova_welch": ("games_howell", "dunnett"),
    "kruskal": ("dunn",),
    "anova_mr": ("tukey", "sidak", "holm_sidak", "bonferroni", "dunnett", "fisher"),
    "friedman": ("dunn",),
}


# ============================================================================ utilidades
def clean(values) -> np.ndarray:
    """Valores numéricos finitos (texto vacío, None y NaN fuera)."""
    out = []
    for v in values:
        if v is None:
            continue
        if isinstance(v, str):
            v = v.strip().replace(",", ".")
            if not v:
                continue
            try:
                v = float(v)
            except ValueError:
                continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f):
            out.append(f)
    return np.asarray(out, dtype=float)


def fmt_p(p: float | None) -> str:
    """Valor p como lo muestra Prism: «<0.0001» o 4 decimales."""
    if p is None or not np.isfinite(p):
        return "N/D"
    if p < 0.0001:
        return "<0.0001"
    return f"{p:.4f}"


def stars(p: float | None, style: str = "gp", symbol: str = "*", show_ns: bool = True) -> str:
    """Símbolo de significancia. gp (Prism): ns, * <0.05, ** <0.01, *** <0.001, **** <0.0001.
    apa: ns, * <0.05, ** <0.01, *** <0.001. `symbol` permite otro carácter (p. ej. † para la t)."""
    if p is None or not np.isfinite(p):
        return ""
    cuts = (0.0001, 0.001, 0.01, 0.05) if style == "gp" else (0.001, 0.01, 0.05)
    n = sum(1 for c in cuts if p < c)
    if n == 0:
        return "ns" if show_ns else ""
    return symbol * n


def stars_legend(style: str = "gp", symbol: str = "*") -> str:
    if style == "gp":
        return (f"ns: p ≥ 0.05; {symbol}: p < 0.05; {symbol * 2}: p < 0.01; {symbol * 3}: p < 0.001; "
                f"{symbol * 4}: p < 0.0001")
    return f"ns: p ≥ 0.05; {symbol}: p < 0.05; {symbol * 2}: p < 0.01; {symbol * 3}: p < 0.001"


def _f(x):
    return None if x is None or not np.isfinite(x) else float(x)


# ============================================================================ descriptivos
def describe(values) -> dict:
    v = clean(values)
    n = int(v.size)
    d = {"n": n, "media": None, "de": None, "eem": None, "ic95_inf": None, "ic95_sup": None, "mediana": None,
         "q1": None, "q3": None, "minimo": None, "maximo": None, "cv_pct": None, "suma": None}
    if n == 0:
        return d
    from scipy import stats as S
    m = float(np.mean(v))
    d.update(media=m, mediana=float(np.median(v)), minimo=float(v.min()), maximo=float(v.max()), suma=float(v.sum()))
    # cuartiles como Prism (método 6 de Hyndman y Fan, «weibull»)
    if n >= 2:
        d["q1"], d["q3"] = (float(x) for x in np.percentile(v, [25, 75], method="weibull"))
    else:
        d["q1"] = d["q3"] = m
    if n >= 2:
        sd = float(np.std(v, ddof=1))
        se = sd / math.sqrt(n)
        tq = float(S.t.ppf(0.975, n - 1))
        d.update(de=sd, eem=se, ic95_inf=m - tq * se, ic95_sup=m + tq * se,
                 cv_pct=(sd / abs(m) * 100.0) if m != 0 else None)
    return d


def normality(values) -> dict:
    """Shapiro-Wilk (Prism lo recomienda; necesita n ≥ 3)."""
    v = clean(values)
    if v.size < 3:
        return {"prueba": "Shapiro-Wilk", "W": None, "p": None, "normal": None, "nota": "n < 3: no se puede probar"}
    if np.ptp(v) == 0:
        return {"prueba": "Shapiro-Wilk", "W": None, "p": None, "normal": None, "nota": "todos los valores iguales"}
    from scipy import stats as S
    r = S.shapiro(v)
    return {"prueba": "Shapiro-Wilk", "W": float(r.statistic), "p": float(r.pvalue), "normal": bool(r.pvalue >= ALPHA),
            "nota": ""}


def equal_variances(groups: list[np.ndarray]) -> dict:
    """Brown-Forsythe (Levene con mediana), como Prism en el ANOVA; con 2 grupos, además la prueba F."""
    from scipy import stats as S
    gs = [g for g in groups if g.size >= 2]
    out = {"brown_forsythe_F": None, "brown_forsythe_p": None, "F": None, "F_p": None}
    if len(gs) < 2 or all(np.ptp(g) == 0 for g in gs):
        return out
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        bf = S.levene(*gs, center="median")
    out.update(brown_forsythe_F=_f(bf.statistic), brown_forsythe_p=_f(bf.pvalue))
    if len(gs) == 2:
        a, b = gs
        va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
        if va > 0 and vb > 0:
            if va >= vb:
                F, d1, d2 = va / vb, a.size - 1, b.size - 1
            else:
                F, d1, d2 = vb / va, b.size - 1, a.size - 1
            out.update(F=float(F), F_dfn=d1, F_dfd=d2, F_p=float(min(1.0, 2 * S.f.sf(F, d1, d2))))
    return out


# ============================================================================ resultado
@dataclass
class Comparison:
    a: str
    b: str
    diferencia: float | None  # media(a) − media(b) (o diferencia de rangos medios en Dunn)
    ic_inf: float | None
    ic_sup: float | None
    estadistico: float | None
    p_sin_ajustar: float | None
    p: float | None  # ajustada
    nombre_estadistico: str = "t"

    def to_dict(self):
        return dict(self.__dict__)


@dataclass
class Result:
    prueba: str
    nombre: str
    diseno: str
    grupos: list[str]
    descriptivos: dict
    estadistico: float | None = None
    nombre_estadistico: str = ""
    gl: str = ""
    p: float | None = None
    extra: dict = field(default_factory=dict)  # efecto, IC, R², épsilon, etc.
    posthoc: str | None = None
    comparaciones: list[Comparison] = field(default_factory=list)
    supuestos: dict = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    alpha: float = ALPHA

    def significant(self) -> bool | None:
        return None if self.p is None else self.p < self.alpha

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["comparaciones"] = [c.to_dict() for c in self.comparaciones]
        return d


# ============================================================================ dos grupos
def _ci_diff_t(diff, se, df, conf=0.95):
    from scipy import stats as S
    q = float(S.t.ppf(0.5 + conf / 2, df))
    return diff - q * se, diff + q * se


def two_unpaired(a, b, welch: bool = False) -> dict:
    """Diferencia = media(b) − media(a), como Prism (columna B menos columna A)."""
    from scipy import stats as S
    a, b = clean(a), clean(b)
    na, nb = a.size, b.size
    ma, mb = np.mean(a), np.mean(b)
    va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
    diff = float(mb - ma)
    if welch:
        se = math.sqrt(va / na + vb / nb)
        df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    else:
        sp2 = ((na - 1) * va + (nb - 1) * vb) / (na + nb - 2)
        se = math.sqrt(sp2 * (1 / na + 1 / nb))
        df = na + nb - 2
    t = diff / se if se > 0 else float("nan")
    p = float(2 * S.t.sf(abs(t), df)) if np.isfinite(t) else None
    lo, hi = _ci_diff_t(diff, se, df)
    sp = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    d = diff / sp if sp > 0 else None
    g = d * (1 - 3 / (4 * (na + nb) - 9)) if d is not None else None
    r2 = t * t / (t * t + df) if np.isfinite(t) else None
    return {"t": _f(t), "gl": float(df), "p": p, "diferencia": diff, "ic_inf": lo, "ic_sup": hi, "eem_dif": se,
            "d_cohen": _f(d) if d is not None else None, "g_hedges": _f(g) if g is not None else None,
            "R2": _f(r2) if r2 is not None else None}


def mann_whitney(a, b) -> dict:
    from scipy import stats as S
    a, b = clean(a), clean(b)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = S.mannwhitneyu(a, b, alternative="two-sided", method="auto")
    u = float(min(r.statistic, a.size * b.size - r.statistic))
    # diferencia de medianas (Prism) y tamaño de efecto r = 1 − 2U/(n1·n2) (correlación biserial de rangos)
    rbc = 1 - 2 * float(r.statistic) / (a.size * b.size)
    hl = float(np.median(np.subtract.outer(b, a)))  # estimador de Hodges-Lehmann de B − A
    return {"U": u, "p": float(r.pvalue), "diferencia_medianas": float(np.median(b) - np.median(a)),
            "hodges_lehmann": hl, "r_biserial": -rbc}


def paired(a, b) -> tuple[np.ndarray, np.ndarray, int]:
    """Pares completos (filas con ambos valores). Devuelve (a, b, filas descartadas)."""
    pa, pb, drop = [], [], 0
    for x, y in zip(a, b):
        cx, cy = clean([x]), clean([y])
        if cx.size and cy.size:
            pa.append(cx[0])
            pb.append(cy[0])
        elif cx.size or cy.size:
            drop += 1
    return np.asarray(pa), np.asarray(pb), drop


def two_paired_t(a, b) -> dict:
    from scipy import stats as S
    d = b - a
    n = d.size
    md, sd = float(np.mean(d)), float(np.std(d, ddof=1))
    se = sd / math.sqrt(n)
    t = md / se if se > 0 else float("nan")
    p = float(2 * S.t.sf(abs(t), n - 1)) if np.isfinite(t) else None
    lo, hi = _ci_diff_t(md, se, n - 1)
    r = float(np.corrcoef(a, b)[0, 1]) if n > 2 and np.ptp(a) > 0 and np.ptp(b) > 0 else None
    return {"t": _f(t), "gl": float(n - 1), "p": p, "diferencia": md, "ic_inf": lo, "ic_sup": hi, "eem_dif": se,
            "dz_cohen": md / sd if sd > 0 else None, "r_pares": r,
            "R2": _f(t * t / (t * t + n - 1)) if np.isfinite(t) else None}


def wilcoxon(a, b) -> dict:
    from scipy import stats as S
    d = b - a
    nz = d[d != 0]
    if nz.size == 0:
        return {"W": None, "p": None, "mediana_dif": 0.0, "nota": "todas las diferencias son cero"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = S.wilcoxon(a, b, zero_method="wilcox", alternative="two-sided", method="auto")
    ranks = S.rankdata(np.abs(nz))
    w_sum = float(np.sum(ranks[nz > 0]) - np.sum(ranks[nz < 0]))  # W de Prism: suma de rangos con signo
    return {"W": w_sum, "T": float(r.statistic), "p": float(r.pvalue), "mediana_dif": float(np.median(d)),
            "n_pares_no_cero": int(nz.size)}


# ============================================================================ comparaciones múltiples
def _adjust(pvals: list[float], method: str) -> list[float]:
    m = len(pvals)
    if method == "fisher":
        return list(pvals)
    if method == "bonferroni":
        return [min(1.0, p * m) for p in pvals]
    if method == "sidak":
        return [1 - (1 - p) ** m for p in pvals]
    if method == "holm_sidak":
        order = np.argsort(pvals)
        adj = [0.0] * m
        running = 0.0
        for rank, i in enumerate(order):
            running = max(running, 1 - (1 - pvals[i]) ** (m - rank))
            adj[i] = min(1.0, running)
        return adj
    raise ValueError(method)


def _pairs(names, control=None):
    if control is not None:
        return [(control, n) for n in names if n != control]
    return list(combinations(names, 2))


def posthoc_anova(groups: dict[str, np.ndarray], method: str, control: str | None = None,
                  mse: float | None = None, df: float | None = None) -> list[Comparison]:
    """Comparaciones tras el ANOVA de una vía ordinario. Diferencia = media(a) − media(b) (Prism: «A vs B» = A − B).
    Usa el cuadrado medio del error del ANOVA (todas las columnas), como Prism."""
    from scipy import stats as S
    names = list(groups)
    ns = {k: groups[k].size for k in names}
    means = {k: float(np.mean(groups[k])) for k in names}
    if mse is None:
        N = sum(ns.values())
        mse = sum(float(np.sum((g - np.mean(g)) ** 2)) for g in groups.values()) / (N - len(names))
        df = N - len(names)
    if method == "dunnett":
        control = control if control in names else names[0]
        others = [n for n in names if n != control]
        r = S.dunnett(*[groups[n] for n in others], control=groups[control])
        ci = r.confidence_interval(0.95)
        out = []
        for i, n in enumerate(others):
            diff = means[control] - means[n]
            se = math.sqrt(mse * (1 / ns[control] + 1 / ns[n]))
            out.append(Comparison(control, n, diff, -float(ci.high[i]), -float(ci.low[i]), diff / se,
                                  None, float(r.pvalue[i]), "q de Dunnett"))
        return out
    pairs = _pairs(names, control if (method != "tukey" and control in names) else None)
    out = []
    if method == "tukey":
        k = len(names)
        for a, b in pairs:
            diff = means[a] - means[b]
            se = math.sqrt(mse / 2 * (1 / ns[a] + 1 / ns[b]))  # Tukey-Kramer
            q = abs(diff) / se
            p = float(S.studentized_range.sf(q, k, df))
            qc = float(S.studentized_range.ppf(0.95, k, df))
            out.append(Comparison(a, b, diff, diff - qc * se, diff + qc * se, q, None, min(1.0, p), "q"))
        return out
    raw = []
    for a, b in pairs:
        diff = means[a] - means[b]
        se = math.sqrt(mse * (1 / ns[a] + 1 / ns[b]))
        t = diff / se
        raw.append((a, b, diff, se, t, float(2 * S.t.sf(abs(t), df))))
    adj = _adjust([r[5] for r in raw], method)
    m = len(raw)
    for (a, b, diff, se, t, p0), p in zip(raw, adj):
        conf = {"fisher": 0.95, "bonferroni": 1 - 0.05 / m}.get(method, (1 - 0.05) ** (1 / m))
        lo, hi = _ci_diff_t(diff, se, df, conf) if method != "holm_sidak" else (None, None)
        out.append(Comparison(a, b, diff, lo, hi, t, p0, p, "t"))
    return out


def games_howell(groups: dict[str, np.ndarray]) -> list[Comparison]:
    from scipy import stats as S
    names = list(groups)
    k = len(names)
    out = []
    for a, b in combinations(names, 2):
        ga, gb = groups[a], groups[b]
        va, vb = np.var(ga, ddof=1) / ga.size, np.var(gb, ddof=1) / gb.size
        diff = float(np.mean(ga) - np.mean(gb))
        se = math.sqrt((va + vb) / 2)
        df = (va + vb) ** 2 / (va ** 2 / (ga.size - 1) + vb ** 2 / (gb.size - 1))
        q = abs(diff) / se
        p = float(S.studentized_range.sf(q, k, df))
        qc = float(S.studentized_range.ppf(0.95, k, df))
        out.append(Comparison(a, b, diff, diff - qc * se, diff + qc * se, q, None, min(1.0, p), "q"))
    return out


def dunn_kw(groups: dict[str, np.ndarray], control: str | None = None) -> list[Comparison]:
    """Dunn tras Kruskal-Wallis, con corrección por empates y ajuste de Bonferroni (el «Dunn» de Prism).
    Diferencia = rango medio(a) − rango medio(b)."""
    from scipy import stats as S
    names = list(groups)
    allv = np.concatenate([groups[n] for n in names])
    ranks = S.rankdata(allv)
    N = allv.size
    _, counts = np.unique(allv, return_counts=True)
    tie = float(np.sum(counts ** 3 - counts))
    var0 = N * (N + 1) / 12.0 - tie / (12.0 * (N - 1))
    mr, pos = {}, 0
    for n in names:
        mr[n] = float(np.mean(ranks[pos:pos + groups[n].size]))
        pos += groups[n].size
    pairs = _pairs(names, control)
    m = len(pairs)
    out = []
    for a, b in pairs:
        se = math.sqrt(var0 * (1 / groups[a].size + 1 / groups[b].size))
        z = (mr[a] - mr[b]) / se
        p0 = float(2 * S.norm.sf(abs(z)))
        out.append(Comparison(a, b, mr[a] - mr[b], None, None, z, p0, min(1.0, p0 * m), "z"))
    return out


def dunn_friedman(mat: np.ndarray, names: list[str], control: str | None = None) -> list[Comparison]:
    """Dunn tras Friedman (Prism): diferencia de sumas de rangos / sqrt(n·k·(k+1)/6), Bonferroni."""
    from scipy import stats as S
    n, k = mat.shape
    ranks = np.apply_along_axis(S.rankdata, 1, mat)
    rs = {nm: float(ranks[:, j].sum()) for j, nm in enumerate(names)}
    se = math.sqrt(n * k * (k + 1) / 6.0)
    pairs = _pairs(names, control)
    m = len(pairs)
    out = []
    for a, b in pairs:
        z = (rs[a] - rs[b]) / se
        p0 = float(2 * S.norm.sf(abs(z)))
        out.append(Comparison(a, b, rs[a] - rs[b], None, None, z, p0, min(1.0, p0 * m), "z"))
    return out


def posthoc_rm(mat: np.ndarray, names: list[str], method: str, control: str | None, mse: float,
               df: float) -> list[Comparison]:
    """Tras el ANOVA de medidas repetidas. Como Prism al suponer esfericidad: error del ANOVA (MS residual);
    Dunnett con el mismo error y la distribución de Dunnett aproximada por Šidák (Prism usa la exacta)."""
    from scipy import stats as S
    n, k = mat.shape
    means = {nm: float(np.mean(mat[:, j])) for j, nm in enumerate(names)}
    se = math.sqrt(2 * mse / n)
    if method == "tukey":
        out = []
        qc = float(S.studentized_range.ppf(0.95, k, df))
        for a, b in combinations(names, 2):
            diff = means[a] - means[b]
            q = abs(diff) / (se / math.sqrt(2))
            p = float(S.studentized_range.sf(q, k, df))
            out.append(Comparison(a, b, diff, diff - qc * se / math.sqrt(2), diff + qc * se / math.sqrt(2), q, None,
                                  min(1.0, p), "q"))
        return out
    meth = "sidak" if method == "dunnett" else method
    if method == "dunnett" and control is None:
        control = names[0]
    pairs = _pairs(names, control)
    raw = []
    for a, b in pairs:
        diff = means[a] - means[b]
        t = diff / se
        raw.append((a, b, diff, t, float(2 * S.t.sf(abs(t), df))))
    adj = _adjust([r[4] for r in raw], meth)
    m = len(raw)
    out = []
    for (a, b, diff, t, p0), p in zip(raw, adj):
        conf = {"fisher": 0.95, "bonferroni": 1 - 0.05 / m}.get(meth, (1 - 0.05) ** (1 / m))
        lo, hi = _ci_diff_t(diff, se, df, conf) if meth != "holm_sidak" else (None, None)
        out.append(Comparison(a, b, diff, lo, hi, t, p0, p, "t"))
    return out


# ============================================================================ ómnibus
def anova_oneway(groups: dict[str, np.ndarray]) -> dict:
    from scipy import stats as S
    vals = list(groups.values())
    allv = np.concatenate(vals)
    N, k = allv.size, len(vals)
    gm = float(np.mean(allv))
    ssb = float(sum(v.size * (np.mean(v) - gm) ** 2 for v in vals))
    ssw = float(sum(np.sum((v - np.mean(v)) ** 2) for v in vals))
    dfb, dfw = k - 1, N - k
    msb, msw = ssb / dfb, ssw / dfw
    F = msb / msw if msw > 0 else float("nan")
    p = float(S.f.sf(F, dfb, dfw)) if np.isfinite(F) else None
    return {"F": _f(F), "gl_entre": dfb, "gl_dentro": dfw, "p": p, "SS_entre": ssb, "SS_dentro": ssw,
            "MS_entre": msb, "MS_dentro": msw, "R2": ssb / (ssb + ssw) if ssb + ssw > 0 else None}


def anova_welch(groups: dict[str, np.ndarray]) -> dict:
    from scipy import stats as S
    vals = list(groups.values())
    k = len(vals)
    n = np.array([v.size for v in vals], float)
    m = np.array([np.mean(v) for v in vals])
    var = np.array([np.var(v, ddof=1) for v in vals])
    w = n / var
    mw = float(np.sum(w * m) / np.sum(w))
    a = float(np.sum(w * (m - mw) ** 2) / (k - 1))
    tmp = float(np.sum((1 - w / np.sum(w)) ** 2 / (n - 1)))
    b = 1 + 2 * (k - 2) / (k ** 2 - 1) * tmp
    F = a / b
    df2 = (k ** 2 - 1) / (3 * tmp)
    return {"F": float(F), "gl_entre": float(k - 1), "gl_dentro": float(df2), "p": float(S.f.sf(F, k - 1, df2))}


def kruskal(groups: dict[str, np.ndarray]) -> dict:
    from scipy import stats as S
    r = S.kruskal(*groups.values())
    return {"H": float(r.statistic), "gl": len(groups) - 1, "p": float(r.pvalue)}


def anova_rm(mat: np.ndarray) -> dict:
    """ANOVA de una vía de medidas repetidas (filas = sujetos, columnas = tratamientos) con épsilon de
    Greenhouse-Geisser. Prism, por defecto, corrige con GG; el p sin corregir también se informa."""
    from scipy import stats as S
    n, k = mat.shape
    gm = float(mat.mean())
    ss_t = float(np.sum((mat - gm) ** 2))
    ss_c = float(n * np.sum((mat.mean(axis=0) - gm) ** 2))
    ss_s = float(k * np.sum((mat.mean(axis=1) - gm) ** 2))
    ss_e = max(0.0, ss_t - ss_c - ss_s)  # 1.2.1: el redondeo podía dejarla negativa (raíz de un negativo)
    df_c, df_e, df_s = k - 1, (k - 1) * (n - 1), n - 1
    ms_c, ms_e = ss_c / df_c, ss_e / df_e if df_e > 0 else float("nan")
    F = ms_c / ms_e if ms_e > 0 else float("nan")
    p = float(S.f.sf(F, df_c, df_e)) if np.isfinite(F) else None
    # épsilon de Greenhouse-Geisser con la matriz de covarianzas doblemente centrada
    cov = np.cov(mat, rowvar=False)
    c = cov - cov.mean(axis=0) - cov.mean(axis=1)[:, None] + cov.mean()
    eps = float(np.trace(c) ** 2 / ((k - 1) * np.sum(c ** 2))) if np.sum(c ** 2) > 0 else 1.0
    eps = min(1.0, max(1.0 / (k - 1), eps))
    p_gg = float(S.f.sf(F, df_c * eps, df_e * eps)) if np.isfinite(F) else None
    # ¿el emparejamiento fue eficaz? (F de sujetos, como Prism)
    ms_s = ss_s / df_s if df_s > 0 else float("nan")
    F_s = ms_s / ms_e if ms_e > 0 else float("nan")
    return {"F": _f(F), "gl_entre": df_c, "gl_dentro": df_e, "p_sin_corregir": p, "epsilon_gg": eps, "p": p_gg,
            "MS_error": ms_e, "SS_tratamiento": ss_c, "SS_sujetos": ss_s, "SS_error": ss_e,
            "R2": ss_c / (ss_c + ss_e) if ss_c + ss_e > 0 else None,
            "F_emparejamiento": _f(F_s), "p_emparejamiento": _f(float(S.f.sf(F_s, df_s, df_e))) if np.isfinite(F_s) else None}


def friedman(mat: np.ndarray) -> dict:
    from scipy import stats as S
    r = S.friedmanchisquare(*[mat[:, j] for j in range(mat.shape[1])])
    return {"Q": float(r.statistic), "gl": mat.shape[1] - 1, "p": float(r.pvalue)}


# ============================================================================ análisis de columnas
def recommend(columns: dict[str, list], paired_design: bool) -> tuple[str, list[str]]:
    """Prueba sugerida y motivos. Criterio prudente: paramétrica salvo que Shapiro-Wilk rechace la normalidad en
    algún grupo (o en las diferencias, si es pareado); Welch si las varianzas difieren claramente (Brown-Forsythe
    p < 0.05). La normalidad con n pequeñas tiene poca potencia: se dice en los motivos."""
    names = [k for k, v in columns.items() if clean(v).size]
    k = len(names)
    why = []
    small = any(clean(columns[n]).size < 6 for n in names)
    if paired_design:
        if k == 2:
            a, b, _ = paired(columns[names[0]], columns[names[1]])
            nt = normality(b - a) if a.size >= 3 else {"normal": None}
            if nt["normal"] is False:
                why.append(f"las diferencias no parecen normales (Shapiro-Wilk p = {fmt_p(nt['p'])})")
                return "wilcoxon", why
            why.append("diferencias compatibles con normalidad" if nt["normal"] else "normalidad no evaluable")
            return "t_pareada", why
        mat, _ = rm_matrix(columns, names)
        bad = [n for j, n in enumerate(names) if normality(mat[:, j])["normal"] is False] if mat.shape[0] >= 3 else []
        if bad:
            why.append("normalidad rechazada en: " + ", ".join(bad))
            return "friedman", why
        why.append("todos los tratamientos compatibles con normalidad")
        return "anova_mr", why
    groups = {n: clean(columns[n]) for n in names}
    flat = [n for n in names if groups[n].size and np.ptp(groups[n]) == 0]
    if flat:  # 1.2.1: sin variación en algún grupo no se puede usar t ni ANOVA
        why.append("sin variación dentro de: " + ", ".join(flat))
        return ("mann_whitney" if k == 2 else "kruskal"), why
    bad = [n for n in names if normality(groups[n])["normal"] is False]
    if bad:
        why.append("normalidad rechazada (Shapiro-Wilk) en: " + ", ".join(bad))
        return ("mann_whitney" if k == 2 else "kruskal"), why
    why.append("todos los grupos compatibles con normalidad (Shapiro-Wilk)")
    if small:
        why.append("con menos de 6 valores por grupo la prueba de normalidad tiene poca potencia; juzgue también "
                   "por la gráfica y por lo que se sabe de la variable")
    ev = equal_variances(list(groups.values()))
    if ev["brown_forsythe_p"] is not None and ev["brown_forsythe_p"] < ALPHA:
        why.append(f"varianzas distintas (Brown-Forsythe p = {fmt_p(ev['brown_forsythe_p'])})")
        return ("t_welch" if k == 2 else "anova_welch"), why
    return ("t_student" if k == 2 else "anova1"), why


def rm_matrix(columns: dict[str, list], names: list[str]) -> tuple[np.ndarray, int]:
    """Filas con todos los tratamientos (sujetos completos); devuelve la matriz y cuántas filas se descartan."""
    n_rows = max(len(columns[n]) for n in names)
    rows, drop = [], 0
    for i in range(n_rows):
        vals = [clean([columns[n][i]]) if i < len(columns[n]) else np.array([]) for n in names]
        if all(v.size for v in vals):
            rows.append([float(v[0]) for v in vals])
        elif any(v.size for v in vals):
            drop += 1
    return np.asarray(rows, dtype=float).reshape(-1, len(names)), drop


def analyze_columns(columns: dict[str, list], test: str, posthoc: str | None = None, control: str | None = None,
                    alpha: float = ALPHA) -> Result:
    """Analiza una tabla de columnas (un factor). `columns`: {grupo: [valores]} en el orden de la tabla."""
    if test not in TESTS:
        raise ValueError(f"prueba desconocida: {test}")
    nombre, diseno, kmin, kmax, _ = TESTS[test]
    names = [k for k, v in columns.items() if clean(v).size]
    if len(names) < kmin:
        raise ValueError(f"{nombre} necesita al menos {kmin} grupos con datos.")
    if kmax is not None and len(names) > kmax:
        raise ValueError(f"{nombre} compara exactamente {kmax} grupos; hay {len(names)}. Use un ANOVA o "
                         "Kruskal-Wallis.")
    res = Result(test, nombre, diseno, names, {n: describe(columns[n]) for n in names}, alpha=alpha)
    groups = {n: clean(columns[n]) for n in names}
    if diseno == "pareado":
        mat, drop = rm_matrix(columns, names)
        if drop:
            res.avisos.append(f"{drop} fila(s) sin todos los valores se excluyeron (el análisis pareado usa sujetos "
                              "completos).")
        if mat.shape[0] < 2:
            raise ValueError("Hacen falta al menos 2 filas (sujetos) completas.")
        groups = {n: mat[:, j] for j, n in enumerate(names)}
        res.descriptivos = {n: describe(groups[n]) for n in names}
    small = [n for n in names if groups[n].size < 2]
    if small:
        raise ValueError("Cada grupo necesita al menos 2 valores: " + ", ".join(small))
    res.supuestos = {"normalidad": {n: normality(groups[n]) for n in names}}
    if diseno == "independiente":
        res.supuestos["varianzas"] = equal_variances(list(groups.values()))
    if all(np.ptp(g) == 0 for g in groups.values()) and len({float(g[0]) for g in groups.values()}) == 1:
        res.avisos.append("Todos los valores son iguales: no hay nada que comparar.")
        return res
    # 1.2.1: sin variación dentro de los grupos las pruebas paramétricas dividen entre cero (antes: error genérico)
    flat = [n for n in names if np.ptp(groups[n]) == 0]
    if test in ("anova1", "t_student") and len(flat) == len(names):
        raise ValueError(NO_VAR + " Pruebe una no paramétrica (Mann-Whitney o Kruskal-Wallis).")
    if test in ("anova_welch", "t_welch") and flat:
        raise ValueError(f"{TESTS[test][0]} necesita variación dentro de cada grupo; sin variación: "
                         f"{', '.join(flat)}. Use la versión ordinaria o una prueba no paramétrica.")
    if test in ("anova_mr", "t_pareada"):
        mat_ = np.column_stack([groups[n] for n in names])
        resid = mat_ - mat_.mean(axis=1, keepdims=True) - mat_.mean(axis=0) + mat_.mean()
        if np.allclose(resid, 0) and (test == "anova_mr" or np.ptp(mat_[:, 1] - mat_[:, 0]) == 0):
            raise ValueError("Las diferencias entre tratamientos son idénticas en todos los sujetos: no hay error "
                             "para la prueba pareada. Revise los datos o use una no paramétrica.")
    A, B = (groups[names[0]], groups[names[1]]) if len(names) >= 2 else (None, None)
    if test in ("t_student", "t_welch"):
        r = two_unpaired(A, B, welch=test == "t_welch")
        res.estadistico, res.nombre_estadistico, res.p = r["t"], "t", r["p"]
        res.gl = f"{r['gl']:.4g}"
        res.extra = r
    elif test == "mann_whitney":
        r = mann_whitney(A, B)
        res.estadistico, res.nombre_estadistico, res.p = r["U"], "U", r["p"]
        res.extra = r
    elif test == "t_pareada":
        r = two_paired_t(A, B)
        res.estadistico, res.nombre_estadistico, res.p = r["t"], "t", r["p"]
        res.gl = f"{r['gl']:.0f}"
        res.extra = r
        res.supuestos["normalidad_diferencias"] = normality(B - A)
    elif test == "wilcoxon":
        r = wilcoxon(A, B)
        res.estadistico, res.nombre_estadistico, res.p = r["W"], "W", r["p"]
        res.extra = r
    elif test == "anova1":
        r = anova_oneway(groups)
        res.estadistico, res.nombre_estadistico, res.p = r["F"], "F", r["p"]
        res.gl = f"{r['gl_entre']}, {r['gl_dentro']}"
        res.extra = r
        ph = posthoc or "tukey"
        res.posthoc = ph
        res.comparaciones = posthoc_anova(groups, ph, control, r["MS_dentro"], r["gl_dentro"])
    elif test == "anova_welch":
        r = anova_welch(groups)
        res.estadistico, res.nombre_estadistico, res.p = r["F"], "F", r["p"]
        res.gl = f"{r['gl_entre']:.0f}, {r['gl_dentro']:.3g}"
        res.extra = r
        ph = posthoc if posthoc in POSTHOC_FOR["anova_welch"] else "games_howell"
        res.posthoc = ph
        if ph == "dunnett":  # Dunnett T3 no está implementado: Games-Howell solo frente al control
            ctrl = control if control in names else names[0]
            res.comparaciones = [c for c in games_howell(groups) if ctrl in (c.a, c.b)]
            res.avisos.append("Tras Welch, las comparaciones frente al control usan Games-Howell (no Dunnett T3).")
        else:
            res.comparaciones = games_howell(groups)
    elif test == "kruskal":
        r = kruskal(groups)
        res.estadistico, res.nombre_estadistico, res.p = r["H"], "H de Kruskal-Wallis", r["p"]
        res.gl = str(r["gl"])
        res.extra = r
        res.posthoc = "dunn"
        res.comparaciones = dunn_kw(groups, control if control in names else None)
    elif test == "anova_mr":
        mat = np.column_stack([groups[n] for n in names])
        r = anova_rm(mat)
        res.estadistico, res.nombre_estadistico, res.p = r["F"], "F", r["p"]
        res.gl = f"{r['gl_entre']}, {r['gl_dentro']}"
        res.extra = r
        ph = posthoc or "tukey"
        res.posthoc = ph
        res.comparaciones = posthoc_rm(mat, names, ph, control if control in names else None, r["MS_error"],
                                       r["gl_dentro"])
        if r["epsilon_gg"] < 0.999:
            res.avisos.append(f"Greenhouse-Geisser: ε = {r['epsilon_gg']:.3f}. El p del ANOVA está corregido; las "
                              "comparaciones múltiples suponen esfericidad, como Prism cuando no se corrige.")
    elif test == "friedman":
        mat = np.column_stack([groups[n] for n in names])
        r = friedman(mat)
        res.estadistico, res.nombre_estadistico, res.p = r["Q"], "Q de Friedman", r["p"]
        res.gl = str(r["gl"])
        res.extra = r
        res.posthoc = "dunn"
        res.comparaciones = dunn_friedman(mat, names, control if control in names else None)
    if len(names) == 2 and not res.comparaciones and res.p is not None:
        # la gráfica marca la pareja con el p de la prueba (diferencia en el orden de la tabla: B − A)
        res.comparaciones = [Comparison(names[0], names[1], res.extra.get("diferencia"), res.extra.get("ic_inf"),
                                        res.extra.get("ic_sup"), res.estadistico, res.p, res.p,
                                        res.nombre_estadistico)]
    for n in names:
        if groups[n].size < 3:
            res.avisos.append(f"«{n}» tiene {groups[n].size} valores: el resultado es poco fiable.")
    return res


# ============================================================================ dos factores
def anova_twoway(rows: list[tuple[str, str, float]], posthoc: str = "sidak") -> dict:
    """ANOVA de dos vías ordinaria (sumas de cuadrados de tipo III, válidas con n distintas).

    rows: [(nivel del factor de filas, nivel del factor de columnas, valor)]. Devuelve la tabla del ANOVA y las
    comparaciones del factor de columnas dentro de cada nivel del de filas (Šidák, Tukey o Bonferroni), como la
    opción de Prism «comparar columnas dentro de cada fila». Requiere al menos un valor en cada celda."""
    from scipy import stats as S
    data = [(str(a), str(b), float(y)) for a, b, y in rows if y is not None and np.isfinite(float(y))]
    A = list(dict.fromkeys(a for a, _, _ in data))
    B = list(dict.fromkeys(b for _, b, _ in data))
    if len(A) < 2 and len(B) < 2:
        raise ValueError("El ANOVA de dos vías necesita al menos 2 niveles en algún factor.")
    cells = {(a, b): [] for a in A for b in B}
    for a, b, y in data:
        cells[(a, b)].append(y)
    empty = [f"{a} × {b}" for (a, b), v in cells.items() if not v]
    if empty:
        raise ValueError("Celdas sin datos: " + ", ".join(empty))
    y = np.array([d[2] for d in data])
    N = y.size
    a_idx = np.array([A.index(d[0]) for d in data])
    b_idx = np.array([B.index(d[1]) for d in data])

    def eff(idx, levels):  # codificación de efectos (suma cero)
        X = np.zeros((idx.size, levels - 1))
        for j in range(levels - 1):
            X[idx == j, j] = 1.0
        X[idx == levels - 1, :] = -1.0
        return X

    XA, XB = eff(a_idx, len(A)), eff(b_idx, len(B))
    XAB = np.column_stack([XA[:, i] * XB[:, j] for i in range(XA.shape[1]) for j in range(XB.shape[1])]) \
        if XA.shape[1] and XB.shape[1] else np.zeros((N, 0))
    one = np.ones((N, 1))

    def sse(*blocks):
        X = np.column_stack([one] + [b for b in blocks if b.shape[1]])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        r = y - X @ beta
        return float(r @ r)

    full = sse(XA, XB, XAB)
    df_e = N - len(A) * len(B)
    if df_e <= 0:
        raise ValueError("Hace falta más de un valor en alguna celda (sin réplicas no hay error para la prueba).")
    ms_e = full / df_e
    if ms_e <= 1e-12 * max(1.0, float(np.var(y))):
        raise ValueError(NO_VAR)
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    table = []
    for name, ss, df in (("Interacción", sse(XA, XB) - full, XAB.shape[1]),
                         ("Factor de filas", sse(XB, XAB) - full, XA.shape[1]),
                         ("Factor de columnas", sse(XA, XAB) - full, XB.shape[1])):
        if df == 0:
            continue
        F = (ss / df) / ms_e if ms_e > 0 else float("nan")
        table.append({"fuente": name, "SS": ss, "gl": df, "MS": ss / df, "F": _f(F),
                      "p": _f(float(S.f.sf(F, df, df_e))) if np.isfinite(F) else None,
                      "pct_variacion": ss / ss_tot * 100 if ss_tot > 0 else None})
    table.append({"fuente": "Residual", "SS": full, "gl": df_e, "MS": ms_e, "F": None, "p": None,
                  "pct_variacion": None})
    comps = []
    for a in A:
        grp = {b: np.asarray(cells[(a, b)]) for b in B}
        pairs = list(combinations(B, 2))
        raw = []
        for b1, b2 in pairs:
            g1, g2 = grp[b1], grp[b2]
            diff = float(np.mean(g1) - np.mean(g2))
            se = math.sqrt(ms_e * (1 / g1.size + 1 / g2.size))
            raw.append((b1, b2, diff, se))
        if posthoc == "tukey":
            for b1, b2, diff, se in raw:
                q = abs(diff) / (se / math.sqrt(2))
                p = float(S.studentized_range.sf(q, len(B), df_e))
                comps.append({"fila": a, **Comparison(b1, b2, diff, None, None, q, None, min(1.0, p), "q").to_dict()})
        else:
            p0 = [float(2 * S.t.sf(abs(d / se), df_e)) for _, _, d, se in raw]
            adj = _adjust(p0, posthoc if posthoc in ("sidak", "bonferroni", "holm_sidak", "fisher") else "sidak")
            for (b1, b2, diff, se), pr, pa in zip(raw, p0, adj):
                comps.append({"fila": a, **Comparison(b1, b2, diff, None, None, diff / se, pr, pa, "t").to_dict()})
    desc = {f"{a} | {b}": describe(cells[(a, b)]) for a in A for b in B}
    return {"tabla": table, "niveles_filas": A, "niveles_columnas": B, "descriptivos": desc,
            "celdas": {f"{a} | {b}": cells[(a, b)] for a in A for b in B}, "comparaciones": comps,
            "posthoc": posthoc, "MS_residual": ms_e, "gl_residual": df_e}


# ============================================================================ informe
def methods_text(res: Result, error: str = "eem") -> str:
    """Frase para métodos y pie de figura (sin valores de los resultados)."""
    err = {"eem": "media ± EEM", "de": "media ± DE", "ic95": "media con IC 95 %", "mediana": "mediana y rango "
           "intercuartílico"}.get(error, "media ± EEM")
    txt = f"Datos expresados como {err}. Se aplicó la prueba {res.nombre}"
    if res.posthoc:
        txt += f" con comparaciones múltiples de {POSTHOC.get(res.posthoc, res.posthoc)}"
    txt += f" (α = {res.alpha:g}, dos colas)."
    if res.diseno == "pareado":
        txt += " Diseño pareado: cada fila es el mismo sujeto."
    return txt
