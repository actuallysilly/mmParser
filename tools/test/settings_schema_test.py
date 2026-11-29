"""
settings_schema_test.py — the Python Settings list must equal the AHK one.

Runs tools/test/settings_schema_dump.ahk (SETTINGS_Fields() in AHK, against your
real settings, read only), builds src/services/hub/settings_schema.py's list, and
compares them field by field. Exit 1 on any difference.

    python tools/test/settings_schema_test.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import mmapaths as UD  # noqa: E402
import settings_schema as SS  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"


def ahk_rows() -> list[dict]:
    out = Path(tempfile.gettempdir()) / "mma_settings_schema_ahk.json"
    out.unlink(missing_ok=True)
    env = dict(os.environ, MMA_HK_INI=str(Path(tempfile.gettempdir()) / "mma_test_hotkeys.ini"))
    p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tools" / "test" / "settings_schema_dump.ahk"), str(out)],
                       capture_output=True, timeout=60, env=env)
    if p.returncode != 0 or not out.exists():
        errs = [l for l in p.stdout.decode("utf-8", "replace").splitlines() if "ERROR" in l or "==>" in l]
        raise SystemExit(f"AHK dump failed ({p.returncode}): " + " | ".join(errs[:3]))
    return json.loads(out.read_text(encoding="utf-8"))


def norm_file(f: str) -> str:
    f = f.lower()
    return "autoword" if f.endswith("autoword.ini") else "llm" if f.endswith("llm.ini") else ""


def main() -> int:
    a = ahk_rows()
    p = SS.build()
    fails = 0
    if len(a) != len(p):
        print(f"FAIL row count: AHK {len(a)}, Python {len(p)}")
        fails += 1
    for i, (x, y) in enumerate(zip(a, p)):
        x = dict(x, file=norm_file(x["file"]))
        for k in ("id", "sect", "grp", "iniSect", "iniKey", "type", "def", "label", "help", "opts", "warn", "file", "tool"):
            if x[k] != y[k]:
                fails += 1
                print(f"FAIL row {i + 1} {x['id']}.{k}:\n   AHK    {x[k]!r}\n   Python {y[k]!r}")
    # saved() must read what AHK's SETTINGS_Read reads, for every row with a home
    for row in p:
        if row["iniSect"] and row["type"] != "note":
            SS.saved(row)
    print(f"{len(p)} rows compared, {fails} difference(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
