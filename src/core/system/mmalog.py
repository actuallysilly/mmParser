"""
mmalog.py — the one Python logger. Replaces the thirteen home-made log()
functions (one per program, each with its own line shape and no levels).

Every line has the AHK logger's shape (src/core/hotkeys_and_sending/shared/log.ahk), so a Python file and
mma.log read the same and merge into one timeline by sorting on the first column:

    2026-11-30 10:02:07.334  INFO  screenmap.pyw        4560    map.read                the message
    when, to the ms          level program              pid     area.what               message

Use:
    import mmalog
    log = mmalog.get("screenmap")          # -> debuglogs\\screenmap.log
    log("plain line")                       # INFO, tagged with the program name
    log.info("map.read", "found 2 windows") # tag first, then the message
    log.warn(...), log.fail(...), log.bail(...), log.ok(...), log.verb(...), log.devl(...)
    mmalog.crash_hook(log)                  # uncaught exceptions -> FAIL + traceback

Levels are AHK's: FAIL WARN BAIL INFO DONE VERB DEVL BOOT EXIT.
Switches are AHK's too, from settings.cfg [Debug], re-read every 1.5 s:
    Logging=0     only FAIL lines are written
    MaxLogging=0  VERB lines are dropped (the default)

Three rules the old functions did not have:
  * every file is capped (2 MB, then it becomes <name>.log.1 and starts again);
  * the same line repeated is written once, then "repeated N×" when it changes
    (or every 10 minutes while it keeps repeating), so spam cannot bury events;
  * error_log.txt only gets crashes: crash_hook writes the traceback there and a
    FAIL line in the program's own log.

Built on Python's standard logging: get() returns a wrapper around
logging.getLogger("mma.<program>"), and the levels are registered with it.
The handler opens, appends and closes per line (as log.ahk does), so several
processes can share a file and rotation never fights an open handle.
"""
from __future__ import annotations

import atexit
import ctypes
import logging
import os
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOGS = Path(os.environ["MMA_LOG_DIR"]) if os.environ.get("MMA_LOG_DIR") else ROOT / "userdata" / "debuglogs"   # tests: a temp folder
ERROR_LOG = LOGS / "error_log.txt"
MAX_BYTES = 2 * 1024 * 1024
REPEAT_SUMMARY_S = 600
SETTINGS_TTL_S = 1.5

# AHK's levels, slotted into logging's scale so filters and isEnabledFor work.
FAIL, WARN, BAIL, DONE, INFO, BOOT, EXIT, VERB, DEVL = 40, 30, 24, 23, 20, 21, 22, 15, 12
for _n, _v in (("FAIL", FAIL), ("WARN", WARN), ("BAIL", BAIL), ("DONE", DONE), ("INFO", INFO),
               ("BOOT", BOOT), ("EXIT", EXIT), ("VERB", VERB), ("DEVL", DEVL)):
    logging.addLevelName(_v, _n)


def _settings_file() -> Path:
    new = ROOT / "userdata" / "config" / "settings.cfg"
    old = ROOT / "userdata" / "mass_gui.cfg"
    return new if new.exists() or not old.exists() else old


_sw = {"at": 0.0, "on": True, "max": False}
_sw_lock = threading.Lock()


def _ini(section: str, key: str, default: str) -> str:
    try:
        buf = ctypes.create_unicode_buffer(64)
        ctypes.windll.kernel32.GetPrivateProfileStringW(section, key, default, buf, 64,
                                                        str(_settings_file()))
        return buf.value.strip()
    except Exception:
        return default


def switches() -> tuple[bool, bool]:
    """(Logging on, MaxLogging on), as log.ahk reads them."""
    with _sw_lock:
        if time.monotonic() - _sw["at"] > SETTINGS_TTL_S:
            _sw["on"] = _ini("Debug", "Logging", "1") != "0"
            _sw["max"] = _ini("Debug", "MaxLogging", "0") == "1"
            _sw["at"] = time.monotonic()
        return _sw["on"], _sw["max"]


def _pad(s, n: int) -> str:
    s = str(s)
    return s[:n] if len(s) > n else s.ljust(n)


def _flat(s, limit: int = 700) -> str:
    s = str(s).replace("\r\n", " ¶ ").replace("\n", " ¶ ").replace("\r", " ¶ ").replace("\t", "  ")
    return s if len(s) <= limit else s[:limit] + f" …[+{len(s) - limit} chars]"


def stamp(t: float | None = None) -> str:
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"


def line(level: str, program: str, tag: str, msg, t: float | None = None) -> str:
    """One line in log.ahk's shape."""
    return (stamp(t) + "  " + _pad(level, 4) + "  " + _pad(program, 20) + " " + _pad(os.getpid(), 6)
            + "  " + _pad(tag, 22) + "  " + _flat(msg))


def append(path: Path, text: str) -> bool:
    """Append, rotating at MAX_BYTES; three tries, as log.ahk's _LOG_Append."""
    for _ in range(3):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if path.stat().st_size > MAX_BYTES:
                    os.replace(path, path.with_name(path.name + ".1"))
            except FileNotFoundError:
                pass
            except OSError:
                pass                      # another process is rotating it right now
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(text if text.endswith("\n") else text + "\n")
            return True
        except OSError:
            time.sleep(0.008)
    return False


class _Handler(logging.Handler):
    """Formats in the AHK shape, collapses repeats, appends to one file."""

    def __init__(self, path: Path, program: str) -> None:
        super().__init__()
        self.path, self.program = path, program
        self._last = None            # (levelname, tag, msg)
        self._repeats = 0
        self._first_repeat = 0.0
        self._last_t = 0.0
        self._io = threading.Lock()
        atexit.register(self.flush_repeats)

    def _summary(self) -> str | None:
        if not self._repeats:
            return None
        lv, tag, _ = self._last
        s = line(lv, self.program, tag,
                 f"(the line above repeated {self._repeats}× more, last at "
                 f"{time.strftime('%H:%M:%S', time.localtime(self._last_t))})", self._last_t)
        self._repeats = 0
        return s

    def flush_repeats(self) -> None:
        with self._io:
            s = self._summary()
            if s:
                append(self.path, s)

    def emit(self, rec: logging.LogRecord) -> None:
        try:
            tag = getattr(rec, "tag", "") or self.program.rsplit(".", 1)[0]
            msg = rec.getMessage()
            if rec.exc_info:
                msg += " — " + "".join(traceback.format_exception_only(*rec.exc_info[:2])).strip()
            key = (rec.levelname, tag, msg)
            with self._io:
                now = rec.created
                if key == self._last:
                    if not self._repeats:
                        self._first_repeat = now
                    self._repeats += 1
                    self._last_t = now
                    if now - self._first_repeat < REPEAT_SUMMARY_S:
                        return
                    out = [self._summary()]
                else:
                    out = [self._summary(), line(rec.levelname, self.program, tag, msg, now)]
                    self._last = key
                append(self.path, "\n".join(s for s in out if s))
        except Exception:
            pass


class Log:
    """What get() returns: log(msg) for INFO, or log.<level>(tag, msg)."""

    def __init__(self, name: str, program: str, path: Path) -> None:
        self.program = program
        self.path = path
        self.logger = logging.getLogger("mma." + name)       # one logger per FILE
        self.logger.setLevel(1)
        self.logger.propagate = False
        if not any(isinstance(h, _Handler) for h in self.logger.handlers):
            self.logger.addHandler(_Handler(path, program))

    def _emit(self, level: int, tag_or_msg, msg=None, exc: bool = False) -> None:
        on, mx = switches()
        if (not on and level < FAIL) or (level == VERB and not mx):
            return
        tag, text = ("", tag_or_msg) if msg is None else (tag_or_msg, msg)
        self.logger.log(level, "%s", text, extra={"tag": tag}, exc_info=exc)

    def __call__(self, msg) -> None:
        self._emit(INFO, msg)

    def info(self, tag, msg=None): self._emit(INFO, tag, msg)
    def warn(self, tag, msg=None): self._emit(WARN, tag, msg)
    def fail(self, tag, msg=None, exc: bool = False): self._emit(FAIL, tag, msg, exc)
    def bail(self, tag, msg=None): self._emit(BAIL, tag, msg)
    def ok(self, tag, msg=None): self._emit(DONE, tag, msg)
    def verb(self, tag, msg=None): self._emit(VERB, tag, msg)
    def devl(self, tag, msg=None): self._emit(DEVL, tag, msg)
    def boot(self, tag, msg=None): self._emit(BOOT, tag, msg)
    def exit(self, tag, msg=None): self._emit(EXIT, tag, msg)

    def flush(self) -> None:
        for h in self.logger.handlers:
            if isinstance(h, _Handler):
                h.flush_repeats()


_STD_LEVELS = {logging.CRITICAL: "FAIL", logging.ERROR: "FAIL", logging.WARNING: "WARN",
               logging.INFO: "INFO", logging.DEBUG: "VERB"}


class Formatter(logging.Formatter):
    """For code that keeps Python's own logging and handlers (the runner): the same
    line shape, with the logger's name as the area and its levels mapped to AHK's."""

    def __init__(self, program: str) -> None:
        super().__init__()
        self.program = program

    def format(self, rec: logging.LogRecord) -> str:
        lv = _STD_LEVELS.get(rec.levelno) or logging.getLevelName(rec.levelno)
        msg = rec.getMessage()
        if rec.exc_info:
            msg += " ¶ " + "".join(traceback.format_exception(*rec.exc_info)).strip()
        return line(lv, self.program, getattr(rec, "tag", "") or rec.name, msg, rec.created)


_logs: dict[str, Log] = {}


def get(name: str, program: str | None = None, file: str | None = None) -> Log:
    """The logger for one program. `name` picks the file (debuglogs\\<name>.log);
    `program` is the program column (default: the running script's file name)."""
    if name not in _logs:
        prog = program or (Path(sys.argv[0]).name if sys.argv and sys.argv[0] else name)
        _logs[name] = Log(name, prog, LOGS / (file or f"{name}.log"))
    return _logs[name]


def crash(log: Log, where: str, exc: BaseException) -> None:
    """A crash: the traceback to error_log.txt, a FAIL line in the program's log."""
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    append(ERROR_LOG, f"=== {stamp()}  {log.program}  pid {os.getpid()}  {where}\n{tb}")
    log.fail("crash", f"{where}: {type(exc).__name__}: {exc} (traceback in error_log.txt)")


def crash_hook(log: Log) -> None:
    """Send every uncaught exception, main thread or not, through crash()."""
    prev = sys.excepthook

    def _main(t, e, tb):
        if not issubclass(t, KeyboardInterrupt):
            crash(log, "uncaught", e)
        try:
            prev(t, e, tb)
        except Exception:
            pass

    def _thread(a):
        if a.exc_type is not SystemExit:
            crash(log, f"thread {a.thread.name if a.thread else '?'}", a.exc_value)

    sys.excepthook = _main
    threading.excepthook = _thread
