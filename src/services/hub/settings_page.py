"""
hub/settings_page.py — the Settings window's logic, ported from AHK.

The page (src/ui/webview/settings.html) is unchanged: it was always data-driven,
asking its host for the rows and sending back set / save / close / open. Its
host was src/ui/settings_webview.ahk; this is the same host in Python, step for
step (SWV_Load, SWV_Sync, SWV_Save, SWV_ModelsInfo).

Edits are held here until Save, so Close is a real discard. Save writes only what
changed, then tells every MMA script "settings changed" (message 0x8012, as AHK's
HK_Broadcast does), which is what makes renames and switches apply live.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmaini                 # noqa: E402
import mmapaths as UD         # noqa: E402
import registry               # noqa: E402
import settings_schema as SS  # noqa: E402

MSG_SETTINGS_CHANGED = 0x8012          # src/core/messages.ahk MMA_MSG_SETTINGS_CHANGED
MASS_MODELS = SS.saved_model_count


def _read_cfg(sect: str, key: str, default: str) -> str:
    return mmaini.read(UD.SETTINGS, sect, key, default).strip()


class SettingsPage:
    def __init__(self) -> None:
        self.val: dict[str, str] = {}
        self.feat: dict[str, str] = {}
        self.easy = False
        self.dirty = False
        self.load()

    # ── SWV_Load ──────────────────────────────────────────────────────────────
    def load(self) -> None:
        self.val = {}
        for row in SS.build(self._pending):
            if row["iniSect"]:
                self.val[row["id"]] = SS.saved(row)
        self.feat = {f["id"]: "1" if registry.feature_on(f) else "0" for f in registry.features()}
        self.easy = _read_cfg("Settings", "Mode", "advanced").lower() == "easy"
        self.dirty = False

    def _pending(self, id_: str, sect: str, key: str, default: str) -> str:
        if id_ in self.val:
            return self.val[id_]
        if not sect:
            return default
        return _read_cfg(sect, key, default)

    def fields(self) -> list[dict]:
        return SS.build(self._pending)

    # ── SWV_Sync ──────────────────────────────────────────────────────────────
    def state(self) -> dict:
        fields = []
        for f in self.fields():
            o = {"id": f["id"], "sect": f["sect"], "group": f["grp"], "type": f["type"],
                 "label": f["label"], "help": f["help"], "warn": 1 if f["warn"] else 0,
                 "value": self.val.get(f["id"], f["def"]), "tool": f["tool"]}
            if f["type"] == "choice":
                o["opts"] = [{"v": v, "l": l} for v, l in (f["opts"] or [])]
            fields.append(o)
        feats = [{"id": f["id"], "label": f["label"], "sect": f["section"], "on": self.feat.get(f["id"], "0")}
                 for f in registry.features()]
        return {"fields": fields, "features": feats, "models": self.models_info(),
                "help": registry.help_rows(), "easy": 1 if self.easy else 0,
                "dirty": 1 if self.dirty else 0,
                "theme": self.val.get("Theme") or _read_cfg("Settings", "Theme", "pink")}

    def slots_on(self, want: str) -> list[int]:
        n = max(1, min(int(self.val.get("ModelCount") or _read_cfg("Settings", "ModelCount", "3") or 3),
                       MASS_MODELS()))
        return [i for i in range(1, n + 1)
                if (self.val.get(f"Platform{i}") or _read_cfg("Settings", f"Platform{i}", "infloww")).lower() == want]

    def models_info(self) -> dict:
        on = screenmap_running()
        return {"ofSlots": self.slots_on("infloww"), "fanSlots": self.slots_on("fansly"),
                "detector": detector_line(), "serviceOn": 1 if on else 0,
                "service": ("● Screen Map is running." if on else
                            "○ Screen Map is not running - switch it on in Features, or set the"
                            " strategy above to Manual and pick the model in the window."),
                "pointHint": ("Set either order by pointing: click a model's tab in Infloww - or its card on"
                              " the Fansly rail - and press that model's key ("
                              + registry.key_of("mass.select.m1") + " / " + registry.key_of("mass.select.m2")
                              + "). The key knows which window is in front and teaches that one. High beep ="
                              " set, low beep = refused, tooltip says why.")}

    # ── messages from the page ────────────────────────────────────────────────
    def set(self, key: str, value) -> None:
        v = "" if value is None else str(value)
        if key == "__easy":
            self.easy = v == "1"
        elif key in self.feat:
            self.feat[key] = v
        else:
            self.val[key] = v
        self.dirty = True

    # ── SWV_Save ──────────────────────────────────────────────────────────────
    def save(self) -> list[str]:
        """Write what changed. Returns the labels of rows that need MMA restarted."""
        mmaini.write(UD.SETTINGS, "Settings", "Mode", "easy" if self.easy else "advanced")
        for f in registry.features():
            want = self.feat.get(f["id"])
            if want is not None and ("1" if registry.feature_on(f) else "0") != want:
                mmaini.write(UD.SETTINGS, "Settings", f["cfgKey"], "1" if want == "1" else "0")
        restart = []
        for f in self.fields():
            if f["id"] not in self.val or not f["iniSect"]:
                continue
            v = self.val[f["id"]]
            if SS.saved(f) == v:
                continue
            if f["type"] == "int":
                v = str(SS._int(v, f["def"], 0))
            mmaini.write(SS.file_of(f), f["iniSect"], f["iniKey"], v)
            if f["warn"]:
                restart.append(f["label"])
        # Order rows past the end of a site's model list name a slot that cannot happen.
        for sect, keep in (("Positional", len(self.slots_on("infloww"))), ("FanslyPos", len(self.slots_on("fansly")))):
            for i in range(keep + 1, MASS_MODELS() + 1):
                if _read_cfg(sect, f"Pos{i}", "") != "0":
                    mmaini.write(UD.SETTINGS, sect, f"Pos{i}", "0")
        broadcast(MSG_SETTINGS_CHANGED)
        self.load()
        return restart


# ── what the model detection sees (Screen Map, via live\detector_status.ini) ──
def detector_line() -> str:
    """One line: what Screen Map last saw (live/detector_status.ini)."""
    p = UD.DETECTOR
    if not p.exists():
        return "Screen Map has not written anything yet"
    get = lambda k: mmaini.read(p, "detector", k, "").strip()
    model, idx, tabs = get("active_model"), get("active_index"), get("tab_count")
    if not model:
        return "no Infloww Messages window in front" if tabs in ("", "0") else f"{tabs} tabs, none lit"
    names = {mmaini.read(UD.SETTINGS, "Settings", f"Model{i}", "").strip(): i for i in range(1, 13)}
    slot = names.get(model)
    return (f"tab {idx} of {tabs}   |   that tab is {model}   |   keys send "
            + (f"model {slot}" if slot else "nothing (not one of your models)"))


# ── Windows plumbing ──────────────────────────────────────────────────────────
_u32 = ctypes.windll.user32
_ENUM = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _mma_ahk_windows() -> list[int]:
    """Every AutoHotkey script window whose title is a file under the MMA folder."""
    root = str(UD.MMA_ROOT).lower() + "\\"
    found = []

    def cb(hwnd, _):
        cls = ctypes.create_unicode_buffer(64)
        _u32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "AutoHotkey":
            n = _u32.GetWindowTextLengthW(hwnd)
            t = ctypes.create_unicode_buffer(n + 1)
            _u32.GetWindowTextW(hwnd, t, n + 1)
            if t.value.lower().startswith(root):
                found.append(hwnd)
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return found


def broadcast(msg: int, wparam: int = 0) -> int:
    """HK_Broadcast: post `msg` to every MMA script. Returns how many got it."""
    n = 0
    for h in _mma_ahk_windows():
        if _u32.PostMessageW(h, msg, wparam, 0):
            n += 1
    return n


def screenmap_running() -> bool:
    return any("screenmap" in t.lower() for t in _python_titles())


def _python_titles() -> list[str]:
    # The runner names each tool's process; cheaper than WMI: the live map is
    # rewritten every second while Screen Map runs.
    try:
        import time
        return ["screenmap"] if time.time() - UD.LAYOUT_MAP.stat().st_mtime < 15 else []
    except OSError:
        return []
