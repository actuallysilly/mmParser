r"""
aggregate_verify.py: Phase 4 scores. Merges the LLM verifiers' verdicts
(verify\round_*\batch_*.jsonl) with verify_code.json, per rule.

    python src\ai\training\corpus\aggregate_verify.py      writes analysis\_work\verify_scores.json

Per rule: llm holds/breaks/unclear over conversations, code holds/n over situations,
counterexamples (LLM notes + code quotes), and a status:
  rule       >= 80% on every source with n >= 5
  tendency   50-80% (worst source with n >= 3)
  thin       fewer than 3 cases on every source
  refuted    < 50%
  untested   no case
New rules from the verifiers are listed per round (saturation check).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"
A = CORPUS / "analysis" / "_work"


def status(rates):
    """rates: list of (holds, n)."""
    tested = [(h, n) for h, n in rates if n]
    if not tested:
        return "untested"
    solid = [(h, n) for h, n in tested if n >= 3]     # one LLM case must not overrule 14k code cases
    if not solid:
        h, n = sum(h for h, _ in tested), sum(n for _, n in tested)
        return "thin: holds" if h == n else "thin: mixed"
    worst = min(h / n for h, n in solid)
    total = sum(n for _, n in solid)
    if worst < 0.5:
        return "refuted"
    if worst < 0.8:
        return "tendency"
    return "rule" if total >= 5 else "rule (thin)"


def main() -> int:
    rules = json.loads((A / "candidate_rules.json").read_text(encoding="utf-8"))
    code = json.loads((A / "verify_code.json").read_text(encoding="utf-8"))["all_unread"]
    llm = defaultdict(lambda: {"holds": 0, "breaks": 0, "unclear": 0, "counter": []})
    new_rules, convs = defaultdict(list), defaultdict(int)
    for f in sorted((CORPUS / "verify").glob("round_*/batch_*.jsonl")):
        rnd = f.parent.name
        for line in f.open(encoding="utf-8"):
            if not line.strip():
                continue
            o = json.loads(line)
            convs[rnd] += 1
            for v in o.get("verdicts", []):
                e = llm[v["rule_id"]]
                k = v.get("verdict")
                if k in e:
                    e[k] += 1
                if k == "breaks" and len(e["counter"]) < 6:
                    e["counter"].append({"id": o["id"], "turns": v.get("turns"), "note": v.get("note", "")[:240]})
            for nr in o.get("new_rules", []):
                new_rules[rnd].append({"id": o["id"], **nr})
    out = {}
    for r in rules:
        rid = r["rule_id"]
        e = llm.get(rid, {"holds": 0, "breaks": 0, "unclear": 0, "counter": []})
        c = code.get(rid)
        rates = [(e["holds"], e["holds"] + e["breaks"])]
        if c:
            rates.append((c["holds"], c["n"]))
        out[rid] = {"statement": r["statement"], "kind": r.get("kind"), "situation": r.get("situation"),
                    "group": r.get("group"),
                    "llm": {k: e[k] for k in ("holds", "breaks", "unclear")},
                    "code": {"holds": c["holds"], "n": c["n"], "conversations": c["conversations"]} if c else None,
                    "status": status(rates),
                    "llm_counter": e["counter"], "code_counter": (c or {}).get("counterexamples", [])[:4],
                    "code_examples": (c or {}).get("examples", [])}
    res = {"conversations_read": dict(convs), "new_rules": dict(new_rules), "rules": out}
    (A / "verify_scores.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    cnt = defaultdict(int)
    for v in out.values():
        cnt[v["status"]] += 1
    print("conversations read:", dict(convs), "| statuses:", dict(cnt))
    print("new rules per round:", {k: len(v) for k, v in new_rules.items()})
    for rid, v in out.items():
        l, c = v["llm"], v["code"]
        print(f"{rid:9s} {v['status']:16s} llm {l['holds']}/{l['holds'] + l['breaks']} (?{l['unclear']})"
              + (f"  code {c['holds']}/{c['n']}" if c else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
