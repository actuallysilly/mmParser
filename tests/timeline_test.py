"""
timeline_test.py — the Debug Suite's Timeline (tests/debug_suite/server.py timeline()).
Every line shape found in debuglogs/ is merged by time from a temp folder, never
the real one. Exit 1 on any failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("tests/debug_suite",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "debug_suite"))
import server as S  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


T = Path(tempfile.mkdtemp(prefix="mma_tl_"))
(T / "runner").mkdir()
(T / "mma.log.1").write_text(
    "﻿2026-11-30 09:00:00.100  INFO  main_window.ahk      4560    gui.parse               parsing 912 chars\n", encoding="utf-8")
(T / "mma.log").write_text(
    "2026-11-30 09:00:02.000  VERB  engine.ahk           5124    model.resolve           OCR read 'CIN'\n"
    "2026-11-30 09:00:05.000  FAIL  engine.ahk           5124    send.snd                paste failed\n", encoding="utf-8")
(T / "chatreader.log").write_text(
    "2026-11-30 09:00:03.500  WARN  chatreader.pyw       700     chatreader              unread ping failed\n", encoding="utf-8")
(T / "runner.log").write_text("2026-11-30 09:00:01,250 [runner] INFO pipe: start calc -> ok\n", encoding="utf-8")
(T / "error_log.txt").write_text(
    "2026-11-30 09:00:04  [screenmap]  read chat failed: KeyError\n"
    "2026-11-30 09:00:04.500  [engine.ahk]  send.snd: paste failed\n", encoding="utf-8")
(T / "fanrec.log").write_text("2026-11-30 09:00:06 recorded @fan_one (12 lines)\n", encoding="utf-8")
(T / "runner" / "screenMap.log").write_text(
    "=== 2026-11-30 09:00:07 start\nTraceback (most recent call last):\n  File \"x.py\", line 1\nKeyError: 'list'\n",
    encoding="utf-8")
(T / "AHK_engine.log").write_text("2026-11-30 09:00:08 syntax note\n", encoding="utf-8")
S.LOGS = T

d = S.timeline(0, "", "", "", 100)
order = [r["m"][:22] for r in d["rows"]]
check("all shapes merged, in time order", [r["t"] for r in d["rows"]] == sorted(r["t"] for r in d["rows"]), str(order))
check("8 events (AHK's error_log mirror and AHK_engine.log left out)", len(d["rows"]) == 8, str(order))
check("the rotated mma.log.1 is read", any("parsing 912" in r["m"] for r in d["rows"]))
check("old runner.log shape: INFO from runner.pyw", any(r["p"] == "runner.pyw" and r["lv"] == "INFO" for r in d["rows"]))
check("an old error_log line is guessed WARN", any(r["p"] == "screenmap" and r["lv"] == "WARN" for r in d["rows"]))
tb = [r for r in d["rows"] if r["f"] == "runner/screenMap.log"]
check("a crash's traceback joins its run and makes it FAIL", tb and tb[0]["lv"] == "FAIL" and "KeyError" in tb[0]["m"])
check("levels filter", {r["lv"] for r in S.timeline(0, "", "", "FAIL", 100)["rows"]} == {"FAIL"})
check("program filter", {r["p"] for r in S.timeline(0, "", "engine.ahk", "", 100)["rows"]} == {"engine.ahk"})
check("search", [r["m"] for r in S.timeline(0, "CIN", "", "", 100)["rows"]] == ["OCR read 'CIN'"])
s = S.timeline(0, "", "", "", 100)["strip"]
check("the strip counts every line, problems apart", sum(x[0] for x in s) == 8 and sum(x[1] for x in s) == 4, str(s))
check("'until' cuts the window", all(r["t"] <= "2026-11-30 09:00:03.999"
                                     for r in S.timeline(0, "", "", "", 100, "2026-11-30 09:00:03")["rows"]))

import shutil  # noqa: E402
shutil.rmtree(T, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
