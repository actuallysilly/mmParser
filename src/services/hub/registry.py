"""
hub/registry.py — MMA's feature and hotkey registries, read from the AHK source.

AHK still owns both registries: it binds the keys and gates the features at
runtime, so the declarations stay where they are (src/core/modes.ahk FEAT_Def,
src/core/hotkeys.ahk HK_Section / HK_Def). Every one is a one-line call with
literal strings, so Python reads those lines instead of keeping a second copy
that could drift. tools/test/hub_test.py checks the counts.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mmaini            # noqa: E402
import mmapaths as UD    # noqa: E402
import mmaprofile        # noqa: E402

SRC = UD.MMA_ROOT / "src" / "core"
_STR = r'"((?:[^"`]|`.)*)"'
_FEAT = re.compile(r"^FEAT_Def\(" + r",\s*".join([_STR] * 5) + r"\)")
_SECT = re.compile(r"^HK_Section\(" + _STR + r",\s*" + _STR + r"\)")
_HK = re.compile(r"^HK_Def\(" + _STR + r",\s*" + _STR + r"(?:,\s*(?:" + _STR + r")?)?")
HK_SEP = " | "


def _unesc(s: str) -> str:
    return re.sub(r"`(.)", r"\1", s)


def features() -> list[dict]:
    """FEAT_Def rows in declaration order: id, cfgKey, label, default, section."""
    out = []
    for line in (SRC / "modes.ahk").read_text(encoding="utf-8-sig").splitlines():
        m = _FEAT.match(line.strip())
        if m:
            id_, key, label, default, sect = (_unesc(g) for g in m.groups())
            out.append({"id": id_, "cfgKey": key, "label": label, "default": default, "section": sect})
    return out


def feature_on(f: dict) -> bool:
    """FEAT_Raw: the switch as written, before Easy mode is applied."""
    return mmaini.read(UD.SETTINGS, "Settings", f["cfgKey"], f["default"]).strip() == "1"


def hotkeys() -> tuple[list[dict], dict]:
    """HK_Def rows in order (id, label, when) and HK_Section labels."""
    defs, sects = [], {}
    for line in (SRC / "hotkeys.ahk").read_text(encoding="utf-8-sig").splitlines():
        t = line.strip()
        m = _SECT.match(t)
        if m:
            sects[_unesc(m.group(1))] = _unesc(m.group(2))
            continue
        m = _HK.match(t)
        if m:
            defs.append({"id": _unesc(m.group(1)), "label": _unesc(m.group(2)),
                         "when": _unesc(m.group(3) or "")})
    return defs, sects


def split_id(id_: str) -> tuple[str, str]:
    """HK_Split: [hotstring] splits at the first dot, everything else at the last."""
    if id_.startswith("hotstring."):
        return "hotstring", id_[10:]
    s, _, k = id_.rpartition(".")
    return s, k


def hotkeys_ini() -> Path:
    return mmaprofile.hotkeys_ini()


def key_of(id_: str) -> str:
    s, k = split_id(id_)
    return mmaini.read(hotkeys_ini(), s, k, "").strip()


def _hotstring_triggers(ini: Path) -> list[str]:
    out, in_sect = [], False
    if not ini.exists():
        return out
    for line in ini.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        t = line.strip()
        if t.startswith("[") and t.endswith("]"):
            in_sect = t[1:-1].lower() == "hotstring"
            continue
        if in_sect and "=" in t and not t.startswith(";"):
            trg = t.split("=", 1)[0].strip()
            if trg:
                out.append(trg)
    # HK_HotstringTriggers sorts them (StrCompare, case-insensitive, stable).
    return sorted(out, key=str.lower)


def help_rows() -> list[dict]:
    """HK_HelpRows: one row per bound KEY (an overload is two rows)."""
    defs, sects = hotkeys()
    ini = hotkeys_ini()
    defs = defs + [{"id": "hotstring." + t, "label": "Send hotstring  " + t, "when": ""}
                   for t in _hotstring_triggers(ini)]
    rows = []
    for d in defs:
        s, k = split_id(d["id"])
        v = mmaini.read(ini, s, k, "").strip()
        if not v:
            continue
        where = {"chrome": "Chrome only", "discord": "Discord only"}.get(d["when"], "")
        for key in (x.strip() for x in v.split(HK_SEP.strip())):
            if key:
                rows.append({"key": key, "what": d["label"], "group": sects.get(s, s), "where": where})
    return rows
