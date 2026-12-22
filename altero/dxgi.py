"""List hardware GPUs in DXGI order via ctypes (Windows only).

VCClient's DirectML backend selects its GPU by index "among the hardware
adapters in DXGI order", and has no endpoint to list them, so Altero
enumerates them the same way to show names next to the indices.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

DXGI_ADAPTER_FLAG_SOFTWARE = 2
DXGI_ERROR_NOT_FOUND = 0x887A0002


@dataclass
class Adapter:
    index: int            # index among hardware adapters (what VCClient's gpu_device means)
    name: str
    vendor_id: int
    dedicated_mb: int

    @property
    def vendor(self) -> str:
        return {0x10DE: "NVIDIA", 0x1002: "AMD", 0x1022: "AMD", 0x8086: "Intel"}.get(self.vendor_id, "Other")


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _DXGI_ADAPTER_DESC1(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", ctypes.c_uint),
        ("DeviceId", ctypes.c_uint),
        ("SubSysId", ctypes.c_uint),
        ("Revision", ctypes.c_uint),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _LUID),
        ("Flags", ctypes.c_uint),
    ]


# {770aae78-f26f-4dba-a829-253c83d1b387}
_IID_IDXGIFactory1 = _GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))

# vtable slots
_RELEASE = 2
_FACTORY1_ENUM_ADAPTERS1 = 12
_ADAPTER1_GET_DESC1 = 10


def _method(obj: ctypes.c_void_p, slot: int, restype, *argtypes):
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return prototype(vtable[slot])


def hardware_adapters() -> list[Adapter]:
    if sys.platform != "win32":
        return []
    try:
        dxgi = ctypes.WinDLL("dxgi.dll")
    except OSError:
        return []
    factory = ctypes.c_void_p()
    create = dxgi.CreateDXGIFactory1
    create.restype = ctypes.c_long
    create.argtypes = [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    if create(ctypes.byref(_IID_IDXGIFactory1), ctypes.byref(factory)) != 0 or not factory:
        return []

    adapters: list[Adapter] = []
    try:
        enum = _method(factory, _FACTORY1_ENUM_ADAPTERS1, ctypes.c_long, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))
        i = 0
        while True:
            adapter = ctypes.c_void_p()
            hr = enum(factory, i, ctypes.byref(adapter))
            if ctypes.c_ulong(hr).value == DXGI_ERROR_NOT_FOUND or hr != 0:
                break
            try:
                desc = _DXGI_ADAPTER_DESC1()
                get_desc = _method(adapter, _ADAPTER1_GET_DESC1, ctypes.c_long, ctypes.POINTER(_DXGI_ADAPTER_DESC1))
                if get_desc(adapter, ctypes.byref(desc)) == 0 and not (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE):
                    adapters.append(
                        Adapter(
                            index=len(adapters),
                            name=desc.Description,
                            vendor_id=desc.VendorId,
                            dedicated_mb=int(desc.DedicatedVideoMemory // (1024 * 1024)),
                        )
                    )
            finally:
                _method(adapter, _RELEASE, ctypes.c_ulong)(adapter)
            i += 1
    finally:
        _method(factory, _RELEASE, ctypes.c_ulong)(factory)
    return adapters


def preferred_voice_adapter(adapters: list[Adapter], wanted_name: str = "") -> Adapter | None:
    """Pick the GPU for voice: the user's choice, else a non-NVIDIA GPU so the
    face engine keeps the NVIDIA card to itself, else the first adapter."""
    if wanted_name:
        for a in adapters:
            if a.name == wanted_name:
                return a
    for a in adapters:
        if a.vendor != "NVIDIA":
            return a
    return adapters[0] if adapters else None


if __name__ == "__main__":
    for a in hardware_adapters():
        print(a.index, a.vendor, a.name, f"{a.dedicated_mb} MB")
