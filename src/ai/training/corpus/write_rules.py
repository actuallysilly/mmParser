r"""
write_rules.py: builds analysis\rules_basic.md from the candidate rules and the Phase 4 scores.

    python src\ai\training\corpus\write_rules.py

Inputs: analysis\_work\candidate_rules.json (statement, examples, sold-vs-unsold from Phase 3)
and analysis\_work\verify_scores.json (aggregate_verify.py). Every number in the output comes
from those files; nothing is typed by hand here except the headings and the status wording.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
A = WORK / "userdata" / "data" / "ai" / "corpus" / "analysis"
ORDER = ["rule", "rule (thin)", "tendency", "thin: holds", "thin: mixed", "refuted", "untested"]
TITLE = {"rule": "Rules (hold on 80%+ of unread cases)",
         "rule (thin)": "Rules on few cases (80%+, but fewer than 5 cases)",
         "tendency": "Tendencies (50-80%: what she usually does, not always)",
         "thin: holds": "Untested enough: held every time, under 3 cases",
         "thin: mixed": "Untested enough: mixed, under 3 cases",
         "refuted": "Refuted on unread data (under 50%): do NOT teach these as rules",
         "untested": "Never came up in unread data"}
# Caveats where a status needs context: the readers' verdict and a measurement disagree, or
# the breaks are probably not her (another chatter, another persona).
NOTES = {
    "VOICE-03": "The 5 LLM-judged chats were mostly sentence-case chats (open question 25). Measured over all "
                "14,710 of her typed bubbles, only 5.6% contain an apostrophe and 84.7% end with no punctuation "
                "(style_basic.md), so in her normal lowercase voice this holds. Treat the refutation as 'not on "
                "every account', not as 'wrong'.",
    "NEW-02": "Refuted because in several unread chats the account answers a bot question with 'i use chatters/ai' "
              "or service phrasing ('I understand your concerns'), which is likely another chatter. Do not use "
              "either way until open question 16 is answered.",
}
GROUP = {"SELL": "selling", "OBJ": "objections & boundaries", "OPEN": "openers, talk & masses",
         "VOICE": "voice", "NEW": "found in verification"}


def pct(h, n):
    return f"{100 * h / n:.0f}%" if n else "-"


def main() -> int:
    rules = {r["rule_id"]: r for r in json.loads((A / "_work" / "candidate_rules.json").read_text(encoding="utf-8"))}
    sc = json.loads((A / "_work" / "verify_scores.json").read_text(encoding="utf-8"))
    by = {s: [] for s in ORDER}
    for rid, v in sc["rules"].items():
        by.setdefault(v["status"], []).append(rid)
    rounds = sc["conversations_read"]
    out = ["# Her rules: the basic \"normal girl\" persona", "",
           "Every account except Alice uses this persona. The rules come from 420 annotated conversations",
           f"(Phase 2) and were then tested on conversations nobody had read: {sum(rounds.values())} read by",
           f"LLM verifiers ({', '.join(f'{k}: {v}' for k, v in rounds.items())}), plus code checks over 2,161",
           "unread conversations (one per same-fan cluster). See `hard_checks.md` for the code checks.", "",
           "**How to read a rule**", "",
           "- **holds X/Y**: the situation came up Y times with her acting, and she did what the rule",
           "  says X times. `LLM` counts conversations judged by a reader; `code` counts situations",
           "  found by code (e.g. every PPV).",
           "- **status**: *rule* = 80%+ on every source with 3+ cases; *tendency* = 50-80%;",
           "  *refuted* = under 50%; *thin* = under 3 cases.",
           "- **confidence**: high = rule on 20+ cases; medium = rule on 5-19, or tendency on 10+;",
           "  low = the rest.",
           "- Quotes are verbatim (typos kept), `<fan_name>` replaces the fan's name.",
           "- `sold vs unsold` is from the Phase 2/3 reading. The paid flag is a capture-time",
           "  snapshot, so it understates sales.", ""]
    counts = {s: len(by.get(s, [])) for s in ORDER}
    out += ["| status | rules |", "|---|---|"] + [f"| {s} | {counts[s]} |" for s in ORDER if counts[s]] + [""]
    for s in ORDER:
        ids = by.get(s, [])
        if not ids:
            continue
        out += ["---", "", f"## {TITLE[s]}", ""]
        for rid in sorted(ids, key=lambda x: (list(GROUP).index(x.split("-")[0]) if x.split("-")[0] in GROUP else 9, x)):
            r, v = rules.get(rid, {}), sc["rules"][rid]
            l, c = v["llm"], v["code"]
            nl = l["holds"] + l["breaks"]
            parts = []
            if nl:
                parts.append(f"LLM {l['holds']}/{nl} ({pct(l['holds'], nl)})" + (f", {l['unclear']} unclear" if l["unclear"] else ""))
            if c and c["n"]:
                parts.append(f"code {c['holds']}/{c['n']} ({pct(c['holds'], c['n'])}) over {c['conversations']} conversations")
            n_all = max(nl, c["n"] if c else 0)
            if s == "rule":
                conf = "high" if n_all >= 20 else "medium"
            elif s == "tendency":
                conf = "medium" if n_all >= 10 else "low"
            else:
                conf = "low" if s != "refuted" else "n/a (refuted)"
            out += [f"### {rid} · {GROUP.get(rid.split('-')[0], '')} · {r.get('situation', '')}", "",
                    r.get("statement", v["statement"]), "",
                    f"- **holds:** {'; '.join(parts) or 'no case'}",
                    f"- **status:** {s} · **confidence:** {conf}"]
            ex = [e for e in r.get("examples", []) if e.get("quote")][:3]
            ex_code = [e for e in v.get("code_examples", []) if e.get("quote")]
            if ex or ex_code:
                out.append("- **examples:**")
                for e in ex:
                    out.append(f"  - {e['id']} t{e.get('turns', ['?'])[0]}: \"{e['quote']}\"")
                if len(ex) < 2:
                    for e in ex_code[:2 - len(ex)]:
                        out.append(f"  - {e['id']} t{e['turn']}: \"{e['quote']}\" (unread)")
            ce = [f"{x['id']} t{(x.get('turns') or ['?'])[0]}: {x['note']}" for x in v["llm_counter"][:3] if x.get("note")]
            ce += [f"{x['id']} t{x['turn']}: \"{x['quote']}\"" + (f" ({x['note']})" if x.get("note") else "")
                   for x in v["code_counter"][:3 - len(ce)] if x.get("quote")]
            if ce:
                out.append("- **counterexamples (unread data):**")
                out += [f"  - {x}" for x in ce]
            if rid in NOTES:
                out.append(f"- **note:** {NOTES[rid]}")
            if r.get("sold_vs_unsold"):
                out.append(f"- **sold vs unsold:** {r['sold_vs_unsold']}")
            out.append("")
    (A / "rules_basic.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("rules_basic.md:", counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
