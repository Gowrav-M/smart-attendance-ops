"""
DirectShow Device Enumerator & Hardware Camera Selector.
Strictly identifies the physical Lenovo LOQ Integrated Camera on Windows
and prohibits virtual or third-party capture devices (e.g. Motorola Smart Connect).
"""

import sys

from app.core.logging import logger

TARGET_KEYWORDS = ["integrated camera", "laptop camera", "builtin", "front camera", "webcam"]
PROHIBITED_KEYWORDS = [
    "smart connect",
    "motorola",
    "virtual",
    "obs",
    "droidcam",
    "iriun",
    "screen-capture",
]


def get_directshow_device_names() -> list[str]:
    """
    Queries DirectShow video input device friendly names via Windows COM.
    Returns names in the exact order OpenCV assigns device indices (0, 1, 2...).
    """
    if sys.platform != "win32":
        return ["Simulated Integrated Camera"]

    import ctypes
    from ctypes import wintypes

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

        def __init__(self, l: int, w1: int, w2: int, b: list[int]):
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
                if hr_read == 0 and var.bstrVal:
                    device_names.append(str(var.bstrVal))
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


def find_physical_laptop_camera_index() -> tuple[int, str]:
    """
    Identifies the exact DirectShow index and FriendlyName of the physical Lenovo LOQ webcam.
    Guarantees strict rejection of virtual, phone-streamed, or prohibited cameras.

    Returns:
        tuple[int, str]: (device_index, friendly_name)
    Raises:
        RuntimeError: If physical camera is missing or only prohibited devices exist.
    """
    devices = get_directshow_device_names()
    logger.info("DirectShow discovery found %d devices: %s", len(devices), devices)

    if not devices:
        if sys.platform != "win32":
            return 0, "Simulated Integrated Camera"
        raise RuntimeError("No DirectShow video capture devices detected on the system.")

    for idx, name in enumerate(devices):
        name_lower = name.lower()
        if any(bad in name_lower for bad in PROHIBITED_KEYWORDS):
            logger.info("Excluding prohibited capture device: [%d] %s", idx, name)
            continue
        if any(target in name_lower for target in TARGET_KEYWORDS):
            logger.info("Locked onto physical integrated camera: [%d] %s", idx, name)
            return idx, name

    raise RuntimeError(
        f"Strict Hardware Check Failed: Physical Lenovo LOQ Integrated Camera not found! "
        f"Available DirectShow devices: {devices}. Fallback to virtual or phone devices is prohibited."
    )
