"""
mmadb.py — mma.db, the one SQLite file for what MMA learns during a shift.

Silly, 2026-12-04: "you are allowed to make mma.db". It starts with the three
things that had no home, or two homes that disagreed:

    sales          every "has purchased your message" popup, the moment it rings
                   (was: a line in error_log.txt). The sales tool totals these.
    ppv_captions   every PPV caption ever sent, ONE row per caption however often
    ppv_sends      it went out, plus one row per send with price and paid/not paid
                   (was: ppvlib.json, rebuilt hourly, scripts only after 2 fans).
                   "i write good ppvs but then never save them as scripts": now
                   every one is saved, and ppv_fts finds them by keyword.
    accounts       the models; fans: one row per @handle, the key fan memory uses.
    shifts         the fixed shift windows sales are counted in.

The diagrams (what is here now, and what could move in later) are in
docs/reports/2026-12-04-while-you-were-away.html (the diagrams).

    import mmadb
    db = mmadb.connect()                       # creates or upgrades userdata\\data\\mma.db
    mmadb.record_sale(db, amount=75, fan="Sam", handle="u1", account="AW")
    mmadb.search_ppv(db, "shower tease", account="CIN")
    mmadb.sales_between(db, start, end, skip={Decimal("33.00")})

    python mmadb.py --build            import the sales log and every fan file once
    python mmadb.py --search "words"   keyword search over every PPV caption
    python mmadb.py --sales [--day 2026-12-04]
    python mmadb.py --test             offline checks (a throwaway db)
    python mmadb_build.py --stats/--fan/--masses   the derived tables (schema 2)

The file is safe to delete: --build makes it again from the logs and fan files.
Only the sales recorded after error_log.txt rotated would be lost.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system", "src/core/ppv_picker",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import argparse
import difflib
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "ai" / "engine"))

import mmapaths as UD  # noqa: E402

SCHEMA_VERSION = 4

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS accounts (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE      -- CIN, HaIL, AW ... by NAME, never avatar
);
CREATE TABLE IF NOT EXISTS fans (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER REFERENCES accounts(id),
    handle      TEXT,                               -- @handle: the identity (fan-identity)
    name        TEXT,                               -- last display name seen
    first_seen  REAL,
    last_seen   REAL,
    UNIQUE (account_id, handle)
);
CREATE TABLE IF NOT EXISTS sales (
    id          INTEGER PRIMARY KEY,
    at          REAL NOT NULL,                      -- epoch seconds, PC clock
    amount      TEXT NOT NULL,                      -- "75.00": exact cents, never a float
    account_id  INTEGER REFERENCES accounts(id),    -- the popup's last line ("AW")
    fan_id      INTEGER REFERENCES fans(id),
    fan_name    TEXT,                               -- as the popup read it, may be cut short
    source      TEXT NOT NULL DEFAULT 'popup',      -- popup | log (imported) | manual
    UNIQUE (at, amount)
);
CREATE INDEX IF NOT EXISTS sales_at ON sales(at);
CREATE TABLE IF NOT EXISTS ppv_captions (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER REFERENCES accounts(id),
    text        TEXT NOT NULL,                      -- the longest reading seen
    norm        TEXT NOT NULL,                      -- lowercase letters+digits, for matching
    partial     INTEGER NOT NULL DEFAULT 0,         -- only ever seen with its top cut off
    first_sent  REAL,
    last_sent   REAL,
    saved       INTEGER NOT NULL DEFAULT 0          -- 1 = kept as a script on purpose
);
CREATE INDEX IF NOT EXISTS ppv_captions_acct ON ppv_captions(account_id);
CREATE TABLE IF NOT EXISTS ppv_sends (
    id          INTEGER PRIMARY KEY,
    caption_id  INTEGER NOT NULL REFERENCES ppv_captions(id),
    fan_id      INTEGER REFERENCES fans(id),
    price       TEXT,
    paid        INTEGER,                            -- 1 paid, 0 not paid, NULL unknown
    sent_at     TEXT,                               -- the footer clock ("8:13 am"): when it was SENT
    sender      TEXT,                               -- "silly", "PPV Technician" (a mass)
    seen_at     REAL,
    UNIQUE (caption_id, fan_id, price, sent_at)
);
CREATE VIRTUAL TABLE IF NOT EXISTS ppv_fts USING fts5(
    text, content='ppv_captions', content_rowid='id', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS ppv_fts_ai AFTER INSERT ON ppv_captions BEGIN
    INSERT INTO ppv_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS ppv_fts_au AFTER UPDATE OF text ON ppv_captions BEGIN
    INSERT INTO ppv_fts(ppv_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO ppv_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TABLE IF NOT EXISTS shifts (
    id          INTEGER PRIMARY KEY,
    start       REAL NOT NULL,
    end         REAL NOT NULL,
    chatter     TEXT,
    note        TEXT
);

-- Schema 2 (2026-12-04, "feel free to do the db"). Everything below is DERIVED:
-- mmadb_build.py rebuilds it from the files that stay the truth (masses.json, the
-- mass archive, the dug-up masses, the fan files, typelog, the usage log). Deleting
-- these rows loses nothing; --build makes them again.
CREATE TABLE IF NOT EXISTS masses (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER REFERENCES accounts(id),    -- NULL for a dug-up mass (Discord says who posted, not for whom)
    mass        TEXT NOT NULL,                      -- the opener
    norm        TEXT NOT NULL,                      -- every part, lowercase letters+digits: the identity
    source      TEXT NOT NULL,                      -- loaded | archive | dug (the first place it was found)
    slot        INTEGER,                            -- loaded: tab 1-3 of its model
    first_seen  REAL,
    last_seen   REAL,
    seen        INTEGER NOT NULL DEFAULT 1,         -- how many times it was archived/dug/loaded
    UNIQUE (account_id, norm)
);
CREATE TABLE IF NOT EXISTS mass_parts (
    id          INTEGER PRIMARY KEY,
    mass_id     INTEGER NOT NULL REFERENCES masses(id) ON DELETE CASCADE,
    field       TEXT NOT NULL,                      -- mass, fu1, fu1_5, ppv_base, br2_fu1 ... (masslib.fields())
    part        INTEGER NOT NULL,                   -- 1.. within a multi-message field
    text        TEXT NOT NULL,
    norm        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mass_parts_norm ON mass_parts(norm);
-- Schema 3 (2026-12-04, Mockfloww step 1): CONVERSATIONS. Imported by fandb.py
-- from the fan files (D:/FanData) and the shift log; Rec2Chat, the synthetic and
-- the forked sources write here too (later steps). A re-import updates messages by
-- their stable `key`, so anything pointing at a message survives it.
CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY,
    source      TEXT NOT NULL,                      -- fanfile | shiftlog (| video | synthetic | fork, later)
    src         TEXT NOT NULL,                      -- the file it came from, relative to its root
    account_id  INTEGER REFERENCES accounts(id),
    fan_id      INTEGER REFERENCES fans(id),        -- NULL when no @handle is known (the shift log)
    fan_name    TEXT,                               -- the name as read
    first_seen  REAL,
    last_seen   REAL,
    meta        TEXT,                               -- every other top-level field of the file, JSON
    sig         TEXT,                               -- size:mtime of the file at import; unchanged = skipped
    -- schema 4: the conversation shape (Mockfloww step 2)
    fork_of     INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    fork_at     TEXT,                               -- the source message's key: the fork has everything up to it
    title       TEXT,
    bots        TEXT,                               -- JSON {"fan": {model, prompt, persona}, "her": {...}}
    created_at  REAL,
    keep        INTEGER NOT NULL DEFAULT 1,         -- a fork starts at 0; grading anything in it sets 1
    UNIQUE (source, src)
);
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY,
    conv_id     INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    key         TEXT NOT NULL,                      -- stable: hash of who/text/time/day + occurrence
    island      INTEGER NOT NULL DEFAULT 0,         -- 0 = the chat; n = the n-th unjoined fragment
    seq         INTEGER NOT NULL,                   -- order within the chat or the fragment, from 1
    who         TEXT,                               -- model | fan
    text        TEXT,
    reply_to    TEXT,
    day         TEXT,                               -- the separator above it ("Nov 21"), fan files
    date        TEXT,
    time        TEXT,                               -- the footer clock ("8:13 am")
    at          REAL,                               -- epoch when the reader first saw it
    sender      TEXT,
    price       TEXT,
    paid        INTEGER,
    liked       INTEGER,
    gap_before  INTEGER,
    media       TEXT,
    media_img   TEXT,
    ppv_border  TEXT,
    verdict     TEXT,
    shift       TEXT,
    footer      TEXT,
    extra       TEXT,                               -- any field not above, JSON (so the file rebuilds exactly)
    caption_id  INTEGER REFERENCES ppv_captions(id),
    -- schema 4
    origin      TEXT NOT NULL DEFAULT 'real',       -- real | ai | human_edited
    model       TEXT,                               -- ai: which model wrote it
    prompt      TEXT,                               -- ai: which prompt (file name or id)
    edited_from TEXT,                               -- human_edited: the text before your edit
    orphan      INTEGER NOT NULL DEFAULT 0,         -- 1 = gone from its file, kept because something points at it
    UNIQUE (conv_id, key)
);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conv_id, island, seq);
CREATE INDEX IF NOT EXISTS messages_caption ON messages(caption_id);
CREATE TABLE IF NOT EXISTS panel_reads (
    id          INTEGER PRIMARY KEY,
    conv_id     INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    n           INTEGER NOT NULL,                   -- order in the file's panel_log
    at          REAL,
    tab         TEXT,                               -- insights | sales | notes
    fields      TEXT,                               -- JSON {"Total spend": "$962.91", ...}
    text        TEXT,
    shift       TEXT,
    extra       TEXT
);
CREATE INDEX IF NOT EXISTS panel_reads_conv ON panel_reads(conv_id);
CREATE TABLE IF NOT EXISTS mass_sends (
    id          INTEGER PRIMARY KEY,
    part_id     INTEGER NOT NULL REFERENCES mass_parts(id) ON DELETE CASCADE,
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    UNIQUE (message_id)
);
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY,
    conv_id     INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    written_at  REAL,
    by          TEXT                                -- autonote (summary.md) | fan file
);
CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY,
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    stars       INTEGER CHECK (stars BETWEEN 1 AND 5),   -- Silly 2026-12-04: 1-5 stars (TestFlow 1-10 -> ceil(x/2))
    note        TEXT,
    rewrite     TEXT,                               -- what it should have said
    by          TEXT,                               -- you, or a judge model
    at          REAL
);
CREATE INDEX IF NOT EXISTS feedback_msg ON feedback(message_id);
CREATE TABLE IF NOT EXISTS pairs (
    id          INTEGER PRIMARY KEY,
    source_id   INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    fork_id     INTEGER REFERENCES conversations(id) ON DELETE SET NULL,  -- NULL once an ungraded fork is swept
    fork_at     TEXT NOT NULL,
    context     TEXT NOT NULL,                      -- JSON [{who, text}]: the chat up to the fork point
    real_text   TEXT NOT NULL,                      -- what she really sent next
    ai_text     TEXT NOT NULL,                      -- what the AI sent there
    real_msg_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    ai_msg_id   INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    model       TEXT,
    prompt      TEXT,
    chosen      TEXT CHECK (chosen IN ('real', 'ai')),  -- NULL until someone picks
    at          REAL
);
CREATE TABLE IF NOT EXISTS typed (
    id          INTEGER PRIMARY KEY,
    at          REAL NOT NULL,
    kind        TEXT,                               -- typed | pasted | mixed
    account_id  INTEGER REFERENCES accounts(id),
    conv        TEXT,                               -- same conv = same fan (typelog cannot see WHICH fan)
    text        TEXT NOT NULL,
    certain     INTEGER NOT NULL DEFAULT 1,         -- 0 = from the .uncertain.log
    fan_id      INTEGER REFERENCES fans(id),        -- NULL until something can tell
    src         TEXT NOT NULL                       -- the day file it came from
);
CREATE INDEX IF NOT EXISTS typed_at ON typed(at);
CREATE TABLE IF NOT EXISTS usage (
    id          INTEGER PRIMARY KEY,
    at          REAL NOT NULL,
    script      TEXT,                               -- engine.ahk, main_window.ahk ...
    kind        TEXT,                               -- key | hotstring | button ...
    target      TEXT,                               -- the hotkey id / trigger
    src         TEXT NOT NULL                       -- the month file it came from
);
CREATE INDEX IF NOT EXISTS usage_at ON usage(at);
"""

_SALE_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \[chatreader\] purchase: (.*?) \$([\d,.?]+) \((.*)\)\s*$")


# ------------------------------------------------------------------ connection --
def db_path() -> Path:
    return Path(os.environ.get("MMA_DB") or UD.MMA_DB)


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open (and create or upgrade) mma.db. WAL, so the chat reader can write
    while a picker reads."""
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(p), timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    _migrate(db)
    db.executescript(SCHEMA)
    db.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
    db.commit()
    return db


def _migrate(db) -> None:
    """Schema 2 -> 3: schema 2's messages / mass_sends / notes were rebuilt from the
    fan files on every --build and keyed on fan + position. Schema 3 keeps
    conversations (fandb.py) with a stable key per message, so those three derived
    tables are dropped and made again by the next import. Nothing else is touched."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(messages)")}
    if cols and "conv_id" not in cols:
        db.executescript("DROP TABLE IF EXISTS mass_sends; DROP TABLE IF EXISTS messages;"
                         " DROP TABLE IF EXISTS notes;")
        cols = set()
    # 3 -> 4: the conversation shape, added in place (no data is lost)
    add = {"messages": [("origin", "TEXT NOT NULL DEFAULT 'real'"), ("model", "TEXT"), ("prompt", "TEXT"),
                        ("edited_from", "TEXT"), ("orphan", "INTEGER NOT NULL DEFAULT 0")],
           "conversations": [("fork_of", "INTEGER REFERENCES conversations(id) ON DELETE SET NULL"),
                             ("fork_at", "TEXT"), ("title", "TEXT"), ("bots", "TEXT"), ("created_at", "REAL"),
                             ("keep", "INTEGER NOT NULL DEFAULT 1")]}
    for table, new in add.items():
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if not have:
            continue                                    # a new file: SCHEMA creates it whole
        for col, decl in new:
            if col not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def money(v) -> str | None:
    """'1,999.9' / 75 / '$33' -> '1999.90'; None when it is not a price."""
    if v is None:
        return None
    s = str(v).replace(",", "").replace("$", "").strip()
    try:
        return str(Decimal(s).quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


def account_id(db, name: str | None) -> int | None:
    name = (name or "").strip()
    if not name or name.lower().startswith("infloww messages"):
        return None
    db.execute("INSERT OR IGNORE INTO accounts(name) VALUES (?)", (name,))
    return db.execute("SELECT id FROM accounts WHERE name = ?", (name,)).fetchone()[0]


def fan_id(db, acct: int | None, handle: str | None, name: str | None = None,
           at: float | None = None) -> int | None:
    handle = (handle or "").strip().lstrip("@")
    if not handle:
        return None
    at = at or time.time()
    db.execute("INSERT OR IGNORE INTO fans(account_id, handle, name, first_seen, last_seen)"
               " VALUES (?,?,?,?,?)", (acct, handle, name, at, at))
    db.execute("UPDATE fans SET last_seen = max(coalesce(last_seen,0), ?),"
               " name = coalesce(?, name) WHERE account_id IS ? AND handle = ?",
               (at, name or None, acct, handle))
    return db.execute("SELECT id FROM fans WHERE account_id IS ? AND handle = ?",
                      (acct, handle)).fetchone()[0]


# ----------------------------------------------------------------------- sales --
def record_sale(db, amount, fan: str = "", handle: str = "", account: str = "",
                at: float | None = None, source: str = "popup") -> bool:
    """One sale. False when it was already there (same second, same amount)."""
    amt = money(amount)
    if amt is None:
        return False
    at = time.time() if at is None else at
    acct = account_id(db, account)
    fid = fan_id(db, acct, handle, fan or None, at)
    cur = db.execute("INSERT OR IGNORE INTO sales(at, amount, account_id, fan_id, fan_name, source)"
                     " VALUES (?,?,?,?,?,?)", (at, amt, acct, fid, fan or handle or None, source))
    db.commit()
    return cur.rowcount == 1


def import_sales_log(db, path: Path) -> int:
    """The "purchase: X $Y (popup)" lines the chat reader has written since
    October. The file has NUL bytes in places (2026-11-09), so it is read raw."""
    n = 0
    raw = Path(path).read_bytes().replace(b"\x00", b"")
    for line in raw.decode("utf-8", "replace").splitlines():
        m = _SALE_LINE.match(line)
        if not m or m[4] != "popup":          # the late "paid" flips were not sales at the time
            continue
        at = datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S").timestamp()
        fan = "" if m[2] == "?" else m[2]
        n += record_sale(db, m[3], fan=fan, at=at, source="log")
    return n


def sales_between(db, start: float, end: float, skip: set | None = None) -> dict:
    """Sales in [start, end). Amounts in `skip` (MPPV prices) are set aside and
    listed on their own, never silently dropped."""
    skip = {money(s) for s in (skip or set())}
    rows = db.execute("SELECT s.at, s.amount, s.fan_name, a.name AS account FROM sales s"
                      " LEFT JOIN accounts a ON a.id = s.account_id"
                      " WHERE s.at >= ? AND s.at < ? ORDER BY s.at", (start, end)).fetchall()
    mine, aside = [], []
    for r in rows:
        (aside if r["amount"] in skip else mine).append(dict(r))
    tot = lambda rs: sum((Decimal(r["amount"]) for r in rs), Decimal("0.00"))   # noqa: E731
    return {"sales": mine, "set_aside": aside, "total": tot(mine), "aside_total": tot(aside),
            "count": len(mine)}


def big_sales(db, since: float, at_least) -> list[dict]:
    """Sales of at least `at_least` since a time: the ones worth a thank-you."""
    floor = Decimal(money(at_least) or "0")
    rows = db.execute("SELECT s.at, s.amount, s.fan_name, a.name AS account FROM sales s"
                      " LEFT JOIN accounts a ON a.id = s.account_id WHERE s.at >= ?"
                      " ORDER BY s.at", (since,)).fetchall()
    return [dict(r) for r in rows if Decimal(r["amount"]) >= floor]


# ------------------------------------------------------------------------ PPVs --
def _ppvlib():
    import ppvlib            # llm/ppvlib.py: norm, same_caption, overlay stripping
    return ppvlib


# ── one caption or two? ─────────────────────────────────────────────────────────
# Silly, 2026-12-04: "save every ppv minus the duplicates, but use some sort of
# fuzzy scoring so a name change or a few changed words dont get saved again".
# Measured on the 289 real captions before choosing:
#   "NUDE BLACK CAT REVEALED $600…" / "NUDE MARIN REVEALED $600…"   0.87 by words
#   the same caption cut off by the scroll                           0.56 by words
#                                                                    (0.9+ contained)
#   43 captions saved twice, once under CIN and once under HaIL      (account mix-ups)
# So: compare WORDS, not letters; also count how much of the shorter one sits
# inside the longer; and look across every account, not only the one it came from.
SAME_CAPTION = 0.80
MIN_CONTAINED = 6           # a caption this many words or more can match by containment


def _cap_words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9$%']+", (text or "").lower()):
        if any(ch.isdigit() for ch in w):            # OCR: $2OO / S400 / 1O0O
            w = re.sub(r"^[s$]+(?=[\do])", "", w.replace("o", "0"))
        out.append(w.strip("'"))
    return [w for w in out if w]


def caption_score(a: str, b: str) -> float:
    """0..1: how much two captions are the same script. A name swapped, a word
    or two changed, or one read cut off still scores >= SAME_CAPTION."""
    wa, wb = _cap_words(a), _cap_words(b)
    if not wa or not wb:
        return 0.0
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    if sm.real_quick_ratio() < 0.3:
        return 0.0
    ratio = sm.ratio()
    short = min(len(wa), len(wb))
    if short >= MIN_CONTAINED:
        shared = sum(m.size for m in sm.get_matching_blocks())
        ratio = max(ratio, 0.95 * shared / short)
    return ratio


def find_caption(db, text: str):
    """The saved caption this text is a version of, or None. Exact first, then fuzzy."""
    best, best_s = None, SAME_CAPTION
    for row in db.execute("SELECT id, text, partial FROM ppv_captions"):
        sc = caption_score(text, row["text"])
        if sc >= best_s:
            best, best_s = row, sc
            if sc >= 0.999:
                break
    return best


def record_ppv(db, account: str, text: str, price=None, paid=None, handle: str = "",
               fan: str = "", sent_at: str = "", sender: str = "", partial: bool = False,
               seen_at: float | None = None) -> int | None:
    """Save one PPV send. The same caption sent again (or read again, a little
    differently, by OCR) joins its existing row. Returns the caption id."""
    P = _ppvlib()
    text = (text or "").strip()
    n = P.norm(text)
    if len(n) < 8:
        return None
    seen_at = seen_at or time.time()
    acct = account_id(db, account)
    cap = db.execute("SELECT id, text, partial FROM ppv_captions WHERE norm = ?", (n,)).fetchone()
    if cap is None:
        cap = find_caption(db, text)
    if cap is None:
        cid = db.execute("INSERT INTO ppv_captions(account_id, text, norm, partial, first_sent, last_sent)"
                         " VALUES (?,?,?,?,?,?)", (acct, text, n, int(partial), seen_at, seen_at)).lastrowid
    else:
        cid = cap["id"]
        # Keep the fullest reading: a later, uncut one replaces a partial.
        better = (cap["partial"] and not partial) or (bool(cap["partial"]) == partial and len(text) > len(cap["text"]))
        if better:
            db.execute("UPDATE ppv_captions SET text = ?, norm = ?, partial = ? WHERE id = ?",
                       (text, n, int(partial), cid))
        db.execute("UPDATE ppv_captions SET last_sent = max(coalesce(last_sent,0), ?),"
                   " first_sent = min(coalesce(first_sent, ?), ?) WHERE id = ?",
                   (seen_at, seen_at, seen_at, cid))
    fid = fan_id(db, acct, handle, fan or None, seen_at)
    db.execute("INSERT INTO ppv_sends(caption_id, fan_id, price, paid, sent_at, sender, seen_at)"
               " VALUES (?,?,?,?,?,?,?) ON CONFLICT(caption_id, fan_id, price, sent_at) DO UPDATE"
               " SET paid = max(coalesce(paid, 0), coalesce(excluded.paid, 0))",
               (cid, fid, money(price), None if paid is None else int(bool(paid)), sent_at or "",
                sender or "", seen_at))
    return cid


def import_fandata(db, root: Path) -> int:
    """Every priced model turn in every fan file (D:\\FanData\\<account>\\<handle>\\fan.json)."""
    import json
    P = _ppvlib()
    files = sorted(Path(root).glob("*/*/fan.json"))
    texts = []
    loaded = []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        loaded.append(d)
        texts += [t.get("text") or "" for t in d.get("turns", []) if t.get("price")]
    tags = P.learn_tags(texts)
    n = 0
    for d in loaded:
        seen = d.get("last_seen") or time.time()
        for t in d.get("turns", []):
            if t.get("who") != "model" or not t.get("price"):
                continue
            text = P.strip_overlay(t.get("text") or "", tags)
            cid = record_ppv(db, d.get("account") or "", text, t.get("price"), t.get("paid"),
                             handle=d.get("handle") or "", fan=(d.get("names") or [""])[-1],
                             sent_at=t.get("time") or "", sender=t.get("sender") or "",
                             partial=bool(t.get("partial")), seen_at=seen)
            n += cid is not None
    db.commit()
    return n


_WORD = re.compile(r"[a-z0-9']+")


def search_ppv(db, query: str = "", account: str | None = None, n: int = 20) -> list[dict]:
    """Captions matching every word of the query (prefixes count: "show" finds
    "shower"), best first: matches, then how often they sold, then newest.
    An empty query lists the best sellers."""
    words = [w for w in _WORD.findall((query or "").lower()) if len(w) > 1]
    where, args = [], []
    if account:
        # A caption belongs to every account it was SENT on, not only the one it
        # was first saved under: duplicates are merged across accounts.
        where.append("(a.name = ? COLLATE NOCASE OR c.id IN (SELECT s2.caption_id FROM ppv_sends s2"
                     " JOIN fans f2 ON f2.id = s2.fan_id JOIN accounts a2 ON a2.id = f2.account_id"
                     " WHERE a2.name = ? COLLATE NOCASE))")
        args += [account, account]
    # bm25() only works in a plain FTS query (SQLite flattens a subquery into the
    # GROUP BY and refuses it), so the match is ranked first, then counted.
    rank: dict[int, float] = {}
    if words:
        match = " ".join(f'"{w}"*' for w in words)
        rank = {r[0]: r[1] for r in db.execute(
            "SELECT rowid, bm25(ppv_fts) FROM ppv_fts WHERE ppv_fts MATCH ?", (match,))}
        if not rank:
            return []
        where.append(f"c.id IN ({','.join('?' * len(rank))})")
        args += list(rank)
    sql = ("SELECT c.id, c.text, a.name AS account, c.last_sent, c.saved,"
           " count(s.id) AS sent, sum(coalesce(s.paid,0)) AS bought,"
           " group_concat(DISTINCT s.price) AS prices, count(DISTINCT s.fan_id) AS fans"
           " FROM ppv_captions c LEFT JOIN accounts a ON a.id = c.account_id"
           " LEFT JOIN ppv_sends s ON s.caption_id = c.id"
           + (" WHERE " + " AND ".join(where) if where else "") + " GROUP BY c.id")
    rows = [dict(r) for r in db.execute(sql, args)]
    rows.sort(key=lambda r: (-r["saved"], rank.get(r["id"], 0), -(r["bought"] or 0),
                             -(r["sent"] or 0), -(r["last_sent"] or 0)))
    return rows[:n]


_STOP = set("""a an and are as at be but by can do for from get got had has have he her him his how i
if im in is it its just let like me my no not now of oh ok on or our out so that the them then
there they this to u up ur us was we what when who why will with would ya yeah yes you your youre
dont cant wanna gonna baby babe lol haha hey hi""".split())


def keywords(texts: list[str], k: int = 6) -> list[str]:
    """The fan's own words worth matching a caption on: frequent, not filler.
    This is the cheap "AI" retrieval: his words pick the caption, no model call."""
    count: dict[str, int] = {}
    for t in texts:
        for w in _WORD.findall((t or "").lower()):
            if len(w) > 2 and w not in _STOP and not w.isdigit():
                count[w] = count.get(w, 0) + 1
    return [w for w, _ in sorted(count.items(), key=lambda kv: (-kv[1], -len(kv[0])))[:k]]


def suggest_ppv(db, fan_texts: list[str], account: str | None = None, n: int = 8) -> list[dict]:
    """Captions that share ANY of his keywords, most shared words first, then
    best sellers. Falls back to the best sellers when nothing matches."""
    words = keywords(fan_texts)
    hits: dict[int, set] = {}
    for w in words:
        for (rid,) in db.execute("SELECT rowid FROM ppv_fts WHERE ppv_fts MATCH ?", (f'"{w}"*',)):
            hits.setdefault(rid, set()).add(w)
    rows = [r for r in search_ppv(db, "", account, n=100000) if r["id"] in hits]
    for r in rows:
        r["hits"] = sorted(hits[r["id"]])
    rows.sort(key=lambda r: (-r["saved"], -len(r["hits"]), -(r["bought"] or 0), -(r["sent"] or 0)))
    return rows[:n] or search_ppv(db, "", account, n)


def save_script(db, caption_id: int, saved: bool = True) -> None:
    db.execute("UPDATE ppv_captions SET saved = ? WHERE id = ?", (int(saved), caption_id))
    db.commit()


# ---------------------------------------------------------------------- shifts --
def shift_window(day: datetime, start: str, end: str) -> tuple[float, float]:
    """'22:00'-'06:00' on a day -> epochs; an end before the start is next morning."""
    h0, m0 = map(int, start.split(":"))
    h1, m1 = map(int, end.split(":"))
    s = day.replace(hour=h0, minute=m0, second=0, microsecond=0)
    e = day.replace(hour=h1, minute=m1, second=0, microsecond=0)
    if e <= s:
        e += timedelta(days=1)
    return s.timestamp(), e.timestamp()


# ----------------------------------------------------------------------- tests --
def _test() -> int:
    import tempfile
    fails = 0

    def ok(name, got, want):
        nonlocal fails
        print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"got {got!r}")
        fails += got != want

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        db = connect(Path(d) / "t.db")
        ok("money", [money("1,999.9"), money(75), money("$33"), money("x")],
           ["1999.90", "75.00", "33.00", None])
        t0 = datetime(2026, 12, 4, 10, 0).timestamp()
        ok("sale saved", record_sale(db, "75.00", "Sam", "u1", "AW", at=t0), True)
        ok("same sale twice: once", record_sale(db, "75", "Sam", "u1", "AW", at=t0), False)
        record_sale(db, "33.00", "Bo", "", "AW", at=t0 + 60)
        record_sale(db, "120.00", "Cy", "", "CIN", at=t0 + 120)
        record_sale(db, "9.00", "Di", "", "CIN", at=t0 + 9999)
        r = sales_between(db, t0, t0 + 3600, skip={"33"})
        ok("shift total skips MPPV", (str(r["total"]), r["count"], str(r["aside_total"])),
           ("195.00", 2, "33.00"))
        ok("big sales >= 88", [s["amount"] for s in big_sales(db, t0, 88)], ["120.00"])

        # fuzzy duplicates (real captions, 2026-12-04)
        tail = (" THis is exactly what you been waiting for, {} draining your balls as i get fullly"
                " nude for you.. youll tell me exactly what youd wanna do with me here right??")
        nude1 = "NUDE BLACK CAT REVEALED D UNLOCKED: $600 VALUE FULL NUDITY %80 OFF!" + tail.format("black cat")
        nude2 = "NUDE MARIN REVEALED D UNL.OCKED: S6OO VALUE FULL NUDITY" + tail.format("marin")
        ok("a name change is the same caption", caption_score(nude1, nude2) >= SAME_CAPTION, True)
        ok("a read cut off at the top is the same caption",
           caption_score("i want u deep between my cheeks & titties tonight, just us",
                         "No bra + Pussylip madness i want u deep between my cheeks & titties tonight, just us")
           >= SAME_CAPTION, True)
        ok("same template, different script: kept apart",
           caption_score("CHUN LI RAW NIPPLE MASTURBATION UNLOCKED: $400 VALUE NIPPLE MASTURBATION 80% OFF!",
                         "BLACK CAT BARE ASS RIDING UNLOCKED: $400 VALUE COWGIRL RIDING %44 OFF!")
           < SAME_CAPTION, True)
        c1 = record_ppv(db, "CIN", nude1, "60", handle="u9")
        c2 = record_ppv(db, "HaIL", nude2, "60", handle="u8")
        ok("saved once, across accounts", c1 == c2, True)

        a = "you know i love getting naked for you and obeying you tonight"
        c1 = record_ppv(db, "CIN", a, "200.00", False, handle="h1", sent_at="8:13 am")
        c2 = record_ppv(db, "CIN", a.replace("naked", "nakad"), "200.00", True, handle="h2",
                        sent_at="9:00 am")
        ok("an OCR variant joins its caption", c1 == c2, True)
        record_ppv(db, "CIN", "shower time with my favourite toy, want to watch?", "40", True,
                   handle="h3", sent_at="1:00 am")
        record_ppv(db, "HaIL", "shower time with my favourite toy, want to watch?", "40", False,
                   handle="h4", sent_at="1:00 am")
        ok("too short is not a caption", record_ppv(db, "CIN", "hi", "5"), None)
        hits = search_ppv(db, "show toy", account="CIN")
        ok("keyword + prefix search", [h["text"][:12] for h in hits], ["shower time "])
        ok("one caption, though sent on two accounts", len(search_ppv(db, "shower")), 1)
        ok("... and found from either account", len(search_ppv(db, "shower", account="HaIL")), 1)
        best = search_ppv(db, "", account="CIN")
        ok("no query: best sellers first", best[0]["bought"] >= best[-1]["bought"], True)
        ok("sold count", [(h["sent"], h["bought"]) for h in search_ppv(db, "naked")], [(2, 1)])
        save_script(db, best[-1]["id"])
        ok("a saved script comes first", search_ppv(db, "", account="CIN")[0]["id"], best[-1]["id"])
        ok("keywords skip filler", keywords(["i want to watch you in the shower", "shower now baby"])[:2],
           ["shower", "watch"])
        sug = suggest_ppv(db, ["can i watch you in the shower?"], account="CIN")
        ok("his words pick the caption", (sug[0]["text"][:6], sug[0]["hits"]), ("shower", ["shower", "watch"]))
        ok("no shared words: best sellers", len(suggest_ppv(db, ["zzz qqq"], account="CIN")) > 0, True)
        s, e = shift_window(datetime(2026, 12, 4), "22:00", "06:00")
        ok("overnight shift", (e - s) / 3600, 8.0)
        db.close()
    return 1 if fails else 0


def _print_ppv(rows: list[dict]) -> None:
    for r in rows:
        print(f"{r['bought']}/{r['sent']:<3} {r['account'] or '?':6} {(r['prices'] or '')[:18]:18} "
              f"{r['text'][:90]}")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="mma.db")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--build", action="store_true", help="import the sales log and the fan files")
    ap.add_argument("--log", default=str(UD.MMA_ROOT / "userdata" / "debuglogs" / "error_log.txt"))
    ap.add_argument("--fandata", default=r"D:\FanData")
    ap.add_argument("--search", nargs="?", const="")
    ap.add_argument("--account")
    ap.add_argument("--sales", action="store_true")
    ap.add_argument("--day", help="YYYY-MM-DD (default today)")
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    db = connect()
    if a.build:
        t = time.time()
        s = import_sales_log(db, Path(a.log)) if Path(a.log).exists() else 0
        p = import_fandata(db, Path(a.fandata)) if Path(a.fandata).exists() else 0
        caps = db.execute("SELECT count(*) FROM ppv_captions").fetchone()[0]
        print(f"{s} new sales, {p} PPV sends -> {caps} captions in {time.time() - t:.1f}s ({db_path()})")
        import mmadb_build             # the schema-2 tables: masses, messages, typed, usage ...
        print(mmadb_build.build(db, fandata=a.fandata))
    if a.search is not None:
        _print_ppv(search_ppv(db, a.search, a.account))
    if a.sales:
        day = datetime.strptime(a.day, "%Y-%m-%d") if a.day else datetime.now()
        s = day.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        r = sales_between(db, s, s + 86400)
        print(f"{r['count']} sales, ${r['total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
