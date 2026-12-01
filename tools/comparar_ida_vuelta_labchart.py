"""Compara un TXT exportado por Señalidor con el mismo registro abierto en LabChart y exportado otra vez.

Procedimiento manual en LabChart 7 (no automatizado: requiere la aplicación):
1. En Señalidor: Archivo › Exportar canales visibles como texto tipo LabChart… → exportado.txt
2. En LabChart 7: File › Open… (tipo «Text files»), abrir exportado.txt; comprobar canales, unidades y tiempo.
3. En LabChart 7: File › Save As… › Text (*.txt), con tiempo «Start of block» y unidades → reexportado.txt
4. python tools/comparar_ida_vuelta_labchart.py exportado.txt reexportado.txt [informe.md]

Uso también para comparar dos exportaciones cualesquiera del mismo registro.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from efanalyzer.io import importers as I  # noqa: E402
from efanalyzer.io.roundtrip import compare_recordings, report_markdown  # noqa: E402


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    a, b = sys.argv[1], sys.argv[2]
    ra, rb = I.import_file(a), I.import_file(b)
    if len(ra) != len(rb):
        print(f"Número de bloques distinto: {len(ra)} frente a {len(rb)}; se comparan los comunes.")
    out = []
    ok = True
    for i, (x, y) in enumerate(zip(ra, rb)):
        rep = compare_recordings(x, y)
        ok &= rep["coinciden"]
        out.append((f"## Bloque {i + 1}\n\n" if len(ra) > 1 else "") + report_markdown(rep, a, b))
    txt = "\n".join(out)
    print(txt)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            f.write(txt)
    sys.exit(0 if ok and len(ra) == len(rb) else 1)


if __name__ == "__main__":
    main()
