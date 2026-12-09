"""Protect local application credentials with the current Windows user account."""

import base64
import ctypes
import os
from ctypes import wintypes

_PREFIX = "dpapi:v1:"


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def protect_secret(value: str) -> str:
    """Encrypt a credential so only the current Windows user can decrypt it."""
    if os.name != "nt":
        raise OSError("Credential protection requires Windows DPAPI.")
    if value.startswith(_PREFIX):
        return value

    source_bytes = value.encode("utf-8")
    source_buffer = ctypes.create_string_buffer(source_bytes)
    source = _DataBlob(
        len(source_bytes),
        ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    protected = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    if not crypt32.CryptProtectData(
        ctypes.byref(source),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(protected),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        encrypted = ctypes.string_at(protected.pbData, protected.cbData)
        return _PREFIX + base64.b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(protected.pbData)


def reveal_secret(value: str) -> str:
    """Decrypt a DPAPI-protected credential for an explicit network operation."""
    if os.name != "nt":
        raise OSError("Credential protection requires Windows DPAPI.")
    if not value.startswith(_PREFIX):
        return value

    encrypted_bytes = base64.b64decode(value[len(_PREFIX) :], validate=True)
    encrypted_buffer = ctypes.create_string_buffer(encrypted_bytes)
    encrypted = _DataBlob(
        len(encrypted_bytes),
        ctypes.cast(encrypted_buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    revealed = _DataBlob()
    description = wintypes.LPWSTR()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    if not crypt32.CryptUnprotectData(
        ctypes.byref(encrypted),
        ctypes.byref(description),
        None,
        None,
        None,
        0,
        ctypes.byref(revealed),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(revealed.pbData, revealed.cbData).decode("utf-8")
    finally:
        kernel32.LocalFree(revealed.pbData)
        if description:
            kernel32.LocalFree(description)
