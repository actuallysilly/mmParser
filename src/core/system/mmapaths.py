"""
mmapaths.py — every userdata path the Python side uses, named once.

Before this file, 35 Python files each wrote their own
`MMA_ROOT / "userdata" / "chat_now.json"`. Now a file asks for `UD.CHAT_NOW`,
and a move is one line here (plus the AHK side, src/core/hotkeys_and_sending/shared/paths.ahk).

userdata\\ in four groups (2026-11-29):

    config\\   what you set               (mass_gui.cfg is now settings.cfg)
    data\\      what MMA records          (back this up); data\\ai\\ = everything AI
    internals\\ MMA's programs talking    (safe to delete while MMA is closed; was live\\)
    cache\\     rebuilt on demand         (safe to delete any time)

MMA.ahk moves anything still in the old flat place on start
(src/core/system/layout_migrate.ahk). Until it has, each name falls back to the old
place when only that one exists, so nothing is looked for where it is not yet.

    sys.path.insert(0, str(<MMA root> / "src" / "services"))
    import mmapaths as UD
    UD.CHAT_NOW.read_text(...)
"""
from __future__ import annotations

from pathlib import Path

MMA_ROOT = Path(__file__).resolve().parents[3]
USERDATA = MMA_ROOT / "userdata"
CONFIG = USERDATA / "config"
DATA = USERDATA / "data"
INTERNALS = USERDATA / "internals"    # was live\ until 2026-11-30
CACHE = USERDATA / "cache"
AI = DATA / "ai"                       # everything AI (2026-11-30)
for _d in (CONFIG, DATA, INTERNALS, CACHE, AI):
    try:
        _d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def _at(new: Path, old: str) -> Path:
    """The new place, unless only the old one exists (before the move ran)."""
    o = USERDATA / old
    return new if new.exists() or not o.exists() else o


# ── config: what you set ─────────────────────────────────────────────────────
SETTINGS = _at(CONFIG / "settings.cfg", "mass_gui.cfg")     # every setting
LLM_INI = _at(CONFIG / "llm.ini", "llm.ini")
AUTOWORD_INI = _at(CONFIG / "autoword.ini", "autoword.ini")
OVERLOADS = _at(CONFIG / "hotstring_overloads.ini", "hotstring_overloads.ini")
PROFILE_INI = _at(CONFIG / "profile.ini", "profile.ini")
PROFILES = _at(CONFIG / "profiles", "profiles")
PERSONAS = _at(CONFIG / "personas", "personas")
SOUNDS = _at(CONFIG / "sounds", "sounds")
DEFAULTS = CONFIG / "defaults"                              # shipped, in git

# ── internals: programs talking, rewritten all the time ─────────────────────────────────────────────
CHAT_NOW = _at(INTERNALS / "chat_now.json", "live/chat_now.json")     # chat reader's last read
ACTIVE_NOW = _at(INTERNALS / "active_now.ini", "live/active_now.ini")
DETECTOR = _at(INTERNALS / "detector_status.ini", "live/detector_status.ini")
LAYOUT = _at(INTERNALS / "layout", "live/layout")
LAYOUT_MAP = LAYOUT / "infloww.json"                        # Screen Map
LORE_LAST = _at(INTERNALS / "lore_last.json", "live/lore_last.json")
SUGGEST_LAST = _at(INTERNALS / "suggest_last.json", "live/suggest_last.json")
CHAT_NOW_TXT = _at(INTERNALS / "chat_now.txt", "live/chat_now.txt")  # "read chat now"

# ── data: recordings and training data (back up) ─────────────────────────────
MASSES = _at(DATA / "masses.json", "masses.json")
CHAT_SIM = _at(DATA / "chat_sim.json", "chat_sim.json")  # the chat simulator's fan lines
MASS_ARCHIVE = _at(DATA / "mass_archive.txt", "mass_archive.txt")
MMA_DB = DATA / "mma.db"          # one SQLite file: sales, PPV captions, fans (mmadb.py)
SHIFTLOG = _at(DATA / "shiftlog", "shiftlog")
SHIFTLOG_CHATS = SHIFTLOG / "chats"
TYPELOG = _at(DATA / "typelog", "typelog")
TYPELOG_MESSAGES = TYPELOG / "messages"
CORPUS = _at(AI / "corpus", "data/corpus")
AUTOWORD = _at(AI / "autoword", "data/autoword")
TESTFLOW = _at(AI / "testflow", "data/testflow")
LIVETRAINER = _at(AI / "livetrainer", "data/livetrainer")
OCR = _at(DATA / "ocr", "ocr")
USAGE = _at(DATA / "usage", "usage")
ACTIVITY = _at(DATA / "activity", "activity")
PPVLIB = _at(DATA / "ppvlib.json", "ppvlib.json")
SUGGEST_RATINGS = _at(AI / "suggest_ratings.jsonl", "data/suggest_ratings.jsonl")
SALES_TALLY = _at(DATA / "sales_tally.txt", "sales_tally.txt")

# ── cache: rebuilt on demand ─────────────────────────────────────────────────
OCR_SYNTH = _at(CACHE / "ocr_synth", "ocr/synth")           # ~250k practice pictures
WEBVIEW = CACHE / "webview"                                 # Edge storage for TestFlow, Live Trainer


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if isinstance(v, Path):
            print(f"{k:18} {'ok ' if v.exists() else '-- '} {v.relative_to(MMA_ROOT)}")
