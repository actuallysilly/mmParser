"""
calc_test.py — the payout calculator: Python must compute and show exactly what
src/ui/payout_calc.ahk does, for awkward inputs and several fee settings.

The amounts (the EUR shown and the value copied) must be identical. The two grey
lines must hold the same numbers, but are compared by VALUE on purpose: AHK prints
a float with 17 digits (0.97 shows as 0.96999999999999997) and pads Round() (0.91
shows as 0.91000); the Python window prints 0.97 and 0.91.

Every settings file is a temp one; the live rate is never fetched (parse_rate is
fed saved answers). Exit 1 on any failure.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import mmaini            # noqa: E402
import calc_page as C    # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
fails = 0
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def nums(line: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", line.replace("− ", "- "))]


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


INPUTS = ["", "0", "100", "1234.5", "1,234.50", "$1234.5", " 1234 ", "€99", "-50", ".5", "5.",
          "007", "1e3", "abc", "12.3.4", "999999.99", "154.64", "1 000", "-", "0.005", "33.333"]
tmp = Path(tempfile.mkdtemp(prefix="mma_calc_"))
(tmp / "inputs.txt").write_text("\n".join(INPUTS), encoding="utf-8")

SETS = [("defaults", {}),
        ("one fee, subtract 0", {"Fees": "0.8", "Subtract": "0"}),
        ("semicolons and spaces", {"Fees": "0.97; 0.95  0.99", "Subtract": "150.5"}),
        ("junk fee and junk subtract", {"Fees": "0.97, x, 1", "Subtract": "lots"}),
        ("no fees", {"Fees": "", "Subtract": "-20"})]
for rate in (0.91, 0.86231, 1.0):
    for name, keys in SETS:
        cfg = tmp / "settings.cfg"
        cfg.write_bytes("\ufeff[Calculator]\r\n".encode("utf-16-le"))   # UTF-16, like the real one
        for k, v in keys.items():
            mmaini.write(cfg, "Calculator", k, v)
        out = tmp / "ahk.json"
        out.unlink(missing_ok=True)
        p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tools/test/calc_dump.ahk"), str(cfg),
                            str(tmp / "inputs.txt"), repr(rate), str(out)], capture_output=True, timeout=60)
        if p.returncode != 0 or not out.exists():
            check(f"{name} @ {rate}: AHK ran", False, p.stdout.decode("utf-8", "replace")[-300:])
            continue
        ahk = json.loads(out.read_text(encoding="utf-8-sig"))
        pg = C.CalcPage(cfg)
        pg.rate = rate
        bad = []
        for row in ahk["rows"]:
            pg.text = row["in"]
            st = pg.state()
            n = C.num(row["in"])
            same_n = (n is None) == (row["num"] == "") and (n is None or float(n) == float(row["num"]))
            if (st["out"], st["copy"]) != (row["out"], row["copy"]) or not same_n:
                bad.append(f"{row['in']!r}: AHK {row['out']}/{row['copy']}/{row['num']} vs {st['out']}/{st['copy']}")
        check(f"{name} @ {rate}: {len(ahk['rows'])} inputs", not bad, "; ".join(bad[:3]))
        check(f"{name} @ {rate}: the formula line", nums(st["how"]) == nums(ahk["how"]), f"{ahk['how']!r} vs {st['how']!r}")
        check(f"{name} @ {rate}: the rate line", nums(st["rate"].split("  (")[0]) == nums(ahk["rate"]), f"{ahk['rate']!r} vs {st['rate']!r}")

# the live rate's answer, and what the page says about it
ok = '{"amount":1.0,"base":"USD","date":"2026-11-28","rates":{"EUR":0.9467}}'
check("a good answer is read", C.parse_rate(ok) == (0.9467, "2026-11-28"))
check("a broken answer is refused", C.parse_rate("<html>") is None and C.parse_rate('{"rates":{"EUR":0}}') is None)
cfg = tmp / "settings.cfg"
pg = C.CalcPage(cfg)
pg.fetching()
check("while fetching it says so", "updating…" in pg.state()["rate"])
pg.got_rate(0.9467, "2026-11-28")
check("a fetched rate is used and saved",
      pg.state()["rate"].endswith("(ECB 2026-11-28)") and mmaini.read(cfg, "Calculator", "UsdToEur", "") == "0.9467"
      and C.CalcPage(cfg).state()["rate"].endswith("(saved 2026-11-28)"))
pg2 = C.CalcPage(cfg)
pg2.fetch_failed()
check("a failed fetch keeps the saved rate", pg2.rate == 0.9467 and "live rate unavailable" in pg2.state()["rate"])

import shutil  # noqa: E402
shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
