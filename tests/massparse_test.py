"""
massparse_test.py — the mass parser: Python must fill exactly the fields AHK fills
(src/core/mass_library/parser.ahk, run the way the Parse button runs it) for every paste.

The pastes: every mass in your archive (mass_archive.txt, read only; a copy goes
to a temp folder) plus made-up ones covering each rule of the format — keyword,
prefix and positional modes, `::branch` lines, bare `!mma` blocks, `---` fences,
`-- comments`, URLs, triple parse, too many groups / parts / branches.

Pastes with an f1.4-style line are not sent to AHK: its parser shows a tooltip
for those, and a test must not put anything on the screen. Python's warning for
them is checked on its own. Exit 1 on any failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/mass_library", "src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmapaths as UD    # noqa: E402
import massparse as P    # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


arch = UD.MASS_ARCHIVE
if not arch.exists():
    arch = ROOT.parent / "MMA" / "userdata" / "data" / "mass_archive.txt"
real = []
if arch.exists():
    for chunk in arch.read_text(encoding="utf-8-sig").split("===END==="):
        lines = chunk.strip(" \t\r\n").replace("\r\n", "\n").split("\n")
        if len(lines) >= 2 and re.match(r"\[(.+?)\]\s+\[(.+?)\]$", lines[0].strip(" \t")):
            real.append("\n".join(lines[1:]))

MADE_UP = [
    "",
    "just one line",
    "!mm hello there\nf1 one\nf2 two\nf3 three\nppv blurb\nppvfu1 a\nppvfu2 b",
    "!mm hi\n\nfirst\nsecond\nthird\nfourth\n\nf two\n\nf three\n\nf four (dropped)",
    "mm: opener\n\na1\n\nb1\nb2\n\nc1\n\nppv the caption\nmore caption\n\npf1\npf2\npf3\npf4",
    "!mma:\n\nparagraph one\n\nparagraph two\n---\nf1 after the fence\nf2 next",
    "!mma\n\nline\n::spicy wording\nnext",
    "!mm hey\nf1: one\nf1.5: one b\nf1.7 one c\nfu2 two\nf2.2 two b\nf3.3 three c\nppv: pay me",
    "!mm hey\nf1 one\n::alt other one\n::mexican mehico\n::german g1\n::german g2\n::german g3\n::german g4\nf2 two\n::mexican m2",
    "!mm x\n\nfollow up 1\n::alt alternative\n\nAnd tell me.. which curve\n\n::tits\nwould you mind?\n\n::ass\nmy personal throne",
    "!mm x\n::early marker before anything\n\nf one",
    "!mm x\n\n" + "\n".join(f"::b{i} w{i}" for i in range(1, 9)),
    "-- a comment\n--\n!mm real\n--sale ends tonight\n\none",
    "!mm: colon opener\n\nF1 one\nF1.5 one b\n\nF2 two\nppv: the caption",
    "!mm are my nips too big?\n\n--idk baby havent seen them\n\nyou should take a closer look\nwould u beg me?\n\n--yeeeess\n\n& while ur sucking\nwhat would be harder?\n\n--my cock babyy\n\nppv:\nim going to smother u\nand you wont disappoint right?",
    "!mm x\n\nhttps://example.com/link\nNote: keep this?\nhey:) smile",
    "!mm x\n\nppv caption line\n\n:: \n::\n\nafter",
    "!mm x\n\na\n\nb\n\nppv\ncap one\n\ncap two\n---\n\nf1x\nf2x",
    "!mm x\n\na\n---\nb\n-\nc\n--\nd",
    "Fan Response: something\n!mm the mass\n\nf1",
    "!mm one\nf1 a\n\n!mma two\nf1 b\n\n!mm three\n\nc1\n\n!mm four",
    "pre text\n!mm one\n\n!mm two",
    "!MMA: caps\n\nF1 upper\n\nPPV Upper\nx",
    "  !mm   spaced  \n\t\tf1\ttabbed\n",
    "!mm x\n\n::Mexican one\n::mexican two\n::MEXICAN three\n::mexican four",
    "!mm x\n\nf1 \u00a0nbsp start\n\n\u00a0\n\nemoji \U0001F600 line",
    "!mm x\r\nf1 crlf\r\nf2 crlf2\rloneCR",
    "!mm x\n\nppv: cap\n::spicy spicy cap\n::spicy more\n\nf1\nf2",
    "ppv first thing\n\nthen",
    "!mm x\nf1: a\nf1.4: skipped part",
    "!mm x\nf1 a\nf1.4 ignored in keyword mode",
    "f1 one\nf2 two",
    "!mm\n!mm second marker",
    # `bump` is a team tag dropped with the marker (Silly, 2026-12-12)
    "!mm (bump) also what do you like abt me?\n\nf1 one",
    "!mm bump also what do you like abt me?\nf1 one",
    "!MM: (Bump) hi\n\nfirst",
    "!mm hey (bump)\n\nfirst",
    "!mm (bump)\nline one\nline two\n---\n\nfu",
    "!mm u could bump into me\n\nfirst",
    "!mm (bump) one\n\na\n\n!mm bump two\n\nb",
]

cases = [c for c in real + MADE_UP]
def shows_tooltip(c: str) -> bool:
    """A line AHK would skip with a tooltip: a part number it has no field for."""
    return any(re.match(r"[Ff][Uu]?\s?\d+\.\d+", t, re.A) and P.fprefix_to_slot(t) == ""
               for t in (ln.strip(" \t") for ln in c.replace("\r", "\n").split("\n")))


ahk_cases = [c for c in cases if not shows_tooltip(c)]
print(f"{len(real)} archived masses + {len(MADE_UP)} made-up; {len(cases) - len(ahk_cases)} kept from AHK (tooltip)")

tmp = Path(tempfile.mkdtemp(prefix="mma_parse_"))
(tmp / "cases.json").write_text(json.dumps(ahk_cases, ensure_ascii=False), encoding="utf-8")
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/massparse_dump.ahk"),
                    str(tmp / "cases.json"), str(tmp / "out.json")], capture_output=True, timeout=300)
if p.returncode != 0 or not (tmp / "out.json").exists():
    check("AHK ran", False, p.stdout.decode("utf-8", "replace")[-400:])
    sys.exit(1)
ahk = json.loads((tmp / "out.json").read_text(encoding="utf-8"))

bad = []
for i, (raw, want) in enumerate(zip(ahk_cases, ahk)):
    got = [rec for rec, _ in P.parse(raw)]
    if got != want:
        if len(got) != len(want):
            bad.append((i, f"{len(want)} vs {len(got)} masses"))
            continue
        for j, (a, b) in enumerate(zip(want, got)):
            for f in a:
                if a[f] != b.get(f):
                    bad.append((i, f"mass {j + 1} field {f}: AHK {a[f]!r:.70} vs {b.get(f)!r:.70}"))
                    break
            else:
                continue
            break
nreal = sum(1 for c in ahk_cases if c in real)
check(f"{nreal} archived masses parse the same", not [b for b in bad if ahk_cases[b[0]] in real],
      "; ".join(f"#{i}: {d}" for i, d in bad if ahk_cases[i] in real)[:600])
check(f"{len(ahk_cases) - nreal} made-up pastes parse the same", not [b for b in bad if ahk_cases[b[0]] not in real],
      "; ".join(f"#{i} {ahk_cases[i][:30]!r}: {d}" for i, d in bad if ahk_cases[i] not in real)[:900])

# The Parse button's own path: mass/parse_py.ahk -> pythonw massparse.py -> boxes.
# Same cases, and the boxes must match what the AHK parser filled.
(tmp / "door").mkdir()
p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/parse_door_dump.ahk"),
                    str(tmp / "cases.json"), str(tmp / "door.json"), str(tmp / "door")],
                   capture_output=True, timeout=900)
door = json.loads((tmp / "door.json").read_text(encoding="utf-8")) if (tmp / "door.json").exists() else None
if door is None:
    check("the Parse button's Python path ran", False, p.stdout.decode("utf-8", "replace")[-400:])
else:
    diff = [i for i, (a, b) in enumerate(zip(ahk, door)) if a != b]
    check(f"the Parse button's Python path fills the same boxes ({len(door)} pastes)",
          len(door) == len(ahk) and not diff, f"{len(diff)} differ, first #{diff[:5]}")

# the tooltip case, Python only
rec, warn = P.parse("!mm x\nf1: a\nf1.4: skipped part")[0]
check("an f1.4 line is skipped with a warning", rec["fu1"] == "a" and any("SKIPPED" in w for w in warn))
check("escaping round-trips", P.unesc_q(P.esc_q('a "b"; c `d`')) == 'a "b"; c `d`')

import shutil  # noqa: E402
shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
