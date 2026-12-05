"""
capture/wincap.py — read a window's own pixels, even when it is covered.

The one window-capture module every Python tool uses. It used to live inside the
old unread pinger (src/services/pinger/pinger.pyw), so every reader loaded a
whole retired service (and OpenCV) just to take a screenshot; the pinger was
removed 2026-11-28 and this is the part worth keeping.

    print_window(hwnd)   -> RGB numpy array, or None (minimised / nothing)
    find_window(title)   -> (hwnd, title) of the first visible window containing it
    set_dpi_aware()      per-monitor v2; call before reading any coordinate

PrintWindow with PW_RENDERFULLCONTENT is required for Chromium/Electron
surfaces (Infloww); flag 0 returns a blank picture.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes

import numpy as np

u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32

PW_RENDERFULLCONTENT = 0x00000002


def set_dpi_aware() -> None:
    """Must run before any coordinate read, or Windows lies about pixels."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor v2
    except Exception:
        try:
            u32.SetProcessDPIAware()
        except Exception:
            pass


def find_window(title: str):
    """First visible top-level window whose title contains `title`."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not u32.IsWindowVisible(hwnd):
            return True
        n = u32.GetWindowTextLengthW(hwnd)
        if not n:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        if title.lower() in buf.value.lower():
            found.append((hwnd, buf.value))
            return False
        return True

    u32.EnumWindows(cb, 0)
    return found[0] if found else (None, None)


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def print_window(hwnd) -> "np.ndarray | None":
    """Capture a window's own pixels, even when it is behind another window.
    Returns RGB, or None if the window is minimised / gave us nothing."""
    r = wintypes.RECT()
    if not u32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    hdc = u32.GetWindowDC(hwnd)
    if not hdc:
        return None
    mem = bmp = None
    try:
        mem = g32.CreateCompatibleDC(hdc)
        bmp = g32.CreateCompatibleBitmap(hdc, w, h)
        g32.SelectObject(mem, bmp)
        if not u32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT):
            return None
        bi = _BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight = w, -h      # negative = top-down
        bi.biPlanes, bi.biBitCount = 1, 32
        bi.biCompression = 0                 # BI_RGB
        buf = ctypes.create_string_buffer(w * h * 4)
        if not g32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0):
            return None
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)
        return arr[:, :, 2::-1]              # BGRA -> RGB
    finally:
        if bmp:
            g32.DeleteObject(bmp)
        if mem:
            g32.DeleteDC(mem)
        u32.ReleaseDC(hwnd, hdc)


def grab_screen(x: int, y: int, w: int, h: int) -> "np.ndarray | None":
    """What is ON SCREEN in that rectangle (screen px), RGB. Unlike print_window
    this does not ask the window to redraw itself, so it costs ~1 ms and no GPU:
    the cheap way to watch a small area of a window that is in front."""
    if w <= 0 or h <= 0:
        return None
    sdc = u32.GetDC(0)
    if not sdc:
        return None
    mem = bmp = None
    try:
        mem = g32.CreateCompatibleDC(sdc)
        bmp = g32.CreateCompatibleBitmap(sdc, w, h)
        g32.SelectObject(mem, bmp)
        if not g32.BitBlt(mem, 0, 0, w, h, sdc, x, y, 0x00CC0020):     # SRCCOPY
            return None
        bi = _BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight = w, -h
        bi.biPlanes, bi.biBitCount = 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        if not g32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0):
            return None
        return np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)[:, :, 2::-1]
    finally:
        if bmp:
            g32.DeleteObject(bmp)
        if mem:
            g32.DeleteDC(mem)
        u32.ReleaseDC(0, sdc)
