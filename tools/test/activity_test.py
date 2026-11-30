"""
activity_test.py — the Activity chart's numbers: Python must build exactly the
report AHK builds (src/activity/record.ahk ACT_Report).

Copies your real activity folder to a temp folder (read only; nothing in it is
text), asks AHK and Python for the report over 7, 30 and 90 days and for several
focus days, and compares every row. Then checks the window's two commands.
Exit 1 on any failure.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import activity_page as A   # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


# The real data: this checkout's, or (in a work copy with none) the live folder's.
src = A.ACT_DIR
if not any(src.glob("*.csv")):
    live = ROOT.parent / "MMA" / "userdata" / "data" / "activity"
    src = live if any(live.glob("*.csv")) else src
tmp = Path(tempfile.mkdtemp(prefix="mma_act_"))
data = tmp / "activity"
shutil.copytree(src, data) if src.is_dir() else data.mkdir()
# a second writer and a torn line, so merging is tested even on a quiet machine
days = sorted({p.name[:10] for p in data.glob("*.csv")})
probe = days[-1] if days else A.recent_days(1)[0]
(data / f"{probe}.second.csv").write_text("600,keys,5\n600,max.gap,999999\n601,chars,3\n61", encoding="utf-8")
print(f"{len(list(data.glob('*.csv')))} files, {len(days)} days, from {src}")

focuses = [probe, days[0] if days else probe, "1999-01-01"]
for n in A.RANGES:
    for focus in focuses:
        out = tmp / "ahk.json"
        p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tools/test/activity_dump.ahk"),
                            str(data), focus, str(n), str(out)], capture_output=True, timeout=120)
        if p.returncode != 0 or not out.exists():
            check(f"AHK report {n}d {focus}", False, p.stdout.decode("utf-8", "replace")[-300:])
            continue
        ahk = json.loads(out.read_text(encoding="utf-8-sig"))
        py = A.report(focus, n, data)
        py.pop("generated")
        same = ahk == py
        extra = ""
        if not same:
            for k in ahk:
                if ahk[k] != py.get(k):
                    a, b = ahk[k], py.get(k)
                    if isinstance(a, list) and isinstance(b, list):
                        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                        extra = f"{k}: {len(a)} vs {len(b)} rows, first diff #{i}: {a[i:i+1]} vs {b[i:i+1]}"
                    else:
                        extra = f"{k}: {a!r} vs {b!r}"
                    break
        check(f"{n}d focus {focus}: {len(py['today'])} minutes, {len(py['hours'])} hours", same, extra)

# the window's commands (never written to the real settings)
pg = A.ActivityPage()
check("a date is accepted", pg.set_focus("2026-11-01") and pg.focus == "2026-11-01")
check("a non-date is refused", not pg.set_focus("../../x") and pg.focus == "2026-11-01")
check("7/30/90 accepted", all(pg.set_range(n, save=False) for n in (7, 30, 90)) and pg.days == 90)
check("other ranges refused", not pg.set_range(14, save=False) and not pg.set_range("x", save=False) and pg.days == 90)

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
