"""
Mockfloww — every chat MMA knows, drawn as Infloww, with the control panel beside it.

Silly, 2026-12-04: Fan Viewer, TestFlow + Arena and Rec2Chat become ONE app; Live
Trainer is dropped. Three layers, kept apart:

    UI        ui/index.html + ui/view.js: the Infloww clone (tools/inflowwclone),
              drawing whatever model it is given. It never knows where data comes from.
    sources   sources/real.py (recorded chats, out of mma.db) and sources/synthetic.py
              (bot vs bot, step 5: replaced TestFlow + the Arena); forked comes next.
              Every source gives the same shape.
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
    mockfloww.pyw --bots              open on bot vs bot (TestFlow's and the Arena's key)

Models: ONLY through the OpenAI-compatible endpoint (llm.ini [OpenAI] BaseUrl; Silly's
spec). This process sets client.API_OVERRIDE = "openai"; the rest of MMA is unchanged.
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

import client  # noqa: E402
import convo  # noqa: E402
import mmadb  # noqa: E402
from real import RealSource  # noqa: E402
import synthetic  # noqa: E402

client.API_OVERRIDE = "openai"           # Mockfloww asks models only over the OpenAI-compatible API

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
    def __init__(self, real: RealSource, bots: "synthetic.Synthetic"):
        self._real = real
        self._bots = bots
        self._src = ("video" if ONCE is not None or "--video" in sys.argv
                     else "bots" if "--bots" in sys.argv
                     else "shift" if "--shift" in sys.argv else "fans")
        self._last_real = self._src if self._src != "bots" else "fans"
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
        if which == "real":
            which = self._last_real
        if which in ("fans", "shift", "video", "bots"):
            self._src = which
            if which != "bots":
                self._last_real = which
            self._push("onSource", self._src)
        return self._src

    def fans(self) -> dict:
        bots = self._src == "bots"
        v = self._real.version + self._bots.version
        return {"fans": self._bots.fans() if bots else self._real.fans(self._src), "raw_reads": v,
                "pending": 0, "source": self._src, "version": v, "temp": ONCE is not None,
                "run": dict(self._bots.run_state) if bots else None}

    def chat(self, conv_id) -> dict:
        try:
            d = (self._bots if self._src == "bots" else self._real).chat(int(conv_id))
        except (ValueError, TypeError) as e:
            return {"error": str(e)}
        if self._conv != d.get("conv_id"):
            self._conv = d.get("conv_id")
            self._push("onChat", {"conv_id": self._conv, "fan": d.get("fan", ""), "forks": [],
                                  "picks": d.get("picks"), "handoff": d.get("handoff", "")})
        return d

    # ---- bot vs bot (sources/synthetic.py) --------------------------------------
    def bot_options(self) -> dict:
        try:
            return synthetic.options()
        except Exception as e:                       # no model server: the pickers say so
            return {"fans": [], "hers": [], "models": [], "default_model": "", "models_error": str(e)}

    def bot_new(self, fan: str, her: str, model: str = "") -> dict:
        cid = self._bots.new(fan, her, model)
        log.info("bots", f"new bot chat {cid}: fan={fan} her={her} model={model or 'default'}")
        self._conv = None
        self._push_main("openChat", cid)
        return {"ok": True, "conv_id": cid}

    def bot_set(self, fan: str, her: str, model: str = "") -> dict:
        if self._src != "bots" or not self._conv:
            return {"ok": False, "error": "open a bot chat first"}
        self._bots.set_bots(self._conv, fan, her, model)
        return {"ok": True}

    def bot_step(self) -> dict:
        if self._src != "bots" or not self._conv:
            return {"ok": False, "error": "open a bot chat first"}
        threading.Thread(target=self._step_bg, args=(self._conv,), daemon=True).start()
        return {"ok": True}

    def _step_bg(self, cid) -> None:
        added, why = self._bots.step(cid)
        if not added:
            self._bots.run_state["status"] = why
            self._bots.version += 1
        self._push_run()

    def bot_run(self) -> dict:
        if self._src != "bots" or not self._conv:
            return {"ok": False, "error": "open a bot chat first"}
        r = self._bots.run(self._conv)
        self._push_run()
        return r

    def bot_stop(self) -> dict:
        self._bots.stop()
        self._push_run()
        return {"ok": True}

    def bot_delete(self) -> dict:
        if self._src != "bots" or not self._conv:
            return {"ok": False, "error": "open a bot chat first"}
        self._bots.delete(self._conv)
        self._conv = None
        self._push_main("closeChat", None)
        self._push("onChat", None)
        return {"ok": True}

    def send(self, text: str) -> dict:
        """The chat's input box (bot chats only; recorded chats are read-only)."""
        if self._src != "bots" or not self._conv:
            return {"ok": False, "error": "recorded chats are read-only"}
        return self._bots.send(self._conv, text)

    def run_state(self) -> dict:
        return dict(self._bots.run_state)

    def _push_run(self) -> None:
        self._push("onRun", dict(self._bots.run_state))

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
                "endpoint": _endpoint_label(), "run": dict(self._bots.run_state)}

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

    def _push_main(self, fn: str, data) -> None:
        if self._main is not None:
            try:
                self._main.evaluate_js(f"window.{fn} && window.{fn}({json.dumps(data, ensure_ascii=False)})")
            except Exception:
                pass

    def _push(self, fn: str, data) -> None:
        if self._panel is not None:
            try:
                self._panel.evaluate_js(f"window.{fn} && window.{fn}({json.dumps(data, ensure_ascii=False)})")
            except Exception:
                pass                                 # panel closed: Mockfloww is still a viewer


def _endpoint_label() -> str:
    try:
        return f"{client.model()} · {client.endpoint().replace('http://', '')}"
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
        db = mmadb.connect()
        try:
            r = synthetic.migrate(db)                # TestFlow + Arena chats, once
            if "skipped" not in r:
                log.info("migrate", f"TestFlow/Arena into mma.db: {r}")
        except Exception as e:
            log.warn("migrate", f"TestFlow/Arena migration failed: {e.__class__.__name__}: {e}")
        finally:
            db.close()
    bots = synthetic.Synthetic(log=lambda m: log.info("bots", m))
    api = Api(real, bots)
    base = serve_tools()
    win = webview.create_window(TITLE, base + "mockfloww/ui/index.html", js_api=api, width=1500, height=950,
                                min_size=(1100, 600), background_color="#151515")
    pan = webview.create_window(PANEL_TITLE, base + "mockfloww/ui/panel.html", js_api=api, width=PANEL_W,
                                height=950, min_size=(280, 400), background_color="#18181a")
    api._main, api._panel = win, pan
    pan.events.closed += lambda: setattr(api, "_panel", None)
    win.events.closed += lambda: api._panel and api._panel.destroy()   # closing Mockfloww closes its panel
    stop = threading.Event()
    win.events.closed += bots.stop                   # a run never outlives the window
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
