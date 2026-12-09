"""
mmaprofile.py — which profile's keys are active, for the Python side.

The AHK side resolves this in src/core/hotkeys_and_sending/shared/paths.ahk (MMA_ActiveProfile); this is the
same rule for Python services that read their own keys from hotkeys.ini
(automation, typelog) and for tools that report on them (usage report, Debug
Suite). A profile is userdata/config/profiles/<name>/ holding that person's
hotkeys.ini, shortcuts.ini, hotstring_key_expiry.ini and hotstring_usage.ini;
userdata/config/profile.ini [Profile] Active names it.

    active()          "Silly"
    profile_dir()     Path(.../userdata/config/profiles/Silly)
    hotkeys_ini()     that profile's hotkeys.ini (falls back to the old loose file)
    profiles()        every profile name
"""
from __future__ import annotations

import configparser
import getpass
import re
from pathlib import Path
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent))
import mmapaths as UD  # noqa: E402  every userdata path, named once

MMA_ROOT = Path(__file__).resolve().parents[3]
USERDATA = UD.USERDATA
PROFILES = UD.PROFILES
PROFILE_INI = UD.PROFILE_INI


def _read_ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    if path.exists():
        raw = path.read_bytes()
        enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        try:
            cp.read_string(raw.decode(enc, errors="replace"))
        except Exception:
            pass
    return cp


def active() -> str:
    name = _read_ini(PROFILE_INI).get("Profile", "Active", fallback="").strip()
    if not name or re.search(r'[\\/:*?"<>|]', name):
        name = re.sub(r"[^\w .-]", "", getpass.getuser()) or "Main"
    return name


def profile_dir() -> Path:
    return PROFILES / active()


def _personal(name: str) -> Path:
    p = profile_dir() / name
    return p if p.exists() else USERDATA / name      # before the first AHK start with profiles


def hotkeys_ini() -> Path:
    return _personal("hotkeys.ini")


def shortcuts_ini() -> Path:
    return _personal("shortcuts.ini")


def profiles() -> list[str]:
    return sorted(p.name for p in PROFILES.iterdir() if p.is_dir()) if PROFILES.exists() else []
