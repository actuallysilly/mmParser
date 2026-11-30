"""
hub/hotstrings_page.py — the Hotstrings manager's logic, ported from AHK.

Was src/ui/hotstrings_window.ahk (a Win32 window). The list, the six sort
orders, the search (words AND "ctrl win m" key searches), the detail, and every
action, on top of the pieces already proven equal to AHK:

    hsindex.py   reading and rewriting your message scripts
    hsdata.py    overloads, pins and uses, hotstring keys, restarting scripts

Edits write straight into your .ahk files, each with a .bak first (hsindex).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mmaini            # noqa: E402
import mmapaths as UD    # noqa: E402
import hsindex as HI     # noqa: E402
import hsdata as D       # noqa: E402
import hotkeys_page as HP  # noqa: E402

SORT_MODES = ["File order", "Newest first", "Oldest first", "Trigger A-Z", "Pinned first", "Most used"]
SIZES = ["9", "10", "11", "12", "13", "14", "16", "18", "20", "22", "24"]


def file_label(rel: str) -> str:
    return rel.replace("/", "\\").rsplit("\\", 1)[-1].removesuffix(".ahk")


def flatten(s: str) -> str:
    return re.sub(r"\s*[\r\n]+\s*", "  ", s).strip()


class HotstringsPage:
    def __init__(self) -> None:
        self.sort = self._cfg_int("Sort", 1)
        if not 1 <= self.sort <= len(SORT_MODES):
            self.sort = 1
        self.font = self._cfg_int("FontSize", 11)
        self.rescan()

    @staticmethod
    def _cfg_int(key: str, default: int) -> int:
        v = mmaini.read(UD.SETTINGS, "Hotstrings", key, str(default)).strip()
        return int(v) if v.isdigit() else default

    def set_sort(self, n: int) -> None:
        self.sort = n if 1 <= n <= len(SORT_MODES) else 1
        mmaini.write(UD.SETTINGS, "Hotstrings", "Sort", self.sort)

    def set_font(self, size: int) -> None:
        self.font = size
        mmaini.write(UD.SETTINGS, "Hotstrings", "FontSize", size)

    def rescan(self) -> None:
        self.records = HI.build()
        self.overloads = D.ol_load()
        self.pins = {p["trigger"].lower(): i for i, p in enumerate(D.pinned(), 1)}
        self.uses = D.uses()

    # ── the list (PopulateList / SortedIndices / MatchRec / key search) ───────
    def sorted_indices(self) -> list[int]:
        idx = list(range(len(self.records)))
        m = self.sort
        if m == 1:
            return idx
        R = self.records

        def less(a, b):
            if m == 5:
                pa = self.pins.get(R[a]["trigger"].lower(), 0)
                pb = self.pins.get(R[b]["trigger"].lower(), 0)
                if pa == pb:
                    return False
                if pa == 0 or pb == 0:
                    return pb == 0
                return pa < pb
            if m == 6:
                return self.uses.get(R[a]["trigger"], {}).get("count", 0) > \
                    self.uses.get(R[b]["trigger"], {}).get("count", 0)
            ka = R[a]["trigger"].lower() if m == 4 else R[a]["added"]
            kb = R[b]["trigger"].lower() if m == 4 else R[b]["added"]
            if m == 4:
                return ka.lower() < kb.lower()
            if ka == "" or kb == "":
                return ka != "" and kb == ""
            return ka.lower() > kb.lower() if m == 2 else ka.lower() < kb.lower()

        for i in range(1, len(idx)):           # insertion sort: stable, as in AHK
            v, j = idx[i], i - 1
            while j >= 0 and less(v, idx[j]):
                idx[j + 1] = idx[j]
                j -= 1
            idx[j + 1] = v
        return idx

    @staticmethod
    def key_query(query: str):
        modword = {"ctrl": "^", "control": "^", "ctl": "^", "alt": "!", "shift": "+", "win": "#", "windows": "#"}
        q = query.strip().lower()
        mods, words, pos = "", [], 0
        while pos < len(q):
            c = q[pos]
            if c in " -":
                pos += 1
                continue
            m = re.compile(r"(ctrl|control|ctl|alt|shift|windows|win)(?![a-z0-9])").match(q, pos)
            if m:
                mods += modword[m.group(0)]
                pos = m.end()
                if pos < len(q) and q[pos] == "+":
                    pos += 1
            elif c in "^!+#":
                mods += c
                pos += 1
            else:
                m = re.compile(r"[^ \-^!+#]+").match(q, pos)
                words.append(m.group(0))
                pos = m.end()
        if mods == "" or len(words) > 1:
            return None
        return {"mods": "".join(c for c in "^!+#" if c in mods), "key": words[0] if words else ""}

    def match_key(self, r: dict, kq: dict) -> bool:
        k = D.key_of(r["trigger"])
        if not k:
            return False
        k = k.lstrip("*~$<>")
        lead = re.match(r"^[\^!+#<>]*", k).group(0)
        if any(c not in lead for c in kq["mods"]):
            return False
        if kq["key"] == "":
            return True
        name = k[len(lead):]
        toks = HP.tokens(k)
        return name.lower() == kq["key"] or toks[-1].replace(" ", "").lower() == kq["key"]

    def visible(self, query: str) -> list[int]:
        terms = [t for t in query.strip().split(" ") if t]
        kq = self.key_query(query)
        out = []
        for i in self.sorted_indices():
            r = self.records[i]
            hay = (r["trigger"] + " " + r["preview"]).lower()
            if all(t.lower() in hay for t in terms) or (kq and self.match_key(r, kq)):
                out.append(i)
        return out

    def row(self, i: int) -> dict:
        r = self.records[i]
        ov = self.overloads.get(r["trigger"])
        key = D.key_of(r["trigger"])
        u = self.uses.get(r["trigger"], {}).get("count", 0)
        return {"i": i, "trigger": r["trigger"], "options": r["options"],
                "pin": 1 if r["trigger"].lower() in self.pins else 0,
                "preview": flatten(r["preview"]), "n": len(r["steps"]),
                "variants": len(ov["variants"]) if ov else 0, "key": HP.label(key) if key else "",
                "file": file_label(r["file"]), "added": r["added"][:10], "used": u or "",
                "steps": [s["text"] for s in r["steps"]],
                "overload": ({"mode": ov["mode"], "variants": [[s["text"] for s in v] for v in ov["variants"]]}
                             if ov else None)}

    def state(self, query: str = "") -> dict:
        vis = self.visible(query)
        n = len(self.records)
        return {"rows": [self.row(i) for i in vis], "count": f"{n} hotstrings" if len(vis) == n
                else f"{len(vis)} of {n} shown", "sortModes": SORT_MODES, "sort": self.sort,
                "sizes": SIZES, "font": self.font}

    # ── actions ───────────────────────────────────────────────────────────────
    def rec(self, i: int) -> dict:
        return self.records[i]

    def path(self, i: int) -> Path:
        return HI.HSI_DIR / self.records[i]["file"]

    def delete(self, i: int) -> str:
        r = self.records[i]
        res = HI.delete_block(r["file"], r["line"], r["trigger"])
        if not res["ok"]:
            raise RuntimeError(res["why"])
        if r["trigger"] in self.overloads:
            D.ol_remove(r["trigger"])
        D.forget(r["trigger"])
        self.rescan()
        return (f"{r['trigger']} deleted from {file_label(r['file'])} ({res['removed']} lines, .bak saved)"
                f"  — restart {file_label(r['file'])} to apply")

    def delete_prompt(self, i: int) -> str:
        r = self.records[i]
        body = flatten(r["preview"])
        if len(body) > 220:
            body = body[:220] + "…"
        warn = ""
        if r["trigger"] in self.overloads:
            warn = (f"\n\nIts {len(self.overloads[r['trigger']]['variants'])} overload variants will be removed too"
                    " — left behind, they would keep firing for a trigger whose source is gone.")
        return (f"Delete this hotstring from {r['file']}?\n\n:{r['options']}:{r['trigger']}::   (line {r['line']})"
                f"\n\n{body or '(empty)'}{warn}\n\nThis edits the source file. A copy is saved as "
                f"{file_label(r['file'])}.ahk.bak first, and {file_label(r['file'])}.ahk must be restarted"
                " for the change to take effect.")

    def toggle_pin(self, i: int) -> str:
        t = self.records[i]["trigger"]
        now = D.toggle_pin(t)
        self.rescan()
        return t + (" pinned — it is in the quick menu from now on" if now
                    else " unpinned — it shows in the quick menu only while it is recent")

    # ── the editor (OpenHotstringEditor / SaveEdit) ───────────────────────────
    def files(self) -> list[str]:
        return HI.files()

    def editor_data(self, i: int) -> dict:
        r = self.records[i]
        return {"i": i, "trigger": r["trigger"], "wild": r["options"] == "*", "file": r["file"],
                "files": self.files(), "plain": r["plain"],
                "steps": [{"fn": s["fn"], "text": s["text"], "ms": s["ms"]} for s in r["steps"]],
                "source": r["raw"].replace("\r\n", "\n")}

    def render_steps(self, steps: list) -> str:
        return HI.render_body(steps)

    def save_edit(self, i: int, trigger: str, wild: bool, rel: str, body: str) -> str:
        r = self.records[i]
        new_trig, new_opts = trigger.strip(), "*" if wild else ""
        if new_trig == "":
            raise ValueError("A hotstring needs a trigger — the abbreviation you type.")
        if "::" in new_trig:
            raise ValueError(f"'{new_trig}' contains '::', which is what ENDS a trigger — a hotstring"
                             " cannot have one in its name.")
        clash = HI.find_trigger(new_trig, r["file"], r["line"])
        if clash:
            raise ValueError(f"'{new_trig}' is already defined in {clash['file']} at line {clash['line']}.\n\n"
                             "AHK matches triggers case-insensitively, so two definitions of one trigger is not"
                             " two hotstrings — it is one, and which body fires depends on which script"
                             " loaded last.")
        if "=" in new_trig and (D.key_of(r["trigger"]) or D.is_pinned(r["trigger"])):
            raise ValueError(f"'{new_trig}' has an '=' in it, and that is what separates a setting from its"
                             " value in an ini — so this trigger cannot keep its key or its pin.\n\n"
                             "Rename it differently, or clear the key and the pin first.")
        moved = rel != r["file"]
        if moved:
            res = HI.append_block(rel, new_opts, new_trig, body, r["added"])
            if not res["ok"]:
                raise ValueError(res["why"])
            res = HI.delete_block(r["file"], r["line"], r["trigger"])
            if not res["ok"]:
                self.rescan()
                raise ValueError(f"The hotstring was written into {rel}, but it could NOT be removed from"
                                 f" {r['file']}:\n\n{res['why']}\n\nIt is now defined in both files. Delete it"
                                 f" from {r['file']} before restarting them.")
        else:
            res = HI.replace_block(r["file"], r["line"], r["trigger"], new_opts, new_trig, body, r["added"])
            if not res["ok"]:
                raise ValueError(res["why"])
        D.migrate(r, new_trig, new_opts, rel)
        restarted = D.restart_message_scripts(r["file"], rel if moved else "")
        self.rescan()
        return (r["trigger"] + ("" if new_trig == r["trigger"] else " → " + new_trig)
                + f" saved to {file_label(rel)}  —  {restarted}")

    # ── overloads (OpenVariantEditor) ─────────────────────────────────────────
    def overload_data(self, i: int) -> dict:
        r = self.records[i]
        e = self.overloads.get(r["trigger"])
        if e:
            vars_ = [D.steps_to_variant(v) for v in e["variants"]]
            pick = e["mode"]
        else:
            vars_ = [D.steps_to_variant(r["steps"])] if r["steps"] else [{"mode": "lines", "text": ""}]
            pick = "ask"
        return {"i": i, "trigger": r["trigger"], "pick": pick, "variants": vars_, "exists": bool(e)}

    def save_overload(self, i: int, pick: str, variants: list) -> str:
        r = self.records[i]
        built = [s for s in (D.variant_to_steps(v) for v in variants) if s]
        if not built:
            raise ValueError("Every variant is empty — nothing to save.")
        pick = "random" if pick == "random" else "ask"
        D.ol_save(r["trigger"], r["file"], r["options"], built, pick)
        self.rescan()
        return (f"{r['trigger']} overloaded — {len(built)} variants, pick: {pick}"
                f"  — restart {file_label(r['file'])}.ahk to apply")

    def remove_overload(self, i: int) -> str:
        t = self.records[i]["trigger"]
        D.ol_remove(t)
        self.rescan()
        return f"{t} overload removed — restart {file_label(self.records[i]['file'])}.ahk to apply"

    # ── its key (SetHotstringKey) ─────────────────────────────────────────────
    def key_check(self, i: int):
        t = self.records[i]["trigger"]
        if "=" in t:
            return (f"'{t}' has an '=' in it, and that is what separates a setting from its value in"
                    " hotkeys.ini — so this trigger cannot have a key.\n\nRename the trigger if you want one.")
        return ""

    def apply_key(self, i: int, key: str, broadcast) -> str:
        """After a capture. Returns what happened (raises ValueError on a refusal)."""
        r = self.records[i]
        t = r["trigger"]
        was = D.key_of(t)
        if key == "<cancel>":
            return ""
        reg = HP.Registry()
        if key == "<clear>":
            if not was:
                return f"'{t}' had no key."
            D.set_key(t, "")
            broadcast(HP.HK_MSG_RELOAD, 0)
            return f"'{t}' no longer has a key.  " + self._restart_for_key(r)
        why = HP.system_owner(reg, key)
        if why:
            raise ValueError(HP.refuse_msg(key, why))
        own = self._key_owner(reg, key, "hotstring." + t)
        if own:
            raise ValueError(f"{HP.label(key)} is already used by:\n\n    {own}\n\nPick a different one — a"
                             " hotstring key works in every window, so sharing it would mean both fire and"
                             " whichever script loaded last wins.")
        D.set_key(t, key)
        broadcast(HP.HK_MSG_RELOAD, 0)
        msg = f"'{t}' is now on  {HP.label(key)}"
        return msg + ("  " + self._restart_for_key(r) if not was else "  (applied live)")

    def _restart_for_key(self, r: dict) -> str:
        path = HI.HSI_DIR / r["file"]
        if not path.exists():
            return "Saved; the key works next time that script starts."
        D.restart_script(path)
        return f"{file_label(r['file'])}.ahk was restarted so the key takes effect now."

    @staticmethod
    def _key_owner(reg, key: str, except_id: str) -> str:
        """HK_KeyOwner: which action already has this key, by its label."""
        key = key.strip().lower()
        for id_ in reg.order:
            if id_ == except_id:
                continue
            if any(k.lower() == key for k in HP.key_list(reg.key(id_))):
                return reg.meta[id_]["label"]
        return ""

    # ── startup scripts (the live view) ───────────────────────────────────────
    def scripts(self) -> list[dict]:
        startup = [s.strip().lower() for s in
                   mmaini.read(UD.SETTINGS, "Settings", "StartupScripts", "general.ahk").split(",")]
        out = []
        for rel in self.files():
            p = HI.HSI_DIR / rel
            name = p.name
            out.append({"rel": rel, "name": name, "running": 1 if D.script_pid(p) else 0,
                        "startup": 1 if name.lower() in startup else 0})
        return out
