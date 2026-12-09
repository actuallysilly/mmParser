"""
mmaini.py — read and write MMA's ini files exactly the way AHK does.

Two kinds, as in AHK:

    settings.cfg (UTF-16)    the Windows profile API, the same calls AHK's IniRead
                             and IniWrite make, so section/key case, quotes and
                             spacing behave identically.
    autoword.ini, llm.ini    UTF-8 the way src/core/hotkeys_and_sending/shared/ini_utf8.ahk reads and writes
    (UTF-8)                  them: the profile API would read them as ANSI.

    read(path, section, key, default)   -> str
    write(path, section, key, value)
"""
from __future__ import annotations

import ctypes
import re
from pathlib import Path

_k32 = ctypes.windll.kernel32


def _is_utf16(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(2) in (b"\xff\xfe", b"\xfe\xff")
    except OSError:
        return False


def _api_path(path: Path) -> bool:
    """settings.cfg and any other UTF-16 ini go through the profile API."""
    return _is_utf16(path) or Path(path).suffix.lower() == ".cfg"


# ── the profile API (AHK IniRead / IniWrite) ─────────────────────────────────
def _api_read(path: Path, section: str, key: str, default: str) -> str:
    size = 4096
    while True:
        buf = ctypes.create_unicode_buffer(size)
        n = _k32.GetPrivateProfileStringW(section, key, default, buf, size, str(path))
        if n < size - 2:
            return buf.value
        size *= 4


def _api_write(path: Path, section: str, key: str, value: str) -> None:
    if not _k32.WritePrivateProfileStringW(section, key, str(value), str(path)):
        raise OSError(f"could not write [{section}] {key} to {path}")


# ── UTF-8 (src/core/hotkeys_and_sending/shared/ini_utf8.ahk) ────────────────────────────────────────────
_HDR = re.compile(r"^\[(.*)\]$")


def _u8_read(path: Path, section: str, key: str, default: str) -> str:
    if not Path(path).exists():
        return default
    in_sect = False
    kre = re.compile(r"^" + re.escape(key) + r"\s*=\s*(.*)$", re.I)
    for line in Path(path).read_text(encoding="utf-8-sig", errors="replace").replace("\r", "").split("\n"):
        t = line.strip()
        m = _HDR.match(t)
        if m:
            in_sect = m.group(1).lower() == section.lower()
            continue
        if in_sect:
            m = kre.match(t)
            if m:
                return m.group(1).strip()
    return default


def _u8_write(path: Path, section: str, key: str, value: str) -> None:
    path = Path(path)
    if not path.exists():
        path.write_bytes(f"[{section}]\n{key} = {value}\n".encode("utf-8"))
        return
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig", errors="replace")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kre = re.compile(r"^" + re.escape(key) + r"\s*=", re.I)
    in_sect, sect_end, done = False, 0, False
    for i, line in enumerate(lines):
        t = line.strip()
        m = _HDR.match(t)
        if m:
            if in_sect and not sect_end:
                sect_end = i
            in_sect = m.group(1).lower() == section.lower()
            continue
        if in_sect and kre.match(t):
            lines[i] = f"{key} = {value}"
            done = True
            break
    if not done:
        if in_sect and not sect_end:
            lines.append(f"{key} = {value}")
        elif sect_end:
            lines.insert(sect_end, f"{key} = {value}")
        else:
            lines += [f"[{section}]", f"{key} = {value}"]
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + nl.join(lines).encode("utf-8"))


def read(path, section: str, key: str, default: str = "") -> str:
    path = Path(path)
    if _api_path(path):
        return _api_read(path, section, key, default)
    return _u8_read(path, section, key, default)


def write(path, section: str, key: str, value) -> None:
    path = Path(path)
    if _api_path(path):
        _api_write(path, section, key, str(value))
    else:
        _u8_write(path, section, key, str(value))


# ── the profile API directly, for files AHK only ever touches with IniRead /
#    IniWrite / IniDelete (plain ANSI inis: hotstring_overloads.ini,
#    hotstring_usage.ini, hotstring_key_expiry.ini, hotkeys.ini's [hotstring]).
def api_read(path, section: str, key: str, default: str = "") -> str:
    return _api_read(Path(path), section, key, default)


def api_write(path, section: str, key: str, value) -> None:
    _api_write(Path(path), section, key, str(value))


def api_delete_key(path, section: str, key: str) -> None:
    _k32.WritePrivateProfileStringW(section, key, None, str(path))


def api_delete_section(path, section: str) -> None:
    _k32.WritePrivateProfileStringW(section, None, None, str(path))


def api_sections(path) -> list[str]:
    """IniRead(path): every section name, in file order."""
    size = 32768
    while True:
        buf = ctypes.create_unicode_buffer(size)
        n = _k32.GetPrivateProfileSectionNamesW(buf, size, str(path))
        if n < size - 2:
            return [s for s in buf[:n].split("\x00") if s]
        size *= 4


def api_section_lines(path, section: str) -> list[str]:
    """IniRead(path, section): its key=value lines, in file order."""
    size = 32768
    while True:
        buf = ctypes.create_unicode_buffer(size)
        n = _k32.GetPrivateProfileSectionW(section, buf, size, str(path))
        if n < size - 2:
            return [s for s in buf[:n].split("\x00") if s]
        size *= 4
