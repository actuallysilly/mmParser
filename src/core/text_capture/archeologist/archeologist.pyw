"""
archeologist.pyw — MM Archeologist: dig every old mass out of Discord's search.

Silly, 2026-12-04: "MM archeologist, easy to build, priority task. Should work in
one prompt." It replaces the MM Gatherer's channel scroll ("flat out didn't work")
with what she pointed at on 2026-11-20 (docs/img/mm_gatherer_1.png): Discord's
SEARCH. Type  !mm  in Discord's search box, then type  __dig  anywhere. It reads
every result card, page after page (Next), until the last page, and saves each
mass once. Type __dig again to stop early.

    one card = one message. A card is read only when BOTH its rounded bottom
    corners are on screen (a card cut off by the scroll has square corners), so
    nothing is saved half-read. The rest arrives whole after the next scroll.

Saved to userdata/data/gathered/:
    archeologist.jsonl   one line per mass: author, when, channel, body, first seen
    archeologist.txt     the same masses as one paste for MMA's parser (blocks
                         separated by ---), newest dig appended

Discord is not Infloww: reading it with PrintWindow is fine, and it never needs
focus. Scrolling and Next are messages posted to Discord's render widget, so the
results pane must be VISIBLE on screen (covered = it can't scroll: see memory
lore-pixel-capture), but you can keep typing elsewhere.

    pythonw archeologist.pyw                 run (or stop a running one)
    python  archeologist.pyw --probe         one frame, report what it sees, no input
    python  archeologist.pyw --image PNG     offline: read one screenshot
    python  archeologist.pyw --test          offline checks on docs/img/mm_gatherer_1.png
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

import argparse
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402

OUT_DIR = UD.DATA / "gathered"
OUT_JSONL = OUT_DIR / "archeologist.jsonl"
OUT_TXT = OUT_DIR / "archeologist.txt"
LOG = ROOT / "userdata" / "debuglogs" / "archeologist.log"
STOP_EVENT = "Global\\MMA.archeologist.stop"
MUTEX = "Global\\MMA.archeologist"

CARD_TOL = 8                 # card fill vs its sampled colour
MIN_CARD_H = 40              # a card is taller than this (scale 1: ~100)
GAP_PARA = 1.55              # a line gap this many line-pitches = a blank line
WRAP_SLACK = 0.16            # a row ending this close to the right edge was wrapped
WHEEL_NOTCHES = 3            # the first scroll; after that it is measured
SETTLE_S = 0.45
OCR_WORKERS = 3              # cards are read in the background while it scrolls on
MAX_PAGES = 400

# "!mm" as OCR reads it: the search highlight sits on "mm", so the "!" comes back
# as ! | l I 1 or nothing at all.
MASS_RE = re.compile(r"^\s*[!|lI1]?\s*mm\s*[:;.]?\s*", re.I)
TIME_RE = re.compile(r"(\d{1,2}/\d{1,2}/\d{2,4},?\s*)?\d{1,2}[:.]\d{2}\s*[AP]M", re.I)


# ─── reading one frame (pure: --test runs it on a screenshot) ─────────────────
def _colours(rgb):
    """(background, card fill) of a results pane: the two commonest colours,
    the card being the brighter. Sampled per frame, so any Discord theme works."""
    q = (rgb[::3, ::3] // 4).reshape(-1, 3)
    vals, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)
    top = [vals[i] * 4 + 2 for i in order[:6]]
    # The two commonest DISTINCT colours; which one wins the count depends on how
    # full the pane is (cards outnumber background on a busy page), so pick by
    # brightness, not by rank.
    a = top[0]
    for b in top[1:]:
        if np.abs(b - a).max() > 12:
            return (a, b) if a.sum() < b.sum() else (b, a)
    return a, None


def find_cards(rgb):
    """Whole result cards in a capture: [(x0, y0, x1, y1)], top to bottom."""
    a = rgb.astype(int)
    bg, fill = _colours(a)
    if fill is None:
        return []
    m = np.abs(a - fill).max(2) <= CARD_TOL
    frac = m.mean(0)
    cols = np.where(frac > 0.25)[0]
    if len(cols) < 100:
        return []
    # the widest contiguous run of card columns = the pane
    runs, s = [], cols[0]
    for i in range(1, len(cols)):
        if cols[i] != cols[i - 1] + 1:
            runs.append((s, cols[i - 1]))
            s = cols[i]
    runs.append((s, cols[-1]))
    x0, x1 = max(runs, key=lambda r: r[1] - r[0])
    pad = max(4, (x1 - x0) // 80)                     # inside the corner radius
    strip = m[:, x0 + pad:x0 + pad + 5].all(1)
    out, s = [], None
    for y, v in enumerate(list(strip) + [False]):
        if v and s is None:
            s = y
        elif not v and s is not None:
            y0, y1 = s - pad, y - 1 + pad               # the strip starts below the curve
            y0, y1 = max(0, y0), min(len(strip) - 1, y1)
            while y0 < s and not m[y0, x0 + pad + 2]:
                y0 += 1
            while y1 > y - 1 and not m[y1, x0 + pad + 2]:
                y1 -= 1
            if y1 - y0 >= MIN_CARD_H and _rounded(m, x0, x1, y0, y1):
                out.append((int(x0), int(y0), int(x1), int(y1)))
            s = None
    return out


def _rounded(m, x0, x1, y0, y1) -> bool:
    """Both corners at the top AND bottom are curves: the card is not clipped by
    the scroll. A clipped card is square where the viewport cuts it."""
    return not (m[y0, x0] or m[y1, x0] or m[y0, x1] or m[y1, x1])


_OCR = threading.local()          # one engine per worker thread


def _ocr():
    if not hasattr(_OCR, "e"):
        from rapidocr_onnxruntime import RapidOCR
        _OCR.e = RapidOCR()
    return _OCR.e


def ocr_lines(crop):
    """[(x0, y0, x1, y1, text)] in crop pixels, top to bottom."""
    from PIL import Image
    up = 2 if crop.shape[0] < 700 else 1
    big = np.asarray(Image.fromarray(crop.astype(np.uint8)).resize(
        (crop.shape[1] * up, crop.shape[0] * up), Image.LANCZOS))
    # No angle classifier: Discord text is never upside down, and it was a third
    # of the time per card. The 12 checks pass the same with it off.
    res, _ = _ocr()(big, use_cls=False)
    out = []
    for pts, txt, _s in res or []:
        xs = [p[0] / up for p in pts]
        ys = [p[1] / up for p in pts]
        out.append((min(xs), min(ys), max(xs), max(ys), txt.strip()))
    out.sort(key=lambda b: (round(b[1] / 8), b[0]))
    return out


def _join_row(boxes) -> str:
    """One text row from its boxes. RapidOCR splits a long line into OVERLAPPING
    boxes and both read the seam: "are you an" + "n itty bitty (" + "(big titty)"
    came back as "an n itty", "( (big". When a box starts inside the previous one,
    the repeated characters are dropped."""
    text, prev_x1 = "", None
    for x0, _y0, x1, _y1, t in boxes:
        glued = False
        if prev_x1 is not None and x0 < prev_x1 - 2:
            tail = text.rstrip()
            for k in range(min(len(tail), len(t), 6), 0, -1):
                if tail.endswith(t[:k]):
                    # the rest continues exactly where the seam was, its own
                    # leading space (or none: "(" + "big") included
                    text, glued = tail + t[k:], True
                    break
        if not glued:
            text = (text + " " + t.strip()) if text else t.strip()
        prev_x1 = x1
    return re.sub(r"\s+", " ", text).strip()


def read_card(rgb, box) -> dict:
    """One card -> {author, when, body}. The header is the first text row; the body
    is the rest, with a blank line wherever the gap says there was one."""
    x0, y0, x1, y1 = box
    lines = ocr_lines(rgb[y0:y1 + 1, x0:x1 + 1])
    if not lines:
        return {"author": "", "when": "", "body": ""}
    # rows: boxes whose vertical centres agree
    rows = []
    for b in lines:
        cy = (b[1] + b[3]) / 2
        if rows and abs(rows[-1]["cy"] - cy) < 0.5 * (b[3] - b[1]):
            rows[-1]["boxes"].append(b)
        else:
            rows.append({"cy": cy, "boxes": [b]})
    for r in rows:
        r["boxes"].sort(key=lambda b: b[0])
        r["text"] = _join_row(r["boxes"])
        r["x0"] = r["boxes"][0][0]
        r["x1"] = r["boxes"][-1][2]
    head = rows[0]
    when = TIME_RE.search(head["text"])
    author = head["boxes"][0][4]
    body_rows = [r for r in rows[1:] if r["text"].lower() not in ("(edited)", "edited")]
    body = []
    if body_rows:
        pitches = [b["cy"] - a["cy"] for a, b in zip(body_rows, body_rows[1:])]
        pitch = float(np.min(pitches)) if pitches else 0
        left = min(r["x0"] for r in body_rows)
        right = max(r["x1"] for r in body_rows)
        for i, r in enumerate(body_rows):
            if i and pitch and (r["cy"] - body_rows[i - 1]["cy"]) > GAP_PARA * pitch:
                body += ["", r["text"]]
            elif i and body_rows[i - 1]["x1"] >= right - WRAP_SLACK * (right - left):
                # Discord WRAPPED the line above (it reaches the right edge): one
                # line, not two. Otherwise "F1 ... you" / "know?" would split a
                # follow-up in two for the parser.
                body[-1] += " " + r["text"]
            else:
                body.append(r["text"])
    return {"author": author, "when": when.group(0) if when else "",
            "body": "\n".join(body).strip()}


def mass_body(body: str) -> str:
    """The mass with its prefix made clean ("!mm: ..."), or "" if it isn't one."""
    if not MASS_RE.match(body or ""):
        return ""
    return "!mm " + MASS_RE.sub("", body, count=1).strip()


def key(body: str) -> str:
    return re.sub(r"[^a-z0-9]", "", body.lower())[:400]


def read_frame(rgb) -> list[dict]:
    out = []
    for box in find_cards(rgb):
        c = read_card(rgb, box)
        c["mass"] = mass_body(c["body"])
        c["box"] = box
        out.append(c)
    return out


# ─── the archive ──────────────────────────────────────────────────────────────
class Archive:
    def __init__(self, jsonl=OUT_JSONL, txt=OUT_TXT):
        self.jsonl, self.txt = Path(jsonl), Path(txt)
        self.keys = set()
        if self.jsonl.exists():
            for line in self.jsonl.read_text(encoding="utf-8").splitlines():
                try:
                    self.keys.add(json.loads(line)["key"])
                except (ValueError, KeyError):
                    pass

    def add(self, card: dict, channel: str = "") -> bool:
        if not card.get("mass"):
            return False
        k = key(card["mass"])
        if len(k) < 12 or k in self.keys:
            return False
        self.keys.add(k)
        rec = {"key": k, "author": card["author"], "when": card["when"], "channel": channel,
               "body": card["mass"], "seen": dt.datetime.now().isoformat(timespec="seconds")}
        self.jsonl.parent.mkdir(parents=True, exist_ok=True)
        with self.jsonl.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with self.txt.open("a", encoding="utf-8") as f:
            f.write(card["mass"] + "\n---\n\n")
        return True


# ─── Discord, live ────────────────────────────────────────────────────────────
u32 = ctypes.windll.user32
gdi = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32
for fn in ("OpenEventW", "CreateEventW", "CreateMutexW"):
    getattr(k32, fn).restype = ctypes.c_void_p
u32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    try:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if sys.stdout:
        print(line)


def discord_window():
    """The visible top-level Discord window, or None."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        if not u32.IsWindowVisible(h) or u32.IsIconic(h):
            return True
        n = u32.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(h, buf, n + 1)
        if buf.value.endswith("Discord"):
            found.append(h)
        return True

    u32.EnumWindows(cb, 0)
    return found[0] if found else None


def render_widget(hwnd):
    """Chromium's Chrome_RenderWidgetHostHWND child: posted input goes there."""
    return u32.FindWindowExW(hwnd, None, "Chrome_RenderWidgetHostHWND", None) or hwnd


def capture(hwnd):
    """PrintWindow (PW_RENDERFULLCONTENT): the window as it is, focus untouched."""
    r = wt.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = u32.GetWindowDC(hwnd)
    mdc = gdi.CreateCompatibleDC(hdc)
    bmp = gdi.CreateCompatibleBitmap(hdc, w, h)
    gdi.SelectObject(mdc, bmp)
    u32.PrintWindow(hwnd, mdc, 2)

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                    ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("a", ctypes.c_uint32), ("b", ctypes.c_int32), ("c", ctypes.c_int32),
                    ("d", ctypes.c_uint32), ("e", ctypes.c_uint32)]
    bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi.DeleteObject(bmp)
    gdi.DeleteDC(mdc)
    u32.ReleaseDC(hwnd, hdc)
    a = np.frombuffer(buf, np.uint8).reshape(h, w, 4)
    return a[:, :, 2::-1].copy(), (r.left, r.top)


def _lparam(x, y):
    return (int(y) & 0xFFFF) << 16 | (int(x) & 0xFFFF)


def wheel(hwnd, origin, x, y, notches=-WHEEL_NOTCHES):
    """Scroll at window point (x, y). WM_MOUSEWHEEL takes SCREEN coordinates."""
    rw = render_widget(hwnd)
    sx, sy = origin[0] + x, origin[1] + y
    u32.PostMessageW(rw, 0x020A, (notches * 120 & 0xFFFF) << 16, _lparam(sx, sy))


def click(hwnd, x, y):
    """Click at window point (x, y), posted: no cursor move, no focus change."""
    rw = render_widget(hwnd)
    pt = wt.POINT(0, 0)
    u32.ClientToScreen(rw, ctypes.byref(pt))
    r = wt.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = r.left + x - pt.x, r.top + y - pt.y
    u32.PostMessageW(rw, 0x0200, 0, _lparam(cx, cy))
    u32.PostMessageW(rw, 0x0201, 1, _lparam(cx, cy))
    time.sleep(0.05)
    u32.PostMessageW(rw, 0x0202, 0, _lparam(cx, cy))


def find_next(rgb, cards_x, dump=False):
    """The "Next" button under the results, as a window point, or None.

    Found by its word anywhere in the bottom third under the pane. The first
    live run (2026-12-04) said "no Next button" on page 1 of many: the old rule
    wanted a box reading exactly "Next", and OCR often glues the pager into one
    box ("274 Next >"). Now the word's position inside the box is used. On a miss
    the band is saved to debuglogs with what OCR read, so the next miss explains
    itself."""
    x0, x1 = cards_x
    h = rgb.shape[0]
    top = int(h * 0.66)
    pad = (x1 - x0) // 10
    bx = max(0, x0 - pad)
    band = rgb[top:, bx:x1 + pad + 1]
    lines = ocr_lines(band)
    for b0, b1, b2, b3, txt in lines:
        m = re.search(r"next", txt, re.I)
        if m:
            frac = (m.start() + 2) / max(1, len(txt))         # the middle of the word
            return int(bx + b0 + (b2 - b0) * frac), int(top + (b1 + b3) / 2)
    if dump:
        try:
            from PIL import Image
            out = ROOT / "userdata" / "debuglogs" / "archeologist_no_next.png"
            Image.fromarray(band.astype(np.uint8)).save(out)
            log(f"no Next in the pager band; OCR read {[l[4] for l in lines]!r} (saved {out.name})")
        except Exception as e:
            log(f"(could not save the pager band: {e})")
    return None


def card_hash(rgb, box) -> str:
    """Same card, same pixels, wherever the scroll put it: read it once."""
    x0, y0, x1, y1 = box
    return hashlib.md5(np.ascontiguousarray(rgb[y0:y1 + 1:2, x0:x1 + 1:2]).tobytes()).hexdigest()


def _read_crop(crop) -> dict:
    """read_card on a copied crop: safe to run on a worker thread."""
    c = read_card(crop, (0, 0, crop.shape[1] - 1, crop.shape[0] - 1))
    c["mass"] = mass_body(c["body"])
    return c


def stop_requested(evt) -> bool:
    return k32.WaitForSingleObject(ctypes.c_void_p(evt), 0) == 0


def dig(max_pages=MAX_PAGES, probe=False) -> int:
    hwnd = discord_window()
    if not hwnd:
        log("Discord is not open (or is minimised): nothing to dig")
        return 1
    rgb, origin = capture(hwnd)
    cards = find_cards(rgb)
    if not cards:
        log("no search result cards on screen. Type !mm in Discord's search first.")
        return 1
    if probe:
        for c in read_frame(rgb):
            log(f"card {c['box']}  {c['author']!r} {c['when']!r}  mass={bool(c['mass'])}  "
                f"{c['body'][:70]!r}")
        log(f"next button at {find_next(rgb, (cards[0][0], cards[0][2]))}")
        return 0

    evt = k32.CreateEventW(None, True, False, STOP_EVENT)
    arc = Archive()
    stats = {"new": 0, "read": 0}
    page = 1
    seen: set[str] = set()                  # card pixels already sent to OCR
    pending = []
    pool = ThreadPoolExecutor(OCR_WORKERS)
    px_per_notch = None
    t0 = time.time()

    def collect(wait=False):
        for f in [f for f in pending if wait or f.done()]:
            pending.remove(f)
            try:
                c = f.result()
            except Exception as e:
                log(f"a card could not be read: {e}")
                continue
            if c["mass"]:
                stats["read"] += 1
                stats["new"] += arc.add(c)

    log(f"digging: {len(arc.keys)} masses already saved")
    while page <= max_pages and not stop_requested(evt):
        same = 0
        while not stop_requested(evt):
            rgb, origin = capture(hwnd)
            cards = find_cards(rgb)
            where = {}
            for box in cards:
                h = card_hash(rgb, box)
                where[h] = box[1]
                if h not in seen:
                    seen.add(h)
                    x0, y0, x1, y1 = box
                    pending.append(pool.submit(_read_crop, rgb[y0:y1 + 1, x0:x1 + 1].copy()))
            collect()
            if not cards:
                break
            x0, x1 = cards[0][0], cards[0][2]
            # Scroll so the last whole card goes to the top: everything below it,
            # cut off now, comes into view whole. Notches are measured from the
            # last scroll (a card seen in both frames says how far it moved).
            want = max(40, cards[-1][3] - cards[0][1] - 20)
            notches = WHEEL_NOTCHES if not px_per_notch else max(1, int(want / px_per_notch))
            before = rgb[:, x0:x1 + 1]
            wheel(hwnd, origin, (x0 + x1) // 2, (cards[0][1] + cards[-1][3]) // 2, -notches)
            time.sleep(SETTLE_S)
            after, _ = capture(hwnd)
            if np.abs(after[:, x0:x1 + 1].astype(int) - before).max(2).sum() < 50:
                same += 1
                if same >= 2:
                    break                                  # bottom of this page
                continue
            same = 0
            for box in find_cards(after):
                h = card_hash(after, box)
                if h in where and where[h] > box[1]:
                    px_per_notch = (where[h] - box[1]) / notches
                    break
        if stop_requested(evt):
            break
        rgb, _ = capture(hwnd)
        cards = find_cards(rgb) or cards
        nxt = find_next(rgb, (cards[0][0], cards[0][2]), dump=True) if cards else None
        collect()
        log(f"page {page} done in {time.time() - t0:.0f}s: {stats['new']} new so far "
            f"({stats['read']} read, {len(pending)} still being read)")
        if not nxt:
            log("no Next button: stopping here (last page, or see archeologist_no_next.png)")
            break
        click(hwnd, *nxt)
        time.sleep(2.0)                                   # Discord fetches the page
        page += 1
    collect(wait=True)
    pool.shutdown()
    log(f"finished in {time.time() - t0:.0f}s: {stats['new']} new masses saved to "
        f"{OUT_JSONL.name} / {OUT_TXT.name} ({stats['read']} read, page {page})")
    k32.CloseHandle(ctypes.c_void_p(evt))
    return 0


def signal_stop() -> bool:
    h = k32.OpenEventW(0x0002, False, STOP_EVENT)
    if not h:
        return False
    k32.SetEvent(ctypes.c_void_p(h))
    k32.CloseHandle(ctypes.c_void_p(h))
    return True


# ─── checks ───────────────────────────────────────────────────────────────────
def self_test() -> int:
    from PIL import Image
    import tempfile
    img = ROOT / "docs" / "img" / "mm_gatherer_1.png"
    if not img.exists():
        img = Path(r"D:\Software\Dev\Chatting\MMA\docs\img\mm_gatherer_1.png")
    rgb = np.asarray(Image.open(img).convert("RGB"))
    ok = fail = 0

    def ck(name, got, want):
        nonlocal ok, fail
        if got == want:
            ok += 1
        else:
            fail += 1
            print(f"FAIL {name}: got {got!r} want {want!r}")

    cards = find_cards(rgb)
    nx = find_next(rgb, (cards[0][0], cards[0][2])) if cards else None
    ck("Next button found on the pager", bool(nx) and 600 <= nx[0] <= 660 and 1260 <= nx[1] <= 1295, True)
    ck("same card, same hash", card_hash(rgb, cards[0]) == card_hash(rgb.copy(), cards[0]), True)
    # 3 BeLubi cards and the bot's; Silly's card is cut by the bottom: not yet.
    ck("whole cards only", len(cards), 4)
    frame = read_frame(rgb)
    ck("authors", [c["author"] for c in frame][:3], ["BeLubi"] * 3)
    ck("bot card is not a mass", frame[3]["mass"], "")
    ck("mass prefix cleaned", frame[0]["mass"], "!mm are u a gamer?")
    ck("(edited) dropped", frame[1]["mass"], "!mm are you an itty bitty (big titty) enjoyer?")
    ck("time read", frame[2]["when"].replace(" ", "").upper(), "9:59AM")
    ck("prefix variants", [bool(mass_body(s)) for s in
                           ("!mm: hi", "Imm: hi", "mm hi", "lmm: x", "hello mm")],
       [True, True, True, True, False])
    with tempfile.TemporaryDirectory() as d:
        arc = Archive(Path(d) / "a.jsonl", Path(d) / "a.txt")
        ck("saved once", [arc.add(c) for c in frame], [True, True, True, False])
        ck("dedupe across runs", Archive(Path(d) / "a.jsonl", Path(d) / "a.txt").add(frame[0]), False)
        ck("paste file has --- blocks", (Path(d) / "a.txt").read_text(encoding="utf-8").count("---"), 3)
    # Silly's card is clipped at the bottom of the screenshot. Close it off (round
    # its corners, add background under it) to check wrap + blank-line handling.
    a = rgb[780:1227].copy()                              # through the last card row
    bgc = rgb[360, 30]
    a = np.concatenate([a, np.tile(bgc, (12, a.shape[1], 1))]).astype(np.uint8)
    yb = 1226 - 780
    for dy in range(5):                                   # a 5px curve at both corners
        for dx in range(5 - dy):
            a[yb - dy, 44 + dx] = a[yb - dy, 44 + 4 + dx] = bgc
            a[yb - dy, 700 - dx] = a[yb - dy, 700 - 4 - dx] = bgc
    sil = read_frame(a)
    ck("long card read whole", len(sil), 1)
    if sil:
        ck("wrapped lines joined, blank lines kept", sil[0]["mass"].split(chr(10)),
           ["!mm would you place ur bed next to mine in minecraft?", "",
            "F1 hehe but you know it's a risky move, you know?",
            "F1.5 bc once you come close to me like that, i wouldn't let you go", "",
            "F2 and what would you do once we are cuddled up together like that?"])
    print(f"{ok} passed, {fail} failed")
    return 1 if fail else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--image")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--pages", type=int, default=MAX_PAGES)
    a = ap.parse_args(argv)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    if a.test:
        return self_test()
    if a.image:
        from PIL import Image
        for c in read_frame(np.asarray(Image.open(a.image).convert("RGB"))):
            print(json.dumps({k: c[k] for k in ("author", "when", "mass", "body")},
                             ensure_ascii=False))
        return 0
    if a.probe:
        return dig(probe=True)
    # A second __dig stops the first: same idea as ghost's toggle.
    mx = k32.CreateMutexW(None, False, MUTEX)
    if k32.GetLastError() == 183:
        signal_stop()
        log("stop asked")
        return 0
    try:
        return dig(a.pages)
    finally:
        k32.CloseHandle(ctypes.c_void_p(mx))


if __name__ == "__main__":
    sys.exit(main())
