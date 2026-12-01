"""Concordancia entre mediciones manuales y automáticas de ECG (P0-02).

Separado de los algoritmos: no importa nada de `efanalyzer.analysis` salvo la regla de asignación de marcadores
cuando se leen puntos de un proyecto (`overlay.beat_fiducials`, la misma que usa la tabla). Solo numpy.

Formato común (CSV, UTF-8, separador «,» o «;», decimal «.»), una fila por latido medido y evaluador:

    registro, sujeto, canal, condicion, conjunto, evaluador, sesion, latido, t_R_s, estado,
    P_inicio_s, QRS_inicio_s, QRS_fin_s, T_pico_s, T_fin_s, QRS_inicio_siguiente_s,
    RR_ms, PR_ms, QRS_ms, QT_ms, TQ_ms, TpTe_ms, confianza, notas

- registro: seudónimo (nunca nombres). sujeto: seudónimo del sujeto, **obligatorio** en las mediciones de referencia
  (P0-05: ya no se sustituye por el registro). Un registro pertenece a un único sujeto; identificadores que solo
  difieren en mayúsculas o espacios se bloquean.
- canal: derivación, **obligatoria**; nunca se inventa ni se deduce. condicion (p. ej. basal, valsalva) y conjunto
  (desarrollo, piloto, validacion): opcionales, pero si una fila del archivo tiene condición, todas deben tenerla.
  Los resultados se calculan por separado para cada combinación de derivación, condición y conjunto.
- QRS_inicio_siguiente_s: inicio del QRS del latido real inmediatamente siguiente (aunque no esté seleccionado), en
  segundos; con T_fin_s da TQ. Si también hay TQ_ms, deben coincidir (± TQ_TOL_MS) o el TQ se rechaza.
- TQ_ms negativo: representable (el fin de T queda después del inicio del QRS siguiente); se admite con un aviso de
  revisión y nunca se considera fisiológico por defecto.
- t_R_s: tiempo aproximado del R del latido, en segundos y en la misma base de tiempo que el registro. Obligatorio:
  es la única clave de emparejamiento.
- Puntos en segundos (`_s`), intervalos en milisegundos (`_ms`). Celda vacía = no medido. «NM» = no medible.
- RR_ms: R de este latido − R del latido anterior (la misma definición que la tabla de Señalidor).
- Un valor de intervalo fuera de su rango plausible o un punto a más de 1 s de su R se rechaza (probable unidad
  equivocada): no entra en la comparación y se lista. Filas duplicadas (mismo registro, canal, evaluador, sesión y
  latido, o R a menos de 1 ms): se conserva la primera y se rechazan las demás.
- estado: «medido», «no_medible» (todo el latido) o «ambiguo».
- Un intervalo se toma de su columna si está; si no, se deriva de los puntos del mismo latido. RR solo de RR_ms
  (t_R_s es aproximado). TQ derivado necesita el latido siguiente con número consecutivo del mismo evaluador y
  sesión. Nunca se inventan puntos a partir de un intervalo.

Estadística (auditada en P0-03): diferencias automático − manual (o evaluador A − B). Se dan dos sesgos y se dice
cuál es cuál: «por latido» (media de todas las diferencias; es el centro de los límites de acuerdo de Bland y Altman
2007) y «por sujeto» (media de las medias por sujeto; cada sujeto pesa igual). El IC 95 % del sesgo por sujeto es un
IC t sobre las medias por sujeto (sin cobertura nominal garantizada: ≈ 94–97 % en la simulación de P0-04, ≈ 91–93 %
con efectos de sujeto asimétricos). El bootstrap por sujeto se usa solo para la mediana de |dif| y con un mínimo de
sujetos mayor, porque cubre por debajo de lo nominal. Con menos sujetos que el mínimo: sin IC y límites de acuerdo
«orientativos». P0-05: todo se calcula por derivación, condición y conjunto; nunca combinados.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
from dataclasses import dataclass, field

import numpy as np

POINTS = ("P_inicio", "QRS_inicio", "QRS_fin", "T_pico", "T_fin")
INTERVALS = {  # nombre: (punto inicial, punto final, el final es del latido siguiente)
    "RR": ("R", "R", False),  # RR del latido = R de este latido − R del anterior (como Señalidor); solo de RR_ms
    "PR": ("P_inicio", "QRS_inicio", False),
    "QRS": ("QRS_inicio", "QRS_fin", False),
    "QT": ("QRS_inicio", "T_fin", False),
    "TQ": ("T_fin", "QRS_inicio", True),
    "TpTe": ("T_pico", "T_fin", False),
}
AUTO_NAMES = {"RR": "RR", "PR": "PR_PQ", "QRS": "QRS", "QT": "QT", "TQ": "TQ", "TpTe": "Tp_Te"}
NEXT_QRS = "QRS_inicio_siguiente"  # P0-05: inicio del QRS del latido real inmediatamente siguiente
COLUMNS = (["registro", "sujeto", "canal", "condicion", "conjunto", "evaluador", "sesion", "latido", "t_R_s",
            "estado"] + [p + "_s" for p in POINTS] + [NEXT_QRS + "_s"] + [k + "_ms" for k in INTERVALS]
           + ["confianza", "notas"])
ESTADOS = {"medido", "no_medible", "ambiguo"}
NM = "NM"
REJ = "RECHAZADO"  # valor descartado por la validación (p. ej. unidad equivocada)
AMB = "AMBIGUO"  # latido marcado como ambiguo por el evaluador
# Límites de plausibilidad de unidades (fuera: probable unidad equivocada → rechazado). TQ admite negativos
# (representables, con aviso de revisión); la plantilla Excel usa estos mismos límites (P0-05).
LIMITS_MS = {"RR": (50, 3000), "PR": (5, 500), "QRS": (5, 300), "QT": (20, 800), "TQ": (-1000, 3000),
             "TpTe": (2, 300)}
TQ_TOL_MS = 2.0  # TQ_ms frente a TQ derivado de puntos: más diferencia = contradicción, el TQ no se compara
BINS_MS = (5.0, 10.0, 20.0, 40.0)
MIN_SUBJECTS_BOOTSTRAP = 10  # ver cobertura en INFORME_P0_03


@dataclass
class Beat:
    registro: str
    sujeto: str
    canal: str
    evaluador: str
    sesion: str
    latido: str
    t_R: float
    estado: str
    points: dict = field(default_factory=dict)  # tipo -> s | "NM"
    intervals: dict = field(default_factory=dict)  # nombre -> ms | "NM" (columna explícita)
    confianza: str = ""
    notas: str = ""
    fila: int = 0
    rejected: dict = field(default_factory=dict)  # campo -> valor rechazado por la validación
    procedencia: dict = field(default_factory=dict)  # punto -> categoría del marcador automático (P0-03)
    condicion: str = ""
    conjunto: str = ""
    qrs_next: object = None  # QRS_inicio del latido real siguiente: s | "NM" | None (P0-05)

    @property
    def rater(self) -> str:
        return f"{self.evaluador}#{self.sesion}" if self.sesion else self.evaluador


# --------------------------------------------------------------------------- plantilla y lectura
def write_template(path: str, example: bool = True) -> str:
    """Plantilla CSV con la cabecera y, opcionalmente, dos filas de ejemplo con datos ficticios."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        if example:
            base = {"registro": "ECG-V01", "sujeto": "S01", "canal": "II", "condicion": "basal", "conjunto": "piloto",
                    "evaluador": "obs1", "sesion": "1"}
            w.writerow({**base, "latido": "12", "t_R_s": "10.523", "estado": "medido", "QRS_inicio_s": "10.481",
                        "QRS_fin_s": "10.570", "T_pico_s": "10.790", "T_fin_s": "10.905",
                        "QRS_inicio_siguiente_s": "11.360", "confianza": "alta", "notas": "ejemplo ficticio: borrar"})
            w.writerow({**base, "latido": "13", "t_R_s": "11.402", "estado": "medido", "QRS_inicio_s": "11.360",
                        "QT_ms": "NM", "confianza": "baja", "notas": "ejemplo: QT no medible, borrar"})
    return path


def _num(v):
    v = (v or "").strip()
    if v == "":
        return None
    if v.upper() == NM:
        return NM
    return float(v.replace(",", ".")) if v.count(",") == 1 and "." not in v else float(v)


def read_csv(path_or_text: str, issues: list | None = None, require_subject: bool = True,
             archivo: str = "") -> list[Beat]:
    """Lee el formato común y valida campos, unidades e identidades. Los problemas van a `issues` (lista de dicts):
    «error» = fila descartada; «rechazado» = valor descartado; «revision» = valor admitido que hay que revisar;
    «aviso» = informativo. require_subject: el sujeto es obligatorio (mediciones de referencia); en la fuente
    automática puede faltar porque los estadísticos usan el sujeto de la referencia."""
    issues = [] if issues is None else issues
    text = (open(path_or_text, encoding="utf-8-sig").read() if os.path.exists(path_or_text) else path_or_text)
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;")
    rd = csv.DictReader(io.StringIO(text), dialect=dialect)

    def issue(fila, nivel, campo, problema):
        issues.append({"archivo": archivo, "fila": fila, "nivel": nivel, "campo": campo, "problema": problema})
    # C01: en la referencia, condición y conjunto también son obligatorios (si faltan en todo el archivo, fases como
    # basal y Valsalva, o piloto y validación, quedarían en el mismo grupo sin que nada lo indicara)
    required = ["registro", "canal", "evaluador", "t_R_s"] + (["sujeto", "condicion", "conjunto"]
                                                              if require_subject else [])
    missing = [c for c in required if c not in (rd.fieldnames or [])]
    unknown = [c for c in rd.fieldnames or [] if c not in COLUMNS]
    if missing:
        issue(1, "error", ",".join(missing), "columnas obligatorias ausentes: no se lee el archivo")
        return []
    for c in unknown:
        issue(1, "aviso", c, "columna desconocida: se ignora")
    raw = list(enumerate(rd, start=2))
    uses_condition = any((r.get("condicion") or "").strip() for _, r in raw)
    out, seen = [], {}
    for i, r in raw:
        err = []
        try:
            t_r = _num(r.get("t_R_s"))
        except ValueError:
            t_r = None
        if not isinstance(t_r, float):
            err.append(("t_R_s", "falta o no es un número (segundos)"))
        estado = (r.get("estado") or "medido").strip() or "medido"
        if estado not in ESTADOS:
            err.append(("estado", f"«{estado}» no es medido, no_medible ni ambiguo"))
        if not (r.get("registro") or "").strip():
            err.append(("registro", "vacío"))
        if not (r.get("canal") or "").strip():
            err.append(("canal", "derivación vacía: no se deduce ni se inventa"))
        if require_subject and not (r.get("sujeto") or "").strip():
            err.append(("sujeto", "sujeto vacío: es obligatorio y no se sustituye por el registro"))
        if require_subject and not (r.get("condicion") or "").strip():
            err.append(("condicion", "condición vacía: es obligatoria en la referencia (escriba p. ej. «basal» aunque "
                                     "haya una sola) y no se asigna ninguna"))
        elif uses_condition and not (r.get("condicion") or "").strip():
            err.append(("condicion", "otras filas del archivo tienen condición y esta no: no se asigna ninguna"))
        if require_subject and not (r.get("conjunto") or "").strip():
            err.append(("conjunto", "conjunto vacío: es obligatorio en la referencia (piloto, validacion o desarrollo)"))
        pts, ivs, rej = {}, {}, {}
        for p in POINTS:
            try:
                v = _num(r.get(p + "_s"))
            except ValueError:
                err.append((p + "_s", f"«{r.get(p + '_s')}» no es un número"))
                continue
            if v is not None:
                pts[p] = v
        try:
            qn = _num(r.get(NEXT_QRS + "_s"))
        except ValueError:
            err.append((NEXT_QRS + "_s", f"«{r.get(NEXT_QRS + '_s')}» no es un número"))
            qn = None
        for k in INTERVALS:
            try:
                v = _num(r.get(k + "_ms"))
            except ValueError:
                err.append((k + "_ms", f"«{r.get(k + '_ms')}» no es un número"))
                continue
            if v is None:
                continue
            if v != NM:
                lo, hi = LIMITS_MS[k]
                if not lo <= v <= hi:
                    issue(i, "rechazado", k + "_ms",
                          f"{v:g} ms fuera de {lo:g}–{hi:g} ms: ¿unidad equivocada (s en vez de ms)? No se compara")
                    rej[k] = v
                    continue
            ivs[k] = v
        for c, msg in err:
            issue(i, "error", c, msg)
        if err:
            continue
        b = Beat(r["registro"].strip(), (r.get("sujeto") or "").strip(), r["canal"].strip(), r["evaluador"].strip(),
                 (r.get("sesion") or "").strip(), (r.get("latido") or "").strip(), t_r, estado, pts, ivs,
                 (r.get("confianza") or "").strip(), (r.get("notas") or "").strip(), i, rej,
                 condicion=(r.get("condicion") or "").strip(), conjunto=(r.get("conjunto") or "").strip(), qrs_next=qn)
        for p in POINTS:
            v = pts.get(p)
            if isinstance(v, float) and abs(v - t_r) > 1.0:
                issue(i, "rechazado", p + "_s",
                      f"a {abs(v - t_r):.2f} s del R: ¿unidad equivocada (ms en vez de s)? No se compara")
                b.rejected[p] = v
                del pts[p]
        if isinstance(qn, float) and not (t_r < qn <= t_r + 3.0):
            issue(i, "rechazado", NEXT_QRS + "_s",
                  f"{qn:g} s no está entre el R de este latido ({t_r:g} s) y 3 s después: no puede ser el QRS del "
                  "latido siguiente (¿unidad o latido equivocados?). No se compara")
            b.rejected[NEXT_QRS] = qn
            b.qrs_next = None
        elif isinstance(qn, float):
            issue(i, "revision", NEXT_QRS + "_s",
                  "consecutividad no verificada: la herramienta no puede comprobar que este QRS sea el del latido "
                  "inmediatamente siguiente (la ventana de 3 s no lo demuestra); confírmelo o use TQ_ms directo")
        tf = pts.get("T_fin")
        derived = (b.qrs_next - tf) * 1000.0 if isinstance(b.qrs_next, float) and isinstance(tf, float) else None
        direct = ivs.get("TQ")
        if isinstance(direct, float) and derived is not None and abs(direct - derived) > TQ_TOL_MS:
            issue(i, "rechazado", "TQ_ms",
                  f"TQ_ms = {direct:g} ms y los puntos dan {derived:.1f} ms (diferencia > {TQ_TOL_MS:g} ms): valores "
                  "contradictorios; el TQ de este latido no se compara")
            b.rejected["TQ"] = direct
            del ivs["TQ"]
        else:
            for val, src in ((direct, "TQ_ms"), (derived, "puntos")):
                if isinstance(val, float) and val < 0:
                    issue(i, "revision", "TQ_ms" if src == "TQ_ms" else NEXT_QRS + "_s",
                          f"TQ negativo ({val:.1f} ms, desde {src}): representable (el fin de T queda después del "
                          "inicio del QRS siguiente); no se asume fisiológico; revisar delimitación y captura")
                    break
        key = (b.registro, b.canal, b.evaluador, b.sesion)
        dup = next((o for o in seen.get(key, []) if (b.latido and o.latido == b.latido)
                    or abs(o.t_R - b.t_R) < 0.001), None)
        if dup is not None:
            issue(i, "error", "fila", f"fila duplicada de la fila {dup.fila} (mismo latido o R a < 1 ms): se "
                                      "conserva la primera")
            continue
        seen.setdefault(key, []).append(b)
        seq = [(p, pts[p]) for p in POINTS if isinstance(pts.get(p), float)]
        if any(b2 < a2 for (_, a2), (_, b2) in zip(seq, seq[1:])):
            issue(i, "aviso", "puntos", "puntos fuera de orden (P_inicio ≤ QRS_inicio ≤ QRS_fin ≤ T_pico ≤ T_fin)")
        out.append(b)
    return check_identities(out, issues, archivo)


def check_identities(beats: list[Beat], issues: list | None = None, archivo: str = "") -> list[Beat]:
    """Bloquea identidades incoherentes (dentro de un archivo o entre varios): un registro con dos sujetos; sujetos,
    registros o derivaciones que solo difieren en mayúsculas o espacios. Devuelve los latidos sin los afectados y
    anota por qué. Un mismo sujeto puede tener varios registros: conserva su identidad."""
    issues = [] if issues is None else issues
    bad = set()
    reg_subj = {}
    for b in beats:
        if b.sujeto:
            reg_subj.setdefault(b.registro, set()).add(b.sujeto)
    for reg, subs in reg_subj.items():
        if len(subs) > 1:
            bad.add(("registro", reg))
            issues.append({"archivo": archivo, "fila": "", "nivel": "error", "campo": "sujeto",
                           "problema": f"el registro {reg} aparece con varios sujetos ({', '.join(sorted(subs))}): "
                                       "se bloquean todas sus filas"})
    for field_ in ("sujeto", "registro", "canal"):
        forms = {}
        for b in beats:
            v = getattr(b, field_)
            if v:
                forms.setdefault(" ".join(v.split()).casefold(), set()).add(v)
        for vs in forms.values():
            if len(vs) > 1:
                for v in vs:
                    bad.add((field_, v))
                issues.append({"archivo": archivo, "fila": "", "nivel": "error", "campo": field_,
                               "problema": f"identificadores que solo difieren en formato ({', '.join(sorted(vs))}): "
                                           "no se agrupan ni se separan por suposición; se bloquean"})
    return [b for b in beats if ("registro", b.registro) not in bad and ("sujeto", b.sujeto) not in bad
            and ("canal", b.canal) not in bad]


def read_table(path: str, issues: list | None = None, require_subject: bool = True) -> list[Beat]:
    """Lee el formato común desde CSV o desde la hoja «mediciones» de un .xlsx (plantilla del médico). En el .xlsx
    los números se leen como números: no dependen del separador decimal del Excel local."""
    name = os.path.basename(path)
    if not path.lower().endswith((".xlsx", ".xlsm")):
        return read_csv(path, issues, require_subject, name)
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb["mediciones"] if "mediciones" in wb.sheetnames else wb.worksheets[0]
    buf = io.StringIO()
    w = csv.writer(buf)
    for row in ws.iter_rows(values_only=True):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        w.writerow(["" if v is None else (repr(v) if isinstance(v, float) else str(v)) for v in row])
    wb.close()
    return read_csv(buf.getvalue(), issues, require_subject, name)


def auto_from_project(path: str, registro: str | None = None, sujeto: str | None = None,
                      derivaciones: dict | None = None) -> list[Beat]:
    """Latidos automáticos de un proyecto de Señalidor (.efproj), solo lectura de manifest.json (no la señal).
    Intervalos: los de la tabla de resultados. Puntos: los marcadores asignados con la misma regla que la tabla
    (incluida la exclusión M02). Un registro por cada resultado ECG del proyecto.

    Derivación (P0-05): el nombre del canal en el proyecto o, si se da, la correspondencia explícita
    `derivaciones` {nombre del canal en el proyecto: derivación} (p. ej. {"Canal 1": "II"}). Nunca se deduce: si no
    coincide con la de la referencia, el emparejamiento lo declara «derivación sin correspondencia»."""
    import zipfile
    from ..analysis import overlay as O
    from ..analysis import provenance as PV
    with zipfile.ZipFile(path) as z:
        man = json.loads(z.read("manifest.json"))
    res = man.get("results") or {}
    per = res.get("ecg_por_registro") or ({"": res["ecg"]} if res.get("ecg") else {})
    recs = {r["id"]: r for r in man.get("recordings", [])}
    out = []
    for key, r in per.items():
        rid = r.get("recording_id")
        ch = (r.get("senal_clave") or "").split(":")[-1]
        name = registro or r.get("registro") or (recs.get(rid) or {}).get("name", rid)
        ch_name = next((c.get("name", "") for c in (recs.get(rid) or {}).get("channels", []) if c.get("id") == ch), "")
        canal = (derivaciones or {}).get(ch_name, ch_name)
        mk = [m for m in man.get("markers", []) if m.get("recording_id") == rid and m.get("channel_id") == ch]
        rms = sorted([m for m in mk if m["kind"] == "R"], key=lambda m: m["time"])
        fid = O.beat_fiducials([(m["kind"], m["time"], m.get("group", "")) for m in mk],
                               [m["time"] for m in rms], [m["id"] for m in rms])
        for k, row in enumerate(r["filas"]):
            t = (row.get("t_R") or {}).get("valor")
            if t is None:
                continue
            ivs = {}
            for name_iv, col in AUTO_NAMES.items():
                v = (row.get(col) or {}).get("valor")
                ivs[name_iv] = float(v) if v is not None else NM
            pts = {p: float(v) for p, v in (fid[k] if k < len(fid) else {}).items() if p in POINTS}
            proc = {}
            for p_, tv in pts.items():
                mm = next((m for m in mk if m["kind"] == p_ and abs(m["time"] - tv) < 1e-12), None)
                proc[p_] = PV.marker_category(mm.get("origin", ""), mm.get("label", "")) if mm else "no_registrada"
            out.append(Beat(name, sujeto or "", canal, "automatico", "", str(k + 1), float(t),
                            "medido", pts, ivs, "", "", k + 1, procedencia=proc))
    return out


# --------------------------------------------------------------------------- valores por latido
def _by_rater(beats):
    g = {}
    for b in beats:
        g.setdefault((b.registro, b.canal, b.rater), []).append(b)
    for v in g.values():
        v.sort(key=lambda b: b.t_R)
    return g


def _consecutive(a: Beat, b: Beat) -> bool:
    try:
        return int(b.latido) == int(a.latido) + 1
    except ValueError:
        return False


def beat_values(beats: list[Beat]) -> dict[int, dict]:
    """{id(latido): {variable: (valor_ms | "NM" | None, fuente)}}. Puntos: (t_s | "NM" | None, fuente).

    RR solo sale de la columna RR_ms: t_R_s es aproximado y solo sirve para emparejar.
    TQ (P0-05) = QRS_inicio del latido real inmediatamente siguiente − T_fin de este latido. Fuentes, sin estimar
    nunca un punto que falte: la columna QRS_inicio_siguiente_s; o el latido siguiente medido por el mismo evaluador y
    sesión con número de latido consecutivo (nunca el siguiente *seleccionado* si hay latidos intermedios). Si dos
    fuentes dan valores distintos (> TQ_TOL_MS), el TQ se rechaza. TQ_ms directo se usa si coincide con los puntos
    disponibles; si no, se rechaza (el aviso se da al leer)."""
    out = {}
    for seq in _by_rater(beats).values():
        for j, b in enumerate(seq):
            nxt = seq[j + 1] if j + 1 < len(seq) and _consecutive(b, seq[j + 1]) else None
            v = {}
            for p in POINTS:
                pv = REJ if p in b.rejected else b.points.get(p)
                v[p] = (NM if b.estado == "no_medible" else pv, "punto")
            for k, (a, z, use_next) in INTERVALS.items():
                if b.estado == "no_medible":
                    v[k] = (NM, "latido no medible")
                    continue
                if k == "TQ":
                    v[k] = _tq_value(b, nxt)
                    continue
                if k in b.intervals:
                    v[k] = (b.intervals[k], "intervalo")
                    continue
                if k in b.rejected:
                    v[k] = (REJ, "intervalo rechazado por la validación")
                    continue
                if k == "RR":
                    v[k] = (None, "RR no medido (t_R_s solo empareja)")
                    continue
                if use_next and nxt is None:
                    v[k] = (None, "sin latido siguiente consecutivo")
                    continue
                src = nxt if use_next else b
                pa = REJ if a in b.rejected else b.points.get(a)
                pz = (REJ if z in src.rejected else src.points.get(z)) if src is not None else None
                if pa == REJ or pz == REJ:
                    v[k] = (REJ, "punto rechazado por la validación")
                elif pa == NM or pz == NM:
                    v[k] = (NM, "punto no medible")
                elif isinstance(pa, float) and isinstance(pz, float):
                    v[k] = ((pz - pa) * 1000.0, "derivado de puntos")
                else:
                    v[k] = (None, "sin puntos")
            out[id(b)] = v
    return out


def _tq_value(b: Beat, nxt: Beat | None):
    """TQ de un latido según la regla de beat_values (P0-05)."""
    if "TQ" in b.rejected:
        return (REJ, "TQ rechazado por la validación (unidad o contradicción)")
    tf = REJ if "T_fin" in b.rejected else b.points.get("T_fin")
    sources = []
    if b.qrs_next is not None:
        sources.append(("QRS siguiente", b.qrs_next))
    if nxt is not None and nxt.points.get("QRS_inicio") is not None:
        sources.append(("latido consecutivo", REJ if "QRS_inicio" in nxt.rejected else nxt.points["QRS_inicio"]))
    derived = []
    for name, q in sources:
        if tf == REJ or q == REJ:
            return (REJ, "punto rechazado por la validación")
        if tf == NM or q == NM:
            derived.append((name, NM))
        elif isinstance(tf, float) and isinstance(q, float):
            derived.append((name, (q - tf) * 1000.0))
    nums = [(n, v) for n, v in derived if isinstance(v, float)]
    if len(nums) == 2 and abs(nums[0][1] - nums[1][1]) > TQ_TOL_MS:
        return (REJ, "TQ contradictorio entre QRS_inicio_siguiente_s y el latido consecutivo medido")
    direct = b.intervals.get("TQ")
    if direct is not None:
        if direct == NM:
            return (NM, "TQ no medible")
        if nums:
            if abs(direct - nums[0][1]) > TQ_TOL_MS:
                return (REJ, "TQ_ms contradictorio con los puntos")
            return (direct, "intervalo (coincide con los puntos)")
        return (direct, "intervalo")
    if nums:
        return (nums[0][1], f"derivado de puntos ({nums[0][0]})")
    if any(v == NM for _, v in derived):
        return (NM, "punto no medible")
    if b.qrs_next is None and nxt is None:
        return (None, "sin QRS_inicio del latido siguiente (ni columna ni latido consecutivo medido)")
    return (None, "sin puntos")


# --------------------------------------------------------------------------- emparejamiento
def match(ref: list[Beat], test: list[Beat], tol_ms: float | None = None, tol_frac_rr: float = 0.4):
    """Empareja cada latido de `ref` con un latido de `test` del mismo registro y canal por t_R.

    Regla (documentada y determinista): candidatos = latidos de test con |Δt_R| ≤ tolerancia, donde tolerancia =
    tol_ms si se da; si no, min(50 ms, tol_frac_rr · RR mediano de test en ese registro). Con un candidato y sin otro
    latido de ref que lo reclame → «emparejado». Con 2 o más candidatos → «ambiguo» (no se empareja). Si dos latidos
    de ref reclaman el mismo de test → «conflicto» (ninguno se empareja). Sin candidatos → «sin pareja».
    Devuelve [{ref, test, estado, dt_ms, tolerancia_ms}]."""
    by_key = {}
    for b in test:
        by_key.setdefault((b.registro, b.canal), []).append(b)
    rows = []
    for key, seq in by_key.items():
        seq.sort(key=lambda b: b.t_R)
    for r in ref:
        chans = [c for (reg, c) in by_key if reg == r.registro]
        seq = by_key.get((r.registro, r.canal)) or by_key.get((r.registro, ""))
        if seq is None and r.canal == "" and len(chans) == 1:
            seq = by_key[(r.registro, chans[0])]  # sin derivación indicada y una sola posible
        if not seq:
            estado = ("sin registro automático" if not chans else "derivación no indicada" if r.canal == ""
                      else "derivación sin correspondencia")
            rows.append({"ref": r, "test": None, "estado": estado, "dt_ms": None, "tolerancia_ms": None,
                         "derivaciones_disponibles": ", ".join(sorted(chans))})
            continue
        t = np.array([b.t_R for b in seq])
        rr = np.diff(t)
        tol = tol_ms if tol_ms is not None else min(50.0, tol_frac_rr * 1000.0 * float(np.median(rr))) if rr.size else 50.0
        cand = [b for b in seq if abs(b.t_R - r.t_R) * 1000.0 <= tol]
        if not cand:
            rows.append({"ref": r, "test": None, "estado": "sin pareja", "dt_ms": None, "tolerancia_ms": tol})
        elif len(cand) > 1:
            rows.append({"ref": r, "test": None, "estado": "ambiguo", "dt_ms": None, "tolerancia_ms": tol,
                         "candidatos": len(cand)})
        else:
            rows.append({"ref": r, "test": cand[0], "estado": "emparejado",
                         "dt_ms": (cand[0].t_R - r.t_R) * 1000.0, "tolerancia_ms": tol})
    claimed = {}
    for row in rows:
        if row["test"] is not None:
            claimed.setdefault(id(row["test"]), []).append(row)
    for lst in claimed.values():
        if len(lst) > 1:
            for row in lst:
                row["test"], row["estado"] = None, "conflicto"
    return rows


# --------------------------------------------------------------------------- estadística
def _q(x, p):
    return float(np.percentile(x, p)) if len(x) else None


def loa_from_components(ms_b: float, ms_w: float, m, center: float) -> dict:
    """Límites de acuerdo de Bland y Altman (2007, valor verdadero variable) a partir del ANOVA de un factor:
    divisor = ((Σmᵢ)² − Σmᵢ²) / ((k − 1)·Σmᵢ); varianza entre = (CM entre − CM dentro) / divisor (0 si negativa);
    DE = √(varianza entre + CM dentro); límites = centro ± 1,96·DE. Comprobado con el ejemplo publicado."""
    m = np.asarray(m, dtype=float)
    k, n = m.size, float(m.sum())
    div = (n ** 2 - float(np.sum(m ** 2))) / ((k - 1) * n)
    s2_b = max((ms_b - ms_w) / div, 0.0)
    sd = math.sqrt(s2_b + ms_w)
    return {"divisor": div, "var_entre": s2_b, "de_total_ms": sd, "de_entre_sujetos_ms": math.sqrt(s2_b),
            "de_dentro_ms": math.sqrt(ms_w), "centro_ms": center, "lim_inf_ms": center - 1.96 * sd,
            "lim_sup_ms": center + 1.96 * sd}


def repeated_measures_loa(d: np.ndarray, groups: np.ndarray) -> dict:
    """Límites de acuerdo con varias medidas por sujeto (Bland y Altman, 2007, valor verdadero variable).
    Centro: media de todas las diferencias (ponderada por latido), como en el artículo. Supone varianza dentro de
    sujeto constante y diferencias independientes dentro de cada sujeto (latidos seguidos pueden no serlo)."""
    labels = list(dict.fromkeys(groups.tolist()))
    k, n = len(labels), d.size
    if k < 2 or n <= k:
        return {"estimable": False, "motivo": "se necesitan al menos 2 sujetos y más observaciones que sujetos"}
    m = np.array([np.sum(groups == g) for g in labels], dtype=float)
    means = np.array([d[groups == g].mean() for g in labels])
    ss_w = float(sum(((d[groups == g] - mu) ** 2).sum() for g, mu in zip(labels, means)))
    ss_b = float(np.sum(m * (means - d.mean()) ** 2))
    r = loa_from_components(ss_b / (k - 1), ss_w / (n - k), m, float(d.mean()))
    return {"estimable": True, "sesgo_ms": r["centro_ms"], **r,
            "metodo": "Bland y Altman (2007), medidas repetidas con valor verdadero variable",
            "diseno": ("pares emparejados latido a latido (ambos métodos miden el mismo latido); el caso de valor "
                       "estable con mediciones no emparejadas no se aplica en esta herramienta")}


def cluster_bootstrap(d: np.ndarray, groups: np.ndarray, stat, n_boot: int = 2000, seed: int = 1):
    """IC 95 % por percentiles remuestreando sujetos completos (no latidos). Cada sujeto remuestreado recibe una
    etiqueta propia: si un sujeto sale dos veces, cuenta como dos sujetos (P0-03; antes se fusionaban)."""
    labels = list(dict.fromkeys(groups.tolist()))
    idx = {g: np.where(groups == g)[0] for g in labels}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(len(labels), size=len(labels), replace=True)
        sel = np.concatenate([idx[labels[i]] for i in pick])
        new_g = np.concatenate([np.full(idx[labels[i]].size, j) for j, i in enumerate(pick)])
        vals.append(stat(d[sel], new_g))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def t_interval_subject_means(d: np.ndarray, groups: np.ndarray) -> tuple[float, float]:
    """IC 95 % t de Student de la media de las medias por sujeto (k − 1 grados de libertad)."""
    from scipy import stats as st
    means = np.array([d[groups == g].mean() for g in dict.fromkeys(groups.tolist())])
    k = means.size
    h = float(st.t.ppf(0.975, k - 1) * means.std(ddof=1) / math.sqrt(k))
    return float(means.mean() - h), float(means.mean() + h)


def _bias_of_means(d, g):
    return float(np.mean([d[g == x].mean() for x in dict.fromkeys(g.tolist())]))


def summarize(pairs: list[dict], variable: str, umbral_ms: float, min_sujetos: int = 5, n_boot: int = 2000,
              seed: int = 1, min_sujetos_bootstrap: int = MIN_SUBJECTS_BOOTSTRAP) -> dict:
    """Estadísticos de una variable sobre pares con valor numérico en ambos lados.

    Sesgos: «por latido» (media de todas las diferencias, centro de los límites de Bland y Altman 2007) y
    «por sujeto» (media de las medias por sujeto). IC 95 % del sesgo por sujeto: t sobre las medias por sujeto, con
    al menos max(3, min_sujetos) sujetos. IC de la mediana de |dif|: bootstrap por sujeto, solo con al menos
    min_sujetos_bootstrap sujetos. Con menos de min_sujetos, los límites de acuerdo se marcan «orientativos»."""
    ok = [p for p in pairs if isinstance(p["a"], float) and isinstance(p["m"], float)]
    d = np.array([p["a"] - p["m"] for p in ok])
    g = np.array([p["sujeto"] for p in ok])
    regs = sorted({p["registro"] for p in ok})
    subj = sorted(set(g.tolist()))
    out = {"variable": variable, "n_pares": len(ok), "n_registros": len(regs), "n_sujetos": len(subj),
           "n_ref_medidos": sum(isinstance(p["m"], float) for p in pairs),
           "n_ref_no_medible": sum(p["m"] == NM for p in pairs),
           "n_ref_rechazados": sum(p["m"] == REJ for p in pairs),
           "n_ref_ambiguo": sum(p["m"] == AMB for p in pairs),
           "n_auto_no_disponible": sum(isinstance(p["m"], float) and not isinstance(p["a"], float) for p in pairs)}
    if variable == "TQ":  # P0-05: representables, a revisar; no se asumen fisiológicos
        out["n_ref_tq_negativo"] = sum(isinstance(p["m"], float) and p["m"] < 0 for p in pairs)
        out["n_auto_tq_negativo"] = sum(isinstance(p["a"], float) and p["a"] < 0 for p in pairs)
    if not len(d):
        return {**out, "nota": "sin pares con valor en ambos lados"}
    ad = np.abs(d)
    per_subject = [float(d[g == s].mean()) for s in subj]
    out.update({
        "sesgo_por_latido_ms": float(d.mean()), "sesgo_por_sujeto_ms": float(np.mean(per_subject)),
        "mediana_dif_ms": _q(d, 50), "p10_dif_ms": _q(d, 10),
        "p90_dif_ms": _q(d, 90), "mediana_abs_ms": _q(ad, 50), "p90_abs_ms": _q(ad, 90), "max_abs_ms": float(ad.max()),
        "de_entre_medias_por_sujeto_ms": float(np.std(per_subject, ddof=1)) if len(per_subject) > 1 else None,
        "latidos_por_sujeto_min_max": f"{min(int(np.sum(g == s)) for s in subj)}–{max(int(np.sum(g == s)) for s in subj)}",
        "n_discordantes": int(np.sum(ad > umbral_ms)), "umbral_discordancia_ms": umbral_ms,
        "distribucion_abs": {f"≤{BINS_MS[0]:g}": int(np.sum(ad <= BINS_MS[0])),
                             **{f"{a:g}–{b:g}": int(np.sum((ad > a) & (ad <= b))) for a, b in zip(BINS_MS, BINS_MS[1:])},
                             f">{BINS_MS[-1]:g}": int(np.sum(ad > BINS_MS[-1]))}})
    loa = repeated_measures_loa(d, g)
    k = len(subj)
    if loa.get("estimable"):
        loa["orientativo"] = k < min_sujetos
    out["limites_acuerdo"] = loa
    notas = []
    if k >= max(3, min_sujetos):
        out["ic95_sesgo_por_sujeto_t_ms"] = t_interval_subject_means(d, g)
        notas.append(f"IC 95 % del sesgo por sujeto: t de Student sobre {k} medias por sujeto; estima la media de los "
                     "sesgos de los sujetos (no el sesgo por latido). Supone medias por sujeto aproximadamente "
                     "simétricas: con pocos sujetos y efectos asimétricos cubre menos (≈ 91–93 % en la simulación de "
                     "P0-04).")
    else:
        notas.append(f"Sin IC del sesgo: {k} sujeto(s) < {max(3, min_sujetos)}.")
    if k >= min_sujetos_bootstrap:
        out["ic95_mediana_abs_bootstrap_sujetos_ms"] = cluster_bootstrap(
            d, g, lambda x, _: float(np.median(np.abs(x))), n_boot, seed)
        notas.append(f"IC de la mediana de |dif|: bootstrap por sujeto ({n_boot} réplicas, semilla {seed}); "
                     "percentil: cubre menos del 95 % (≈ 87–94 % con 12–20 sujetos en la simulación de P0-04).")
    else:
        notas.append(f"Sin IC de la mediana de |dif|: {k} sujeto(s) < {min_sujetos_bootstrap} (el bootstrap por "
                     "sujeto cubre por debajo de lo nominal con pocos sujetos).")
    if loa.get("orientativo"):
        notas.append(f"Límites de acuerdo orientativos: {k} sujeto(s) < {min_sujetos}.")
    if loa.get("estimable"):
        notas.append("Los límites de acuerdo son estimaciones puntuales, sin IC: con pocos sujetos la proporción real "
                     "de diferencias dentro de ellos suele ser menor del 95 % (≈ 84–92 % con 3–5 sujetos en la "
                     "simulación de P0-04).")
    notas.append("Percentiles y mediana agrupan latidos correlacionados; los sujetos con más latidos pesan más.")
    out["nota"] = " ".join(notas)
    return out


# --------------------------------------------------------------------------- comparación completa
def thresholds(umbral_ms) -> dict:
    """Umbral de discordancia por variable: un número (el mismo para todas) o {variable: ms}; las variables que
    falten usan 20 ms."""
    if isinstance(umbral_ms, dict):
        return {k: float(umbral_ms.get(k, 20.0)) for k in list(INTERVALS) + list(POINTS)}
    return {k: float(umbral_ms) for k in list(INTERVALS) + list(POINTS)}


PROTOCOL_THRESHOLDS = {"QRS": 10.0, "QT": 20.0, "TQ": 20.0, "TpTe": 15.0, "PR": 15.0, "RR": 10.0,
                       "QRS_inicio": 10.0, "QRS_fin": 10.0, "T_pico": 15.0, "T_fin": 20.0, "P_inicio": 15.0}


GROUP_KEYS = ("canal", "condicion", "conjunto")


def group_key(beat: Beat) -> tuple:
    """Unidad de análisis (P0-05): derivación, condición y conjunto. Nunca se combinan automáticamente."""
    return tuple(getattr(beat, k) for k in GROUP_KEYS)


def compare(ref: list[Beat], test: list[Beat], umbral_ms: float | dict = 20.0, tol_ms: float | None = None,
            min_sujetos: int = 5, n_boot: int = 2000, seed: int = 1, etiqueta: str = "automático − manual",
            metodo: str = "") -> dict:
    """Compara una referencia (un solo evaluador y sesión) con otra serie de latidos (un solo método).

    P0-05: los estadísticos se calculan **por grupo** (derivación, condición, conjunto) y se devuelven en
    `grupos`, cada uno con sus denominadores. Con un solo grupo, `estadisticos` es ese grupo (compatibilidad); con
    varios, `estadisticos` queda vacío para que nadie lea una mezcla como resultado. Los latidos de referencia sin
    sujeto o con identidades incoherentes se excluyen con un aviso. Con varios evaluadores en la referencia, sus
    latidos competirían por el mismo latido comparado: use `compare_by_rater`."""
    if len({b.rater for b in ref}) > 1:
        raise ValueError("la referencia tiene varios evaluadores o sesiones: compárelos por separado "
                         "(compare_by_rater) o entre sí (interobserver)")
    if len({b.rater for b in test}) > 1:  # C01
        raise ValueError("la serie comparada contiene varios métodos o evaluadores (" + ", ".join(
            sorted({b.rater for b in test})) + "): compare cada método por separado con la referencia")
    by_rc = {}
    for b in test:
        by_rc.setdefault((b.registro, b.canal), []).append(b.t_R)
    for (reg, can), ts in by_rc.items():
        ts = sorted(ts)
        if any(t2 - t1 < 0.001 for t1, t2 in zip(ts, ts[1:])):
            raise ValueError(f"la serie comparada tiene latidos duplicados en {reg} · {can} (¿dos proyectos o dos "
                             "archivos del mismo registro y método?): no se puede emparejar sin ambigüedad")
    avisos = []
    sin_sujeto = [b for b in ref if not b.sujeto]
    if sin_sujeto:
        avisos.append(f"{len(sin_sujeto)} latido(s) de referencia sin sujeto: excluidos (el sujeto es la unidad "
                      "estadística y no se sustituye por el registro)")
    id_issues = []
    ref = check_identities([b for b in ref if b.sujeto], id_issues)
    avisos += [i["problema"] for i in id_issues]
    conj = sorted({b.conjunto for b in ref})
    if len(conj) > 1:
        avisos.append("la referencia mezcla conjuntos (" + ", ".join(c or "(sin conjunto)" for c in conj)
                      + "): se analizan por separado; no combine desarrollo, piloto y validación")
    thr = thresholds(umbral_ms)
    vals = beat_values(ref + test)
    for r in ref:  # contradicciones detectadas al combinar latidos (no visibles al leer una fila): se informan
        tqv, tqsrc = vals[id(r)]["TQ"]
        if tqv == REJ and "contradictorio" in tqsrc:
            avisos.append(f"TQ rechazado en {r.registro} · {r.canal} · latido {r.latido or r.t_R}: {tqsrc}")
    m = match(ref, test, tol_ms)
    names = list(INTERVALS) + list(POINTS)
    pairs = {}
    pair_rows, disc = [], []
    for row in m:
        r, t = row["ref"], row["test"]
        gk = group_key(r)
        pairs.setdefault(gk, {k: [] for k in names})
        base = {"registro": r.registro, "sujeto": r.sujeto, "canal": r.canal, "condicion": r.condicion,
                "conjunto": r.conjunto, "evaluador_ref": r.rater, "metodo": metodo,
                "latido_ref": r.latido, "t_R_ref_s": r.t_R, "estado_emparejamiento": row["estado"],
                "latido_test": t.latido if t else "", "dt_R_ms": row["dt_ms"], "tolerancia_ms": row["tolerancia_ms"],
                "estado_latido_ref": r.estado}
        if t is None:
            pair_rows.append(base)
            continue
        vr, vt = vals[id(r)], vals[id(t)]
        for k in names:
            mval, msrc = vr[k]
            aval, asrc = vt[k]
            if k in POINTS:  # diferencias de puntos en ms
                mval_c = mval * 1000.0 if isinstance(mval, float) else mval
                aval_c = aval * 1000.0 if isinstance(aval, float) else aval
            else:
                mval_c, aval_c = mval, aval
            if r.estado == "ambiguo":
                mval_c = AMB
            pairs[gk][k].append({"registro": r.registro, "sujeto": r.sujeto, "m": mval_c, "a": aval_c,
                                 "proc": _stratum(t, k)})
            base[f"{k}_ref"] = mval if mval is not None else ""
            base[f"{k}_test"] = aval if aval is not None else ""
            base[f"{k}_fuente_ref"] = msrc
            if isinstance(mval_c, float) and isinstance(aval_c, float):
                dd = aval_c - mval_c
                base[f"{k}_dif_ms"] = dd
                if abs(dd) > thr[k]:
                    disc.append({"registro": r.registro, "canal": r.canal, "condicion": r.condicion,
                                 "conjunto": r.conjunto, "latido_ref": r.latido, "t_R_s": r.t_R, "variable": k,
                                 "ref": mval, "test": aval, "dif_ms": dd, "confianza_ref": r.confianza,
                                 "notas_ref": r.notas})
            if k == "TQ" and isinstance(mval_c, float) and mval_c < 0:
                base["TQ_negativo_revisar"] = "sí (representable; no se asume fisiológico)"
        pair_rows.append(base)
    grupos = []
    for gk in sorted({group_key(r) for r in ref}):
        gp = pairs.get(gk, {k: [] for k in names})
        stats = [summarize(gp[k], k, thr[k], min_sujetos, n_boot, seed) for k in names]
        for st_k in stats:  # P0-03: mismas métricas separadas por procedencia de los marcadores automáticos
            pk = gp[st_k["variable"]]
            strata = sorted({p["proc"] for p in pk if p["proc"]})
            if len(strata) > 1 or (strata and strata[0] != "sin_procedencia"):
                st_k["por_procedencia"] = {s_: summarize([p for p in pk if p["proc"] == s_], st_k["variable"],
                                                         thr[st_k["variable"]],
                                                         min_sujetos, n_boot, seed) for s_ in strata}
        grefs = [r for r in ref if group_key(r) == gk]
        gcounts = {}
        for row in m:
            if group_key(row["ref"]) == gk:
                gcounts[row["estado"]] = gcounts.get(row["estado"], 0) + 1
        grupos.append({"clave": dict(zip(GROUP_KEYS, gk)), "n_latidos_ref": len(grefs),
                       "n_sujetos_ref": len({r.sujeto for r in grefs}),
                       "n_registros_ref": len({r.registro for r in grefs}),
                       "emparejamiento": gcounts, "estadisticos": stats})
    counts = {}
    for row in m:
        counts[row["estado"]] = counts.get(row["estado"], 0) + 1
    return {"etiqueta": etiqueta, "metodo": metodo, "emparejamiento": counts, "pares": pair_rows, "grupos": grupos,
            "estadisticos": grupos[0]["estadisticos"] if len(grupos) == 1 else [],
            "discordantes": disc, "avisos": avisos, "n_ref": len(ref), "n_test": len(test),
            "parametros": {"umbral_ms": thr, "tolerancia_ms": tol_ms or "min(50 ms, 0,4·RR mediano)",
                           "min_sujetos": min_sujetos, "bootstrap": n_boot, "semilla": seed,
                           "agrupacion": "por " + ", ".join(GROUP_KEYS) + "; sin combinación automática"}}


def _stratum(beat: Beat, variable: str) -> str:
    """Procedencia de los marcadores automáticos que usa una variable en ese latido: «con_copiado» si alguno se
    copió del promedio, «latido_a_latido» si todos se situaron en el latido, «no_registrada» si falta el dato;
    «sin_procedencia» si la fuente no la da (CSV o evaluador) o la variable usa otro latido (TQ, RR)."""
    from ..analysis import provenance as PV
    if not beat.procedencia:
        return "sin_procedencia"
    if variable in POINTS:
        need = [variable]
    else:
        a, z, use_next = INTERVALS[variable]
        if use_next or variable == "RR":
            return "sin_procedencia"
        need = [a, z]
    cats = [beat.procedencia.get(x) for x in need]
    if any(c == "copiado" for c in cats):
        return "con_copiado"
    if all(c in PV.INDIVIDUAL for c in cats):
        return "latido_a_latido"
    return "no_registrada"


def compare_by_rater(manual: list[Beat], test: list[Beat], metodo: str = "", **kw) -> dict[str, dict]:
    """{evaluador#sesión: comparación con `test`}, una por evaluador y sesión (cada una, por grupos)."""
    lab = metodo or "automático"
    return {r: compare([b for b in manual if b.rater == r], test, etiqueta=f"{lab} − {r}", metodo=metodo, **kw)
            for r in sorted({b.rater for b in manual})}


def interobserver(manual: list[Beat], **kw) -> list[dict]:
    """Concordancia entre cada par de evaluadores (o sesiones del mismo evaluador): A − B."""
    raters = sorted({b.rater for b in manual})
    out = []
    for i, a in enumerate(raters):
        for b in raters[i + 1:]:
            ra = [x for x in manual if x.rater == a]
            rb = [x for x in manual if x.rater == b]
            out.append(compare(rb, ra, etiqueta=f"{a} − {b}", **kw))
    return out


# --------------------------------------------------------------------------- informe
def _svg_scatter(points, title, path, loa=None, w=640, h=360):
    """Diferencia frente a media (Bland-Altman): puntos por sujeto, centro y límites de acuerdo de medidas
    repetidas (si se dan, en `loa`); points: [(media, dif, grupo)]."""
    if not points:
        return None
    xs = np.array([p[0] for p in points])
    ys = np.array([p[1] for p in points])
    x0, x1 = float(xs.min()), float(xs.max())
    lims = [loa["lim_inf_ms"], loa["lim_sup_ms"]] if loa and loa.get("estimable") else []
    ylim = max([float(np.abs(ys).max()), 1.0] + [abs(v) for v in lims]) * 1.15
    x0, x1 = (x0 - 1, x1 + 1) if x1 - x0 < 1e-9 else (x0, x1)
    L, R, T, B = 60, 20, 30, 40

    def X(v):
        return L + (v - x0) / (x1 - x0) * (w - L - R)

    def Y(v):
        return T + (ylim - v) / (2 * ylim) * (h - T - B)
    groups = list(dict.fromkeys(p[2] for p in points))
    pal = ["#2a6fdb", "#d94f2b", "#1b9e77", "#7570b3", "#e6ab02", "#666666"]
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="sans-serif" font-size="11">',
         f'<rect width="{w}" height="{h}" fill="white"/>', f'<text x="{L}" y="18" font-size="13">{title}</text>',
         f'<line x1="{L}" y1="{Y(0):.1f}" x2="{w - R}" y2="{Y(0):.1f}" stroke="#999"/>']
    bias = float(ys.mean())
    s.append(f'<line x1="{L}" y1="{Y(bias):.1f}" x2="{w - R}" y2="{Y(bias):.1f}" stroke="#333" stroke-dasharray="4 3"/>')
    for v in lims:
        s.append(f'<line x1="{L}" y1="{Y(v):.1f}" x2="{w - R}" y2="{Y(v):.1f}" stroke="#b33" stroke-dasharray="2 3"/>')
    for (mx, dy, gname) in points:
        c = pal[groups.index(gname) % len(pal)]
        s.append(f'<circle cx="{X(mx):.1f}" cy="{Y(dy):.1f}" r="2.5" fill="{c}" fill-opacity="0.7"/>')
    s.append(f'<text x="8" y="{Y(ylim * 0.9):.1f}">+{ylim:.0f} ms</text><text x="8" y="{Y(-ylim * 0.9):.1f}">−{ylim:.0f} ms</text>')
    s.append(f'<text x="{L}" y="{h - 10}">media de ambos (ms): {x0:.0f} … {x1:.0f}; línea discontinua: media de las '
             f'diferencias (por latido); rojo: límites de acuerdo (medidas repetidas'
             f'{", orientativos" if loa and loa.get("orientativo") else ""}); colores: sujetos ({len(groups)})</text></svg>')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(s))
    return path


def _group_label(clave: dict) -> str:
    return " · ".join(f"{n} {clave.get(k) or '(sin indicar)'}" for k, n in
                      (("canal", "derivación"), ("condicion", "condición"), ("conjunto", "conjunto")))


def _slug(clave: dict) -> str:
    import re
    return "_".join(re.sub(r"[^A-Za-z0-9]+", "-", clave.get(k) or "na") for k in GROUP_KEYS)


def _f1(v):
    return "—" if v is None else f"{v:.1f}"


def _stats_table(stats: list[dict]) -> list[str]:
    L = ["| Variable | Pares | Sujetos (latidos/sujeto) | Ref. no medible / rechazada / ambigua | Auto no disp. "
         "| Sesgo por sujeto (IC 95 %) | Sesgo por latido | Mediana dif. | P10–P90 dif. | Mediana \\|dif\\| "
         "| P90 \\|dif\\| | Límites de acuerdo (medidas repetidas) | Discordantes |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in stats:
        extra = f"; TQ negativos ref. {s['n_ref_tq_negativo']} (revisar)" if s.get("n_ref_tq_negativo") else ""
        if not s.get("n_pares"):
            L.append(f"| {s['variable']} | 0 | 0 | {s['n_ref_no_medible']} / {s['n_ref_rechazados']} / "
                     f"{s['n_ref_ambiguo']} | {s['n_auto_no_disponible']} | — | — | — | — | — | — | — | —{extra} |")
            continue
        loa = s["limites_acuerdo"]
        loa_t = (f"{loa['lim_inf_ms']:.1f} a {loa['lim_sup_ms']:.1f}" + (" (orientativos)" if loa.get("orientativo")
                 else "")) if loa.get("estimable") else "no estimable"
        ic = s.get("ic95_sesgo_por_sujeto_t_ms")
        bias = _f1(s["sesgo_por_sujeto_ms"]) + (f" ({ic[0]:.1f} a {ic[1]:.1f})" if ic else " (sin IC)")
        L.append(f"| {s['variable']} | {s['n_pares']} | {s['n_sujetos']} ({s['latidos_por_sujeto_min_max']}) | "
                 f"{s['n_ref_no_medible']} / {s['n_ref_rechazados']} / {s['n_ref_ambiguo']} | "
                 f"{s['n_auto_no_disponible']} | {bias} | {_f1(s['sesgo_por_latido_ms'])} | "
                 f"{_f1(s['mediana_dif_ms'])} | {_f1(s['p10_dif_ms'])} a {_f1(s['p90_dif_ms'])} | "
                 f"{_f1(s['mediana_abs_ms'])} | {_f1(s['p90_abs_ms'])} | {loa_t} | "
                 f"{s['n_discordantes']} (> {s['umbral_discordancia_ms']:g} ms){extra} |")
    return L


def write_report(result: dict, out_dir: str, issues: list | None = None, inter: list | None = None,
                 origen: dict | None = None) -> str:
    """Informe por grupos (P0-05): una sección por derivación · condición · conjunto, con sus denominadores; sin
    resultados combinados entre grupos."""
    os.makedirs(out_dir, exist_ok=True)

    def wcsv(name, rows):
        if not rows:
            return
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, keys)
            w.writeheader()
            w.writerows([{k: ("" if r.get(k) is None else r.get(k)) for k in keys} for r in rows])
    grupos = result.get("grupos") or []
    wcsv("pares.csv", result["pares"])
    wcsv("discordantes.csv", result["discordantes"])
    wcsv("validacion_entrada.csv", issues or [])
    flat = []
    for g in grupos:
        for s in g["estadisticos"]:
            f = {**{f"grupo_{k}": v for k, v in g["clave"].items()}, "grupo_n_latidos_ref": g["n_latidos_ref"],
                 "grupo_n_sujetos_ref": g["n_sujetos_ref"], "grupo_n_registros_ref": g["n_registros_ref"]}
            f.update({k: v for k, v in s.items() if not isinstance(v, (dict, tuple, list))})
            loa = s.get("limites_acuerdo") or {}
            f.update({f"loa_{k}": v for k, v in loa.items() if k not in ("metodo", "diseno")})
            for k in ("ic95_sesgo_por_sujeto_t_ms", "ic95_mediana_abs_bootstrap_sujetos_ms"):
                if s.get(k):
                    f[k] = f"{s[k][0]:.2f} a {s[k][1]:.2f}"
            flat.append(f)
    wcsv("estadisticos.csv", flat)
    with open(os.path.join(out_dir, "resultado.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in result.items() if k != "pares"}, f, ensure_ascii=False, indent=1, default=str)
    L = ["# Informe de concordancia", "",
         "> Herramienta de P0-02, auditada en P0-03/P0-04 y corregida en P0-05. Una medición manual es una referencia "
         "con su propio error, no la verdad. Los latidos de un mismo sujeto están correlacionados. **Cada derivación, "
         "condición y conjunto se analiza por separado; no hay resultados combinados entre grupos.**", "",
         f"- Comparación: {result['etiqueta']} (diferencia = método − manual cuando aplica).",
         f"- Latidos de referencia: {result['n_ref']}; latidos comparados: {result['n_test']}; grupos: {len(grupos)}.",
         f"- Emparejamiento (total): {result['emparejamiento']} (regla en `concordance.match`).",
         f"- Parámetros: {result['parametros']}."]
    if origen:
        L.append(f"- Origen: {origen}.")
    if issues:
        L.append(f"- Validación de la entrada: {sum(i['nivel'] == 'error' for i in issues)} fila(s) o identidad(es) "
                 f"bloqueada(s), {sum(i['nivel'] == 'rechazado' for i in issues)} valor(es) rechazado(s), "
                 f"{sum(i['nivel'] == 'revision' for i in issues)} para revisar, "
                 f"{sum(i['nivel'] == 'aviso' for i in issues)} aviso(s) (`validacion_entrada.csv`).")
    if result.get("avisos"):
        L += ["", "Avisos:", ""] + [f"- {a}" for a in result["avisos"]]
    L += ["", "Sesgo por sujeto = media de las medias por sujeto (cada sujeto pesa igual), con IC t solo con ≥ "
              f"{max(3, result['parametros']['min_sujetos'])} sujetos. Sesgo por latido = media de todas las "
              "diferencias, centro de los límites de acuerdo (Bland y Altman 2007). Los sujetos se cuentan por su "
              "seudónimo, no por registro."]
    for g in grupos:
        stats = g["estadisticos"]
        L += ["", f"## Grupo: {_group_label(g['clave'])}", "",
              f"Denominadores: {g['n_latidos_ref']} latidos de referencia de {g['n_sujetos_ref']} sujeto(s) y "
              f"{g['n_registros_ref']} registro(s); emparejamiento {g['emparejamiento']}.", ""]
        L += _stats_table(stats)
        prov_rows = [(s["variable"], k_, x) for s in stats for k_, x in (s.get("por_procedencia") or {}).items()]
        if prov_rows:
            L += ["", "Por procedencia de los marcadores automáticos (con_copiado: algún extremo copiado del promedio):",
                  "", "| Variable | Procedencia | Pares | Sujetos | Sesgo por sujeto | Mediana \\|dif\\| | P90 \\|dif\\| |",
                  "|---|---|---|---|---|---|---|"]
            for v, k_, x in prov_rows:
                L.append(f"| {v} | {k_} | {x['n_pares']} | {x['n_sujetos']} | {_f1(x.get('sesgo_por_sujeto_ms'))} | "
                         f"{_f1(x.get('mediana_abs_ms'))} | {_f1(x.get('p90_abs_ms'))} |")
        L += ["", "Notas por variable:", ""] + [f"- {s['variable']}: {s.get('nota', '')}" for s in stats]
        L += ["", "Distribución de |diferencia| (ms):", ""]
        for s in stats:
            if s.get("distribucion_abs"):
                L.append(f"- {s['variable']}: " + ", ".join(f"{k}: {v}" for k, v in s["distribucion_abs"].items()))
        gp = [r for r in result["pares"] if all(r.get(k, "") == g["clave"][k] for k in GROUP_KEYS)]
        for k in INTERVALS:
            pts = [(((r.get(f"{k}_ref") or 0) + (r.get(f"{k}_test") or 0)) / 2, r[f"{k}_dif_ms"], r["sujeto"])
                   for r in gp if f"{k}_dif_ms" in r]
            st_k = next((x for x in stats if x["variable"] == k), {})
            name = f"acuerdo_{_slug(g['clave'])}_{k}.svg"
            if _svg_scatter(pts, f"{k}: {result['etiqueta']} · {_group_label(g['clave'])}",
                            os.path.join(out_dir, name), st_k.get("limites_acuerdo")):
                L.append(f"- ![{k}]({name})")
    if inter:
        L += ["", "## Entre evaluadores", ""]
        for r in inter:
            for g in r.get("grupos") or []:
                L += [f"### {r['etiqueta']} · {_group_label(g['clave'])}", ""]
                for s in g["estadisticos"]:
                    if s.get("n_pares"):
                        L.append(f"- {s['variable']}: {s['n_pares']} pares, {s['n_sujetos']} sujeto(s); mediana dif. "
                                 f"{_f1(s['mediana_dif_ms'])} ms; mediana |dif| {_f1(s['mediana_abs_ms'])} ms; "
                                 f"{s['n_discordantes']} > {s['umbral_discordancia_ms']:g} ms")
                L.append("")
    L += ["", "Archivos: `pares.csv` (cada latido con su grupo, emparejamiento y fuente del valor), `estadisticos.csv` "
              "(una fila por grupo y variable), `discordantes.csv`, `validacion_entrada.csv`, `resultado.json`."]
    path = os.path.join(out_dir, "INFORME_CONCORDANCIA.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return path


# --------------------------------------------------------------------------- datos sintéticos de demostración
def _write_rows(path: str, rows: list[dict]) -> str:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows([{c: ("" if r.get(c) is None else r.get(c)) for c in COLUMNS} for r in rows])
    return path


def synthetic_demo(out_dir: str, seed: int = 7, n_sujetos: int = 6, n_latidos: int = 12,
                   sesgo_qt_ms: float = 8.0, ruido_ms: float = 6.0) -> dict:
    """Escribe auto.csv y manual.csv SINTÉTICOS con sesgo y ruido conocidos (QT del automático + sesgo), dos
    evaluadores, un latido no medible, un intervalo sin puntos y un latido manual entre dos R (ambiguo).
    P0-05: filas por nombre de columna; mismos números aleatorios que en P0-04."""
    rng = np.random.default_rng(seed)
    os.makedirs(out_dir, exist_ok=True)
    auto, man = [], []
    for s in range(n_sujetos):
        reg, suj = f"SINT-{s + 1:02d}", f"S{s + 1:02d}"
        rr = 0.8 + 0.1 * s
        qt_sub = 0.38 + rng.normal(0, 0.015)
        for k in range(n_latidos):
            tr = 1.0 + k * rr
            qrs_i, qrs_f = tr - 0.04, tr + 0.05
            t_f = qrs_i + qt_sub + rng.normal(0, 0.008)
            t_p = t_f - 0.08
            p_i = tr - 0.16
            auto.append({"registro": reg, "sujeto": suj, "canal": "II", "evaluador": "automatico", "latido": k + 1,
                         "t_R_s": round(tr, 4), "estado": "medido", "P_inicio_s": round(p_i, 4),
                         "QRS_inicio_s": round(qrs_i, 4), "QRS_fin_s": round(qrs_f, 4), "T_pico_s": round(t_p, 4),
                         "T_fin_s": round(t_f, 4)})
            for obs in ("obs1", "obs2"):
                e = rng.normal(0, ruido_ms / 1000.0)
                tm_f = t_f - sesgo_qt_ms / 1000.0 + e + (0.004 if obs == "obs2" else 0.0)
                row = {"registro": reg, "sujeto": suj, "canal": "II", "condicion": "basal", "conjunto": "piloto",
                       "evaluador": obs, "sesion": "1",
                       "latido": k + 1, "t_R_s": round(tr + rng.normal(0, 0.003), 4), "estado": "medido",
                       "P_inicio_s": round(p_i + rng.normal(0, 0.004), 4),
                       "QRS_inicio_s": round(qrs_i + rng.normal(0, 0.002), 4),
                       "QRS_fin_s": round(qrs_f + rng.normal(0, 0.003), 4),
                       "T_pico_s": round(t_p + rng.normal(0, 0.006), 4), "T_fin_s": round(tm_f, 4),
                       "confianza": "alta"}
                pts = ("P_inicio_s", "QRS_inicio_s", "QRS_fin_s", "T_pico_s", "T_fin_s")
                if s == 0 and k == 3:
                    row["estado"] = "no_medible"
                    for c in pts:
                        row[c] = ""
                if s == 1 and k == 2 and obs == "obs1":  # solo intervalo QT, sin puntos
                    for c in pts:
                        row[c] = ""
                    row["QT_ms"] = round((t_f - qrs_i) * 1000 - sesgo_qt_ms, 1)
                man.append(row)
        man.append({"registro": reg, "sujeto": suj, "canal": "II", "condicion": "basal", "conjunto": "piloto",
                    "evaluador": "obs1", "sesion": "1", "latido": "x",
                    "t_R_s": round(1.0 + 4.5 * rr, 4), "estado": "medido", "confianza": "baja",
                    "notas": "latido manual entre dos R (debe quedar ambiguo o sin pareja)"})
    return {"auto": _write_rows(os.path.join(out_dir, "auto.csv"), auto),
            "manual": _write_rows(os.path.join(out_dir, "manual.csv"), man),
            "sesgo_qt_esperado_ms": sesgo_qt_ms, "ruido_ms": ruido_ms}


def synthetic_demo_integridad(out_dir: str, seed: int = 11) -> dict:
    """Demostración SINTÉTICA de P0-05 con todo lo que la herramienta debe separar o señalar a la vez:
    dos derivaciones con sesgos de QT opuestos (II +10 ms, V5 −10 ms), dos condiciones (basal, valsalva; en
    valsalva el sesgo es +4 / −4 ms), cinco registros de dos sujetos (S01: R1–R3; S02: R4–R5), dos evaluadores, TQ
    directo y derivado del QRS siguiente, un TQ negativo (revisión), una fila sin sujeto, una sin derivación, una
    duplicada y un latido no medible. Devuelve las rutas y lo esperado."""
    rng = np.random.default_rng(seed)
    os.makedirs(out_dir, exist_ok=True)
    regs = [("R1", "S01"), ("R2", "S01"), ("R3", "S01"), ("R4", "S02"), ("R5", "S02")]
    bias = {("II", "basal"): 10.0, ("V5", "basal"): -10.0, ("II", "valsalva"): 4.0, ("V5", "valsalva"): -4.0}
    man, auto = [], []
    for reg, suj in regs:
        for canal in ("II", "V5"):
            for cond, t0 in (("basal", 1.0), ("valsalva", 31.0)):
                for k in range(6):
                    lat = k + 1 + (100 if cond == "valsalva" else 0)
                    tr = t0 + k * 0.9
                    qrs_i, t_f = tr - 0.04, tr + 0.36 + rng.normal(0, 0.006)
                    q_next = tr + 0.9 - 0.04
                    a_tf = t_f + bias[(canal, cond)] / 1000.0
                    auto.append({"registro": reg, "canal": canal, "evaluador": "automatico", "latido": lat,
                                 "t_R_s": round(tr, 4), "QRS_inicio_s": round(qrs_i, 4), "T_fin_s": round(a_tf, 4),
                                 "TQ_ms": round((q_next - a_tf) * 1000, 1)})
                    for ev in ("M1", "M2"):
                        tm = t_f + (0.002 if ev == "M2" else 0.0)
                        row = {"registro": reg, "sujeto": suj, "canal": canal, "condicion": cond,
                               "conjunto": "piloto", "evaluador": ev, "sesion": "1", "latido": lat,
                               "t_R_s": round(tr + rng.normal(0, 0.003), 4), "estado": "medido",
                               "QRS_inicio_s": round(qrs_i, 4), "T_fin_s": round(tm, 4)}
                        if k % 2 == 0:
                            row["QRS_inicio_siguiente_s"] = round(q_next, 4)  # TQ derivado
                        else:
                            row["TQ_ms"] = round((q_next - tm) * 1000, 1)  # TQ directo
                        man.append(row)
    # incidencias (evaluador M1)
    man.append({"registro": "R1", "sujeto": "", "canal": "II", "condicion": "basal", "conjunto": "piloto",
                "evaluador": "M1", "sesion": "1", "latido": 50, "t_R_s": 20.0, "QT_ms": 400,
                "notas": "fila sin sujeto"})
    man.append({"registro": "R1", "sujeto": "S01", "canal": "", "condicion": "basal", "conjunto": "piloto",
                "evaluador": "M1", "sesion": "1", "latido": 51, "t_R_s": 21.0, "QT_ms": 400,
                "notas": "fila sin derivación"})
    man.append({**man[0], "notas": "fila duplicada"})
    nm = next(r for r in man if r["registro"] == "R4" and r["evaluador"] == "M1" and r["latido"] == 3)
    nm.update({"estado": "no_medible", "QRS_inicio_s": "", "T_fin_s": "", "TQ_ms": "", "QRS_inicio_siguiente_s": ""})
    neg = next(r for r in man if r["registro"] == "R5" and r["evaluador"] == "M1" and r["canal"] == "II"
               and r["latido"] == 2)
    neg.update({"TQ_ms": -12.0, "T_fin_s": "", "QRS_inicio_siguiente_s": "",
                "notas": "TQ negativo medido directamente (sin puntos): debe marcarse para revisión"})
    con = next(r for r in man if r["registro"] == "R4" and r["evaluador"] == "M1" and r["canal"] == "V5"
               and r["latido"] == 4)
    con.update({"TQ_ms": 900.0, "notas": "TQ_ms que contradice el latido consecutivo medido: debe rechazarse"})
    return {"manual": _write_rows(os.path.join(out_dir, "manual.csv"), man),
            "auto": _write_rows(os.path.join(out_dir, "auto.csv"), auto),
            "sesgo_qt_esperado_ms": bias, "sujetos": {"S01": 3, "S02": 2}}
