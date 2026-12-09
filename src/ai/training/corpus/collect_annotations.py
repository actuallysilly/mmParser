r"""
collect_annotations.py: Phase 3 input. Gathers the readers' annotations.

    python src\ai\training\corpus\collect_annotations.py

Reads   userdata\data\ai\corpus\annotations\batch_*.jsonl and sample\plan.json
Writes  userdata\data\ai\corpus\analysis\situation_index.jsonl   id -> segments + outcome
        userdata\data\ai\corpus\analysis\_work\rules_by_situation.md   every candidate rule, grouped
        userdata\data\ai\corpus\analysis\_work\causes.md               outcome causes, paid vs not
        userdata\data\ai\corpus\analysis\_work\voice.md                every voice trait
Prints coverage: sampled ids with no annotation, duplicates, ids that were not sampled.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"


def load() -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    for f in sorted((CORPUS / "annotations").glob("batch_*.jsonl")):
        for n, line in enumerate(f.open(encoding="utf-8"), 1):
            if not line.strip():
                continue
            try:
                a = json.loads(line)
                a["_batch"] = f.stem
                rows.append(a)
            except json.JSONDecodeError as e:
                errors.append(f"{f.name}:{n}: {e}")
    return rows, errors


def main() -> int:
    plan = json.loads((CORPUS / "sample" / "plan.json").read_text(encoding="utf-8"))
    meta = {d["id"]: d for d in plan["picked"]}
    rows, errors = load()
    ids = Counter(a.get("id") for a in rows)
    missing = sorted(set(meta) - set(ids))
    extra = sorted(set(ids) - set(meta))
    dup = sorted(i for i, c in ids.items() if c > 1)
    print(f"annotations {len(rows)}  sampled {len(meta)}  missing {len(missing)}  "
          f"duplicates {len(dup)}  not-sampled {len(extra)}  parse errors {len(errors)}")
    for e in errors:
        print("  ", e)
    if extra:
        print("  not sampled:", extra[:20])

    out = CORPUS / "analysis"
    (out / "_work").mkdir(parents=True, exist_ok=True)
    seen = set()
    with (out / "situation_index.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for a in rows:
            if a.get("id") in seen or a.get("id") not in meta:
                continue
            seen.add(a["id"])
            m = meta[a["id"]]
            fh.write(json.dumps({
                "id": a["id"], "outcome": m["outcome"], "length": m["length"], "tags": m["tags"],
                "who_drove_it": (a.get("outcome") or {}).get("who_drove_it"),
                "segments": [{"type": s.get("type"), "turns": s.get("turns"), "by": s.get("by"),
                              "src": s.get("src")} for s in a.get("segments", [])],
                "turning_points": [t.get("turn") for t in a.get("turning_points", [])],
            }, ensure_ascii=False) + "\n")

    by_sit: dict = defaultdict(list)
    for a in rows:
        oc = meta.get(a.get("id"), {}).get("outcome", "?")
        for r in a.get("candidate_rules", []):
            by_sit[r.get("situation") or "?"].append((oc, a["id"], r))
    with (out / "_work" / "rules_by_situation.md").open("w", encoding="utf-8") as fh:
        for sit, rs in sorted(by_sit.items(), key=lambda kv: -len(kv[1])):
            fh.write(f"\n## {sit} ({len(rs)})\n")
            for oc, cid, r in rs:
                fh.write(f"- [{oc}] {cid} {r.get('kind')}: {r.get('rule')} | \"{(r.get('quote') or '')[:140]}\"\n")

    with (out / "_work" / "causes.md").open("w", encoding="utf-8") as fh:
        for oc in ("paid", "unpaid", "noppv"):
            fh.write(f"\n## {oc}\n")
            for a in rows:
                m = meta.get(a.get("id"))
                if m and m["outcome"] == oc:
                    o = a.get("outcome") or {}
                    fh.write(f"- {a['id']} [{m['length']}; {','.join(m['tags'])}; drove={o.get('who_drove_it')}] "
                             f"{o.get('cause', '')}\n")

    with (out / "_work" / "voice.md").open("w", encoding="utf-8") as fh:
        for a in rows:
            for v in a.get("voice_traits", []):
                fh.write(f"- {a['id']}: {v}\n")
        fh.write("\n## mass notes\n")
        for a in rows:
            if a.get("mass_notes"):
                fh.write(f"- {a['id']}: {a['mass_notes']}\n")

    segs = Counter(s.get("type") for a in rows for s in a.get("segments", []))
    print("segments:", dict(segs.most_common()))
    print("rules:", sum(len(v) for v in by_sit.values()), "in", len(by_sit), "situations")
    return 1 if missing or errors else 0


if __name__ == "__main__":
    sys.exit(main())
