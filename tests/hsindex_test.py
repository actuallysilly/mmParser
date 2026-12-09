"""
hsindex_test.py — the Python message-library index must equal the AHK one.

Runs tests/hsindex_dump.ahk (HSI_Build over your real message scripts, read
only) and src/core/hotkeys_and_sending/hotstrings/hsindex.py over the same files, and compares every
record field by field. Exit 1 on any difference.

    python tests/hsindex_test.py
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
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import hsindex  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
out = Path(tempfile.gettempdir()) / "mma_hsindex_ahk.json"
out.unlink(missing_ok=True)
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/hsindex_dump.ahk"), str(out)],
                   capture_output=True, timeout=60)
if p.returncode != 0 or not out.exists():
    print("AHK dump failed:", p.stdout.decode("utf-8", "replace")[-400:])
    sys.exit(1)
ahk = json.loads(out.read_text(encoding="utf-8"))
py = hsindex.build()

fails = 0
if len(ahk) != len(py):
    print(f"FAIL record count: AHK {len(ahk)}, Python {len(py)}")
    fails += 1
for a, b in zip(ahk, py):
    for k in ("file", "line", "options", "trigger", "steps", "preview", "raw", "added", "plain"):
        if a[k] != b[k]:
            fails += 1
            if fails <= 10:
                print(f"FAIL {a['file']}:{a['line']} {a['trigger']}.{k}\n   AHK    {a[k]!r:.200}\n   Python {b[k]!r:.200}")
files = sorted({r["file"] for r in py})
print(f"{len(py)} hotstrings in {len(files)} files compared, {fails} difference(s)")

# ── the writers: the same edits by AHK and by Python, on two copies ──────────
import shutil  # noqa: E402
tmp = Path(tempfile.mkdtemp(prefix="mma_hswrite_"))
a_dir, p_dir = tmp / "ahk", tmp / "py"
for d in (a_dir, p_dir):
    shutil.copytree(hsindex.HSI_DIR, d, ignore=shutil.ignore_patterns("*.bak", "*.tmp"))
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/hswrite_dump.ahk"), str(a_dir)],
                   capture_output=True, timeout=60)
ahk_says = [l for l in p.stdout.decode("utf-8", "replace").splitlines() if l and not l.startswith(" ")
            and "Warning" not in l and "==>" not in l and "Specifically" not in l]

hsindex.HSI_DIR, hsindex.ACC_DIR = p_dir, p_dir / "accounts"
B = hsindex.build
says = []
r = B()[0]
steps = [{"fn": "snd", "text": 'He said "hi"; ok `tick', "ms": ""},
         {"fn": "Sendt", "text": "tab\there\nnew line", "ms": ""},
         {"fn": "SendText", "text": "plain", "ms": ""}]
says.append("replace " + str(int(hsindex.replace_block(r["file"], r["line"], r["trigger"], "*", r["trigger"],
                                                     hsindex.render_body(steps), "2026-11-29 18:00")["ok"])))
r = B()[3]
says.append("delete " + str(int(hsindex.delete_block(r["file"], r["line"], r["trigger"])["ok"])))
says.append("append " + str(int(hsindex.append_block("accounts\\TEMP.ahk", "", "zz_test_new",
                                                    hsindex.render_body([{"fn": "snd", "text": "new one", "ms": ""}]),
                                                    "2026-11-29")["ok"])))
r = B()[9]
says.append("rename " + str(int(hsindex.replace_block(r["file"], r["line"], r["trigger"], r["options"],
                                                    r["trigger"] + "x", r["raw"], r["added"])["ok"])))
r = B()[1]
says.append("stale " + str(int(hsindex.delete_block(r["file"], r["line"] + 1, r["trigger"])["ok"])))

wfails = 0
if ahk_says != says:
    wfails += 1
    print(f"FAIL writer results differ: AHK {ahk_says}  Python {says}")
for f in sorted(a_dir.rglob("*")):
    if f.is_dir():
        continue
    g = p_dir / f.relative_to(a_dir)
    if not g.exists() or f.read_bytes() != g.read_bytes():
        wfails += 1
        print(f"FAIL {f.relative_to(a_dir)} differs after the edits")
print(f"writers: {says}; {wfails} difference(s) across every file and .bak")
import os  # noqa: E402
if os.environ.get("MMA_KEEP_TEST_FILES"):
    print("kept:", tmp)
else:
    shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails or wfails else 0)
