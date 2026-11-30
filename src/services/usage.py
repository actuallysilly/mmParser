"""
usage.py — the usage log, from Python: the same file and line shape as
src/core/usage.ahk, so tools/usage_report.py reads both as one log.

    userdata\\data\\usage\\<yyyy-MM>.tsv
    <yyyy-MM-dd HH:mm:ss> TAB <process> TAB <kind> TAB <id> TAB <profile>

Python writes two kinds:
    tool     a Python tool was asked to open (the Tools window's Open buttons;
             AHK's RUN_Open writes the same kind for the ones it opens)
    window   a hub window actually opened (Settings, hotkeys, hotstrings, ...),
             whoever asked for it — so a window opened from another Python
             window is counted too, which AHK alone could not see.

Never raises: a usage line is never worth breaking the thing being used.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def note(kind: str, ident: str, process: str | None = None) -> None:
    try:
        import mmapaths as UD
        import mmaprofile
        UD.USAGE.mkdir(parents=True, exist_ok=True)
        proc = process or Path(sys.argv[0]).name or "python"
        line = "\t".join((time.strftime("%Y-%m-%d %H:%M:%S"), proc, kind, ident, mmaprofile.active()))
        with open(UD.USAGE / (time.strftime("%Y-%m") + ".tsv"), "a", encoding="utf-8", newline="") as f:
            f.write(line + "\n")
    except Exception:
        pass
