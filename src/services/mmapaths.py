"""
mmapaths.py — every userdata path the Python side uses, named once.

Before this file, 35 Python files each wrote their own
`MMA_ROOT / "userdata" / "chat_now.json"`. Moving one file meant finding every
copy. Now a file asks for `UD.CHAT_NOW`, and a move is one line here (plus the
AHK side, src/core/paths.ahk).

Nothing has moved yet (2026-11-29, step 1 of docs/proposals/userdata-layout).
The comment on each group says where it is going:

    config\\   settings you set           (mass_gui.cfg becomes settings.cfg)
    live\\     rewritten all the time     (safe to delete while MMA is closed)
    cache\\    rebuilt on demand          (safe to delete any time)
    data\\     recordings, training data  (back up)

Use it like this:

    sys.path.insert(0, str(<MMA root> / "src" / "services"))
    import mmapaths as UD
    UD.CHAT_NOW.read_text(...)
"""
from __future__ import annotations

from pathlib import Path

MMA_ROOT = Path(__file__).resolve().parents[2]
USERDATA = MMA_ROOT / "userdata"

# ── config: what you set ─────────────────────────────────────────────────────
SETTINGS = USERDATA / "mass_gui.cfg"            # every setting (Settings window)
LLM_INI = USERDATA / "llm.ini"
AUTOWORD_INI = USERDATA / "autoword.ini"
PROFILE_INI = USERDATA / "profile.ini"
PROFILES = USERDATA / "profiles"
PERSONAS = USERDATA / "personas"
SOUNDS = USERDATA / "sounds"

# ── live: rewritten all the time ─────────────────────────────────────────────
CHAT_NOW = USERDATA / "chat_now.json"           # the chat reader's last read
ACTIVE_NOW = USERDATA / "active_now.ini"        # the account the engine resolved
DETECTOR = USERDATA / "detector_status.ini"     # Screen Map -> sending keys
LAYOUT = USERDATA / "layout"
LAYOUT_MAP = LAYOUT / "infloww.json"            # Screen Map: every Infloww window
LORE_LAST = USERDATA / "lore_last.json"
SUGGEST_LAST = USERDATA / "suggest_last.json"

# ── cache: rebuilt on demand ─────────────────────────────────────────────────
CACHE = USERDATA / "cache"
CHAT_NOW_TXT = CACHE / "chat_now.txt"           # Screen Map "read chat now" answer

# ── data: recordings and training data (back up) ─────────────────────────────
MASS_ARCHIVE = USERDATA / "mass_archive.txt"
SHIFTLOG = USERDATA / "shiftlog"
SHIFTLOG_CHATS = SHIFTLOG / "chats"
TYPELOG = USERDATA / "typelog"
TYPELOG_MESSAGES = TYPELOG / "messages"
CORPUS = USERDATA / "corpus"
AUTOWORD = USERDATA / "autoword"
TESTFLOW = USERDATA / "testflow"
LIVETRAINER = USERDATA / "livetrainer"
OCR = USERDATA / "ocr"
USAGE = USERDATA / "usage"
PPVLIB = USERDATA / "ppvlib.json"
SUGGEST_RATINGS = USERDATA / "suggest_ratings.jsonl"
SALES_TALLY = USERDATA / "sales_tally.txt"


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if isinstance(v, Path):
            print(f"{k:18} {'ok ' if v.exists() else '-- '} {v.relative_to(MMA_ROOT)}")
