"""
hub/hotkeys_page.py — the hotkey editor's logic, ported from AHK.

The page (src/ui/webview/hotkeys.html) is unchanged. Its host was
src/ui/hotkeys_webview.ahk; the rules both AHK editors shared (readable names,
the clash test, which keys Windows owns, the save) were src/ui/hotkeys_core.ahk.
Both are here, step for step. The key capture itself is keygrab.py.

Nothing is written until Save, so Close is a real discard. Save writes only the
rows that changed, stamps [meta] SchemaVersion, and tells every MMA script to
re-read its keys (HK_MSG_RELOAD), so a new key works at once, no restart.
"""
from __future__ import annotations

import ctypes
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmaini            # noqa: E402
import mmapaths as UD    # noqa: E402
import mmamsg               # noqa: E402  the message table + sender (src/core/messages.ahk)
import registry          # noqa: E402

HK_MSG_RELOAD = mmamsg.number("HK_MSG_RELOAD")      # from src/core/messages.ahk
HK_MSG_SUSPEND = mmamsg.number("HK_MSG_SUSPEND")
HK_SCHEMA = "3"
SEP = " | "
UNSET = None
NICE = {"LButton": "Left click", "RButton": "Right click", "MButton": "Middle click",
        "XButton1": "Mouse 4", "XButton2": "Mouse 5", "WheelUp": "Wheel up", "WheelDown": "Wheel down"}


# ── names (HKP_KeyTokens / HKP_Pretty / HKP_KeyLabel) ─────────────────────────
def key_list(v: str) -> list[str]:
    return [k.strip() for k in (v or "").split(SEP.strip()) if k.strip()]


def tokens(k: str) -> list[str]:
    out = []
    while k and k[0] in "^!+#":
        out.append({"^": "Ctrl", "!": "Alt", "+": "Shift", "#": "Win"}[k[0]])
        k = k[1:]
    out.append(NICE.get(k, k))
    return out


def pretty(k: str) -> str:
    keys = key_list(k)
    if len(keys) > 1:
        return ", ".join(pretty(x) for x in keys)
    return "+".join(tokens(k))


def label(k: str) -> str:
    return "—" if k == "" else pretty(k)


def is_mouse(key: str) -> bool:
    key = re.sub(r"^[\^!+#<>*~$]+", "", key.strip())
    return bool(re.match(r"(?i)^(?:L|R|M|X)Button[12]?$|^XButton[12]$|^Wheel(?:Up|Down|Left|Right)$", key))


# ── the registry, as the editor sees it ───────────────────────────────────────
class Registry:
    def __init__(self) -> None:
        defs, sects = registry.hotkeys()
        self.sect_order = list(sects)
        self.sect_label = sects
        ini = registry.hotkeys_ini()
        for t in registry._hotstring_triggers(ini):
            defs.append({"id": "hotstring." + t, "label": "Send hotstring  " + t, "when": "",
                         "owner": "message script"})
        self.meta = {d["id"]: d for d in defs}
        self.order = [d["id"] for d in defs]
        self.ini = ini
        self.default_ini = UD.DEFAULTS / "hotkeys.default.ini"

    def key(self, id_: str) -> str:
        s, k = registry.split_id(id_)
        return mmaini.read(self.ini, s, k, "").strip()

    def default(self, id_: str):
        s, k = registry.split_id(id_)
        v = mmaini.read(self.default_ini, s, k, "\x01unset")
        return UNSET if v == "\x01unset" else v.strip()


def owner_scripts() -> dict:
    """Each HK_Def's owner script (the 4th argument), for the row's caption."""
    src = (UD.MMA_ROOT / "src" / "core" / "hotkeys.ahk").read_text(encoding="utf-8-sig")
    out = {}
    for m in re.finditer(r'^HK_Def\("([^"]+)",\s*"(?:[^"`]|`.)*"\s*,\s*(?:"[^"]*")?\s*,\s*"([^"]*)"\)', src, re.M):
        out[m.group(1)] = m.group(2)
    return out


# ── clashes (HKP_Conflicts / HKP_CanCollide) ──────────────────────────────────
def conflicts(reg: Registry, pending: dict) -> dict:
    by_key: dict[str, list[str]] = {}
    for id_ in reg.order:
        if id_ not in pending:
            continue
        for k in key_list(pending[id_]):
            ids = by_key.setdefault(k.lower(), [])
            if id_ not in ids:
                ids.append(id_)
    out: dict[str, str] = {}
    for ids in by_key.values():
        if len(ids) < 2:
            continue
        for i, a in enumerate(ids):
            names = [reg.meta[b]["label"] for j, b in enumerate(ids) if i != j and can_collide(reg, a, b)]
            if names:
                out[a] = (out[a] + ", " if a in out else "") + ", ".join(names)
    return out


def can_collide(reg: Registry, a: str, b: str) -> bool:
    wa, wb = reg.meta[a]["when"], reg.meta[b]["when"]
    return not (wa and wb and wa != wb)


# ── keys Windows owns (HKP_SystemOwner / HKP_WindowsTable) ────────────────────
def _windows_table() -> dict:
    t = {}

    def add(mods, keys, what):
        for k in keys.split(" "):
            t[f"{mods}|{k}"] = what
    add("ca", "del", "security screen (Ctrl+Alt+Del)")
    add("ca", "tab", "window switcher")
    add("cs", "escape", "Task Manager")
    add("c", "escape", "Start menu")
    add("a", "tab escape f4 space", "window switching / closing")
    add("as", "tab", "window switcher")
    add("", "printscreen", "Snipping Tool")
    add("a", "printscreen", "screenshot of the window")
    add("cw", "d left right f4", "virtual desktops")
    add("cw", "enter n", "Narrator")
    add("cw", "o", "on-screen keyboard")
    add("cw", "c", "colour filters")
    add("cw", "s", "speech recognition")
    add("cw", "q", "Quick Assist")
    add("cw", "v", "sound output")
    add("cw", "f", "find PCs on the network")
    add("cw", "space", "switch keyboard language")
    add("cw", "1 2 3 4 5 6 7 8 9 0", "jump to a taskbar app's window")
    add("csw", "b", "restart the graphics driver")
    add("csw", "1 2 3 4 5 6 7 8 9 0", "open a taskbar app as admin")
    add("sw", "s", "Snipping Tool")
    add("sw", "m", "restore minimised windows")
    add("sw", "left right up down", "move / stretch the window")
    add("sw", "1 2 3 4 5 6 7 8 9 0", "open another copy of a taskbar app")
    add("aw", "1 2 3 4 5 6 7 8 9 0", "taskbar app's jump list")
    add("aw", "r g b k d printscreen", "Game Bar / HDR / mic / clock")
    add("w", "f1", "Windows help")
    return t


_WT = _windows_table()
_ALIAS = {"delete": "del", "esc": "escape", "return": "enter", "prtsc": "printscreen"}


def mma_owns(reg: Registry, key: str) -> bool:
    """HK_KeyOwner != "": the key is already bound somewhere in hotkeys.ini."""
    key = key.strip().lower()
    if not key or not reg.ini.exists():
        return False
    sect = None
    for line in reg.ini.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        t = line.strip()
        if t.startswith("[") and t.endswith("]"):
            sect = t[1:-1]
            continue
        if not sect or sect == "meta" or "=" not in t or t.startswith(";"):
            continue
        if any(k.lower() == key for k in key_list(t.split("=", 1)[1])):
            return True
    return False


def system_owner(reg: Registry, key: str) -> str:
    k = re.sub(r"^[*~$]+", "", key.strip())
    if not k or is_mouse(re.sub(r"^[\^!+#<>]+", "", k)):
        return ""
    c = a = s = w = False
    while k and k[0] in "^!+#<>":
        ch, k = k[0], k[1:]
        c, a, s, w = c or ch == "^", a or ch == "!", s or ch == "+", w or ch == "#"
    base = _ALIAS.get(k.lower(), k.lower())
    mods = ("c" if c else "") + ("a" if a else "") + ("s" if s else "") + ("w" if w else "")
    if w and base == "l":
        return "Windows: lock the PC (Win+L locks whatever else is held)"
    if mma_owns(reg, key):
        return ""
    if f"{mods}|{base}" in _WT:
        return "Windows: " + _WT[f"{mods}|{base}"]
    if mods == "w" and re.match(r"^([a-z0-9]|[.,;=\-/\\`'\[\]]|space|tab|enter|home|end|up|down|left|right|pause|printscreen)$", base):
        return f"Windows: Win+{k} is one of Windows' own shortcuts"
    vk = _vk_of(k)
    if not vk:
        return ""
    flags = (1 if a else 0) | (2 if c else 0) | (4 if s else 0) | (8 if w else 0) | 0x4000
    u32 = ctypes.windll.user32
    if u32.RegisterHotKey(None, 0xBFF0, flags, vk):
        u32.UnregisterHotKey(None, 0xBFF0)
        return ""
    return "another program running right now already uses it" if ctypes.GetLastError() == 1409 else ""


def _vk_of(name: str) -> int:
    import keygrab
    for vk, n in keygrab.NAMES.items():
        if n.lower() == name.lower():
            return vk
    if re.fullmatch(r"(?i)f([1-9]|1[0-9]|2[0-4])", name):
        return 0x6F + int(name[1:])
    if re.fullmatch(r"(?i)numpad[0-9]", name):
        return 0x60 + int(name[-1])
    if len(name) == 1:
        r = ctypes.windll.user32.VkKeyScanW(ord(name))
        return r & 0xFF if r != -1 else 0
    return {"del": 0x2E, "esc": 0x1B, "ins": 0x2D, "return": 0x0D}.get(name.lower(), 0)


def refuse_msg(key: str, why: str) -> str:
    return (f"{pretty(key)} is taken — {why}.\n\nPick another key. MMA's keys are Ctrl+Win+key"
            " (Ctrl+Shift+Win+key when that is taken).")


# ── the editor (HWV_*) ────────────────────────────────────────────────────────
class HotkeysPage:
    def __init__(self) -> None:
        self.load()

    def load(self) -> None:
        self.reg = Registry()
        self.owners = owner_scripts()
        self.pending = {i: self.reg.key(i) for i in self.reg.order}
        self.saved = dict(self.pending)
        self.defaults = {i: self.reg.default(i) for i in self.reg.order}

    def dirty(self) -> bool:
        return any(self.pending[i] != self.saved[i] for i in self.reg.order)

    def state(self) -> dict:
        clash = conflicts(self.reg, self.pending)
        rows, edits, off = [], 0, 0
        for i in self.reg.order:
            m, key, d = self.reg.meta[i], self.pending[i], self.defaults[i]
            unsaved = key != self.saved[i]
            edits += unsaved
            off += key == ""
            changed = (key != "") if d is UNSET else (key != d)
            rows.append({"id": i, "sect": registry.split_id(i)[0], "label": m["label"], "when": m["when"],
                         "owner": self.owners.get(i, m.get("owner", "")), "key": key,
                         "tokens": tokens(key) if key else [], "groups": [tokens(k) for k in key_list(key)],
                         "pretty": label(key), "flag": "edit" if unsaved else ("custom" if changed else ""),
                         "hasDef": 0 if d is UNSET else 1, "defLabel": "" if d is UNSET else label(d),
                         "clash": clash.get(i, "")})
        return {"sections": [{"id": s, "label": self.reg.sect_label.get(s, s)} for s in self.reg.sect_order],
                "rows": rows,
                "counts": {"total": len(self.reg.order), "edits": edits, "off": off, "clashes": len(clash)},
                "dirty": 1 if self.dirty() else 0, "ini": str(self.reg.ini),
                "theme": mmaini.read(UD.SETTINGS, "Settings", "Theme", "pink").strip()}

    def capture_info(self, id_: str) -> dict:
        s = registry.split_id(id_)[0]
        return {"on": 1, "id": id_, "label": self.reg.meta[id_]["label"],
                "section": self.reg.sect_label.get(s, ""), "current": label(self.pending[id_])}

    def assign(self, id_: str, key: str) -> str:
        """After a capture. Returns a refusal message, or ""."""
        if key == "<cancel>":
            return ""
        if key != "<clear>":
            why = system_owner(self.reg, key)
            if why:
                return refuse_msg(key, why)
        self.pending[id_] = "" if key == "<clear>" else key
        return ""

    def reset(self, id_: str) -> bool:
        d = self.defaults[id_]
        if d is UNSET:
            return False
        self.pending[id_] = d
        return True

    def reset_all(self) -> int:
        n = 0
        for i in self.reg.order:
            d = self.defaults[i]
            if d is not UNSET and self.pending[i] != d:
                self.pending[i] = d
                n += 1
        return n

    def save(self, broadcast=None) -> int:
        """HKP_SaveKeys: write what changed, stamp the schema, tell MMA. Returns the count."""
        n = 0
        for i in self.reg.order:
            s, k = registry.split_id(i)
            cur = mmaini.read(self.reg.ini, s, k, "\x01unset")
            if cur == "\x01unset" or cur.strip() != self.pending[i]:
                mmaini.write(self.reg.ini, s, k, self.pending[i])
                n += 1
        if n:
            mmaini.write(self.reg.ini, "meta", "SchemaVersion", HK_SCHEMA)
            if broadcast:
                broadcast(HK_MSG_RELOAD, 0)
        self.saved = dict(self.pending)
        return n
