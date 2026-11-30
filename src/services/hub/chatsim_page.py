"""
hub/chatsim_page.py — the chat simulator, in Python (was src/ui/chat_window.ahk).

Your mass as the conversation it becomes, editable from inside it. The page,
src/ui/webview/chat_sim.html, is the same one the AHK window showed; hub.pyw
hosts it with --page chatsim. Every rule about what a mass sends comes from
masslib.py (proven equal to AHK by tools/test/masslib_test.py); nothing here or
in the page works that out again.

    the page   owns what you are TYPING, while you are typing it
    this file  owns masses.json, chat_sim.json, and the transcript

It is a second writer of masses.json, deliberately: read the file, change one
record, write it back; never hold a document across an edit. After a write the
host tells MMA's scripts (MMA_MSG_MASSES_CHANGED) so the next key press sends
the new wording.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import masslib as M    # noqa: E402
import mmaini          # noqa: E402
import mmamsg          # noqa: E402  the message table + sender (src/core/messages.ahk)

MSG_MASSES_CHANGED = mmamsg.number("MMA_MSG_MASSES_CHANGED")   # from src/core/messages.ahk


def _int(v, fallback: int, lo: int, hi: int) -> int:
    """CW_Int: an integer in lo..hi, or the fallback."""
    try:
        n = M.as_int(v) if isinstance(v, str) else int(v)
    except (TypeError, ValueError):
        return fallback
    return fallback if n < lo or n > hi else n


class ChatSimPage:
    def __init__(self) -> None:
        self.model, self.slot, self.branch = 1, 1, 0
        self.rec: dict = M.blank()
        self.notes: dict = {"schema": M.SCHEMA, "notes": {}}
        self.replies: dict = {}
        self.dirty = False
        self.error = ""          # set when masses.json could not be read

    # ── loading ──────────────────────────────────────────────────────────────
    def start(self) -> None:
        """`ready`: open on the mass the window was last looking at."""
        at = M.sim_last_at(M.sim_load())
        self.model = _int(at["model"], 1, 1, M.model_count())
        self.slot = _int(at["slot"], 1, 1, M.SLOTS)
        self.load_mass()

    def load_mass(self) -> None:
        doc = M.load()
        self.error = M.last_error
        self.model = max(1, min(self.model, M.model_count()))
        self.slot = max(1, min(self.slot, M.SLOTS))
        self.rec = dict(M.get(doc, self.model, self.slot))
        self.notes = M.sim_load()
        n = M.sim_for(self.notes, self.model, self.slot)
        self.replies = dict(n["replies"])
        b = _int(n["branch"], 0, 0, len(M.branch_list(self.rec)))
        self.branch = b

    # ── what the page is sent ────────────────────────────────────────────────
    def beats(self) -> list:
        return M.transcript(self.rec, self.model, self.branch)

    def slots(self) -> list:
        return [dict(s, filled=M._trim(self.rec.get(s["field"], "")) != "")
                for s in M.write_slots(self.rec, self.branch)]

    def next_slot(self) -> str:
        n = M.next_empty_slot(self.rec, self.branch)
        return n["id"] if n else ""

    def field_map(self) -> dict:
        return {f: self.rec.get(f, "") for f in M.FIELDS}

    def derived(self) -> dict:
        """While typing: the transcript and counts only, so the textarea keeps its caret."""
        beats = self.beats()
        return {"beats": beats, "counts": M.counts(beats), "slots": self.slots(), "nextSlot": self.next_slot()}

    def state(self) -> dict:
        try:
            wait = int(mmaini.read(M.CFG, "Settings", "WaitTime", "1500").strip())
        except ValueError:
            wait = 1500
        return {"models": [{"no": n, "name": M.model_name(n)} for n in range(1, M.model_count() + 1)],
                "model": self.model, "slot": self.slot,
                "branches": [{"no": 0, "name": "trunk"}] +
                            [{"no": i, "name": b["name"]} for i, b in enumerate(M.branch_list(self.rec), 1)],
                "branch": self.branch, "fields": self.field_map(), "replies": dict(self.replies),
                "waitMs": wait, "slots_count": M.SLOTS, **self.derived()}

    # ── edits ────────────────────────────────────────────────────────────────
    def save_mass(self) -> None:
        """Read the file, change this one record, write it back. Raises OSError."""
        doc = M.load()
        if M.last_error:
            # Never save over a library that could not be read: that would replace
            # every other mass with an empty one.
            raise OSError(M.last_error)
        M.put(doc, self.model, self.slot, dict(self.rec))
        M.save(doc)
        self.dirty = False

    def save_notes(self) -> None:
        M.sim_set(self.notes, self.model, self.slot, self.replies, self.branch)
        M.sim_set_last_at(self.notes, self.model, self.slot)
        M.sim_save(self.notes)

    def pick(self, model=None, slot=None, branch=None) -> None:
        """Another model, slot or branch. Saves what was being edited first."""
        if self.dirty:
            self.save_mass()
        self.save_notes()
        if model is not None:
            self.model = _int(model, self.model, 1, M.model_count())
        if slot is not None:
            self.slot = _int(slot, self.slot, 1, M.SLOTS)
        self.load_mass()
        if branch is not None:
            self.branch = _int(branch, 0, 0, len(M.branch_list(self.rec)))

    def set_field(self, field: str, value) -> bool:
        if field not in M.FIELD_SET:
            return False
        self.rec[field] = str(value)
        self.dirty = True
        return True

    def append(self, slot_id: str, text: str) -> dict | None:
        """The composer: write `text` into slot `slot_id`. None when the slot is gone."""
        hit = next((s for s in M.write_slots(self.rec, self.branch) if s["id"] == slot_id), None)
        if hit is None:
            return None
        self.rec[hit["field"]] = M.slot_write(self.rec.get(hit["field"], ""), text, hit["mode"])
        self.dirty = True
        return hit

    def set_reply(self, beat: str, value) -> None:
        self.replies[str(beat)] = "" if value is None else str(value)

    def transcript_text(self) -> str:
        """The conversation as text for the clipboard (CW_CopyTranscript), CRLF lines."""
        out = ""
        for b in self.beats():
            if b["messages"]:
                out += ("" if out == "" else "\r\n") + "[" + b["label"] + \
                       (" — pasted" if b["kind"] == "paste" else "") + "]\r\n"
                for msg in b["messages"]:
                    out += "  " + msg["text"].replace("\n", "\r\n  ") + "\r\n"
            r = self.replies.get(b["key"])
            if r is not None and M._trim(r) != "":
                out += "\r\n  [fan]  " + r + "\r\n"
        return "" if M._trim(out) == "" else out
