"""Partición de la QT Database en registros de desarrollo y de prueba final (N05).

Uso:
    python -I tools/particion_qtdb.py CARPETA_QTDB docs/PARTICION_QTDB_N05.json

Reglas (fijadas antes de ajustar nada):
- La unidad es el grupo de registros que podrían ser del mismo paciente, nunca el latido ni el registro suelto.
  · European ST-T (sele0…): mismo grupo si coinciden edad y sexo de la cabecera (criterio conservador: puede
    unir pacientes distintos, pero no separa al mismo paciente). Las cabeceras no se copian; solo se usa la clave.
  · MIT-BIH: los registros 201 y 202 son del mismo sujeto (no están en la QT Database, se deja la regla).
  · Resto: un grupo por registro.
- Estratificada por base de origen: en cada base, ~40 % de los grupos van a prueba (semilla fija 20261105).
- El conjunto de prueba solo se evalúa una vez, al final, con `validar_qtdb.py --conjunto prueba --final`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

import numpy as np

SEED = 20261105
TEST_FRAC = 0.4


def source(rec: str) -> str:
    n = rec[3:]
    if rec.startswith("sele"):
        return "European ST-T"
    if n.isdigit():
        v = int(n)
        if 100 <= v <= 234:
            return "MIT-BIH Arritmias"
        if 300 <= v <= 399:
            return "MIT-BIH Cambio ST"
        if 800 <= v <= 899:
            return "MIT-BIH Supraventricular"
        if 30 <= v <= 52:
            return "Muerte súbita (BIH)"
        if v in (14046, 14157, 14172, 15814):
            return "MIT-BIH Largo plazo"
        if 16000 <= v <= 19999:
            return "MIT-BIH Ritmo sinusal normal"
    return "otra"


def group_key(folder: str, rec: str) -> str:
    if rec.startswith("sele"):
        with open(os.path.join(folder, rec + ".hea"), encoding="latin-1") as fh:
            txt = fh.read()
        m = re.search(r"Age:\s*(\S+)\s+Sex:\s*(\S+)", txt)
        if m and m.group(1) != "-":
            return f"EDB:{m.group(1)}{m.group(2)}"
    if rec in ("sel201", "sel202"):
        return "MITDB:201-202"
    return rec


def main(argv):
    folder, out = argv[0], argv[1]
    with open(os.path.join(folder, "RECORDS")) as fh:
        recs = [r.strip() for r in fh if r.strip() and os.path.exists(os.path.join(folder, r.strip() + ".q1c"))]
    rng = np.random.default_rng(SEED)
    groups: dict[str, list[str]] = {}
    for r in recs:
        groups.setdefault(group_key(folder, r), []).append(r)
    by_src: dict[str, list[str]] = {}
    for g, rs in groups.items():
        by_src.setdefault(source(rs[0]), []).append(g)
    dev, test = [], []
    for src in sorted(by_src):
        gs = sorted(by_src[src])
        rng.shuffle(gs)
        n_test = int(round(TEST_FRAC * len(gs)))
        for i, g in enumerate(gs):
            (test if i < n_test else dev).extend(groups[g])
    dev, test = sorted(dev), sorted(test)
    digest = hashlib.sha256(("\n".join(test)).encode()).hexdigest()
    doc = {"semilla": SEED, "fraccion_prueba": TEST_FRAC, "criterio": __doc__.split("Reglas")[1].strip(),
           "desarrollo": dev, "prueba": test, "sha256_lista_prueba": digest,
           "origen": {r: source(r) for r in recs},
           "grupos_multiples": {g: rs for g, rs in groups.items() if len(rs) > 1}}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print(f"{len(recs)} registros, {len(groups)} grupos: desarrollo {len(dev)}, prueba {len(test)}; sha256 {digest[:16]}")
    for src in sorted(by_src):
        nd = sum(1 for r in dev if source(r) == src)
        nt = sum(1 for r in test if source(r) == src)
        print(f"  {src}: {nd} / {nt}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
