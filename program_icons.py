"""Les innebygde Windows-ikoner uten å starte programmet."""
import ctypes
import os
from ctypes import wintypes as w
from PIL import Image, ImageColor
import theme as t


class BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG),
        ("biPlanes", w.WORD), ("biBitCount", w.WORD),
        ("biCompression", w.DWORD), ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD),
    ]


def _api(dll, name, restype, *argtypes):
    f = getattr(dll, name)
    f.restype = restype
    f.argtypes = argtypes
    return f


def executable_icon(path, background=None, size=64):
    """Returner et Pillow-bilde eller None på andre plattformer / uten ikon."""
    if os.name != "nt":
        return None

    # Tegn ikonet på samme farge som kortet. Dette bevarer også eldre
    # ikoner som bruker en maske i stedet for en alfakanal.
    h = ctypes.c_void_p
    shell, user, gdi = ctypes.windll.shell32, ctypes.windll.user32, ctypes.windll.gdi32
    extract = _api(shell, "ExtractIconExW", w.UINT, w.LPCWSTR, ctypes.c_int,
                   ctypes.POINTER(h), ctypes.POINTER(h), w.UINT)
    destroy = _api(user, "DestroyIcon", w.BOOL, h)
    draw = _api(user, "DrawIconEx", w.BOOL, h, ctypes.c_int, ctypes.c_int, h,
                ctypes.c_int, ctypes.c_int, w.UINT, h, w.UINT)
    create_dc = _api(gdi, "CreateCompatibleDC", h, h)
    delete_dc = _api(gdi, "DeleteDC", w.BOOL, h)
    create_dib = _api(gdi, "CreateDIBSection", h, h,
                      ctypes.POINTER(BitmapInfoHeader), w.UINT,
                      ctypes.POINTER(h), h, w.DWORD)
    select = _api(gdi, "SelectObject", h, h, h)
    delete = _api(gdi, "DeleteObject", w.BOOL, h)
    flush = _api(gdi, "GdiFlush", w.BOOL)

    icon = h()
    dc = bitmap = previous = None
    try:
        if extract(str(path), 0, ctypes.byref(icon), None, 1) != 1 or not icon.value:
            return None
        dc = create_dc(None)
        if not dc:
            return None
        info = BitmapInfoHeader()
        info.biSize = ctypes.sizeof(info)
        info.biWidth, info.biHeight = size, -size  # top-down
        info.biPlanes, info.biBitCount = 1, 32
        bits = h()
        bitmap = create_dib(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        if not bitmap or not bits.value:
            return None
        previous = select(dc, bitmap)
        if not previous or previous == h(-1).value:
            previous = None
            return None
        r, g, b = ImageColor.getrgb(background or t.BANNER)
        data = bytes((b, g, r, 255)) * (size * size)
        ctypes.memmove(bits, data, len(data))
        if not draw(dc, 0, 0, icon, size, size, 0, None, 3):  # DI_NORMAL
            return None
        flush()
        raw = ctypes.string_at(bits, size * size * 4)
        return Image.frombytes("RGB", (size, size), raw, "raw", "BGRX")
    finally:
        if previous and dc:
            select(dc, previous)
        if bitmap:
            delete(bitmap)
        if dc:
            delete_dc(dc)
        if icon.value:
            destroy(icon)
