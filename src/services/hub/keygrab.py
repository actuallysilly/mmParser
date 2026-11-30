"""
hub/keygrab.py — capture one hotkey, the way HKP_Capture in hotkeys_core.ahk does.

A low-level keyboard + mouse hook (the same Windows mechanism as AHK's InputHook)
on its own thread SWALLOWS input while it waits, so the page never sees the key
and nothing else reacts to it: Alt, F10, F12, the Windows key and mouse buttons
(Mouse 4/5, the wheel) all record like any other chord. MMA's own hotkeys are
paused for the duration (HK_MSG_SUSPEND to every MMA script) so pressing a combo
that is already bound does not also fire it.

    grab(on_prompt) -> "^#m" | "<cancel>" (Escape) | "<clear>" (Backspace)

Key names are AHK's, because they are written into hotkeys.ini for AHK to bind.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from typing import Callable

_u32 = ctypes.windll.user32
_k32 = ctypes.windll.kernel32

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN = 0x201, 0x204, 0x207, 0x20B
WM_MOUSEWHEEL, WM_QUIT = 0x20A, 0x12
HK_MSG_SUSPEND = 0x8021            # src/core/messages.ahk (mmamsg_test.py checks it)

MODS = {0xA2: "^", 0xA3: "^", 0x11: "^", 0xA4: "!", 0xA5: "!", 0x12: "!",
        0xA0: "+", 0xA1: "+", 0x10: "+", 0x5B: "#", 0x5C: "#"}
MOD_ORDER = "^!+#"
NAMES = {0x03: "CtrlBreak", 0x08: "Backspace", 0x09: "Tab", 0x0C: "NumpadClear", 0x0D: "Enter",
         0x13: "Pause", 0x14: "CapsLock", 0x1B: "Escape", 0x20: "Space", 0x21: "PgUp", 0x22: "PgDn",
         0x23: "End", 0x24: "Home", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
         0x2C: "PrintScreen", 0x2D: "Insert", 0x2E: "Delete", 0x5D: "AppsKey", 0x5F: "Sleep",
         0x6A: "NumpadMult", 0x6B: "NumpadAdd", 0x6D: "NumpadSub", 0x6E: "NumpadDot", 0x6F: "NumpadDiv",
         0x90: "NumLock", 0x91: "ScrollLock",
         0xA6: "Browser_Back", 0xA7: "Browser_Forward", 0xA8: "Browser_Refresh", 0xA9: "Browser_Stop",
         0xAA: "Browser_Search", 0xAB: "Browser_Favorites", 0xAC: "Browser_Home", 0xAD: "Volume_Mute",
         0xAE: "Volume_Down", 0xAF: "Volume_Up", 0xB0: "Media_Next", 0xB1: "Media_Prev",
         0xB2: "Media_Stop", 0xB3: "Media_Play_Pause", 0xB4: "Launch_Mail", 0xB5: "Launch_Media",
         0xB6: "Launch_App1", 0xB7: "Launch_App2"}


def key_name(vk: int) -> str:
    """The AHK name for a virtual key (what GetKeyName gives an InputHook EndKey)."""
    if vk in NAMES:
        return NAMES[vk]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk).lower()
    if 0x60 <= vk <= 0x69:
        return f"Numpad{vk - 0x60}"
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    ch = _u32.MapVirtualKeyW(vk, 2) & 0xFFFF             # MAPVK_VK_TO_CHAR
    if ch:
        return chr(ch).lower()
    return f"vk{vk:02X}"


def pretty(mods: str) -> str:
    return "+".join({"^": "Ctrl", "!": "Alt", "+": "Shift", "#": "Win"}[m] for m in mods)


class KBDLL(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MSLL(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
_u32.SetWindowsHookExW.restype = ctypes.c_void_p
_u32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, ctypes.c_void_p, wt.DWORD]
_u32.CallNextHookEx.restype = ctypes.c_ssize_t
_u32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
_u32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
_k32.GetModuleHandleW.restype = ctypes.c_void_p


def grab(on_prompt: Callable[[str], None] | None = None, suspend: Callable[[int], object] | None = None,
         timeout: float = 60.0) -> str:
    """Block until one chord is pressed. Swallows every key and button meanwhile."""
    held: set[str] = set()
    result: list[str] = []
    tid = [0]

    def mods() -> str:
        return "".join(m for m in MOD_ORDER if m in held)

    def say(text: str) -> None:
        # Never from inside the hook: Windows drops a low-level hook that takes
        # too long to answer, and updating the page can.
        if on_prompt:
            threading.Thread(target=on_prompt, args=(text,), daemon=True).start()

    def done(value: str) -> None:
        if not result:
            result.append(value)
            _u32.PostThreadMessageW(tid[0], WM_QUIT, 0, 0)

    def kb(code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLL)).contents
            vk = k.vkCode
            if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                if vk in MODS:
                    held.add(MODS[vk])
                    say(pretty(mods()) + "…")
                elif vk == 0x1B and not held:
                    done("<cancel>")
                elif vk == 0x08 and not held:
                    done("<clear>")
                else:
                    done(mods() + key_name(vk))
            elif wparam in (WM_KEYUP, WM_SYSKEYUP) and vk in MODS:
                held.discard(MODS[vk])
                m = mods()
                say(pretty(m) + "…" if m else "Press a key or mouse button…")
            return 1                                  # swallowed
        return _u32.CallNextHookEx(None, code, wparam, lparam)

    def ms(code, wparam, lparam):
        if code == 0:
            if wparam == WM_LBUTTONDOWN:
                done(mods() + "LButton")
            elif wparam == WM_RBUTTONDOWN:
                done(mods() + "RButton")
            elif wparam == WM_MBUTTONDOWN:
                done(mods() + "MButton")
            elif wparam == WM_XBUTTONDOWN:
                m = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
                done(mods() + ("XButton1" if (m.mouseData >> 16) == 1 else "XButton2"))
            elif wparam == WM_MOUSEWHEEL:
                m = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
                delta = ctypes.c_short(m.mouseData >> 16).value
                done(mods() + ("WheelUp" if delta > 0 else "WheelDown"))
            if wparam != 0x200:                       # let plain movement through
                return 1
        return _u32.CallNextHookEx(None, code, wparam, lparam)

    kb_proc, ms_proc = _HOOKPROC(kb), _HOOKPROC(ms)   # kept alive for the hook's life

    def run():
        tid[0] = _k32.GetCurrentThreadId()
        mod = _k32.GetModuleHandleW(None)
        hk = _u32.SetWindowsHookExW(WH_KEYBOARD_LL, kb_proc, mod, 0)
        hm = _u32.SetWindowsHookExW(WH_MOUSE_LL, ms_proc, mod, 0)
        msg = wt.MSG()
        deadline = time.time() + timeout
        try:
            while not result and time.time() < deadline:
                if _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):   # PM_REMOVE
                    if msg.message == WM_QUIT:
                        break
                    _u32.TranslateMessage(ctypes.byref(msg))
                    _u32.DispatchMessageW(ctypes.byref(msg))
                else:
                    time.sleep(0.005)
        finally:
            if hk:
                _u32.UnhookWindowsHookEx(hk)
            if hm:
                _u32.UnhookWindowsHookEx(hm)

    if suspend:
        suspend(1)
    try:
        if on_prompt:
            on_prompt("Press a key or mouse button…")
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(timeout + 1)
    finally:
        if suspend:
            suspend(0)
    return result[0] if result else "<cancel>"
