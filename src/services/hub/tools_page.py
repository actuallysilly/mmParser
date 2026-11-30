"""
hub/tools_page.py — the Tools window, as the Tools section of the Python Settings.

Ported 2026-11-29 from src/ui/tools_settings.ahk (TW_Sections and the Draw*
buttons) and src/ui/tools_window.ahk (On / Off / Restart). One card per tool:
its state, On / Off / Restart for a background service, one line on what it
does, its buttons, and its settings rows (the rows tagged with it).

What only the main window can do (switch a service through the SVC registry,
open one of its own AHK windows) is asked for with MMA_MSG_TOOLS (0x8014,
CORE_ToolsFromMsg in src/ui/main_core.ahk). Everything else happens here.
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmapaths as UD      # noqa: E402
import registry            # noqa: E402

MSG_TOOLS = 0x8014
_k32 = ctypes.windll.kernel32
_u32 = ctypes.windll.user32

# TW_Sections, in order. {grp} = a heading. Ported from tools_settings.ahk.
SECTIONS: list[dict] = [
    {'grp': 'AI suite'},
    {'id': 'aiSuite', 'label': 'Open an AI tool', 'draw': 'DrawAiSuite', 'desc': 'TestFlow is the training lab, Live Trainer grades the AI on your real chats, Fan Viewer shows every fan the recorder saved (chat, spend, lore card), Video → chat turns a recording into chats.'},
    {'grp': 'Model detection'},
    {'id': 'modelDetector', 'label': 'Model detector (Infloww)', 'draw': '', 'desc': 'Reads which Infloww tab is selected, so the shared keys follow the model on screen.'},
    {'id': 'fanslyDetector', 'label': 'Model detector (Fansly)', 'draw': '', 'desc': 'Reads which card is selected on the Fansly rail.'},
    {'grp': 'Chat reading and AI'},
    {'id': 'chatReader', 'label': '', 'draw': '', 'desc': 'Reads the open Infloww chat in the background — no clicks, no focus. Suggestions, the shift recorder and the purchase sound all use it.'},
    {'id': 'purchaseSound', 'label': 'Purchase sound', 'draw': 'DrawPurchaseSound', 'desc': "Plays a sound when a PPV in the open chat turns from 'not paid' to 'paid'."},
    {'id': 'unreadPing', 'label': 'Unread ping', 'draw': '', 'desc': "Pings when the number on Infloww's Unread pill reaches X, and again every N minutes while it stays there."},
    {'id': 'shiftLog', 'label': 'Shift recorder', 'draw': 'DrawShiftLog', 'desc': 'Saves every chat the chat reader sees, per fan, as AI training data.'},
    {'id': 'typelog', 'label': 'Typelog', 'draw': 'DrawTypelog', 'desc': 'Records every message you send in Infloww.'},
    {'id': 'autoword', 'label': 'Autoword', 'draw': '', 'desc': 'Next-word suggestions while you type; Ctrl+Tab rewords. Saving restarts it if anything changed.'},
    {'id': 'grammarFast', 'label': 'Fix grammar: fast mode', 'draw': '', 'desc': 'Fix grammar pastes the corrected text straight back instead of showing it first.'},
    {'id': 'llm', 'label': 'Local AI (Ollama)', 'draw': '', 'desc': 'The model behind suggestions, rewording and grammar. Read on every request — no restart.'},
    {'grp': 'Screen helpers'},
    {'id': 'statsOverlay', 'label': 'Stats overlay', 'draw': '', 'desc': "A small always-on-top box with today's sales and your PPV-to-fans ratio."},
    {'id': 'replyBox', 'label': 'Reply timers', 'draw': 'DrawReplyTimers', 'desc': 'A coloured border round any unread conversation that has waited too long.'},
    {'id': 'timer', 'label': 'Timer', 'draw': '', 'desc': 'A countdown that beeps and can repeat. One key opens its window, the other starts and stops it with no window.'},
    {'id': 'automation', 'label': 'Automation hotkeys', 'draw': '', 'desc': 'Serves the [automation] keys — sales tally, unsend and the rest. Keys are in Settings ▸ Hotkeys.'},
    {'grp': 'Library'},
    {'id': 'archive', 'label': 'Mass archive', 'draw': 'DrawArchive', 'desc': 'Keeps a dated copy of every mass you parse, so you can find it again.'},
    {'id': 'hotstrings', 'label': 'Hotstrings manager', 'draw': 'DrawHotstrings', 'desc': 'The searchable window for your message hotstrings.'},
    {'id': 'fastParse', 'label': 'Fast-parse autosave', 'draw': '', 'desc': "Saves a parsed mass straight into the right model's tab."},
    {'grp': 'Tools'},
    {'id': 'actionsMenu', 'label': 'Actions menu', 'draw': '', 'desc': 'A searchable list of everything MMA can do.'},
    {'id': 'quickActions', 'label': 'Quick actions', 'draw': '', 'desc': 'Big buttons for the actions you pinned in the Actions menu.'},
    {'id': 'recorder', 'label': 'Coordinate recorder', 'draw': '', 'desc': 'Records clicks and keys so you can replay them.'},
    {'id': 'capitalizer', 'label': 'Auto-capitalize', 'draw': '', 'desc': 'Capitalizes the first letter after you press Enter.'},
    {'id': 'ocrGrab', 'label': 'Add hotstring with OCR', 'draw': '', 'desc': 'Drag a box on screen; its text opens in Add hotstring.'},
    {'id': 'tabMarks', 'label': 'Tab bars', 'draw': '', 'desc': 'Draws dividers between the tabs on the Infloww strip.'},
    {'id': 'chatSim', 'label': 'Chat simulator', 'draw': 'DrawChatSim', 'desc': 'Write a mass while seeing it as a chat.'},
    {'id': 'calc', 'label': 'Payout calculator', 'draw': 'DrawCalc', 'desc': "USD in, EUR out: amount × the fees × today's USD→EUR rate − the amount to subtract. The rate is fetched live each time it opens."},
    {'id': 'shortcuts', 'label': 'Hotstring shortcuts', 'draw': '', 'desc': 'Type a trigger to run an MMA action.'},
    {'grp': 'While sending'},
    {'id': 'clickWall', 'label': 'Click wall', 'draw': '', 'desc': 'Holds a click on the chat list until a multi-part send has finished, so it never lands on the wrong fan.'},
    {'id': 'discord', 'label': 'Discord import', 'draw': '', 'desc': 'Where to read the channel name when you Ctrl+click import from Discord, and where MM Gatherer reads the messages.'},
    {'grp': 'System'},
    {'id': 'activity', 'label': 'Activity tracker', 'draw': 'DrawActivity', 'desc': 'Counts your typing time, per day.'},
    {'id': 'myFiles', 'label': 'Your files', 'draw': 'DrawMyFiles', 'desc': "Settings are in config, recordings in data (back that one up). live and cache are MMA's own and safe to delete while MMA is closed."}
]


def _key(hk_id: str) -> str:
    k = registry.key_of(hk_id)
    return f"   {pretty_key(k)}" if k else ""


def buttons(tool_id: str) -> list[tuple[str, tuple]]:
    """(label, action). Actions: ("tool", runner name) / ("ahk", CORE_ToolsFromMsg
    code) / ("folder", path) / ("sound", play | choose | default)."""
    if tool_id == "aiSuite":
        return [("TestFlow" + _key("util.testFlow"), ("tool", "testflow")),
                ("Live Trainer" + _key("util.liveTrainer"), ("tool", "livetrainer")),
                ("Fan Viewer" + _key("util.shiftViewer"), ("tool", "shiftview")),
                ("What's on screen", ("tool", "chatview")),
                ("Arena" + _key("util.arena"), ("tool", "arena")),
                ("Video \u2192 chat", ("tool", "videoimport")),
                ("Put shortcuts on the desktop", ("ahk", 7))]
    if tool_id == "purchaseSound":
        return [("Play it", ("sound", "play")), ("Choose a sound\u2026", ("sound", "choose")),
                ("Use the default", ("sound", "default"))]
    if tool_id == "shiftLog":
        return [("Open the folder", ("folder", UD.SHIFTLOG))]
    if tool_id == "typelog":
        return [("Open the folder", ("folder", UD.TYPELOG_MESSAGES))]
    if tool_id == "replyBox":
        return [("Calibrate and colours\u2026 (classic Tools window)", ("ahk", 6))]
    if tool_id == "archive":
        return [("Open the archive", ("ahk", 1))]
    if tool_id == "hotstrings":
        return [("Open the manager", ("ahk", 2))]
    if tool_id == "calc":
        return [("Open", ("ahk", 3))]
    if tool_id == "chatSim":
        return [("Open", ("ahk", 4))]
    if tool_id == "activity":
        return [("Open the chart", ("ahk", 5))]
    if tool_id == "myFiles":
        return [("Open my settings folder", ("folder", UD.CONFIG)),
                ("Open my data folder", ("folder", UD.DATA))]
    return []


def pretty_key(k: str) -> str:
    """HKP_Pretty, enough for a button: ^#F1 -> Ctrl+Win+F1."""
    mods = []
    while k and k[0] in "^!+#":
        mods.append({"^": "Ctrl", "!": "Alt", "+": "Shift", "#": "Win"}[k[0]])
        k = k[1:]
    return "+".join(mods + [k.upper() if len(k) == 1 else k])


# ── the service registry (SVC_Def in src/core/processes.ahk) ──────────────────
_SVC = re.compile(r'^SVC_Def\("([^"]+)",\s*"([^"]+)",\s*MMA_SRC\s*"([^"]+)"')
_EVT = re.compile(r'event:\s*"([^"]+)"')


def services() -> list[dict]:
    """SVC_ORDER, with what SVC_Running needs: kind, script path, stop event."""
    out = []
    src = (UD.MMA_ROOT / "src" / "core" / "processes.ahk").read_text(encoding="utf-8-sig")
    for line in src.splitlines():
        t = line.strip()
        m = _SVC.match(t)
        if m:
            out.append({"id": m.group(1), "kind": m.group(2),
                        "path": str(UD.MMA_ROOT / "src") + m.group(3), "event": ""})
            continue
        m = _EVT.search(t)
        if m and out and not out[-1]["event"]:
            out[-1]["event"] = m.group(1)
    return out


def _window_titles() -> list[str]:
    titles = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        n = _u32.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            _u32.GetWindowTextW(h, b, n + 1)
            titles.append(b.value.lower())
        return True

    _u32.EnumWindows(proto(cb), 0)
    return titles


def running(svc: dict, titles: list[str] | None = None) -> bool:
    """SVC_Running: a Python service's stop event exists; an AHK one's window does."""
    if svc["kind"] == "python":
        h = _k32.OpenEventW(0x0002, False, svc["event"]) if svc["event"] else 0
        if h:
            _k32.CloseHandle(h)
            return True
        return False
    p = svc["path"].lower()
    return any(t.startswith(p) for t in (titles if titles is not None else _window_titles()))


# ── what the page draws ───────────────────────────────────────────────────────
def label(s: dict, feats: dict) -> str:
    if s["label"]:
        return s["label"]
    if s["id"] in feats:
        return re.sub(r"\s*\(.*$", "", feats[s["id"]]["label"]).strip()
    return s["id"]


def tools_state(easy: bool) -> list[dict]:
    """The Tools cards with their live state (Refresh in tools_settings.ahk)."""
    feats = {f["id"]: f for f in registry.features()}
    svcs = {s["id"]: s for s in services()}
    titles = _window_titles()
    out = []
    for s in SECTIONS:
        if "grp" in s:
            out.append({"grp": s["grp"]})
            continue
        t = {"id": s["id"], "label": label(s, feats), "desc": s["desc"],
             "buttons": [b[0] for b in buttons(s["id"])], "service": 1 if s["id"] in svcs else 0,
             "state": "", "cls": "", "on": 0, "up": 0}
        if s["id"] in feats:
            on = registry.feature_on(feats[s["id"]])
            t["on"] = 1 if on else 0
            if s["id"] in svcs:
                up = running(svcs[s["id"]], titles)
                t["up"] = 1 if up else 0
                if up:
                    t["state"], t["cls"] = "\u25cf running", "up"
                elif on:
                    t["state"], t["cls"] = "\u25cf on, but not running", "warn"
                else:
                    t["state"], t["cls"] = "\u25cb off", ""
            else:
                t["state"], t["cls"] = (("\u25cf on", "up") if on
                                        else ("\u25cb off \u2014 switch on in Features", ""))
            if easy and on:
                t["state"], t["cls"] = "\u25cf on, but Easy mode keeps it off", "warn"
        if s["id"] == "shiftLog":
            def dot(fid):
                return "\u25cf" if fid in feats and registry.feature_on(feats[fid]) else "\u25cb"
            t["note"] = (f"Also saving: message times {dot('shiftTimes')}   fan panel {dot('shiftPanel')}"
                         f"   pictures {dot('shiftMedia')}   (switch each in Features)")
        if s["id"] == "purchaseSound":
            t["note"] = ("Sound: your own (userdata\\config\\sounds\\purchase.wav)"
                         if _custom_sound().exists() else "Sound: Windows' tada")
        out.append(t)
    return out


# ── doing things ──────────────────────────────────────────────────────────────
def main_window() -> int:
    """The running MMA main window (either kind), or 0."""
    import settings_page as sp
    for h in sp._mma_ahk_windows():
        n = _u32.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        _u32.GetWindowTextW(h, b, n + 1)
        if b.value.lower().endswith(("\\main_window.ahk", "\\webview_main_window.ahk")):
            return h
    return 0


def ask_main(code: int, arg: int = 0) -> bool:
    return ask_main_msg(MSG_TOOLS, code, arg)


def service_cmd(tool_id: str, act: str) -> bool:
    """On / Off / Restart through the main window's SVC registry."""
    order = [s["id"] for s in services()]
    if tool_id not in order:
        return False
    return ask_main({"on": 10, "off": 11, "restart": 12}[act], order.index(tool_id) + 1)


def _custom_sound() -> Path:
    return UD.SOUNDS / "purchase.wav"


def sound_path() -> Path:
    if _custom_sound().exists():
        return _custom_sound()
    return Path(os.environ.get("WINDIR", "C:\\Windows")) / "Media" / "tada.wav"


def play_sound() -> None:
    ctypes.windll.winmm.PlaySoundW(str(sound_path()), None, 0x20001)   # SND_FILENAME | SND_ASYNC


def stop_sound() -> None:
    ctypes.windll.winmm.PlaySoundW(None, None, 0)


def set_sound(src: str) -> None:
    stop_sound()
    UD.SOUNDS.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, _custom_sound())


def default_sound() -> None:
    stop_sound()
    try:
        _custom_sound().unlink()
    except FileNotFoundError:
        pass


def open_tool(name: str) -> None:
    import usage
    usage.note("tool", name, "tools window")
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    subprocess.Popen([str(pyw if pyw.exists() else py),
                      str(UD.MMA_ROOT / "src" / "services" / "runner" / "runner.pyw"), "--start", name],
                     cwd=str(UD.MMA_ROOT))


def ask_main_msg(msg: int, wparam: int = 0, lparam: int = 0) -> bool:
    """Post any MMA message to the running main window (e.g. MMA_MSG_ADD_HOTKEY 0x8011)."""
    h = main_window()
    if not h:
        return False
    pid = ctypes.c_ulong()
    _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    _u32.AllowSetForegroundWindow(pid.value)
    return bool(_u32.PostMessageW(h, msg, wparam, lparam))
