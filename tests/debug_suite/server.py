"""
debugsuite/server.py — the data behind the Debug Suite window (127.0.0.1 only).

    GET  /                     the page (index.html)
    GET  /api/status           processes (CPU, memory, uptime), Screen Map windows,
                               the active-model file + stale-tab guard, restarts
    GET  /api/logs             the log files there are
    GET  /api/log?f=&n=&q=&lv= the end of one log, filtered
    GET  /api/timeline?h=&q=&p=&lv=&until=
                               every log merged by time, filtered, + a 48-bar strip
    GET  /api/shot?hwnd=       a capture of that Infloww window with Screen Map's
                               regions drawn on it (JPEG)
    GET  /api/usage?days=      src/core/system/usage_report.py's output
    POST /api/launch {tool}    start a runner tool (chatview, ghost, ...)
    POST /api/test {id}        run one self-test, return its output and verdict

Only reads, except launching a tool you clicked and running a test you clicked.
The tests offered are the ones that do NOT touch live settings.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system", "src/core/screen_reading/window_capture",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[2] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import configparser
import io
import json
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
LOGS = ROOT / "userdata" / "debuglogs"
USERDATA = UD.USERDATA
AHK = Path(r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe")
sys.path.insert(0, str(ROOT / "src" / "core" / "screen_reading" / "window_capture"))
sys.path.insert(0, str(ROOT / "src" / "tools"))

import psutil                                      # noqa: E402

# ------------------------------------------------------------------ processes --
_procs: dict[int, psutil.Process] = {}             # kept so cpu_percent has a baseline
_lock = threading.Lock()


def _label(p: psutil.Process) -> str | None:
    """A readable name for an MMA (or AI) process, or None if it is not ours."""
    try:
        name = p.name()
        if name.lower() in ("ollama.exe", "llama-server.exe", "ollama app.exe"):
            return "AI: " + name.replace(".exe", "")
        cmd = " ".join(p.cmdline())
    except (psutil.Error, OSError):
        return None
    if not re.match(r"(?i)^(autohotkey(64|32)?|pythonw?|python3?\d*)\.exe$", name):
        return None                                 # e.g. a browser showing an MMA page
    if str(ROOT).lower() not in cmd.lower():
        return None                                 # not MMA (AutoHotkeyUX launcher excluded above)
    m = re.findall(r"[\w.-]+\.(?:ahk|pyw|py)", cmd)
    scripts = [s for s in m if s.lower() not in ("runner.pyw",)] or m
    label = scripts[-1] if scripts else name
    if "--child" in cmd and "runner.pyw" in cmd:
        label = scripts[-1] if scripts else "runner child"
    elif label == "runner.pyw" or (m and m[-1] == "runner.pyw"):
        label = "runner.pyw"
    return label


def processes() -> list[dict]:
    out = []
    with _lock:
        seen = set()
        for p in psutil.process_iter(["pid"]):
            pid = p.info["pid"]
            seen.add(pid)
            if pid not in _procs:
                lab = _label(p)
                if lab is None:
                    continue
                p._mma_label = lab
                p.cpu_percent(None)                 # baseline; real number next poll
                _procs[pid] = p
        for pid in list(_procs):
            if pid not in seen:
                _procs.pop(pid)
        n = psutil.cpu_count() or 1
        for pid, p in _procs.items():
            try:
                with p.oneshot():
                    out.append({"pid": pid, "name": p._mma_label,
                                "cpu": round(p.cpu_percent(None) / n, 1),
                                "mem": round(p.memory_info().rss / 2**20),
                                "up": int(time.time() - p.create_time())})
            except psutil.Error:
                pass
    out.sort(key=lambda r: (-r["cpu"], r["name"]))
    return out


# ------------------------------------------------------------- screen map --
def _read_ini_any(path: Path) -> dict:
    if not path.exists():
        return {}
    raw = path.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cp.read_string(raw.decode(enc, errors="replace"))
    except Exception:
        return {}
    return {s: dict(cp[s]) for s in cp.sections()}


def guard(check: str) -> dict:
    """Is the lit tab still where Screen Map read the name? (the stale-name guard)"""
    if not check:
        return {"state": "no check written", "ok": None}
    import wincap
    bad = 0
    pts = 0
    for part in check.split(";"):
        try:
            x, y, c = part.split(",")
            px = wincap.grab_screen(int(x), int(y), 1, 1)
        except Exception:
            continue
        if px is None:
            continue
        pts += 1
        want = int(c, 16)
        got = px[0, 0]
        if (abs(int(got[0]) - (want >> 16 & 255)) > 18 or abs(int(got[1]) - (want >> 8 & 255)) > 18
                or abs(int(got[2]) - (want & 255)) > 18):
            bad += 1
    if not pts:
        return {"state": "could not read the screen", "ok": None}
    return {"state": "lit tab matches the name" if not bad else
            f"STALE: {bad}/{pts} tab pixels changed (keys would refuse)", "ok": not bad}


def screenmap() -> dict:
    try:
        doc = json.loads((UD.LAYOUT_MAP).read_text(encoding="utf-8"))
    except Exception:
        doc = {}
    wins = []
    for w in doc.get("windows", []):
        wins.append({k: w.get(k) for k in ("hwnd", "kind", "status", "reason", "model",
                                            "model_status", "scale", "rect", "fan", "tabs")}
                    | {"focus": w.get("hwnd") == doc.get("focus_hwnd")})
    det = _read_ini_any(UD.DETECTOR).get("detector", {})
    upd = doc.get("updated") or 0
    return {"windows": wins, "updated_ago": round(time.time() - upd, 1) if upd else None,
            "detector": det, "guard": guard(det.get("check", ""))}


def restarts() -> list[dict]:
    """'starting ...' lines per process in mma.log over the last hour: a number
    that keeps growing is a crash or restart loop (the PC-wheeze bug)."""
    f = LOGS / "mma.log"
    if not f.exists():
        return []
    with open(f, "rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - 3_000_000))
        text = fh.read().decode("utf-8", errors="replace")
    since = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    c = Counter()
    for line in text.splitlines():
        if line[:19] < since:
            continue
        parts = re.split(r"\s{2,}", line.strip())
        if len(parts) >= 6 and parts[4].startswith("proc.") and parts[5].startswith("starting"):
            c[parts[4]] += 1
        elif len(parts) >= 6 and parts[4] == "proc.watchdog" and "found down" in parts[5]:
            c["watchdog: found down"] += 1
    return [{"what": k, "count": v} for k, v in c.most_common()]


def status() -> dict:
    sys.path.insert(0, str(ROOT / "src" / "core" / "system"))
    import mmaprofile
    return {"time": datetime.now().strftime("%H:%M:%S"), "processes": processes(),
            "profile": mmaprofile.active(), "profiles": mmaprofile.profiles(),
            "screenmap": screenmap(), "restarts": restarts(),
            "cpu_total": psutil.cpu_percent(None)}


# -------------------------------------------------------------------- logs --
def log_files() -> list[dict]:
    files = [p for p in LOGS.glob("*.log")] + [p for p in LOGS.glob("*.log.1")] + \
            [p for p in LOGS.glob("*.txt")] + \
            [p for p in (LOGS / "runner").glob("*.log")]
    out = [{"id": str(p.relative_to(LOGS)).replace("\\", "/"), "size": p.stat().st_size,
            "mtime": p.stat().st_mtime} for p in files if p.is_file()]
    out.sort(key=lambda r: -r["mtime"])
    return out


LEVEL_RX = re.compile(r"^\S+ \S+\s+(INFO|VERB|WARN|FAIL|ERROR|BAIL|DONE|DEVL|BOOT|EXIT|DEBUG)\s")


def read_log(fid: str, n: int, q: str, lv: str) -> dict:
    allowed = {f["id"] for f in log_files()}
    if fid not in allowed:
        return {"error": "unknown log"}
    p = LOGS / fid
    with open(p, "rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - 4_000_000))
        lines = fh.read().decode("utf-8", errors="replace").splitlines()
    ql = q.lower()
    out = []
    for line in reversed(lines):
        if ql and ql not in line.lower():
            continue
        m = LEVEL_RX.match(line)
        level = m.group(1) if m else ""
        if lv == "problems" and level not in ("WARN", "FAIL", "ERROR", "BAIL") and \
                not re.search(r"error|traceback|exception|failed", line, re.I):
            continue
        if lv == "noverb" and level == "VERB":
            continue
        out.append({"t": line, "lv": level})
        if len(out) >= n:
            break
    return {"lines": out, "size": size}


# --------------------------------------------------------------- timeline --
# Every log in debuglogs\ merged into one list by time (Silly said yes to the
# mockup, 2026-11-30). Lines in mma.log's shape (every log, once the work-copy
# logger is in) are read column by column; the older Python shapes still in the
# files are read as well as they can be, with the file's name as the program.
# Lines with no time of their own (tracebacks) join the line above them.
AHK_RX = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.(\d{3}))?\s{2}(\w{4})\s{2}(\S+)\s+(\d+)\s+(\S+)\s+(.*)$")
STD_RX = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) \[([^\]]+)\] (\w+) (.*)$")       # old runner.log
RUN_RX = re.compile(r"^=== (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) start")                  # runner\<program>.log
OLD_RX = re.compile(r"^\[?(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:[.,](\d{3}))?\]?\s+(?:\[([^\]]+)\]\s+)?(.*)$")
STD_LV = {"ERROR": "FAIL", "CRITICAL": "FAIL", "WARNING": "WARN", "INFO": "INFO", "DEBUG": "VERB"}
_tl_cache: dict[str, tuple] = {}


def _guess_level(msg: str) -> str:
    if re.search(r"traceback|exception|crash|\bError\b", msg, re.I):
        return "FAIL"
    if re.search(r"fail|could not|couldn't|^! |warn", msg, re.I):
        return "WARN"
    return "INFO"


def _parse_log(path: Path, fid: str) -> list[dict]:
    st = path.stat()
    hit = _tl_cache.get(fid)
    if hit and hit[0] == (st.st_size, st.st_mtime):
        return hit[1]
    with open(path, "rb") as fh:
        fh.seek(max(0, st.st_size - 6_000_000))
        lines = fh.read().decode("utf-8", errors="replace").lstrip("\ufeff").splitlines()
    prog_default = Path(fid).stem + (".log" if fid.startswith("runner/") else "")
    recs: list[dict] = []
    for ln in lines:
        if not ln.strip():
            continue
        m = AHK_RX.match(ln)
        if m:
            t, ms, lv, prog, pid, tag, msg = m.groups()
            recs.append({"t": t + "." + (ms or "000"), "lv": lv, "p": prog, "tag": tag, "m": msg, "f": fid})
            continue
        m = RUN_RX.match(ln)
        if m:                                 # one run of a program; what it printed follows
            recs.append({"t": m.group(1) + ".000", "lv": "INFO", "p": prog_default, "tag": "output",
                         "m": "run started; anything it printed follows", "f": fid})
            continue
        m = STD_RX.match(ln)
        if m:
            t, ms, name, lv, msg = m.groups()
            recs.append({"t": t + "." + ms, "lv": STD_LV.get(lv, lv[:4]), "p": "runner.pyw", "tag": name, "m": msg, "f": fid})
            continue
        m = OLD_RX.match(ln)
        if m:
            t, ms, tag, msg = m.groups()
            if fid == "error_log.txt" and tag and tag.endswith(".ahk"):
                continue                      # LOGE's mirror: the same line is in mma.log
            recs.append({"t": t + "." + (ms or "000"), "lv": _guess_level(msg), "p": tag or prog_default,
                         "tag": prog_default if tag else "", "m": msg, "f": fid})
            continue
        if recs:                              # a traceback line: belongs to the line above
            r = recs[-1]
            if len(r["m"]) < 4000:
                r["m"] += " ¶ " + ln.strip()
            if "Traceback" in ln:
                r["lv"] = "FAIL"
    _tl_cache[fid] = ((st.st_size, st.st_mtime), recs)
    return recs


def timeline(hours: float, q: str, progs: str, levels: str, limit: int, until: str = "") -> dict:
    """Every log merged by time: the last `hours` (0 = all that the files hold),
    filtered by program, level and words; plus a 48-bar strip of lines over time."""
    allrecs: list[dict] = []
    for f in log_files():
        if f["id"] == "AHK_engine.log":
            continue                          # the syntax checker's notes, not a timeline
        try:
            allrecs += _parse_log(LOGS / f["id"], f["id"])
        except OSError:
            continue
    allrecs.sort(key=lambda r: r["t"])
    if not allrecs:
        return {"rows": [], "programs": [], "strip": [], "from": "", "to": "", "total": 0}
    import datetime as dt
    end = dt.datetime.strptime(allrecs[-1]["t"][:19], "%Y-%m-%d %H:%M:%S")
    if until:
        end = min(end, dt.datetime.strptime(until[:19], "%Y-%m-%d %H:%M:%S"))
    start = end - dt.timedelta(hours=hours) if hours > 0 else \
        dt.datetime.strptime(allrecs[0]["t"][:19], "%Y-%m-%d %H:%M:%S")
    lo, hi = start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S") + ".999"
    win = [r for r in allrecs if lo <= r["t"] <= hi]
    programs = sorted({r["p"] for r in win})
    want_p = set(progs.split(",")) if progs else None
    want_l = set(levels.split(",")) if levels else None
    ql = q.lower()
    rows = [r for r in win
            if (want_p is None or r["p"] in want_p)
            and (want_l is None or r["lv"] in want_l or r["lv"] in ("BOOT", "EXIT", "MARK"))
            and (not ql or ql in (r["m"] + " " + r["tag"] + " " + r["p"]).lower())]
    # the strip: 48 bars across the window, problems counted apart
    span = max((end - start).total_seconds(), 1)
    strip = [[0, 0] for _ in range(48)]
    for r in rows:
        i = int((dt.datetime.strptime(r["t"][:19], "%Y-%m-%d %H:%M:%S") - start).total_seconds() / span * 48)
        i = min(max(i, 0), 47)
        strip[i][0] += 1
        if r["lv"] in ("FAIL", "WARN"):
            strip[i][1] += 1
    return {"rows": rows[-limit:], "matched": len(rows), "total": len(win), "programs": programs,
            "strip": strip, "from": lo, "to": hi[:19]}


# ------------------------------------------------------------------ screens --
COLOURS = {"strip": "#a993ff", "active_tab": "#2bd4ac", "tabs_row": "#6fa2ff",
           "list": "#e9b453", "conversation": "#ff6b6b", "header": "#f0a93a",
           "messages": "#3fcf97", "composer": "#c29bff", "insights": "#9ca3af",
           "list_heading": "#e0965f"}


def shot(hwnd: int) -> bytes:
    import wincap
    from PIL import Image, ImageDraw
    rgb = wincap.print_window(hwnd)
    if rgb is None:
        raise RuntimeError("that window gave no picture (minimised?)")
    im = Image.fromarray(rgb)
    d = ImageDraw.Draw(im)
    rec = next((w for w in json.loads((UD.LAYOUT_MAP)
                                      .read_text(encoding="utf-8")).get("windows", [])
                if w.get("hwnd") == hwnd), None)
    for name, r in ((rec or {}).get("regions") or {}).items():
        if not r or len(r) != 4:
            continue
        x, y, w, h = r
        col = COLOURS.get(name, "#ffffff")
        for k in range(3):
            d.rectangle([x - k, y - k, x + w + k, y + h + k], outline=col)
        d.text((x + 6, y + 4), name, fill=col)
    if im.width > 1800:
        im = im.resize((1800, round(im.height * 1800 / im.width)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return buf.getvalue()


# -------------------------------------------------------------------- tests --
PY = sys.executable.replace("pythonw.exe", "python.exe")
TESTS = {
    "parser_dash": ("Parser: dash separators", [str(AHK), "/ErrorStdOut",
                                                str(ROOT / "tests/parser_dash_test.ahk")]),
    "branch_parse": ("Parser: branches (91 checks)", [str(AHK), "/ErrorStdOut",
                                                      str(ROOT / "tests/branch_parse_test.ahk")]),
    "services": ("Service registry (145 checks)", [str(AHK), "/ErrorStdOut",
                                                   str(ROOT / "tests/services_test.ahk")]),
    "screenmap": ("Screen Map (layout, model, tabs)", [PY, str(ROOT / "src/core/screen_reading/screen_map/screenmap_test.py")]),
    "scrollcap": ("__lore stitching + simulator (~20 s)", [PY, str(ROOT / "src/data_harvesting/chat_reader/scrollcap.py")]),
}
PASS_RX = re.compile(r"ALL OK|ALL PASSED|\b0 failed\b|^ok\s+\d+ checks", re.I | re.M)


def run_test(tid: str) -> dict:
    if tid not in TESTS:
        return {"error": "unknown test"}
    label, cmd = TESTS[tid]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180, cwd=str(ROOT),
                           creationflags=0x08000000)
        text = (r.stdout or "") + (r.stderr or "")
        ok = r.returncode == 0 and (bool(PASS_RX.search(text)) or "FAIL" not in text)
    except subprocess.TimeoutExpired:
        text, ok = "timed out after 180 s (a dialog may be waiting: check the taskbar)", False
    return {"label": label, "ok": ok, "secs": round(time.time() - t0, 1), "output": text[-20000:]}


def usage(days: int) -> str:
    r = subprocess.run([PY, str(ROOT / "src/core/system/usage_report.py"), "--days", str(days)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, creationflags=0x08000000)
    return (r.stdout or "") + (r.stderr or "")


TOOLS = {"chatview": "Chat View (what the AI sees)", "ghost": "Ghost OCR (toggle)",
         "ocrclip": "OCR to clipboard", "mockfloww": "Mockfloww", "mockfloww-bots": "Mockfloww (bots)",
         "videoimport": "Video → chat"}


def launch(tool: str) -> dict:
    if tool not in TOOLS:
        return {"error": "unknown tool"}
    pyw = PY.replace("python.exe", "pythonw.exe")
    subprocess.Popen([pyw, str(ROOT / "src/core/system/runner/runner.pyw"), "--start", tool],
                     cwd=str(ROOT), creationflags=0x08000000)
    return {"ok": True, "started": TOOLS[tool]}


# ------------------------------------------------------------------ server --
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/status":
                return self._send(200, status())
            if u.path == "/api/logs":
                return self._send(200, log_files())
            if u.path == "/api/log":
                return self._send(200, read_log(q.get("f", ""), min(int(q.get("n", 400)), 3000),
                                                q.get("q", ""), q.get("lv", "")))
            if u.path == "/api/timeline":
                return self._send(200, timeline(float(q.get("h", 6)), q.get("q", ""), q.get("p", ""),
                                                q.get("lv", ""), min(int(q.get("n", 1500)), 5000),
                                                q.get("until", "")))
            if u.path == "/api/shot":
                return self._send(200, shot(int(q.get("hwnd", 0))), "image/jpeg")
            if u.path == "/api/usage":
                return self._send(200, {"text": usage(int(q.get("days", 14)))})
            if u.path == "/api/meta":
                return self._send(200, {"tests": {k: v[0] for k, v in TESTS.items()}, "tools": TOOLS})
            self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": f"{e.__class__.__name__}: {e}"})

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/launch":
                return self._send(200, launch(body.get("tool", "")))
            if u.path == "/api/test":
                return self._send(200, run_test(body.get("id", "")))
            self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": f"{e.__class__.__name__}: {e}"})


def serve(port: int = 0) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
