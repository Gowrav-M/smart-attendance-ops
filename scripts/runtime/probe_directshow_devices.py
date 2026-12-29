"""
DirectShow Device Enumerator & Strict Laptop Camera Binder.
Discovers all physical and virtual video capture devices, queries their DirectShow
FriendlyNames and Device Paths, and strictly selects the physical Integrated Camera.
"""

import ctypes
from ctypes import wintypes


def get_directshow_device_names() -> list[str]:
    """Enumerates DirectShow video input device friendly names in index order."""
    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32
    ole32.CoInitialize(None)

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

        def __init__(self, l, w1, w2, b):
            super().__init__(l, w1, w2, (ctypes.c_ubyte * 8)(*b))

    CLSID_SystemDeviceEnum = GUID(
        0x62BE5D10, 0x60EB, 0x11D0, [0xBD, 0x3B, 0x00, 0xA0, 0xC9, 0x11, 0xCE, 0x86]
    )
    CLSID_VideoInputDeviceCategory = GUID(
        0x860BB310, 0x5D01, 0x11D0, [0xBD, 0x3B, 0x00, 0xA0, 0xC9, 0x11, 0xCE, 0x86]
    )
    IID_ICreateDevEnum = GUID(
        0x29840822, 0x5B84, 0x11D0, [0xBD, 0x3B, 0x00, 0xA0, 0xC9, 0x11, 0xCE, 0x86]
    )
    IID_IPropertyBag = GUID(
        0x55272A00, 0x42CB, 0x11CE, [0x81, 0x35, 0x00, 0xAA, 0x00, 0x4B, 0xB8, 0x51]
    )

    class VARIANT(ctypes.Structure):
        _fields_ = [
            ("vt", wintypes.WORD),
            ("wReserved1", wintypes.WORD),
            ("wReserved2", wintypes.WORD),
            ("wReserved3", wintypes.WORD),
            ("bstrVal", wintypes.LPWSTR),
            ("dummy", ctypes.c_ubyte * 8),
        ]

    class ICreateDevEnumVtbl(ctypes.Structure):
        _fields_ = [
            ("QueryInterface", ctypes.c_void_p),
            ("AddRef", ctypes.c_void_p),
            ("Release", ctypes.c_void_p),
            (
                "CreateClassEnumerator",
                ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                    wintypes.DWORD,
                ),
            ),
        ]

    class IEnumMonikerVtbl(ctypes.Structure):
        _fields_ = [
            ("QueryInterface", ctypes.c_void_p),
            ("AddRef", ctypes.c_void_p),
            ("Release", ctypes.c_void_p),
            (
                "Next",
                ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    wintypes.ULONG,
                    ctypes.POINTER(ctypes.c_void_p),
                    ctypes.POINTER(wintypes.ULONG),
                ),
            ),
            ("Skip", ctypes.c_void_p),
            ("Reset", ctypes.c_void_p),
            ("Clone", ctypes.c_void_p),
        ]

    class IMonikerVtbl(ctypes.Structure):
        _fields_ = [
            ("QueryInterface", ctypes.c_void_p),
            ("AddRef", ctypes.c_void_p),
            ("Release", ctypes.c_void_p),
            ("GetClassID", ctypes.c_void_p),
            ("IsDirty", ctypes.c_void_p),
            ("Load", ctypes.c_void_p),
            ("Save", ctypes.c_void_p),
            ("GetSizeMax", ctypes.c_void_p),
            ("BindToObject", ctypes.c_void_p),
            (
                "BindToStorage",
                ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                ),
            ),
        ]

    class IPropertyBagVtbl(ctypes.Structure):
        _fields_ = [
            ("QueryInterface", ctypes.c_void_p),
            ("AddRef", ctypes.c_void_p),
            ("Release", ctypes.c_void_p),
            (
                "Read",
                ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    wintypes.LPCWSTR,
                    ctypes.POINTER(VARIANT),
                    ctypes.c_void_p,
                ),
            ),
            ("Write", ctypes.c_void_p),
        ]

    pDevEnum = ctypes.POINTER(ctypes.POINTER(ICreateDevEnumVtbl))()
    hr = ole32.CoCreateInstance(
        ctypes.byref(CLSID_SystemDeviceEnum),
        None,
        1,
        ctypes.byref(IID_ICreateDevEnum),
        ctypes.byref(pDevEnum),
    )
    if hr != 0:
        ole32.CoUninitialize()
        return []

    pEnum = ctypes.c_void_p()
    hr = pDevEnum.contents.contents.CreateClassEnumerator(
        pDevEnum, ctypes.byref(CLSID_VideoInputDeviceCategory), ctypes.byref(pEnum), 0
    )

    device_names: list[str] = []
    if hr == 0 and pEnum:
        pEnum_typed = ctypes.cast(pEnum, ctypes.POINTER(ctypes.POINTER(IEnumMonikerVtbl)))
        fetched = wintypes.ULONG()
        pMoniker = ctypes.c_void_p()
        while (
            pEnum_typed.contents.contents.Next(
                pEnum_typed, 1, ctypes.byref(pMoniker), ctypes.byref(fetched)
            )
            == 0
        ):
            if not pMoniker:
                break
            pMoniker_typed = ctypes.cast(pMoniker, ctypes.POINTER(ctypes.POINTER(IMonikerVtbl)))
            pPropBag = ctypes.c_void_p()
            hr_bag = pMoniker_typed.contents.contents.BindToStorage(
                pMoniker_typed, None, None, ctypes.byref(IID_IPropertyBag), ctypes.byref(pPropBag)
            )
            if hr_bag == 0 and pPropBag:
                pPropBag_typed = ctypes.cast(
                    pPropBag, ctypes.POINTER(ctypes.POINTER(IPropertyBagVtbl))
                )
                var = VARIANT()
                var.vt = 8  # VT_BSTR
                hr_read = pPropBag_typed.contents.contents.Read(
                    pPropBag_typed, "FriendlyName", ctypes.byref(var), None
                )
                if hr_read == 0:
                    name = str(var.bstrVal)
                    device_names.append(name)
                    oleaut32.VariantClear(ctypes.byref(var))
                pRelease = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(
                    pPropBag_typed.contents.contents.Release
                )
                pRelease(pPropBag)
            pReleaseM = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(
                pMoniker_typed.contents.contents.Release
            )
            pReleaseM(pMoniker)

    ole32.CoUninitialize()
    return device_names


def find_physical_laptop_camera_index() -> int:
    """
    Identifies the exact DirectShow index of the physical Lenovo LOQ Integrated Camera.
    Raises RuntimeError if the camera is missing or if only virtual cameras (e.g. Motorola) are detected.
    """
    devices = get_directshow_device_names()
    print(f"[*] Enumerated {len(devices)} DirectShow video capture devices:")
    for idx, name in enumerate(devices):
        print(f"    [{idx}] {name}")

    target_keywords = ["integrated camera", "laptop camera", "builtin", "front camera", "webcam"]
    prohibited_keywords = ["smart connect", "motorola", "virtual", "obs", "droidcam", "iriun"]

    matched_index: int | None = None
    for idx, name in enumerate(devices):
        name_lower = name.lower()
        if any(bad in name_lower for bad in prohibited_keywords):
            print(f"    [-] Skipping prohibited/virtual device: [{idx}] {name}")
            continue
        if any(tgt in name_lower for tgt in target_keywords):
            print(f"    [+] Selected physical laptop camera: [{idx}] {name}")
            matched_index = idx
            break

    if matched_index is None:
        raise RuntimeError(
            "Fatal: Physical Lenovo LOQ Integrated Camera could not be identified! "
            f"Available devices: {devices}. Refusing to fall back to virtual or unauthorized cameras."
        )

    return matched_index


if __name__ == "__main__":
    idx = find_physical_laptop_camera_index()
    print(f"\n[SUCCESS] Locked onto physical laptop webcam at DirectShow index: {idx}")
