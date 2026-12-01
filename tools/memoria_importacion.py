"""Mide tiempo y memoria máxima (Windows) al importar un archivo de texto.

Uso: python tools/memoria_importacion.py ruta.txt [--disco]

--disco fuerza la importación directa a disco (N02). Se informa el pico de memoria privada
comprometida (PeakPagefileUsage), que no incluye las páginas de archivos mapeados.
"""
import ctypes
import ctypes.wintypes as w
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from efanalyzer.io import importers as I  # noqa: E402


class _PMC(ctypes.Structure):
    # PROCESS_MEMORY_COUNTERS_EX: el último campo (PrivateUsage) es memoria privada comprometida
    _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t)] + [(f"x{i}", ctypes.c_size_t) for i in range(6)] + \
               [("PrivateUsage", ctypes.c_size_t)]


def memoria_privada_mb():
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = w.HANDLE
    ps = ctypes.WinDLL("psapi")
    ps.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
    c = _PMC()
    c.cb = ctypes.sizeof(c)
    ps.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.PrivateUsage / 1e6


def memoria_mb():
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = w.HANDLE
    ps = ctypes.WinDLL("psapi")
    ps.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
    c = _PMC()
    c.cb = ctypes.sizeof(c)
    ps.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.WorkingSetSize / 1e6, c.PeakWorkingSetSize / 1e6


def pico_privada_mb():
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = w.HANDLE
    ps = ctypes.WinDLL("psapi")
    ps.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
    c = _PMC()
    c.cb = ctypes.sizeof(c)
    ps.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.x5 / 1e6  # PeakPagefileUsage


if __name__ == "__main__":
    path = sys.argv[1]
    disco = "--disco" in sys.argv[2:]
    m0 = memoria_mb()
    p0 = memoria_privada_mb()
    t0 = time.time()
    if disco:
        import tempfile
        raw = I.read_table(path, to_disk=True, disk_dir=tempfile.mkdtemp(prefix="ef_mem_"))
    else:
        raw = I.read_table(path, to_disk=False)
    rec = I.build_recordings(raw, I.suggest_spec(raw))[0]
    for c in rec.channels:
        c.sha256  # incluye la huella, como al mostrar el registro
    dt = time.time() - t0
    m1 = memoria_mb()
    print(f"{'disco' if disco else 'memoria'} · archivo {os.path.getsize(path) / 1e6:.0f} MB · "
          f"{rec.n_samples:,} muestras · {dt:.1f} s · privada inicial {p0:.0f} MB · pico privada "
          f"{pico_privada_mb():.0f} MB · final privada {memoria_privada_mb():.0f} MB · pico conjunto de trabajo "
          f"{m1[1]:.0f} MB")
