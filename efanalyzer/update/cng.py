"""U01 (puerta GF): firmas ECDSA P-256 / SHA-256 con la criptografía de Windows (CNG, bcrypt.dll).

No implementa ninguna primitiva criptográfica: solo llama a BCrypt mediante ctypes. Formato de las claves:
- pública: 64 bytes X‖Y (big-endian), en base64 en la configuración;
- privada (solo herramientas de publicación y pruebas): blob BCRYPT_ECCPRIVATE_BLOB de CNG.
La firma es r‖s (64 bytes). Se verifica contra el vector de RFC 6979, apéndice A.2.5.
"""
from __future__ import annotations

import ctypes
import hashlib
import sys

_ALG = "ECDSA_P256"
_MAGIC_PUBLIC = 0x31534345   # BCRYPT_ECDSA_PUBLIC_P256_MAGIC «ECS1»
_MAGIC_PRIVATE = 0x32534345  # BCRYPT_ECDSA_PRIVATE_P256_MAGIC «ECS2»
_STATUS_SUCCESS = 0
_STATUS_INVALID_SIGNATURE = 0xC000A000


class CNGError(RuntimeError):
    pass


def available() -> bool:
    return sys.platform == "win32"


def _bcrypt():
    if not available():
        raise CNGError("La verificación de firmas usa la criptografía de Windows (CNG): solo disponible en Windows.")
    lib = ctypes.WinDLL("bcrypt.dll")
    H = ctypes.c_void_p
    lib.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(H), ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong]
    lib.BCryptCloseAlgorithmProvider.argtypes = [H, ctypes.c_ulong]
    lib.BCryptImportKeyPair.argtypes = [H, H, ctypes.c_wchar_p, ctypes.POINTER(H), ctypes.c_char_p, ctypes.c_ulong,
                                        ctypes.c_ulong]
    lib.BCryptExportKey.argtypes = [H, H, ctypes.c_wchar_p, ctypes.c_char_p, ctypes.c_ulong,
                                    ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
    lib.BCryptGenerateKeyPair.argtypes = [H, ctypes.POINTER(H), ctypes.c_ulong, ctypes.c_ulong]
    lib.BCryptFinalizeKeyPair.argtypes = [H, ctypes.c_ulong]
    lib.BCryptSignHash.argtypes = [H, H, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_ulong,
                                   ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
    lib.BCryptVerifySignature.argtypes = [H, H, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_ulong,
                                          ctypes.c_ulong]
    lib.BCryptDestroyKey.argtypes = [H]
    for f in ("BCryptOpenAlgorithmProvider", "BCryptCloseAlgorithmProvider", "BCryptImportKeyPair", "BCryptExportKey",
              "BCryptGenerateKeyPair", "BCryptFinalizeKeyPair", "BCryptSignHash", "BCryptVerifySignature",
              "BCryptDestroyKey"):
        getattr(lib, f).restype = ctypes.c_ulong
    return lib


class _Alg:
    def __enter__(self):
        self.lib = _bcrypt()
        self.h = ctypes.c_void_p()
        st = self.lib.BCryptOpenAlgorithmProvider(ctypes.byref(self.h), _ALG, None, 0)
        if st != _STATUS_SUCCESS:
            raise CNGError(f"BCryptOpenAlgorithmProvider: 0x{st:08X}")
        return self

    def __exit__(self, *a):
        self.lib.BCryptCloseAlgorithmProvider(self.h, 0)

    def import_key(self, blob_type: str, blob: bytes):
        k = ctypes.c_void_p()
        st = self.lib.BCryptImportKeyPair(self.h, None, blob_type, ctypes.byref(k), blob, len(blob), 0)
        if st != _STATUS_SUCCESS:
            raise CNGError(f"clave no válida (BCryptImportKeyPair 0x{st:08X})")
        return k

    def export(self, key, blob_type: str) -> bytes:
        n = ctypes.c_ulong()
        self.lib.BCryptExportKey(key, None, blob_type, None, 0, ctypes.byref(n), 0)
        buf = ctypes.create_string_buffer(n.value)
        st = self.lib.BCryptExportKey(key, None, blob_type, buf, n.value, ctypes.byref(n), 0)
        if st != _STATUS_SUCCESS:
            raise CNGError(f"BCryptExportKey 0x{st:08X}")
        return buf.raw[:n.value]


def _public_blob(pub: bytes) -> bytes:
    if len(pub) != 64:
        raise CNGError("la clave pública P-256 debe tener 64 bytes (X‖Y)")
    return _MAGIC_PUBLIC.to_bytes(4, "little") + (32).to_bytes(4, "little") + pub


def generate_keypair() -> tuple[bytes, bytes]:
    """(blob privado CNG, clave pública X‖Y de 64 bytes). Solo para herramientas de publicación y pruebas."""
    with _Alg() as a:
        k = ctypes.c_void_p()
        st = a.lib.BCryptGenerateKeyPair(a.h, ctypes.byref(k), 256, 0)
        if st != _STATUS_SUCCESS or a.lib.BCryptFinalizeKeyPair(k, 0) != _STATUS_SUCCESS:
            raise CNGError(f"BCryptGenerateKeyPair 0x{st:08X}")
        try:
            priv = a.export(k, "ECCPRIVATEBLOB")
            pub = a.export(k, "ECCPUBLICBLOB")[8:]
        finally:
            a.lib.BCryptDestroyKey(k)
    return priv, pub


def private_from_scalar(x: bytes, pub: bytes) -> bytes:
    """Blob privado CNG desde el escalar d y la pública X‖Y (para el vector de prueba)."""
    return _MAGIC_PRIVATE.to_bytes(4, "little") + (32).to_bytes(4, "little") + pub + x


def sign(private_blob: bytes, data: bytes) -> bytes:
    digest = hashlib.sha256(data).digest()
    with _Alg() as a:
        k = a.import_key("ECCPRIVATEBLOB", private_blob)
        try:
            sig = ctypes.create_string_buffer(64)
            n = ctypes.c_ulong()
            st = a.lib.BCryptSignHash(k, None, digest, 32, sig, 64, ctypes.byref(n), 0)
            if st != _STATUS_SUCCESS:
                raise CNGError(f"BCryptSignHash 0x{st:08X}")
            return sig.raw[:n.value]
        finally:
            a.lib.BCryptDestroyKey(k)


def verify(public_key: bytes, data: bytes, signature: bytes) -> bool:
    """True solo si la firma r‖s es válida para `data` con la clave X‖Y. Cualquier otro caso: False."""
    if len(signature) != 64:
        return False
    digest = hashlib.sha256(data).digest()
    with _Alg() as a:
        try:
            k = a.import_key("ECCPUBLICBLOB", _public_blob(public_key))
        except CNGError:
            return False
        try:
            st = a.lib.BCryptVerifySignature(k, None, digest, 32, signature, 64, 0)
        finally:
            a.lib.BCryptDestroyKey(k)
    return st == _STATUS_SUCCESS
