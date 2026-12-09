r"""
sample_conversations.py: Phase 1 of the corpus analysis. Picks the conversations
the readers annotate, keeps a holdout they never see, renders reading batches.

    python src\ai\training\corpus\sample_conversations.py           plan + batches
    python src\ai\training\corpus\sample_conversations.py --plan    print the plan only

Silly 2026-12-04: Alice is out; every other model is the "normal girl" (basic card);
use all data (unknown models and chats other chatters ran stay in).

Writes into userdata\data\ai\corpus\:
    sample\plan.json            strata, quotas, picked ids, holdout ids, tag counts
    sample\batches\batch_NN.txt  whole conversations, rendered for reading
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"
EXCLUDED = {"ALIW", "AW"}                 # Alice
HOLDOUT_PCT = 30                          # never read in Phase 2; Phase 4 verifies on it
TARGET = 420
BATCH_TURNS = 1100
BATCH_CONVS = 15
SEED = 20261204

REFUSAL = re.compile(
    r"\b(broke|can'?t afford|cant afford|no money|not now|maybe later|too (much|expensive|pricey)|"
    r"no thanks|not interested|pay ?day|next (week|month|paycheck)|can'?t buy|cant buy|"
    r"i'?m good|stop sending|too rich for|out of (money|cash)|tight on money|not (buying|paying)|"
    r"why (would|should) i pay|for free|rip ?off|scam)\b", re.I)


def holdout(cid: str) -> bool:
    return int(hashlib.sha1(cid.encode()).hexdigest(), 16) % 100 < HOLDOUT_PCT


def ts(t):
    return datetime.fromisoformat(t["ts"]) if t.get("ts") else None


def describe(r: dict) -> dict:
    turns = [t for t in r["turns"] if t["who"] != "gap"]
    me = [t for t in turns if t.get("chatter") == "me"]
    ppv = [t["ppv"] for t in turns if t.get("ppv")]
    outcome = "paid" if any(p.get("paid") for p in ppv) else ("unpaid" if ppv else "noppv")
    n = len(turns)
    length = "short" if n < 15 else ("medium" if n <= 60 else "long")
    tags = set()
    if any(t["who"] == "fan" and REFUSAL.search(t["text"]) for t in turns):
        tags.add("refusal")
    for a, b in zip(turns, turns[1:]):          # she writes after 3+ days of silence, he answers
        ta, tb = ts(a), ts(b)
        if ta and tb and b["who"] == "model" and b.get("chatter") == "me" and (tb - ta).days >= 3:
            i = turns.index(b)
            if any(x["who"] == "fan" for x in turns[i + 1:i + 6]):
                tags.add("revival")
                break
    if (r.get("spend_end") or 0) >= 500:
        tags.add("big_spender")
    if r.get("spend_start") == 0:
        tags.add("zero_spend_start")
        if outcome == "paid":
            tags.add("first_sale")
    if me and sum(t.get("chatter") == "other" for t in turns) > len(me):
        tags.add("mostly_other_chatter")
    return {"id": r["id"], "n": n, "me": len(me), "typed": sum(t["src"] == "typed" for t in me),
            "outcome": outcome, "length": length, "tags": sorted(tags), "model": r["persona"]}


def plan(rows: list[dict]) -> dict:
    rng = random.Random(SEED)
    eligible, excluded = [], Counter()
    for r in rows:
        if r["persona"] in EXCLUDED:
            excluded["alice"] += 1
            continue
        d = describe(r)
        if d["typed"] < 2:                     # little of her live voice: masses only, or others
            mass = any(t.get("chatter") == "me" and t["src"] == "pasted" for t in r["turns"])
            answered = any(t["who"] == "fan" for t in r["turns"])
            if not (mass and answered):
                excluded["no_live_voice_no_answered_mass"] += 1
                continue
            d["tags"] = sorted(set(d["tags"]) | {"mass_only"})
        d["holdout"] = holdout(r["id"])
        eligible.append(d)
    pool = [d for d in eligible if not d["holdout"]]
    strat = [d for d in pool if "mass_only" not in d["tags"]]
    cells = defaultdict(list)
    for d in strat:
        cells[(d["outcome"], d["length"])].append(d)
    picked: dict[str, dict] = {}
    why: dict[str, str] = {}
    # 1. rare situations first: up to 45 of each, longer chats preferred (more to read)
    rare_quota = {"mass_only": 30, "first_sale": 40, "revival": 45, "refusal": 45, "big_spender": 40, "zero_spend_start": 30}
    for tag, q in rare_quota.items():
        cand = [d for d in pool if tag in d["tags"] and d["id"] not in picked]
        rng.shuffle(cand)
        cand.sort(key=lambda d: d["length"] == "short")
        for d in cand[:q]:
            picked[d["id"]], why[d["id"]] = d, tag
    # 2. fill each outcome x length cell to its quota
    quota = {("paid", "short"): 15, ("paid", "medium"): 30, ("paid", "long"): 40,
             ("unpaid", "short"): 15, ("unpaid", "medium"): 30, ("unpaid", "long"): 35,
             ("noppv", "short"): 20, ("noppv", "medium"): 25, ("noppv", "long"): 20}
    for cell, q in quota.items():
        have = sum(1 for d in picked.values() if (d["outcome"], d["length"]) == cell)
        cand = [d for d in cells[cell] if d["id"] not in picked]
        rng.shuffle(cand)
        for d in cand[:max(0, q - have)]:
            picked[d["id"]], why[d["id"]] = d, "stratum"
    # 3. top up to TARGET at random
    rest = [d for d in strat if d["id"] not in picked]
    rng.shuffle(rest)
    for d in rest[:max(0, TARGET - len(picked))]:
        picked[d["id"]], why[d["id"]] = d, "random"
    grid = Counter((d["outcome"], d["length"]) for d in picked.values())
    return {
        "eligible": len(eligible), "excluded": dict(excluded),
        "holdout": sorted(d["id"] for d in eligible if d["holdout"]),
        "pool_size": len(pool),
        "pool_tags": dict(Counter(t for d in pool for t in d["tags"])),
        "pool_grid": {f"{o}/{l}": len(v) for (o, l), v in sorted(cells.items())},
        "picked": [dict(d, why=why[d["id"]]) for d in picked.values()],
        "picked_grid": {f"{o}/{l}": n for (o, l), n in sorted(grid.items())},
        "picked_tags": dict(Counter(t for d in picked.values() for t in d["tags"])),
        "picked_turns": sum(d["n"] for d in picked.values()),
    }


def render(r: dict) -> str:
    who = {"fan": "FAN"}
    lines = [f"=== CONVERSATION {r['id']} | spend_start={r.get('spend_start')} spend_end={r.get('spend_end')} "
             f"| shifts={len(r.get('shifts', []))} ==="]
    i = 0
    for t in r["turns"]:
        if t["who"] == "gap":
            lines.append("    ----- [gap: unread history] -----")
            continue
        if t["who"] == "model":
            ch = t.get("chatter", "unknown")
            tag = {"me": "ME", "other": "OTHER_CHATTER", "auto": "AUTO", "unknown": "MODEL?"}[ch]
            if ch == "me" or ch == "unknown":
                tag += f"/{t['src']}"
        else:
            tag = who["fan"]
        p = t.get("ppv")
        ppv = f" [PPV ${p['price']} {'PAID' if p.get('paid') else 'NOT PAID'}]" if p else ""
        text = t["text"].replace("\n", " / ")
        lines.append(f"{i:4d} {t['ts'][5:16]} {tag}{ppv}: {text}")
        i += 1
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args(argv)
    rows = [json.loads(l) for l in (CORPUS / "conversations.jsonl").open(encoding="utf-8")]
    p = plan(rows)
    summary = {k: v for k, v in p.items() if k not in ("holdout", "picked")}
    summary["holdout"] = len(p["holdout"])
    summary["picked"] = len(p["picked"])
    summary["picked_why"] = dict(Counter(d["why"] for d in p["picked"]))
    print(json.dumps(summary, indent=1))
    if a.plan:
        return 0
    out = CORPUS / "sample"
    (out / "batches").mkdir(parents=True, exist_ok=True)
    for f in (out / "batches").glob("batch_*.txt"):
        f.unlink()
    (out / "plan.json").write_text(json.dumps(p, indent=1), encoding="utf-8")
    by_id = {r["id"]: r for r in rows}
    picked = sorted(p["picked"], key=lambda d: -d["n"])
    batches: list[list[str]] = []
    sizes: list[int] = []
    for d in picked:                           # first fit: fill batches to ~BATCH_TURNS turns
        for k, s in enumerate(sizes):
            if s + d["n"] <= BATCH_TURNS and len(batches[k]) < BATCH_CONVS:
                batches[k].append(d["id"])
                sizes[k] += d["n"]
                break
        else:
            batches.append([d["id"]])
            sizes.append(d["n"])
    for k, ids in enumerate(batches, 1):
        txt = "\n\n".join(render(by_id[c]) for c in ids)
        (out / "batches" / f"batch_{k:02d}.txt").write_text(txt + "\n", encoding="utf-8")
    print(f"{len(batches)} batches, turns per batch: {sorted(sizes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
