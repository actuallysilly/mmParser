"""
test_fandb_parity.py — Mockfloww step 1: does mma.db hold EXACTLY what the files hold?

For every fan file (D:/FanData/<acct>/<handle>/fan.json) and every shift-log chat
(shiftlog/chats/<acct>/<fan>.json) it rebuilds the file's JSON from the database
(fandb.rebuild) and compares it with the file: every turn, every field, every island,
every fan-panel read. Then the fans (one per account + @handle), the AutoNote notes,
and typelog (every line one `typed` row, text exact).

By default it imports the real files into a THROWAWAY database first, so it tests the
importer on all your data without touching anything. --db checks the real mma.db
instead; a file changed since that import is listed as stale, not as a failure.

    python tests/mockfloww/test_fandb_parity.py [--fandata D:/FanData] [--shiftlog <chats>]
                                                [--typelog <messages dir>] [--db]
    pytest tests/mockfloww                                  (same, default paths)

Exit 0 = parity. Read-only on every file it compares.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/data_harvesting/fan_records", "src/data_harvesting/database",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[2] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
sys.path.insert(0, str(ROOT / "src" / "ai" / "engine"))

import fandb  # noqa: E402
import mmadb  # noqa: E402
import mmadb_build  # noqa: E402


def first_diff(a, b, path="") -> str:
    """Where two JSON values first differ, as a readable path."""
    if type(a) is not type(b):
        return f"{path or '/'}: {type(a).__name__} in file, {type(b).__name__} in db"
    if isinstance(a, dict):
        for k in a.keys() | b.keys():
            if k not in b:
                return f"{path}/{k}: missing in db"
            if k not in a:
                return f"{path}/{k}: only in db"
            d = first_diff(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return ""
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} items in file, {len(b)} in db"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return ""
    return "" if a == b else f"{path}: {a!r:.60} in file, {b!r:.60} in db"


def check(db, fandata: Path, shiftlog: Path, typelog: Path | None) -> dict:
    rep = {"checked": 0, "exact": 0, "stale": [], "diff": [], "missing": [], "extra": [], "kept": [], "counts": {}}
    for source, root in (("fanfile", fandata), ("shiftlog", shiftlog)):
        present = set()
        turns = 0
        for f in fandb.files(source, root):
            src = f.relative_to(root).as_posix()
            present.add(src)
            row = db.execute("SELECT id, sig FROM conversations WHERE source=? AND src=?", (source, src)).fetchone()
            if row is None:
                rep["missing"].append(f"{source} {src}")
                continue
            if row["sig"] != fandb._sig(f):
                rep["stale"].append(f"{source} {src}")
                continue
            want = json.loads(f.read_text(encoding="utf-8"))
            turns += len(want.get("turns") or []) + sum(len(i.get("turns") or []) for i in want.get("islands") or [])
            rep["checked"] += 1
            d = first_diff(want, fandb.rebuild(db, row["id"]))
            if d:
                rep["diff"].append(f"{source} {src}: {d}")
            else:
                rep["exact"] += 1
        for r in db.execute("SELECT id, src FROM conversations WHERE source=?", (source,)):
            if r["src"] not in present:
                live = db.execute("SELECT count(*) FROM messages WHERE conv_id=? AND orphan=0", (r["id"],)).fetchone()[0]
                # kept on purpose (graded / paired / forked, file gone): every message is an orphan
                rep["kept" if not live else "extra"].append(f"{source} {r['src']}")
        rep["counts"][source] = {"files": len(present), "turns_checked": turns}

    # fans: one per account + @handle in the fan files, keyed as the recorder keys them
    want_fans = set()
    for f in fandb.files("fanfile", fandata):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        want_fans.add(((d.get("account") or "").lower(), d.get("handle")))
    have_fans = {((r[0] or "").lower(), r[1]) for r in db.execute(
        "SELECT a.name, f.handle FROM fans f LEFT JOIN accounts a ON a.id = f.account_id")}
    rep["counts"]["fans"] = {"files": len(want_fans), "db": len(have_fans & want_fans),
                             "missing": sorted(map(str, want_fans - have_fans))[:10]}
    if want_fans - have_fans:
        rep["diff"].append(f"fans: {len(want_fans - have_fans)} in the files are not in fans")

    # AutoNote: every summary.md is one note, text exact
    want_notes = {}
    for f in Path(fandata).glob("*/*/summary.md") if Path(fandata).exists() else []:
        t = f.read_text(encoding="utf-8", errors="replace").strip()
        if t:
            want_notes[f.parent.relative_to(fandata).as_posix() + "/fan.json"] = t
    have_notes = {r[0]: r[1] for r in db.execute(
        "SELECT c.src, n.text FROM notes n JOIN conversations c ON c.id = n.conv_id WHERE n.by = 'autonote'")}
    bad = [k for k, t in want_notes.items() if have_notes.get(k) != t and f"fanfile {k}" not in rep["stale"]]
    rep["counts"]["autonotes"] = {"files": len(want_notes), "db": len(have_notes)}
    rep["diff"] += [f"autonote {k}: text differs or missing" for k in bad]

    # typelog: every parsable line is one typed row with the same text
    if typelog and Path(typelog).exists():
        lines = 0
        for f in sorted(Path(typelog).glob("*.log")):
            want = []
            certain = ".uncertain." not in f.name
            for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                c = line.split("\t")
                if len(c) >= 5 and len(c[0]) == 8:
                    want.append(mmadb_build._unescape("\t".join(c[4:] if certain else (c[5:] if len(c) > 5 else c[4:]))))
            have = [r[0] for r in db.execute("SELECT text FROM typed WHERE src=? ORDER BY id", (f.name,))]
            lines += len(want)
            if want != have:
                rep["diff"].append(f"typelog {f.name}: {len(want)} lines, {len(have)} rows"
                                   + ("" if len(want) != len(have) else " (text differs)"))
        rep["counts"]["typelog_lines"] = lines
    return rep


def run(fandata: Path, shiftlog: Path, typelog: Path | None, real_db: bool) -> dict:
    t = time.time()
    if real_db:
        db = mmadb.connect()
        rep = check(db, fandata, shiftlog, typelog)
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = mmadb.connect(Path(d) / "parity.db")
            fandb.import_all(db, fandata, shiftlog)
            if typelog:
                with db:
                    mmadb_build.build_typed(db, typelog)
            rep = check(db, fandata, shiftlog, typelog)
            db.close()
    rep["seconds"] = round(time.time() - t, 1)
    return rep


def _defaults():
    return fandb.default_fandata(), fandb.default_shiftlog(), Path(
        os.environ.get("MMA_TYPELOG") or (Path(mmadb.UD.TYPELOG_MESSAGES)))


def test_parity():                                     # pytest entry
    fd, sl, tl = _defaults()
    rep = run(fd, sl, tl, False)
    assert not (rep["diff"] or rep["missing"] or rep["extra"]), rep


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    fd, sl, tl = _defaults()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--fandata", default=str(fd))
    ap.add_argument("--shiftlog", default=str(sl))
    ap.add_argument("--typelog", default=str(tl))
    ap.add_argument("--db", action="store_true", help="check the real mma.db instead of a fresh import")
    a = ap.parse_args(argv)
    rep = run(Path(a.fandata), Path(a.shiftlog), Path(a.typelog), a.db)
    print(f"checked {rep['checked']} files, {rep['exact']} rebuilt exactly, in {rep['seconds']}s")
    print(json.dumps(rep["counts"], indent=1))
    for k in ("diff", "missing", "extra", "stale", "kept"):
        if rep[k]:
            print(f"{k}: {len(rep[k])}")
            for x in rep[k][:15]:
                print("   ", x)
    bad = rep["diff"] or rep["missing"] or rep["extra"]
    print("PARITY" if not bad else "NOT EQUAL")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
