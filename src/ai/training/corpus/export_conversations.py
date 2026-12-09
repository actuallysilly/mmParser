r"""
export_conversations.py: one line per fan, his whole chat, for the corpus analysis.

    python src\ai\training\corpus\export_conversations.py            export + print totals
    python src\ai\training\corpus\export_conversations.py --test     offline checks

Reads (never writes) three sources:
    shiftlog   <shiftlog>\chats\<agency>\<display name>.json   keyed on the display name
    FanData    D:\FanData\<model>\<@handle>\fan.json            keyed on the @handle
    typelog    <typelog>\YYYY-MM-DD[.uncertain].log             what Silly sent, typed/pasted/mixed

Writes:
    userdata\data\ai\corpus\conversations.jsonl       one conversation per line
    userdata\data\ai\corpus\export_report.json        the totals printed below
    userdata\data\ai\corpus_private\fan_map.json      fan_0001 -> handle/names. NEVER read by the analysis.

How a record is built
  * A shiftlog chat is joined to a FanData fan when they share messages no other fan
    has (masses are shared by everyone, so they do not count) and, for a single shared
    message, the names agree too. Several shiftlog files (display names change) can
    join one handle. A shiftlog chat with no FanData fan stays a record of its own.
  * Bubbles carry only "12:30 PM". The date comes from the bubble's day separator when
    one was read, else from the read time (the latest such clock time before the read),
    else from the shift. The stitched order is the truth: a bubble dated later than the
    one below it is moved back a day until it fits. ts_src says which:
    day (separator read) | read (read time) | shift (shift end) | moved (pushed back) | none.
  * Grouped bubbles show the time and the sender only on the last one: the others
    inherit them.
  * A segment that does not join the chat (an island, or a read after gap_before) gets
    a {who:"gap"} turn in front of it, unless its first bubble is also in the chat.
  * Model bubbles are matched to typelog lines (same minute +-3, text >= 80% alike,
    after NFKC so the bold-unicode masses compare as plain letters): src and model.
  * chatter: "me" (sender Silly, or found in typelog), "other" (another chatter's name),
    "auto" (Automated Message), "unknown". Only "me" is Silly's voice.
  * Empty bubbles: "[media]" when there was a picture/PPV, "[withdrawn]" when unsent,
    otherwise dropped (a cut or unreadable bubble).
  * Fan names inside the text become <fan_name>. Text is otherwise untouched.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

WORK = Path(__file__).resolve().parents[4]
LIVE = Path(r"D:\Software\Dev\Chatting\MMA\userdata\data")
OUT = WORK / "userdata" / "data" / "ai" / "corpus"
PRIVATE = WORK / "userdata" / "data" / "ai" / "corpus_private"

TYPELOG_FROM = date(2026, 10, 10)       # older typelog is the broken keystroke format
FANDATA_FROM = datetime(2026, 11, 25)   # FanData started here: older chats cannot match
MATCH_RATIO = 0.80
MATCH_MINUTES = 3
DISTINCT_MIN = 10                       # letters a message needs to identify a fan
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
MONTH_OCR = {"ino": "nov", "inu": "nov", "n0v": "nov", "0ct": "oct", "dcc": "dec"}
NAME_STOP = set("""vip notes note check read broke spend spent mos mo done never message pitch
sad irl wants only cant can't support buy ppv time will back finish tomorrow progress bar
unlocking anymore just edge drip nice sell dont send anything wont the and for not with
from new old fan big top real good bad call him his her she you your custom name here
insert ask asked ok okay yes no maybe card cucked""".split())


# ── small helpers ────────────────────────────────────────────────────────────
def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", s or "").lower())


_TIME = re.compile(r"(\d{1,2})\s*[:.]\s*(\d{2})\s*([ap])\.?\s*m", re.I)


def parse_clock(s: str | None):
    m = _TIME.search(s or "")
    if not m:
        return None
    h, mi, ap = int(m.group(1)) % 12, int(m.group(2)), m.group(3).lower()
    if mi > 59:
        return None
    return (h + (12 if ap == "p" else 0), mi)


def parse_day(s: str | None, ref: datetime):
    """'Today', 'Nov 29', OCR'd variants ('rod', 'INO 3') -> a date, or None."""
    if not s:
        return None
    t = s.strip().lower()
    if "yest" in t:
        return (ref - timedelta(days=1)).date()
    m = re.match(r"([a-z0-9]{3})[a-z]*\.?\s*(\d{1,2})?", t)
    if m:
        mon = MONTH_OCR.get(m.group(1), m.group(1))
        if mon in MONTHS:
            if not m.group(2):
                return None
            y = ref.year if MONTHS[mon] <= ref.month else ref.year - 1
            try:
                return date(y, MONTHS[mon], int(m.group(2)))
            except ValueError:
                return None
    if "od" in t or "tod" in t:
        return ref.date()
    return None


def at_clock(ref: datetime, hm) -> datetime:
    """The latest datetime with this clock time that is not after ref (+5 min slack)."""
    d = datetime.combine(ref.date(), datetime.min.time()).replace(hour=hm[0], minute=hm[1])
    return d - timedelta(days=1) if d > ref + timedelta(minutes=5) else d


def money(s) -> float | None:
    """'$79.12k' -> 79120.0. The insights panel abbreviates thousands."""
    m = re.search(r"\$\s*([\d,]+(?:\.\s?\d+)?)\s*([kKmM])?", str(s or ""))
    if not m:
        return None
    v = float(m.group(1).replace(",", "").replace(" ", ""))
    return v * {"k": 1e3, "m": 1e6}.get((m.group(2) or "").lower(), 1)


def chatter_of(sender: str) -> str:
    s = (sender or "").lower()
    if not s:
        return "unknown"
    if "silly" in s:
        return "me"
    if "automated" in s:
        return "auto"
    return "other"


# ── typelog ──────────────────────────────────────────────────────────────────
def model_code(field: str) -> str:
    parts = (field or "").split(":")
    m = (parts[2] if len(parts) > 2 else "").strip().upper()
    m = re.sub(r"^A\s+|\s+A$", "", m)
    return "" if (not m or m.startswith("TAB")) else m


def _unescape(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), s)


def load_typelog(folder: Path) -> dict:
    """{(date, hh, mm): [entry]} for every line from TYPELOG_FROM on."""
    idx: dict = defaultdict(list)
    for f in sorted(folder.glob("*.log")):
        m = re.match(r"(\d{4}-\d{2}-\d{2})", f.name)
        if not m:
            continue
        day = date.fromisoformat(m.group(1))
        if day < TYPELOG_FROM:
            continue
        unc = ".uncertain" in f.name
        for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            c = line.split("\t")
            if len(c) < (6 if unc else 5):
                continue
            try:
                hh, mm, ss = (int(x) for x in c[0].split(":"))
            except ValueError:
                continue
            text = _unescape("\t".join(c[5:] if unc else c[4:]))
            e = {"dt": datetime.combine(day, datetime.min.time()).replace(hour=hh, minute=mm, second=ss),
                 "src": c[1], "model": model_code(c[2]), "text": text, "n": norm(text), "unc": unc}
            idx[(day, hh, mm)].append(e)
    return idx


def match_typelog(idx: dict, ts: datetime, text: str):
    n, raw = norm(text), text.strip()
    best, best_key = None, None
    for dd in (0, -1, 1, -2):
        for dm in range(-MATCH_MINUTES, MATCH_MINUTES + 1):
            t = ts + timedelta(days=dd, minutes=dm)
            for e in idx.get((t.date(), t.hour, t.minute), ()):
                if n and e["n"] and len(n) >= DISTINCT_MIN and n in e["n"]:
                    r = 0.85                   # typelog fused two sends into one line
                elif n and e["n"]:
                    sm = difflib.SequenceMatcher(None, n, e["n"])
                    if sm.real_quick_ratio() < MATCH_RATIO or sm.quick_ratio() < MATCH_RATIO:
                        continue
                    r = sm.ratio()
                elif not n and not e["n"]:
                    r = 1.0 if raw and raw == e["text"].strip() else 0.0
                else:
                    r = 0.0
                if r < MATCH_RATIO:
                    continue
                key = (-r, abs(dd) * 1440 + abs(dm), e["unc"])
                if best_key is None or key < best_key:
                    best, best_key = e, key
    return best


# ── reading the chat files into segments ─────────────────────────────────────
def _fill_groups(turns: list[dict]) -> None:
    """Grouped bubbles: time and sender are printed on the LAST one only."""
    carry_t = carry_s = None
    prev_who = None
    for t in reversed(turns):
        if t["who"] != prev_who:
            carry_t = carry_s = None
            prev_who = t["who"]
        if t.get("time"):
            carry_t = t["time"]
        elif carry_t:
            t["time"] = carry_t
        if t["who"] == "model":
            if t.get("sender"):
                carry_s = t["sender"]
            elif carry_s:
                t["sender"] = carry_s


def _date_segment(turns: list[dict], fallback_ref: datetime) -> None:
    """Give every turn a datetime `_ts` and `_how` (where its date came from)."""
    for t in turns:
        hm = parse_clock(t.get("time"))
        ref = datetime.fromtimestamp(t["at"]) if t.get("at") else fallback_ref
        t["_ts"], t["_how"] = None, "none"
        if not hm:
            continue
        d = parse_day(t.get("day") or t.get("date"), ref)
        if d:
            t["_ts"], t["_how"] = datetime.combine(d, datetime.min.time()).replace(hour=hm[0], minute=hm[1]), "day"
        else:
            t["_ts"], t["_how"] = at_clock(ref, hm), ("read" if t.get("at") and not t.get("_shift_at") else "shift")
    # the stitched order is the truth: walk up, nothing may be later than the bubble below
    nxt = None
    for t in reversed(turns):
        if t["_ts"] is None:
            continue
        if nxt is not None:
            k = 0
            while t["_ts"] > nxt + timedelta(minutes=1) and k < 30:
                t["_ts"] -= timedelta(days=1)
                t["_how"] = "moved"
                k += 1
        nxt = t["_ts"]
    last = None
    for t in turns:                         # bubbles with no time: the one above's
        if t["_ts"] is None and last is not None:
            t["_ts"] = last
        last = t["_ts"]
    nxt = None
    for t in reversed(turns):
        if t["_ts"] is None:
            t["_ts"] = nxt or fallback_ref
        nxt = t["_ts"]


def segments_of(d: dict, fallback_ref: datetime, source: str) -> list[dict]:
    """The main chat split at gap_before, plus each island. Each: {turns, gap, main}."""
    segs, cur = [], []
    first = True
    for t in d.get("turns", []):
        if t.get("gap_before") and cur:
            segs.append({"turns": cur, "gap": not first, "main": first})
            cur, first = [], False
        cur.append(dict(t))
    if cur:
        segs.append({"turns": cur, "gap": not first, "main": first})
    for isl in d.get("islands", []) or []:
        tt = [dict(t) for t in isl.get("turns", [])]
        if tt:
            segs.append({"turns": tt, "gap": True, "main": False})
    for s in segs:
        _fill_groups(s["turns"])
        _date_segment(s["turns"], fallback_ref)
        for t in s["turns"]:
            t["_source"] = source
    return segs


def is_header_echo(text: str, names: list[str]) -> bool:
    """OCR read the chat header (his custom name + notes) as a bubble."""
    n = norm(text)
    if len(n) < 8:
        return False
    for nm in names:
        k = norm(nm)
        if len(k) < 8:
            continue
        sm = difflib.SequenceMatcher(None, n, k, autojunk=False)
        run = sm.find_longest_match(0, len(n), 0, len(k)).size
        if run >= 16 or run >= 0.6 * min(len(n), len(k)) and run >= 8:
            return True
    return False


def keep_text(t: dict) -> str | None:
    """The text to export, a marker, or None to drop the bubble."""
    if t.get("partial") or t.get("cut"):
        return None
    txt = t.get("text") or ""
    if txt.strip():
        return txt
    if "withdrawn" in (t.get("footer") or "").lower():
        return "[withdrawn]"
    if t.get("media") or t.get("media_img") or t.get("ppv_border") or t.get("price"):
        return "[media]"
    return None


def load_shiftlog(root: Path) -> tuple[list[dict], dict]:
    shifts = {}
    sj = root / "shifts.json"
    if sj.exists():
        for s in json.loads(sj.read_text(encoding="utf-8")):
            if s.get("end"):
                shifts[s["id"]] = datetime.fromtimestamp(s["end"])
    out = []
    for f in sorted((root / "chats").glob("*/*.json")):
        if f.parent.name == "TestFlow":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if "noname" in (d.get("fan") or f.stem).lower():
            continue                      # every read with no name: many fans in one file
        sh = sorted(d.get("shifts", {}))
        ref = datetime.fromtimestamp(d.get("last_seen") or 0)
        # a bubble with no read time is dated against the end of the shift that saw it
        segs = segments_of(_with_shift_refs(d, shifts), ref, "shiftlog")
        out.append({"file": f"{f.parent.name}/{f.name}", "agency": f.parent.name, "fan": d.get("fan", f.stem),
                    "names": list(dict.fromkeys([d.get("fan", "")] + list(d.get("names", [])))),
                    "segs": segs, "shifts": sh, "panel_log": d.get("panel_log", []),
                    "last_seen": ref, "video": all(s.startswith("2026-04") for s in sh) and bool(sh)})
    return out, shifts


def _with_shift_refs(d: dict, shifts: dict) -> dict:
    """Copy of d where an at-less bubble borrows its shift's end time as `at`."""
    def fix(t):
        t = dict(t)
        if not t.get("at"):
            end = shifts.get(t.get("shift", ""))
            if end is None and re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", t.get("shift", "")):
                end = datetime.strptime(t["shift"], "%Y-%m-%d %H:%M") + timedelta(hours=10)
            if end is not None:
                t["at"], t["_shift_at"] = end.timestamp(), True
        return t
    e = dict(d)
    e["turns"] = [fix(t) for t in d.get("turns", [])]
    e["islands"] = [dict(i, turns=[fix(t) for t in i.get("turns", [])]) for i in d.get("islands", []) or []]
    return e


def load_fandata(root: Path) -> list[dict]:
    out = []
    for f in sorted(root.glob("*/*/fan.json")):
        if f.parent.parent.name.startswith("_") or f.parent.name.startswith("_") or "noname" in f.parent.name:
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        ref = datetime.fromtimestamp(d.get("last_seen") or d.get("first_seen") or 0)
        segs = segments_of(d, ref, "fandata")
        days = sorted({datetime.fromtimestamp(t["at"]).strftime("%Y-%m-%d")
                       for s in segs for t in s["turns"] if t.get("at")})
        out.append({"dir": f"{f.parent.parent.name}/{f.parent.name}", "account": d.get("account", f.parent.parent.name),
                    "handle": d.get("handle", f.parent.name), "names": list(d.get("names", [])),
                    "segs": segs, "days": days})
    return out


# ── joining shiftlog chats to FanData fans ───────────────────────────────────
def norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("|", "i"))


def names_match(a: str, b: str) -> bool:
    na, nb = norm_name(a), norm_name(b)
    if len(na) < 3 or len(nb) < 3:
        return False
    s, l = sorted((na, nb), key=len)
    return l.startswith(s) or s in l or difflib.SequenceMatcher(None, s, l[:len(s)]).ratio() >= 0.8


def _keys(rec: dict) -> set:
    return {(t["who"], norm(t.get("text", ""))) for s in rec["segs"] for t in s["turns"]
            if len(norm(t.get("text", ""))) >= DISTINCT_MIN}


def join(shift: list[dict], fans: list[dict]) -> tuple[dict, list[dict]]:
    """{shiftlog index: fandata index}, plus a row per shiftlog chat that found none."""
    owners: dict = defaultdict(set)
    skeys = [_keys(r) for r in shift]
    fkeys = [_keys(r) for r in fans]
    for i, ks in enumerate(skeys):
        for k in ks:
            owners[k].add(("s", i))
    for j, ks in enumerate(fkeys):
        for k in ks:
            owners[k].add(("f", j))
    by_key_f: dict = defaultdict(list)
    for j, ks in enumerate(fkeys):
        for k in ks:
            by_key_f[k].append(j)
    links, unmatched = {}, []
    for i, ks in enumerate(skeys):
        score = Counter()
        for k in ks:
            # distinctive: in at most this chat and one fan file (a mass is in hundreds)
            if len(owners[k]) <= 3 and len(by_key_f.get(k, ())) == 1:
                score[by_key_f[k][0]] += 1
        best = None
        top = score.most_common(2)
        if len(top) == 2 and top[1][1] >= 2:
            unmatched.append({"file": shift[i]["file"], "names": shift[i]["names"],
                              "why": "several fans in one file", "fans": [fans[j]["dir"] for j, _ in top]})
            continue
        for j, n in score.most_common():
            named = any(names_match(a, b) for a in shift[i]["names"] for b in fans[j]["names"] + [fans[j]["handle"]])
            if n >= 2 or (n >= 1 and named):
                best = j
                break
        if best is None:
            last = max((datetime.strptime(s[:10], "%Y-%m-%d") for s in shift[i]["shifts"] if s[:4].isdigit()),
                       default=shift[i]["last_seen"])
            unmatched.append({"file": shift[i]["file"], "names": shift[i]["names"],
                              "why": "before FanData existed" if last < FANDATA_FROM else
                              ("video import" if shift[i]["video"] else "no shared message with any fan file")})
        else:
            links[i] = best
    return links, unmatched


# ── building one conversation ────────────────────────────────────────────────
def merge_turns(segs: list[dict]) -> list[dict]:
    """Every segment's turns in one chronological list, duplicates across segments and
    sources dropped (FanData preferred), gap flags on segments that do not join."""
    segs = sorted(segs, key=lambda s: (s["turns"][0]["_source"] != "fandata", not s["main"]))
    kept: list[dict] = []
    seen: dict = defaultdict(list)
    for si, s in enumerate(segs):
        first_survivor = True
        for t in s["turns"]:
            k = (t["who"], norm(t.get("text", "")) or (t.get("text") or "").strip())
            window = timedelta(days=1) if len(k[1]) >= DISTINCT_MIN else timedelta(minutes=10)
            dup = any(abs(t["_ts"] - o["_ts"]) <= window and o["_seg"] != si for o in seen[k]) if k[1] else False
            if dup:
                if first_survivor:
                    first_survivor = None     # joined to something already kept: no gap
                continue
            t["_seg"] = si
            t["_gap"] = bool(first_survivor is True and (s["gap"] or si > 0))
            first_survivor = False
            kept.append(t)
            if k[1]:
                seen[k].append(t)
    order = {id(t): n for n, t in enumerate(kept)}
    kept.sort(key=lambda t: (t["_ts"], t["_seg"], order[id(t)]))
    return kept


def name_tokens(names: list[str], handle: str | None) -> set[str]:
    toks = set()
    for n in names + ([handle] if handle else []):
        for w in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]{2,}", n or ""):
            w = w.lower().strip("'-")
            if len(w) >= 3 and w not in NAME_STOP:
                toks.add(w)
    return toks


def pseudonymise(text: str, toks: set[str], handle: str | None, common: set[str]) -> tuple[str, int]:
    n = 0
    if handle and len(handle) >= 4:
        text, k = re.subn(re.escape(handle), "<fan_name>", text, flags=re.I)
        n += k
    for w in sorted(toks - common, key=len, reverse=True):
        text, k = re.subn(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", "<fan_name>", text, flags=re.I)
        n += k
    return text, n


def spend_series(panel_log: list[dict]) -> list[tuple[float, float]]:
    out = []
    for p in panel_log or []:
        v = money((p.get("fields") or {}).get("Total spend"))
        if v is None:
            m = re.search(r"Total spend.*?Last spend\s*(\$\s*[\d,.]+\s*[kKmM]?)", p.get("text") or "")
            v = money(m.group(1)) if m else None
        if v is not None:
            out.append((p.get("at") or 0, v))
    return sorted(out)


# ── main ─────────────────────────────────────────────────────────────────────
def export(shiftlog: Path, fandata: Path, typelog: Path, out: Path, private: Path) -> dict:
    tl = load_typelog(typelog)
    shift, _ = load_shiftlog(shiftlog)
    fans = load_fandata(fandata)
    links, unmatched = join(shift, fans)

    groups: dict = defaultdict(lambda: {"shift": [], "fan": None})
    for j, f in enumerate(fans):
        groups[("f", j)]["fan"] = f
    for i, s in enumerate(shift):
        groups[("f", links[i]) if i in links else ("s", i)]["shift"].append(s)

    # document frequency of every word, to tell a fan's name from an ordinary word
    df = Counter()
    for g in groups.values():
        words = set()
        for src in g["shift"] + ([g["fan"]] if g["fan"] else []):
            for s in src["segs"]:
                for t in s["turns"]:
                    words.update(w.lower() for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", t.get("text") or ""))
        df.update(words)
    common = {w for w, c in df.items() if c > max(20, 0.02 * len(groups))}

    out.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    tot = Counter()
    fan_map, mixed_models, persona_n = {}, [], Counter()
    rows = []
    for gi, (key, g) in enumerate(sorted(groups.items(), key=lambda kv: kv[0])):
        fan, sl = g["fan"], g["shift"]
        segs = [s for src in sl + ([fan] if fan else []) for s in src["segs"]]
        if not segs:
            continue
        turns = merge_turns(segs)
        handle = fan["handle"] if fan else None
        names = list(dict.fromkeys([n for s in sl for n in s["names"]] + (fan["names"] if fan else [])))
        toks = name_tokens(names, handle)
        out_turns, models = [], Counter()
        pending_gap = False
        for t in turns:
            text = keep_text(t)
            drop = "dropped_bubbles" if text is None else ("dropped_header_echo" if is_header_echo(text, names) else "")
            if drop:
                tot[drop] += 1
                pending_gap = pending_gap or bool(t.get("_gap"))
                continue
            if (t.get("_gap") or pending_gap) and out_turns:
                pending_gap = False
                out_turns.append({"who": "gap", "src": None, "text": "[gap: unread history]", "ppv": None})
                tot["gaps"] += 1
            ppv = None
            if t.get("price"):
                ppv = {"price": money("$" + str(t["price"])), "paid": t.get("paid")}
            row = {"who": t["who"], "src": None, "text": text, "ts": t["_ts"].isoformat(timespec="minutes"),
                   "ts_src": t.get("_how", "none"), "ppv": ppv}
            if t["who"] == "model":
                ch = chatter_of(t.get("sender", ""))
                row["src"] = "unknown"
                if not text.startswith("["):
                    e = match_typelog(tl, t["_ts"], text)
                    tot["model_text_turns"] += 1
                    if t["_ts"].date() >= TYPELOG_FROM:
                        tot["model_text_turns_in_typelog_era"] += 1
                        if ch in ("me", "unknown"):
                            tot["mine_or_unknown_in_era"] += 1
                    if e:
                        row["src"] = e["src"] if e["src"] in ("typed", "pasted", "mixed") else "unknown"
                        tot["src_matched"] += 1
                        if e["model"]:
                            models[e["model"]] += 1
                        if ch == "unknown":
                            ch = "me"
                row["chatter"] = ch
                tot["chatter_" + ch] += 1
            row["text"], k = pseudonymise(row["text"], toks, handle, common)
            tot["names_replaced"] += k
            out_turns.append(row)
            tot["turns"] += 1
        while out_turns and out_turns[-1]["who"] == "gap":
            out_turns.pop()
        if not any(t["who"] != "gap" for t in out_turns):
            continue
        fid = f"fan_{len(rows) + 1:04d}"
        # the FanData account is read off the account tab; typelog's model tag is the
        # active-model guess, which is wrong often enough that it only fills in
        if fan:
            persona, persona_src = fan["account"].upper(), "fandata"
        elif models:
            persona, persona_src = models.most_common(1)[0][0], "typelog"
        else:
            persona, persona_src = "unknown", None
        if sum(models.values()) >= 5 and models.most_common(1)[0][1] / sum(models.values()) < 0.8:
            mixed_models.append({"fan_id": fid, "models": dict(models), "chosen": persona})
        persona_n[persona] += 1
        spend = sorted(sum((spend_series(s["panel_log"]) for s in sl), []))
        shifts = sorted({x for s in sl for x in s["shifts"]} | set(fan["days"] if fan else []))
        rows.append({"id": fid, "persona": persona, "persona_src": persona_src, "fan_id": fid,
                     "spend_start": spend[0][1] if spend else None, "spend_end": spend[-1][1] if spend else None,
                     "shifts": shifts, "sources": sorted({t["_source"] for t in turns}),
                     "video_import": bool(sl) and all(s["video"] for s in sl) and not fan,
                     "turns": out_turns})
        fan_map[fid] = {"handle": handle, "names": names, "shiftlog_files": [s["file"] for s in sl],
                        "fandata_dir": fan["dir"] if fan else None}

    with (out / "conversations.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (private / "fan_map.json").write_text(json.dumps(fan_map, ensure_ascii=False, indent=1), encoding="utf-8")

    era = tot["model_text_turns_in_typelog_era"]
    report = {
        "conversations": len(rows),
        "turns": tot["turns"],
        "gaps": tot["gaps"],
        "dropped_bubbles": tot["dropped_bubbles"],
        "dropped_header_echo": tot["dropped_header_echo"],
        "sources": {"shiftlog_files": len(shift), "fandata_fans": len(fans),
                    "shiftlog_joined_to_fandata": len(links),
                    "typelog_lines": sum(len(v) for v in tl.values())},
        "src_match": {"model_text_turns": tot["model_text_turns"], "in_typelog_era": era,
                      "matched": tot["src_matched"],
                      "pct_of_era": round(100 * tot["src_matched"] / era, 1) if era else None,
                      "pct_of_mine_or_unknown_in_era": round(100 * tot["src_matched"] / tot["mine_or_unknown_in_era"], 1)
                      if tot["mine_or_unknown_in_era"] else None},
        "chatter": {k[8:]: v for k, v in tot.items() if k.startswith("chatter_")},
        "persona": dict(persona_n.most_common()),
        "names_replaced": tot["names_replaced"],
        "unmatched_shiftlog": {"total": len(unmatched), "by_reason": dict(Counter(u["why"] for u in unmatched))},
        "mixed_model_conversations": mixed_models,
    }
    (out / "export_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (private / "unmatched_shiftlog.json").write_text(json.dumps(unmatched, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def _test() -> int:
    fails = 0

    def ok(name, got, want):
        nonlocal fails
        if got != want:
            fails += 1
            print(f"FAIL {name}: {got!r} != {want!r}")
    ref = datetime(2026, 11, 29, 9, 0)
    ok("clock pm", parse_clock("12:30 PM"), (12, 30))
    ok("clock am", parse_clock("4:43 am w Silly"), (4, 43))
    ok("clock 12am", parse_clock("12:05 am"), (0, 5))
    ok("day today", parse_day("Today", ref), date(2026, 11, 29))
    ok("day ocr", parse_day("rod", ref), date(2026, 11, 29))
    ok("day month", parse_day("Nov 21", ref), date(2026, 11, 21))
    ok("day ocr month", parse_day("INO 3", ref), date(2026, 11, 3))
    ok("day last year", parse_day("Dec 30", datetime(2027, 1, 2)), date(2026, 12, 30))
    ok("at_clock before", at_clock(ref, (8, 0)), datetime(2026, 11, 29, 8, 0))
    ok("at_clock wraps", at_clock(ref, (23, 0)), datetime(2026, 11, 28, 23, 0))
    ok("money k", money("$79.12k"), 79120.0)
    ok("money ocr space", money("$26. 20k"), 26200.0)
    ok("money plain", money("$442.11"), 442.11)
    ok("model code", model_code("infloww:2:HaIl"), "HAIL")
    ok("model code A", model_code("infloww:2:JADE A"), "JADE")
    ok("model tab", model_code("infloww:1:TAB 1"), "")
    ok("chatter", [chatter_of(x) for x in ("silly", "s Silly", "Miky N", "Automated Message", "")],
       ["me", "me", "other", "auto", "unknown"])
    ok("norm bold", norm("𝗺𝘆 vault!"), "myvault")
    turns = [{"who": "model", "text": "a"}, {"who": "model", "text": "b", "time": "4:42 am", "sender": "silly"},
             {"who": "fan", "text": "c", "time": "4:45 am"}]
    _fill_groups(turns)
    ok("group fill", (turns[0]["time"], turns[0]["sender"]), ("4:42 am", "silly"))
    seg = [{"who": "fan", "text": "x", "time": "11:00 pm"}, {"who": "model", "text": "y", "time": "1:00 am"}]
    _date_segment(seg, datetime(2026, 11, 29, 3, 0))
    ok("date order", (seg[0]["_ts"], seg[1]["_ts"]), (datetime(2026, 11, 28, 23, 0), datetime(2026, 11, 29, 1, 0)))
    ok("keep media", keep_text({"text": "", "media_img": "x.jpg"}), "[media]")
    ok("keep withdrawn", keep_text({"text": "", "footer": "Message withdrawn by silly 4:43 am"}), "[withdrawn]")
    ok("drop empty", keep_text({"text": ""}), None)
    ok("drop partial", keep_text({"text": "hi", "partial": True}), None)
    ok("header echo", is_header_echo("X Alex I Parasocial and card cucked DONT", ["DNI COVERS IAlex < I Parasocial a and card cu"]), True)
    ok("not header echo", is_header_echo("what else do you love in life", ["DNI COVERS IAlex"]), False)
    toks = name_tokens(["VIP CHRIS SEATTLE(zoggins"], "zoggins")
    ok("name toks", sorted(toks), ["chris", "seattle", "zoggins"])
    ok("pseudo", pseudonymise("hey Chris, zoggins99 here", toks, "zoggins99", set())[0],
       "hey <fan_name>, <fan_name> here")
    ok("pseudo common kept", pseudonymise("hey chris", toks, None, {"chris"})[0], "hey chris")
    idx = defaultdict(list)
    e = {"dt": datetime(2026, 11, 29, 2, 20, 5), "src": "pasted", "model": "CIN", "text": "𝗺𝘆 vault is open",
         "n": norm("𝗺𝘆 vault is open"), "unc": False}
    idx[(date(2026, 11, 29), 2, 20)].append(e)
    ok("match", (match_typelog(idx, datetime(2026, 11, 29, 2, 22), "my vault is open") or {}).get("src"), "pasted")
    e2 = dict(e, text="_one titty or both?england is nuts", n=norm("_one titty or both?england is nuts"))
    idx[(date(2026, 11, 29), 2, 21)].append(e2)
    ok("match fused", (match_typelog(idx, datetime(2026, 11, 29, 2, 21), "one titty or both?") or {}).get("text"), e2["text"])
    ok("no match far", match_typelog(idx, datetime(2026, 11, 29, 2, 40), "my vault is open"), None)
    print("ok" if not fails else f"{fails} failed")
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shiftlog", type=Path, default=LIVE / "shiftlog")
    ap.add_argument("--fandata", type=Path, default=Path(r"D:\FanData"))
    ap.add_argument("--typelog", type=Path, default=LIVE / "typelog" / "messages")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--private", type=Path, default=PRIVATE)
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    r = export(a.shiftlog, a.fandata, a.typelog, a.out, a.private)
    print(json.dumps({k: v for k, v in r.items() if k != "mixed_model_conversations"}, indent=1, ensure_ascii=False))
    print("mixed-model conversations:", len(r["mixed_model_conversations"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
