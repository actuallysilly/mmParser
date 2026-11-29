"""
hotkeys_page_test.py — the Python hotkey editor must agree with the AHK one.

Copies your hotkeys.ini to a temp file, runs tools/test/hotkeys_dump.ahk against
that copy (MMA_HK_INI), builds src/services/hub/hotkeys_page.py's rows from the
same copy, and compares them row by row. Then saves an edit into the copy and
checks what landed. The real hotkeys.ini is only read. Exit 1 on any failure.

    python tools/test/hotkeys_page_test.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import mmaini            # noqa: E402
import registry          # noqa: E402
import hotkeys_page as HP  # noqa: E402
import keygrab           # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    if not cond:
        fails += 1


tmp = Path(tempfile.mkdtemp(prefix="mma_hk_test_"))
copy = tmp / "hotkeys.ini"
shutil.copy2(registry.hotkeys_ini(), copy)
out = tmp / "ahk.json"
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tools/test/hotkeys_dump.ahk"), str(out)],
                   capture_output=True, timeout=60, env=dict(os.environ, MMA_HK_INI=str(copy)))
if p.returncode != 0 or not out.exists():
    print("AHK dump failed:", p.stdout.decode("utf-8", "replace")[-400:])
    sys.exit(1)
ahk = json.loads(out.read_text(encoding="utf-8"))

registry.hotkeys_ini = lambda: copy           # Python reads the same (merged) copy
page = HP.HotkeysPage()
py = page.state()

check("same sections, same order", [s["id"] for s in py["sections"]] == [s["id"] for s in ahk["sections"]])
check("same section labels", [s["label"] for s in py["sections"]] == [s["label"] for s in ahk["sections"]])
check("same rows, same order", [r["id"] for r in py["rows"]] == [r["id"] for r in ahk["rows"]],
      f"{len(py['rows'])} vs {len(ahk['rows'])}")
diffs = 0
for a, b in zip(ahk["rows"], py["rows"]):
    for k in ("sect", "label", "when", "owner", "key", "tokens", "pretty", "flag", "hasDef", "defLabel", "clash"):
        if a[k] != b[k]:
            diffs += 1
            if diffs <= 8:
                print(f"     {a['id']}.{k}: AHK {a[k]!r}  Python {b[k]!r}")
check(f"every field of every row matches ({len(ahk['rows'])} rows)", diffs == 0, f"{diffs} differences")

# ── editing and saving, into the copy ─────────────────────────────────────────
row = next(r for r in py["rows"] if r["key"] and r["id"].startswith("gui."))
other = next(r for r in py["rows"] if r["key"] and r["id"] != row["id"] and r["id"].startswith("gui."))
check("a key Windows owns is refused", page.assign(row["id"], "^+#b") != "")
check("Escape cancels", page.assign(row["id"], "<cancel>") == "" and page.pending[row["id"]] == row["key"])
page.pending[row["id"]] = other["key"]
st = page.state()
check("two actions on one key show as a clash",
      next(r for r in st["rows"] if r["id"] == row["id"])["clash"] != "")
page.pending[row["id"]] = "^+#F20"
sent = []
n = page.save(broadcast=lambda m, w=0: sent.append(m))
s, k = registry.split_id(row["id"])
check("save writes the changed row", n == 1 and mmaini.read(copy, s, k, "") == "^+#F20")
check("save stamps the schema", mmaini.read(copy, "meta", "SchemaVersion", "") == "3")
check("save tells MMA to reload keys", sent == [HP.HK_MSG_RELOAD])
check("the copy keeps its BOM", copy.read_bytes()[:3] == b"\xef\xbb\xbf"
      or not registry.hotkeys_ini().read_bytes().startswith(b"\xef\xbb\xbf"))
check("nothing changed = nothing written", page.save(broadcast=lambda m, w=0: sent.append(m)) == 0)

# ── key names the capture produces (AHK's) ────────────────────────────────────
check("letters and digits", keygrab.key_name(0x4D) == "m" and keygrab.key_name(0x31) == "1")
check("F keys", keygrab.key_name(0x70) == "F1" and keygrab.key_name(0x87) == "F24")
check("named keys", keygrab.key_name(0x22) == "PgDn" and keygrab.key_name(0x03) == "CtrlBreak")
check("punctuation", keygrab.key_name(0xBC) == "," and keygrab.key_name(0xBF) == "/")

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
