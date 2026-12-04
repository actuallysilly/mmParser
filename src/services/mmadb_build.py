"""
mmadb_build.py — fills mma.db's schema-2 tables from the files that stay the truth.

Silly, 2026-12-04: "feel free to do the db". These are the seven tables the ER
diagram (docs/reports/2026-12-04-mma-db-er.html) drew dashed:

    masses, mass_parts   every mass MMA has seen: the three loaded per model
                         (masses.json), every archived paste (mass_archive.txt),
                         every mass the archeologist dug out of Discord.
                         One row per distinct mass; the same one seen in three
                         places is one row with seen = 3.
    messages             every fan's whole chat, from D:\\FanData\\<acct>\\<handle>\\fan.json.
                         A priced message points at its PPV caption.
    mass_sends           which mass part went to which fan: a model message whose
                         text IS a mass part (letters and digits compared).
    notes                the note on each fan file (AutoNote's or yours).
    typed                every message typelog recorded you sending.
    usage                every key / hotstring / button use (userdata\\data\\usage).

Nothing writes these tables live. `python mmadb.py --build` (or this file's main)
rebuilds them: masses, messages, notes and mass_sends from scratch each time
(seconds); typed and usage per source file, skipping files that have not changed.

    python mmadb_build.py                 build
    python mmadb_build.py --stats         row counts
    python mmadb_build.py --fan HANDLE    one fan: his chat with each mass part marked
    python mmadb_build.py --masses        every mass, how far down it got (fans per step)
    python mmadb_build.py --test          offline checks (throwaway db and files)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mmadb  # noqa: E402
import mmapaths as UD  # noqa: E402

MIN_SEND_NORM = 8          # a mass part shorter than this ("ok", "so?") is not evidence of a send
FIELD_ORDER = ["mass", "fu1", "fu1_5", "fu1_7", "fu2", "fu2_5", "fu2_7", "fu3", "fu3_5", "fu3_7",
               "ppv_base", "ppv_f1", "ppv_f2", "ppv_f3"]
_NORM = re.compile(r"[^a-z0-9]+")


def norm(s: str) -> str:
    return _NORM.sub("", (s or "").lower())


# ---------------------------------------------------------------------- masses --
def mass_parts(rec: dict) -> list[tuple[str, int, str]]:
    """A mass record (masslib/massparse fields) -> [(field, part, text)] in send order."""
    import masslib
    out = []
    for f in masslib.FIELDS:
        if f == "altGui" or f.endswith("_name"):
            continue
        v = rec.get(f) or ""
        if not isinstance(v, str) or not v.strip():
            continue
        texts = masslib.split_parts(v) if masslib.is_multiline(f) else [v.replace("`n", "\n").strip()]
        out += [(f, i, t) for i, t in enumerate(texts, 1) if t]
    return out


def _collect_masses(masses_json: Path | None, archive: Path | None, dug: Path | None) -> list[dict]:
    """Every mass from the three sources: [{account, source, slot, at, parts}]."""
    import massarchive
    import masslib
    import massparse
    found = []
    if masses_json and masses_json.exists():
        doc = masslib.normalise(json.loads(masses_json.read_text(encoding="utf-8-sig")))
        at = masses_json.stat().st_mtime
        for i, m in enumerate(doc.get("models", []), 1):
            for slot, rec in enumerate(m.get("masses", []), 1):
                name = masslib.model_name(i)
                if re.fullmatch(r"Model \d+", name):      # an unnamed slot: no account to claim
                    name = None
                found.append({"account": name, "source": "loaded", "slot": slot,
                              "at": at, "parts": mass_parts(rec)})
    if archive and archive.exists():
        for e in massarchive.read_entries(archive):
            try:
                at = datetime.strptime(e["ts"], "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                at = None
            for rec, _warn in massparse.parse(e["content"]):
                found.append({"account": e["model"], "source": "archive", "slot": None,
                              "at": at, "parts": mass_parts(rec)})
    if dug and dug.exists():
        for line in dug.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
                at = datetime.fromisoformat(d.get("seen") or "").timestamp()
            except ValueError:
                continue
            for rec, _warn in massparse.parse(d.get("body") or ""):
                found.append({"account": None, "source": "dug", "slot": None,
                              "at": at, "parts": mass_parts(rec)})
    return [m for m in found if m["parts"]]


def build_masses(db, masses_json, archive, dug) -> int:
    found = _collect_masses(masses_json, archive, dug)
    merged: dict[tuple, dict] = {}
    for m in found:
        acct = mmadb.account_id(db, m["account"]) if m["account"] else None
        key = (acct, norm("".join(t for _f, _p, t in m["parts"])))
        if not key[1]:
            continue
        e = merged.get(key)
        if e is None:
            merged[key] = e = {**m, "acct": acct, "norm": key[1], "first": m["at"], "last": m["at"], "seen": 0}
        e["seen"] += 1
        if m["at"]:
            e["first"] = min(x for x in (e["first"], m["at"]) if x)
            e["last"] = max(x for x in (e["last"], m["at"]) if x)
        if m["source"] == "loaded":                       # the live copy names its tab
            e["slot"], e["source"] = m["slot"], "loaded"
    # A mass dug out of Discord that is also loaded/archived for a model is that one.
    for key in [k for k in merged if k[0] is None]:
        twin = next((k for k in merged if k[0] is not None and k[1] == key[1]), None)
        if twin:
            merged[twin]["seen"] += merged.pop(key)["seen"]
    for e in merged.values():
        opener = next((t for f, _p, t in e["parts"] if f == "mass"), e["parts"][0][2])
        cur = db.execute("INSERT INTO masses(account_id, mass, norm, source, slot, first_seen, last_seen, seen)"
                         " VALUES (?,?,?,?,?,?,?,?)",
                         (e["acct"], opener, e["norm"], e["source"], e["slot"], e["first"], e["last"], e["seen"]))
        db.executemany("INSERT INTO mass_parts(mass_id, field, part, text, norm) VALUES (?,?,?,?,?)",
                       [(cur.lastrowid, f, p, t, norm(t)) for f, p, t in e["parts"]])
    return len(merged)


# ------------------------------------------------------------ messages + notes --
def build_messages(db, fandata: Path) -> tuple[int, int]:
    P = mmadb._ppvlib()
    files = sorted(Path(fandata).glob("*/*/fan.json")) if fandata and Path(fandata).exists() else []
    loaded = []
    for f in files:
        try:
            loaded.append((f, json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    tags = P.learn_tags([t.get("text") or "" for _f, d in loaded for t in d.get("turns", []) if t.get("price")])
    by_norm = {r["norm"]: r["id"] for r in db.execute("SELECT id, norm FROM ppv_captions")}
    memo: dict[str, int | None] = {}

    def caption(text: str) -> int | None:
        text = P.strip_overlay(text, tags)
        if text in memo:
            return memo[text]
        cid = by_norm.get(P.norm(text))
        if cid is None:
            row = mmadb.find_caption(db, text)
            cid = row["id"] if row else None
        memo[text] = cid
        return cid

    n_msg = n_note = 0
    for f, d in loaded:
        acct = mmadb.account_id(db, d.get("account") or f.parent.parent.name)
        fid = mmadb.fan_id(db, acct, d.get("handle") or f.parent.name, (d.get("names") or [None])[-1],
                           d.get("last_seen"))
        if fid is None:
            continue
        rows = []
        for seq, t in enumerate(d.get("turns", []), 1):
            price = mmadb.money(t.get("price")) if t.get("price") else None
            paid = None if t.get("paid") is None else int(bool(t.get("paid")))
            cid = caption(t.get("text") or "") if (price and t.get("who") == "model") else None
            rows.append((fid, seq, t.get("who") or "?", t.get("text") or "", t.get("day"), t.get("time"),
                         t.get("sender"), price, paid, cid))
        db.executemany("INSERT INTO messages(fan_id, seq, who, text, day, time, sender, price, paid, caption_id)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        n_msg += len(rows)
        # AutoNote writes summary.md and stamps note.json; fan.json "notes" is a hand note.
        note = (d.get("notes") or "").strip()
        if note:
            db.execute("INSERT INTO notes(fan_id, text, written_at, by) VALUES (?,?,?,?)",
                       (fid, note, d.get("last_seen"), "fan file"))
            n_note += 1
        sm = f.parent / "summary.md"
        if sm.exists():
            at = sm.stat().st_mtime
            try:
                at = json.loads((f.parent / "note.json").read_text(encoding="utf-8")).get("at") or at
            except (OSError, ValueError):
                pass
            text = sm.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                db.execute("INSERT INTO notes(fan_id, text, written_at, by) VALUES (?,?,?,?)",
                           (fid, text, at, "autonote"))
                n_note += 1
    return n_msg, n_note


def build_mass_sends(db) -> int:
    """A model message whose letters+digits equal a mass part's was that part going out.
    The same words in two masses: the one on the fan's own account wins, then the newest."""
    parts: dict[str, list] = {}
    for r in db.execute("SELECT p.id, p.norm, m.account_id, coalesce(m.last_seen, 0) AS ls FROM mass_parts p"
                        " JOIN masses m ON m.id = p.mass_id WHERE length(p.norm) >= ?", (MIN_SEND_NORM,)):
        parts.setdefault(r["norm"], []).append(r)
    rows = []
    for r in db.execute("SELECT m.id, m.fan_id, m.text, f.account_id FROM messages m JOIN fans f ON f.id = m.fan_id"
                        " WHERE m.who = 'model'"):
        hits = parts.get(norm(r["text"]))
        if not hits:
            continue
        best = max(hits, key=lambda h: (h["account_id"] == r["account_id"], h["ls"]))
        rows.append((best["id"], r["fan_id"], r["id"]))
    db.executemany("INSERT INTO mass_sends(part_id, fan_id, message_id) VALUES (?,?,?)", rows)
    return len(rows)


# ---------------------------------------------------- typed + usage (per file) --
def _changed(db, key: str, f: Path) -> bool:
    st = f.stat()
    sig = f"{st.st_size}:{int(st.st_mtime)}"
    row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    if row and row[0] == sig:
        return False
    db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, sig))
    return True


def _unescape(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "\\": "\\"}.get(m.group(1), m.group(0)), s)


def build_typed(db, folder: Path) -> int:
    n = 0
    for f in sorted(Path(folder).glob("*.log")) if folder and Path(folder).exists() else []:
        if not _changed(db, "typed:" + f.name, f):
            continue
        day = f.name[:10]
        certain = 0 if ".uncertain." in f.name else 1
        db.execute("DELETE FROM typed WHERE src = ?", (f.name,))
        rows = []
        for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            c = line.split("\t")
            if len(c) < 5:
                continue
            try:
                at = datetime.strptime(f"{day} {c[0]}", "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                continue
            acct_s = c[2].split(":")[-1] if c[2] not in ("", "?") else ""
            text = "\t".join(c[5:] if not certain and len(c) > 5 else c[4:])
            rows.append((at, c[1], mmadb.account_id(db, acct_s) if acct_s else None,
                         None if c[3] == "?" else c[3], _unescape(text), certain, f.name))
        db.executemany("INSERT INTO typed(at, kind, account_id, conv, text, certain, src) VALUES (?,?,?,?,?,?,?)",
                       rows)
        n += len(rows)
    return n


def build_usage(db, folder: Path) -> int:
    n = 0
    for f in sorted(Path(folder).glob("*.tsv")) if folder and Path(folder).exists() else []:
        if not _changed(db, "usage:" + f.name, f):
            continue
        db.execute("DELETE FROM usage WHERE src = ?", (f.name,))
        rows = []
        for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            c = line.split("\t")
            if len(c) < 4:
                continue
            try:
                at = datetime.strptime(c[0], "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                continue
            rows.append((at, c[1], c[2], "\t".join(c[3:]), f.name))
        db.executemany("INSERT INTO usage(at, script, kind, target, src) VALUES (?,?,?,?,?)", rows)
        n += len(rows)
    return n


# ----------------------------------------------------------------------- build --
def build(db, fandata=Path(r"D:\FanData"), masses_json=None, archive=None, dug=None,
          typelog=None, usage=None) -> dict:
    t = time.time()
    masses_json = masses_json or UD.MASSES
    archive = archive or UD.MASS_ARCHIVE
    dug = dug or (UD.DATA / "gathered" / "archeologist.jsonl")
    typelog = typelog or UD.TYPELOG_MESSAGES
    usage = usage or UD.USAGE
    with db:
        db.execute("DELETE FROM mass_sends")
        db.execute("DELETE FROM messages")
        db.execute("DELETE FROM notes")
        db.execute("DELETE FROM mass_parts")
        db.execute("DELETE FROM masses")
        r = {"masses": build_masses(db, Path(masses_json), Path(archive), Path(dug))}
        r["messages"], r["notes"] = build_messages(db, Path(fandata))
        r["mass_sends"] = build_mass_sends(db)
        r["typed"] = build_typed(db, Path(typelog))
        r["usage"] = build_usage(db, Path(usage))
    r["seconds"] = round(time.time() - t, 1)
    return r


# --------------------------------------------------------------------- queries --
def fan_chat(db, handle: str, account: str | None = None) -> list[dict]:
    """His chat, top to bottom; a message that was a mass part says which."""
    q = ("SELECT a.name AS account, m.seq, m.who, m.text, m.day, m.time, m.sender, m.price, m.paid,"
         " p.field, ms.mass AS mass_opener FROM messages m JOIN fans f ON f.id = m.fan_id"
         " LEFT JOIN accounts a ON a.id = f.account_id"
         " LEFT JOIN mass_sends s ON s.message_id = m.id LEFT JOIN mass_parts p ON p.id = s.part_id"
         " LEFT JOIN masses ms ON ms.id = p.mass_id WHERE f.handle = ?")
    args = [handle.lstrip("@")]
    if account:
        q += " AND a.name = ?"
        args.append(account)
    return [dict(r) for r in db.execute(q + " ORDER BY a.name, m.seq", args)]


def mass_funnel(db, n: int = 30) -> list[dict]:
    """Per mass: how many fans got the opener, f1, f2, f3, the PPV. Most-sent first."""
    rows = db.execute(
        "SELECT ms.id, a.name AS account, ms.mass, ms.source, ms.seen,"
        " count(DISTINCT CASE WHEN p.field = 'mass' THEN s.fan_id END) AS opener,"
        " count(DISTINCT CASE WHEN p.field LIKE 'fu1%' THEN s.fan_id END) AS f1,"
        " count(DISTINCT CASE WHEN p.field LIKE 'fu2%' THEN s.fan_id END) AS f2,"
        " count(DISTINCT CASE WHEN p.field LIKE 'fu3%' THEN s.fan_id END) AS f3,"
        " count(DISTINCT CASE WHEN p.field LIKE 'ppv%' THEN s.fan_id END) AS ppv,"
        " count(DISTINCT s.fan_id) AS fans"
        " FROM masses ms LEFT JOIN accounts a ON a.id = ms.account_id"
        " JOIN mass_parts p ON p.mass_id = ms.id JOIN mass_sends s ON s.part_id = p.id"
        " GROUP BY ms.id ORDER BY fans DESC LIMIT ?", (n,))
    return [dict(r) for r in rows]


def stats(db) -> dict:
    tabs = ["accounts", "fans", "sales", "ppv_captions", "ppv_sends", "masses", "mass_parts",
            "messages", "mass_sends", "notes", "typed", "usage"]
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tabs}


# ------------------------------------------------------------------------ test --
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
        ok("schema 2", db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0], "2")
        # two masses: one archived for CIN, the same one dug from Discord, plus a different one
        (d / "arch.txt").write_text(
            "[2026-12-01 10:00:00] [CIN]\n!mm are you awake rn babe\nf1: i cant sleep thinking of u\n"
            "f2: answer me before i fall asleep\n===END===\n"
            "[2026-12-02 10:00:00] [CIN]\n!mm are you awake rn babe\nf1: i cant sleep thinking of u\n"
            "f2: answer me before i fall asleep\n===END===\n", encoding="utf-8")
        (d / "dug.jsonl").write_text(json.dumps({"body": "!mm are you awake rn babe\n\nf1: i cant sleep thinking of u"
                                                 "\n\nf2: answer me before i fall asleep", "seen": "2026-12-03T10:00:00"})
                                     + "\n" + json.dumps({"body": "!mm totally other opener here\n\nf1: other follow up",
                                                          "seen": "2026-12-03T11:00:00"}) + "\n", encoding="utf-8")
        fd = d / "fd" / "CIN" / "u1"
        fd.mkdir(parents=True)
        (fd / "fan.json").write_text(json.dumps({"account": "CIN", "handle": "u1", "names": ["Sam"],
            "notes": "", "last_seen": 1.0e9, "turns": [
                {"who": "model", "text": "Are you awake rn babe?", "time": "1:00 am", "sender": "silly"},
                {"who": "fan", "text": "yes"},
                {"who": "model", "text": "I cant sleep thinking of u", "time": "1:01 am"},
                {"who": "model", "text": "ok", "time": "1:02 am"}]}), encoding="utf-8")
        (fd / "note.json").write_text('{"at": 2.0e9}', encoding="utf-8")
        (fd / "summary.md").write_text("INTO: likes feet\n", encoding="utf-8")
        tl = d / "tl"
        tl.mkdir()
        (tl / "2026-12-04.log").write_text("02:18:15\ttyped\tinfloww:1:CIN\t02:18:15\tline one\\nline two\n"
                                           "02:19:38\tpasted\t?\t?\tno account\n", encoding="utf-8")
        (tl / "2026-12-04.uncertain.log").write_text("03:00:00\ttyped\t?\t?\tdropped key\tmaybe\n", encoding="utf-8")
        us = d / "us"
        us.mkdir()
        (us / "2026-12.tsv").write_text("2026-12-04 10:00:00\tengine.ahk\tkey\tmass.active.fu1\n", encoding="utf-8")
        args = dict(fandata=d / "fd", masses_json=d / "none.json", archive=d / "arch.txt", dug=d / "dug.jsonl",
                    typelog=tl, usage=us)
        r = build(db, **args)
        ok("same mass in archive twice + dug = one", r["masses"], 2)
        ok("seen 3 times", db.execute("SELECT seen FROM masses m JOIN accounts a ON a.id = m.account_id"
                                      " WHERE a.name='CIN'").fetchone()[0], 3)
        ok("parts in order", [tuple(x) for x in db.execute(
            "SELECT field, text FROM mass_parts p JOIN masses m ON m.id=p.mass_id WHERE m.account_id IS NOT NULL"
            " ORDER BY p.id")], [("mass", "are you awake rn babe"), ("fu1", "i cant sleep thinking of u"),
                                ("fu2", "answer me before i fall asleep")])
        ok("messages", r["messages"], 4)
        ok("sends: opener + f1, 'ok' is too short", [x[0] for x in db.execute(
            "SELECT p.field FROM mass_sends s JOIN mass_parts p ON p.id = s.part_id ORDER BY s.message_id")],
           ["mass", "fu1"])
        ok("note by autonote", tuple(db.execute("SELECT text, written_at, by FROM notes").fetchone()),
           ("INTO: likes feet", 2.0e9, "autonote"))
        ok("typed rows", r["typed"], 3)
        ok("typed escape + account", tuple(db.execute(
            "SELECT t.text, a.name FROM typed t LEFT JOIN accounts a ON a.id=t.account_id ORDER BY at").fetchone()),
           ("line one\nline two", "CIN"))
        ok("uncertain text after reasons", db.execute("SELECT text FROM typed WHERE certain=0").fetchone()[0], "maybe")
        ok("usage", r["usage"], 1)
        f = mass_funnel(db)
        ok("funnel", (f[0]["opener"], f[0]["f1"], f[0]["f2"]), (1, 1, 0))
        ok("fan chat marks parts", [x["field"] for x in fan_chat(db, "@u1")], ["mass", None, "fu1", None])
        r2 = build(db, **args)
        ok("rebuild: same counts, unchanged files skipped", (r2["masses"], r2["messages"], r2["typed"], r2["usage"]),
           (2, 4, 0, 0))
        ok("rebuild keeps typed", db.execute("SELECT count(*) FROM typed").fetchone()[0], 3)
        db.close()
    print(f"{'all passed' if not fails else str(fails) + ' FAILED'}")
    return 1 if fails else 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="build mma.db's derived tables")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--fan")
    ap.add_argument("--account")
    ap.add_argument("--masses", action="store_true")
    ap.add_argument("--fandata", default=r"D:\FanData")
    ap.add_argument("--typelog", help="typelog messages folder (default userdata\\data\\typelog\\messages)")
    a = ap.parse_args(argv)
    if a.test:
        return _test()
    db = mmadb.connect()
    if a.stats:
        for k, v in stats(db).items():
            print(f"{k:14}{v:>8}")
    elif a.fan:
        for r in fan_chat(db, a.fan, a.account):
            tag = f"[{r['field']}] " if r["field"] else ""
            print(f"{r['seq']:>4} {r['who']:5} {tag}{(r['text'] or '')[:90]}")
    elif a.masses:
        print(f"{'fans':>5} {'open':>5} {'f1':>4} {'f2':>4} {'f3':>4} {'ppv':>4}  acct  mass")
        for r in mass_funnel(db):
            print(f"{r['fans']:>5} {r['opener']:>5} {r['f1']:>4} {r['f2']:>4} {r['f3']:>4} {r['ppv']:>4}"
                  f"  {(r['account'] or '-'):5} {r['mass'][:60]}")
    else:
        print(build(db, fandata=Path(a.fandata), typelog=a.typelog))
    return 0


if __name__ == "__main__":
    sys.exit(main())
