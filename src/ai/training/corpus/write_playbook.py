r"""
write_playbook.py: builds analysis\playbook.md from the three Phase 3 drafts and the Phase 4 scores.

    python src\ai\training\corpus\write_playbook.py

Inputs: analysis\_work\playbook_{SELL,OPEN,OBJ}.md (the drafts, written from the 420 annotated
chats) and analysis\_work\verify_scores.json (aggregate_verify.py). Every rule id in the text gets
its verified status in brackets, and the header lists what verification overturned, so the
drafts' claims are never read without the test result beside them. The drafts' own "Open
questions" sections are dropped: open_questions.md replaces them. Alice is out of scope.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
A = WORK / "userdata" / "data" / "ai" / "corpus" / "analysis"
PARTS = [("SELL", "Selling"), ("OPEN", "Openers, talk and masses"), ("OBJ", "Objections, cold fans, revival, closing")]
SHORT = {"rule": "rule", "rule (thin)": "rule, few cases", "tendency": "tendency", "thin: holds": "untested",
         "thin: mixed": "untested", "refuted": "REFUTED", "untested": "untested"}
# Alice (ALIW) is out of scope: the two places the drafts quote her
ALICE = [('"There\'s a ritual one must perform" (Alice), ', ""),
         ("**Casing by account** (OPEN-33): Alice (ALIW) is sentence case, 97% capitalised (\"Not really\", "
          "\"One and only, liked on my website\"). Every other account is lowercase (5-17% capitalised).",
          "**Casing** (OPEN-33): every account in scope is lowercase (5-17% of bubbles capitalised).")]
# claims in the drafts that the unread data overturned, by the draft's own wording
FIXES = [("Her PPVs whose preceding lines (back to the last fan turn) were all pasted: 12/52 paid (23%). With at "
          "least one typed line: 424/1,079 (39%).",
          "Her PPVs whose preceding lines (back to the last fan turn) were all pasted: 12/52 paid (23%). With at "
          "least one typed line: 424/1,079 (39%). **Not replicated:** on 2,161 unread conversations her live PPVs "
          "sold 33% with a typed lead-in and 35% without (OPEN-23).")]


def main() -> int:
    sc = json.loads((A / "_work" / "verify_scores.json").read_text(encoding="utf-8"))["rules"]
    cand = {r["rule_id"]: r for r in json.loads((A / "_work" / "candidate_rules.json").read_text(encoding="utf-8"))}

    def tag(m):
        rid = m.group(0)
        s = sc.get(rid, {}).get("status")
        return f"{rid} [{SHORT[s]}]" if s else rid

    body = []
    for part, (key, title) in enumerate(PARTS, 1):
        t = (A / "_work" / f"playbook_{key}.md").read_text(encoding="utf-8")
        t = re.split(r"\n## Open questions\b", t)[0].rstrip()
        t = re.sub(r"\A# [^\n]*\n", "", t)                      # the draft's own title
        t = re.sub(r"^#", "##", t, flags=re.M)                    # its sections sit one level down
        for old, new in ALICE + FIXES:
            t = t.replace(old, new)
        t = re.sub(r"Rules?(?: referenced as \S+)? (?:are )?in `synth_\w+\.json`[^.\n]*\.?",
                   "Rule ids carry their verified status; the full rules are in `rules_basic.md`.", t)
        t = re.sub(r"\b(?:SELL|OBJ|OPEN|VOICE)-\d\d\b", tag, t)
        body += ["---", "", f"# Part {part}: {title}", "", t, ""]
    assert "Alice" not in "\n".join(body) and "ALIW" not in "\n".join(body), "Alice left in the playbook"

    def lines(status):
        ids = sorted(r for r, v in sc.items() if v["status"] == status and not r.startswith("NEW"))
        out = []
        for r in ids:
            v = sc[r]
            l, c = v["llm"], v["code"]
            nl = l["holds"] + l["breaks"]
            ev = []
            if nl:
                ev.append(f"LLM {l['holds']}/{nl}")
            if c and c["n"]:
                ev.append(f"code {c['holds']}/{c['n']}")
            out.append(f"- **{r}** ({', '.join(ev)}): {cand.get(r, {}).get('statement', v['statement'])}")
        return out

    head = ["# Playbook: the basic \"normal girl\" persona", "",
            "How she handles each situation, in order, with the lines that sold and the ones that did not. "
            "Written from 420 annotated conversations, then every rule was tested on conversations nobody had "
            "read (see `rules_basic.md` for the scores). Every account except Alice.", "",
            "**How to read it**", "",
            "- A rule id is followed by its verified status: **[rule]** held on 80%+ of unread cases, "
            "**[tendency]** on 50-80%, **[REFUTED]** under 50% (do not teach it), **[untested]** too few cases.",
            "- \"Sold vs not sold\" comes from the annotated chats. The paid flag is a capture-time snapshot, "
            "so every sold % understates sales.",
            "- Quotes are verbatim, typos kept; `<fan_name>` replaces the fan's name.",
            "- Questions only you can answer are in `open_questions.md`; the measured voice is in `style_basic.md`.", "",
            "## What verification overturned", "",
            "These claims from the first reading did **not** hold on unread conversations. The text below still "
            "describes them where the drafts did, tagged [REFUTED]; this list is the correction.", ""]
    head += lines("refuted") + [""]
    head += ["## Habits, not rules (50-80%)", "", "She usually does these, not always. Teach them as tendencies.", ""]
    head += lines("tendency") + [""]
    head += ["## Found only in verification", "",
             "Moves the verifiers saw on unread chats that the first reading missed (NEW-xx, scored in `rules_basic.md`):", ""]
    head += [f"- **{r}** [{SHORT[v['status']]}]: {cand.get(r, {}).get('statement', v['statement'])}"
             for r, v in sorted(sc.items()) if r.startswith("NEW")] + [""]
    (A / "playbook.md").write_text("\n".join(head + body) + "\n", encoding="utf-8")
    print("playbook.md written:", sum(len(x) for x in head + body), "chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
