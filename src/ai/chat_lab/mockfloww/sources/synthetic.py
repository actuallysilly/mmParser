"""
sources/synthetic.py — Mockfloww's BOT VS BOT source (step 5). Replaces TestFlow and
the Arena (Silly 2026-12-04: "replace at once").

An AI fan (bots/ai.py fan_reply, a persona from bots/personas.json) against her AI
(the co-chatter, suggest.py mode "co", or the older agent, nextmove + suggest). Either
side can be YOU instead ("You type as him" / "You type as her" in the panel): the run
stops at your turn and the chat's input box sends as that side.

Everything lands in mma.db like any chat (source "synthetic"), in the shape convo.py
defines: every message carries origin (ai, or real when you typed it), model and
prompt, so grading, export and forks need no special case. Bot settings live on the
conversation (`bots` JSON), so a chat remembers who played it.

    step(id)     one message (or one burst) from whoever's turn it is
    run(id)      until Stop, a handoff, your turn, an error, or MAX_RUN messages
    send(id, t)  you, as the side the panel says

The models are asked through the OpenAI-compatible endpoint (llm.ini [OpenAI]
BaseUrl): mockfloww.pyw sets client.API_OVERRIDE = "openai" for its process.

Migration: migrate() brings TestFlow's chats (state.json) and the Arena's matches
(arena.json) in once, their 1-10 scores as stars (ceil(x/2)) with your notes.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/ai/chat_lab/mockfloww/bots", "src/data_harvesting/fan_records", "src/data_harvesting/database", "src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[5] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import random
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
sys.path.insert(0, str(HERE.parent / "bots"))

import convo  # noqa: E402
import fandb  # noqa: E402
import mmadb  # noqa: E402
import mmapaths as UD  # noqa: E402

import ai  # noqa: E402  (bots/ai.py; imports client, suggest, nextmove)

SOURCE = "synthetic"
FORK = "fork"                          # step 6: a real chat up to a message, then the bots
ACCOUNT = "Bot vs bot"                 # the one "account" these are listed under
MAX_RUN = 40                           # the approved design: "Run = until Stop or 40 messages"
FAN_NAMES = ["Steven Martin", "Adrian Crawley", "Jason Holmes", "Daniel Price",
             "Tom Becker", "Ryan Walsh", "Chris Doyle", "Mike Majerus"]


# ------------------------------------------------------------------ options --
def voices() -> list[dict]:
    """The persona cards her co-chatter can speak as (as the Arena listed them)."""
    cards = ai.S.persona_cards()
    cat = [c for c in cards if not c["codes"]]
    cat.sort(key=lambda c: c["key"] != ai.S.DEFAULT_PERSONA)
    return ([{"account": c["key"], "name": f"{c['name']} (category)"} for c in cat]
            + [{"account": c["codes"][0], "name": c["name"]} for c in cards if c["codes"]])


def options() -> dict:
    """What the panel's three pickers offer."""
    fans = [{"id": p["id"], "label": f"Bot: {p['name'].lower()} ({p['about'].split(',')[0]})"}
            for p in ai.personas()]
    fans += [{"id": "random", "label": "Bot: random persona"}, {"id": "you", "label": "You type as him"}]
    hers = [{"id": "co:" + v["account"], "label": f"Bot: co-chatter · {v['name']}"} for v in voices()]
    hers += [{"id": "agent", "label": "Bot: agent (older)"}, {"id": "you", "label": "You type as her"}]
    names, why = ai.installed_models()
    return {"fans": fans, "hers": hers, "models": names, "default_model": ai.client.model(),
            "models_error": why}


def _bots(fan: str, her: str, model: str, old: dict | None = None) -> dict:
    b = dict(old or {"tier": 0, "next_ppv": "", "direction": ""})
    f = dict(b.get("fan") or {})
    if fan == "you":
        f.update(who="you")
    else:
        if fan == "random":
            fan = random.choice([p["id"] for p in ai.personas()])
        f.update(who="bot", persona=fan or "regular")
    f.setdefault("name", random.choice(FAN_NAMES))
    h = {"who": "you"} if her == "you" else (
        {"who": "bot", "engine": "agent"} if her == "agent" else
        {"who": "bot", "engine": "co", "account": her.split(":", 1)[1] if ":" in her else ""})
    b.update(fan=f, her=h, model=model or "")
    return b


def picks(bots: dict) -> dict:
    """A chat's bots as the panel's picker ids."""
    f, h = bots.get("fan") or {}, bots.get("her") or {}
    return {"fan": "you" if f.get("who") == "you" else f.get("persona", "regular"),
            "her": "you" if h.get("who") == "you" else
                   "agent" if h.get("engine") == "agent" else "co:" + h.get("account", ""),
            "model": bots.get("model", "")}


# ------------------------------------------------------------------- source --
class Synthetic:
    def __init__(self, log=print):
        self._log = log
        self._lock = threading.RLock()
        self.version = 0
        self._rev: dict[int, int] = {}          # bumped by you; a reply written for an older chat is dropped
        self._stop = threading.Event()
        self.run_state = {"conv": None, "busy": "", "error": "", "status": "", "turns": 0, "running": False}

    def _db(self):
        return mmadb.connect()

    def _changed(self):
        self.version += 1

    # ---- list and chat (the page) ---------------------------------------------
    def fans(self, source: str = SOURCE) -> list[dict]:
        """Bot chats (source "synthetic"), or forks ("fork": listed under the real
        chat's account, named after its fan and the message it forked at)."""
        db = self._db()
        try:
            stats = {r["conv_id"]: r for r in db.execute(
                "SELECT conv_id, count(*) AS n, sum(who='fan') AS fan_n, sum(price IS NOT NULL) AS ppv,"
                " sum(paid = 1) AS paid, sum(origin != 'real') AS ai FROM messages m"
                " JOIN conversations c ON c.id = m.conv_id WHERE c.source = ? AND m.orphan = 0"
                " GROUP BY conv_id", (source,))}
            graded = {r[0] for r in db.execute(
                "SELECT DISTINCT m.conv_id FROM feedback f JOIN messages m ON m.id = f.message_id")}
            out = []
            for c in db.execute("SELECT c.*, a.name AS account FROM conversations c"
                                " LEFT JOIN accounts a ON a.id = c.account_id WHERE c.source = ?"
                                " ORDER BY c.last_seen DESC", (source,)):
                bots = json.loads(c["bots"] or "{}")
                last = db.execute("SELECT who, text FROM messages WHERE conv_id = ? AND orphan = 0"
                                  " ORDER BY seq DESC LIMIT 1", (c["id"],)).fetchone()
                s = stats.get(c["id"])
                f = bots.get("fan") or {}
                name = c["fan_name"] or "?"
                if source == FORK:
                    label = f"{name} · fork at #{self._fork_n(db, c['id'])}" + ("" if c["keep"] else " · not kept yet")
                    account = c["account"] or ACCOUNT
                else:
                    tag = "you" if f.get("who") == "you" else f.get("persona", "")
                    label, account = (f"{name} · {tag}" if tag else name), ACCOUNT
                out.append({
                    "id": c["id"], "kind": source, "account": account, "fan": label,
                    "names": [name], "handle": "", "tags": [], "messages": s["n"] if s else 0,
                    "fan_msgs": s["fan_n"] if s else 0, "timed": s["n"] if s else 0, "islands": 0,
                    "island_msgs": 0, "ppv": s["ppv"] if s else 0, "paid": s["paid"] if s else 0,
                    "ai": s["ai"] if s else 0, "graded": c["id"] in graded, "spend": "", "spend_value": 0,
                    "tier": "", "has_card": False, "has_panel": True, "last_seen": c["last_seen"] or 0,
                    "reads": 0, "preview": (last["text"] or "[PPV]") if last else "",
                    "preview_who": last["who"] if last else "", "status": "", "title": c["title"] or "",
                })
            return out
        finally:
            db.close()

    @staticmethod
    def _fork_n(db, conv_id: int) -> int:
        """How many messages a fork takes from the chat it forked (its fork point's #)."""
        own = db.execute("SELECT count(*) FROM messages WHERE conv_id=? AND island=0 AND orphan=0",
                         (conv_id,)).fetchone()[0]
        return len(convo.messages_of(db, conv_id)) - own

    def chat(self, conv_id: int) -> dict:
        db = self._db()
        try:
            c = db.execute("SELECT c.*, a.name AS account FROM conversations c LEFT JOIN accounts a"
                           " ON a.id = c.account_id WHERE c.id = ? AND c.source IN (?, ?)",
                           (int(conv_id), SOURCE, FORK)).fetchone()
            if not c:
                return {"error": "no such bot chat"}
            msgs = convo.messages_of(db, c["id"])
            ids = [m["id"] for m in msgs]
            stars = {r[0]: r[1] for r in db.execute(
                "SELECT message_id, stars FROM feedback WHERE message_id IN (%s) ORDER BY id"
                % ",".join("?" * len(ids)), ids)} if ids else {}
            turns = []
            for m in msgs:
                t = fandb.row_turn(m)
                t.update(mid=m["id"], origin=m["origin"], model=m["model"])
                if m["price"] is not None and m["paid"] is None:
                    t.pop("paid", None)                  # not decided yet: drawn locked
                if m["at"] and not t.get("time"):
                    t["time"] = time.strftime("%I:%M %p", time.localtime(m["at"])).lstrip("0").lower()
                if m["id"] in stars:
                    t["stars"] = stars[m["id"]]
                turns.append(t)
            bots = json.loads(c["bots"] or "{}")
            meta = json.loads(c["meta"] or "{}")
            name = c["fan_name"] or "?"
            fork = c["source"] == FORK
            return {"conv_id": c["id"], "source": c["source"], "account": (c["account"] or ACCOUNT) if fork else ACCOUNT,
                    "fan": name, "names": [name], "first_seen": c["first_seen"], "last_seen": c["last_seen"],
                    "reads": 0, "turns": turns, "islands": [], "bots": bots, "picks": picks(bots),
                    "title": c["title"] or "", "handoff": meta.get("handoff", ""), "panel": {}, "panel_log": [],
                    "fork_of": c["fork_of"], "fork_n": self._fork_n(db, c["id"]) if fork else 0,
                    "kept": bool(c["keep"])}
        finally:
            db.close()

    # ---- making and changing a bot chat ----------------------------------------
    def new(self, fan: str, her: str, model: str = "", opener: str = "mass") -> int:
        """A new bot chat. opener "mass": it starts from one of her real mass openers
        (as a sub replying to a mass), the way most of her chats start; "cold": empty."""
        bots = _bots(fan, her, model)
        db = self._db()
        try:
            with db:
                cid = convo.new_conversation(db, SOURCE, title="", bots=bots, fan_name=bots["fan"]["name"])
                hook = ai.archive_mass() if opener == "mass" else ""
                if hook:
                    convo.add_message(db, cid, "model", hook, origin="real", sender="mass")
        finally:
            db.close()
        self._changed()
        return cid

    def fork(self, conv_id: int, msg_id: int, fan: str, her: str, model: str = "") -> int:
        """Mockfloww step 6: chat `conv_id` (any source, a fork too) up to and including
        message `msg_id`, then the bots. Starts unkept: grade or pick anything in it and
        it stays, otherwise sweep() deletes it when Mockfloww closes."""
        db = self._db()
        try:
            with db:
                key = db.execute("SELECT key FROM messages WHERE id=?", (int(msg_id),)).fetchone()
                if not key:
                    raise ValueError("no such message")
                bots = _bots(fan, her, model)
                src = db.execute("SELECT fan_name FROM conversations WHERE id=?", (int(conv_id),)).fetchone()
                bots["fan"]["name"] = (src["fan_name"] if src else "") or bots["fan"]["name"]
                fid = convo.fork(db, int(conv_id), key[0], bots=bots)
        finally:
            db.close()
        self._changed()
        return fid

    def set_bots(self, conv_id: int, fan: str, her: str, model: str) -> dict:
        db = self._db()
        try:
            with db:
                c = db.execute("SELECT bots FROM conversations WHERE id = ? AND source IN (?, ?)",
                               (int(conv_id), SOURCE, FORK)).fetchone()
                if not c:
                    return {}
                b = _bots(fan, her, model, json.loads(c["bots"] or "{}"))
                db.execute("UPDATE conversations SET bots = ? WHERE id = ?", (json.dumps(b, ensure_ascii=False), int(conv_id)))
        finally:
            db.close()
        self._changed()
        return b

    def delete(self, conv_id: int) -> None:
        db = self._db()
        try:
            with db:
                db.execute("DELETE FROM conversations WHERE id = ? AND source IN (?, ?)", (int(conv_id), SOURCE, FORK))
        finally:
            db.close()
        self._changed()

    def edit(self, msg_id: int, text: str) -> dict:
        """Your edit of a bot or fork message (origin becomes human_edited, the first
        text is kept: export makes it a better/worse pair). Recorded chats stay as read."""
        text = (text or "").strip()
        if not text:
            return {"ok": False, "error": "an edit cannot be empty"}
        db = self._db()
        try:
            r = db.execute("SELECT c.source FROM messages m JOIN conversations c ON c.id = m.conv_id"
                           " WHERE m.id=?", (int(msg_id),)).fetchone()
            if not r:
                return {"ok": False, "error": "no such message"}
            if r["source"] not in (SOURCE, FORK):
                return {"ok": False, "error": "recorded chats are read-only: fork it, or grade it with a rewrite"}
            with db:
                convo.edit_message(db, int(msg_id), text)
        finally:
            db.close()
        self._changed()
        return {"ok": True}

    # ---- forks: the list, the pair, the sweep -----------------------------------
    def forks_of(self, conv_id: int) -> list[dict]:
        """The forks made from this chat (and, for a fork, from the chat it forked),
        for the panel's "Forks of this chat"."""
        db = self._db()
        try:
            base = db.execute("SELECT id, fork_of FROM conversations WHERE id=?", (int(conv_id),)).fetchone()
            if not base:
                return []
            root = base["fork_of"] or base["id"]
            out = []
            for c in db.execute("SELECT * FROM conversations WHERE fork_of=? ORDER BY created_at", (root,)):
                bots = json.loads(c["bots"] or "{}")
                st = db.execute("SELECT max(f.stars) FROM feedback f JOIN messages m ON m.id = f.message_id"
                                " WHERE m.conv_id=?", (c["id"],)).fetchone()[0]
                pr = db.execute("SELECT chosen FROM pairs WHERE fork_id=?", (c["id"],)).fetchone()
                out.append({"id": c["id"], "at": self._fork_n(db, c["id"]), "model": bots.get("model") or "default",
                            "stars": st or 0, "chosen": pr["chosen"] if pr else None, "kept": bool(c["keep"]),
                            "open": c["id"] == int(conv_id)})
            return out
        finally:
            db.close()

    def pair(self, conv_id: int) -> dict | None:
        """At the fork point: what she really sent next vs what the AI sent."""
        db = self._db()
        try:
            r = db.execute("SELECT id, real_text, ai_text, model, chosen FROM pairs WHERE fork_id=?",
                           (int(conv_id),)).fetchone()
            return dict(r) if r else None
        finally:
            db.close()

    def choose(self, conv_id: int, which: str) -> dict:
        db = self._db()
        try:
            r = db.execute("SELECT id FROM pairs WHERE fork_id=?", (int(conv_id),)).fetchone()
            if not r:
                return {"ok": False, "error": "no pair yet: the AI has not answered at the fork point"}
            with db:
                convo.choose(db, r["id"], which)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        finally:
            db.close()
        self._changed()
        return {"ok": True}

    def sweep(self) -> int:
        """Keep graded only (Silly 2026-12-04): every fork nothing was graded or picked
        in goes. Its pair stays, with its own text, for training."""
        db = self._db()
        try:
            with db:
                n = convo.sweep_forks(db)
        finally:
            db.close()
        if n:
            self._changed()
            self._log(f"swept {n} ungraded fork(s)")
        return n

    # ---- the chat as the players read it ---------------------------------------
    def _match(self, db, conv_id: int) -> dict | None:
        """The Arena's match shape, which ai.py and suggest read."""
        c = db.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        if not c:
            return None
        bots = json.loads(c["bots"] or "{}")
        msgs = []
        for m in convo.messages_of(db, conv_id):
            extra = json.loads(m["extra"] or "{}")
            d = {"id": m["id"], "who": "fan" if m["who"] == "fan" else "her", "text": m["text"] or "", "kind": "text",
                 "own": m["conv_id"] == conv_id}       # False: the real part of a fork, never changed
            if m["price"] is not None:
                d["kind"] = "ppv"
                d["ppv"] = {"price": m["price"], "paid": m["paid"] == 1, "decided": m["paid"] is not None or m["conv_id"] != conv_id,
                            "content": extra.get("ppv_content", ""), "tier": extra.get("ppv_tier", 0)}
            msgs.append(d)
        f = bots.get("fan") or {}
        return {"id": conv_id, "bots": bots, "tier": int(bots.get("tier", 0)),
                "next_ppv": bots.get("next_ppv", ""), "direction": bots.get("direction", ""),
                "fan": {"name": c["fan_name"] or f.get("name", "?"), "persona": f.get("persona", "regular"),
                        "model": bots.get("model", "")},
                "her": dict(bots.get("her") or {}, model=bots.get("model", "")), "messages": msgs}

    @staticmethod
    def next_speaker(match: dict) -> str:
        return "her" if match["messages"] and match["messages"][-1]["who"] == "fan" else "fan"

    def turn_of(self, conv_id: int) -> dict:
        """Whose turn, and is it a bot's."""
        db = self._db()
        try:
            m = self._match(db, int(conv_id))
        finally:
            db.close()
        if not m:
            return {"who": "", "bot": False}
        who = self.next_speaker(m)
        return {"who": who, "bot": (m["bots"].get(who) or {}).get("who", "bot") == "bot"}

    # ---- one move ---------------------------------------------------------------
    def step(self, conv_id: int) -> tuple[bool, str]:
        """One message (or burst) from whoever's turn it is. (added, why not)."""
        conv_id = int(conv_id)
        with self._lock:
            if self.run_state["busy"]:
                return False, "a bot is already writing"
            db = self._db()
            try:
                match = self._match(db, conv_id)
            finally:
                db.close()
            if not match:
                return False, "no such bot chat"
            who = self.next_speaker(match)
            if (match["bots"].get(who) or {}).get("who") == "you":
                return False, f"your turn: type as {'him' if who == 'fan' else 'her'}"
            rev = self._rev.get(conv_id, 0)
            self.run_state.update(busy=who, error="", conv=conv_id)
            self._changed()
        try:
            if who == "fan":
                msgs, err = _fan_turn(match)
            elif match["her"].get("engine") == "agent":
                msgs, err = _her_agent(match)
            else:
                msgs, err = _her_co(match)
        except Exception as e:                       # a crash says so, never "typing…" forever
            msgs, err = [], f"{e.__class__.__name__}: {e}"
        with self._lock:
            self.run_state["busy"] = ""
            self._changed()
            if self._rev.get(conv_id, 0) != rev:
                return False, "you changed the chat while it was writing; dropped"
            if err or not msgs:
                self.run_state["error"] = f"{who}: {err or 'nothing written'}"
                return False, self.run_state["error"]
            self._write(conv_id, match, who, msgs)
            if msgs[0].get("kind") == "handoff":
                return False, "her co-chatter handed this one to you: " + msgs[0]["text"]
            return True, ""

    def _write(self, conv_id: int, match: dict, who: str, msgs: list[dict]) -> None:
        db = self._db()
        try:
            with db:
                bots = match["bots"]
                if msgs[0].get("kind") == "handoff":
                    meta = json.loads(db.execute("SELECT meta FROM conversations WHERE id=?", (conv_id,)).fetchone()[0] or "{}")
                    meta["handoff"] = msgs[0]["text"]
                    db.execute("UPDATE conversations SET meta=? WHERE id=?", (json.dumps(meta, ensure_ascii=False), conv_id))
                    return
                if who == "fan" and msgs[0].get("bought") is not None:
                    open_ppv = next((m for m in reversed(match["messages"])
                                     if m["kind"] == "ppv" and not m["ppv"]["decided"] and m.get("own", True)), None)
                    if open_ppv:
                        db.execute("UPDATE messages SET paid=? WHERE id=?", (1 if msgs[0]["bought"] else 0, open_ppv["id"]))
                        if msgs[0]["bought"]:
                            bots["tier"] = max(int(bots.get("tier", 0)), int(open_ppv["ppv"].get("tier") or 0))
                if who == "her":
                    bots["direction"] = ""           # a direction is for one reply
                db.execute("UPDATE conversations SET bots=?, meta=json_remove(coalesce(meta,'{}'), '$.handoff')"
                           " WHERE id=?", (json.dumps(bots, ensure_ascii=False), conv_id))
                for m in msgs:
                    extra = {k: m[k] for k in ("flags", "notes", "read", "engine") if m.get(k)}
                    fields = {}
                    if m.get("kind") == "ppv":
                        p = m["ppv"]
                        fields.update(price=str(p["price"]), media="ppv")
                        extra.update(ppv_content=p.get("content", ""), ppv_tier=p.get("tier", 0))
                    convo.add_message(db, conv_id, "fan" if who == "fan" else "model", m["text"], origin="ai",
                                      model=m.get("model", ""), prompt=m.get("prompt", ""),
                                      extra=json.dumps(extra, ensure_ascii=False) if extra else None, **fields)
                if who == "her":
                    convo.make_pair(db, conv_id)     # a fork: her AI reply vs her real one (None otherwise)
        finally:
            db.close()
        self._changed()

    def send(self, conv_id: int, text: str, who: str = "") -> dict:
        """You, typing in the chat: as the side set to "You", else as her (stepping in)."""
        text = (text or "").strip()
        if not text:
            return {"ok": False, "error": "nothing to send"}
        conv_id = int(conv_id)
        db = self._db()
        try:
            c = db.execute("SELECT bots FROM conversations WHERE id=? AND source IN (?, ?)",
                           (conv_id, SOURCE, FORK)).fetchone()
            if not c:
                return {"ok": False, "error": "no such bot chat"}
            bots = json.loads(c["bots"] or "{}")
            if not who:
                who = "fan" if (bots.get("fan") or {}).get("who") == "you" and \
                    (bots.get("her") or {}).get("who") != "you" else "her"
            with db:
                for line in [l for l in text.splitlines() if l.strip()]:
                    convo.add_message(db, conv_id, "fan" if who == "fan" else "model", line.strip(), origin="real")
        finally:
            db.close()
        with self._lock:
            self._rev[conv_id] = self._rev.get(conv_id, 0) + 1
        self._changed()
        return {"ok": True, "as": who}

    # ---- running ----------------------------------------------------------------
    def run(self, conv_id: int, limit: int = MAX_RUN) -> dict:
        with self._lock:
            if self.run_state["running"]:
                return {"ok": False, "error": "already running"}
            self._stop.clear()
            self.run_state.update(running=True, conv=int(conv_id), turns=0, status="running", error="")
            self._changed()
        threading.Thread(target=self._loop, args=(int(conv_id), limit), daemon=True).start()
        return {"ok": True}

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            if self.run_state["running"]:
                self.run_state["status"] = "stopping after this message"
            self._changed()

    def _loop(self, conv_id: int, limit: int) -> None:
        why = ""
        try:
            n = 0
            while not self._stop.is_set():
                if n >= limit:
                    why = f"stopped after {limit} messages"
                    break
                added, err = self.step(conv_id)
                if not added:
                    why = err
                    break
                n += 1
                with self._lock:
                    self.run_state["turns"] = n
                self._stop.wait(0.5)
            else:
                why = why or "stopped"
        finally:
            with self._lock:
                self.run_state.update(running=False, status=why or "stopped")
                self._changed()
            self._log(f"run {conv_id}: {why or 'stopped'}")


# ------------------------------------------------------------- the players --
# Ported from the Arena (tools/testflow/arena.py, 2026-10-27); same calls into ai.py
# and suggest.py, so the bots behave exactly as they did there.
def _fan_turn(match: dict) -> tuple[list[dict], str]:
    snap = json.loads(json.dumps({"fan": match["fan"], "tier": match["tier"], "messages": match["messages"]}))
    text, bought, err, _ctx = ai.fan_reply(snap, match["fan"].get("model", ""))
    if err:
        return [], err
    lines = [l for l in text.splitlines() if l.strip()] or ([text] if text else [])
    model = match["fan"].get("model") or ai.client.model()
    prompt = f"fan.md · {match['fan'].get('persona', 'regular')}"
    return ([{"text": l, "model": model, "prompt": prompt, **({"bought": bought} if i == 0 else {})}
             for i, l in enumerate(lines)], "")


def _turns(match: dict) -> list:
    out = []
    for m in match["messages"]:
        who = "fan" if m["who"] == "fan" else "model"
        if m["kind"] == "ppv":
            p = m["ppv"]
            out.append(ai.T.Turn(who=who, text=m.get("text", ""), box=(0, 0, 0, 0),
                                 price=str(p.get("price", "")), paid=bool(p.get("paid"))))
        elif m.get("text"):
            out.append(ai.T.Turn(who=who, text=m["text"], box=(0, 0, 0, 0)))
    return out


def _her_co(match: dict) -> tuple[list[dict], str]:
    model = match["her"].get("model", "")
    account = match["her"].get("account", "")
    with ai._gpu:
        ai.client.MODEL_OVERRIDE = model
        try:
            out, err = ai.S.suggest(_turns(match), "co", int(match["tier"]), match.get("next_ppv", ""),
                                    match.get("direction", ""), 1, account)
            send = list(getattr(ai.S.suggest, "send", out))
            notes = list(getattr(ai.S.suggest, "notes", [[]]))
            hand = list(getattr(ai.S.suggest, "handoff", [""]))
            flags = list(getattr(ai.S.suggest, "flags", [[]]))
        finally:
            ai.client.MODEL_OVERRIDE = ""
    if not out:
        return [], err or "the model returned nothing"
    meta = {"engine": "co", "model": model or ai.client.model(), "prompt": f"cochatter.md · {account or 'default'}",
            "notes": notes[0] if notes else [], "flags": flags[0] if flags else []}
    if hand and hand[0]:
        return [{"text": hand[0], "kind": "handoff", **meta}], ""
    return [{"text": l, **meta} for l in send[0].splitlines() if l.strip()], ""


def _her_agent(match: dict) -> tuple[list[dict], str]:
    model = match["her"].get("model") or ai.client.model()
    chat = {"fan": match["fan"], "tier": match["tier"], "messages": match["messages"]}
    r = ai.her_reply(json.loads(json.dumps(chat)), model)
    meta = {"engine": "agent", "model": model, "prompt": "nextmove + suggest", "flags": r.get("flags", []),
            "read": r.get("read") or {}}
    if not r["text"]:
        if r["error"].startswith("she'd hand"):
            return [{"text": r["error"].split(": ", 1)[-1], "kind": "handoff", **meta}], ""
        return [], r["error"] or "no reply"
    lines = [l for l in r["text"].splitlines() if l.strip()]
    out = []
    if r.get("ppv"):
        out.append({"text": lines[0], "kind": "ppv", "ppv": r["ppv"], **meta})
        lines = lines[1:]
    out += [{"text": l, **meta} for l in lines]
    return out, ""


# --------------------------------------------------------------- migration --
MIGRATED = "migrated_testflow"


def migrate(db, folder: Path | None = None) -> dict:
    """TestFlow's chats and the Arena's matches into mma.db, once. Their 1-10 scores
    become stars (ceil(x/2)); your notes come along. Re-running does nothing."""
    folder = Path(folder or UD.TESTFLOW)
    if db.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATED,)).fetchone():
        return {"skipped": "already migrated"}
    out = {"chats": 0, "messages": 0, "grades": 0, "notes": 0}
    ratings = []
    try:
        ratings = [json.loads(l) for l in (folder / "ratings.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        pass

    def note_for(chat_id, text):
        for r in ratings:
            if r.get("chat_id") == chat_id and r.get("kind") in ("reply", "message") and text and \
                    str(r.get("text", "")).startswith(text[:40]):
                return r.get("note", ""), float(r.get("ts") or 0)
        return "", 0.0

    def one(kind, c, fan, her_bot):
        msgs = [m for m in c.get("messages", []) if m.get("kind") != "handoff"]
        if not msgs:
            return
        bots = {"fan": {"who": "bot" if any(m["who"] == "fan" and m.get("by") == "ai" for m in msgs) else "you",
                        "persona": fan.get("persona", "regular"), "name": fan.get("name", "?")},
                "her": her_bot, "model": "", "tier": int(c.get("tier", 0)), "next_ppv": "", "direction": ""}
        cid = convo.new_conversation(db, SOURCE, title=f"{kind} {c['id']}", bots=bots, fan_name=fan.get("name", "?"))
        db.execute("UPDATE conversations SET first_seen=?, created_at=? WHERE id=?",
                   (c.get("created") or msgs[0].get("ts"), c.get("created") or msgs[0].get("ts"), cid))
        out["chats"] += 1
        for m in msgs:
            fields = {"key": f"{kind[:2].lower()}.{m['id']}", "at": m.get("ts") or time.time()}
            if m.get("by") == "mass":
                fields["sender"] = "mass"
            if m.get("kind") == "ppv" and m.get("ppv"):
                p = m["ppv"]
                fields.update(price=str(p.get("price", "")), media="ppv",
                              paid=(1 if p.get("paid") else 0) if p.get("decided") or p.get("paid") else None)
            extra = {k: m[k] for k in ("flags", "notes", "read", "engine") if m.get(k)}
            mid = convo.add_message(db, cid, "fan" if m["who"] == "fan" else "model", m.get("text", ""),
                                    origin="ai" if m.get("by") == "ai" else "real", model=m.get("model", ""),
                                    extra=json.dumps(extra, ensure_ascii=False) if extra else None, **fields)
            out["messages"] += 1
            ann = m.get("ann") or {}
            score = m.get("score") if m.get("score") is not None else ann.get("score")
            if score is None and not ann:
                continue                             # only a rated message takes a rating's note
            note, ts = note_for(c["id"], m.get("text", ""))
            note = note or ann.get("note", "")
            if score is not None or note:
                db.execute("INSERT INTO feedback(message_id, stars, note, rewrite, by, at) VALUES (?,?,?,?,?,?)",
                           (mid, convo.stars_from_ten(score), note or None, None, "silly",
                            ts or ann.get("ts") or m.get("ts")))
                out["grades"] += 1
        for r in ratings:                            # a whole-chat rating: a note on the chat
            if r.get("kind") == "conversation" and r.get("chat_id") == c["id"]:
                text = (f"TestFlow rating: overall {r.get('overall')}/10, fan realism {r.get('fan_realism')}/10."
                        + (f" Went wrong: {r['went_wrong']}" if r.get("went_wrong") else ""))
                db.execute("INSERT INTO notes(conv_id, text, written_at, by) VALUES (?,?,?,?)",
                           (cid, text, float(r.get("ts") or 0), "silly"))
                out["notes"] += 1
        db.execute("UPDATE conversations SET last_seen=? WHERE id=?", (msgs[-1].get("ts") or time.time(), cid))

    with db:
        try:
            st = json.loads((folder / "state.json").read_text(encoding="utf-8"))
            chats = st.get("chats", {})
            for c in (chats.values() if isinstance(chats, dict) else chats):
                one("TestFlow", c, c.get("fan") or {}, {"who": "you"})
        except (OSError, ValueError):
            pass
        try:
            ar = json.loads((folder / "arena.json").read_text(encoding="utf-8"))
            for c in ar.get("matches", {}).values():
                h = c.get("her") or {}
                one("Arena", c, c.get("fan") or {}, {"who": "bot", "engine": h.get("engine", "co"),
                                                      "account": h.get("account", "")})
        except (OSError, ValueError):
            pass
        db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (MIGRATED, json.dumps(out)))
    return out
