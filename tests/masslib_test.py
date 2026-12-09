"""
masslib_test.py — the mass library: Python must read, write and SEND exactly what
AHK does (src/core/mass_library/store.ahk, shape.ahk, sim_notes.ahk vs src/core/mass_library/masslib.py).

For your real masses.json and chat_sim.json (copied to a temp folder; the live
ones are only read) and for a made-up library full of awkward cases, under
several settings (branches off, Easy mode, FuSingle, a DefaultFu3, model count
out of range), it compares:

  * the document after loading (every model, slot and field)
  * the file MASS_Save writes — byte for byte
  * for every model, slot and branch: the transcript, the counts, the composer
    slots and the next empty one
  * the notes file: what is read, and the file written after a round of edits

Exit 1 on any failure.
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
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmaini          # noqa: E402
import mmapaths as UD  # noqa: E402
import masslib as M    # noqa: E402

AHK = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


def first_diff(a, b, path=""):
    """Where two JSON values first differ, as a readable path."""
    if type(a) is not type(b):
        return f"{path}: {a!r:.80} vs {b!r:.80}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}.{k}: only in {'AHK' if k in a else 'Python'}"
            d = first_diff(a[k], b[k], f"{path}.{k}")
            if d:
                return d
        return ""
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} vs {len(b)} items"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return ""
    return "" if a == b else f"{path}: {a!r:.80} vs {b!r:.80}"


tmp = Path(tempfile.mkdtemp(prefix="mma_masslib_"))


def live(p: Path) -> Path:
    """This checkout's file, or (in a work copy) the live folder's."""
    if p.exists():
        return p
    alt = ROOT.parent / "MMA" / p.relative_to(ROOT)
    return alt if alt.exists() else p


# ── the made-up library ───────────────────────────────────────────────────────
odd = M.blank()
odd.update({"mass": "hey 👋 you\nsecond line", "fu1": "  one\t", "fu1_5": "", "fu1_7": "three",
            "fu2": "two", "ppv_base": " blurb ", "ppv_f2": "after", "altGui": "1",
            "br1_name": "alt", "br1_fu1": "b one\r\nb two`nb three\n\n", "br1_ppv": "b ppv",
            "br2_fu2": "only f2", "br4_name": "  ", "br4_fu3": "nameless",
            "br6_name": "named but empty"})
weird = {"mass": 5, "fu1": True, "fu2": None, "fu3": 1.5, "unknown": "dropped", "br3_fu1": "x"}
synthetic = {"schema": 1, "models": [
    {"massNo": 2, "masses": [M.blank(), odd, weird]},
    {"massNo": 9, "masses": [odd]},
    "not a model",
    {"massNo": "3", "masses": "nope"},
    {"masses": [{}, {}, {}, odd]},
]}
sim_odd = {"schema": 1, "last": {"model": "2", "slot": True},
           "notes": {"1:1": {"branch": "1", "replies": {"fu1": "x", "fu2": ""}},
                     "1:2": {"branch": 1.5, "replies": "nope"},
                     "2:1": "junk", "2:3": {"replies": {"fu1": "keep"}},
                     "9:9": {"branch": 2, "replies": {}}}}

real_cfg = live(UD.SETTINGS)
CASES = [
    ("your library, your settings", live(UD.MASSES), live(UD.CHAT_SIM), {}),
    ("made-up library, FuSingle + DefaultFu3 + 4 models", None, None,
     {"FuSingle_1_1": "1", "FuSingle_2_3": "1", "DefaultFu3": "fall one`nfall two`n`nthree`nfour",
      "DefaultFu3On": "1", "AltFollowups": "1", "ModelCount": "4", "Model1": " Alice ", "Mode": "advanced"}),
    ("made-up library, branches and DefaultFu3 off", None, None,
     {"AltFollowups": "0", "DefaultFu3On": "0", "ModelCount": "2", "Mode": "advanced"}),
    ("made-up library, Easy mode", None, None,
     {"Mode": "easy", "DefaultFu3": "easy fallback", "ModelCount": "99"}),
]

for name, masses_src, sim_src, keys in CASES:
    case = tmp / f"case{CASES.index((name, masses_src, sim_src, keys))}"
    case.mkdir()
    cfg, masses, sim = case / "settings.cfg", case / "masses.json", case / "chat_sim.json"
    shutil.copy2(real_cfg, cfg) if real_cfg.exists() else cfg.write_bytes("\ufeff".encode("utf-16-le"))
    for k, v in keys.items():
        mmaini.write(cfg, "Settings", k, v)
    if masses_src is None:
        masses.write_text(json.dumps(synthetic, ensure_ascii=False), encoding="utf-8")
        sim.write_text(json.dumps(sim_odd), encoding="utf-8")
    else:
        shutil.copy2(masses_src, masses) if masses_src.exists() else None
        shutil.copy2(sim_src, sim) if sim_src.exists() else None
    sim_before = sim.read_bytes() if sim.exists() else None

    # AHK first, on its own copy of the notes file (it writes to it)
    ahk_sim = case / "chat_sim.ahk.json"
    if sim_before is not None:
        ahk_sim.write_bytes(sim_before)
    out, saved = case / "ahk.json", case / "saved.ahk.json"
    p = subprocess.run([AHK, "/ErrorStdOut", str(ROOT / "tests/masslib_dump.ahk"),
                        str(cfg), str(masses), str(ahk_sim), str(out), str(saved)],
                       capture_output=True, timeout=180)
    if p.returncode != 0 or not out.exists():
        check(f"{name}: AHK ran", False, p.stdout.decode("utf-8", "replace")[-400:])
        continue
    ahk = json.loads(out.read_text(encoding="utf-8"))

    # Python, pointed at the same files
    M.CFG, M.MASSES, M.CHAT_SIM = cfg, masses, sim
    doc = M.load()
    check(f"{name}: model count {ahk['modelCount']}", M.model_count() == ahk["modelCount"],
          f"{M.model_count()} vs {ahk['modelCount']}")
    models = []
    for mi in range(1, len(doc["models"]) + 1):
        slots = []
        for si in range(1, M.SLOTS + 1):
            m = M.get(doc, mi, si)
            views = []
            for b in range(len(M.branch_list(m)) + 1):
                tr = M.transcript(m, mi, b)
                nx = M.next_empty_slot(m, b)
                views.append({"transcript": tr, "counts": M.counts(tr),
                              "slots": M.write_slots(m, b), "next": nx["id"] if nx else ""})
            slots.append({"branches": M.branch_list(m), "views": views})
        models.append(slots)
    nviews = sum(len(s["views"]) for sl in models for s in sl)
    d = first_diff(ahk["models"], models)
    check(f"{name}: {len(models)} models, {nviews} transcripts", not d, d)

    M.MASSES = case / "saved.py.json"
    M.save(doc)
    a, b = saved.read_bytes(), M.MASSES.read_bytes()
    check(f"{name}: the saved file is byte-identical ({len(a)} bytes)", a == b,
          next((f"first difference at byte {i}: {a[i-20:i+20]!r} vs {b[i-20:i+20]!r}"
                for i in range(min(len(a), len(b))) if a[i] != b[i]), f"{len(a)} vs {len(b)} bytes"))

    writes = [M.slot_write(*c) for c in (("", "a", "line"), ("x\r\ny\n\n", "z", "line"),
                                         (" \t", "q", "line"), ("old", "new", "field"))]
    check(f"{name}: the composer's write rule", writes == ahk["writes"], f"{ahk['writes']} vs {writes}")
    check(f"{name}: DefaultFu3 fallback parts", M.fu_parts(M.blank(), 3) == ahk["fuParts3"],
          f"{ahk['fuParts3']} vs {M.fu_parts(M.blank(), 3)}")
    names = [M.model_name(n) for n in (1, 2, 3)]
    check(f"{name}: model names", names == ahk["names"], f"{ahk['names']} vs {names}")

    notes = M.sim_load()
    read = {"last": M.sim_last_at(notes),
            "for": {k: M.sim_for(notes, *map(int, k.split(":"))) for k in ("1:1", "1:2", "2:1", "2:3", "3:3")}}
    d = first_diff(ahk["sim"], read)
    check(f"{name}: the notes read the same", not d, d)
    M.sim_set(notes, 1, 1, {"fu1": "hey you", "fu2": "  ", "ppv": ""}, 2)
    M.sim_set(notes, 2, 3, {"fu1": " "}, 0)
    M.sim_set(notes, 3, 2, {"mass": "ok"}, 0)
    M.sim_set_last_at(notes, 3, 2)
    M.sim_save(notes)
    a, b = ahk_sim.read_bytes(), sim.read_bytes()
    check(f"{name}: the notes file written is byte-identical", a == b, f"{a[:120]!r} vs {b[:120]!r}")

# a broken library is kept aside, never overwritten
M.MASSES = tmp / "broken.json"
M.MASSES.write_text("{not json", encoding="utf-8")
doc = M.load()
check("a broken masses.json starts empty, says why, and keeps a copy",
      M.last_error != "" and len(list(tmp.glob("broken.json.broken-*"))) == 1
      and M.MASSES.read_text(encoding="utf-8") == "{not json" and len(doc["models"]) >= 3)

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
