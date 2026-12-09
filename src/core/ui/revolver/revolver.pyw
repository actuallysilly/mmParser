"""
revolver.pyw — the feature revolver: a slot-machine drum of every MMA feature.

Silly, 2026-12-04: "make a feature roulette where i have a small gui with a
spinning animation that has all the mma features ... like a slot machine where
you only see previous (up), curr, next (down) but in a curved html font. this is
just a toy menu __revolver".

    Space / click      spin: it slows down and lands somewhere at random
    Up / Down / wheel  turn it one notch by hand
    Enter / dbl-click  run the feature in the middle, then close
    Esc                close

It is also the cure for "a lot of the features got buried because i forgot the
hotkey": every spin shows you one you forgot, with its key or trigger.

The drum is drawn by render() as a plain picture (Pillow): rows on a cylinder,
squashed and faded the further they sit from the front. Tk only shows the
picture, so the look can be checked with --render, without a window.

    revolver.pyw [--out FILE]   FILE gets the chosen target ("util.sales",
                                "tool:lore"), which MMA fires like a shortcut
    revolver.pyw --render DIR   write a few frames as PNGs and exit
    revolver.pyw --test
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
import math
import random
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ------------------------------------------------------------------ features --
# (name, what it does, how you reach it, target MMA fires). Target "" = nothing
# to fire (it is a key or a typed trigger you use in a chat): Enter shows it.
FEATURES = [
    ("Next follow-up", "reads the chat, sends the right next one", "your send key", ""),
    ("Auto anti-CC", "a fresh 199.xx every time", "type _200", "general.antiCc"),
    ("Shift sales", "your shift so far, MPPV aside, who to thank", "__sales", "util.sales"),
    ("PPV picker", "captions that sold, best first", "Ctrl+Win+P", "util.ppvPick"),
    ("Suggest", "the AI drafts your next sexting line", "util.suggest", "util.suggest"),
    ("Freestyle reword", "a caption in his own words", "util.reword", "util.reword"),
    ("Fix grammar", "casual, without the typos", "util.fixGrammarCasual", "util.fixGrammarCasual"),
    ("Lore", "who is he? read his whole chat", "__lore", "tool:lore"),
    ("Mockfloww", "every chat as Infloww; grade it", "util.shiftViewer", "util.shiftViewer"),
    ("Bot vs bot", "an AI fan against her AI; grade it", "util.testFlow", "util.testFlow"),
    ("OCR to clipboard", "drag a box, the text is copied", "gui.ocrClip", "gui.ocrClip"),
    ("Add hotstring (OCR)", "a good message from the screen, kept", "gui.ocrGrab", "gui.ocrGrab"),
    ("Clipboard history", "your last copies, at the mouse", "gui.clipboard", "gui.clipboard"),
    ("Actions menu", "everything MMA can do, ranked by use", "__menu", "gui.actions"),
    ("Hotstrings menu", "pinned and recent messages", "gui.hotstringMenu", "gui.hotstringMenu"),
    ("Idea inbox", "one line, saved for later", "__idea", "gui.idea"),
    ("Profiles", "whose keys, whose models", "__profile", "gui.profile"),
    ("Stats overlay", "sales and the PPV/fans ratio", "..dostats", "gui.toggleStats"),
    ("Reply timers", "how long each fan has waited", "gui.toggleReplyBox", "gui.toggleReplyBox"),
    ("Timer", "a countdown that beeps", "gui.timer", "gui.timer"),
    ("Unsend last", "take back the last send", "automation.unsendLast", ""),
    ("Sales tally", "the Purchases page, totalled", "automation.countSales", ""),
    ("MM Archeologist", "every !mm mass out of Discord's search", "__dig", "tool:archeologist"),
    ("Scripts", "record your clicks, replay them by name", "__scriptrec", "gui.scriptRecord"),
    ("Debug Suite", "what just went wrong?", "gui.debugSuite", "gui.debugSuite"),
    ("Help", "what every key does", "gui.help", "gui.help"),
    ("Purchase sound", "rings the moment a fan buys", "always on", ""),
    ("Unread ping", "beeps when X fans are waiting", "always on", ""),
    ("Triple parse", "three !mm masses in one paste", "Parse", ""),
    ("Mass archive", "every mass you ever loaded", "main window", ""),
    ("Click wall", "no stray clicks mid-send", "always on", ""),
]

def _pretty(key: str) -> str:
    """'^#p | XButton2' -> 'Ctrl+Win+P' (the first key only)."""
    k = key.split("|")[0].strip()
    names = {"^": "Ctrl+", "#": "Win+", "!": "Alt+", "+": "Shift+"}
    out = ""
    while k and k[0] in names and len(k) > 1:
        out += names[k[0]]
        k = k[1:]
    return out + (k.upper() if len(k) == 1 else k)


def reach(features: list[tuple]) -> list[tuple]:
    """Replace each "how" that is just an id with the real way in: your typed
    trigger from shortcuts.ini, else your key from hotkeys.ini, else "no key yet"."""
    import configparser
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src" / "core" / "system"))
    try:
        import mmaprofile
        hk = configparser.ConfigParser(interpolation=None, strict=False)
        hk.read(mmaprofile.hotkeys_ini(), encoding="utf-8-sig")
        sc = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        sc.optionxform = str
        sc.read(mmaprofile.shortcuts_ini(), encoding="utf-8-sig")
        trig = {v.strip(): k for k, v in (sc["Shortcuts"].items() if sc.has_section("Shortcuts") else [])}
    except Exception:
        return features
    out = []
    for name, what, how, target in features:
        if how == target and target:
            sec, _, key = target.partition(".")
            if target in trig:
                how = trig[target]
            elif hk.has_option(sec, key) and hk.get(sec, key).strip():
                how = _pretty(hk.get(sec, key))
            else:
                how = "no key yet: Enter runs it"
        out.append((name, what, how, target))
    return out


# ----------------------------------------------------------------------- look --
# MMA's own dark: the main window's charcoal, with its pink accent.
W, H = 460, 250
BG = (24, 20, 22)
DRUM = (36, 30, 33)
INK = (246, 238, 240)
DIM = (150, 136, 142)
ACCENT = (255, 122, 163)
GOLD = (240, 181, 74)
ROW_DEG = 40.0            # one row = 40 degrees of drum: prev and next sit at +-40
RADIUS = 150              # px, drum radius on screen

_FONTS: dict = {}


def font(size: int, bold: bool = True, italic: bool = True) -> ImageFont.FreeTypeFont:
    """Georgia Bold Italic: the round, slanted face that reads as 'curved'.
    Falls back to Segoe UI, then Pillow's own."""
    key = (size, bold, italic)
    if key not in _FONTS:
        names = (["georgiaz.ttf"] if bold and italic else ["georgiab.ttf"] if bold else ["georgia.ttf"]) \
            + ["segoeuib.ttf", "segoeui.ttf"]
        for n in names:
            try:
                _FONTS[key] = ImageFont.truetype(n, size)
                break
            except OSError:
                continue
        else:
            _FONTS[key] = ImageFont.load_default(size)
    return _FONTS[key]


def _row(text: str, sub: str, scale: float, front: bool) -> Image.Image:
    """One row, drawn flat at full size; the drum squashes it afterwards."""
    big = font(int(34 * (1.0 if front else 0.86)))
    small = font(15, bold=False, italic=True)
    img = Image.new("RGBA", (W - 40, 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=big)
    d.text(((img.width - tw) / 2, 2), text, font=big, fill=INK if front else DIM)
    if front and sub:
        sw = d.textlength(sub, font=small)
        d.text(((img.width - sw) / 2, 46), sub, font=small, fill=ACCENT)
    return img


def render(items: list[tuple], pos: float, flash: float = 0.0) -> Image.Image:
    """The drum at a (fractional) position: items[round(pos)] faces you. Rows
    sit on a cylinder, so a row at angle a is squashed by cos(a), lifted by
    sin(a)*RADIUS and faded toward the drum's edge."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, H // 2
    # The drum body: a band that darkens to the edges, so it reads as round.
    for y in range(18, H - 18):
        a = math.asin(max(-1.0, min(1.0, (y - cy) / (RADIUS * 0.82))))
        shade = 0.45 + 0.55 * math.cos(a)
        d.line([(16, y), (W - 16, y)], fill=tuple(int(c * shade) for c in DRUM))
    n = len(items)
    base = math.floor(pos)
    for k in range(-2, 3):
        i = base + k
        ang = math.radians((i - pos) * ROW_DEG)
        if abs(ang) >= math.radians(84):
            continue
        name, what, how, _target = items[i % n]
        front = abs(i - pos) < 0.5
        row = _row(name, f"{what}  ·  {how}" if front else "", 1.0, front)
        squash = max(0.08, math.cos(ang))
        h = max(1, int(row.height * squash))
        row = row.resize((row.width, h), Image.LANCZOS)
        alpha = row.getchannel("A").point(lambda v, f=squash: int(v * (0.25 + 0.75 * f ** 1.6)))
        row.putalpha(alpha)
        y = int(cy + math.sin(ang) * RADIUS * 0.82 - h / 2) + 2
        img.paste(row, (20, y), row)
    # The window you read through: two thin rules around the middle row.
    for yy in (cy - 40, cy + 40):
        d.line([(28, yy), (W - 28, yy)], fill=ACCENT if flash <= 0 else GOLD, width=1)
    # The pointer on each side.
    for x, sgn in ((14, 1), (W - 14, -1)):
        d.polygon([(x, cy - 9), (x, cy + 9), (x + sgn * 12, cy)], fill=GOLD if flash > 0 else ACCENT)
    if flash > 0:                                  # a soft glow on landing
        glow = Image.new("RGB", (W, H), GOLD)
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle([24, cy - 40, W - 24, cy + 40], 10,
                                               fill=int(70 * flash))
        img = Image.composite(glow, img, mask.filter(ImageFilter.GaussianBlur(8)))
    return img


# ----------------------------------------------------------------------- spin --
def spin_plan(start: float, n: int, rng: random.Random) -> tuple[float, float]:
    """(target position, seconds): 2-4 full turns plus a random landing."""
    turns = rng.randint(2, 4)
    land = rng.randrange(n)
    target = math.floor(start) + turns * n + ((land - math.floor(start)) % n)
    return float(target), 2.6 + 0.4 * turns


def ease_out(t: float) -> float:
    """Fast, then a long slow-down, like a wheel losing speed."""
    return 1 - (1 - t) ** 4


# ------------------------------------------------------------------------- Tk --
def run(out: str | None) -> int:
    import tkinter as tk
    from PIL import ImageTk

    rng = random.Random()
    items = reach(FEATURES)
    rng.shuffle(items)
    st = {"pos": 0.0, "anim": None, "flash": 0.0}

    root = tk.Tk()
    root.title("MMA feature revolver")
    root.configure(bg="#181416")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    label = tk.Label(root, bd=0, bg="#181416")
    label.pack()
    hint = tk.Label(root, text="Space spin  ·  ↑↓ turn  ·  Enter run  ·  Esc close",
                    bg="#181416", fg="#968a8e", font=("Segoe UI", 9))
    hint.pack(pady=(0, 6))
    # Near the mouse, like MMA's other popups.
    mx, my = root.winfo_pointerxy()
    root.geometry(f"+{max(0, mx - W // 2)}+{max(0, my - H // 2)}")

    def draw():
        photo = ImageTk.PhotoImage(render(items, st["pos"], st["flash"]))
        label.configure(image=photo)
        label.image = photo

    def animate(t0, p0, p1, dur):
        t = min(1.0, (time.perf_counter() - t0) / dur)
        st["pos"] = p0 + (p1 - p0) * ease_out(t)
        draw()
        if t < 1.0:
            st["anim"] = root.after(16, animate, t0, p0, p1, dur)
        else:
            st["anim"] = None
            land()

    def land():
        st["pos"] = round(st["pos"])
        fade(1.0)

    def fade(v):
        st["flash"] = v
        draw()
        if v > 0:
            root.after(30, fade, round(v - 0.08, 2))

    def spin(_e=None):
        if st["anim"]:
            return
        p1, dur = spin_plan(st["pos"], len(items), rng)
        animate(time.perf_counter(), st["pos"], p1, dur)

    def turn(step):
        if st["anim"]:
            return
        animate(time.perf_counter(), st["pos"], round(st["pos"]) + step, 0.18)

    def choose(_e=None):
        if st["anim"]:
            return
        name, _what, how, target = items[round(st["pos"]) % len(items)]
        if not target:
            hint.configure(text=f"{name}: {how} (nothing to open)", fg="#f0b54a")
            return
        if out:
            Path(out).write_text(target, encoding="utf-8")
        root.destroy()

    root.bind("<space>", spin)
    root.bind("<Button-1>", spin)
    root.bind("<Double-Button-1>", choose)
    root.bind("<Return>", choose)
    root.bind("<Escape>", lambda e: root.destroy())
    root.bind("<Up>", lambda e: turn(-1))
    root.bind("<Down>", lambda e: turn(1))
    root.bind("<MouseWheel>", lambda e: turn(-1 if e.delta > 0 else 1))
    draw()
    root.after(250, spin)                 # it opens spinning: it is a toy
    root.focus_force()
    root.mainloop()
    return 0


# ---------------------------------------------------------------------- tests --
def _test() -> int:
    fails = 0

    def ok(name, got, want):
        nonlocal fails
        print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"got {got!r}")
        fails += got != want

    rng = random.Random(4)
    for _ in range(50):
        p, dur = spin_plan(7.0, len(FEATURES), rng)
        if p != int(p) or p - 7 < 2 * len(FEATURES) or not 2.6 < dur < 5:
            ok("spin plan lands on a whole row after 2+ turns", (p, dur), "sane")
            break
    else:
        ok("spin plan lands on a whole row after 2+ turns", True, True)
    ok("ease starts at 0, ends at 1", (ease_out(0), ease_out(1)), (0, 1))
    ok("ease slows down", ease_out(0.5) > 0.9, True)
    img = render(FEATURES, 3.0)
    ok("render size", img.size, (W, H))
    ok("render mid-turn", render(FEATURES, 3.37, 0.5).size, (W, H))
    targets = [f[3] for f in FEATURES if f[3]]
    ok("pretty keys", [_pretty("^#p"), _pretty("!Space | ^F1"), _pretty("+#F2")],
       ["Ctrl+Win+P", "Alt+Space", "Shift+Win+F2"])
    ok("reach keeps every row", len(reach(FEATURES)), len(FEATURES))
    ok("every target is an id or tool:", all("." in t or t.startswith("tool:") for t in targets), True)
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="MMA feature revolver")
    ap.add_argument("--out")
    ap.add_argument("--render")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.test:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        return _test()
    if a.render:
        d = Path(a.render)
        d.mkdir(parents=True, exist_ok=True)
        for i, (p, f) in enumerate([(0.0, 0), (0.35, 0), (0.5, 0), (5.0, 0.8)]):
            render(FEATURES, p, f).save(d / f"revolver_{i}.png")
        print(d)
        return 0
    return run(a.out)


if __name__ == "__main__":
    sys.exit(main())
