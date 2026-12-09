"""
hsdata.py — what the Hotstrings manager keeps beside your message scripts.

Ported 2026-11-29 from AHK, for the Python Hotstrings manager:

    overloads   src/core/hotkeys_and_sending/hotstrings/overloads.ahk   (OL_*)   hotstring_overloads.ini
    pins, uses  src/core/hotkeys_and_sending/hotstrings/usage.ahk       (HSU_*)  profiles\\<name>\\hotstring_usage.ini
    key expiry  src/core/hotkeys_and_sending/hotkey_registry/hotkeys.ahk           (HKX_*)  profiles\\<name>\\hotstring_key_expiry.ini
    hotstring keys                             [hotstring] in profiles\\<name>\\hotkeys.ini
    restarting a message script                src/core/ui/startup_scripts.ahk (SS_*)

AHK reads and writes all of these with IniRead / IniWrite / IniDelete, so this
uses the same Windows profile API (mmaini.api_*), never a hand-rolled writer.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[4] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src" / "core" / "system"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmaini          # noqa: E402
import mmapaths as UD  # noqa: E402
import mmaprofile      # noqa: E402

AHK = Path(r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe")


def _profile_file(name: str) -> Path:
    return mmaprofile.profile_dir() / name


def overloads_ini() -> Path:
    return UD.OVERLOADS


def usage_ini() -> Path:
    return _profile_file("hotstring_usage.ini")


def expiry_ini() -> Path:
    return _profile_file("hotstring_key_expiry.ini")


def hotkeys_ini() -> Path:
    return mmaprofile.hotkeys_ini()


# ── overloads (OL_*) ──────────────────────────────────────────────────────────
def ol_enc(text: str) -> str:
    t = text.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
    return t.replace("\n", "\\n")


def ol_dec(s: str) -> str:
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            nx = s[i + 1] if i + 1 < n else ""
            out.append("\n" if nx == "n" else "\\" if nx == "\\" else nx)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _int(v: str, default: int = 0) -> int:
    v = v.strip()
    return int(v) if v.lstrip("-").isdigit() else default


def ol_load_one(trigger: str):
    ini = overloads_ini()
    if not ini.exists():
        return None
    nv = _int(mmaini.api_read(ini, trigger, "variants", "0"))
    if nv < 1:
        return None
    variants = []
    for vi in range(1, nv + 1):
        steps = []
        for si in range(1, _int(mmaini.api_read(ini, trigger, f"v{vi}.steps", "0")) + 1):
            raw = mmaini.api_read(ini, trigger, f"v{vi}.{si}", "")
            if raw == "":
                continue
            fn, bar, tx = raw.partition("|")
            steps.append({"fn": fn.strip(), "text": ol_dec(tx)} if bar else {"fn": "snd", "text": ol_dec(raw)})
        if steps:
            variants.append(steps)
    if not variants:
        return None
    return {"file": mmaini.api_read(ini, trigger, "file", "").strip(),
            "options": mmaini.api_read(ini, trigger, "options", "").strip(),
            "mode": mmaini.api_read(ini, trigger, "mode", "ask").strip().lower(),
            "variants": variants}


def ol_load() -> dict:
    ini = overloads_ini()
    out = {}
    if not ini.exists():
        return out
    for sec in mmaini.api_sections(ini):
        e = ol_load_one(sec.strip())
        if e:
            out[sec.strip()] = e
    return out


def ol_remove(trigger: str) -> None:
    mmaini.api_delete_section(overloads_ini(), trigger)


def ol_save(trigger: str, file: str, options: str, variants: list, mode: str = "ask") -> None:
    ini = overloads_ini()
    ol_remove(trigger)
    mmaini.api_write(ini, trigger, "file", file.replace("/", "\\").rsplit("\\", 1)[-1])
    mmaini.api_write(ini, trigger, "options", options)
    mmaini.api_write(ini, trigger, "mode", mode.strip().lower())
    mmaini.api_write(ini, trigger, "variants", len(variants))
    for vi, steps in enumerate(variants, 1):
        mmaini.api_write(ini, trigger, f"v{vi}.steps", len(steps))
        for si, st in enumerate(steps, 1):
            mmaini.api_write(ini, trigger, f"v{vi}.{si}", st["fn"] + "|" + ol_enc(st["text"]))


def steps_to_variant(steps: list) -> dict:
    """StepsToVariant: a variant as the editor shows it, one message per line."""
    mode = "paste" if any(s["fn"].lower() == "sendtext" for s in steps) else "lines"
    text = "\r\n".join(s["text"].replace("\r\n", "\n").replace("\n", "\\n") for s in steps)
    return {"mode": mode, "text": text}


def variant_to_steps(v: dict) -> list:
    fn = "SendText" if v.get("mode") == "paste" else "snd"
    out = []
    for line in v.get("text", "").replace("\r\n", "\n").split("\n"):
        line = line.strip("\r")
        if line.strip(" \t") == "":
            continue
        out.append({"fn": fn, "text": line.replace("\\n", "\n")})
    return out


# ── pins and uses (HSU_*) ─────────────────────────────────────────────────────
def stamp() -> str:
    """A_Now A_MSec: yyyyMMddHHmmss + milliseconds."""
    now = datetime.now()
    return now.strftime("%Y%m%d%H%M%S") + f"{now.microsecond // 1000:03d}"


def usable(trigger: str) -> bool:
    trigger = trigger.strip()
    return bool(trigger) and "=" not in trigger and trigger[0] not in ";["


def _lines(section: str) -> list[tuple[str, str]]:
    ini = usage_ini()
    if not ini.exists():
        return []
    out = []
    for line in mmaini.api_section_lines(ini, section):
        k, eq, v = line.partition("=")
        if eq and k.strip():
            out.append((k.strip(), v.strip()))
    return out


def uses() -> dict:
    out = {}
    for trg, val in _lines("Used"):
        at, bar, cnt = val.partition("|")
        out[trg] = {"at": at.strip() if bar else val, "count": _int(cnt, 1) if bar else 1}
    return out


def pinned() -> list[dict]:
    """HSU_Pinned: in pin order (oldest stamp first)."""
    rows = [{"trigger": t, "at": at} for t, at in _lines("Pinned")]
    return sorted(rows, key=lambda r: r["at"].lower())


def is_pinned(trigger: str) -> bool:
    ini = usage_ini()
    return ini.exists() and mmaini.api_read(ini, "Pinned", trigger.strip(), "").strip() != ""


def toggle_pin(trigger: str) -> bool:
    """True = now pinned."""
    trigger = trigger.strip()
    if not usable(trigger):
        return False
    if is_pinned(trigger):
        mmaini.api_delete_key(usage_ini(), "Pinned", trigger)
        return False
    mmaini.api_write(usage_ini(), "Pinned", trigger, stamp())
    return True


def forget(trigger: str) -> None:
    trigger = trigger.strip()
    if trigger:
        mmaini.api_delete_key(usage_ini(), "Used", trigger)
        mmaini.api_delete_key(usage_ini(), "Pinned", trigger)


def rename(old: str, new: str) -> None:
    old, new = old.strip(), new.strip()
    if not old or not new or old == new:
        return
    if not usable(new):
        forget(old)
        return
    u = uses()
    if old in u:
        mmaini.api_write(usage_ini(), "Used", new, f"{u[old]['at']}|{u[old]['count']}")
    if is_pinned(old):
        mmaini.api_write(usage_ini(), "Pinned", new, mmaini.api_read(usage_ini(), "Pinned", old, stamp()))
    forget(old)


# ── hotstring keys and their expiry ───────────────────────────────────────────
def key_of(trigger: str) -> str:
    return mmaini.api_read(hotkeys_ini(), "hotstring", trigger, "").strip()


def set_key(trigger: str, key: str) -> None:
    if key:
        mmaini.api_write(hotkeys_ini(), "hotstring", trigger, key)
    else:
        mmaini.api_delete_key(hotkeys_ini(), "hotstring", trigger)


def rename_key(old: str, new: str) -> None:
    """HSE_Migrate's key half: the key and its expiry date move with the trigger."""
    k = key_of(old)
    if k:
        mmaini.api_delete_key(hotkeys_ini(), "hotstring", old)
        mmaini.api_write(hotkeys_ini(), "hotstring", new, k)
        exp = mmaini.api_read(expiry_ini(), "expires", old.strip(), "").strip()
        if exp:
            mmaini.api_delete_key(expiry_ini(), "expires", old.strip())
            mmaini.api_write(expiry_ini(), "expires", new.strip(), exp)


def migrate(rec: dict, new_trig: str, new_opts: str, new_rel: str) -> None:
    """HSE_Migrate: a renamed or moved hotstring takes its key, overloads and pin."""
    if new_trig != rec["trigger"]:
        rename_key(rec["trigger"], new_trig)
    e = ol_load_one(rec["trigger"])
    if e and e["variants"] and (new_trig != rec["trigger"] or new_opts != rec["options"] or new_rel != rec["file"]):
        ol_remove(rec["trigger"])
        ol_save(new_trig, new_rel, new_opts, e["variants"], e["mode"])
    if new_trig != rec["trigger"]:
        rename(rec["trigger"], new_trig)


# ── restarting a message script (SS_Pid / SS_Restart) ─────────────────────────
_u32 = ctypes.windll.user32


def script_pid(path: Path) -> int:
    """The running AutoHotkey process for this script (its window title starts with the path)."""
    want = str(path).lower()
    found = [0]
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        cls = ctypes.create_unicode_buffer(64)
        _u32.GetClassNameW(h, cls, 64)
        if cls.value == "AutoHotkey":
            n = _u32.GetWindowTextLengthW(h)
            t = ctypes.create_unicode_buffer(n + 1)
            _u32.GetWindowTextW(h, t, n + 1)
            if t.value.lower().startswith(want):
                pid = ctypes.c_ulong()
                _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                found[0] = pid.value
                return False
        return True

    _u32.EnumWindows(proto(cb), 0)
    return found[0]


def restart_script(path: Path) -> bool:
    """Stop it if it runs, then start it. True if it was running."""
    pid = script_pid(path)
    if pid:
        subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True)
        for _ in range(40):
            if not script_pid(path):
                break
            time.sleep(0.05)
    os.startfile(str(path))
    return bool(pid)


def restart_message_scripts(*rels: str) -> str:
    """HSE_Restart: restart the given message scripts if they run; say what happened."""
    done, idle = [], []
    for rel in rels:
        if not rel:
            continue
        path = UD.USERDATA / "hotstrings" / rel
        if not path.exists():
            continue
        label = rel.rsplit("\\", 1)[-1].removesuffix(".ahk")
        if script_pid(path):
            restart_script(path)
            done.append(label)
        else:
            idle.append(label)
    if done and idle:
        return f"restarted {' and '.join(done)}; {' and '.join(idle)} was not running"
    if done:
        return "restarted " + " and ".join(done)
    if idle:
        return " and ".join(idle) + " is not running, so it picks this up when it starts"
    return "nothing to restart"
