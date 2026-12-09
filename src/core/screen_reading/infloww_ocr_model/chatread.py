"""
ocr/chatread.py — the visible chat, read with the Infloww reader.

Bubbles are found from pixels (llm/transcript.py's finders) inside Screen Map's
measured "messages" pane; each bubble is read line by line with ocr/reader.py.
Shared by Ghost OCR and by Screen Map's "read the chat now" request (which the
next-follow-up key uses).

    read_bubble(rgb, box, who, scale)   -> (text, confidence)
    read_pane(rgb, measured)            -> [{"who", "text", "conf", "box", "partial"}]
    read_window(hwnd)                   -> (turns, reason)   reason "" when read
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/screen_reading/screen_map", "src/data_harvesting/chat_reader",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[4] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import hashlib
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent / "screen_map", HERE.parents[3] / "src" / "ai" / "engine"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import reader as RD                                 # noqa: E402
import screenmap as SM                              # noqa: E402
import transcript as T                              # noqa: E402

_line_cache: dict = {}


def read_bubble(rgb: np.ndarray, box, who: str, scale: float) -> tuple[str, float]:
    """The Infloww reader on one bubble, line by line. Each line is cut at full
    height (RD._band) and the neighbouring lines are painted over with the bubble
    colour, so the reader sees exactly one line. Lines are cached by their pixels."""
    x0, y0, x1, y1 = box
    sub = rgb[y0:y1 + 1, x0:x1 + 1]
    bg = np.array(T.FAN_BG if who == "fan" else T.MODEL_BG, np.uint8)
    out, confs = [], []
    for by0, by1 in T.text_bands(sub):
        ix0, ix1 = T.ink_extent(sub[by0:by1])
        mid = y0 + (by0 + by1) / 2
        b0, b1 = RD._band(rgb, mid, scale)
        line = rgb[b0:b1, max(0, x0 + ix0 - round(6 * scale)):x0 + ix1 + round(8 * scale)].copy()
        t0, t1 = (y0 + by0 - round(2 * scale)) - b0, (y0 + by1 + round(2 * scale)) - b0
        if t0 > 0:
            line[:t0] = bg
        if 0 < t1 < line.shape[0]:
            line[t1:] = bg
        k = hashlib.md5(line.tobytes() + str(line.shape).encode()).digest()
        if k not in _line_cache:
            if len(_line_cache) > 5000:
                _line_cache.clear()
            _line_cache[k] = RD.read_line(line)
        r = _line_cache[k]
        out.append(r.text)
        confs.append(r.conf)
    return " ".join(o for o in out if o), (min(confs) if confs else 0.0)


def read_pane(rgb: np.ndarray, m) -> list[dict]:
    """Every bubble in the messages pane, top to bottom. `partial` = cut by the
    pane's top or bottom edge (its visible lines are still read)."""
    lay = SM.transcript_layout(m) if m.status == "ok" else None
    if lay is None:
        return []
    region, k = lay.region, lay.scale
    rx, ry, rw, rh = region
    found = ([(b, "fan") for b in T.A.find_fan_bubbles(rgb, region, lay.fan_xmin, lay.fan_x0max)]
             + [(b, "model") for b in T.A.find_model_bubbles(rgb, region, lay.model_xmax)])
    found.sort(key=lambda p: p[0][1])
    out = []
    for box, who in found:
        x0, y0, x1, y1 = box
        partial = (y0 - ry) <= T.CLIP_TOL * k or (ry + rh - 1 - y1) <= T.CLIP_TOL * k
        text, conf = read_bubble(rgb, box, who, k)
        out.append({"who": who, "text": text, "conf": conf, "box": list(box), "partial": partial})
    return out


def read_window(hwnd: int, title: str = "Infloww Messages") -> tuple[list[dict], str]:
    """Capture one Infloww window (PrintWindow: no focus, no clicks) and read its
    chat. Returns (turns, "") or ([], the plain reason it could not)."""
    rgb = T.WC.print_window(hwnd)
    if rgb is None:
        return [], "that Infloww window gave a blank picture"
    m = SM.measure(rgb, title)
    if m.status != "ok":
        return [], m.reason or "Infloww's layout isn't readable right now"
    if not m.chat_open:
        return [], "no chat is open in that window"
    return read_pane(rgb, m), ""


def selftest() -> int:
    """Saved captures in src/tools/ui-research: bubbles found, sides right, text read."""
    from PIL import Image
    ref = SM.MMA_ROOT / "src" / "tools" / "ui-research"
    fails = 0

    def check(label, ok, got=""):
        nonlocal fails
        fails += not ok
        print(("ok   " if ok else "FAIL ") + label + (f": {got}" if got else ""))

    rgb = np.asarray(Image.open(ref / "work_window_list.png").convert("RGB"))
    turns = read_pane(rgb, SM.measure(rgb))
    mine = [t["text"] for t in turns if t["who"] == "model"]
    check("bubbles found", len(turns) >= 8, len(turns))
    check("his side found", any(t["who"] == "fan" and "Goodnight" in t["text"] for t in turns))
    check("last of mine read", bool(mine) and mine[-1].strip() == "wya", mine[-1:] )
    check("emoji read by name", any("🥺" in t for t in mine))
    check("a no-chat page says why", read_pane(rgb, SM.Measured("other", "unsure", "x")) == [])
    print("ALL OK" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(selftest())
