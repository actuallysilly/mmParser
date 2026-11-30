"""
hotstrings_page_test.py — the Python Hotstrings manager's logic.

The reading and writing underneath are proven equal to AHK by hsindex_test.py and
hsdata_test.py. This checks what the page adds on top: the six sort orders, the
search (words, and "ctrl win m" key searches), editing with a rename, moving a
hotstring to another file, and overloads. Every write goes to temp copies of the
message folder and the inis. Exit 1 on any failure.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "src" / "services" / "hub"))
import hsindex as HI           # noqa: E402
import hsdata as D             # noqa: E402
import hotstrings_page as HSP  # noqa: E402

fails = 0


def check(name, cond, extra=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + (f"   ({extra})" if extra and not cond else ""))
    fails += 0 if cond else 1


# everything on copies
tmp = Path(tempfile.mkdtemp(prefix="mma_hspage_"))
shutil.copytree(HI.HSI_DIR, tmp / "hotstrings", ignore=shutil.ignore_patterns("*.bak", "*.tmp"))
HI.HSI_DIR, HI.ACC_DIR = tmp / "hotstrings", tmp / "hotstrings" / "accounts"
for name, fn in (("overloads", "overloads_ini"), ("usage", "usage_ini"), ("expiry", "expiry_ini"),
                 ("hotkeys", "hotkeys_ini")):
    src = getattr(D, fn)()
    dst = tmp / (name + ".ini")
    if src.exists():
        shutil.copy2(src, dst)
    setattr(D, fn, lambda d=dst: d)
D.restart_message_scripts = lambda *a: "not restarted (test)"
HSP.HotstringsPage.set_sort = lambda self, n: setattr(self, "sort", n)   # never write settings.cfg

page = HSP.HotstringsPage()
n = len(page.records)
check("every hotstring is listed", len(page.state()["rows"]) == n and n > 0, str(n))

# ── sorting ───────────────────────────────────────────────────────────────────
page.set_sort(1)
check("file order is the file order", page.sorted_indices() == list(range(n)))
page.set_sort(4)
trigs = [page.records[i]["trigger"].lower() for i in page.sorted_indices()]
check("Trigger A-Z", trigs == sorted(trigs))
page.set_sort(2)
dated = [page.records[i]["added"] for i in page.sorted_indices() if page.records[i]["added"]]
undated_after = all(page.records[i]["added"] == "" for i in page.sorted_indices()[len(dated):])
check("Newest first, undated last", dated == sorted(dated, reverse=True) and undated_after)
page.set_sort(6)
counts = [page.uses.get(page.records[i]["trigger"], {}).get("count", 0) for i in page.sorted_indices()]
check("Most used", counts == sorted(counts, reverse=True))
page.set_sort(1)

# ── search ────────────────────────────────────────────────────────────────────
r0 = page.records[0]
word = r0["trigger"]
check("a trigger finds itself", 0 in page.visible(word))
check("two words must both match", page.visible("zzzz_no_such_word " + word) == [])
check("search is case-insensitive", page.visible(word.upper()) == page.visible(word))
kq = page.key_query("ctrl win m")
check("'ctrl win m' is a key search", kq == {"mods": "^#", "key": "m"})
check("'ctrl+shift' is mods only", page.key_query("ctrl+shift") == {"mods": "^+", "key": ""})
check("plain words are not a key search", page.key_query("open fast") is None)
keyed = next((i for i, r in enumerate(page.records) if D.key_of(r["trigger"])), None)
if keyed is not None:
    k = D.key_of(page.records[keyed]["trigger"])
    mods = "".join({"^": "ctrl ", "!": "alt ", "+": "shift ", "#": "win "}[c] for c in k if c in "^!+#")
    check("a key search finds the hotstring on that key", keyed in page.visible(mods.strip()))

# ── edit: rename, keep key / pin / overload ───────────────────────────────────
i = next(i for i, r in enumerate(page.records) if r["plain"] and r["steps"])
r = page.records[i]
D.set_key(r["trigger"], "^+#F22")
D.toggle_pin(r["trigger"])
D.ol_save(r["trigger"], r["file"], r["options"], [[{"fn": "snd", "text": "v1"}], [{"fn": "snd", "text": "v2"}]])
page.rescan()
new = r["trigger"] + "_renamed"
body = page.render_steps([{"fn": "snd", "text": 'new "text"; here', "ms": ""}])
msg = page.save_edit(i, new, True, r["file"], body)
check("save says what it did", new in msg, msg)
rr = next((x for x in page.records if x["trigger"] == new), None)
check("the rename is in the file", rr is not None and rr["steps"][0]["text"] == 'new "text"; here')
check("the key moved with it", D.key_of(new) == "^+#F22" and D.key_of(r["trigger"]) == "")
check("the pin moved with it", D.is_pinned(new) and not D.is_pinned(r["trigger"]))
check("the overload moved with it", D.ol_load_one(new) is not None and D.ol_load_one(r["trigger"]) is None)

# refusals
j = page.records.index(rr)
other = next(x for x in page.records if x is not rr)
for bad, why in (("", "empty"), ("a::b", "'::'"), (other["trigger"], "already defined")):
    try:
        page.save_edit(j, bad, True, rr["file"], body)
        check(f"refuses a trigger that is {why}", False)
    except ValueError:
        check(f"refuses a trigger that is {why}", True)

# move to another file
target = next(f for f in page.files() if f != rr["file"])
page.save_edit(j, new, True, target, body)
moved = [x for x in page.records if x["trigger"] == new]
check("moving writes it into the other file, once", len(moved) == 1 and moved[0]["file"] == target)

# overloads
j = next(k for k, x in enumerate(page.records) if x["trigger"] == new)
try:
    page.save_overload(j, "ask", [{"mode": "lines", "text": "  "}])
    check("an all-empty overload is refused", False)
except ValueError:
    check("an all-empty overload is refused", True)
page.save_overload(j, "random", [{"mode": "lines", "text": "a\nb"}, {"mode": "paste", "text": "c"}])
e = D.ol_load_one(new)
check("overload saved: 2 variants, random, paste kept",
      e and e["mode"] == "random" and len(e["variants"]) == 2 and e["variants"][1][0]["fn"] == "SendText")
page.remove_overload(j)
check("overload removed", D.ol_load_one(new) is None)

# delete
j = next(k for k, x in enumerate(page.records) if x["trigger"] == new)
page.delete(j)
check("delete removes it and its pin", all(x["trigger"] != new for x in page.records) and not D.is_pinned(new))

shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
