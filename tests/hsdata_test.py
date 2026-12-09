"""
hsdata_test.py — overloads, pins and uses: Python must read what AHK reads, and
its writes must read back.

Reads your real hotstring_overloads.ini and hotstring_usage.ini through AHK
(tests/hsdata_dump.ahk) and through src/core/hotkeys_and_sending/hotstrings/hsdata.py and compares.
Every write is done on temp copies. Exit 1 on any failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/hotkeys_and_sending/hotstrings",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import hsdata as D  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


out = Path(tempfile.gettempdir()) / "mma_hsdata_ahk.json"
out.unlink(missing_ok=True)
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/hsdata_dump.ahk"), str(out)],
                   capture_output=True, timeout=60)
if p.returncode != 0 or not out.exists():
    print("AHK dump failed:", p.stdout.decode("utf-8", "replace")[-300:])
    sys.exit(1)
ahk = json.loads(out.read_text(encoding="utf-8"))

check("overloads read the same", D.ol_load() == ahk["overloads"], f"{len(D.ol_load())} vs {len(ahk['overloads'])}")
check("uses read the same", D.uses() == ahk["uses"], f"{len(D.uses())} vs {len(ahk['uses'])}")
check("pins read the same, in pin order", D.pinned() == ahk["pinned"])

# ── writes, on copies ─────────────────────────────────────────────────────────
tmp = Path(tempfile.mkdtemp(prefix="mma_hsdata_"))
for name, fn in (("overloads", "overloads_ini"), ("usage", "usage_ini"), ("expiry", "expiry_ini"),
                 ("hotkeys", "hotkeys_ini")):
    src = getattr(D, fn)()
    dst = tmp / (name + ".ini")
    if src.exists():
        shutil.copy2(src, dst)
    setattr(D, fn, lambda d=dst: d)

variants = [[{"fn": "snd", "text": 'one "quoted" \\ back\nslash'}], [{"fn": "SendText", "text": "two"}]]
D.ol_save("zz_test", "accounts\\TEMP.ahk", "*", variants, "Ask")
e = D.ol_load_one("zz_test")
check("an overload saves and reads back", e and e["variants"] == variants and e["file"] == "TEMP.ahk"
      and e["mode"] == "ask")
D.ol_remove("zz_test")
check("an overload is removed", D.ol_load_one("zz_test") is None)

check("pin", D.toggle_pin("zz_pin") and D.is_pinned("zz_pin"))
D.rename("zz_pin", "zz_pin2")
check("a rename moves the pin", D.is_pinned("zz_pin2") and not D.is_pinned("zz_pin"))
check("unpin", D.toggle_pin("zz_pin2") is False and not D.is_pinned("zz_pin2"))
check("'=' cannot be pinned", D.toggle_pin("a=b") is False)

D.set_key("zz_key", "^+#F21")
D.rename_key("zz_key", "zz_key2")
check("a rename moves the key", D.key_of("zz_key2") == "^+#F21" and D.key_of("zz_key") == "")
D.set_key("zz_key2", "")
check("a key is removed", D.key_of("zz_key2") == "")

v = D.steps_to_variant([{"fn": "snd", "text": "a\nb"}, {"fn": "snd", "text": "c"}])
check("variant text round-trips", D.variant_to_steps(v) == [{"fn": "snd", "text": "a\nb"}, {"fn": "snd", "text": "c"}])
shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
