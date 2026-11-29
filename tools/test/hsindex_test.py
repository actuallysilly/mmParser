"""
hsindex_test.py — the Python message-library index must equal the AHK one.

Runs tools/test/hsindex_dump.ahk (HSI_Build over your real message scripts, read
only) and src/services/hub/hsindex.py over the same files, and compares every
record field by field. Exit 1 on any difference.

    python tools/test/hsindex_test.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import hsindex  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
out = Path(tempfile.gettempdir()) / "mma_hsindex_ahk.json"
out.unlink(missing_ok=True)
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tools/test/hsindex_dump.ahk"), str(out)],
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
sys.exit(1 if fails else 0)
