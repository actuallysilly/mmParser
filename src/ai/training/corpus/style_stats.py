r"""
style_stats.py: measured numbers for the style sheet (her live voice only).

    python src\ai\training\corpus\style_stats.py      writes analysis\_work\style_stats.json and prints it

Counts ME/typed (+mixed) bubbles, Alice excluded, one conversation per same-fan cluster.
For contrast it measures OTHER_CHATTER bubbles and her pasted masses the same way.
"""
from __future__ import annotations

import json
import math
import re
import statistics as st
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"
EXCLUDED = {"ALIW", "AW"}
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿❤️]")
EMOTICON = re.compile(r"(<3+|[:;]-?[3pPdD)(]+|>[,.]<|>\.<|\^_?\^|:\*|xd+\b|-_-|T_T|uwu|owo)", re.I)
WORD = re.compile(r"[A-Za-z']+")
PAIRS = [("u", "you"), ("ur", "your"), ("im", "i'm"), ("dont", "don't"), ("cant", "can't"),
         ("thats", "that's"), ("ill", "i'll"), ("ive", "i've"), ("bc", "because"), ("bcs", "because"),
         ("rn", "right now"), ("pls", "please"), ("ppl", "people"), ("tho", "though"), ("ok", "okay")]
PET = ["baby", "babe", "bby", "daddy", "honey", "handsome", "love", "sweetie", "darling", "good boy",
       "puppy", "king", "cutie", "mister", "sir", "papi"]


def pct(n, d):
    return round(100 * n / d, 1) if d else None


def measure(bubbles: list[str]) -> dict:
    n = len(bubbles)
    words = [len(WORD.findall(b)) for b in bubbles]
    letters = [b for b in bubbles if re.search(r"[A-Za-z]", b)]
    toks = Counter(w.lower() for b in bubbles for w in WORD.findall(b))
    text_l = " ".join(bubbles).lower()
    ends = Counter()
    for b in bubbles:
        s = b.rstrip()
        e = s[-1:] if s else ""
        ends["?" if e == "?" else "!" if e == "!" else "." if e == "." and not s.endswith("..") else
             "..." if s.endswith("..") else "emoticon/emoji" if (EMOTICON.search(s[-4:]) or EMOJI.search(s[-2:])) else "none"] += 1
    pairs = {}
    for a, b in PAIRS:
        ca = len(re.findall(rf"(?<![a-z']){re.escape(a)}(?![a-z'])", text_l))
        cb = len(re.findall(rf"(?<![a-z']){re.escape(b)}(?![a-z'])", text_l))
        if ca + cb:
            pairs[f"{a} vs {b}"] = f"{pct(ca, ca + cb)}% {a} ({ca}/{ca + cb})"
    return {
        "bubbles": n,
        "words_per_bubble": {"median": st.median(words) if words else None,
                             "p75": sorted(words)[int(n * .75)] if n else None,
                             "p90": sorted(words)[int(n * .9)] if n else None,
                             "pct_1_to_3_words": pct(sum(1 <= w <= 3 for w in words), n),
                             "pct_over_15_words": pct(sum(w > 15 for w in words), n)},
        "casing": {"pct_all_lowercase": pct(sum(b == b.lower() for b in letters), len(letters)),
                   "pct_starts_capital": pct(sum(bool(re.match(r"\W*[A-Z]", b)) for b in letters), len(letters)),
                   "pct_with_ALLCAPS_word": pct(sum(bool(re.search(r"\b[A-Z]{3,}\b", b)) for b in letters), len(letters)),
                   "pct_bubble_ALLCAPS": pct(sum(b == b.upper() and len(re.findall('[A-Z]', b)) >= 4 for b in letters), len(letters)),
                   "capital_I_vs_i": f"{toks.get('I', 0)}", },
        "lowercase_i_pct": pct(len(re.findall(r"(?<![A-Za-z'])i(?![A-Za-z])", " ".join(bubbles))),
                               len(re.findall(r"(?<![A-Za-z'])[iI](?![A-Za-z])", " ".join(bubbles)))),
        "end_of_bubble": {k: pct(v, n) for k, v in ends.most_common()},
        "pct_question": pct(sum("?" in b for b in bubbles), n),
        "pct_with_emoji": pct(sum(bool(EMOJI.search(b)) for b in bubbles), n),
        "pct_with_emoticon": pct(sum(bool(EMOTICON.search(b)) for b in bubbles), n),
        "top_emoticons": Counter(m.group(0).lower() for b in bubbles for m in EMOTICON.finditer(b)).most_common(15),
        "top_emoji": Counter(m.group(0) for b in bubbles for m in EMOJI.finditer(b)).most_common(10),
        "pct_stretched_word": pct(sum(bool(re.search(r"([a-z])\1\1", b.lower())) for b in bubbles), n),
        "pct_with_apostrophe": pct(sum("'" in b or "’" in b for b in bubbles), n),
        "pct_with_comma": pct(sum("," in b for b in bubbles), n),
        "laughs": dict(Counter(m.group(0).lower()[:6] for b in bubbles
                               for m in re.finditer(r"\b(ha(ha)+h*|hah+a*|lol+|lmao+|lmfao|hehe+|hihi+)\b", b, re.I)).most_common(8)),
        "spellings": pairs,
        "pet_names_per_1000_bubbles": {p: round(1000 * len(re.findall(rf"\b{p}\b", text_l)) / n, 1)
                                       for p in PET if n and re.search(rf"\b{p}\b", text_l)},
    }


def main() -> int:
    rows = [json.loads(l) for l in (CORPUS / "conversations.jsonl").open(encoding="utf-8")]
    seen, mine, other, pasted = set(), [], [], []
    bursts, latency = [], []
    fan_words = Counter()
    for r in rows:
        if r["persona"] in EXCLUDED or r.get("cluster", r["id"]) in seen:
            continue
        seen.add(r.get("cluster", r["id"]))
        run, last_fan = 0, None
        for t in r["turns"]:
            if t["who"] == "gap" or t["text"].startswith("["):
                run, last_fan = 0, None
                continue
            if t["who"] == "fan":
                if run:
                    bursts.append(run)
                run = 0
                last_fan = datetime.fromisoformat(t["ts"])
                fan_words.update(w.lower() for w in WORD.findall(t["text"]))
                continue
            ch, src = t.get("chatter"), t.get("src")
            if ch == "me" and src in ("typed", "mixed"):
                mine.append(t["text"])
                run += 1
                if last_fan is not None:
                    d = (datetime.fromisoformat(t["ts"]) - last_fan).total_seconds() / 60
                    if 0 <= d < 180:
                        latency.append(d)
                    last_fan = None
            elif ch == "me" and src == "pasted":
                pasted.append(t["text"])
            elif ch == "other":
                other.append(t["text"])
        if run:
            bursts.append(run)
    my_words = Counter(w.lower() for b in mine for w in WORD.findall(b))
    tot_m, tot_f = sum(my_words.values()), sum(fan_words.values())

    def logodds(w):
        a, b = my_words[w] + 1, fan_words[w] + 1
        return math.log(a / (tot_m + len(my_words))) - math.log(b / (tot_f + len(fan_words)))
    signature = sorted((w for w, c in my_words.items() if c >= 40), key=logodds, reverse=True)[:60]
    bigr = Counter()
    for b in mine:
        ws = [w.lower() for w in WORD.findall(b)]
        bigr.update(" ".join(ws[i:i + 2]) for i in range(len(ws) - 1))
        if 1 <= len(ws) <= 4:
            bigr.update(["<whole> " + " ".join(ws)])
    out = {
        "scope": f"{len(seen)} fans (one conversation per same-fan cluster, Alice excluded)",
        "me_typed": measure(mine),
        "burst_size_between_fan_turns": {"median": st.median(bursts), "mean": round(st.mean(bursts), 2),
                                         "dist": {k: pct(v, len(bursts)) for k, v in sorted(Counter(min(b, 6) for b in bursts).items())}},
        "reply_latency_minutes": {"median": round(st.median(latency), 1),
                                  "p25": round(sorted(latency)[len(latency) // 4], 1),
                                  "p75": round(sorted(latency)[3 * len(latency) // 4], 1), "n": len(latency)},
        "signature_words_vs_fans": signature,
        "top_whole_short_bubbles": [(k[8:], c) for k, c in bigr.most_common(400) if k.startswith("<whole>")][:50],
        "top_bigrams": [(k, c) for k, c in bigr.most_common(80) if not k.startswith("<whole>")][:50],
        "contrast_other_chatters": measure(other),
        "contrast_her_pasted": measure(pasted),
    }
    (CORPUS / "analysis" / "_work").mkdir(parents=True, exist_ok=True)
    (CORPUS / "analysis" / "_work" / "style_stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=True, indent=1)[:12000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
