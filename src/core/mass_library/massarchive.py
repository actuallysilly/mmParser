"""
massarchive.py — the mass archive and the export format, in Python.

A port of the data half of src/core/mass_library/archive.ahk (its window stays AHK until a
Python one is designed and approved), including ExportMMA,
which turns a mass back into text the parser reads. Proven equal to AHK by
tests/massarchive_test.py.

The archive is userdata\\data\\mass_archive.txt, one entry per parsed mass:

    [2026-11-29 14:03:12] [Cin]
    <the paste, as it was>
    ===END===

At most one entry per mass per calendar day (ArchiveDupDays widens that).
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import datetime as dt
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmapaths as UD   # noqa: E402
import mmaini           # noqa: E402
import masslib as M     # noqa: E402

ARCHIVE = UD.MASS_ARCHIVE
CFG = UD.SETTINGS
_trim = M._trim
_HEADER = re.compile(r"\[(.+?)\]\s+\[(.+?)\]$", re.ASCII)


def _ascii_lower(s: str) -> str:
    """AHK's case-insensitive InStr folds A-Z only."""
    return s.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def read_entries(path: Path | None = None) -> list[dict]:
    """ReadArchiveEntries: [{ts, model, content, preview}], oldest first."""
    path = path or ARCHIVE
    if not path.exists():
        return []
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    out = []
    for chunk in raw.split("===END==="):
        chunk = chunk.strip(" \t\r\n")
        if chunk == "":
            continue
        lines = chunk.replace("\r\n", "\n").split("\n")
        if len(lines) < 2:
            continue
        hm = _HEADER.match(_trim(lines[0]))
        if not hm:
            continue
        content = _trim("".join(ln + "\n" for ln in lines[1:]))
        preview = next((_trim(ln) for ln in content.split("\n") if _trim(ln) != ""), "")
        out.append({"ts": hm.group(1), "model": hm.group(2), "content": content, "preview": preview})
    return out


def _write_entries(path: Path, entries: list[dict]) -> None:
    text = "".join(f"[{e['ts']}] [{e['model']}]\n{e['content']}\n===END===\n\n" for e in entries)
    tmp = Path(str(path) + ".tmp")
    tmp.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))      # FileOpen "UTF-8" writes a BOM
    os.replace(tmp, path)


def delete_entry(target: dict, path: Path | None = None) -> bool:
    """Remove the first entry with the same ts, model and content. Re-reads the file."""
    path = path or ARCHIVE
    if not path.exists():
        return False
    kept, found = [], False
    for e in read_entries(path):
        if not found and (e["ts"], e["model"], e["content"]) == (target["ts"], target["model"], target["content"]):
            found = True
            continue
        kept.append(e)
    if not found:
        return False
    _write_entries(path, kept)
    return True


def normalize(s: str) -> str:
    """Compare on meaning, not layout: every non-blank line, trimmed, each + newline."""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(_trim(ln) + "\n" for ln in s.split("\n") if _trim(ln) != "")


def day_stamp(ts: str) -> str:
    d = re.sub(r"[^0-9]", "", _trim(ts)[:10])
    return d + "000000" if len(d) == 8 else ""


def _days_between(today: str, stamp: str) -> int | None:
    try:
        a = dt.datetime.strptime(today[:8], "%Y%m%d")
        b = dt.datetime.strptime(stamp[:8], "%Y%m%d")
    except ValueError:
        return None
    return (a - b).days


def dup_days() -> int:
    try:
        return int(mmaini.read(CFG, "Settings", "ArchiveDupDays", "0").strip())
    except ValueError:
        return 0


def find_duplicate(model: str, raw: str, path: Path | None = None, today: dt.date | None = None):
    """The archived copy of this mass from the last ArchiveDupDays days (default: today
    only), preferring the same model; None if there is none."""
    window = dup_days()
    if window < 0:
        return None
    want = normalize(raw)
    today_s = day_stamp((today or dt.date.today()).isoformat())
    if want == "" or today_s == "":
        return None
    other = None
    for e in read_entries(path):
        if normalize(e["content"]) != want:
            continue
        stamp = day_stamp(e["ts"])
        if stamp == "":
            continue
        age = _days_between(today_s, stamp)
        if age is None or not 0 <= age <= window:
            continue
        if _trim(e["model"]).lower() == _trim(model).lower():
            return e
        if other is None:
            other = e
    return other


def append(model: str, raw: str, path: Path | None = None, when: dt.datetime | None = None) -> None:
    """What Parse writes: `[ts] [model]`, the paste, `===END===`, a blank line."""
    path = path or ARCHIVE
    ts = (when or dt.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    new = not path.exists()
    with open(path, "ab") as f:
        if new:
            f.write(b"\xef\xbb\xbf")                 # FileAppend "UTF-8" starts a new file with a BOM
        f.write(f"[{ts}] [{model}]\n{raw}\n===END===\n\n".encode("utf-8"))


def flatten(s: str) -> str:
    s = s.replace("\r\n", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", _trim(s), flags=re.ASCII)


def matches_terms(e: dict, terms: list[str]) -> bool:
    hay = _ascii_lower(f"{e['ts']} {e['model']} {e['content']}")
    return all(_ascii_lower(t) in hay for t in terms)


def export_separator() -> str:
    sep = mmaini.read(CFG, "Settings", "default_archive_separator", "\\n")
    if sep == "":
        sep = "\\n"
    return sep.replace("\\n", "\n").replace("\\t", "\t")


def export_model_key(model: str) -> str:
    m = _trim(model)
    return m or "(no model)"


def export_text(rec: dict) -> str:
    """ExportMMA: a mass as paste text the parser reads back into the same fields."""
    def val(f):
        return _trim(rec.get(f, ""))

    def branch_lines(grp):
        out = ""
        for k in range(1, M.BRANCH_MAX + 1):
            nm = val(f"br{k}_name") or f"br{k}"
            for part in M.split_parts(val(f"br{k}_{grp}")):
                out += f"::{nm} {part}\n"
        return out

    result = ""
    v = val("mass")
    if v != "":
        v = v.replace("\r\n", "\n").replace("\r", "\n")
        result += f"!mm\n{v}\n---\n" if "\n" in v else f"!mm {v}\n"   # !mm, not !mma (Silly, 2026-12-10)
    for gi, grp in enumerate((("fu1", "fu1_5", "fu1_7"), ("fu2", "fu2_5", "fu2_7"), ("fu3", "fu3_5", "fu3_7")), 1):
        block = "".join(val(p) + "\n" for p in grp if val(p) != "") + branch_lines(f"fu{gi}")
        if block != "":
            result += "\n" + block
    v, ppv_br = val("ppv_base"), branch_lines("ppv")
    if v != "" or ppv_br != "":
        v = v.replace("\r\n", "\n").replace("\r", "\n")
        result += "\n" + (v + "\n" if v != "" else "ppv\n") + ppv_br
    block = "".join(val(p) + "\n" for p in ("ppv_f1", "ppv_f2", "ppv_f3") if val(p) != "")
    if block != "":
        result += "\n" + block
    return _trim(result)
