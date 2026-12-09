"""
llm/mmacfg.py — read MMA's settings (userdata/config/settings.cfg) from Python.

    feat("FanRecorder")                 a Settings ▸ Features switch (FEAT_Def in modes.ahk)
    setting("FanData", "Root", "D:\\FanData")   any value

Re-read only when the file changes. Was shiftlog.feat/setting; moved here
(2026-11-24) so nothing has to import the shift recorder to read a setting.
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

import configparser
from pathlib import Path
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[3] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

MMA_ROOT = Path(__file__).resolve().parents[3]
MMA_CFG = UD.SETTINGS
_cfg = {"mtime": None, "cp": None}


def setting(section: str, key: str, default: str = "") -> str:
    try:
        m = MMA_CFG.stat().st_mtime
    except OSError:
        return default
    if m != _cfg["mtime"]:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        for enc in ("utf-16", "utf-8-sig"):      # AHK writes UTF-16; be lenient
            try:
                cp.read(MMA_CFG, encoding=enc)
                break
            except (UnicodeError, configparser.Error):
                cp = configparser.ConfigParser(interpolation=None, strict=False)
        _cfg.update(mtime=m, cp=cp)
    return _cfg["cp"].get(section, key, fallback=default).strip()


def feat(key: str, default: str = "1") -> bool:
    """A MMA feature switch."""
    return setting("Settings", key, default) == "1"
