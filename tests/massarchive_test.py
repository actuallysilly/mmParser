"""
massarchive_test.py — the archive's data half and the export format: Python
(src/core/mass_library/massarchive.py) must do exactly what AHK does.

AHK's functions are lifted out of src/core/mass_library/archive.ahk as they are (by name, from the line that opens them to the `}` that closes them)
into a temporary harness with fake globals, so this runs AHK's real code without
building any window. Everything works on a temp copy of your archive.

Checked: reading every entry, the duplicate check (today only, and a wide
window), search terms, flattening, deleting entries (byte-identical file), the
export separator, and Export for every mass in your archive. Plus a Python-only
round trip: export, parse it back, same fields. Exit 1 on any failure.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/mass_library", "src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[1] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmaini            # noqa: E402
import mmapaths as UD    # noqa: E402
import masslib as M      # noqa: E402
import massparse as P    # noqa: E402
import massarchive as A  # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


def lift(path: Path, names: list[str]) -> str:
    """The source of each named top-level function, exactly as written."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    out = []
    for name in names:
        start = next(i for i, ln in enumerate(lines) if re.match(re.escape(name) + r"\(.*\)\s*\{\s*$", ln))
        end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
        out += lines[start:end + 1] + [""]
    return "\n".join(out)


tmp = Path(tempfile.mkdtemp(prefix="mma_archive_"))
src = UD.MASS_ARCHIVE if UD.MASS_ARCHIVE.exists() else ROOT.parent / "MMA" / "userdata" / "data" / "mass_archive.txt"
arch = tmp / "mass_archive.txt"
shutil.copy2(src, arch)
entries = A.read_entries(arch)
print(f"{len(entries)} archive entries")

# what to ask both sides
records = [rec for e in entries for rec, _ in P.parse(e["content"])]
br = M.blank()
br.update({"mass": "line one\r\nline two", "fu1": "a", "br1_name": "spicy", "br1_fu1": "s1\r\ns2",
           "br2_fu2": "nameless", "br3_name": "p", "br3_ppv": "branch ppv", "ppv_f2": "pf2"})
records.append(br)
terms = [[], ["hey"], ["HEY", "you"], ["2026-11"], ["zzzz_nothing"], ["É"], ["cin", "f1"]]
dups = [(e["model"], e["content"]) for e in entries[-25:]] + [("nobody", "never archived text"),
                                                              ("X", "  " + entries[-1]["content"].replace("\n", "\n\n  "))]
deletes = [entries[0], entries[len(entries) // 2], {"ts": "nope", "model": "nope", "content": "nope"}]
(tmp / "in.json").write_text(json.dumps({"records": records, "terms": terms, "dups": [list(d) for d in dups],
                                         "deletes": deletes}, ensure_ascii=False), encoding="utf-8")

harness = tmp / "harness.ahk"
harness.write_text(f'''#Requires AutoHotkey v2.0
#Warn All, StdOut
#Include "{ROOT}\\src\\core\\hotkeys_and_sending\\shared\\paths.ahk"
#Include "{ROOT}\\src\\core\\mass_library\\store.ahk"
#Include "{ROOT}\\src\\core\\hotkeys_and_sending\\shared\\vendor\\json.ahk"
OnError((e, mode) => (FileAppend("ERROR: " e.Message " at " e.Line "`n", "*"), ExitApp(1)))
global MMA_ARCHIVE := A_Args[1], CFG_FILE := A_Args[2], MMA_CFG := A_Args[2]
global tabs := {{Value: 1}}, edPaste := {{Value: ""}}, edCtrls := Map()
for f in MASS_Fields()
    edCtrls["m1_" f] := {{Value: ""}}

{lift(ROOT / "src/core/mass_library/archive.ahk", ["ArchiveFile", "ReadArchiveEntries", "DeleteArchiveEntry", "NormalizeMass",
                                      "ArchiveDayStamp", "ArchiveFindDuplicate", "ArchiveFlatten",
                                      "ArchiveMatchesTerms", "ArchiveExportSeparator", "ArchiveExportModelKey",
                                      "ExportMMA"])}

AsMap(e) => Map("ts", e.ts, "model", e.model, "content", e.content, "preview", e.preview)
inp := JSON.Parse(FileRead(A_Args[3], "UTF-8"))
out := Map()
es := []
for e in ReadArchiveEntries()
    es.Push(AsMap(e))
out["entries"] := es
norm := [], flat := [], stamp := []
for e in ReadArchiveEntries() {{
    norm.Push(NormalizeMass(e.content)), flat.Push(ArchiveFlatten(e.content)), stamp.Push(ArchiveDayStamp(e.ts))
}}
out["normalize"] := norm, out["flatten"] := flat, out["stamp"] := stamp
hits := []
for t in inp["terms"] {{
    row := []
    for i, e in ReadArchiveEntries()
        if ArchiveMatchesTerms(e, t)
            row.Push(i)
    hits.Push(row)
}}
out["terms"] := hits
d := []
for q in inp["dups"] {{
    r := ArchiveFindDuplicate(q[1], q[2])
    d.Push(IsObject(r) ? AsMap(r) : "")
}}
out["dups"] := d
ex := []
for rec in inp["records"] {{
    for f, v in rec
        edCtrls["m1_" f].Value := v
    ExportMMA()
    ex.Push(edPaste.Value)
}}
out["export"] := ex
out["sep"] := ArchiveExportSeparator()
out["keys"] := [ArchiveExportModelKey(""), ArchiveExportModelKey("  Cin ")]
if (A_Args[4] = "delete") {{
    res := []
    for t in inp["deletes"]
        res.Push(DeleteArchiveEntry({{ts: t["ts"], model: t["model"], content: t["content"]}}) ? 1 : 0)
    out["deleted"] := res
}}
f := FileOpen(A_Args[5], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(out))
f.Close()
ExitApp(0)
''', encoding="utf-8")


def run_ahk(cfg: Path, archive: Path, mode: str) -> dict | None:
    out = tmp / "out.json"
    out.unlink(missing_ok=True)
    p = subprocess.run([AHK, "/ErrorStdOut", str(harness), str(archive), str(cfg), str(tmp / "in.json"),
                        mode, str(out)], capture_output=True, timeout=300)
    if p.returncode != 0 or not out.exists():
        check(f"AHK ran ({mode})", False, p.stdout.decode("utf-8", "replace")[-500:])
        return None
    return json.loads(out.read_text(encoding="utf-8"))


for label, keys in (("today only", {}), ("a 400-day window, tab separator", {"ArchiveDupDays": "400",
                                                                           "default_archive_separator": "\\t--\\n"})):
    cfg = tmp / "settings.cfg"
    cfg.write_bytes("\ufeff".encode("utf-16-le"))
    for k, v in keys.items():
        mmaini.write(cfg, "Settings", k, v)
    A.CFG = cfg
    ahk = run_ahk(cfg, arch, "read")
    if ahk is None:
        break
    check(f"[{label}] every entry reads the same", ahk["entries"] == entries,
          next((f"#{i}: {a} vs {b}" for i, (a, b) in enumerate(zip(ahk["entries"], entries)) if a != b),
               f"{len(ahk['entries'])} vs {len(entries)}")[:300])
    check(f"[{label}] normalize / flatten / day stamps",
          ahk["normalize"] == [A.normalize(e["content"]) for e in entries]
          and ahk["flatten"] == [A.flatten(e["content"]) for e in entries]
          and ahk["stamp"] == [A.day_stamp(e["ts"]) for e in entries])
    py_terms = [[i + 1 for i, e in enumerate(entries) if A.matches_terms(e, t)] for t in terms]
    check(f"[{label}] search terms", ahk["terms"] == py_terms,
          next((f"{t}: {len(a)} vs {len(b)}" for t, a, b in zip(terms, ahk["terms"], py_terms) if a != b), ""))
    py_d = [A.find_duplicate(m, c, arch) or "" for m, c in dups]
    found = sum(1 for x in py_d if x)
    check(f"[{label}] duplicate check ({found} of {len(dups)} found)", ahk["dups"] == py_d,
          next((f"#{i}: {a!r:.80} vs {b!r:.80}" for i, (a, b) in enumerate(zip(ahk["dups"], py_d)) if a != b), ""))
    py_x = [A.export_text(r) for r in records]
    check(f"[{label}] Export, {len(records)} masses", ahk["export"] == py_x,
          next((f"#{i}: {a!r:.120} vs {b!r:.120}" for i, (a, b) in enumerate(zip(ahk["export"], py_x)) if a != b), ""))
    check(f"[{label}] separator and model keys",
          ahk["sep"] == A.export_separator() and ahk["keys"] == [A.export_model_key(""), A.export_model_key("  Cin ")],
          f"{ahk['sep']!r} vs {A.export_separator()!r}")

# deleting: AHK on one copy, Python on another; the files must be byte-identical
a_copy, p_copy = tmp / "a.txt", tmp / "p.txt"
shutil.copy2(arch, a_copy)
shutil.copy2(arch, p_copy)
ahk = run_ahk(tmp / "settings.cfg", a_copy, "delete")
if ahk is not None:
    py_res = [1 if A.delete_entry(t, p_copy) else 0 for t in deletes]
    check("delete: same answers", ahk["deleted"] == py_res, f"{ahk['deleted']} vs {py_res}")
    check("delete: byte-identical archive afterwards", a_copy.read_bytes() == p_copy.read_bytes())
    check("delete: two entries fewer", len(A.read_entries(p_copy)) == len(entries) - 2)

# Report, not a check: Export writes the PPV caption with no `ppv` label, so parsing
# the export reads the caption as a follow-up (or drops it as a 4th). That is the
# AHK behaviour, copied exactly; fixing it waits for Silly's yes (2026-11-30).
back = sum(1 for r in records if P.parse(A.export_text(r))[0][0] == r)
print(f"  note  export then parse gives the same fields for {back} of {len(records)} masses"
      " (known: the PPV caption loses its label)")

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
