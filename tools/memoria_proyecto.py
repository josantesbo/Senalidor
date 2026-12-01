"""Mide tiempo y memoria al abrir un .efproj en modo memoria o mapeado (caché).

Uso: python tools/memoria_proyecto.py proyecto.efproj [ram|mmap]
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from efanalyzer.io import project_io as P  # noqa: E402

try:
    from memoria_importacion import memoria_mb, memoria_privada_mb  # noqa: E402
except ImportError:  # pragma: no cover
    sys.path.insert(0, os.path.dirname(__file__))
    from memoria_importacion import memoria_mb, memoria_privada_mb  # noqa: E402

if __name__ == "__main__":
    path, mode = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "ram")
    m0 = memoria_mb()
    p0 = memoria_privada_mb()
    t0 = time.time()
    thr = 0 if mode == "mmap" else 10 ** 15
    pr = P.load_project(path, mmap_threshold=thr, cache_dir=os.path.join(tempfile.gettempdir(), "efanalyzer_cache_prueba"))
    t1 = time.time() - t0
    m1 = memoria_mb()
    p1 = memoria_privada_mb()
    ch = pr.recordings[0].channels[0].data
    t0 = time.time()
    seg = float(ch[1_000_000:1_010_000].mean())  # acceso parcial
    t2 = time.time() - t0
    m2 = memoria_mb()
    print(f"{mode}: abrir {t1:.2f} s · memoria tras abrir {m1[0]:.0f} MB (pico {m1[1]:.0f} MB) · "
          f"memoria privada {p0:.0f} -> {p1:.0f} MB · lectura parcial {t2 * 1000:.1f} ms · memoria final {m2[0]:.0f} MB · tipo {type(ch).__name__} ({seg:.3f})")
