"""
hub_host_test.py — the window host: one process shows every MMA window.

Runs a host of its own (MMA_HUB_PIPE: a test pipe, so it never meets a running
MMA's host), off-screen and unfocused (MMA_HUB_OFFSCREEN=1), logging to a temp
folder (MMA_LOG_DIR). Checks:
  * the first `hub.pyw --page calc` becomes the host and shows the calculator;
  * `--page activity` hands its page to that host and exits at once: both
    windows belong to ONE process;
  * asking for calc again opens no second calculator;
  * closing every window ends the host, and the next open starts a new one.
Exit 1 on any failure.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = ROOT / "src" / "services" / "hub" / "hub.pyw"
PY = Path(sys.executable)
PYW = PY.with_name("pythonw.exe") if PY.with_name("pythonw.exe").exists() else PY
LOGS = Path(tempfile.mkdtemp(prefix="mma_hub_"))
ENV = dict(os.environ, MMA_HUB_PIPE=r"\\.\pipe\MMA.hub.test", MMA_HUB_OFFSCREEN="1", MMA_LOG_DIR=str(LOGS))
u32 = ctypes.windll.user32
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


def windows(title: str) -> list[tuple[int, int]]:
    """(hwnd, pid) of every top-level window with exactly this title."""
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        n = u32.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(h, b, n + 1)
        if b.value == title:
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            out.append((h, pid.value))
        return True
    u32.EnumWindows(cb, 0)
    return out


def wait(pred, s=30.0):
    end = time.time() + s
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.2)
    return pred()


def ask(page: str) -> subprocess.Popen:
    return subprocess.Popen([str(PYW), str(HUB), "--page", page], cwd=str(ROOT), env=ENV)


CALC, ACT = "Payout calculator", "MMA Activity"
assert not windows(CALC) and not windows(ACT), "close MMA's calculator / Activity windows first"

host = ask("calc")
w = wait(lambda: windows(CALC))
check("the first open becomes the host and shows its window", bool(w))
host_pid = w[0][1] if w else -1

t0 = time.time()
second = ask("activity")
rc = second.wait(timeout=30)
handed = time.time() - t0
a = wait(lambda: windows(ACT))
check("a second page is handed to the host (the asking process exits 0)", rc == 0, f"rc {rc}")
check("both windows belong to ONE process", bool(a) and a[0][1] == host_pid,
      f"host {host_pid}, activity {a}")
print(f"        (second window handed over in {handed:.2f} s)")

again = ask("calc")
again.wait(timeout=30)
time.sleep(1.0)
check("asking for an open page opens no second copy", len(windows(CALC)) == 1, f"{len(windows(CALC))}")

for title in (CALC, ACT):
    for h, _ in windows(title):
        u32.PostMessageW(h, 0x0010, 0, 0)            # WM_CLOSE
try:
    host.wait(timeout=30)
    ended = True
except subprocess.TimeoutExpired:
    ended = False
check("closing every window ends the host", ended)

new = ask("calc")
w2 = wait(lambda: windows(CALC))
check("the next open starts a new host", bool(w2) and w2[0][1] != host_pid)
for h, _ in windows(CALC):
    u32.PostMessageW(h, 0x0010, 0, 0)
try:
    new.wait(timeout=30)
except subprocess.TimeoutExpired:
    new.kill()

log = (LOGS / "hub.log").read_text(encoding="utf-8") if (LOGS / "hub.log").exists() else ""
check("the host logs its start and end in hub.log", "window host up" in log and "window host ends" in log, log[-400:])
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
