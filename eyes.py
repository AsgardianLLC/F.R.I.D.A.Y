"""Takes one picture of the screen, only when you ask about it.

The picture stays in memory. It is sent to Claude with your question and is never
written to this folder.
"""
import ctypes
import struct
import time
import zlib

import numpy as np

LONGEST = 2000       # pixels on the long side: sharp enough to read small text
BIGGEST = 3_500_000  # bytes


def squeeze(length, wanted):
    """Weights that average `length` pixels down to `wanted`, so text stays readable."""
    edges = np.linspace(0, length, wanted + 1)
    start, end = edges[:-1, None], edges[1:, None]
    pixel = np.arange(length)[None]
    cover = np.clip(np.minimum(end, pixel + 1) - np.maximum(start, pixel), 0, 1)
    return (cover / cover.sum(1, keepdims=True)).astype(np.float32)


def shrink(image, longest):
    h, w = image.shape[:2]
    scale = longest / max(h, w)
    if scale >= 1:
        return image
    rows, cols = squeeze(h, max(1, round(h * scale))), squeeze(w, max(1, round(w * scale)))
    planes = [rows @ image[..., c].astype(np.float32) @ cols.T for c in range(3)]
    return np.clip(np.stack(planes, -1) + 0.5, 0, 255).astype(np.uint8)


def png(image):
    h, w = image.shape[:2]
    flat = image.reshape(h, w * 3)
    rows = np.empty((h, w * 3 + 1), np.uint8)
    rows[:, 0] = 2  # each row stored as its difference from the row above
    rows[0, 1:] = flat[0]
    rows[1:, 1:] = flat[1:] - flat[:-1]

    def part(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(rows.tobytes(), 6)) + part(b"IEND", b""))


def pack(image):
    """Make it small enough to send, keeping it as sharp as possible."""
    for longest in (LONGEST, 1600, 1280, 1000):
        data = png(shrink(image, longest))
        if len(data) <= BIGGEST:
            break
    return data


def grab(her_window=None):
    """Picture of the monitor the mouse is on, without her own window in the way."""
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32", use_last_error=True)
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("area", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]

    class BitmapInfo(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG),
                    ("planes", w.WORD), ("bits", w.WORD), ("compression", w.DWORD),
                    ("image_size", w.DWORD), ("xppm", w.LONG), ("yppm", w.LONG),
                    ("used", w.DWORD), ("important", w.DWORD), ("colors", w.DWORD * 3)]

    def define(function, result, *takes):
        function.restype, function.argtypes = result, takes
        return function

    H = ctypes.c_void_p
    cursor = define(user.GetCursorPos, w.BOOL, ctypes.POINTER(w.POINT))
    monitor_at = define(user.MonitorFromPoint, H, w.POINT, w.DWORD)
    monitor_info = define(user.GetMonitorInfoW, w.BOOL, H, ctypes.POINTER(MonitorInfo))
    get_dc = define(user.GetDC, H, H)
    release_dc = define(user.ReleaseDC, ctypes.c_int, H, H)
    ancestor = define(user.GetAncestor, H, H, w.UINT)
    affinity = define(user.SetWindowDisplayAffinity, w.BOOL, H, w.DWORD)
    new_dc = define(gdi.CreateCompatibleDC, H, H)
    new_bitmap = define(gdi.CreateCompatibleBitmap, H, H, ctypes.c_int, ctypes.c_int)
    select = define(gdi.SelectObject, H, H, H)
    copy = define(gdi.BitBlt, w.BOOL, H, *[ctypes.c_int] * 4, H, ctypes.c_int, ctypes.c_int,
                  w.DWORD)
    read = define(gdi.GetDIBits, ctypes.c_int, H, H, w.UINT, w.UINT, H,
                  ctypes.POINTER(BitmapInfo), w.UINT)
    delete_dc = define(gdi.DeleteDC, w.BOOL, H)
    delete = define(gdi.DeleteObject, w.BOOL, H)

    point = w.POINT()
    cursor(ctypes.byref(point))
    info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
    if not monitor_info(monitor_at(point, 2), ctypes.byref(info)):
        raise OSError("Windows didn't say which monitor to look at")
    left, top = info.area.left, info.area.top
    width, height = info.area.right - left, info.area.bottom - top

    top_window = ancestor(her_window, 2) if her_window else None
    hidden = top_window and affinity(top_window, 0x11)  # leave her out of the picture
    screen = memory = bitmap = None
    try:
        if hidden:
            time.sleep(0.12)
        screen = get_dc(None)
        memory = new_dc(screen)
        bitmap = new_bitmap(screen, width, height)
        before = select(memory, bitmap)
        worked = copy(memory, 0, 0, width, height, screen, left, top, 0x00CC0020 | 0x40000000)
        select(memory, before)
        if not worked:
            raise OSError("Windows wouldn't allow a picture of the screen right now")
        layout = BitmapInfo(size=40, width=width, height=-height, planes=1, bits=32)
        pixels = np.empty((height, width, 4), np.uint8)
        if not read(screen, bitmap, 0, height, pixels.ctypes.data, ctypes.byref(layout), 0):
            raise OSError("the picture of the screen couldn't be read")
    finally:
        if bitmap:
            delete(bitmap)
        if memory:
            delete_dc(memory)
        if screen:
            release_dc(None, screen)
        if hidden:
            affinity(top_window, 0)
    return pixels[..., 2::-1].copy()  # Windows stores blue first


def look(her_window=None):
    return pack(grab(her_window))
