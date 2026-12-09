"""
mmamsg.py — how Python tells MMA's AHK scripts something: one table, one sender.

The numbers live in ONE place, src/core/hotkeys_and_sending/shared/messages.ahk, and are read from there:
Python used to repeat them in five files (0x8006, 0x8011, 0x8012, 0x8013, 0x8014,
0x8020, 0x8021 as bare literals). A name that is not in messages.ahk is an
error, not a silent zero.

Window messages stay the transport to AHK: they are the only way an AHK script
hears something the instant it is sent, without polling. What is unified is
everything around them:

    broadcast(name, wparam)       every MMA script (HK_Broadcast's twin)
    to_main(name, wparam, lparam) the running main window only

Both log every send in the caller's own log (mmalog) with how many scripts got
it, and a message that reaches NOBODY is a WARN, as HK_Broadcast does in AHK. A
send that silently went nowhere looked exactly like one never sent.

"MMA script" = an AutoHotkey window whose title is a file under this MMA folder,
so a work copy never talks to the live MMA beside it.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import ctypes
import re
import sys
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmalog  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
MESSAGES_AHK = ROOT / "src" / "core" / "hotkeys_and_sending" / "shared" / "messages.ahk"
_u32 = ctypes.windll.user32
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _read_table() -> dict[str, int]:
    text = MESSAGES_AHK.read_text(encoding="utf-8-sig")
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"^global\s+((?:MMA|HK)_MSG_\w+)\s*:=\s*(0x[0-9A-Fa-f]+)", text, re.M)}


NUMBERS: dict[str, int] = _read_table()
NAMES: dict[int, str] = {v: k for k, v in NUMBERS.items()}


def number(name: str) -> int:
    """The message number messages.ahk gives `name` (KeyError if it has none)."""
    return NUMBERS[name]


def _num(msg) -> int:
    return NUMBERS[msg] if isinstance(msg, str) else int(msg)


def _label(n: int) -> str:
    return f"0x{n:X} {NAMES.get(n, '?')}"


def _log():
    return mmalog.get(Path(sys.argv[0]).stem if sys.argv and sys.argv[0] else "python")


def _title(h) -> str:
    n = _u32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    _u32.GetWindowTextW(h, b, n + 1)
    return b.value


def ahk_windows() -> list[int]:
    """Every AutoHotkey script window whose title is a file under this MMA folder."""
    root = str(ROOT).lower() + "\\"
    found = []

    def cb(hwnd, _):
        cls = ctypes.create_unicode_buffer(64)
        _u32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "AutoHotkey" and _title(hwnd).lower().startswith(root):
            found.append(hwnd)
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return found


def main_window() -> int:
    """The running MMA main window (either kind), or 0."""
    for h in ahk_windows():
        if _title(h).lower().endswith("\\main_window.ahk"):
            return h
    return 0


def broadcast(msg, wparam: int = 0) -> int:
    """Post to every MMA script. Returns how many got it; nobody = a WARN line."""
    n = _num(msg)
    got = []
    for h in ahk_windows():
        if _u32.PostMessageW(h, n, wparam, 0):
            got.append(Path(_title(h)).name)
    if got:
        _log().info("msg.broadcast", f"{_label(n)} wparam={wparam} → {len(got)}: {', '.join(got)}")
    else:
        _log().warn("msg.broadcast", f"{_label(n)} wparam={wparam} reached NOBODY — no MMA script"
                                     " is running, so whatever it was meant to apply live has not applied")
    return len(got)


def to_main(msg, wparam: int = 0, lparam: int = 0) -> bool:
    """Post to the main window only (it may then come to the front)."""
    n = _num(msg)
    h = main_window()
    if not h:
        _log().warn("msg.main", f"{_label(n)} wparam={wparam} reached NOBODY — the main window is not running")
        return False
    pid = ctypes.c_ulong()
    _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    _u32.AllowSetForegroundWindow(pid.value)
    ok = bool(_u32.PostMessageW(h, n, wparam, lparam))
    (_log().info if ok else _log().warn)("msg.main", f"{_label(n)} wparam={wparam} lparam={lparam}"
                                         f" → main window{'' if ok else ': PostMessage FAILED'}")
    return ok
