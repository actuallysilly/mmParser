"""
hub/hub.pyw — MMA's windows, in Python: Settings (with Tools), Hotkeys, Hotstrings.

Opens src/ui/webview/settings.html (the same page the AHK WebView Settings used)
in an Edge window and answers it from Python (settings_page.py). The page talks
to its host with window.chrome.webview.postMessage; a few lines injected at the
top of the page turn that into a call to this process instead. The page itself
is not changed, so both hosts can run side by side until the AHK ones go.

    pythonw hub.pyw [--section Models]          Settings (and Settings > Tools)
    pythonw hub.pyw --page hotkeys              the hotkey editor (hotkeys.html)
    pythonw hub.pyw --page hotstrings           the Hotstrings manager (hotstrings.html)
    pythonw hub.pyw --page activity             the Activity chart (activity.html)
    pythonw hub.pyw --page calc                 the payout calculator (calc.html)
    pythonw hub.pyw --page chatsim              the chat simulator (chat_sim.html)

One process shows all of them (the window host, at the bottom of this file): the
first hub.pyw opens its window and listens on \\.\pipe\MMA.hub; every later one
hands its page to it and exits. tools/test/hub_host_test.py checks it.

Never "Infloww Messages" in a window title (the detectors look for it).
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import mmapaths as UD               # noqa: E402
from settings_page import SettingsPage  # noqa: E402
import tools_page as TP                 # noqa: E402
import hotkeys_page as HP               # noqa: E402
import keygrab                          # noqa: E402
import hotstrings_page as HSP           # noqa: E402
import activity_page as AP              # noqa: E402
import calc_page as CP                  # noqa: E402
import chatsim_page as CSP              # noqa: E402

TITLE = "MMA Settings"
PAGE = UD.MMA_ROOT / "src" / "ui" / "webview" / "settings.html"
AHK = Path(r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe")

# The page sends everything through one function, post(m), which calls
# window.chrome.webview.postMessage. In this window that object is Edge's own and
# cannot be replaced, so the page is served with post() pointed at Python instead.
# Calls made before pywebview's bridge is up wait for it, in order.
PAGE_POST = "function post(m){ if(window.chrome && window.chrome.webview) window.chrome.webview.postMessage(m); }"
SHIM_POST = """function post(m){ (window.__mmaQ = window.__mmaQ || []).push(m); __mmaFlush(); }
function __mmaFlush(){
  if(!(window.pywebview && window.pywebview.api && window.pywebview.api.post)) return;
  while(window.__mmaQ && window.__mmaQ.length) window.pywebview.api.post(window.__mmaQ.shift());
}
window.addEventListener('pywebviewready', __mmaFlush);"""

# Runs before the page's own script, so even a syntax error in that script is
# reported: into debuglogs\hub.log, through the bridge once it is up.
ERR_HOOK = """<script>
(function(){
  var errs = [];
  function send(){
    if(!(window.pywebview && window.pywebview.api && window.pywebview.api.post)) return;
    while(errs.length) window.pywebview.api.post({cmd:"jserror", msg:errs.shift()});
  }
  window.addEventListener("error", function(e){ errs.push(e.message + " (line " + e.lineno + ")"); send(); });
  window.addEventListener("pywebviewready", send);
})();
</script>"""


# The shared logger (src/services/mmalog.py): debuglogs\hub.log in mma.log's
# line shape; crashes alone go to error_log.txt.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mmalog  # noqa: E402
log = mmalog.get("hub")
mmalog.crash_hook(log)


class Api:
    def __init__(self, section: str = "") -> None:
        self._page = SettingsPage()
        self._window = None
        self._section = section
        self._live = False

    # ── the page's postMessage ────────────────────────────────────────────────
    def post(self, m):
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd = m.get("cmd", "")
            if cmd == "jserror":
                log.warn(f"page error: {m.get('msg', '')}")
                return
            if cmd == "ready":
                self.sync()
                if self._section:
                    end = self._section.endswith("!")
                    self.js(f"window.mma.go({json.dumps(self._section.rstrip('!'))}, {'true' if end else 'false'})")
                if not self._live:
                    self._live = True
                    threading.Thread(target=self._live_loop, daemon=True).start()
            elif cmd == "set":
                self._page.set(m.get("key", ""), m.get("value", ""))
                self.sync()
            elif cmd == "save":
                restart = self._page.save()
                log("saved" + (f"; restart needed for: {', '.join(restart)}" if restart else ""))
                self.sync()
                if restart:
                    self.js("alert(" + json.dumps("Saved.\n\nThese need MMA restarted before they take effect:\n\n"
                                                  + "\n".join(restart)) + ")")
                else:
                    self.js("window.mma.toast('Saved')")
            elif cmd == "close":
                self._window.destroy()
            elif cmd == "open":
                self.open_external(m.get("what", ""))
            elif cmd == "tool":                       # On / Off / Restart
                ok = TP.service_cmd(m.get("id", ""), m.get("act", ""))
                log(f"tool {m.get('id')} {m.get('act')}: {'asked MMA' if ok else 'MMA is not running'}")
                if not ok:
                    self.toast("MMA is not running, so it cannot start or stop that")
            elif cmd == "action":                     # a tool's own button
                self.tool_action(m.get("id", ""), int(m.get("n", -1)))
        except Exception as e:  # never let one bad message kill the window
            log.warn(f"handling {m!r:.80} failed: {type(e).__name__}: {e}")
            self.js("window.mma.toast(" + json.dumps(f"Error: {e}") + ")")

    def sync(self) -> None:
        st = self._page.state()
        st["tools"] = TP.tools_state(self._page.easy)
        self.js("window.mma.sync(" + json.dumps(st) + ")")

    def toast(self, text: str) -> None:
        self.js("window.mma.toast(" + json.dumps(text) + ")")

    def tool_action(self, tool_id: str, n: int) -> None:
        btns = TP.buttons(tool_id)
        if not 0 <= n < len(btns):
            return
        label, (kind, arg) = btns[n]
        log(f"tool {tool_id}: {label}")
        if kind == "tool":
            TP.open_tool(arg)
        elif kind == "folder":
            Path(arg).mkdir(parents=True, exist_ok=True)
            os.startfile(str(arg))
        elif kind == "ahk":
            if TP.ask_main(arg):
                return
            # Main window not running: the windows that exist in Python open from here.
            page = {2: "hotstrings", 3: "calc", 4: "chatsim"}.get(arg)
            if page:
                open_page(page)
            else:
                self.toast("That opens from MMA's main window, which is not running")
        elif kind == "sound":
            if arg == "play":
                TP.play_sound()
            elif arg == "default":
                TP.default_sound()
                self.sync()
            elif arg == "choose":
                import webview
                got = self._window.create_file_dialog(webview.OPEN_DIALOG,
                                                     directory=str(Path(os.environ.get("WINDIR", "C:\\Windows")) / "Media"),
                                                     file_types=("Sounds (*.wav)",))
                if got:
                    TP.set_sound(got[0])
                    TP.play_sound()
                    self.sync()

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def _live_loop(self) -> None:
        import settings_page as sp
        tick = 0
        while True:
            time.sleep(0.9)
            tick += 1
            try:
                self.js(f"window.mma.live({json.dumps(sp.detector_line())}, {1 if sp.screenmap_running() else 0})")
                if tick % 2 == 0:              # the Tools cards' state, painted in place
                    self.js("window.mma.tools(" + json.dumps(TP.tools_state(self._page.easy)) + ")")
            except Exception:
                return

    def open_external(self, what: str) -> None:
        if what == "hotkeys":                 # the Python hotkey editor (this file, --page hotkeys)
            open_page("hotkeys")
            log("opened the hotkey editor")
            return
        if what == "classic":
            # The classic (Win32) Settings is built inside the main window; ask it
            # (MMA_MSG_OPEN_SETTINGS, as the AHK WebView Settings did).
            import settings_page as sp
            u32 = ctypes.windll.user32
            for h in sp._mma_ahk_windows():
                n = u32.GetWindowTextLengthW(h)
                t = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(h, t, n + 1)
                if t.value.lower().endswith(("main_window.ahk", "webview_main_window.ahk")):
                    pid = ctypes.c_ulong()
                    u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                    u32.AllowSetForegroundWindow(pid.value)
                    u32.PostMessageW(h, 0x8013, 0, 0)
                    log("asked the main window for the classic Settings")
                    return
            self.js("alert(" + json.dumps("The classic Settings is opened by MMA's main window, and that is not running.") + ")")
            return
        self.js("window.mma.toast(" + json.dumps("Open that from the main window") + ")")


class HotkeysApi:
    """The hotkey editor's host (was src/ui/hotkeys_webview.ahk)."""

    def __init__(self) -> None:
        self._page = HP.HotkeysPage()
        self._window = None
        self._capturing = False

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def toast(self, text: str) -> None:
        self.js("window.mma.toast(" + json.dumps(text) + ")")

    def sync(self) -> None:
        self.js("window.mma.sync(" + json.dumps(self._page.state()) + ")")

    def post(self, m):
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd, id_ = m.get("cmd", ""), m.get("id", "")
            if cmd == "jserror":
                log.warn(f"page error: {m.get('msg', '')}")
                return
            if id_ and id_ not in self._page.reg.meta:
                log(f"hotkeys: '{cmd}' named an id the registry does not have: {id_}")
                return
            if cmd == "ready":
                self.sync()
            elif cmd == "assign" and not self._capturing:
                self._capturing = True
                self.js("window.mma.capture(" + json.dumps(self._page.capture_info(id_)) + ")")
                threading.Thread(target=self._capture, args=(id_,), daemon=True).start()
            elif cmd == "clear":
                self._page.pending[id_] = ""
                self.sync()
            elif cmd == "reset":
                if not self._page.reset(id_):
                    self.toast(self._page.reg.meta[id_]["label"] + " has no default to go back to")
                    return
                self.sync()
            elif cmd == "resetAll":
                if not self._window.create_confirmation_dialog(
                        "Reset all", "Put every hotkey back to its default?\n\nNothing is written until you press Save."):
                    return
                n = self._page.reset_all()
                self.sync()
                self.toast("Already all defaults" if n == 0 else f"{n} row(s) back to default")
            elif cmd == "revert":
                self._page.load()
                self.sync()
                self.toast("Back to what hotkeys.ini says")
            elif cmd == "save":
                import settings_page as sp
                n = self._page.save(broadcast=sp.broadcast)
                log(f"hotkeys: {n} written")
                self.sync()
                self.toast("No changes" if n == 0 else f"{n} hotkey(s) saved \u2014 live now, no restart")
            elif cmd == "close":
                self._window.destroy()
            elif cmd == "openIni":
                os.startfile(str(self._page.reg.ini))
        except Exception as e:
            log.warn(f"hotkeys: handling {m!r:.80} failed: {type(e).__name__}: {e}")
            self.toast(f"Error: {e}")

    def _capture(self, id_: str) -> None:
        import settings_page as sp
        key = "<cancel>"
        try:
            key = keygrab.grab(on_prompt=lambda t: self.js("window.mma.prompt(" + json.dumps(t) + ")"),
                               suspend=lambda on: sp.broadcast(HP.HK_MSG_SUSPEND, on))
        except Exception as e:
            log.warn(f"hotkeys: the key capture failed: {type(e).__name__}: {e}")
        finally:
            self._capturing = False
            self.js("window.mma.capture(" + json.dumps({"on": 0}) + ")")
        refused = self._page.assign(id_, key)
        if refused:
            self.toast(refused.split(".")[0])
            self.js("alert(" + json.dumps(refused) + ")")
            return
        if key != "<cancel>":
            self.sync()
            self.toast(self._page.reg.meta[id_]["label"] + "  \u2192  " + HP.label(self._page.pending[id_])
                       + "      (not saved yet)")

    def closing(self):
        """The window's X: ask before throwing away unsaved keys."""
        if self._capturing:
            return False
        if self._page.dirty() and not self._window.create_confirmation_dialog(
                "Unsaved", "Discard unsaved hotkey changes?"):
            return False
        return True


def set_clipboard(text: str) -> None:
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    data = text.encode("utf-16-le") + b"\x00\x00"
    if not u32.OpenClipboard(None):
        return
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0042, len(data))
        ptr = k32.GlobalLock(h)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(13, h)                  # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


class HotstringsApi:
    """The Hotstrings manager's host (was src/ui/hotstrings_window.ahk)."""

    def __init__(self) -> None:
        self._page = HSP.HotstringsPage()
        self._window = None
        self._q = ""
        self._capturing = False

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def toast(self, text: str) -> None:
        self.js("window.mma.toast(" + json.dumps(text) + ")")

    def sync(self) -> None:
        self.js("window.mma.sync(" + json.dumps(self._page.state(self._q)) + ")")

    def alert(self, text: str) -> None:
        self.js("alert(" + json.dumps(text) + ")")

    def post(self, m):
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd = m.get("cmd", "")
            if cmd == "jserror":
                log.warn(f"page error: {m.get('msg', '')}")
                return
            i = m.get("i", -1)
            P = self._page
            if isinstance(i, int) and i >= 0 and i >= len(P.records):
                self.toast("The list changed \u2014 press Rescan")
                return
            if cmd == "ready":
                self.sync()
            elif cmd == "query":
                self._q = m.get("q", "")
                self.sync()
            elif cmd == "sort":
                P.set_sort(int(m.get("n", 1)))
                self.sync()
            elif cmd == "font":
                P.set_font(int(m.get("size", 11)))
                self.sync()
            elif cmd == "rescan":
                P.rescan()
                self.sync()
                self.toast("Rescanned")
            elif cmd == "copy":
                set_clipboard(P.rec(i)["trigger"])
                self.toast("Copied  " + P.rec(i)["trigger"])
            elif cmd == "open":
                path, line = P.path(i), P.rec(i)["line"]
                try:
                    subprocess.Popen(f'cmd /c code -g "{path}":{line}', creationflags=0x08000000)
                except OSError:
                    subprocess.Popen(["notepad.exe", str(path)])
            elif cmd == "pin":
                self.toast(P.toggle_pin(i))
                self.sync()
            elif cmd == "delete":
                if self._window.create_confirmation_dialog("Delete hotstring", P.delete_prompt(i)):
                    try:
                        self.toast(P.delete(i))
                    except RuntimeError as e:
                        self.alert(str(e))
                    self.sync()
            elif cmd == "edit":
                self.js("window.mma.openEditor(" + json.dumps(P.editor_data(i)) + ")")
            elif cmd == "parseSource":
                src = m.get("source", "")
                steps = [{"fn": s["fn"], "text": s["text"], "ms": s["ms"]} for s in HSP.HI.steps_from_body(src)]
                self.js(f"window.mma.parsed({json.dumps(steps)}, {'true' if HSP.HI.body_is_plain(src) else 'false'})")
            elif cmd == "renderSteps":
                self.js("window.mma.source(" + json.dumps(P.render_steps(m.get("steps", []))) + ")")
            elif cmd == "saveEdit":
                body = P.render_steps(m.get("steps", [])) if m.get("tab") == "steps" else m.get("source", "")
                try:
                    msg = P.save_edit(i, m.get("trigger", ""), bool(m.get("wild")), m.get("file", ""), body)
                except ValueError as e:
                    self.alert(str(e))
                    return
                self.js("window.mma.closeModals()")
                self.sync()
                self.toast(msg)
            elif cmd == "overload":
                self.js("window.mma.openOverload(" + json.dumps(P.overload_data(i)) + ")")
            elif cmd == "saveOverload":
                try:
                    msg = P.save_overload(i, m.get("pick", "ask"), m.get("variants", []))
                except ValueError as e:
                    self.alert(str(e))
                    return
                self.js("window.mma.closeModals()")
                self.sync()
                self.toast(msg)
            elif cmd == "removeOverload":
                msg = P.remove_overload(i)
                self.js("window.mma.closeModals()")
                self.sync()
                self.toast(msg)
            elif cmd == "hotkey" and not self._capturing:
                why = P.key_check(i)
                if why:
                    self.alert(why)
                    return
                self._capturing = True
                self.js("window.mma.capture(" + json.dumps({"on": 1, "label": "Press a key for  " + P.rec(i)["trigger"]}) + ")")
                threading.Thread(target=self._capture, args=(i,), daemon=True).start()
            elif cmd == "add":
                if not TP.ask_main_msg(0x8011):
                    self.alert("The Add hotstring window is opened by MMA's main window, and that is not running."
                               "\n\nStart MMA, then press this again.")
            elif cmd == "scripts":
                self.js("window.mma.scripts(" + json.dumps(P.scripts()) + ")")
            elif cmd == "scriptRestart":
                rel = m.get("rel", "")
                if rel in P.files():
                    HSP.D.restart_script(HSP.HI.HSI_DIR / rel)
                    time.sleep(0.6)
                    self.js("window.mma.scripts(" + json.dumps(P.scripts()) + ")")
        except Exception as e:
            log.warn(f"hotstrings: handling {m!r:.80} failed: {type(e).__name__}: {e}")
            self.toast(f"Error: {e}")

    def _capture(self, i: int) -> None:
        import settings_page as sp
        key = "<cancel>"
        try:
            key = keygrab.grab(on_prompt=lambda t: self.js("window.mma.prompt(" + json.dumps(t) + ")"),
                               suspend=lambda on: sp.broadcast(HP.HK_MSG_SUSPEND, on))
        except Exception as e:
            log.warn(f"hotstrings: the key capture failed: {type(e).__name__}: {e}")
        finally:
            self._capturing = False
            self.js("window.mma.capture(" + json.dumps({"on": 0}) + ")")
        try:
            msg = self._page.apply_key(i, key, sp.broadcast)
        except ValueError as e:
            self.alert(str(e))
            return
        if msg:
            self.sync()
            self.alert(msg)


class ActivityApi:
    """The Activity chart's host (was src/ui/activity_window.ahk). The page asks for
    `ready`, `focus` (a day) and `range` (7/30/90); every answer is the whole report."""

    def __init__(self) -> None:
        self._page = AP.ActivityPage()
        self._window = None

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def _send(self) -> None:
        t0 = time.time()
        payload = json.dumps(self._page.payload())
        self.js("window.mma.load(" + payload + ")")
        log(f"activity: sent {len(payload)} chars for {self._page.focus} / {self._page.days}d"
            f" in {int((time.time() - t0) * 1000)}ms")

    def post(self, m):
        cmd = "?"
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd = m.get("cmd", "")
            if cmd == "jserror":
                log.warn(f"page error: {m.get('msg', '')}")
            elif cmd == "ready":
                dark = AP.theme_dark()
                if dark is not None:      # classic: the page follows Windows itself
                    self.js(f"window.mma.theme({'true' if dark else 'false'})")
                self._send()
            elif cmd == "focus":
                if self._page.set_focus(m.get("day")):
                    self._send()
                else:
                    log(f"activity: the page asked for a day that is not a date: {m.get('day')!r}")
            elif cmd == "range":
                if self._page.set_range(m.get("days")):
                    self._send()
                else:
                    log(f"activity: the page asked for a range it does not offer: {m.get('days')!r}")
            else:
                log(f"activity: unknown command {cmd!r}")
        except Exception as e:                # one bad message must not kill the window
            log.warn(f"activity: {cmd} failed: {e!r}")


class CalcApi:
    """The payout calculator's host (was src/ui/payout_calc.ahk). The page sends each
    keystroke; calc_page.py does the arithmetic. The live rate is fetched in the
    background once per open, and the saved one is used until it arrives."""

    def __init__(self) -> None:
        self._page = CP.CalcPage()
        self._window = None

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def sync(self) -> None:
        self.js("window.mma.sync(" + json.dumps(self._page.state()) + ")")

    def _fetch(self) -> None:
        try:
            rate, day = CP.fetch_rate()
            self._page.got_rate(rate, day)
            log(f"calc: USD→EUR {rate} ({day})")
        except Exception as e:
            self._page.fetch_failed()
            log.warn(f"calc: could not fetch the USD→EUR rate ({e!r}) — using {self._page.rate}")
        self.sync()

    def post(self, m):
        cmd = "?"
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd = m.get("cmd", "")
            if cmd == "jserror":
                log.warn(f"page error: {m.get('msg', '')}")
            elif cmd == "ready":
                self._page.fetching()
                self.sync()
                threading.Thread(target=self._fetch, daemon=True).start()
            elif cmd == "input":
                self._page.text = str(m.get("text", ""))
                self.sync()
            elif cmd == "copy":
                v = self._page.state()["copy"]
                if v:
                    set_clipboard(v)
                    self.js("window.mma.toast(" + json.dumps("Copied " + v) + ")")
            elif cmd == "close":
                self._window.destroy()
        except Exception as e:
            log.warn(f"calc: {cmd} failed: {e!r}")


class ChatSimApi:
    """The chat simulator's host (was src/ui/chat_window.ahk). Edits are written to
    masses.json when the page asks (it debounces), on a pick, on reload and on close."""

    def __init__(self) -> None:
        self._page = CSP.ChatSimPage()
        self._window = None

    def js(self, code: str) -> None:
        if self._window is not None:
            self._window.evaluate_js(code)

    def _call(self, fn: str, data) -> None:
        self.js(f"window.mma.{fn}(" + json.dumps(data) + ")")

    def toast(self, text: str) -> None:
        self._call("toast", text)

    def _save_mass(self) -> bool:
        if not self._page.dirty:
            return True
        try:
            self._page.save_mass()
        except OSError as e:
            log.warn(f"chatsim: could not write masses.json — the edits are NOT on disk: {e}")
            self.toast("could not write masses.json — your edit is not saved")
            return False
        import settings_page as sp
        n = sp.broadcast(CSP.MSG_MASSES_CHANGED)     # the engine re-reads on the next key press
        log(f"chatsim: saved {self._page.model}/{self._page.slot}; told {n} MMA script(s)")
        return True

    def _warn_unreadable(self) -> None:
        if self._page.error:
            log.warn("chatsim: " + self._page.error)
            self.js("alert(" + json.dumps(self._page.error + "\n\nThe simulator will not save over it."
                                          " Fix that file, then press Reload.") + ")")

    def post(self, m):
        cmd = "?"
        try:
            if isinstance(m, str):
                m = json.loads(m)
            cmd = m.get("cmd", "")
            pg = self._page
            if cmd in ("jserror", "pageerror"):
                log.warn(f"chatsim page error: {m.get('msg', '')} {m.get('at', '')}".rstrip())
            elif cmd == "ready":
                dark = AP.theme_dark()
                if dark is not None:
                    self.js(f"window.mma.theme({'true' if dark else 'false'})")
                pg.start()
                self._call("load", pg.state())
                self._warn_unreadable()
                log(f"chatsim: opened on {pg.model}/{pg.slot}, branch {pg.branch}")
            elif cmd == "pick":
                if not self._save_mass():
                    return
                pg.pick(m.get("model"), m.get("slot"), m.get("branch"))
                self._call("load", pg.state())
                self._warn_unreadable()
            elif cmd == "field":
                if "field" in m and "value" in m:
                    if pg.set_field(str(m["field"]), m["value"]):
                        self._call("derived", pg.derived())
                    else:
                        log(f"chatsim: the page tried to write {m['field']!r}, which is not a field of a mass")
            elif cmd == "append":
                if "slot" in m and "value" in m:
                    hit = pg.append(str(m["slot"]), str(m["value"]))
                    if hit is None:
                        self.toast("that slot is not part of this mass any more")
                    else:
                        self._call("appended", dict(pg.derived(), fields=pg.field_map()))
            elif cmd == "reply":
                if "beat" in m:
                    pg.set_reply(m["beat"], m.get("value", ""))
            elif cmd == "save":
                self._save_mass()
                pg.save_notes()
            elif cmd == "copy":
                text = pg.transcript_text()
                if not text:
                    self.toast("nothing to copy — this mass is empty")
                else:
                    set_clipboard(text)
                    self.toast("the conversation is on the clipboard")
            elif cmd == "reload":
                if self._save_mass():
                    pg.load_mass()
                    self._call("load", pg.state())
                    self._warn_unreadable()
                    self.toast("reloaded from masses.json")
            else:
                log(f"chatsim: unknown command {cmd!r}")
        except Exception as e:
            log.warn(f"chatsim: {cmd} failed: {e!r}")

    def closing(self):
        # Every edit is already written on the page's debounce; this is the one in flight.
        try:
            self._save_mass()
            self._page.save_notes()
        except Exception as e:
            log.warn(f"chatsim: saving on close failed: {e!r}")


# page name -> window title, host class, size, minimum size, extra window options
PAGES = {
    "settings":   (TITLE,               None,          (1100, 820), (760, 560), {}),
    "hotkeys":    ("MMA Hotkeys",       HotkeysApi,    (1080, 740), (880, 560), {}),
    "hotstrings": ("MMA Hotstrings",    HotstringsApi, (1240, 800), (760, 560), {}),
    "activity":   ("MMA Activity",      ActivityApi,   (1180, 800), (820, 560), {}),
    "chatsim":    ("MMA Chat simulator", ChatSimApi,   (1400, 900), (980, 640), {}),
    "calc":       ("Payout calculator", CalcApi,       (400, 330),  (400, 330),
                   {"on_top": True, "resizable": False, "background_color": "#15141c"}),
}

# pages whose file is not simply <page name>.html
PAGE_FILES = {"chatsim": "chat_sim.html"}


# ─── the window host ──────────────────────────────────────────────────────────
# One process shows every MMA window. The first `hub.pyw --page X` becomes the
# host: it opens X and listens on a named pipe. Every later `hub.pyw --page Y`
# (from the runner, AHK, or a button in another window) hands Y to the host over
# that pipe and exits, so a second window is a page load, not a new Python and a
# new Edge. The host ends when its last window closes; the next open starts one.
#
# A page asked for while it is already open is brought to the front (and Settings
# goes to the asked-for section). Nothing on screen differs from one process per
# window: same titles, sizes and pages.
#
# MMA_HUB_PIPE overrides the pipe name (tests run their own host beside MMA's).
HUB_PIPE = os.environ.get("MMA_HUB_PIPE") or r"\\.\pipe\MMA.hub"
HOST_MUTEX = "Global\\MMA.hub.host." + HUB_PIPE.rsplit("\\", 1)[-1]
HUB_AUTH = b"MMA.hub"
_HOST = None          # the Host, in the process that is the host


def _away() -> bool:
    """MMA_HUB_OFFSCREEN=1: tests open windows off-screen and unfocused."""
    return os.environ.get("MMA_HUB_OFFSCREEN") == "1"


def _bring_forward(title: str) -> None:
    u32 = ctypes.windll.user32
    h = u32.FindWindowW(None, title)
    if h:
        u32.ShowWindow(h, 9)                       # SW_RESTORE
        if not _away():
            u32.SetForegroundWindow(h)


class Host:
    def __init__(self) -> None:
        self.windows: dict[str, object] = {}       # page name -> its Api
        self.lock = threading.Lock()
        self.ending = False                        # last window gone: refuse new ones
        self.listener = None

    def show(self, page_name: str, section: str = "") -> str:
        if page_name not in PAGES:
            return f"err unknown page {page_name!r}"
        if not _away():                            # tests are not use
            import usage
            usage.note("window", page_name, "hub.pyw")
        title, api_class, (w, h), min_size, extra = PAGES[page_name]
        with self.lock:
            if self.ending:
                return "err ending"                # the asker starts a new host
            api = self.windows.get(page_name)
            if api is not None:
                _bring_forward(title)
                if section and page_name == "settings":
                    end = section.endswith("!")
                    api.js(f"window.mma.go({json.dumps(section.rstrip('!'))}, {'true' if end else 'false'})")
                log.verb("host", f"{page_name} is already open: brought forward")
                return "ok"
            import webview
            page = PAGE.with_name(PAGE_FILES.get(page_name, f"{page_name}.html"))
            api = api_class() if api_class else Api(section)
            html = page.read_text(encoding="utf-8-sig")
            if PAGE_POST not in html:
                log.fail("host", f"{page.name} no longer has the post() this window replaces")
                return "err page has no post()"
            html = html.replace(PAGE_POST, SHIM_POST, 1)
            html = html.replace("<head>", "<head>" + ERR_HOOK, 1)
            away = _away()
            api._window = webview.create_window(title, html=html, js_api=api, width=w, height=h,
                                               x=-4000 if away else None, y=0 if away else None,
                                               focus=not away, min_size=min_size,
                                               **{"background_color": "#121316", **extra})
            if hasattr(api, "closing"):
                api._window.events.closing += api.closing
            api._window.events.closed += lambda p=page_name: self.forget(p)
            self.windows[page_name] = api
        log(f"{page_name.capitalize()} opened")
        return "ok"

    def forget(self, page_name: str) -> None:
        with self.lock:
            self.windows.pop(page_name, None)
            if not self.windows:
                # The GUI loop ends now; a window created after this would never
                # show. Stop taking requests so the next asker becomes the host.
                self.ending = True
                try:
                    self.listener.close()
                except Exception:
                    pass
        log.verb("host", f"{page_name} closed")

    def serve(self, listener) -> None:
        """Answer `("open", page, section)` from other hub.pyw processes."""
        while True:
            try:
                conn = listener.accept()
            except Exception:
                return                             # the listener was closed: host is ending
            try:
                msg = conn.recv()
                if isinstance(msg, tuple) and len(msg) == 3 and msg[0] == "open":
                    conn.send(self.show(str(msg[1]), str(msg[2] or "")))
                else:
                    conn.send("err bad request")
            except Exception as e:
                log.warn("host", f"a request failed: {type(e).__name__}: {e}")
            finally:
                try:
                    conn.close()
                except Exception:
                    pass


def open_page(page_name: str, section: str = "") -> None:
    """Open an MMA window from inside a window: in this host if we are one,
    otherwise through a new hub.pyw (which finds the host)."""
    if _HOST is not None:
        _HOST.show(page_name, section)
        return
    args = [sys.executable, str(Path(__file__)), "--page", page_name]
    if section:
        args += ["--section", section]
    subprocess.Popen(args, cwd=str(UD.MMA_ROOT))


def ask_host(page_name: str, section: str) -> str | None:
    """Hand a page to a running host. Its reply, or None when no host answered."""
    from multiprocessing.connection import Client
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY: let the host come forward
    except Exception:
        pass
    try:
        conn = Client(HUB_PIPE, family="AF_PIPE", authkey=HUB_AUTH)
    except (OSError, EOFError):
        return None
    try:
        conn.send(("open", page_name, section))
        return conn.recv()
    except (OSError, EOFError):
        return None
    finally:
        conn.close()


def main() -> int:
    global _HOST
    page_name = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv[:-1] else "settings"
    if page_name not in PAGES:
        raise SystemExit(f"unknown page {page_name!r}; one of: {', '.join(PAGES)}")
    section = ""
    if "--section" in sys.argv:
        i = sys.argv.index("--section")
        section = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""

    reply = ask_host(page_name, section)
    if reply is not None and reply != "err ending":
        return 0 if reply == "ok" else 1

    # No host answered: become it. The mutex settles two first opens at once;
    # the loser waits for the winner's pipe (or for it to end) and asks again.
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    mutex = k32.CreateMutexW(None, True, HOST_MUTEX)
    if k32.GetLastError() == 183:                  # ERROR_ALREADY_EXISTS: not ours yet
        for _ in range(100):
            reply = ask_host(page_name, section)
            if reply is not None and reply != "err ending":
                return 0 if reply == "ok" else 1
            if k32.WaitForSingleObject(mutex, 100) in (0, 0x80):   # the old host ended
                break
        else:
            log.fail("host", f"no window host answered and none ended in 10 s; {page_name} not opened")
            return 1

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    import webview
    from multiprocessing.connection import Listener
    _HOST = Host()
    listener = _HOST.listener = Listener(HUB_PIPE, family="AF_PIPE", authkey=HUB_AUTH)
    threading.Thread(target=_HOST.serve, args=(listener,), daemon=True, name="hub-pipe").start()
    log.boot("host", f"window host up on {HUB_PIPE}")
    if _HOST.show(page_name, section) != "ok":
        return 1
    store = UD.CACHE / "hub" / "webview"
    store.mkdir(parents=True, exist_ok=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(store))
    try:
        listener.close()
    except Exception:
        pass
    log.exit("host", "last window closed: window host ends")
    return 0


if __name__ == "__main__":
    sys.exit(main())

