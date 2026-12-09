"""
sources/real.py — Mockfloww's REAL source: the chats MMA recorded, out of mma.db.

The page (ui/view.js, Fan Viewer's page grown up) asks for the same two shapes Fan
Viewer's own backend gave it, so nothing about how a chat is DRAWN changed:

    fans(source)    one summary per conversation of that source (fanfile | shiftlog)
    chat(conv_id)   the conversation as its file's JSON (fandb.rebuild: exact), plus
                    per message: its mma.db id ("mid"), origin, model and latest stars

The recorders still write FILES (nothing is switched over yet), so refresh() imports
whatever changed since the last look (fandb.import_all skips unchanged files by
size+mtime, about a quarter of a second for every file). Mockfloww calls it on a
timer; the page then sees the new data on its next poll.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/data_harvesting/fan_records", "src/data_harvesting/database",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[5] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
sys.path.insert(0, str(ROOT / "src" / "ai" / "engine"))

import fandb  # noqa: E402
import fanstore  # noqa: E402
import mmadb  # noqa: E402

SOURCES = {"fans": "fanfile", "shift": "shiftlog", "video": "video"}   # the page's names -> fandb's


class RealSource:
    def __init__(self, db_path: Path | None = None, log=print):
        self._path = db_path
        self._log = log
        self._lock = threading.Lock()
        self.version = 0                                # goes up when an import changed anything
        self.last = {}

    def _db(self):
        return mmadb.connect(self._path)

    # ---------------------------------------------------------------- refresh --
    def refresh(self) -> dict:
        """Import what changed in the fan files and the shift log."""
        with self._lock:
            db = self._db()
            try:
                r = fandb.import_all(db)
            finally:
                db.close()
        changed = sum(v.get("new", 0) + v.get("updated", 0) + v.get("gone", 0)
                      for v in r.values() if isinstance(v, dict))
        if changed or not self.version:
            self.version += 1
            self._log(f"import: {changed} conversation(s) changed ({r.get('seconds')}s)")
        self.last = r
        return r

    # ------------------------------------------------------------------- list --
    def fans(self, page_source: str = "fans") -> list[dict]:
        source = SOURCES.get(page_source, "fanfile")
        db = self._db()
        try:
            stats = {r["conv_id"]: r for r in db.execute(
                "SELECT conv_id, count(*) AS n, sum(who='fan') AS fan_n, sum(time IS NOT NULL) AS timed,"
                " sum(island > 0) AS island_n, sum(price IS NOT NULL) AS ppv, sum(paid = 1) AS paid,"
                " sum(origin != 'real') AS ai"
                " FROM messages m JOIN conversations c ON c.id = m.conv_id"
                " WHERE c.source = ? AND m.orphan = 0 GROUP BY conv_id", (source,))}
            last = {r["conv_id"]: r for r in db.execute(
                "SELECT m.conv_id, m.who, m.text FROM messages m JOIN conversations c ON c.id = m.conv_id"
                " JOIN (SELECT conv_id, max(seq) AS s FROM messages WHERE island = 0 AND orphan = 0"
                "       GROUP BY conv_id) x ON x.conv_id = m.conv_id AND x.s = m.seq"
                " WHERE c.source = ? AND m.island = 0 AND m.orphan = 0", (source,))}
            cards = {r[0] for r in db.execute("SELECT conv_id FROM notes WHERE by = 'autonote'")}
            graded = {r[0] for r in db.execute(
                "SELECT DISTINCT m.conv_id FROM feedback f JOIN messages m ON m.id = f.message_id")}
            out = []
            for c in db.execute("SELECT c.*, a.name AS account, f.handle FROM conversations c"
                                " LEFT JOIN accounts a ON a.id = c.account_id LEFT JOIN fans f ON f.id = c.fan_id"
                                " WHERE c.source = ?", (source,)):
                meta = json.loads(c["meta"] or "{}")
                s = stats.get(c["id"])
                lm = last.get(c["id"])
                if source == "fanfile":
                    spend = (meta.get("insights") or {}).get("Total spend", "")
                    name = f"{(meta.get('names') or ['?'])[0]} @{c['handle'] or ''}"
                else:
                    fields = ((meta.get("panel") or {}).get("insights") or {}).get("fields") or {}
                    spend = fields.get("Total spend", "")
                    name = c["fan_name"] or "?"
                    if source == "video" and c["title"]:
                        name += "  · " + c["title"]               # which recording it came from
                value = fanstore.spend_value(spend)
                out.append({
                    "id": c["id"], "kind": "fan" if source == "fanfile" else "shift",
                    "account": c["account"] or "", "fan": name, "names": meta.get("names") or [],
                    "handle": c["handle"] or "", "tags": meta.get("tags") or [],
                    "messages": s["n"] if s else 0, "fan_msgs": s["fan_n"] if s else 0,
                    "timed": s["timed"] if s else 0, "islands": len(meta.get("islands") or []),
                    "island_msgs": s["island_n"] if s else 0, "ppv": s["ppv"] if s else 0,
                    "paid": s["paid"] if s else 0, "ai": s["ai"] if s else 0, "graded": c["id"] in graded,
                    "spend": spend, "spend_value": value, "tier": fanstore.tier(value),
                    "has_card": c["id"] in cards, "has_panel": source == "fanfile" or bool(meta.get("panel")),
                    "last_seen": c["last_seen"] or 0, "reads": meta.get("reads", 0),
                    "preview": ((lm["text"] or "[media]") if lm else ""), "preview_who": lm["who"] if lm else "",
                    "status": "",
                })
            return out
        finally:
            db.close()

    # ------------------------------------------------------------------- chat --
    def chat(self, conv_id: int) -> dict:
        db = self._db()
        try:
            c = db.execute("SELECT c.*, f.handle, a.name AS account FROM conversations c"
                           " LEFT JOIN fans f ON f.id = c.fan_id LEFT JOIN accounts a ON a.id = c.account_id"
                           " WHERE c.id = ?", (int(conv_id),)).fetchone()
            if not c:
                return {"error": "no such conversation"}
            d = fandb.rebuild(db, c["id"])
            rows = db.execute("SELECT id, island, origin, model, prompt FROM messages"
                              " WHERE conv_id = ? AND orphan = 0 ORDER BY island, seq", (c["id"],)).fetchall()
            stars = {r[0]: r[1] for r in db.execute(
                "SELECT f.message_id, f.stars FROM feedback f JOIN messages m ON m.id = f.message_id"
                " WHERE m.conv_id = ? ORDER BY f.id", (c["id"],))}          # newest grade wins
            by_island: dict[int, list] = {}
            for r in rows:
                by_island.setdefault(r["island"], []).append(r)

            def mark(turns, island):
                for t, r in zip(turns, by_island.get(island, [])):
                    t["mid"], t["origin"], t["model"] = r["id"], r["origin"], r["model"]
                    if r["id"] in stars:
                        t["stars"] = stars[r["id"]]
            mark(d.get("turns") or [], 0)
            for i, isl in enumerate(d.get("islands") or [], 1):
                mark(isl.get("turns") or [], i)
            d["conv_id"] = c["id"]
            # The account as fans() names it: accounts are one row per name, case-blind
            # ("HaIL" in a file, "Hail" in the table), and the page matches on it.
            d["account"] = c["account"] or d.get("account", "")
            if c["source"] != "fanfile":
                return d
            # A fan file, as Fan Viewer showed it: day -> date, media -> a picture path.
            rel = Path(c["src"]).parent.as_posix()

            def turn(t):
                if t.get("day") and not t.get("date"):
                    t["date"] = t["day"]
                if t.get("media"):
                    t["media_img"] = f"fans:{rel}/{t['media']}"
                return t
            card = db.execute("SELECT text FROM notes WHERE conv_id = ? AND by = 'autonote'",
                              (c["id"],)).fetchone()
            ins = {k: v for k, v in (d.get("insights") or {}).items() if k != "at"}
            name = (d.get("names") or ["?"])[0]
            return {**d, "fan": f"{name} @{d.get('handle', '')}", "card": card[0] if card else "", "fields": ins,
                    "tier": fanstore.tier(fanstore.spend_value(ins.get("Total spend", ""))),
                    "turns": [turn(t) for t in d.get("turns", [])],
                    "islands": [dict(i, turns=[turn(t) for t in i.get("turns", [])]) for i in d.get("islands", [])],
                    "panel": {}, "panel_log": [], "tags": d.get("tags", []), "notes": d.get("notes", "")}
        finally:
            db.close()

    # ------------------------------------------------------------------ media --
    def media_path(self, rel: str) -> Path | None:
        """A kept picture on disk (fan files: <root>/<acct>/<handle>/media/x.jpg; the
        shift log: its media folder). Only paths inside those folders."""
        import shiftlog
        if rel.startswith("fans:"):
            base = fanstore.root().resolve()
            p = (base / rel[5:]).resolve()
        else:
            base = shiftlog.MEDIA.resolve()
            p = (shiftlog.MEDIA / rel).resolve()
        if base not in p.parents or p.suffix != ".jpg":
            return None
        return p
