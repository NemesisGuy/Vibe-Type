# core/encryption.py
"""Fernet encryption for config secrets.

The Fernet key is stored DPAPI-wrapped (Windows CryptProtectData, bound to
the current user) in vibetype.key.dpapi instead of plaintext beside the
ciphertext. Legacy plaintext vibetype.key files are migrated on first load
(read, wrapped, then deleted). On non-Windows or if DPAPI fails, falls back
to the previous plaintext key file with a warning.
"""
from cryptography.fernet import Fernet
import ctypes
import os
from .utils import get_config_path

_KEY_DIR = os.path.dirname(get_config_path())
KEY_PATH = os.path.join(_KEY_DIR, "vibetype.key")
DPAPI_KEY_PATH = os.path.join(_KEY_DIR, "vibetype.key.dpapi")


def _dpapi_protect(data: bytes) -> bytes:
    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _Blob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_ubyte)))
    out_blob = _Blob()
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_Blob), ctypes.c_wchar_p, ctypes.POINTER(_Blob),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_int
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "VibeType key", None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError(f"CryptProtectData failed (err={ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _Blob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_ubyte)))
    out_blob = _Blob()
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError(f"CryptUnprotectData failed (err={ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _load_or_create_key() -> bytes:
    # Preferred: DPAPI-wrapped key (Windows only, user-bound).
    if os.name == "nt" and os.path.exists(DPAPI_KEY_PATH):
        try:
            with open(DPAPI_KEY_PATH, "rb") as f:
                return _dpapi_unprotect(f.read())
        except Exception as e:
            print(f"Warning: could not unprotect DPAPI key ({e}); falling back to legacy key handling")
    # Legacy plaintext key: migrate if present.
    if os.path.exists(KEY_PATH):
        with open(KEY_PATH, "rb") as key_file:
            key = key_file.read().strip()
        if os.name == "nt":
            try:
                with open(DPAPI_KEY_PATH, "wb") as f:
                    f.write(_dpapi_protect(key))
                os.remove(KEY_PATH)
                print("Migrated encryption key from plaintext vibetype.key to DPAPI-wrapped vibetype.key.dpapi")
            except Exception as e:
                print(f"Warning: DPAPI migration failed ({e}); keeping plaintext key file")
        return key
    # New key: store DPAPI-wrapped when possible, else legacy plaintext.
    key = Fernet.generate_key()
    if os.name == "nt":
        try:
            with open(DPAPI_KEY_PATH, "wb") as f:
                f.write(_dpapi_protect(key))
            return key
        except Exception as e:
            print(f"Warning: DPAPI protect failed ({e}); falling back to plaintext key file")
    with open(KEY_PATH, "wb") as key_file:
        key_file.write(key)
    return key


def _generate_key():
    """Back-compat helper: returns a fresh key (also persists it wrapped)."""
    return _load_or_create_key()


def _load_key():
    return _load_or_create_key()


# Load the key on module import
_key = _load_key()
_fernet = Fernet(_key)

def encrypt(data: str) -> str:
    """Encrypts a string and returns it as a string."""
    if not data:
        return data
    try:
        encrypted_data = _fernet.encrypt(data.encode('utf-8'))
        return encrypted_data.decode('utf-8')
    except Exception as e:
        print(f"Warning: Encryption failed ({e}); storing value in plaintext")
        return data # Return original data if encryption fails

def decrypt(encrypted_data: str) -> str:
    """Decrypts a string and returns it."""
    if not encrypted_data:
        return encrypted_data
    try:
        decrypted_data = _fernet.decrypt(encrypted_data.encode('utf-8'))
        return decrypted_data.decode('utf-8')
    except Exception as e:
        # This can happen if the data is not valid encrypted data (e.g., old config)
        # or if the key is wrong. We return the data as is.
        return encrypted_data # Return original data if decryption fails
