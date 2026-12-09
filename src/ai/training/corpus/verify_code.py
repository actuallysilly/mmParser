r"""
verify_code.py: Phase 4, the countable half. Tests the code-checkable candidate rules on
every conversation nobody read in Phase 2.

    python src\ai\training\corpus\verify_code.py            writes analysis\_work\verify_code.json

Scope: one conversation per same-fan cluster, Alice excluded, and no cluster that holds a
conversation read in Phase 2 (sample\plan.json "picked"). The holdout subset is reported
separately so it can be compared with the LLM verdicts.
Each check yields per-situation verdicts (holds / breaks); a rule's score is holds/(holds+breaks).
Turn numbers are the rendered batch numbering: i-th non-gap turn, from 0.
Rules about HER only look at chatter=me; "typed" = src typed or mixed.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
CORPUS = WORK / "userdata" / "data" / "ai" / "corpus"
EXCLUDED = {"ALIW", "AW"}
SESSION_GAP_H = 3
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
MAX_EXAMPLES = 6


def ts(t):
    try:
        return datetime.fromisoformat(t["ts"]) if t.get("ts") else None
    except ValueError:
        return None


def mins(a, b):
    ta, tb = ts(a), ts(b)
    return (tb - ta).total_seconds() / 60 if ta and tb else None


def is_me(t):
    return t["who"] == "model" and t.get("chatter") == "me"


def typed(t):
    return is_me(t) and t.get("src") in ("typed", "mixed")


def fan(t):
    return t["who"] == "fan"


def ppv(t):
    return t.get("ppv") if t["who"] == "model" else None


def text(t):
    return t["text"] if not t["text"].startswith("[") else ""


def words(s):
    return re.findall(r"[A-Za-z0-9']+", s)


def sessions(turns):
    """Split the non-gap turn list (index preserved) at a gap marker or 3h+ of silence."""
    out, cur, prev = [], [], None
    for i, t in turns:
        if t is None:
            if cur:
                out.append(cur)
            cur, prev = [], None
            continue
        if prev is not None:
            m = mins(prev, t)
            if m is not None and m >= SESSION_GAP_H * 60:
                out.append(cur)
                cur = []
        cur.append((i, t))
        prev = t
    if cur:
        out.append(cur)
    return out


class Tally:
    def __init__(self):
        self.r = defaultdict(lambda: {"holds": 0, "breaks": 0, "convs": set(), "break_convs": set(),
                                      "examples": [], "counter": [], "values": []})

    def add(self, rule, verdict, cid, i, quote="", note=""):
        e = self.r[rule]
        e[verdict] += 1
        e["convs"].add(cid)
        q = {"id": cid, "turn": i, "quote": quote[:160], **({"note": note} if note else {})}
        if verdict == "breaks":
            e["break_convs"].add(cid)
            if len(e["counter"]) < MAX_EXAMPLES and cid not in {c["id"] for c in e["counter"]}:
                e["counter"].append(q)
        elif len(e["examples"]) < 3 and cid not in {c["id"] for c in e["examples"]}:
            e["examples"].append(q)

    def value(self, rule, v):
        self.r[rule]["values"].append(v)

    def out(self):
        res = {}
        for k, e in sorted(self.r.items()):
            n = e["holds"] + e["breaks"]
            res[k] = {"holds": e["holds"], "n": n, "rate": round(e["holds"] / n, 3) if n else None,
                      "conversations": len(e["convs"]), "conversations_with_break": len(e["break_convs"]),
                      "examples": e["examples"], "counterexamples": e["counter"]}
            if e["values"]:
                v = sorted(e["values"])
                res[k]["values"] = {"n": len(v), "median": v[len(v) // 2], "p10": v[len(v) // 10], "p90": v[9 * len(v) // 10]}
        return res


ARCH = re.compile(r"\b(hard|stroking|stroke|jerk|jerking|touching|show me|yes|yess+|please|pls|surprise me|i want|send)\b", re.I)
THANKS = re.compile(r"\b(thank you|thanks|thank u|thx|ty|tysm)\b", re.I)
PRICE_TXT = re.compile(r"\$\s?\d|\b\d+ ?(dollars|bucks)\b|\bprice is\b", re.I)
HAGGLE = re.compile(r"\$|\b\d+\b|how much|price|expensive|discount|cheaper", re.I)
OFFPLAT = re.compile(r"\b(snap|snapchat|telegram|whatsapp|insta|instagram|discord|meet up|meetup|irl|in person|real life|how old)\b", re.I)
AGREE = re.compile(r"\b(yes|sure|maybe|someday|one day|ok|okay)\b", re.I)
GREET = re.compile(r"\b(hey+|hi+|hello|yo+|welcome|thank|thanks|tysm|ty|heyy+)\b", re.I)
NAMEQ = re.compile(r"(ur|your) (real |legit |actual )?name|what'?s ur name|whats ur name|is .{0,30} ur (real )?name|what should i call", re.I)
HRU = re.compile(r"how are (you|u)|\bhru\b|how have (you|u) been|how r u|how's your day|hows ur day", re.I)
APOLOGY = re.compile(r"\b(sorry|sry|srry|was busy|my bad|apologi)", re.I)
CANT_PAY = re.compile(r"(can'?t afford|cant afford|no money|i'?m broke|im broke|\bbroke\b|card (declined|isn'?t|isnt|not) ?(working)?|with (my )?(family|wife|kids)|just (came|finished|nutted)|just (want|wanna) (to )?(talk|chat))", re.I)
BOT_Q = re.compile(r"\b(bot|ai|chatter|robot|page manager|real person|is this (really )?(you|her))\b", re.I)
ADMIT = re.compile(r"\b(chatter|my team|a team|manager|agency|assistant|someone else (writes|types|answers))\b", re.I)
PET_NEVER = re.compile(r"\b(babe|baby|bb|hun|honey|handsome)\b", re.I)
VOICE_BLOCK = re.compile(r"(;(?![a-z0-9p3)(/\]])|—|–|\bxoxo\b|feel free to reach out|i understand your frustration|i hope this helps|i apologi[sz]e for)", re.I)
NEVER_ABBR = re.compile(r"\b(bc|cuz|thx|lmk|brb)\b", re.I)
LAUGH_NEVER = re.compile(r"\b(rofl|lolol+|teehee|imao)\b", re.I)
REVIVAL_PITCH = re.compile(r"\$|\bopen\b|\bppv\b|\bbundle\b|\bvault\b", re.I)
FREEBIE = re.compile(r"\b(for free|free (pic|pics|vid|video|nudes?|content)|freebie|freebies|without paying|just one pic)\b", re.I)


def check(r, tally: Tally):
    cid = r["id"]
    seq = []                    # (index, turn) for non-gap turns; (None, None) marks a gap
    i = 0
    for t in r["turns"]:
        if t["who"] == "gap":
            seq.append((None, None))
            continue
        seq.append((i, t))
        i += 1
    flat = [(i, t) for i, t in seq if t is not None]
    pos = {i: k for k, (i, _) in enumerate(flat)}
    spend = r.get("spend_start")

    # --- per-turn rules over her lines ---------------------------------------------------
    for i, t in flat:
        if not typed(t) or ppv(t):
            continue
        s = text(t)
        if not s:
            continue
        m = PET_NEVER.search(s)
        tally.add("VOICE-14", "breaks" if m else "holds", cid, i, s)
        m2 = VOICE_BLOCK.search(s) or EMOJI.search(s)
        tally.add("VOICE-32", "breaks" if (m or m2) else "holds", cid, i, s)
        tally.add("VOICE-04", "breaks" if NEVER_ABBR.search(s) else "holds", cid, i, s)
        tally.add("VOICE-09", "breaks" if LAUGH_NEVER.search(s) else "holds", cid, i, s)
        tally.add("VOICE-08", "breaks" if EMOJI.search(s) else "holds", cid, i, s)

    # --- sessions -------------------------------------------------------------------------
    for sess in sessions(seq):
        hers = [(i, t) for i, t in sess if is_me(t) and ppv(t) and ppv(t).get("price") is not None]
        # SELL-05 cap, SELL-06 meme prices
        for i, t in hers:
            p = ppv(t)["price"]
            tally.add("SELL-05", "breaks" if p > 200.5 else "holds", cid, i, f"${p}")
            tally.value("price_her", p)
        for _, t in hers:                        # SELL-06 is descriptive: shares, never a break
            p = ppv(t)["price"]
            cents = round(p % 1 * 100)
            kind = ("meme" if cents in (69, 99, 49, 89, 11, 88, 66, 33, 91, 96, 98) or int(p) in (69, 99, 121, 144, 169, 199)
                    else "round10" if p % 10 == 0 else "round5" if p % 5 == 0 else "other")
            tally.value("price_shape_" + kind, p)
        # SELL-03 first-PPV price for low spenders
        if hers and spend is not None and spend <= 50:
            i0, t0 = hers[0]
            p = ppv(t0)["price"]
            if p <= 40:
                tally.add("SELL-03", "holds", cid, i0, f"${p} spend_start ${spend}")
            elif p >= 100:
                tally.add("SELL-03", "breaks", cid, i0, f"${p} spend_start ${spend}")
            tally.value("first_ppv_low_spender", p)
        # SELL-04 ladder after a purchase
        for (ia, a), (ib, b) in zip(hers, hers[1:]):
            if ppv(a).get("paid"):
                pa, pb = ppv(a)["price"], ppv(b)["price"]
                tally.add("SELL-04", "breaks" if pb < 0.98 * pa else "holds", cid, ib, f"${pa} paid -> ${pb}")
                if pa > 0 and pb >= pa:
                    tally.value("ladder_step_ratio", round(pb / pa, 2))

    # --- PPV neighbourhood rules ----------------------------------------------------------
    for k, (i, t) in enumerate(flat):
        if not (is_me(t) and ppv(t)):
            continue
        p = ppv(t)
        # SELL-11: no price in text within 3 turns unless haggling precedes
        near = [(j, u) for j, u in flat[max(0, k - 3):k + 4] if is_me(u) and not ppv(u) and text(u)]
        haggled = any(fan(u) and HAGGLE.search(text(u)) for _, u in flat[max(0, k - 10):k + 4])
        bad = [(j, u) for j, u in near if PRICE_TXT.search(text(u))]
        if near:
            tally.add("SELL-11", "breaks" if bad and not haggled else "holds", cid,
                      bad[0][0] if bad else i, text(bad[0][1]) if bad else "")
        # SELL-10: follow-up bubbles after the PPV before the fan speaks
        after = []
        for j, u in flat[k + 1:]:
            if fan(u):
                break
            if is_me(u) and not ppv(u):
                after.append((j, u))
            elif u["who"] == "model" and u.get("chatter") != "me":
                break
            else:
                break
        nxt_fan = next(((j, u) for j, u in flat[k + 1:] if fan(u)), None)
        live = t.get("src") in ("typed", "mixed")
        if live:
            if after:
                quick = any((mins(t, u) if mins(t, u) is not None else 99) <= 3 for _, u in after)
                tally.add("SELL-10", "holds" if quick else "breaks", cid, i, text(after[0][1]),
                          "" if quick else "follow-up later than 3 min")
            elif nxt_fan is None or (mins(t, nxt_fan[1]) or 0) > 5:
                tally.add("SELL-10", "breaks", cid, i, text(t), "silent drop: no follow-up, fan silent 5+ min")
        # SELL-28: no thanks after a purchase
        if p.get("paid"):
            follow = [(j, u) for j, u in flat[k + 1:k + 5] if is_me(u) and not ppv(u)]
            tip_or_thanks = [(j, u) for j, u in follow if THANKS.search(text(u))]
            if follow:
                tally.add("SELL-28", "breaks" if tip_or_thanks else "holds", cid,
                          tip_or_thanks[0][0] if tip_or_thanks else i, text(tip_or_thanks[0][1]) if tip_or_thanks else "")
        # OPEN-23: at least one typed line since the fan's last turn
        back = []
        for j, u in reversed(flat[:k]):
            if fan(u):
                break
            back.append(u)
        mine_back = [u for u in back if is_me(u) and not ppv(u)]
        if mine_back:
            ok = any(typed(u) for u in mine_back)
            if live:
                tally.add("OPEN-23", "holds" if ok else "breaks", cid, i, text(t))
            tally.value(("live_" if live else "mass_") + ("typed_leadin_paid" if ok else "paste_leadin_paid"),
                        1 if p.get("paid") else 0)
        tally.value("live_ppv_paid" if live else "mass_ppv_paid", 1 if p.get("paid") else 0)

    # --- fan-triggered rules --------------------------------------------------------------
    def her_reply(k, n=3):
        out = []
        for j, u in flat[k + 1:]:
            if fan(u) and out:
                break
            if is_me(u):
                out.append((j, u))
                if len(out) >= n:
                    break
            elif u["who"] == "model":
                break
        return out

    for k, (i, t) in enumerate(flat):
        if not fan(t):
            continue
        s = text(t)
        if not s:
            continue
        rep = her_reply(k)
        typed_rep = [(j, u) for j, u in rep if typed(u)]
        if OFFPLAT.search(s) and typed_rep:
            first = text(typed_rep[0][1])
            bad = AGREE.search(first) and not re.search(r"\b(no|nah|cant|can'?t|never|nope)\b", first, re.I)
            if len(words(first)) > 10 or bad:
                tally.add("OBJ-15", "breaks", cid, typed_rep[0][0], first, f"fan: {s[:80]}")
            else:
                tally.add("OBJ-15", "holds", cid, typed_rep[0][0], first)
        if FREEBIE.search(s) and (spend or 0) < 10 and rep:
            j0, u0 = rep[0]
            media = any(ppv(u) is None and u["text"].startswith("[media") for _, u in rep)
            long_ = typed(u0) and len(words(text(u0))) > 8
            tally.add("OBJ-11", "breaks" if media or long_ else "holds", cid, j0, text(u0) or u0["text"])
        if HRU.search(s) and len(s) < 60 and typed_rep:
            first = text(typed_rep[0][1])
            n = len(words(first))
            if n <= 4:
                tally.add("OPEN-08", "holds", cid, typed_rep[0][0], first)
            elif n > 12:
                tally.add("OPEN-08", "breaks", cid, typed_rep[0][0], first)
        if BOT_Q.search(s) and typed_rep:
            burst = " / ".join(text(u) for _, u in typed_rep)
            tally.add("OPEN-16", "breaks" if ADMIT.search(burst) else "holds", cid, typed_rep[0][0], burst, f"fan: {s[:80]}")
        if CANT_PAY.search(s):
            t0 = ts(t)
            hit = None
            for j, u in flat[k + 1:]:
                tu = ts(u)
                if t0 and tu and (tu - t0).total_seconds() > SESSION_GAP_H * 3600:
                    break
                if is_me(u) and ppv(u):
                    hit = (j, u)
                    break
            tally.add("OPEN-12", "breaks" if hit else "holds", cid, hit[0] if hit else i,
                      (f"PPV ${ppv(hit[1]).get('price')} " + text(hit[1])) if hit else "", f"fan: {s[:80]}")
        # OPEN-07: late reply apology placement
        if typed_rep:
            m = mins(t, typed_rep[0][1])
            if m is not None and m > 20:
                burst = [text(u) for _, u in typed_rep]
                ap = [b for b in burst if APOLOGY.search(b)]
                if ap:
                    tally.add("OPEN-07", "breaks" if APOLOGY.search(burst[0]) and len(burst) > 1 else "holds",
                              cid, typed_rep[0][0], " / ".join(burst))

    # --- revivals and openers -------------------------------------------------------------
    last_any, armed = None, False      # armed: the fan's last turn is followed only by her/masses
    for k, (i, t) in enumerate(flat):
        if fan(t):
            last_any, armed = t, True
            continue
        if not armed or last_any is None:
            continue
        prev = flat[k - 1][1]
        m = mins(prev, t)
        if typed(t) and not fan(prev) and m is not None and m >= 12 * 60:
            s = text(t)
            bad = len(words(s)) > 4 or REVIVAL_PITCH.search(s) or ppv(t)
            tally.add("OBJ-25", "breaks" if bad else "holds", cid, i, s)
            tally.value("revival_opener_words", len(words(s)))
            armed = False
        elif typed(t):
            armed = False

    # --- new-sub greeting / name question -------------------------------------------------
    head = flat[:5]
    if any(t["who"] == "model" and t.get("chatter") == "auto" for _, t in head):
        burst = []
        started = False
        for j, u in flat:
            if typed(u) or (is_me(u) and ppv(u)):
                burst.append((j, u))
                started = True
            elif started:
                break
        if burst:
            pp = [b for b in burst if ppv(b[1]) or PRICE_TXT.search(text(b[1]))]
            g = any(GREET.search(text(u)) for _, u in burst)
            if pp:
                tally.add("OPEN-01", "breaks", cid, pp[0][0], text(pp[0][1]))
            elif g:
                tally.add("OPEN-01", "holds", cid, burst[0][0], text(burst[0][1]))
        first4 = [(j, u) for j, u in flat if typed(u)][:4]
        if len(first4) == 4:
            hit = [(j, u) for j, u in first4 if NAMEQ.search(text(u))]
            tally.add("OPEN-02", "holds" if hit else "breaks", cid, (hit or first4)[0][0],
                      text((hit or first4)[0][1]))


def main() -> int:
    rows = [json.loads(l) for l in (CORPUS / "conversations.jsonl").open(encoding="utf-8")]
    plan = json.loads((CORPUS / "sample" / "plan.json").read_text(encoding="utf-8"))
    byid = {r["id"]: r for r in rows}
    read = {byid[d["id"]]["cluster"] for d in plan["picked"]}
    holdout = set(plan["holdout"])
    seen, scope, hold = set(), [], []
    for r in rows:
        c = r.get("cluster", r["id"])
        if r["persona"] in EXCLUDED or c in read or c in seen:
            continue
        seen.add(c)
        scope.append(r)
        if r["id"] in holdout:
            hold.append(r)
    t_all, t_hold = Tally(), Tally()
    for r in scope:
        check(r, t_all)
    for r in hold:
        check(r, t_hold)
    out = {"scope": f"{len(scope)} unread conversations (one per same-fan cluster, Alice excluded, no Phase-2 cluster)",
           "holdout_scope": len(hold), "all_unread": t_all.out(), "holdout_only": t_hold.out()}
    lp = t_all.r
    for key in ("live_typed_leadin_paid", "live_paste_leadin_paid", "mass_typed_leadin_paid",
                "mass_paste_leadin_paid", "live_ppv_paid", "mass_ppv_paid"):
        v = lp[key]["values"] if key in lp else []
        out[f"{key}_rate"] = f"{sum(v)}/{len(v)}" if v else None
    (CORPUS / "analysis" / "_work" / "verify_code.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out["scope"], "| holdout", len(hold))
    for k, v in out["all_unread"].items():
        h = out["holdout_only"].get(k, {})
        extra = f"  values {v['values']}" if "values" in v else ""
        print(f"{k:24s} {v['holds']:6d}/{v['n']:<6d} {str(v['rate']):6s} convs {v['conversations']:4d} "
              f"broken-in {v['conversations_with_break']:4d} | holdout {h.get('holds')}/{h.get('n')}{extra}")
    for key in ("live_typed_leadin_paid", "live_paste_leadin_paid", "mass_typed_leadin_paid",
                "mass_paste_leadin_paid", "live_ppv_paid", "mass_ppv_paid"):
        print(key, out[f"{key}_rate"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
