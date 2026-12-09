r"""
verify_sample.py: Phase 4 input. Picks unseen holdout conversations and renders them.

    python src\ai\training\corpus\verify_sample.py [--n 165] [--round 1]

Holdout = plan.json's holdout ids, minus any whose same-fan cluster holds a conversation
read in Phase 2, one conversation per cluster. Rounds draw without replacement, so a
second round (to check that new batches stop producing new rules) reads fresh chats.
Writes sample\verify\round_<r>\batch_NN.txt and sample\verify\round_<r>\ids.json.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sample_conversations import BATCH_CONVS, BATCH_TURNS, CORPUS, describe, render  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=165)
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args(argv)
    rows = {json.loads(l)["id"]: json.loads(l) for l in (CORPUS / "conversations.jsonl").open(encoding="utf-8")}
    plan = json.loads((CORPUS / "sample" / "plan.json").read_text(encoding="utf-8"))
    read = {rows[d["id"]]["cluster"] for d in plan["picked"]}
    used = set()
    vdir = CORPUS / "sample" / "verify"
    for f in vdir.glob("round_*/ids.json"):
        used |= set(json.loads(f.read_text(encoding="utf-8")))
    pool, clusters = [], set()
    for cid in plan["holdout"]:
        r = rows[cid]
        if r["cluster"] in read or r["cluster"] in clusters or cid in used:
            continue
        clusters.add(r["cluster"])
        pool.append(describe(r))
    rng = random.Random(1000 + a.round)
    cells = defaultdict(list)
    for d in pool:
        cells[(d["outcome"], d["length"])].append(d)
    for v in cells.values():
        rng.shuffle(v)
    picked = []
    while len(picked) < a.n and any(cells.values()):      # round-robin over cells: balanced
        for k in sorted(cells):
            if cells[k] and len(picked) < a.n:
                picked.append(cells[k].pop())
    out = vdir / f"round_{a.round}"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("batch_*.txt"):
        f.unlink()
    batches, sizes = [], []
    for d in sorted(picked, key=lambda d: -d["n"]):
        for k, s in enumerate(sizes):
            if s + d["n"] <= BATCH_TURNS and len(batches[k]) < BATCH_CONVS:
                batches[k].append(d["id"])
                sizes[k] += d["n"]
                break
        else:
            batches.append([d["id"]])
            sizes.append(d["n"])
    for k, ids in enumerate(batches, 1):
        (out / f"batch_{k:02d}.txt").write_text("\n\n".join(render(rows[c]) for c in ids) + "\n", encoding="utf-8")
    (out / "ids.json").write_text(json.dumps([d["id"] for d in picked]), encoding="utf-8")
    grid = defaultdict(int)
    for d in picked:
        grid[f"{d['outcome']}/{d['length']}"] += 1
    print(f"pool {len(pool)} unseen fans; picked {len(picked)} in {len(batches)} batches; {dict(sorted(grid.items()))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
