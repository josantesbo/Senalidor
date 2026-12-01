"""Concordancia manual–automática de ECG (P0-02). Local, sin red, solo numpy.

Ejemplos:
  python tools/concordancia.py --plantilla mediciones_manuales.csv
  python tools/concordancia.py --demo carpeta_demo                       # datos SINTÉTICOS de prueba
  python tools/concordancia.py --manual manual.csv --auto auto.csv --salida informe
  python tools/concordancia.py --manual manual.csv --proyecto ECG-V01.efproj --registro ECG-V01 --salida informe

Formato del CSV y reglas: docstring de efanalyzer/validation/concordance.py y docs/CONCORDANCIA_MANUAL_AUTOMATICA.md.
No use registros reales sin autorización ni para ajustar algoritmos.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from efanalyzer.validation import concordance as C  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plantilla", help="escribe una plantilla CSV vacía (con dos filas de ejemplo ficticias)")
    ap.add_argument("--demo", help="genera datos sintéticos en esta carpeta y los compara")
    ap.add_argument("--demo-integridad", help="demostración sintética de P0-05 (derivaciones, condiciones, sujetos, "
                                              "TQ e incidencias) en esta carpeta")
    ap.add_argument("--manual", action="append", help="CSV o .xlsx de mediciones manuales (se puede repetir)")
    ap.add_argument("--auto", action="append", help="CSV del método comparado en el formato común (se puede repetir)")
    ap.add_argument("--proyecto", action="append", help="proyecto .efproj de Señalidor (se lee solo manifest.json; "
                                                        "se puede repetir)")
    ap.add_argument("--registro", help="seudónimo del registro, solo con un único --proyecto")
    ap.add_argument("--derivacion", action="append", default=[],
                    help="correspondencia explícita «canal del proyecto=derivación», p. ej. «Canal 1=II» (se puede "
                         "repetir); sin ella se usa el nombre del canal y nunca se deduce")
    ap.add_argument("--metodo", default="", help="etiqueta del método comparado (p. ej. A, B0, B1)")
    ap.add_argument("--salida", help="carpeta del informe")
    ap.add_argument("--umbral-ms", type=float, default=None,
                    help="un mismo umbral de discordancia (ms) para todas las variables; por defecto, los del "
                         "protocolo piloto (QRS 10, QT 20, TQ 20, Tp–Te 15, PR 15, RR 10 ms)")
    ap.add_argument("--tol-ms", type=float, default=None, help="tolerancia de emparejamiento por t_R (ms)")
    ap.add_argument("--min-sujetos", type=int, default=5, help="mínimo de sujetos para intervalos de confianza")
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--semilla", type=int, default=1)
    a = ap.parse_args(argv)
    if a.plantilla:
        print("plantilla:", C.write_template(a.plantilla))
        return 0
    if a.demo:
        d = C.synthetic_demo(a.demo)
        a.manual, a.auto, a.salida = [d["manual"]], [d["auto"]], a.salida or os.path.join(a.demo, "informe")
    if a.demo_integridad:
        d = C.synthetic_demo_integridad(a.demo_integridad)
        a.manual, a.auto = [d["manual"]], [d["auto"]]
        a.salida = a.salida or os.path.join(a.demo_integridad, "informe")
    if not a.manual or not (a.auto or a.proyecto) or not a.salida:
        ap.error("faltan --manual, --auto o --proyecto, y --salida")
    if a.registro and len(a.proyecto or []) != 1:
        ap.error("--registro solo se admite con un único --proyecto")
    mapping = {}
    for m in a.derivacion:
        if "=" not in m:
            ap.error(f"--derivacion «{m}»: use «canal del proyecto=derivación»")
        k, v = m.split("=", 1)
        mapping[k.strip()] = v.strip()
    issues = []
    manual = []
    for f in a.manual:
        manual += C.read_table(f, issues)
    manual = C.check_identities(manual, issues, "(entre archivos)")  # mismo sujeto y registro en todos los archivos
    auto = []
    for f in a.auto or []:
        auto += C.read_table(f, issues, require_subject=False)
    for f in a.proyecto or []:
        auto += C.auto_from_project(f, a.registro, None, mapping)
    origen = {"manual": [os.path.basename(f) for f in a.manual],
              "comparado": [os.path.basename(f) for f in (a.auto or []) + (a.proyecto or [])],
              "derivaciones_declaradas": mapping or "ninguna"}
    kw = dict(umbral_ms=C.PROTOCOL_THRESHOLDS if a.umbral_ms is None else a.umbral_ms, tol_ms=a.tol_ms,
              min_sujetos=a.min_sujetos, n_boot=a.bootstrap, seed=a.semilla)
    per = C.compare_by_rater(manual, auto, metodo=a.metodo, **kw)
    inter = C.interobserver(manual, **kw) if len(per) > 1 else None
    for i, (rater, res) in enumerate(per.items()):
        out = a.salida if len(per) == 1 else os.path.join(a.salida, rater.replace("#", "_sesion"))
        path = C.write_report(res, out, issues, inter if i == 0 else None, origen)
        print("informe:", path)
    n_err = sum(i["nivel"] == "error" for i in issues)
    if n_err:
        print(f"{n_err} fila(s) o identidad(es) con errores bloqueadas: ver validacion_entrada.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
