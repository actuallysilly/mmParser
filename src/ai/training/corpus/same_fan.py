r"""
same_fan.py: marks conversations that are the same fan exported twice.

    python src\ai\training\corpus\same_fan.py

The exporter joins a shiftlog chat to a FanData fan only. Two shiftlog files of one
fan from before FanData (his display name changed: "Brandon" / "Brandon_u23961196")
stay two conversations, and so does a chat whose garbled handle exists under two
accounts. Re-exporting would renumber every fan and orphan the annotations, so this
step only LABELS them: conversations that share 3+ distinctive fan lines (lines at most
three conversations have) form one cluster.

Adds to each row of conversations.jsonl:
    "cluster": "fan_0014"      the cluster's first id (its own id when alone)
    "same_fan": ["fan_1208"]   the other conversations in its cluster
Counts and the verification must use one conversation per cluster, and a holdout
conversation whose cluster holds an analysed one is not held out.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_conversations import norm  # noqa: E402

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"
MIN_SHARED = 3
MIN_LEN = 15


def main() -> int:
    path = CORPUS / "conversations.jsonl"
    rows = [json.loads(l) for l in path.open(encoding="utf-8")]
    owners: dict = defaultdict(set)
    for r in rows:
        for t in r["turns"]:
            if t["who"] == "fan":
                n = norm(t["text"])
                if len(n) >= MIN_LEN:
                    owners[n].add(r["id"])
    pairs = Counter()
    for s in owners.values():
        if 1 < len(s) <= 3:
            s = sorted(s)
            for i in range(len(s)):
                for j in range(i + 1, len(s)):
                    pairs[(s[i], s[j])] += 1
    parent = {r["id"]: r["id"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for (a, b), c in pairs.items():
        if c >= MIN_SHARED:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    groups: dict = defaultdict(list)
    for r in rows:
        groups[find(r["id"])].append(r["id"])
    for r in rows:
        g = groups[find(r["id"])]
        r["cluster"] = min(g)
        r["same_fan"] = [x for x in g if x != r["id"]]
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    multi = [g for g in groups.values() if len(g) > 1]
    print(f"conversations {len(rows)}  fans (clusters) {len(groups)}  "
          f"clusters with 2+ {len(multi)}  largest {max(map(len, multi), default=1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
