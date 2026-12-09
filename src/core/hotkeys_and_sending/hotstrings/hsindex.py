"""
hsindex.py — your message library, read out of the .ahk message scripts.

Ported 2026-11-29 from src/core/hotkeys_and_sending/hotstrings/index.ahk (HSI_*), step for step, for the
Python Hotstrings manager. tests/hsindex_test.py runs the AHK index over the
same files and requires every record to match.

One record (dict):
    file     source file, relative to userdata\\hotstrings ("general.ahk", "accounts\\BRI.ahk")
    line     1-based line of the trigger
    options  between the first two colons  (":*:" -> "*",  "::" -> "")
    trigger  what you type
    steps    [{fn, text, ms}] one per snd()/SendText()/Sendt() call, escapes resolved
    plain    the body is send calls only (so it can be rebuilt from steps)
    preview  every step's text on one line
    raw      the body source verbatim
    added    "YYYY-MM-DD[ HH:mm]" from a "; @added" comment above, or ""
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

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402

HSI_DIR = UD.USERDATA / "hotstrings"
ACC_DIR = HSI_DIR / "accounts"
_TRIGGER = re.compile(r"^\s*:([^:]*):(.+?)::(.*)$")
_SENDFN = re.compile(r"(?i)^(snd|SendText|Sendt)\s*\(")
_ADDED = re.compile(r"^;\s*@added\s+(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)\s*$")
_MS = re.compile(r"^\s*,\s*([^),]+)")


def _trim(s: str) -> str:
    """AHK Trim: spaces and tabs only."""
    return s.strip(" \t")


def files() -> list[str]:
    out = []
    if (HSI_DIR / "general.ahk").exists():
        out.append("general.ahk")
    if ACC_DIR.is_dir():
        for p in sorted(ACC_DIR.glob("*.ahk"), key=lambda p: p.name.upper()):
            out.append("accounts\\" + p.name)
    return out


def read_lines(path: Path) -> list[str]:
    """FileRead UTF-8 (BOM dropped), split on LF, CR trimmed from each line's ends."""
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    return [ln.strip("\r") for ln in text.split("\n")]


def build() -> list[dict]:
    records: list[dict] = []
    for rel in files():
        path = HSI_DIR / rel
        if path.exists():
            try:
                parse_file(rel, read_lines(path), records)
            except OSError:
                pass
    return records


def parse_file(rel: str, lines: list[str], out: list[dict]) -> None:
    n = len(lines)
    i = 1                                           # 1-based, as in AHK
    while i <= n:
        m = _TRIGGER.match(lines[i - 1])
        if not m:
            i += 1
            continue
        options, trigger, rest = m.group(1), m.group(2), m.group(3)
        trigger_line = i
        added = added_above(lines, trigger_line)
        if "{" in rest:
            stream = rest[rest.index("{"):]
            j = i + 1
            while j <= n:
                stream += "\n" + lines[j - 1]
                j += 1
        else:
            j = i + 1
            while j <= n and "{" not in lines[j - 1]:
                j += 1
            if j > n:
                out.append(record(rel, trigger_line, options, trigger, "", added))
                i += 1
                continue
            stream = lines[j - 1][lines[j - 1].index("{"):]
            k = j + 1
            while k <= n:
                stream += "\n" + lines[k - 1]
                k += 1
            i = j
        close = match_brace(stream)
        if close == 0:
            out.append(record(rel, trigger_line, options, trigger, "", added))
            i = trigger_line + 1
            continue
        body = stream[1:close - 1]
        consumed = stream[:close].count("\n")
        out.append(record(rel, trigger_line, options, trigger, body, added))
        i = (i if i >= trigger_line else trigger_line) + consumed + 1


def record(rel, line, options, trigger, body, added="") -> dict:
    steps = steps_from_body(body)
    preview = "   ·   ".join(s["text"] for s in steps)
    preview = preview.replace("\r", " ").replace("\n", " ")
    return {"file": rel, "line": line, "options": options, "trigger": trigger, "steps": steps,
            "preview": preview, "raw": body, "added": added, "plain": body_is_plain(body)}


def _body_lines(body: str) -> list[str]:
    return [ln.strip("\r") for ln in body.split("\n")]


def body_is_plain(body: str) -> bool:
    for raw in _body_lines(body):
        line = _trim(raw)
        if line == "" or line.startswith(";"):
            continue
        if not _SENDFN.match(line):
            return False
    return True


def added_above(lines: list[str], trigger_line: int) -> str:
    j = trigger_line - 1
    while j >= 1 and _trim(lines[j - 1]) == "":
        j -= 1
    if j < 1:
        return ""
    m = _ADDED.match(_trim(lines[j - 1]))
    return _trim(m.group(1)) if m else ""


def steps_from_body(body: str) -> list[dict]:
    steps = []
    for raw in _body_lines(body):
        line = _trim(raw)
        fm = _SENDFN.match(line) if line else None
        if not fm:
            continue
        q = line.find('"')
        if q < 0:
            continue
        txt, after = read_string(line, q)
        ms = ""
        if fm.group(1).lower() == "sendt":
            am = _MS.match(line[after:])
            if am:
                ms = _trim(am.group(1))
        steps.append({"fn": fm.group(1), "text": txt, "ms": ms})
    return steps


_UNESC = {"n": "\n", "r": "\r", "t": "\t", "b": "\x08", "a": "\x07", "f": "\x0c", "v": "\x0b",
          '"': '"', ";": ";", "`": "`"}


def read_string(s: str, q: int) -> tuple[str, int]:
    """The AHK string starting at s[q] == '"'. Returns (text, index after its closing quote)."""
    out = []
    i, n = q + 1, len(s)
    end = n
    while i < n:
        c = s[i]
        if c == "`":
            nxt = s[i + 1] if i + 1 < n else ""
            out.append(_UNESC.get(nxt, nxt))
            i += 2
            continue
        if c == '"':
            if i + 1 < n and s[i + 1] == '"':
                out.append('"')
                i += 2
                continue
            end = i + 1
            break
        out.append(c)
        i += 1
    return "".join(out), end


def match_brace(s: str) -> int:
    """1-based index of the brace closing the first one, or 0 (HSI_MatchBrace)."""
    depth, in_str, i, n = 0, False, 0, len(s)
    while i < n:
        c = s[i]
        if in_str:
            if c == "`":
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
        elif c == ";":
            while i < n and s[i] != "\n":
                i += 1
            continue
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Writers (HSI_DeleteBlock / HSI_ReplaceBlock / HSI_AppendBlock). One discipline:
#  back the file up (.bak), re-verify the line still holds the trigger the caller
#  thinks it does, write through a temp file so a failure leaves the old version.
#  Each returns {"ok": bool, "why": str, ...}.
# ═══════════════════════════════════════════════════════════════════════════════
import os as _os
import shutil as _shutil


def escape(text: str) -> str:
    t = text.replace("`", "``").replace('"', '`"')
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "`n").replace("\t", "`t")
    return t.replace(";", "`;")


def render_body(steps: list[dict]) -> str:
    out = ""
    for st in steps:
        fn = st.get("fn", "snd").lower()
        txt = '"' + escape(st.get("text", "")) + '"'
        if fn == "sendtext":
            out += f"    SendText({txt})\n"
        elif fn == "sendt":
            ms = _trim(st.get("ms") or "") or "500"
            out += f"    Sendt({txt}, {ms})\n"
        else:
            out += f"    snd({txt})\n"
    return out


def render_block(options: str, trigger: str, body: str, added: str = "") -> str:
    body = body.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n \t")
    out = f"; @added {_trim(added)}\n" if _trim(added) else ""
    out += f":{options}:{trigger}::{{\n"
    if body:
        out += body + "\n"
    return out + "}\n"


def find_trigger(trigger: str, except_file: str = "", except_line: int = 0):
    want = _trim(trigger).lower()
    for r in build():
        if r["trigger"].lower() == want and not (r["file"] == except_file and r["line"] == except_line):
            return r
    return None


def block_span(lines: list[str], trigger_line: int):
    if trigger_line < 1 or trigger_line > len(lines):
        return None
    m = _TRIGGER.match(lines[trigger_line - 1])
    if not m:
        return None
    if "{" in m.group(3):
        open_line = trigger_line
        stream = m.group(3)[m.group(3).index("{"):]
        j = trigger_line + 1
    else:
        j = trigger_line + 1
        while j <= len(lines) and "{" not in lines[j - 1]:
            j += 1
        if j > len(lines):
            return {"first": trigger_line, "last": trigger_line}
        open_line = j
        stream = lines[j - 1][lines[j - 1].index("{"):]
        j = open_line + 1
    while j <= len(lines):
        stream += "\n" + lines[j - 1]
        j += 1
    close = match_brace(stream)
    if close == 0:
        return {"first": trigger_line, "last": trigger_line}
    return {"first": trigger_line, "last": open_line + stream[:close].count("\n")}


def has_bom(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(3) == b"\xef\xbb\xbf"
    except OSError:
        return False


def _read(path: Path):
    try:
        raw = path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return None, False
    return [ln.strip("\r") for ln in raw.split("\n")], "\r\n" in raw


def _write(path: Path, lines: list[str], crlf: bool) -> dict:
    out = ("\r\n" if crlf else "\n").join(lines)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes((b"\xef\xbb\xbf" if has_bom(path) else b"") + out.encode("utf-8"))
        _os.replace(tmp, path)
    except OSError as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        return {"ok": False, "why": f"Could not write {path.name}:\n\n{e}\n\nThe file was not changed."
                                    " Is it open in an editor, or read-only?"}
    return {"ok": True}


def _backup(path: Path) -> dict:
    try:
        _shutil.copyfile(path, path.with_name(path.name + ".bak"))
    except OSError as e:
        return {"ok": False, "why": f"Could not write the backup {path.name}.bak:\n{e}\n\nNothing was changed."}
    return {"ok": True}


def _block_first_line(lines: list[str], span_first: int) -> int:
    j = span_first - 1
    while j >= 1 and _trim(lines[j - 1]) == "":
        j -= 1
    if j >= 1 and re.match(r"^;\s*@added\s", _trim(lines[j - 1])):
        return j
    return span_first


def _verify_span(lines, trigger_line, expect, rel):
    span = block_span(lines, trigger_line)
    if not span:
        return None, (f"Line {trigger_line} of {rel} is no longer a hotstring."
                      "\n\nThe file changed since the list was built — press Rescan.")
    m = _TRIGGER.match(lines[span["first"] - 1])
    if m.group(2) != expect:
        return None, (f"Line {trigger_line} of {rel} now holds {m.group(2)}, not {expect}."
                      "\n\nThe file changed since the list was built — press Rescan.")
    return span, ""


def delete_block(rel: str, trigger_line: int, expect: str) -> dict:
    path = HSI_DIR / rel
    if not path.exists():
        return {"ok": False, "why": f"File not found: {rel}"}
    lines, crlf = _read(path)
    if lines is None:
        return {"ok": False, "why": f"Could not read {rel}. Nothing was deleted."}
    span, why = _verify_span(lines, trigger_line, expect, rel)
    if not span:
        return {"ok": False, "why": why}
    bk = _backup(path)
    if not bk["ok"]:
        return bk
    first = _block_first_line(lines, span["first"])
    kept = [ln for i, ln in enumerate(lines, 1) if i < first or i > span["last"]]
    if 1 < first <= len(kept) and _trim(kept[first - 2]) == "" and _trim(kept[first - 1]) == "":
        del kept[first - 1]
    res = _write(path, kept, crlf)
    if not res["ok"]:
        return res
    return {"ok": True, "removed": span["last"] - first + 1}


def replace_block(rel, trigger_line, expect, options, trigger, body, added="") -> dict:
    path = HSI_DIR / rel
    if not path.exists():
        return {"ok": False, "why": f"File not found: {rel}"}
    if _trim(trigger) == "":
        return {"ok": False, "why": "A hotstring needs a trigger."}
    lines, crlf = _read(path)
    if lines is None:
        return {"ok": False, "why": f"Could not read {rel}. Nothing was changed."}
    span, why = _verify_span(lines, trigger_line, expect, rel)
    if not span:
        return {"ok": False, "why": why}
    bk = _backup(path)
    if not bk["ok"]:
        return bk
    first = _block_first_line(lines, span["first"])
    block = [ln.strip("\r") for ln in render_block(options, trigger, body, added).rstrip("\n").split("\n")]
    kept = []
    for i, ln in enumerate(lines, 1):
        if i == first:
            kept.extend(block)
            continue
        if first < i <= span["last"]:
            continue
        kept.append(ln)
    res = _write(path, kept, crlf)
    if not res["ok"]:
        return res
    return {"ok": True, "lines": len(block)}


def append_block(rel, options, trigger, body, added="") -> dict:
    path = HSI_DIR / rel
    if not path.exists():
        return {"ok": False, "why": f"File not found: {rel}"}
    bk = _backup(path)
    if not bk["ok"]:
        return bk
    lines, crlf = _read(path)
    if lines is None:
        return {"ok": False, "why": f"Could not read {rel}. Nothing was changed."}
    while lines and _trim(lines[-1]) == "":
        lines.pop()
    lines.append("")
    lines.extend(ln.strip("\r") for ln in render_block(options, trigger, body, added).rstrip("\n").split("\n"))
    return _write(path, lines, crlf)
