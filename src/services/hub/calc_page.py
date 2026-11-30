"""
hub/calc_page.py — the payout calculator, in Python (was src/ui/payout_calc.ahk).

    result = input × fee × fee … × USD→EUR − subtract

Every number is a [Calculator] key in settings.cfg, edited on its card in
Settings ▸ Tools: Fees (comma separated multipliers, default 0.97, 0.97),
Subtract (EUR, default 150), UsdToEur (the last rate fetched, default 0.91) and
RateDate (the date of that rate; written here only).

The rate comes from api.frankfurter.dev (European Central Bank reference rates,
no key). It is fetched each time the window opens, in the background: the window
works at once with the saved rate and switches when the answer arrives. The
request is a fixed URL; nothing about the user is sent.

All the arithmetic is here, so there is one copy of it; the page only shows what
this returns. Proven equal to AHK by tools/test/calc_test.py.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mmapaths as UD   # noqa: E402
import mmaini           # noqa: E402

RATE_URL = "https://api.frankfurter.dev/v1/latest?base=USD&symbols=EUR"
_NUM = re.compile(r"-?(\d+\.?\d*|\.\d+)")


def num(s, fallback=None):
    """'1,234.50', '$1234.5', ' 1234 ' -> 1234.5. Commas are thousands separators."""
    s = re.sub(r"[\s$€,]", "", str(s).strip())
    if not _NUM.fullmatch(s):
        return fallback
    # AHK's Number(): an integer when there is no point, a float when there is
    return float(s) if "." in s else int(s)


def fmt(n) -> str:
    """A number the way AHK writes one in a string: 150, 0.97."""
    return str(n)


def money(n: float) -> str:
    """1234.5 -> '1,234.50'; negatives get a real minus sign."""
    return ("−" if n < 0 else "") + f"{abs(n):,.2f}"


def fees_of(raw: str) -> list:
    return [n for n in (num(p) for p in re.split(r"[,; ]", raw)) if n is not None]


def result(text: str, fees: list, rate: float, subtract) -> float | None:
    amount = num(text)
    if amount is None:
        return None
    v = amount
    for f in fees:
        v *= f
    return v * rate - subtract


def how_line(fees: list, rate: float, subtract) -> str:
    return "input" + "".join(" × " + fmt(f) for f in fees) + f" × {fmt(round(rate, 5))} − {fmt(subtract)}"


def parse_rate(body: str) -> tuple[float, str] | None:
    """(rate, yyyy-MM-dd) from frankfurter's answer, or None."""
    try:
        d = json.loads(body)
        rate = float(d["rates"]["EUR"])
    except (ValueError, KeyError, TypeError):
        return None
    if rate <= 0:
        return None
    day = d.get("date") if isinstance(d.get("date"), str) and re.fullmatch(r"[\d-]+", d["date"]) else ""
    return rate, day or dt.date.today().isoformat()


def fetch_rate(timeout: float = 5.0) -> tuple[float, str]:
    """Raises on any failure; the caller keeps the saved rate."""
    req = urllib.request.Request(RATE_URL, headers={"User-Agent": "MMA"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise OSError(f"HTTP {r.status}")
        got = parse_rate(r.read().decode("utf-8", "replace"))
    if got is None:
        raise ValueError("no EUR rate in the answer")
    return got


class CalcPage:
    def __init__(self, cfg: Path | None = None) -> None:
        self.cfg = cfg or UD.SETTINGS
        self.rate = self._num("UsdToEur", 0.91)
        saved = mmaini.read(self.cfg, "Calculator", "RateDate", "").strip()
        self.note = f"saved {saved}" if saved else "default"
        self._saved = self.note
        self.text = ""

    def _num(self, key: str, fallback):
        return num(mmaini.read(self.cfg, "Calculator", key, ""), fallback)

    def fees(self) -> list:
        return fees_of(mmaini.read(self.cfg, "Calculator", "Fees", "0.97, 0.97"))

    def subtract(self):
        return self._num("Subtract", 150)

    def value(self) -> float | None:
        return result(self.text, self.fees(), self.rate, self.subtract())

    def state(self) -> dict:
        r = self.value()
        return {"out": "—" if r is None else "€ " + money(r),
                "copy": "" if r is None else f"{r:.2f}",
                "how": how_line(self.fees(), self.rate, self.subtract()),
                "rate": f"USD→EUR {fmt(round(self.rate, 5))}  ({self.note})"}

    def fetching(self) -> None:
        self.note = self._saved + ", updating…"

    def got_rate(self, rate: float, day: str, save: bool = True) -> None:
        self.rate, self.note = rate, f"ECB {day}"
        if save:
            mmaini.write(self.cfg, "Calculator", "UsdToEur", fmt(rate))
            mmaini.write(self.cfg, "Calculator", "RateDate", day)

    def fetch_failed(self) -> None:
        self.note = self._saved + " — live rate unavailable"
