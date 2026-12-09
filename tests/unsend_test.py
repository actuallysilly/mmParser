"""
unsend_test.py — Unsend last, rebuilt on the Screen Map (2026-12-04), offline.

Runs the unsend flow's eyes (measure -> scale-1 -> kebabs -> last run) on saved
full-window captures. Nothing is clicked. The captures are live UI and stay local
(memory: mma-release-process), so they are read from the main checkout's
tools/ui-research and the test SKIPS when they are not there.

    python tests/unsend_test.py            exit 0 = all passed (or skipped)
"""
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/tools/automation",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "tools" / "automation"))
import automation as A  # noqa: E402

FRAMES = Path(os.environ.get("MMA_UI_RESEARCH", r"D:\Software\Dev\Chatting\MMA\tools\ui-research"))

# file -> (first line of the report, kebab count, last-run count). Counted by eye
# on the pictures: work_window_list has 7 of her messages, the last 3 after the
# fan's "Ill be around"; harvest_scrolled is the same chat scrolled, "wya" off-screen.
CASES = {
    "work_window_list.png": ("main window 3441x1381", 7, 3),
    "harvest_scrolled.png": ("fan window 3441x1381", 6, 2),
    "Whole UI.png":         ("main window 1920x1034", 3, 0),   # the old code said the same
}

passed = failed = 0


def ck(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print(f"FAIL {name}: got {got!r} want {want!r}")


if not FRAMES.exists():
    print(f"skipped: no captures at {FRAMES}")
    sys.exit(0)

for fname, (head, nk, nrun) in CASES.items():
    p = FRAMES / fname
    if not p.exists():
        print(f"skipped {fname}")
        continue
    rep = A.image_report(p)
    ck(f"{fname} window", rep[0].split(",")[0], head)
    ck(f"{fname} kebabs", sum(1 for l in rep[1:] if "kebab at" in l), nk)
    ck(f"{fname} last run", sum(1 for l in rep[1:] if "last run" in l), nrun)

# A popup dims the window: the Screen Map is unsure, so unsend must do nothing.
p = FRAMES / "name_modal.png"
if p.exists():
    rep = A.image_report(p)
    ck("popup open -> unsure", rep[0].startswith("unsure:"), True)

# Scale maths: a scale-1 point round-trips through a View to the same screen pixel.
v = A.View((100, 50, 3441, 1381), 1.367, (551, 185, 2504, 965))
ck("pane in scale-1", v.messages, (403, 135, 1832, 706))
ck("to_screen scales up", A.to_screen(v, 1000, 500), (100 + 1367, 50 + 684))
ck("plain rect unchanged", A.to_screen((10, 20, 1920, 1032), 5, 6), (15, 26))

print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
