"""
convo.py — the conversation shape. Mockfloww step 2.

Every source (real, synthetic, forked) produces the same thing, so re-reading,
summaries and training need no special case. A conversation is rows in mma.db
(schema 4): `conversations` + `messages`, and every message carries

    origin      real | ai | human_edited
    model       which model wrote it (ai only)
    prompt      which prompt wrote it (ai only)
    feedback    1-5 stars, a note, a rewrite (Silly 2026-12-04: stars, not 1-10)

and a fork carries fork_of + fork_at: it IS the source conversation up to the
message whose key is fork_at, then its own messages. Nothing is copied, so a fork
of a 300-message chat costs only what the AI wrote.

At a fork point the real reply and the AI reply are a PAIR (pairs table). The pair
stores its own text and context, because forks are KEEP-GRADED-ONLY (Silly
2026-12-04): sweep_forks() deletes every fork nothing in it was graded, and the
pair, the training data, must outlive it.

`who` is "model" (her) or "fan", as the recorders write it; exports say "her",
as TestFlow's export.py always did.

    python convo.py --export [DIR]     training files from every grade and pair
    python convo.py --test
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/data_harvesting/database", "src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import argparse
import json
import math
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmadb  # noqa: E402
import mmalog  # noqa: E402
import mmapaths as UD  # noqa: E402

log = mmalog.get("convo")

ORIGINS = ("real", "ai", "human_edited")
GOOD = 4                    # stars: good enough to imitate (TestFlow's 8 -> 4)


def stars_from_ten(score) -> int | None:
    """TestFlow's 1-10 scale on the 1-5 stars: ceil(x/2) (7 and 8 -> 4, 10 -> 5)."""
    try:
        x = float(score)
    except (TypeError, ValueError):
        return None
    return max(1, min(5, math.ceil(x / 2))) if x > 0 else None


# -------------------------------------------------------------- conversations --
def new_conversation(db, source: str, title: str = "", bots: dict | None = None, account: str = "",
                     fan_id: int | None = None, fan_name: str = "", fork_of: int | None = None,
                     fork_at: str | None = None) -> int:
    now = time.time()
    cur = db.execute(
        "INSERT INTO conversations(source, src, account_id, fan_id, fan_name, first_seen, last_seen, meta, sig,"
        " fork_of, fork_at, title, bots, created_at, keep) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (source, f"{source}/{uuid.uuid4().hex[:12]}", mmadb.account_id(db, account) if account else None,
         fan_id, fan_name or None, now, now, "{}", None, fork_of, fork_at, title or None,
         json.dumps(bots or {}, ensure_ascii=False), now, 0 if fork_of else 1))
    return cur.lastrowid


def add_message(db, conv_id: int, who: str, text: str, origin: str = "ai", model: str = "",
                prompt: str = "", **fields) -> int:
    """Append one message. `fields`: any messages column (time, price, paid, sender ...)."""
    if origin not in ORIGINS:
        raise ValueError(f"origin must be one of {ORIGINS}")
    seq = db.execute("SELECT coalesce(max(seq), 0) + 1 FROM messages WHERE conv_id=? AND island=0",
                     (conv_id,)).fetchone()[0]
    cols = {"conv_id": conv_id, "key": "n" + uuid.uuid4().hex[:15], "island": 0, "seq": seq, "who": who,
            "text": text, "origin": origin, "model": model or None, "prompt": prompt or None,
            "at": fields.pop("at", time.time())}
    for k, v in fields.items():
        cols[k] = int(v) if isinstance(v, bool) else v
    cur = db.execute(f"INSERT INTO messages({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     tuple(cols.values()))
    db.execute("UPDATE conversations SET last_seen=? WHERE id=?", (time.time(), conv_id))
    return cur.lastrowid


def edit_message(db, msg_id: int, text: str) -> None:
    """Your edit of any message: origin becomes human_edited, the first text is kept."""
    db.execute("UPDATE messages SET edited_from = coalesce(edited_from, text), text=?, origin='human_edited'"
               " WHERE id=?", (text, msg_id))


def messages_of(db, conv_id: int) -> list[dict]:
    """The whole conversation as you'd read it: for a fork, its source up to the fork
    point (recursively), then its own messages. The chat only, no islands or orphans."""
    c = db.execute("SELECT fork_of, fork_at FROM conversations WHERE id=?", (conv_id,)).fetchone()
    out = []
    if c and c["fork_of"]:
        for m in messages_of(db, c["fork_of"]):
            out.append(m)
            if m["key"] == c["fork_at"]:
                break
    out += [dict(r) for r in db.execute(
        "SELECT * FROM messages WHERE conv_id=? AND island=0 AND orphan=0 ORDER BY seq", (conv_id,))]
    return out


def fork(db, conv_id: int, at_key: str, bots: dict | None = None, title: str = "") -> int:
    """A new conversation: `conv_id` up to and including the message `at_key`, then AI.
    Starts unkept (keep=0); grade anything in it and it stays."""
    src = db.execute("SELECT account_id, fan_id, fan_name FROM conversations WHERE id=?", (conv_id,)).fetchone()
    if not any(m["key"] == at_key for m in messages_of(db, conv_id)):
        raise ValueError(f"no message {at_key} in conversation {conv_id}")
    fid = new_conversation(db, "fork", title, bots, fan_id=src["fan_id"], fan_name=src["fan_name"] or "",
                           fork_of=conv_id, fork_at=at_key)
    db.execute("UPDATE conversations SET account_id=? WHERE id=?", (src["account_id"], fid))
    return fid


def grade(db, msg_id: int, stars: int | None = None, note: str = "", rewrite: str = "", by: str = "silly") -> int:
    if stars is not None and not 1 <= int(stars) <= 5:
        raise ValueError("stars are 1-5")
    cur = db.execute("INSERT INTO feedback(message_id, stars, note, rewrite, by, at) VALUES (?,?,?,?,?,?)",
                     (msg_id, stars, note or None, rewrite or None, by, time.time()))
    # Graded = kept: the message's own conversation, and every fork it sits in.
    db.execute("UPDATE conversations SET keep=1 WHERE id=(SELECT conv_id FROM messages WHERE id=?)", (msg_id,))
    return cur.lastrowid


def keep(db, conv_id: int, yes: bool = True) -> None:
    """Mark a fork kept (or not) without grading anything in it."""
    db.execute("UPDATE conversations SET keep=? WHERE id=?", (int(yes), conv_id))


# ---------------------------------------------------------------------- pairs --
def make_pair(db, fork_id: int) -> int | None:
    """The real reply vs the AI reply at a fork point: the SAME moment, answered twice.

    Only when you forked at a FAN message and both answers are hers: the real one is
    her burst right after the fork point in the source, the AI one is the fork's
    opening burst, written by the AI (a reply you typed yourself is not the AI's).
    A burst is every message she sent in a row, joined by newlines, since she and
    the co-chatter both send in pieces. None until both exist (or never, when the
    fork point was her message: then the two answers would follow different chats)."""
    f = db.execute("SELECT fork_of, fork_at FROM conversations WHERE id=?", (fork_id,)).fetchone()
    if not f or not f["fork_of"]:
        return None
    have = db.execute("SELECT id FROM pairs WHERE fork_id=?", (fork_id,)).fetchone()
    if have:
        return have[0]
    src = messages_of(db, f["fork_of"])
    i = next((n for n, m in enumerate(src) if m["key"] == f["fork_at"]), None)
    if i is None or src[i]["who"] != "fan":
        return None

    def burst(rows):
        out = []
        for m in rows:
            if m["who"] != "model":
                break
            out.append(m)
        return out
    real = burst(src[i + 1:])
    own = [dict(r) for r in db.execute("SELECT * FROM messages WHERE conv_id=? AND island=0 AND orphan=0"
                                       " ORDER BY seq", (fork_id,))]
    ai = burst(own)
    if not real or not ai or any(m["origin"] != "ai" for m in ai):
        return None
    ctx = [{"who": m["who"], "text": m["text"] or ""} for m in src[:i + 1]]
    cur = db.execute(
        "INSERT INTO pairs(source_id, fork_id, fork_at, context, real_text, ai_text, real_msg_id, ai_msg_id,"
        " model, prompt, at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (f["fork_of"], fork_id, f["fork_at"], json.dumps(ctx, ensure_ascii=False),
         "\n".join(m["text"] or "" for m in real), "\n".join(m["text"] or "" for m in ai),
         real[0]["id"], ai[0]["id"], ai[0]["model"], ai[0]["prompt"], time.time()))
    return cur.lastrowid


def choose(db, pair_id: int, which: str) -> None:
    if which not in ("real", "ai"):
        raise ValueError("choose 'real' or 'ai'")
    db.execute("UPDATE pairs SET chosen=? WHERE id=?", (which, pair_id))
    # Choosing is grading: the fork it came from stays.
    db.execute("UPDATE conversations SET keep=1 WHERE id=(SELECT fork_id FROM pairs WHERE id=?)", (pair_id,))


def sweep_forks(db) -> int:
    """Delete every fork nobody graded (keep=0). Its pair stays, with its own text.
    A fork with forks of its own that are kept is kept too (they need it)."""
    n = 0
    while True:
        gone = [r[0] for r in db.execute(
            "SELECT id FROM conversations c WHERE keep=0 AND fork_of IS NOT NULL"
            " AND NOT EXISTS (SELECT 1 FROM conversations k WHERE k.fork_of = c.id)")]
        if not gone:
            return n
        db.executemany("DELETE FROM conversations WHERE id=?", [(i,) for i in gone])
        n += len(gone)


# --------------------------------------------------------------------- export --
def _ctx_before(db, msg: dict) -> list[dict]:
    out = []
    for m in messages_of(db, msg["conv_id"]):
        if m["id"] == msg["id"]:
            break
        out.append({"who": "her" if m["who"] == "model" else "fan", "text": m["text"] or ""})
    return out


def export(db, out: Path) -> dict:
    """Training files, one JSON object per line, each with `chat` (everything before):
        her_sft.jsonl   her messages to imitate: 4-5 stars, and every rewrite
        her_dpo.jsonl   chosen beats rejected: picked pairs, and rewrite > the graded message
        fan_sft.jsonl / fan_dpo.jsonl   the same for the fan bot
        scored.jsonl    every graded message with its stars and note (reward-model material)
    """
    out.mkdir(parents=True, exist_ok=True)
    files = {k: [] for k in ("her_sft", "her_dpo", "fan_sft", "fan_dpo", "scored")}
    rows = db.execute("SELECT f.*, m.conv_id, m.who, m.text AS msg_text, m.origin, m.model, m.prompt"
                      " FROM feedback f JOIN messages m ON m.id = f.message_id ORDER BY f.id").fetchall()
    latest = {}
    for r in rows:                                         # newest grade per message wins
        latest[r["message_id"]] = r
    for r in latest.values():
        side = "her" if r["who"] == "model" else "fan"
        chat = _ctx_before(db, {"id": r["message_id"], "conv_id": r["conv_id"]})
        base = {"chat": chat, "model": r["model"], "prompt": r["prompt"], "origin": r["origin"]}
        files["scored"].append({**base, "side": side, "text": r["msg_text"], "stars": r["stars"], "note": r["note"]})
        if r["stars"] and r["stars"] >= GOOD:
            files[f"{side}_sft"].append({**base, "text": r["msg_text"], "source": f"{r['stars']}_stars"})
        if r["rewrite"]:
            files[f"{side}_sft"].append({**base, "text": r["rewrite"], "source": "rewrite"})
            files[f"{side}_dpo"].append({**base, "chosen": r["rewrite"], "rejected": r["msg_text"],
                                         "source": "rewrite>graded"})
    for p in db.execute("SELECT * FROM pairs WHERE chosen IS NOT NULL"):
        chat = [{"who": "her" if c["who"] == "model" else "fan", "text": c["text"]} for c in json.loads(p["context"])]
        win, lose = (p["real_text"], p["ai_text"]) if p["chosen"] == "real" else (p["ai_text"], p["real_text"])
        files["her_dpo"].append({"chat": chat, "chosen": win, "rejected": lose, "model": p["model"],
                                 "prompt": p["prompt"], "source": f"fork:{p['chosen']}"})
    counts = {}
    for k, items in files.items():
        (out / f"{k}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items),
                                        encoding="utf-8")
        counts[k] = len(items)
    (out / "summary.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    log.info("export", f"{counts} -> {out}")
    return counts


# ----------------------------------------------------------------------- test --
def _test() -> int:
    import tempfile
    fails = 0

    def ok(name, got, want):
        nonlocal fails
        print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"got {got!r} want {want!r}")
        fails += got != want

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d = Path(d)
        db = mmadb.connect(d / "t.db")
        ok("scale", [stars_from_ten(x) for x in (1, 2, 6, 7, 8, 10, "x")], [1, 1, 3, 4, 4, 5, None])
        real = new_conversation(db, "fanfile", account="CIN", fan_name="Sam")
        ids = [add_message(db, real, w, t, origin="real") for w, t in
               [("fan", "hey"), ("model", "hi babe"), ("fan", "what u doing"), ("model", "thinking of u"),
                ("fan", "oh?")]]
        keys = [db.execute("SELECT key FROM messages WHERE id=?", (i,)).fetchone()[0] for i in ids]
        f = fork(db, real, keys[2], bots={"her": {"model": "artemis"}})
        ok("fork reads source up to the fork point", [m["text"] for m in messages_of(db, f)],
           ["hey", "hi babe", "what u doing"])
        a = add_message(db, f, "model", "nothing much, u?", model="artemis", prompt="cochatter.md")
        ok("then its own", [m["origin"] for m in messages_of(db, f)], ["real", "real", "real", "ai"])
        p = make_pair(db, f)
        pr = db.execute("SELECT real_text, ai_text, model FROM pairs WHERE id=?", (p,)).fetchone()
        ok("pair: her real reply vs the AI's", tuple(pr), ("thinking of u", "nothing much, u?", "artemis"))
        ok("pair made once", make_pair(db, f), p)
        f2 = fork(db, real, keys[0])                      # ungraded: swept
        add_message(db, f2, "model", "yo")
        ok("fork of a fork", [m["text"] for m in messages_of(db, fork(db, f, db.execute(
            "SELECT key FROM messages WHERE id=?", (a,)).fetchone()[0]))], ["hey", "hi babe", "what u doing",
                                                                            "nothing much, u?"])
        grade(db, a, 2, note="too flat", rewrite="ur the only thing on my mind rn")
        ok("graded fork kept", db.execute("SELECT keep FROM conversations WHERE id=?", (f,)).fetchone()[0], 1)
        ok("sweep: ungraded forks go, the graded one and its child... ", sweep_forks(db), 2)
        ok("graded fork survives", db.execute("SELECT count(*) FROM conversations WHERE id=?", (f,)).fetchone()[0], 1)
        f3 = fork(db, real, keys[2])
        add_message(db, f3, "model", "same old")
        add_message(db, f3, "model", "wbu")
        p3 = make_pair(db, f3)
        ok("pair takes her whole burst", db.execute("SELECT ai_text FROM pairs WHERE id=?", (p3,)).fetchone()[0],
           "same old\nwbu")
        f4 = fork(db, real, keys[1])                      # at HER message: no pair
        add_message(db, f4, "fan", "lol")
        add_message(db, f4, "model", "hehe")
        ok("no pair when forked at her message", make_pair(db, f4), None)
        f5 = fork(db, real, keys[2])                      # you typed her reply: not the AI's
        add_message(db, f5, "model", "me typing", origin="real")
        ok("no pair for your own reply", make_pair(db, f5), None)
        sweep_forks(db)
        ok("pair outlives its swept fork", tuple(db.execute(
            "SELECT fork_id, ai_text FROM pairs WHERE id=?", (p3,)).fetchone()), (None, "same old\nwbu"))
        choose(db, p, "real")
        edit_message(db, ids[1], "hii babe")
        ok("edit keeps the first text", tuple(db.execute(
            "SELECT origin, edited_from FROM messages WHERE id=?", (ids[1],)).fetchone()), ("human_edited", "hi babe"))
        grade(db, ids[3], 5)
        c = export(db, d / "out")
        ok("export counts", c, {"her_sft": 2, "her_dpo": 2, "fan_sft": 0, "fan_dpo": 0, "scored": 2})
        first = json.loads((d / "out" / "her_dpo.jsonl").read_text(encoding="utf-8").splitlines()[0])
        ok("dpo has the chat before", [x["who"] for x in first["chat"]], ["fan", "her", "fan"])
        try:
            grade(db, a, 7)
            ok("7 stars refused", False, True)
        except ValueError:
            ok("7 stars refused", True, True)
        db.close()
    print("all passed" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="the conversation shape")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--export", nargs="?", const=str(UD.AI / "mockfloww" / "export"))
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    if a.export:
        print(export(mmadb.connect(), Path(a.export)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
