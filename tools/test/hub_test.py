"""
hub_test.py — the Python Settings window's logic (src/services/hub).

Reads your real settings; every SAVE goes to temporary copies, never the real
files, and nothing is broadcast to the running MMA. Exit 1 on any failure.

    python tools/test/hub_test.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import mmaini            # noqa: E402
import mmapaths as UD    # noqa: E402
import registry          # noqa: E402
import settings_page as SP  # noqa: E402

fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    if not cond:
        fails += 1


src_feat = (ROOT / "src/core/modes.ahk").read_text(encoding="utf-8-sig")
src_hk = (ROOT / "src/core/hotkeys.ahk").read_text(encoding="utf-8-sig")
check("every FEAT_Def is read", len(registry.features()) == src_feat.count('\nFEAT_Def("'),
      f"{len(registry.features())} vs {src_feat.count(chr(10) + 'FEAT_Def(' + chr(34))}")
check("every HK_Def is read", len(registry.hotkeys()[0]) == src_hk.count('\nHK_Def("'))
rows = registry.help_rows()
check("help lists bound keys", len(rows) > 10 and all(r["key"] for r in rows), str(len(rows)))
check("help knows the Actions menu key", any(r["what"].startswith("Actions menu") for r in rows))

# ── read only, real settings ──────────────────────────────────────────────────
page = SP.SettingsPage()
st = page.state()
check("state has every row", len(st["fields"]) == len(page.fields()))
check("state has features", len(st["features"]) == len(registry.features()))
check("model names come from settings.cfg",
      page.val.get("Model1") == mmaini.read(UD.SETTINGS, "Settings", "Model1", "Model 1").strip())
check("detector line says something", bool(SP.detector_line()))

# ── a pending edit reshapes the rows, before Save ─────────────────────────────
n0 = sum(1 for f in page.fields() if f["id"].startswith("Model") and f["id"][5:].isdigit())
page.set("ModelCount", str(min(n0 + 1, SP.MASS_MODELS())))
n1 = sum(1 for f in page.fields() if f["id"].startswith("Model") and f["id"][5:].isdigit())
check("raising Active models adds a name row at once", n1 == min(n0 + 1, SP.MASS_MODELS()), f"{n0} -> {n1}")
page.set("Platform1", "fansly")
check("moving model 1 to Fansly gives a Fansly card row",
      any(f["id"] == "FanslyPos.Pos1" for f in page.fields()))

# ── save, into temporary copies ───────────────────────────────────────────────
tmp = Path(tempfile.mkdtemp(prefix="mma_hub_test_"))
for name in ("SETTINGS", "AUTOWORD_INI", "LLM_INI"):
    src = getattr(UD, name)
    dst = tmp / src.name
    if src.exists():
        shutil.copy2(src, dst)
    setattr(UD, name, dst)
sent = []
SP.broadcast = lambda msg, wparam=0: sent.append(msg) or 0

page = SP.SettingsPage()
page.set("DefaultFu3", "hub test fu3")
page.set("HotkeyExpiryDays", "abc")             # not a number: falls back to the default
page.set("awListSize", "4")                     # autoword.ini (UTF-8)
page.set("llmTemp", "0.66")                     # llm.ini (UTF-8)
feat = registry.features()[0]
was_on = registry.feature_on(feat)
page.set(feat["id"], "0" if was_on else "1")
restart = page.save()
check("text row written", mmaini.read(UD.SETTINGS, "Settings", "DefaultFu3", "") == "hub test fu3")
check("bad number falls back to its default", mmaini.read(UD.SETTINGS, "Settings", "HotkeyExpiryDays", "") == "10")
check("autoword row written to autoword.ini", mmaini.read(UD.AUTOWORD_INI, "Suggest", "ListSize", "") == "4")
check("llm row written to llm.ini", mmaini.read(UD.LLM_INI, "Generate", "Temperature", "").strip() in ("0.66",)
      or "0.66" in UD.LLM_INI.read_text(encoding="utf-8-sig"))
check("feature switch flipped", registry.feature_on(feat) != was_on)
check("settings.cfg is still UTF-16", UD.SETTINGS.read_bytes()[:2] == b"\xff\xfe")
check("the running MMA was told", sent == [SP.MSG_SETTINGS_CHANGED])
check("nothing changed = nothing written", page.save() == [] and not page.dirty)
shutil.rmtree(tmp, ignore_errors=True)

# ── the Tools section (tools_page.py) ──────────────────────────────────────────
import tools_page as TP  # noqa: E402
src_ts = (ROOT / "src/ui/tools_settings.ahk").read_text(encoding="utf-8-sig")
src_pr = (ROOT / "src/core/processes.ahk").read_text(encoding="utf-8-sig")
tw = src_ts[src_ts.index("TW_Sections() {"):]
tw = tw[:tw.index("\n}\n")]
check("every Tools entry was ported", len(TP.SECTIONS) == tw.count("{grp:") + tw.count("{id:"))
check("every service is known", len(TP.services()) == src_pr.count('\nSVC_Def("'))
check("every Python service has its stop event",
      all(s["event"] for s in TP.services() if s["kind"] == "python"))
draws = {s["id"] for s in TP.SECTIONS if s.get("draw")}
check("every tool with its own controls has buttons", all(TP.buttons(i) for i in draws),
      str([i for i in draws if not TP.buttons(i)]))
st = TP.tools_state(False)
check("Tools state covers every entry", len(st) == len(TP.SECTIONS))
check("services get On/Off/Restart", sum(t.get("service", 0) for t in st) ==
      len([s for s in TP.SECTIONS if s.get("id") in {x["id"] for x in TP.services()}]))
check("pretty keys", TP.pretty_key("^+#F1") == "Ctrl+Shift+Win+F1")

print(f"{'ALL OK' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
