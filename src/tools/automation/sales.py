"""
sales.py — your shift's sales, counted live from the purchase popups in mma.db.

Silly, 2026-12-04 ("Sales tab tool, currently sales tally"):

  1) calculate expected sales: add up the sales of a single chatter's shift,
     optionally skipping certain amounts (MPPV). Someone else may have answered
     a notification, and shift times are fixed: use that to our advantage.
  2) any sale over X (default 88) is one to thank ("send me a ❤️ for a
     discount tech").

So: every popup is already a row in mma.db (the chat reader writes it the moment
it rings). A sale counts as YOURS when it rang inside your shift window, which
is fixed; sales outside it belong to whoever was on. MPPV prices are set aside
per model, from the same [SalesTally] MppvN lists the old tally uses, so they
are set once. The old Purchases-page scroller (automation/sales_tally.py) stays
as the cross-check against Infloww's own number.

settings.cfg [Sales]:
    Shift      = 22:00-06:00    your fixed shift; empty = from your first typed
                                message today (typelog) until now
    ThankMin   = 88             sales at or above this are listed to thank

    python sales.py              print the summary
    python sales.py --json OUT   the same, for MMA's __sales tooltip
    python sales.py --test
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/data_harvesting/database", "src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmadb  # noqa: E402
import mmaini  # noqa: E402
import mmapaths as UD  # noqa: E402

THANK_MIN = "88"
_TYPED = re.compile(r"^(\d\d:\d\d:\d\d)\ttyped\t")


def setting(key: str, default: str = "") -> str:
    try:
        return mmaini.read(UD.SETTINGS, "Sales", key, default) or default
    except OSError:
        return default


def mppv_prices() -> dict[str, set]:
    """{account name (lower): {Decimal}} from [Settings] ModelN + [SalesTally] MppvN."""
    out = {}
    for i in range(1, 13):
        name = mmaini.read(UD.SETTINGS, "Settings", f"Model{i}", "").strip()
        raw = mmaini.read(UD.SETTINGS, "SalesTally", f"Mppv{i}", "")
        if name and raw:
            out[name.lower()] = {mmadb.money(p) for p in re.split(r"[,\s;|]+", raw) if mmadb.money(p)}
    return out


def first_typed_today(now: datetime, folder: Path = UD.TYPELOG_MESSAGES) -> float | None:
    """When you started typing today: the shift's start when no Shift is set."""
    f = folder / f"{now:%Y-%m-%d}.log"
    try:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = _TYPED.match(line)
            if m:
                h, mi, s = map(int, m[1].split(":"))
                return now.replace(hour=h, minute=mi, second=s, microsecond=0).timestamp()
    except OSError:
        pass
    return None


def window(now: datetime, shift: str, typed_start: float | None) -> tuple[float, float, str]:
    """(start, end, how) of the shift that contains, or last ended before, now."""
    m = re.fullmatch(r"\s*(\d{1,2}:\d\d)\s*-\s*(\d{1,2}:\d\d)\s*", shift or "")
    if m:
        for back in (0, 1):            # today's window, or last night's still running
            s, e = mmadb.shift_window(now - timedelta(days=back), m[1], m[2])
            if s <= now.timestamp() < e:
                return s, e, f"shift {m[1]}-{m[2]}"
        s, e = mmadb.shift_window(now, m[1], m[2])
        if s > now.timestamp():        # not started yet today: the last one
            s, e = mmadb.shift_window(now - timedelta(days=1), m[1], m[2])
        return s, e, f"shift {m[1]}-{m[2]}"
    start = typed_start or now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    how = "since your first message today" if typed_start else "today"
    return start - 300, now.timestamp() + 1, how


def summary(db, now: datetime | None = None, shift: str | None = None,
            thank_min: str | None = None, mppv: dict | None = None,
            typed_start: float | None = None) -> dict:
    now = now or datetime.now()
    shift = setting("Shift") if shift is None else shift
    thank = thank_min or setting("ThankMin", THANK_MIN)
    mppv = mppv_prices() if mppv is None else mppv
    if typed_start is None and not shift:
        typed_start = first_typed_today(now)
    start, end, how = window(now, shift, typed_start)
    end = min(end, now.timestamp() + 1)          # what has rung so far
    rows = mmadb.sales_between(db, start, end)["sales"]
    mine, aside = [], []
    for r in rows:
        skip = mppv.get((r["account"] or "").lower(), set())
        (aside if r["amount"] in skip else mine).append(r)
    total = sum((Decimal(r["amount"]) for r in mine), Decimal("0.00"))
    per = {}
    for r in mine:
        k = r["account"] or "?"
        per[k] = per.get(k, Decimal("0.00")) + Decimal(r["amount"])
    floor = Decimal(mmadb.money(thank) or THANK_MIN)
    return {
        "from": start, "to": min(end, now.timestamp()), "how": how,
        "count": len(mine), "total": str(total),
        "per_model": {k: str(v) for k, v in sorted(per.items(), key=lambda kv: -kv[1])},
        "mppv_count": len(aside), "mppv_total": str(sum((Decimal(r["amount"]) for r in aside), Decimal("0.00"))),
        "thank_min": str(floor),
        "thank": [{"fan": r["fan_name"] or "?", "amount": r["amount"], "account": r["account"] or "",
                   "at": r["at"]} for r in mine if Decimal(r["amount"]) >= floor],
    }


def text(s: dict) -> str:
    t = lambda e: datetime.fromtimestamp(e).strftime("%H:%M")   # noqa: E731
    lines = [f"Sales {t(s['from'])}-{t(s['to'])} ({s['how']}): {s['count']} = ${s['total']}"]
    if s["per_model"]:
        lines.append("   " + "   ".join(f"{k} ${v}" for k, v in s["per_model"].items()))
    if s["mppv_count"]:
        lines.append(f"MPPV set aside: {s['mppv_count']} = ${s['mppv_total']}")
    if s["thank"]:
        lines.append(f"Thank (${s['thank_min']}+): " + ", ".join(
            f"{x['fan']} ${x['amount']}" + (f" ({x['account']})" if x["account"] else "") for x in s["thank"]))
    return "\n".join(lines)


def _test() -> int:
    import tempfile
    fails = 0

    def ok(name, got, want):
        nonlocal fails
        print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"got {got!r}")
        fails += got != want

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        db = mmadb.connect(Path(d) / "s.db")
        night = datetime(2026, 12, 4, 23, 0)
        sale = lambda h, m, amt, acct, fan="x": mmadb.record_sale(   # noqa: E731
            db, amt, fan, "", acct, at=(night.replace(hour=0) + timedelta(hours=h, minutes=m)).timestamp())
        sale(21, 30, "50.00", "AW")              # before the shift: someone else's
        sale(22, 10, "33.00", "AW")              # MPPV price for AW
        sale(22, 40, "120.00", "AW", "Ryan")
        sale(23, 50, "20.00", "CIN")
        sale(27, 0, "15.00", "CIN")              # 03:00 next day, still in the shift
        mppv = {"aw": {"33.00"}}
        s = summary(db, now=night + timedelta(hours=5), shift="22:00-06:00", mppv=mppv, thank_min="88")
        ok("only the shift, MPPV aside", (s["count"], s["total"], s["mppv_total"]), (3, "155.00", "33.00"))
        ok("per model, biggest first", list(s["per_model"].items()), [("AW", "120.00"), ("CIN", "35.00")])
        ok("thank list", [(x["fan"], x["amount"]) for x in s["thank"]], [("Ryan", "120.00")])
        early = datetime(2026, 12, 5, 2, 0)
        s2 = summary(db, now=early, shift="22:00-06:00", mppv=mppv)
        ok("after midnight: last night's shift", s2["count"], 2)
        start = (night.replace(hour=22, minute=0)).timestamp()
        s3 = summary(db, now=night, shift="", mppv={}, typed_start=start)
        ok("no Shift set: since the first typed message", s3["count"], 2)
        ok("text has the total", "155.00" in text(s), True)
        db.close()
    return 1 if fails else 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="your shift's sales")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--shift", help="override [Sales] Shift, e.g. 22:00-06:00")
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    s = summary(mmadb.connect(), shift=a.shift)
    s["text"] = text(s)
    if a.json:
        tmp = Path(a.json + ".tmp")
        tmp.write_text(json.dumps(s), encoding="utf-8")
        tmp.replace(a.json)
    else:
        print(s["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
