"""Mockfloww step 5: the bot-vs-bot source, without a model (the players are stubbed).

    python tests/mockfloww/test_synthetic.py        (or pytest)
Uses a throwaway mma.db (MMA_DB), never yours. The migration test reads your old
TestFlow folder read-only when it exists.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/data_harvesting/fan_records", "src/data_harvesting/database", "src/ai/chat_lab/mockfloww/sources",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[2] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="mf-synth-"))
os.environ["MMA_DB"] = str(TMP / "t.db")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "ai" / "chat_lab" / "mockfloww" / "sources"))

import synthetic as SY  # noqa: E402
import mmadb  # noqa: E402

FAILS = []


def ok(name, got, want):
    good = got == want
    print(("ok  " if good else "FAIL"), name, "" if good else f"got {got!r} want {want!r}")
    if not good:
        FAILS.append(name)


def stub_players():
    calls = {"n": 0}

    def fan(match):
        calls["n"] += 1
        open_ppv = any(m["kind"] == "ppv" and not m["ppv"]["decided"] for m in match["messages"])
        return [{"text": f"fan {calls['n']}", "model": "stub", "prompt": "fan.md · regular",
                 "bought": True if open_ppv else None}], ""

    def her(match):
        calls["n"] += 1
        if calls["n"] == 4:
            return [{"text": "unlock this", "kind": "ppv", "model": "stub", "prompt": "agent",
                     "ppv": {"content": "pics", "tier": 2, "price": "60"}}], ""
        return [{"text": f"her {calls['n']}a", "model": "stub", "prompt": "co"},
                {"text": f"her {calls['n']}b", "model": "stub", "prompt": "co"}], ""
    SY._fan_turn, SY._her_co, SY._her_agent = fan, her, her


def test_synthetic():
    stub_players()
    s = SY.Synthetic(log=lambda m: None)
    cid = s.new("regular", "co:basic", "stub", opener="cold")
    ok("empty chat: fan's turn", s.turn_of(cid), {"who": "fan", "bot": True})
    ok("step fan", s.step(cid), (True, ""))
    ok("step her", s.step(cid), (True, ""))
    d = s.chat(cid)
    ok("burst = 2 messages", [t["text"] for t in d["turns"]], ["fan 1", "her 2a", "her 2b"])
    ok("origin ai + model", {(t["origin"], t["model"]) for t in d["turns"]}, {("ai", "stub")})
    s.step(cid)                                    # fan 3
    s.step(cid)                                    # her 4: a PPV
    d = s.chat(cid)
    ok("ppv drawn locked", ("paid" in d["turns"][-1], d["turns"][-1].get("price")), (False, "60"))
    s.step(cid)                                    # fan buys
    d = s.chat(cid)
    ok("fan bought it", d["turns"][-2].get("paid"), True)
    ok("tier went up", d["bots"]["tier"], 2)
    # you step in as her
    r = s.send(cid, "hey you\nmiss me?")
    ok("send as her (two lines)", (r, [t["origin"] for t in s.chat(cid)["turns"][-2:]]),
       ({"ok": True, "as": "her"}, ["real", "real"]))
    # "you type as him": the run stops at his turn
    s.set_bots(cid, "you", "co:basic", "stub")
    ok("your turn stops a step", s.step(cid)[0], False)
    s.send(cid, "i'm here")
    ok("send as him", s.chat(cid)["turns"][-1]["who"], "fan")
    # run with a limit
    s.set_bots(cid, "regular", "agent", "stub")
    before = len(s.chat(cid)["turns"])
    s.run(cid, limit=3)
    for _ in range(100):
        if not s.run_state["running"]:
            break
        time.sleep(0.05)
    ok("run stops at the limit", s.run_state["status"], "stopped after 3 messages")
    ok("run wrote 3 moves", len(s.chat(cid)["turns"]) - before >= 3, True)
    ok("listed", [f["id"] for f in s.fans()], [cid])
    ok("picks", s.chat(cid)["picks"], {"fan": "regular", "her": "agent", "model": "stub"})
    # a handoff stops and is shown, never a message
    SY._her_agent = lambda m: ([{"text": "he's mad, yours", "kind": "handoff", "model": "stub"}], "")
    s.set_bots(cid, "you", "agent", "stub")
    s.send(cid, "wtf", who="fan")
    n = len(s.chat(cid)["turns"])
    added, why = s.step(cid)
    ok("handoff stops", (added, "handed" in why, len(s.chat(cid)["turns"]) == n), (False, True, True))
    ok("handoff shown", s.chat(cid)["handoff"], "he's mad, yours")
    s.delete(cid)
    ok("deleted", s.fans(), [])


def test_forks():
    """Step 6: a real chat up to a message, then the bots; the pair; keep graded only."""
    stub_players()
    import convo
    s = SY.Synthetic(log=lambda m: None)
    db = mmadb.connect()
    with db:
        real = convo.new_conversation(db, "fanfile", account="CIN", fan_name="Sam")
        ids = [convo.add_message(db, real, w, t, origin="real", **x) for w, t, x in
               [("fan", "hey", {}), ("model", "hi babe", {}), ("model", "unlock me", {"price": "30"}),
                ("fan", "what u doing", {}), ("model", "thinking of u", {}), ("model", "and u?", {}),
                ("fan", "same", {})]]
    db.close()
    f = s.fork(real, ids[3], "regular", "co:basic", "stub")           # at his "what u doing"
    d = s.chat(f)
    ok("fork shows the real part", ([t["text"] for t in d["turns"]], d["fork_n"], d["source"]),
       (["hey", "hi babe", "unlock me", "what u doing"], 4, "fork"))
    ok("fork named after the real fan, under its account", (d["fan"], d["account"]), ("Sam", "CIN"))
    ok("her turn", s.turn_of(f), {"who": "her", "bot": True})
    s.step(f)                                                         # her AI burst
    pr = s.pair(f)
    ok("pair: her real burst vs the AI's", (pr["real_text"], pr["ai_text"].count("\n")), ("thinking of u\nand u?", 1))
    s.step(f)                                                         # the fan bot
    db = mmadb.connect()
    paid = db.execute("SELECT paid FROM messages WHERE id=?", (ids[2],)).fetchone()[0]
    db.close()
    ok("a fork never decides the real chat's PPV", paid, None)
    ok("listed under forks", [x["id"] for x in s.fans("fork")], [f])
    g = s.fork(real, ids[0], "regular", "agent", "stub")              # a second fork, never graded
    ok("forks of this chat", [(x["id"], x["at"]) for x in s.forks_of(real)], [(f, 4), (g, 1)])
    ok("edit a real message refused", s.edit(ids[1], "x")["ok"], False)
    mine = s.chat(f)["turns"][-1]["mid"]
    ok("edit a fork message", s.edit(mine, "better line")["ok"], True)
    ok("choose real", s.choose(f, "real"), {"ok": True})
    ok("sweep: the ungraded fork goes, the picked one stays", (s.sweep(), [x["id"] for x in s.forks_of(real)]), (1, [f]))
    ok("the real chat is untouched", len(s.chat(f)["turns"]) > 4, True)


def test_migrate():
    old = Path(os.environ.get("MMA_TESTFLOW_DIR", r"D:\Software\Dev\Chatting\MMA\userdata\data\testflow"))
    if not (old / "state.json").exists():
        print("skip migrate: no old TestFlow folder")
        return
    db = mmadb.connect()
    try:
        r = SY.migrate(db, old)
        print("    migrated", r)
        ok("migrated something", r["chats"] > 0 and r["messages"] > 0, True)
        ok("12 TestFlow ratings -> 13 graded messages", r["grades"], 13)
        stars = [x[0] for x in db.execute("SELECT stars FROM feedback ORDER BY id")]
        ok("1-10 -> stars", all(s is None or 1 <= s <= 5 for s in stars), True)
        ok("again does nothing", SY.migrate(db, old), {"skipped": "already migrated"})
    finally:
        db.close()


if __name__ == "__main__":
    test_synthetic()
    test_forks()
    test_migrate()
    print("all passed" if not FAILS else f"{len(FAILS)} FAILED")
    sys.exit(1 if FAILS else 0)
