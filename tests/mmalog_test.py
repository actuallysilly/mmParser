"""
mmalog_test.py — the Python logger writes log.ahk's line shape, honours the
[Debug] switches, collapses repeats, rotates, and sends crashes alone to
error_log.txt. Everything goes to a temp folder (MMA_LOG_DIR). Exit 1 on failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="mma_log_"))
os.environ["MMA_LOG_DIR"] = str(TMP)
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmalog  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


mmalog.switches = lambda: (True, False)          # Logging on, MaxLogging off

# 1. the shape: column by column against what log.ahk writes
ahk_file = TMP / "ahk.log"
subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/mmalog_dump.ahk"), str(ahk_file)],
               capture_output=True, timeout=60)
ahk = ahk_file.read_text(encoding="utf-8-sig").splitlines() if ahk_file.exists() else []
ahk = [a for a in ahk if "mmalog_dump" in a and "  BOOT  " not in a and "  EXIT  " not in a]
check("log.ahk wrote its 4 lines", len(ahk) == 4, " | ".join(ahk))

log = mmalog.get("shape", program="mmalog_dump.ahk")
log.info("map.read", "found 2 windows")
log.warn("a.very.long.tag.that.is.cut.at.22", "multi\nline\tmessage")
log.ok("proc.engine", "started")
log.bail("gui.parse", "nothing to do")
py = (TMP / "shape.log").read_text(encoding="utf-8").splitlines()


def cols(s):   # everything after the timestamp, pid blanked (two different processes)
    return s[23:52] + "PID   " + s[59:]


ok = len(py) == len(ahk) and all(cols(a) == cols(b) for a, b in zip(ahk, py))
check("Python lines have log.ahk's shape (level, program, tag, message columns)", ok,
      "\n" + "\n".join(f"AHK {cols(a)!r}\nPY  {cols(b)!r}" for a, b in zip(ahk, py) if cols(a) != cols(b)))
check("timestamps are yyyy-MM-dd HH:mm:ss.mmm in both",
      all(re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}  ", s) for s in ahk + py))

# 2. plain log(msg) = INFO tagged with the program
plain = mmalog.get("plain", program="chatreader.pyw")
plain("hello")
p = (TMP / "plain.log").read_text(encoding="utf-8")
check("log(msg) is INFO tagged with the program name", "  INFO  chatreader.pyw" in p and "  chatreader " in p, p)

# 3. switches
sw = mmalog.get("switch")
sw.verb("t", "dropped: MaxLogging off")
mmalog.switches = lambda: (False, False)
sw.info("t", "dropped: Logging off")
sw.fail("t", "kept: FAIL always")
mmalog.switches = lambda: (True, True)
sw.verb("t", "kept: MaxLogging on")
s = (TMP / "switch.log").read_text(encoding="utf-8")
check("VERB only with MaxLogging, only FAIL with Logging off",
      "dropped" not in s and "kept: FAIL" in s and "kept: MaxLogging" in s, s)

# 4. repeats
rp = mmalog.get("repeat")
for _ in range(500):
    rp.info("proc.check", "engine already running")
rp.info("proc.check", "engine died")
r = (TMP / "repeat.log").read_text(encoding="utf-8").splitlines()
check("500 identical lines are written once + 'repeated 499× more'",
      len(r) == 3 and "repeated 499× more" in r[1] and "engine died" in r[2], "\n".join(r))
for _ in range(3):
    rp.info("proc.check", "again")
rp.flush()
r = (TMP / "repeat.log").read_text(encoding="utf-8").splitlines()
check("a repeat run still open at exit is summarised by flush()", "repeated 2× more" in r[-1], r[-1])

# 5. rotation
mmalog.MAX_BYTES = 2000
rot = mmalog.get("rot")
for i in range(100):
    rot.info("t", f"line {i} " + "x" * 50)
check("a file over the cap becomes <name>.log.1 and starts again",
      (TMP / "rot.log.1").exists() and (TMP / "rot.log").stat().st_size <= 2000 + 200)

# 6. crashes go to error_log.txt, a FAIL line to the program's log
cr = mmalog.get("crash")
try:
    1 / 0
except ZeroDivisionError as e:
    mmalog.crash(cr, "test", e)
err = mmalog.ERROR_LOG
check("error_log.txt is under the test folder", str(err).startswith(str(TMP)), str(err))
et = err.read_text(encoding="utf-8") if err.exists() else ""
ct = (TMP / "crash.log").read_text(encoding="utf-8")
check("a crash writes its traceback to error_log.txt", "ZeroDivisionError" in et and "Traceback" in et)
check("... and a FAIL line in the program's log", "  FAIL  " in ct and "ZeroDivisionError" in ct, ct)

# 7. log.ahk's side of the plan: repeats collapse, routine checks write changes only
qf = TMP / "quiet.log"
env = dict(os.environ, MMA_DEBUG="max")
subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/log_quiet_dump.ahk"), str(qf)],
               capture_output=True, timeout=60, env=env)
q = [ln[23:] for ln in (qf.read_text(encoding="utf-8-sig").splitlines() if qf.exists() else [])
     if "log_quiet_dump" in ln and "  BOOT  " not in ln and "  EXIT  " not in ln]
want_seq = ["engine already running", "repeated 499× more", "engine died",
            "proc.engine", "proc.timer", "died, restarting", "proc.engine",
            "A.ahk already running", "B.ahk already running", "A.ahk already running", "end"]
ok = len(q) == len(want_seq) and all(w in ln for w, ln in zip(want_seq, q))
check("log.ahk: 500 repeats -> 2 lines; 100 routine checks -> 2; news re-arms; keys reset",
      ok, " | ".join(q))

# 8. Python's own logging (the runner) through mmalog.Formatter: same shape
import logging  # noqa: E402
rec = logging.LogRecord("runner", logging.ERROR, __file__, 1, "start %s failed", ("chatreader",), None)
fl = mmalog.Formatter("runner.pyw").format(rec)
ok = re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}  FAIL  runner\.pyw {11}\d+ +runner +start chatreader failed$", fl)
check("std logging through mmalog.Formatter has the same shape (ERROR -> FAIL)", bool(ok), repr(fl))

import shutil  # noqa: E402
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
