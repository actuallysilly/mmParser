"""
ocr/ocrclip.pyw — OCR to clipboard, fast, no window.

Press the key (gui.ocrClip, Ctrl+Shift+Win+R by default, or type __ocr), drag a
box over any text on any screen, let go: the text is on the clipboard and a small
note by the mouse says what was copied. Esc or a right-click cancels.

Silly, 2026-11-28: "i need a quick OCR -> clipboard tool too that skips the gui!!!!!
FAST". So it stays resident after the first press: the box appears at once and
the text engine (PP-OCRv5 English, the one video->chat uses) is already loaded.
The first press starts it (and picks straight away); later presses only signal
it through the GO event, which AHK sets directly.

    ocrclip.pyw              start resident (or, if already running, pick now)
    ocrclip.pyw --stop       stop the resident one
    ocrclip.pyw --image P    read a picture file and print (for testing)

Text only goes to the clipboard: nothing is saved anywhere. The clipboard
history (Ctrl+Win+V) keeps it, because this is a copy you asked for.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
import time

import numpy as np

TITLE = "MMA OCR to clipboard"
MUTEX = "Global\\MMA.ocrclip.mutex"
STOP = "Global\\MMA.ocrclip.stop"
GO = "Global\\MMA.ocrclip.go"

u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000


# ------------------------------------------------------------------- engine --
_ENGINE = None
import threading                                 # noqa: E402
_ENGINE_LOCK = threading.Lock()


def engine():
    global _ENGINE
    with _ENGINE_LOCK:
        return _engine_locked()


def _engine_locked():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr import RapidOCR, OCRVersion, ModelType, LangRec
        v5 = OCRVersion("PP-OCRv5")
        _ENGINE = RapidOCR(params={"Global.log_level": "error",
                                   "Det.ocr_version": v5, "Rec.ocr_version": v5,
                                   "Det.model_type": ModelType("mobile"),
                                   "Rec.model_type": ModelType("mobile"),
                                   "Rec.lang_type": LangRec("en")})
    return _ENGINE


def read(rgb: np.ndarray) -> str:
    """Text in reading order: boxes grouped into lines by their middle, left to right."""
    h = rgb.shape[0]
    scale = 1
    if h < 60:                                   # a single small line reads better bigger
        scale = 2
        from PIL import Image
        im = Image.fromarray(rgb)
        rgb = np.asarray(im.resize((im.width * 2, im.height * 2), Image.LANCZOS))
    r = engine()(np.ascontiguousarray(rgb))
    if r.boxes is None or r.txts is None:
        return ""
    items = []
    for box, txt in zip(r.boxes, r.txts):
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append(((min(ys) + max(ys)) / 2, min(xs), max(ys) - min(ys), txt))
    items.sort()
    lines: list[list] = []
    for cy, x, bh, txt in items:
        if lines and abs(cy - lines[-1][0]) < max(6, bh * 0.5):
            lines[-1][1].append((x, txt))
        else:
            lines.append([cy, [(x, txt)]])
    return "\n".join(" ".join(t for _, t in sorted(ws)) for _, ws in lines).strip()


def grab(x0, y0, x1, y1) -> np.ndarray:
    from PIL import ImageGrab
    im = ImageGrab.grab(bbox=(x0, y0, x1, y1), all_screens=True)
    return np.asarray(im.convert("RGB"))


# ------------------------------------------------------------------ overlay --
def cursor() -> tuple[int, int]:
    p = wt.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


class Picker:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(TITLE)
        self.top = None
        self.note = None
        self.start = None
        self.busy = False

    # the dimmed full-desktop layer you drag on
    def pick(self):
        if self.busy:
            return
        self.busy = True
        tk = self.tk
        vx, vy = u32.GetSystemMetrics(76), u32.GetSystemMetrics(77)
        vw, vh = u32.GetSystemMetrics(78), u32.GetSystemMetrics(79)
        self.origin = (vx, vy)
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.attributes("-alpha", 0.25)
        t.configure(bg="black", cursor="crosshair")
        t.geometry(f"{vw}x{vh}+{vx}+{vy}")
        cv = tk.Canvas(t, bg="black", highlightthickness=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)
        self.cv, self.top, self.rect = cv, t, None
        cv.bind("<ButtonPress-1>", self.down)
        cv.bind("<B1-Motion>", self.move)
        cv.bind("<ButtonRelease-1>", self.up)
        cv.bind("<ButtonPress-3>", lambda e: self.cancel())
        t.bind("<Escape>", lambda e: self.cancel())
        t.update_idletasks()
        t.focus_force()
        t.grab_set()

    def down(self, e):
        self.start = cursor()
        self.c0 = (e.x, e.y)
        self.rect = self.cv.create_rectangle(e.x, e.y, e.x, e.y, outline="#2bd4ac", width=2)

    def move(self, e):
        if self.rect is not None:
            self.cv.coords(self.rect, self.c0[0], self.c0[1], e.x, e.y)

    def up(self, e):
        if self.start is None:
            return
        (ax, ay), (bx, by) = self.start, cursor()
        self.close()
        x0, x1 = sorted((ax, bx))
        y0, y1 = sorted((ay, by))
        if x1 - x0 < 6 or y1 - y0 < 6:
            self.toast("OCR: box too small, nothing copied", bx, by)
            return
        self.root.after(60, lambda: self.finish(x0, y0, x1, y1, bx, by))

    def finish(self, x0, y0, x1, y1, mx, my):
        try:
            t0 = time.time()
            text = read(grab(x0, y0, x1, y1))
            ms = (time.time() - t0) * 1000
        except Exception as ex:
            self.toast(f"OCR failed: {ex}", mx, my)
            return
        if not text:
            self.toast("OCR: no text found, clipboard unchanged", mx, my)
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()                       # hand the clipboard over now
        one = " ".join(text.split())
        self.toast(f"Copied ({ms:.0f} ms): {one[:70]}{'…' if len(one) > 70 else ''}", mx, my)

    def cancel(self):
        self.close()

    def close(self):
        if self.top is not None:
            try:
                self.top.grab_release()
                self.top.destroy()
            except Exception:
                pass
        self.top, self.start, self.rect = None, None, None
        self.busy = False

    def toast(self, msg, x, y):
        tk = self.tk
        if self.note is not None:
            try:
                self.note.destroy()
            except Exception:
                pass
        n = tk.Toplevel(self.root)
        n.overrideredirect(True)
        n.attributes("-topmost", True)
        tk.Label(n, text=msg, bg="#11161c", fg="#e6e6e6", padx=8, pady=4,
                 font=("Segoe UI", 10), wraplength=520, justify="left").pack()
        n.geometry(f"+{x + 14}+{y + 18}")
        self.note = n
        self.root.after(1800, lambda: n.destroy() if n.winfo_exists() else None)


# ----------------------------------------------------------------- resident --
def _open_event(name):
    return k32.OpenEventW(EVENT_MODIFY_STATE, False, name)


def _set(name) -> bool:
    h = _open_event(name)
    if not h:
        return False
    k32.SetEvent(h)
    k32.CloseHandle(h)
    return True


def resident() -> int:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    k32.CreateMutexW(None, True, MUTEX)
    if k32.GetLastError() == 183:                # already up: this start means "pick now"
        _set(GO)
        return 0
    go = k32.CreateEventW(None, False, False, GO)      # auto-reset
    stop = k32.CreateEventW(None, True, False, STOP)
    p = Picker()
    p.root.after(10, p.pick)                     # the press that started us
    # Load the engine while you drag (first start only), off the UI thread so the
    # box is on screen at once; finish() waits on the same lock if you are faster.
    threading.Thread(target=engine, daemon=True).start()

    def poll():
        if k32.WaitForSingleObject(stop, 0) == 0:
            p.root.destroy()
            return
        if k32.WaitForSingleObject(go, 0) == 0:
            p.pick()
        p.root.after(40, poll)

    p.root.after(40, poll)
    p.root.mainloop()
    return 0


def main() -> int:
    if "--stop" in sys.argv:
        return 0 if _set(STOP) else 1
    if "--image" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        from PIL import Image
        t0 = time.time()
        rgb = np.asarray(Image.open(sys.argv[sys.argv.index("--image") + 1]).convert("RGB"))
        print(read(rgb))
        print(f"[{(time.time() - t0) * 1000:.0f} ms incl. engine load]")
        return 0
    return resident()


if __name__ == "__main__":
    sys.exit(main())
