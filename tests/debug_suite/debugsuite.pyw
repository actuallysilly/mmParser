"""
Debug Suite — one window for MMA's debugging (Silly, 2026-11-28).

    Status          every MMA process (CPU, memory, uptime), restart loops, which
                    Infloww windows Screen Map sees, the active model the sending
                    keys use and whether the stale-tab guard would refuse
    Logs            every log, newest first, filtered by word / problems only
    Screens         open Chat View / Ghost OCR / OCR to clipboard / Fan Viewer...,
                    and see Screen Map's regions drawn on a capture of a window
    Tests & usage   the self-tests that do not touch your settings, one click
                    each; the usage report

Open it with Ctrl+Shift+Win+K or by typing __debug (not +B: Windows restarts the graphics driver on that one). Local only: a server on
127.0.0.1 and a window, nothing leaves the PC. The window title never contains
"Infloww Messages" (tools match Infloww by that title).

    debugsuite.pyw            the window
    debugsuite.pyw --browser  in your browser instead
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[2] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import ctypes
import sys
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server                                      # noqa: E402
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

TITLE = "MMA Debug Suite"
MUTEX = "Global\\MMA.debugsuite.mutex"


def main() -> int:
    k32 = ctypes.windll.kernel32
    k32.CreateMutexW(None, True, MUTEX)
    if k32.GetLastError() == 183:                  # already open: bring it forward
        u32 = ctypes.windll.user32
        h = u32.FindWindowW(None, TITLE)
        if h:
            u32.ShowWindow(h, 9)
            u32.SetForegroundWindow(h)
        return 0
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    httpd = server.serve(0)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    if "--browser" in sys.argv:
        webbrowser.open(url)
        while True:
            time.sleep(1)
    try:
        import webview
    except ImportError:
        webbrowser.open(url)
        while True:
            time.sleep(1)
    webview.create_window(TITLE, url, width=1300, height=900, background_color="#121316",
                          min_size=(900, 600))
    store = UD.CACHE / "debugsuite" / "webview"
    store.mkdir(parents=True, exist_ok=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(store))
    return 0


if __name__ == "__main__":
    sys.exit(main())
