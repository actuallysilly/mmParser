"""Shared loading for the corpus analysis passes. Data lives in userdata\\data\\ai\\corpus\\."""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[5] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import re
from dataclasses import dataclass
from pathlib import Path
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[5] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

MMA_ROOT = Path(__file__).resolve().parents[5]
CORPUS = UD.CORPUS
MERGED = CORPUS / "merged"
OUT = CORPUS / "analysis"
OUT.mkdir(parents=True, exist_ok=True)

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")
TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*|\d+(?:[.,]\d+)*|[<>;:=xX][3DPpO()\[\]/\\|*]+|[^\sA-Za-z\d]+")


@dataclass
class Line:
    day: str
    idx: int
    source: str
    text: str


def unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), text)


def load(folder: Path = MERGED) -> list[Line]:
    out = []
    for p in sorted(folder.glob("*.log")):
        for i, raw in enumerate(p.read_text(encoding="utf-8").splitlines()):
            src, _, text = raw.partition("\t")
            out.append(Line(p.stem, i, src, unescape(text)))
    return out


def words(text: str) -> list[str]:
    return WORD_RE.findall(text)


# THE SCRUB. The keystroke logs caught whatever was typed while Infloww was in
# front, which included a password and an email address. Every builder that
# writes a training file drops any row containing an email address or a string
# from the private blocklist (userdata/data/ai/corpus/scrub.txt, one per line, never
# committed).
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SCRUB_FILE = CORPUS / "scrub.txt"


def scrub_patterns() -> list[str]:
    if not SCRUB_FILE.exists():
        return []
    return [l.strip().lower() for l in SCRUB_FILE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]


def sensitive(text: str, patterns: list[str]) -> bool:
    low = text.lower()
    return bool(EMAIL.search(text)) or any(p in low for p in patterns)
