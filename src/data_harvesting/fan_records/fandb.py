"""
fandb.py — every chat MMA recorded, in mma.db. Mockfloww step 1.

Silly, 2026-12-04 (Mockfloww plan, "ok!"): the fan files become a database, in ONE
file with everything else (mma.db, userdata/data), AI conversations beside the real
ones. Step 1 is import + parity test only: nothing reads from here yet, every
program still reads the files, and the files are never written.

Two sources today, each file one conversation:

    fanfile    D:/FanData/<account>/<handle>/fan.json   (lore_gatherer fan recorder;
               notes from fan.json "notes" and AutoNote's summary.md beside it)
    shiftlog   userdata/data/shiftlog/chats/<account>/<fan>.json  (the old recorder,
               keyed by display name, so these have no @handle and no fan_id)

What is NOT imported: the raw reads (reads.jsonl, shiftlog/reads/), the replay logs
both recorders rebuild their chats from. They stay files; a chat is rebuilt from
them by the recorders, then re-imported here.

PARITY: rebuild(db, conv_id) turns the rows back into the file's JSON, and
tests/mockfloww/test_fandb_parity.py checks that every file comes back EXACTLY
(every turn, every field, every island and panel read). A field this module does
not know goes in `extra` instead of being dropped, so a recorder adding one does
not break parity.

STABLE KEYS: a message's key is a hash of who/text/time/day/date plus how many
identical ones came before it in the same conversation. A re-import updates rows by
key (so a scroll-back that prepends 40 messages renumbers `seq` but keeps every id),
inserts new keys and deletes keys that are gone.

    python fandb.py --import [--fandata D:/FanData] [--shiftlog <chats dir>]
    python fandb.py --stats
    python fandb.py --test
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
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "ai" / "engine"))

import mmadb  # noqa: E402
import mmalog  # noqa: E402
import mmapaths as UD  # noqa: E402

log = mmalog.get("fandb")

# turn field -> the Python type that goes in its column. Anything else (another
# field, or one of these with an unexpected type) goes to `extra`, so nothing is lost.
MSG_COLS = {
    "who": str, "text": str, "reply_to": str, "day": str, "date": str, "time": str, "at": float,
    "sender": str, "price": str, "paid": bool, "liked": bool, "gap_before": bool, "media": str,
    "media_img": str, "ppv_border": str, "verdict": str, "shift": str, "footer": str,
}
PANEL_COLS = {"at": float, "tab": str, "fields": dict, "text": str, "shift": str}
SOURCES = ("fanfile", "shiftlog")


def default_fandata() -> Path:
    import fanstore                       # [FanData] Root in settings.cfg, the recorder's own rule
    return fanstore.root()


def default_shiftlog() -> Path:
    return Path(os.environ.get("MMA_SHIFTLOG_ROOT") or UD.SHIFTLOG) / "chats"


# ------------------------------------------------------------- turn <-> row --
def _fits(v, t) -> bool:
    if t is bool:
        return isinstance(v, bool)
    if t is float:
        return isinstance(v, float)                 # an int stays an int: it goes to extra
    return isinstance(v, t)


def turn_row(turn: dict) -> tuple[dict, dict]:
    cols, extra = {}, {}
    for k, v in turn.items():
        t = MSG_COLS.get(k)
        if t is not None and _fits(v, t):
            cols[k] = int(v) if t is bool else v
        else:
            extra[k] = v
    return cols, extra


def row_turn(row) -> dict:
    out = {}
    for k, t in MSG_COLS.items():
        v = row[k]
        if v is not None:
            out[k] = bool(v) if t is bool else v
    if row["extra"]:
        out.update(json.loads(row["extra"]))
    return out


def keys_for(turns: list[dict], seen: dict) -> list[str]:
    """Stable keys. `seen` counts identical turns across the whole conversation
    (chat and islands), so two "ok"s at the same minute get .0 and .1."""
    out = []
    for t in turns:
        base = "\x1f".join(str(t.get(k) or "") for k in ("who", "text", "time", "day", "date"))
        h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]
        n = seen.get(h, 0)
        seen[h] = n + 1
        out.append(f"{h}.{n}")
    return out


# ------------------------------------------------------------------- import --
def _sig(f: Path) -> str:
    st = f.stat()
    return f"{st.st_size}:{st.st_mtime_ns}"


def _conv_upsert(db, source: str, src: str, d: dict, sig: str) -> int:
    acct = mmadb.account_id(db, d.get("account") or "")
    names = d.get("names") or []
    name = d.get("fan") or (names[-1] if names else None)
    fid = mmadb.fan_id(db, acct, d.get("handle"), name, d.get("last_seen")) if d.get("handle") else None
    meta = {k: v for k, v in d.items() if k not in ("turns", "islands", "panel_log")}
    meta["islands"] = [{k: v for k, v in isl.items() if k != "turns"} for isl in d.get("islands") or []]
    meta["has_panel_log"] = "panel_log" in d
    meta["has_islands"] = "islands" in d
    db.execute(
        "INSERT INTO conversations(source, src, account_id, fan_id, fan_name, first_seen, last_seen, meta, sig)"
        " VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(source, src) DO UPDATE SET account_id=excluded.account_id,"
        " fan_id=excluded.fan_id, fan_name=excluded.fan_name, first_seen=excluded.first_seen,"
        " last_seen=excluded.last_seen, meta=excluded.meta, sig=excluded.sig",
        (source, src, acct, fid, name, d.get("first_seen"), d.get("last_seen"),
         json.dumps(meta, ensure_ascii=False), sig))
    return db.execute("SELECT id FROM conversations WHERE source=? AND src=?", (source, src)).fetchone()[0]


def _messages_upsert(db, cid: int, d: dict) -> int:
    seen: dict = {}
    rows = []
    for island, turns in [(0, d.get("turns") or [])] + [
            (i, isl.get("turns") or []) for i, isl in enumerate(d.get("islands") or [], 1)]:
        for seq, (t, key) in enumerate(zip(turns, keys_for(turns, seen)), 1):
            cols, extra = turn_row(t)
            rows.append((key, island, seq, cols, json.dumps(extra, ensure_ascii=False) if extra else None))
    have = {r[0]: r[1] for r in db.execute("SELECT key, id FROM messages WHERE conv_id=?", (cid,))}
    names = list(MSG_COLS)
    upd, ins = [], []
    for key, island, seq, cols, extra in rows:
        vals = [cols.get(k) for k in names]
        if key in have:
            upd.append((island, seq, *vals, extra, have.pop(key)))
        else:
            ins.append((cid, key, island, seq, *vals, extra))
    if upd:
        db.executemany(f"UPDATE messages SET island=?, seq=?, {', '.join(k + '=?' for k in names)}, extra=?"
                       " WHERE id=?", upd)
    if ins:
        db.executemany(f"INSERT INTO messages(conv_id, key, island, seq, {', '.join(names)}, extra)"
                       f" VALUES ({', '.join('?' * (len(names) + 5))})", ins)
    if have:
        # Gone from the file. Deleted, unless something points at it (a grade, a pair,
        # a fork made at it): then it stays, marked orphan, so that history survives.
        gone = list(have.values())
        q = ",".join("?" * len(gone))
        pinned = {r[0] for r in db.execute(
            f"SELECT message_id FROM feedback WHERE message_id IN ({q}) UNION "
            f"SELECT real_msg_id FROM pairs WHERE real_msg_id IN ({q}) UNION "
            f"SELECT m.id FROM messages m JOIN conversations f ON f.fork_of = m.conv_id AND f.fork_at = m.key"
            f" WHERE m.id IN ({q})", gone * 3)}
        db.executemany("UPDATE messages SET orphan=1 WHERE id=?", [(i,) for i in gone if i in pinned])
        db.executemany("DELETE FROM messages WHERE id=?", [(i,) for i in gone if i not in pinned])
    db.execute(f"UPDATE messages SET orphan=0 WHERE conv_id=? AND orphan=1 AND key IN "
               f"({','.join('?' * len(rows)) or 'NULL'})", (cid, *[r[0] for r in rows]))
    return len(rows)


def _panel_replace(db, cid: int, d: dict) -> None:
    db.execute("DELETE FROM panel_reads WHERE conv_id=?", (cid,))
    rows = []
    for n, p in enumerate(d.get("panel_log") or [], 1):
        cols, extra = {}, {}
        for k, v in p.items():
            t = PANEL_COLS.get(k)
            (cols if t is not None and _fits(v, t) else extra)[k] = v
        rows.append((cid, n, cols.get("at"), cols.get("tab"),
                     json.dumps(cols["fields"], ensure_ascii=False) if "fields" in cols else None,
                     cols.get("text"), cols.get("shift"), json.dumps(extra, ensure_ascii=False) if extra else None))
    db.executemany("INSERT INTO panel_reads(conv_id, n, at, tab, fields, text, shift, extra)"
                   " VALUES (?,?,?,?,?,?,?,?)", rows)


def _notes_replace(db, cid: int, d: dict, folder: Path) -> int:
    db.execute("DELETE FROM notes WHERE conv_id=?", (cid,))
    n = 0
    note = (d.get("notes") or "").strip()
    if note:
        db.execute("INSERT INTO notes(conv_id, text, written_at, by) VALUES (?,?,?,?)",
                   (cid, note, d.get("last_seen"), "fan file"))
        n += 1
    sm = folder / "summary.md"
    if sm.exists():
        at = sm.stat().st_mtime
        try:
            at = json.loads((folder / "note.json").read_text(encoding="utf-8")).get("at") or at
        except (OSError, ValueError):
            pass
        text = sm.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            db.execute("INSERT INTO notes(conv_id, text, written_at, by) VALUES (?,?,?,?)",
                       (cid, text, at, "autonote"))
            n += 1
    return n


def import_file(db, source: str, root: Path, f: Path, force: bool = False, touched: set | None = None,
                prefix: str = "") -> str:
    """One file -> one conversation. 'new' | 'updated' | 'same' | 'bad'."""
    src = prefix + f.relative_to(root).as_posix()
    sig = _sig(f)
    row = db.execute("SELECT id, sig FROM conversations WHERE source=? AND src=?", (source, src)).fetchone()
    if row and row["sig"] == sig and not force:
        return "same"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warn("import", f"{source} {src}: not readable ({e.__class__.__name__}), skipped")
        return "bad"
    cid = _conv_upsert(db, source, src, d, sig)
    if touched is not None:
        touched.add(cid)
    _messages_upsert(db, cid, d)
    _panel_replace(db, cid, d)
    if source == "fanfile":
        _notes_replace(db, cid, d, f.parent)
    return "updated" if row else "new"


SKIP_SHIFT_ACCOUNT = "testflow"


def files(source: str, root: Path) -> list[Path]:
    if not root or not Path(root).exists():
        return []
    pat = "*/*/fan.json" if source == "fanfile" else "*/*.json"       # shiftlog + video: chats/<acct>/<fan>.json
    # The shift log's "TestFlow" account is the chat reader's OCR of TestFlow's own
    # window: AI test chats, not real ones. Mockfloww migrated TestFlow's real data
    # (sources/synthetic.migrate), so these copies stay out (2026-12-04).
    return sorted(f for f in Path(root).glob(pat)
                  if not (source == "shiftlog" and f.parent.name.lower() == SKIP_SHIFT_ACCOUNT))


def import_all(db, fandata: Path | None = None, shiftlog: Path | None = None, force: bool = False) -> dict:
    t = time.time()
    roots = {"fanfile": Path(fandata or default_fandata()), "shiftlog": Path(shiftlog or default_shiftlog())}
    out: dict = {}
    touched: set = set()
    with db:
        for source, root in roots.items():
            c = {"new": 0, "updated": 0, "same": 0, "bad": 0, "gone": 0}
            present = set()
            for f in files(source, root):
                present.add(f.relative_to(root).as_posix())
                c[import_file(db, source, root, f, force, touched)] += 1
            if root.exists():                       # a file deleted since: its conversation goes too
                for r in db.execute("SELECT id, src FROM conversations WHERE source=?", (source,)).fetchall():
                    if r["src"] not in present:
                        pinned = db.execute(
                            "SELECT 1 FROM messages m WHERE m.conv_id=? AND (EXISTS (SELECT 1 FROM feedback f"
                            " WHERE f.message_id=m.id) OR EXISTS (SELECT 1 FROM pairs p WHERE p.real_msg_id=m.id))"
                            " UNION SELECT 1 FROM conversations k WHERE k.fork_of=?", (r["id"], r["id"])).fetchone()
                        if pinned:              # graded / paired / forked: keep it, every message orphaned
                            db.execute("UPDATE messages SET orphan=1 WHERE conv_id=?", (r["id"],))
                            c["kept"] = c.get("kept", 0) + 1
                        else:
                            db.execute("DELETE FROM conversations WHERE id=?", (r["id"],))
                            c["gone"] += 1
            out[source] = c
        out["captions_linked"] = link_captions(db, touched) if touched else 0
    out["seconds"] = round(time.time() - t, 1)
    log.info("import", f"{out}")
    return out


def import_video(db, chats: Path, name: str) -> dict:
    """Rec2Chat (Mockfloww step 4): one converted recording into mma.db as source
    'video'. video2chat writes a shift log into a temp folder; its chats/ come in here
    as `<name>/<acct>/<fan>.json`. Converting the same video again replaces its chats
    (a graded one stays, orphaned, like any real chat)."""
    name = re.sub(r"[^\w.-]+", "_", name).strip("_")[:60] or "video"
    prefix = name + "/"
    c = {"new": 0, "updated": 0, "same": 0, "bad": 0, "gone": 0}
    touched: set = set()
    present = set()
    with db:
        for f in files("video", chats):
            present.add(prefix + f.relative_to(chats).as_posix())
            c[import_file(db, "video", chats, f, True, touched, prefix)] += 1
        for r in db.execute("SELECT id, src FROM conversations WHERE source='video' AND src LIKE ?",
                            (prefix + "%",)).fetchall():
            if r["src"] not in present:
                db.execute("DELETE FROM conversations WHERE id=?", (r["id"],))
                c["gone"] += 1
        db.executemany("UPDATE conversations SET title=? WHERE id=?", [(name, i) for i in touched])
        c["captions_linked"] = link_captions(db, touched) if touched else 0
    log.info("video", f"{name}: {c}")
    return c


def link_captions(db, conv_ids: set | None = None) -> int:
    """A priced model message points at its PPV caption (exact, then fuzzy). Only in
    `conv_ids` when given: a message that matched no caption is not retried on every
    import (that cost 25 s with nothing changed)."""
    P = mmadb._ppvlib()
    q = "SELECT id, text FROM messages WHERE price IS NOT NULL AND who='model' AND caption_id IS NULL"
    args: tuple = ()
    if conv_ids is not None:
        ids = sorted(conv_ids)
        q += f" AND conv_id IN ({','.join('?' * len(ids))})"
        args = tuple(ids)
    todo = db.execute(q, args).fetchall()
    if not todo:
        return 0
    tags = P.learn_tags([r["text"] or "" for r in db.execute(
        "SELECT text FROM messages WHERE price IS NOT NULL")])
    by_norm = {r["norm"]: r["id"] for r in db.execute("SELECT id, norm FROM ppv_captions")}
    memo: dict = {}
    upd = []
    for r in todo:
        text = P.strip_overlay(r["text"] or "", tags)
        if text not in memo:
            cid = by_norm.get(P.norm(text))
            if cid is None:
                hit = mmadb.find_caption(db, text)
                cid = hit["id"] if hit else None
            memo[text] = cid
        if memo[text] is not None:
            upd.append((memo[text], r["id"]))
    db.executemany("UPDATE messages SET caption_id=? WHERE id=?", upd)
    return len(upd)


# ------------------------------------------------------------------ rebuild --
def rebuild(db, conv_id: int) -> dict:
    """The conversation back as the file's JSON. Parity: == json.load(file)."""
    c = db.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    meta = json.loads(c["meta"])
    islands_meta = meta.pop("islands")
    has_panel, has_islands = meta.pop("has_panel_log"), meta.pop("has_islands")
    d = dict(meta)
    msgs = db.execute("SELECT * FROM messages WHERE conv_id=? AND orphan=0 ORDER BY island, seq",
                      (conv_id,)).fetchall()
    d["turns"] = [row_turn(m) for m in msgs if m["island"] == 0]
    if has_islands:
        d["islands"] = []
        for i, im in enumerate(islands_meta, 1):
            d["islands"].append({**im, "turns": [row_turn(m) for m in msgs if m["island"] == i]})
    if has_panel:
        d["panel_log"] = []
        for p in db.execute("SELECT * FROM panel_reads WHERE conv_id=? ORDER BY n", (conv_id,)):
            e = {}
            for k in PANEL_COLS:
                if p[k] is not None:
                    e[k] = json.loads(p[k]) if k == "fields" else p[k]
            if p["extra"]:
                e.update(json.loads(p["extra"]))
            d["panel_log"].append(e)
    return d


def stats(db) -> dict:
    out = {}
    for s in SOURCES:
        out[s] = {
            "conversations": db.execute("SELECT count(*) FROM conversations WHERE source=?", (s,)).fetchone()[0],
            "messages": db.execute("SELECT count(*) FROM messages m JOIN conversations c ON c.id=m.conv_id"
                                   " WHERE c.source=?", (s,)).fetchone()[0],
            "panel_reads": db.execute("SELECT count(*) FROM panel_reads p JOIN conversations c ON c.id=p.conv_id"
                                      " WHERE c.source=?", (s,)).fetchone()[0],
        }
    out["notes"] = db.execute("SELECT count(*) FROM notes").fetchone()[0]
    out["fans"] = db.execute("SELECT count(*) FROM fans").fetchone()[0]
    return out


# --------------------------------------------------------------------- test --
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
        fd = d / "fd" / "CIN" / "u1"
        fd.mkdir(parents=True)
        fan = {"account": "CIN", "handle": "u1", "names": ["Sam"], "tags": [], "notes": "", "first_seen": 1.0,
               "last_seen": 2.0, "reads": 3,
               "turns": [{"who": "fan", "text": "hi", "reply_to": "", "time": "1:00 am", "at": 5.5},
                         {"who": "model", "text": "ok", "reply_to": "", "time": "1:01 am", "paid": False,
                          "price": "10.00", "odd_new_field": [1, 2]},
                         {"who": "model", "text": "ok", "reply_to": "", "time": "1:01 am", "at": 7}],
               "islands": [{"first": 1.0, "last": 1.5, "turns": [{"who": "fan", "text": "earlier", "reply_to": ""}]}]}
        f = fd / "fan.json"
        f.write_text(json.dumps(fan), encoding="utf-8")
        (fd / "summary.md").write_text("INTO: gym", encoding="utf-8")
        sl = d / "sl" / "333"
        sl.mkdir(parents=True)
        chat = {"account": "333", "fan": "-Bill", "first_seen": None, "last_seen": 3.0, "reads": 1, "turns": [],
                "islands": [], "panel": {"insights": {}}, "panel_log": [
                    {"at": 1.5, "tab": "insights", "fields": {"Total spend": "$9"}, "text": "x", "shift": "s",
                     "weird": True}], "shifts": {"s": 1}, "names": ["-Bill"]}
        (sl / "-Bill.json").write_text(json.dumps(chat), encoding="utf-8")
        r = import_all(db, d / "fd", d / "sl")
        ok("imported", (r["fanfile"]["new"], r["shiftlog"]["new"]), (1, 1))
        cid = db.execute("SELECT id FROM conversations WHERE source='fanfile'").fetchone()[0]
        ok("fan file rebuilds exactly", rebuild(db, cid), fan)
        sid = db.execute("SELECT id FROM conversations WHERE source='shiftlog'").fetchone()[0]
        ok("shift log rebuilds exactly", rebuild(db, sid), chat)
        ok("two identical 'ok's get two keys", db.execute(
            "SELECT count(DISTINCT key) FROM messages WHERE text='ok'").fetchone()[0], 2)
        ok("int 'at' kept in extra", db.execute(
            "SELECT extra FROM messages WHERE at IS NULL AND text='ok' AND paid IS NULL").fetchone()[0], '{"at": 7}')
        ok("autonote", db.execute("SELECT by FROM notes").fetchone()[0], "autonote")
        ok("unchanged = skipped", import_all(db, d / "fd", d / "sl")["fanfile"]["same"], 1)
        ids = {r[0]: r[1] for r in db.execute("SELECT key, id FROM messages WHERE conv_id=?", (cid,))}
        fan["turns"].insert(0, {"who": "fan", "text": "scrolled back", "reply_to": ""})
        fan["turns"][2]["text"] = "ok!"                     # one message changed
        time.sleep(0.01)
        f.write_text(json.dumps(fan), encoding="utf-8")
        ok("re-import", import_all(db, d / "fd", d / "sl")["fanfile"]["updated"], 1)
        ids2 = {r[0]: r[1] for r in db.execute("SELECT key, id FROM messages WHERE conv_id=?", (cid,))}
        kept = [k for k in ids if k in ids2]
        ok("unchanged messages keep their ids", all(ids[k] == ids2[k] for k in kept) and len(kept) == 3, True)
        ok("after re-import still exact", rebuild(db, cid), fan)
        hi = db.execute("SELECT id FROM messages WHERE conv_id=? AND text='hi'", (cid,)).fetchone()[0]
        db.execute("INSERT INTO feedback(message_id, stars, by, at) VALUES (?, 4, 'test', 0)", (hi,))
        del fan["turns"][1]                                 # "hi" drops out of the file
        time.sleep(0.01)
        f.write_text(json.dumps(fan), encoding="utf-8")
        import_all(db, d / "fd", d / "sl")
        ok("a graded message gone from its file stays, as an orphan", db.execute(
            "SELECT orphan FROM messages WHERE id=?", (hi,)).fetchone()[0], 1)
        ok("and the file still rebuilds exactly", rebuild(db, cid), fan)
        fan["turns"].insert(1, {"who": "fan", "text": "hi", "reply_to": "", "time": "1:00 am", "at": 5.5})
        time.sleep(0.01)
        f.write_text(json.dumps(fan), encoding="utf-8")
        import_all(db, d / "fd", d / "sl")
        ok("it comes back: same id, no longer orphan", db.execute(
            "SELECT orphan FROM messages WHERE id=?", (hi,)).fetchone()[0], 0)
        ok("exact again", rebuild(db, cid), fan)
        f.unlink()
        ok("deleted file with a grade in it -> kept", import_all(db, d / "fd", d / "sl")["fanfile"].get("kept"), 1)
        db.execute("DELETE FROM feedback")
        ok("deleted file, nothing graded -> gone", import_all(db, d / "fd", d / "sl")["fanfile"]["gone"], 1)
        ok("its messages gone too", db.execute("SELECT count(*) FROM messages WHERE conv_id=?", (cid,)).fetchone()[0], 0)
        vc = d / "vid" / "chats" / "CIN"
        vc.mkdir(parents=True)
        for who in ("Ann", "Bo"):
            (vc / f"{who}.json").write_text(json.dumps({**chat, "account": "CIN", "fan": who}), encoding="utf-8")
        r = import_video(db, d / "vid" / "chats", "shift rec 12.mp4")
        ok("video: two chats in", (r["new"], db.execute(
            "SELECT count(*) FROM conversations WHERE source='video'").fetchone()[0]), (2, 2))
        ok("video: src and title", db.execute("SELECT src, title FROM conversations WHERE source='video'"
                                              " ORDER BY src").fetchone()[:], ("shift_rec_12.mp4/CIN/Ann.json",
                                                                               "shift_rec_12.mp4"))
        (vc / "Bo.json").unlink()
        r = import_video(db, d / "vid" / "chats", "shift rec 12.mp4")
        ok("video again: replaces its chats", (r["updated"], r["gone"]), (1, 1))
        ok("fan files untouched by a video", import_all(db, d / "fd", d / "sl")["fanfile"]["gone"], 0)
        ok("video kept by import_all", db.execute(
            "SELECT count(*) FROM conversations WHERE source='video'").fetchone()[0], 1)
        db.close()
    print("all passed" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="the fan files in mma.db")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--import", dest="imp", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-import unchanged files too")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--fandata")
    ap.add_argument("--shiftlog", help="the shift log's chats folder")
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    db = mmadb.connect()
    if a.imp:
        print(import_all(db, a.fandata and Path(a.fandata), a.shiftlog and Path(a.shiftlog), a.force))
    if a.stats or not a.imp:
        print(json.dumps(stats(db), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
