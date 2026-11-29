"""
hub/hsindex.py — your message library, read out of the .ahk message scripts.

Ported 2026-11-29 from src/hotstrings/index.ahk (HSI_*), step for step, for the
Python Hotstrings manager. tools/test/hsindex_test.py runs the AHK index over the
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

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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
