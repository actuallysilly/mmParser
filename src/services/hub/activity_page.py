"""
hub/activity_page.py — the Activity chart's numbers, in Python.

The port of src/activity/record.ahk's reading side (ACT_ReadDay, ACT_RecentDays,
ACT_Report) and of activity_window.ahk's two commands. The page,
src/ui/webview/activity.html, is the same one the AHK window shows; hub.pyw
hosts it with --page activity.

The tracker (tracker.ahk) still WRITES the files — one line per counter per
minute, `minute,counter,value`, one file per writing process per day:

    userdata\\data\\activity\\2026-08-06.tracker.csv

A counter named max.<x> merges by taking the larger value; every other one is
summed. Nothing here ever holds text: the files have no field it could be in.
Proven equal to AHK by tools/test/activity_test.py.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mmapaths as UD   # noqa: E402
import mmaini           # noqa: E402

ACT_DIR = UD.ACTIVITY
# The page indexes the compact rows by position: never insert in the middle.
FIELDS = ["keys", "chars", "bksp", "mouse", "active", "max.gap"]
RANGES = (7, 30, 90)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _num(s: str):
    s = s.strip()
    try:
        return int(s)
    except ValueError:
        return float(s)          # ValueError again for junk: the caller skips the line


def _merge(into: dict, name: str, val) -> None:
    if name not in into:
        into[name] = val
    elif name.startswith("max."):
        if val > into[name]:
            into[name] = val
    else:
        into[name] += val


def read_day(ymd: str, folder: Path | None = None) -> dict[int, dict]:
    """minute of day -> {counter: value}, merged across every file for that day."""
    folder = folder or ACT_DIR
    out: dict[int, dict] = {}
    if not folder.is_dir():
        return out
    for f in sorted(folder.glob(ymd + ".*.csv")):
        try:
            text = f.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            p = line.split(",")
            if len(p) < 3:
                continue                       # a torn final line from a crash
            try:
                minute, val = int(_num(p[0])), _num(p[2])
            except ValueError:
                continue
            _merge(out.setdefault(minute, {}), p[1], val)
    return out


def recent_days(n: int, today: dt.date | None = None) -> list[str]:
    """The last n dates, oldest first, as yyyy-MM-dd."""
    today = today or dt.date.today()
    return [(today - dt.timedelta(days=n - i)).isoformat() for i in range(1, n + 1)]


def _row(slot: dict) -> list:
    return [slot.get(name, 0) for name in FIELDS]


def report(focus: str, days: int, folder: Path | None = None, today: dt.date | None = None) -> dict:
    """The whole payload the page's window.mma.load() takes (see ACT_Report)."""
    today_rows = [[m] + _row(s) for m, s in sorted(read_day(focus, folder).items())]
    hour_rows = []
    for ymd in recent_days(days, today):
        buckets: dict[int, dict] = {}
        for minute, slot in read_day(ymd, folder).items():
            into = buckets.setdefault(minute // 60, {})
            for name, val in slot.items():
                _merge(into, name, val)
        hour_rows += [[ymd, h] + _row(s) for h, s in sorted(buckets.items())]
    return {"fields": FIELDS, "focus": focus, "days": days, "today": today_rows,
            "hours": hour_rows, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}


def theme_dark() -> bool | None:
    """True/False for the page's mma.theme(); None on classic, which follows Windows."""
    t = (mmaini.read(UD.SETTINGS, "Settings", "Theme", "pink") or "pink").strip().lower()
    return None if t == "classic" else t == "dark"


class ActivityPage:
    """What the window is showing: one day in focus, and a 7/30/90-day range."""

    def __init__(self) -> None:
        self.focus = dt.date.today().isoformat()
        try:
            d = int(mmaini.read(UD.SETTINGS, "Activity", "Range", "30"))
        except ValueError:
            d = 30
        self.days = d if d in RANGES else 30

    def payload(self) -> dict:
        return report(self.focus, self.days)

    def set_focus(self, day) -> bool:
        """The day is checked against the shape a date has: it lands in a file glob."""
        if not isinstance(day, str) or not DATE.match(day):
            return False
        self.focus = day
        return True

    def set_range(self, days, save: bool = True) -> bool:
        try:
            n = int(days)
        except (TypeError, ValueError):
            return False
        if n not in RANGES:
            return False
        self.days = n
        if save:
            mmaini.write(UD.SETTINGS, "Activity", "Range", str(n))
        return True
