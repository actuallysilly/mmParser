"""
chatsim_page_test.py — the Python chat simulator's logic (src/services/hub/chatsim_page.py).

What a mass sends is proven equal to AHK by masslib_test.py. This checks what the
window adds: opening where you left off, picking, typing into fields, the
composer, saving ONE record without touching the rest of the library, refusing to
save over a library it could not read, the fan lines, and the copied text.
Everything runs on temp copies. Exit 1 on any failure.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import mmaini            # noqa: E402
import masslib as M      # noqa: E402
import chatsim_page as C  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


tmp = Path(tempfile.mkdtemp(prefix="mma_chatsim_"))
M.CFG, M.MASSES, M.CHAT_SIM = tmp / "settings.cfg", tmp / "masses.json", tmp / "chat_sim.json"
M.CFG.write_bytes("﻿".encode("utf-16-le"))
for k, v in {"ModelCount": "3", "AltFollowups": "1", "DefaultFu3On": "0", "Mode": "advanced",
             "Model2": "Bella", "WaitTime": "900"}.items():
    mmaini.write(M.CFG, "Settings", k, v)

lib = M.default()
other = M.blank()
other.update({"mass": "someone else's opener", "fu1": "keep me"})
M.put(lib, 1, 1, other)
mine = M.blank()
mine.update({"mass": "hi there", "fu1": "f1 one", "br1_name": "spicy", "br1_fu1": "spicy one"})
M.put(lib, 2, 3, mine)
M.save(lib)
M.CHAT_SIM.write_text(json.dumps({"schema": 1, "last": {"model": 2, "slot": 3},
                                  "notes": {"2:3": {"branch": 1, "replies": {"fu1": "lol ok"}}}}), encoding="utf-8")
before_other = json.dumps(M.get(M.load(), 1, 1), sort_keys=True)

pg = C.ChatSimPage()
pg.start()
st = pg.state()
check("opens where you left off (model 2, slot 3, branch 1)", (pg.model, pg.slot, pg.branch) == (2, 3, 1))
check("model names and the wait time", st["models"][1]["name"] == "Bella" and st["models"][0]["name"] == "Model 1"
      and st["waitMs"] == 900)
check("branches: trunk + spicy", [b["name"] for b in st["branches"]] == ["trunk", "spicy"])
check("the fan line is back", st["replies"] == {"fu1": "lol ok"})
check("on the branch, F1 is the branch's", st["beats"][1]["messages"][0]["text"] == "spicy one")

# typing into a field
check("a real field is accepted", pg.set_field("fu2", "f2 typed") and pg.dirty)
check("anything else is refused", not pg.set_field("../../evil", "x"))
d = pg.derived()
check("the transcript follows the typing", d["beats"][2]["messages"][0]["text"] == "f2 typed")

# the composer on a branch appends a LINE
hit = pg.append("fu1", "spicy two")
check("composer on a branch adds a line", hit and pg.rec["br1_fu1"] == "spicy one\nspicy two")
check("composer refuses a slot the mass does not have", pg.append("fu1_5", "x") is None)
pg.set_reply("fu2", "and then?")
pg.save_mass()
pg.save_notes()
lib2 = M.load()
check("the edit is on disk", M.get(lib2, 2, 3)["fu2"] == "f2 typed" and M.get(lib2, 2, 3)["br1_fu1"] == "spicy one\nspicy two")
check("no other mass was touched", json.dumps(M.get(lib2, 1, 1), sort_keys=True) == before_other)
notes = json.loads(M.CHAT_SIM.read_text(encoding="utf-8"))
check("fan lines and the branch are saved", notes["notes"]["2:3"] == {"branch": 1, "replies": {"fu1": "lol ok", "fu2": "and then?"}})

# picking the trunk, then another slot
pg.pick(branch=0)
check("trunk picked; F1 is the trunk's again", pg.branch == 0 and pg.beats()[1]["messages"][0]["text"] == "f1 one")
pg.append("fu1_5", "f1 two")
check("composer on the trunk fills the next FIELD", pg.rec["fu1_5"] == "f1 two" and pg.next_slot() == "fu1_7")
pg.pick(model=1, slot=1)
check("picking saves the edit first", M.get(M.load(), 2, 3)["fu1_5"] == "f1 two")
check("and opens the other mass", pg.rec["mass"] == "someone else's opener" and pg.replies == {})
pg.pick(model=99, slot=0, branch=7)
check("out-of-range picks keep the current mass", (pg.model, pg.slot, pg.branch) == (1, 1, 0))
check("notes: the last place is remembered",
      json.loads(M.CHAT_SIM.read_text(encoding="utf-8"))["last"] == {"model": 1, "slot": 1})

# the copied conversation
pg.pick(model=2, slot=3, branch=1)
text = pg.transcript_text()
check("copy: labels, pasted marks, CRLF, fan lines",
      text.startswith("[!mm — pasted]\r\n  hi there\r\n") and "[F1]\r\n  spicy one\r\n  spicy two\r\n" in text
      and "\r\n  [fan]  lol ok\r\n" in text and "\n" not in text.replace("\r\n", ""), repr(text[:200]))
pg.pick(model=3, slot=1)
check("copy: an empty mass copies nothing", pg.transcript_text() == "")

# a library that cannot be read is never saved over
M.MASSES.write_text("{broken", encoding="utf-8")
pg.load_mass()
check("an unreadable library is reported", pg.error != "")
pg.set_field("mass", "typed into an empty library")
try:
    pg.save_mass()
    saved = True
except OSError:
    saved = False
check("and the simulator refuses to save over it", not saved and M.MASSES.read_text(encoding="utf-8") == "{broken")

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
