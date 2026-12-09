"""
mmamsg_test.py — Python's message table and sender (src/core/mass_library/mmamsg.py).

  * the table is read from src/core/hotkeys_and_sending/shared/messages.ahk, and every Python constant that
    names a message equals the AHK one;
  * broadcast() reaches an MMA script (a stand-in AHK script in this folder, hidden)
    and logs it; with nobody listening it returns 0 and logs a WARN;
  * a work copy never reaches the live MMA: only scripts under THIS folder count.
Logs go to a temp folder (MMA_LOG_DIR). Exit 1 on any failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/mass_library",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="mma_msg_"))
os.environ["MMA_LOG_DIR"] = str(TMP)
sys.argv[0] = "mmamsg_test.py"
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmamsg as MM          # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


ahk_src = (ROOT / "src/core/hotkeys_and_sending/shared/messages.ahk").read_text(encoding="utf-8-sig")
declared = set(re.findall(r"^global\s+((?:MMA|HK)_MSG_\w+)\s*:=", ahk_src, re.M))
check(f"every message in messages.ahk is in the table ({len(declared)})", declared == set(MM.NUMBERS))
try:
    MM.number("MMA_MSG_NO_SUCH_THING")
    check("an unknown name is an error, not a zero", False)
except KeyError:
    check("an unknown name is an error, not a zero", True)

# nobody listening (no MMA script runs from this folder)
n0 = MM.broadcast("MMA_MSG_MASSES_CHANGED")
log = (TMP / "mmamsg_test.log").read_text(encoding="utf-8") if (TMP / "mmamsg_test.log").exists() else ""
check("with nobody listening: 0, and a WARN saying so", n0 == 0 and "  WARN  " in log and "reached NOBODY" in log, log[-300:])
check("a work copy never reaches the live MMA's scripts",
      all(str(ROOT).lower() in MM._title(h).lower() for h in MM.ahk_windows()))

# a stand-in script in this folder hears it
out = TMP / "heard.txt"
p = subprocess.Popen([AHK, str(ROOT / "tests/mmamsg_listen.ahk"), str(out)])
end = time.time() + 15
while time.time() < end and not (out.exists() and "ready" in out.read_text(encoding="utf-8")):
    time.sleep(0.1)
n1 = MM.broadcast("HK_MSG_RELOAD", 7)
time.sleep(0.5)
heard = out.read_text(encoding="utf-8") if out.exists() else ""
p.kill()
log = (TMP / "mmamsg_test.log").read_text(encoding="utf-8")
check("a running MMA script gets the message, with its wParam", n1 == 1 and "0x8020 7" in heard, f"n={n1} heard={heard!r}")
check("... and the send is logged with who got it", "0x8020 HK_MSG_RELOAD wparam=7 → 1: mmamsg_listen.ahk" in log, log[-300:])

import shutil  # noqa: E402
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
