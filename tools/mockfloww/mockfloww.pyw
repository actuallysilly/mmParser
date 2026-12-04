"""
Mockfloww — every chat MMA knows, drawn as Infloww, with the control panel beside it.

Silly, 2026-12-04: Fan Viewer, TestFlow + Arena and Rec2Chat become ONE app; Live
Trainer is dropped. Three layers, kept apart:

    UI        ui/index.html + ui/view.js: the Infloww clone (tools/inflowwclone),
              drawing whatever model it is given. It never knows where data comes from.
    sources   sources/real.py today (recorded chats, out of mma.db); synthetic
              (bot vs bot) and forked come next. Every source gives the same shape.
    control   ui/panel.html: a second window docked against Mockfloww's right edge
              (approved mockup, docs/reports/2026-12-04-mockfloww-mockup.html):
              source, bots, step/run, grading, forks. Close it and Mockfloww is still
              a viewer.

Step 3 (this file): the shell and the real source. It REPLACES Fan Viewer (Silly:
"replace at once"): the same page, the same keys (util.shiftViewer keeps its id so
your key still works), now reading mma.db. The recorders still write files; a timer
imports what changed every few seconds (fandb, a quarter of a second when nothing did).

THE TITLE MUST NEVER CONTAIN "Infloww Messages": the chat reader records every window
with that in its title. Local only: real chats are never served beyond this machine
(the static server binds 127.0.0.1 and serves code only; chats go over the js bridge).

    pythonw mockfloww.pyw             open it
    runner.pyw --start mockfloww      same, how MMA opens it
    mockfloww.pyw --video             open on the converted recordings (Rec2Chat's Save)
    mockfloww.pyw --once DIR          a ONE-TIME view (Rec2Chat): DIR/once.db only, no
                                      import from your files, DIR deleted on close
"""
from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
from pathlib import Path

import os

HERE = Path(__file__).resolve().parent
MMA_ROOT = HERE.parents[1]

# One-time view: its own throwaway database, set BEFORE mmadb is imported anywhere.
ONCE: Path | None = None
ONCE_MARK = ".mma-onetime"           # only a folder carrying this is ever deleted
if "--once" in sys.argv[1:-1]:
    ONCE = Path(sys.argv[sys.argv.index("--once") + 1]).resolve()
    os.environ["MMA_DB"] = str(ONCE / "once.db")
sys.path.insert(0, str(MMA_ROOT / "src" / "services"))
sys.path.insert(0, str(MMA_ROOT / "src" / "services" / "llm"))
sys.path.insert(0, str(HERE / "sources"))

import mmalog  # noqa: E402
log = mmalog.get("mockfloww")
mmalog.crash_hook(log)

import convo  # noqa: E402
import mmadb  # noqa: E402
from real import RealSource  # noqa: E402

# A one-time view must NOT be titled exactly "Mockfloww": MockflowwOpen (ai_suite.ahk)
# raises that title instead of opening the real one.
TITLE = "Mockfloww" if ONCE is None else f"Mockfloww one-time · {ONCE.name}"
PANEL_TITLE = "Mockfloww panel"
MUTEX = "Global\\MMA.mockfloww.mutex" if ONCE is None else ""
PANEL_W = 340
REFRESH_S = 5


class Api:
    # Underscore names only: pywebview walks every PUBLIC attribute of this object,
    # and a Window is a .NET tree it cannot touch off the UI thread.
    def __init__(self, real: RealSource):
        self._real = real
        self._src = ("video" if ONCE is not None or "--video" in sys.argv
                     else "shift" if "--shift" in sys.argv else "fans")
        self._main = None
        self._panel = None
        self._sel = None
        self._conv = None

    # ---- the page (the clone) -------------------------------------------------
    def source(self, which: str = "") -> str:
        """Real chats from the fan files ("fans"), the old shift log ("shift") or the
        converted recordings ("video"). A one-time view has only its video."""
        if ONCE is not None:
            return self._src
        if which in ("fans", "shift", "video"):
            self._src = which
        return self._src

    def fans(self) -> dict:
        return {"fans": self._real.fans(self._src), "raw_reads": self._real.version, "pending": 0,
                "source": self._src, "version": self._real.version, "temp": ONCE is not None}

    def chat(self, conv_id) -> dict:
        try:
            d = self._real.chat(int(conv_id))
        except (ValueError, TypeError) as e:
            return {"error": str(e)}
        self._conv = d.get("conv_id")
        self._push("onChat", {"conv_id": self._conv, "fan": d.get("fan", ""), "forks": []})
        return d

    def media(self, rel: str) -> str:
        import base64
        p = self._real.media_path(rel)
        if not p:
            return ""
        try:
            return "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()
        except OSError:
            return ""

    def rebuild(self) -> dict:
        """Replay every raw read into the files (as Fan Viewer's Rebuild did), then import."""
        if self._src == "video" or ONCE is not None:
            return {"ok": False, "error": "a recording is rebuilt by converting the video again (Video → chat)"}
        try:
            import fanstore
            import shiftlog
            n = 0
            if self._src == "fans":
                for p in sorted(fanstore.root().glob("*/*/fan.json")):
                    if p.parent.parent.name != "_pending":
                        n += fanstore.rebuild(p.parent.parent.name, p.parent.name).get("reads", 0)
            else:
                n = shiftlog.rebuild()
            self._real.refresh()
            log.info("rebuild", f"{self._src}: rebuilt from {n} reads")
            return {"ok": True, "reads": n}
        except Exception as e:                       # show it, never crash the window
            log.warn("rebuild", f"failed: {e.__class__.__name__}: {e}")
            return {"ok": False, "error": f"{e.__class__.__name__}: {e}"}

    def select(self, mid) -> dict:
        """A message was clicked in the chat: the panel shows it for grading."""
        db = mmadb.connect()
        try:
            r = db.execute("SELECT m.id, m.who, m.text, m.time, m.origin, m.model, m.prompt, m.conv_id,"
                           " (SELECT stars FROM feedback f WHERE f.message_id = m.id ORDER BY f.id DESC LIMIT 1)"
                           " AS stars, (SELECT note FROM feedback f WHERE f.message_id = m.id ORDER BY f.id DESC"
                           " LIMIT 1) AS note FROM messages m WHERE m.id = ?", (int(mid),)).fetchone()
        finally:
            db.close()
        self._sel = dict(r) if r else None
        self._push("onSelect", self._sel)
        return self._sel or {}

    # ---- the panel -------------------------------------------------------------
    def panel_state(self) -> dict:
        return {"source": self._src, "selected": self._sel, "conv_id": self._conv,
                "endpoint": _endpoint_label()}

    def grade(self, mid, stars=None, note: str = "", rewrite: str = "") -> dict:
        db = mmadb.connect()
        try:
            with db:
                convo.grade(db, int(mid), int(stars) if stars else None, note, rewrite, by="silly")
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        finally:
            db.close()
        log.info("grade", f"message {mid}: {stars or '-'} stars{' + note' if note else ''}"
                          f"{' + rewrite' if rewrite else ''}")
        self._real.version += 1                      # the chat redraws with the stars
        return {"ok": True}

    def _push(self, fn: str, data) -> None:
        if self._panel is not None:
            try:
                self._panel.evaluate_js(f"window.{fn} && window.{fn}({json.dumps(data, ensure_ascii=False)})")
            except Exception:
                pass                                 # panel closed: Mockfloww is still a viewer


def _endpoint_label() -> str:
    try:
        import client
        return f"{client.model()} · {client.host().replace('http://', '')}"
    except Exception:
        return "no model configured"


def serve_tools() -> str:
    """tools/ on 127.0.0.1 (code only: the page and the clone it loads). Chats come
    over the js bridge, never through here."""
    import functools
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(HERE.parent)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/"


def _refresher(real: RealSource, stop: threading.Event) -> None:
    while not stop.wait(REFRESH_S):
        try:
            real.refresh()
        except Exception as e:                       # a locked db, a half-written file: next time
            log.warn("import", f"{e.__class__.__name__}: {e}")


def _dock(main, panel) -> None:
    """Keep the panel against Mockfloww's right edge, the same height."""
    def place(*_):
        try:
            panel.move(main.x + main.width, main.y)
            panel.resize(PANEL_W, main.height)
        except Exception:
            pass
    main.events.moved += place
    main.events.resized += place
    main.events.shown += place
    place()


def drop_once() -> None:
    """Delete the one-time view's folder, only if Rec2Chat marked it."""
    import shutil
    if ONCE is not None and (ONCE / ONCE_MARK).exists():
        shutil.rmtree(ONCE, ignore_errors=True)
        log.info("once", f"one-time view closed, deleted {ONCE}")


def main() -> int:
    if MUTEX:                                        # one-time views may open side by side
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW(None, False, MUTEX)
        if k32.GetLastError() == 183:                # already open
            return 0
    import webview
    log.boot("start", "Mockfloww opening")
    real = RealSource(log=lambda m: log.info("import", m))
    if ONCE is None:                                 # a one-time view never imports your files
        real.refresh()
    api = Api(real)
    base = serve_tools()
    win = webview.create_window(TITLE, base + "mockfloww/ui/index.html", js_api=api, width=1500, height=950,
                                min_size=(1100, 600), background_color="#151515")
    pan = webview.create_window(PANEL_TITLE, base + "mockfloww/ui/panel.html", js_api=api, width=PANEL_W,
                                height=950, min_size=(280, 400), background_color="#18181a")
    api._main, api._panel = win, pan
    pan.events.closed += lambda: setattr(api, "_panel", None)
    win.events.closed += lambda: api._panel and api._panel.destroy()   # closing Mockfloww closes its panel
    stop = threading.Event()
    if ONCE is None:
        threading.Thread(target=_refresher, args=(real, stop), daemon=True).start()
    try:
        webview.start(_dock, (win, pan))
    finally:
        stop.set()
        drop_once()
        log.exit("stop", "Mockfloww closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
