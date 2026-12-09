"""
nextfu_replay.py — would the Next follow-up key have sent what you sent?

Replays your REAL chats (D:\\FanData fan files) through the key's real decision
code. For every follow-up you actually sent from a known mass (masses.json + the
mass archive), it takes the messages of yours that were on screen just before
(the last --visible model bubbles: the Screen Map hands the key only YOUR
bubbles), asks the AHK functions in src/core/hotkeys_and_sending/follow_ups/next_fu.ahk what they would send,
and compares that with what you sent.

    agree   = it would have sent exactly that follow-up
    refuse  = it would have sent nothing (the safe miss: a tooltip, you press f2)
    differ  = it would have sent a DIFFERENT follow-up (the unsafe miss)
    unknown = it refused, but the fan file starts AFTER the mass, so what your
              screen showed at the time can't be rebuilt (not counted against it)

Read-only on your data. The AHK half is nextfu_replay.ahk; this script writes the
cases to a temp file, runs it, and prints the tally.

    python tests/nextfu_replay.py [--visible 8] [--show 5]
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/mass_library",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import massarchive as MA  # noqa: E402
import massparse as MP  # noqa: E402

LIVE = Path(os.environ.get("MMA_LIVE", r"D:\Software\Dev\Chatting\MMA"))
FANDATA = Path(os.environ.get("MMA_FANDATA", r"D:\FanData"))
AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
FIELDS = ["mass"] + [f"fu{g}{s}" for g in (1, 2, 3) for s in ("", "_5", "_7")]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def needles(part: str, L=24, minlen=12) -> list[str]:
    """NFU_Needles, for TAGGING which mass a sent message came from (the decision
    itself is made by the AHK code, not by this)."""
    n = norm(part)
    if len(n) < minlen:
        return []
    if len(n) <= L:
        return [n]
    mid = (len(n) - L) // 2
    return list({n[:L], n[mid:mid + L], n[-L:]})


def pool() -> list[dict]:
    """Every mass we know the text of: today's masses.json, then the archive."""
    out, seen = [], set()

    def add(rec):
        k = norm(rec.get("mass", ""))[:60]
        fus = [rec.get(f, "") for f in FIELDS[1:]]
        if not any(norm(f) for f in fus) or not k or k in seen:
            return
        seen.add(k)
        out.append({f: (rec.get(f) or "").replace("\t", " ").replace("\n", " ") for f in FIELDS})

    cur = json.loads((LIVE / "userdata" / "data" / "masses.json").read_text(encoding="utf-8"))
    for m in cur.get("models", []):
        for rec in m.get("masses", []):
            add(rec)
    arch = LIVE / "userdata" / "data" / "mass_archive.txt"
    if arch.exists():
        for e in MA.read_entries(arch):
            for rec, _w in MP.parse(e.get("content", "")):
                add(rec)
    return out


def tag_turns(turns, masses, index):
    """Each model turn -> {(mass id, group)} it matches (group 0 = the mass)."""
    tags = []
    for t in turns:
        n = norm(t.get("text"))
        hit = set()
        for nd, ids in index.items():
            if nd in n:
                hit |= ids
        tags.append(hit)
    return tags


def cases(visible: int):
    masses = pool()
    index: dict[str, set] = {}
    for i, m in enumerate(masses):
        for f in FIELDS:
            g = 0 if f == "mass" else int(f[2])
            for nd in needles(m[f]):
                index.setdefault(nd, set()).add((i, g))
    out = []
    for f in sorted(glob.glob(str(FANDATA / "*" / "*" / "fan.json"))):
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        turns = [t for t in d.get("turns", []) if t.get("who") == "model"]
        tags = tag_turns(turns, masses, index)
        prev_group = {}
        for i, hit in enumerate(tags):
            fus = {(mi, g) for mi, g in hit if g > 0}
            ids = {mi for mi, _ in fus}
            if len(ids) != 1:
                for mi, g in hit:
                    prev_group[mi] = g
                continue                    # not a follow-up, or ambiguous between masses
            mi = ids.pop()
            g = max(gg for m2, gg in fus if m2 == mi)
            if prev_group.get(mi) != g:     # the FIRST bubble of this group = one press
                shown = turns[max(0, i - visible):i]
                hay = " ".join(t.get("text", "") for t in shown)
                # Was the mass recorded anywhere above? If not, the recording began
                # after it: what the screen showed then is unknowable from here.
                mass_nd = needles(masses[mi]["mass"])
                before = norm(" ".join(t.get("text", "") for t in turns[:i]))
                recorded = (not mass_nd) or any(nd in before for nd in mass_nd) or                     any((mi, gg) in tags[j] for j in range(i) for gg in (1, 2, 3))
                out.append({"file": f, "turn": i, "mass": mi, "want": g, "recorded": recorded,
                            "hay": hay.replace("\t", " ").replace("\n", " ")})
            for m2, gg in hit:
                prev_group[m2] = gg
    return masses, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--visible", type=int, default=8)
    ap.add_argument("--show", type=int, default=5)
    a = ap.parse_args()
    masses, cs = cases(a.visible)
    if not cs:
        print("no follow-up sends found in the fan files")
        return 0
    with tempfile.TemporaryDirectory() as d:
        inp, outp = Path(d) / "cases.tsv", Path(d) / "out.tsv"
        with inp.open("w", encoding="utf-8") as fh:
            for c in cs:
                m = masses[c["mass"]]
                fh.write("\t".join([str(c["want"]), c["hay"]] + [m[f] for f in FIELDS]) + "\n")
        r = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests" / "nextfu_replay.ahk"),
                            str(inp), str(outp)], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0 or not outp.exists():
            print("AHK harness failed:", r.stdout, r.stderr)
            return 1
        got = outp.read_text(encoding="utf-8-sig").splitlines()   # FileAppend writes a BOM
    tally, examples = Counter(), {"refuse": [], "differ": [], "unknown": []}
    for c, line in zip(cs, got):
        res, why = (line.split("\t") + [""])[:2]
        kind = "agree" if res == str(c["want"]) else ("refuse" if res == "0" else "differ")
        if kind == "refuse" and not c["recorded"]:
            kind = "unknown"
        tally[kind] += 1
        if kind != "agree":
            examples[kind].append((c, res, why))
    n = len(cs)
    print(f"{n} real follow-up sends replayed ({a.visible} of your messages visible), "
          f"{len(masses)} known masses")
    for k in ("agree", "refuse", "differ", "unknown"):
        print(f"  {k:7s} {tally[k]:4d}  {100 * tally[k] / n:5.1f}%")
    known = n - tally["unknown"]
    if known:
        print(f"  of the {known} sends whose screen is known: {100 * tally['agree'] / known:.1f}% "
              f"agree, {100 * tally['refuse'] / known:.1f}% refuse, "
              f"{100 * tally['differ'] / known:.1f}% differ")
    for k in ("differ", "refuse"):
        for c, res, why in examples[k][:a.show]:
            print(f"  [{k}] wanted f{c['want']}, key -> {'f' + res if res != '0' else 'nothing'}"
                  f" ({why})  {Path(c['file']).parent.name} turn {c['turn']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
