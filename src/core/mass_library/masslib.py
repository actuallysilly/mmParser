"""
masslib.py — the mass library in Python: the record, the file, and what a mass sends.

A port of three AHK files, kept together because they are one subject:

    src/core/mass_library/store.ahk      the record shape and masses.json (MASS_*)
    src/core/mass_library/shape.ahk      what a mass SENDS, in order (BranchList, MASS_Transcript …)
    src/core/ui/sim_notes.ahk  the chat simulator's fan lines, chat_sim.json (SIM_*)

Proven equal to AHK by tests/masslib_test.py: the same document after
loading, byte-identical files after saving, and the same transcript, counts and
composer slots for every model, slot and branch of the real library.

Two AHK habits are copied on purpose, because the answers must match:
  * Trim() strips spaces and tabs only, never line breaks  -> _trim()
  * StrLen() counts UTF-16 units, so an emoji is 2         -> _strlen()

A mass is a FLAT dict of string fields (fields() is the list). The library:

    {"schema": 1, "models": [{"massNo": 1, "masses": [{...}, {...}, {...}]}, ...]}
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
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mmapaths as UD   # noqa: E402
import mmaini           # noqa: E402

SCHEMA = 1
MODELS_MAX = 12
SLOTS = 3          # masses per model
BRANCH_MAX = 6     # named branches per mass
LQ, RQ, DOT = "“", "”", "·"

# Where things live; tests point these at temp copies.
MASSES = UD.MASSES
CHAT_SIM = UD.CHAT_SIM
CFG = UD.SETTINGS


def _trim(s) -> str:
    return str(s).strip(" \t")


def _strlen(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def _cfg(key: str, default: str = "", sect: str = "Settings") -> str:
    return mmaini.read(CFG, sect, key, default)


def model_count() -> int:
    """_MASS_SlotCount: [Settings] ModelCount, never below 3 or above 12."""
    try:
        n = int(_trim(_cfg("ModelCount", "3")))
    except ValueError:
        n = 3
    return max(3, min(n, MODELS_MAX))


# ── features (FEAT in core/modes.ahk) ────────────────────────────────────────
_FEAT_RE = re.compile(r'^FEAT_Def\(\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"(?:[^"]|"")*"\s*,\s*"([^"]*)"')
_feats: dict | None = None


def _feat_defs() -> dict:
    global _feats
    if _feats is None:
        _feats = {}
        for line in (HERE.parent / "hotkeys_and_sending" / "hotkey_registry" / "modes.ahk").read_text(encoding="utf-8-sig").splitlines():
            m = _FEAT_RE.match(line.strip())
            if m:
                _feats[m.group(1)] = (m.group(2), m.group(3))
    return _feats


def feat(id_: str) -> bool:
    """FEAT(): undeclared is always on; Easy mode switches every declared one off."""
    d = _feat_defs().get(id_)
    if d is None:
        return True
    if _trim(_cfg("Mode", "advanced")).lower() == "easy":
        return False
    return _trim(_cfg(d[0], d[1])) == "1"


# ── the record ────────────────────────────────────────────────────────────────
def branch_fields(n: int) -> list[str]:
    return [f"br{n}_name", f"br{n}_fu1", f"br{n}_fu2", f"br{n}_fu3", f"br{n}_ppv"]


def fields() -> list[str]:
    out = ["mass", "fu1", "fu1_5", "fu1_7", "fu2", "fu2_5", "fu2_7",
           "fu3", "fu3_5", "fu3_7", "ppv_base", "ppv_f1", "ppv_f2", "ppv_f3"]
    for n in range(1, BRANCH_MAX + 1):
        out += branch_fields(n)
    return out + ["altGui"]


FIELDS = fields()
FIELD_SET = set(FIELDS)


def is_multiline(field: str) -> bool:
    return field == "ppv_base" or re.fullmatch(r"br\d+_(fu\d|ppv)", field) is not None


def split_parts(stored: str) -> list[str]:
    s = stored.replace("\r\n", "\n").replace("`n", "\n")
    return [_trim(p) for p in s.split("\n") if _trim(p) != ""]


def blank() -> dict:
    return {f: "" for f in FIELDS}


def _string(v) -> str:
    """AHK String() of a parsed JSON value (true/false read as 1/0, null as "")."""
    if v is True:
        return "1"
    if v is False:
        return "0"
    if v is None:
        return ""
    return v if isinstance(v, str) else str(v)


def default() -> dict:
    return {"schema": SCHEMA,
            "models": [{"massNo": 1, "masses": [blank() for _ in range(SLOTS)]} for _ in range(model_count())]}


def normalise(doc) -> dict:
    """Every model, every slot, every field; keys it does not know are dropped."""
    if not isinstance(doc, dict):
        doc = {}
    src = doc.get("models") if isinstance(doc.get("models"), list) else []
    out = {"schema": SCHEMA, "models": []}
    for mi in range(max(model_count(), len(src))):
        sm = src[mi] if mi < len(src) and isinstance(src[mi], dict) else {}
        sms = sm.get("masses") if isinstance(sm.get("masses"), list) else []
        masses = []
        for si in range(SLOTS):
            rec = blank()
            if si < len(sms) and isinstance(sms[si], dict):
                for f, v in sms[si].items():
                    if f in rec:
                        rec[f] = _string(v)
            masses.append(rec)
        try:
            no = int(float(_string(sm["massNo"]))) if "massNo" in sm else 1
        except ValueError:
            no = 1
        out["models"].append({"massNo": no if 1 <= no <= SLOTS else 1, "masses": masses})
    return out


def dumps(doc) -> str:
    """JSON.Stringify(doc, "  ") from src/core/hotkeys_and_sending/shared/vendor/json.ahk: sorted keys, 2 spaces."""
    return json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True)


last_error = ""


def load() -> dict:
    """The whole library. Never raises: a broken file is copied aside and reported
    in `last_error`, and the window starts from an empty library rather than dying."""
    global last_error
    last_error = ""
    if not MASSES.exists():
        return default()
    try:
        raw = MASSES.read_text(encoding="utf-8")
        if raw.startswith("﻿"):
            raw = raw[1:]
        doc = json.loads(raw)
    except (OSError, ValueError) as e:
        bak = Path(str(MASSES) + ".broken-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
        try:
            shutil.copy2(MASSES, bak)
        except OSError:
            pass
        last_error = f"masses.json could not be read ({e}); a copy was kept at {bak}"
        return default()
    return normalise(doc)


def _write_atomic(path: Path, text: str) -> None:
    tmp = Path(str(path) + ".tmp")
    try:
        tmp.write_bytes(text.encode("utf-8"))     # no BOM: illegal at the start of JSON
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def save(doc) -> None:
    """Temp file + move, so a crash mid-write leaves the old library whole. Raises OSError."""
    _write_atomic(MASSES, dumps(normalise(doc)))


def get(doc, model: int, slot: int) -> dict:
    return doc["models"][model - 1]["masses"][slot - 1]


def put(doc, model: int, slot: int, rec: dict) -> None:
    doc["models"][model - 1]["masses"][slot - 1] = rec


def mass_no(doc, model: int) -> int:
    return doc["models"][model - 1]["massNo"]


def model_name(n: int) -> str:
    v = _trim(_cfg(f"Model{n}", ""))
    return v or f"Model {n}"


# ── what a mass sends (shape.ahk) ─────────────────────────────────────────────
def branch_list(m: dict) -> list[dict]:
    """Non-empty branches: [{name, fu: [[parts], [parts], [parts]], ppv}]."""
    out = []
    if not feat("altFollowups"):
        return out
    for k in range(1, BRANCH_MAX + 1):
        keys = [f"br{k}_fu1", f"br{k}_fu2", f"br{k}_fu3", f"br{k}_ppv"]
        if not any(_trim(m.get(key, "")) != "" for key in keys):
            continue
        name = _trim(m.get(f"br{k}_name", ""))
        out.append({"name": name or f"branch {k}",
                    "fu": [split_parts(m.get(keys[g], "")) for g in range(3)],
                    "ppv": _trim(m.get(keys[3], ""))})
    return out


def default_fu3_parts() -> list[str]:
    if not feat("defaultFu3"):
        return ["", "", ""]
    return split_parts(_cfg("DefaultFu3", ""))


def fu_parts(m: dict, group: int) -> list[str]:
    parts = [m[f"fu{group}"], m[f"fu{group}_5"], m[f"fu{group}_7"]]
    if group != 3 or any(_trim(p) != "" for p in parts):
        return parts
    return default_fu3_parts()


def fu_single(model: int, group: int) -> bool:
    return _cfg(f"FuSingle_{model}_{group}", "0") == "1"


def _group_empty(m: dict, group: int) -> bool:
    return all(_trim(m[f"fu{group}{sfx}"]) == "" for sfx in ("", "_5", "_7"))


def transcript(m: dict, model: int = 1, branch_no: int = 0) -> list[dict]:
    """MASS_Transcript: [{key, label, kind, messages: [{text, fields}], note}]."""
    branches = branch_list(m)
    on = 1 <= branch_no <= len(branches)
    br = branches[branch_no - 1] if on else None
    out = [{"key": "mass", "label": "!mm", "kind": "paste",
            "messages": [] if _trim(m["mass"]) == "" else [{"text": m["mass"], "fields": ["mass"]}],
            "note": "pasted into the box — no Enter, so you read it before it goes"}]
    for g in (1, 2, 3):
        note, parts, srcs = "", [], []
        if on and br["fu"][g - 1]:
            for p in br["fu"][g - 1]:
                parts.append(p)
                srcs.append(f"br{branch_no}_fu{g}")
            note = f"branch {LQ}{br['name']}{RQ}"
        else:
            if on:
                note = f"branch {LQ}{br['name']}{RQ} has no f{g} — the trunk's wording goes out"
            for i, p in enumerate(fu_parts(m, g), 1):
                if _trim(p) == "":
                    continue
                parts.append(_trim(p))
                srcs.append(f"fu{g}" + ("" if i == 1 else "_5" if i == 2 else "_7"))
            if g == 3 and parts and _group_empty(m, 3):
                note = "the mass has no f3 — this is the DefaultFu3 text from Settings"
        msgs = []
        if parts:
            if fu_single(model, g):
                msgs.append({"text": "\n".join(parts), "fields": srcs})
                note = (note + "   ·   " if note else "") + \
                    f"{len(parts)} part(s) joined into ONE message (FuSingle_{model}_{g})"
            else:
                msgs = [{"text": p, "fields": [srcs[i]]} for i, p in enumerate(parts)]
        out.append({"key": f"fu{g}", "label": f"F{g}", "kind": "send", "messages": msgs, "note": note})
    use_br = on and _trim(br["ppv"]) != ""
    ppv_txt = _trim(br["ppv"]) if use_br else _trim(m["ppv_base"])
    ppv_fld = f"br{branch_no}_ppv" if use_br else "ppv_base"
    out.append({"key": "ppv", "label": "PPV", "kind": "paste",
                "messages": [] if ppv_txt == "" else [{"text": ppv_txt, "fields": [ppv_fld]}],
                "note": "pasted like the opener — the blurb you attach the media to"})
    msgs = [{"text": _trim(m[f"ppv_f{i}"]), "fields": [f"ppv_f{i}"]}
            for i in (1, 2, 3) if _trim(m[f"ppv_f{i}"]) != ""]
    out.append({"key": "ppvfus", "label": "PPV f/u", "kind": "send", "messages": msgs, "note": ""})
    return out


def counts(beats: list[dict]) -> dict:
    sent = pasted = chars = 0
    for b in beats:
        for msg in b["messages"]:
            chars += _strlen(msg["text"])
            if b["kind"] == "paste":
                pasted += 1
            else:
                sent += 1
    return {"sent": sent, "pasted": pasted, "chars": chars}


def write_slots(m: dict, branch_no: int = 0) -> list[dict]:
    """MASS_WriteSlots: the ordered places a composer writes into."""
    branches = branch_list(m)
    on = 1 <= branch_no <= len(branches)
    bn = branches[branch_no - 1]["name"] if on else ""
    out = []

    def add(id_, field, beat, label, kind, mode):
        out.append({"id": id_, "field": field, "beat": beat, "label": label, "kind": kind, "mode": mode})

    add("mass", "mass", "mass", "Opener (shared with the trunk)" if on else "Opener", "paste", "field")
    for g in (1, 2, 3):
        if on:
            add(f"fu{g}", f"br{branch_no}_fu{g}", f"fu{g}", f"F{g}  {DOT}  {bn}", "send", "line")
        else:
            add(f"fu{g}", f"fu{g}", f"fu{g}", f"F{g}  part 1", "send", "field")
            add(f"fu{g}_5", f"fu{g}_5", f"fu{g}", f"F{g}  part 2", "send", "field")
            add(f"fu{g}_7", f"fu{g}_7", f"fu{g}", f"F{g}  part 3", "send", "field")
    if on:
        add("ppv", f"br{branch_no}_ppv", "ppv", f"PPV blurb  {DOT}  {bn}", "paste", "field")
    else:
        add("ppv", "ppv_base", "ppv", "PPV blurb", "paste", "field")
    for i in (1, 2, 3):
        add(f"ppv_f{i}", f"ppv_f{i}", "ppvfus", f"PPV f/u {i} (shared)" if on else f"PPV f/u {i}", "send", "field")
    return out


def next_empty_slot(m: dict, branch_no: int = 0) -> dict | None:
    for s in write_slots(m, branch_no):
        if _trim(m.get(s["field"], "")) == "":
            return s
    return None


def slot_write(current: str, text: str, mode: str) -> str:
    if mode != "line":
        return text
    cur = current.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return text if _trim(cur) == "" else cur + "\n" + text


# ── the chat simulator's notes (sim_notes.ahk) ────────────────────────────────
def _is_int(v) -> bool:
    """AHK IsInteger: an integer, or a string that reads as one."""
    if isinstance(v, bool):
        return True                       # parsed true/false are 1/0 in AHK
    if isinstance(v, int):
        return True
    return isinstance(v, str) and re.fullmatch(r"[ \t]*[+-]?(\d+|0x[0-9a-fA-F]+)[ \t]*", v) is not None


def _raw(v):
    """The value as AHK hands it on: unchanged, except true/false, which it parsed as 1/0."""
    return int(v) if isinstance(v, bool) else v


def as_int(v) -> int:
    """AHK Integer() of a value _is_int() accepted."""
    if isinstance(v, str):
        v = v.strip()
        return int(v, 16) if v.lower().lstrip("+-").startswith("0x") else int(v)
    return int(v)


def sim_load() -> dict:
    blank_doc = {"schema": SCHEMA, "notes": {}}
    if not CHAT_SIM.exists():
        return blank_doc
    try:
        doc = json.loads(CHAT_SIM.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return blank_doc
    if not isinstance(doc, dict) or not isinstance(doc.get("notes"), dict):
        return blank_doc
    return doc


def sim_save(doc: dict) -> bool:
    doc["schema"] = SCHEMA
    try:
        _write_atomic(CHAT_SIM, dumps(doc))
        return True
    except OSError:
        return False


def sim_last_at(doc: dict) -> dict:
    last = doc.get("last")
    if not isinstance(last, dict):
        return {"model": 1, "slot": 1}
    return {k: _raw(last[k]) if k in last and _is_int(last[k]) else 1 for k in ("model", "slot")}


def sim_set_last_at(doc: dict, model: int, slot: int) -> dict:
    doc["last"] = {"model": model, "slot": slot}
    return doc


def sim_key(model: int, slot: int) -> str:
    return f"{model}:{slot}"


def sim_for(doc: dict, model: int, slot: int) -> dict:
    n = doc["notes"].get(sim_key(model, slot))
    if not isinstance(n, dict):
        return {"branch": 0, "replies": {}}
    return {"branch": _raw(n["branch"]) if "branch" in n and _is_int(n["branch"]) else 0,
            "replies": n["replies"] if isinstance(n.get("replies"), dict) else {}}


def sim_set(doc: dict, model: int, slot: int, replies: dict, branch: int) -> dict:
    keep = {k: _string(v) for k, v in replies.items() if _trim(_string(v)) != ""}
    if not keep and not branch:
        doc["notes"].pop(sim_key(model, slot), None)
        return doc
    doc["notes"][sim_key(model, slot)] = {"branch": branch, "replies": keep}
    return doc
