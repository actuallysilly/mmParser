"""
massparse.py — the mass text format, in Python: a pasted mass -> its fields.

A port of src/core/mass_library/parser.ahk (FillTab and everything under it, SplitMasses,
EscQ/UnescQ). The AHK version wrote straight into the main window's edit boxes
and read its keyword table, so it could only be tested by faking that window;
this one takes text and returns records, and is proven equal to AHK on your
real archive by tests/massparse_test.py.

    parse(raw) -> [(record, warnings), ...]     one per mass in the paste

The format, briefly (parser.ahk has the long version of every rule):
  * `!mm text` / `!mma text` / `mm:` / `mma:` is the opener; a bare `!mma` line
    makes the block under it the opener, paragraphs and all
  * three ways to write follow-ups: keyword lines (`f1 text`, `ppv text`),
    f-prefixes (`f1:`, `fu2.5`, `f3.2`), or plain positional groups separated by
    blank lines (f1, f2, f3, then a `ppv` group and its follow-ups)
  * `::name text` (or `::name` alone over its lines) is a branch's wording for
    the group it sits in
  * any line starting `--` is a comment and dropped (`--idk baby` too); a `---` after a `ppv` fences a multi-line PPV
  * several `!mm` markers in one paste are several masses (triple parse)

Two AHK habits are copied so the answers match: Trim() strips only spaces and
tabs, and the regexes' \\s, \\S and \\d are ASCII (re.ASCII), as in AHK's PCRE.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import masslib as M   # noqa: E402

A = re.ASCII
I = re.ASCII | re.IGNORECASE

# Keyword -> field (keyMap in both main windows).
KEY_MAP = {"!mm": "mass", "!mma": "mass", "mm": "mass", "mma": "mass", "ppv": "ppv_base",
           "ppvfu1": "ppv_f1", "ppvfu2": "ppv_f2", "ppvfu3": "ppv_f3"}
for _g in (1, 2, 3):
    KEY_MAP.update({f"f{_g}": f"fu{_g}", f"f{_g}.5": f"fu{_g}_5", f"f{_g}.7": f"fu{_g}_7",
                    f"f{_g}.1": f"fu{_g}", f"f{_g}.2": f"fu{_g}_5", f"f{_g}.3": f"fu{_g}_7"})
# A leading "word:" is stripped as a label, except a URL scheme's.
PREFIX_EXCEPTIONS = {"http", "https", "ftp", "ftps", "mailto", "tel", "file"}
AHK_CHARS = ["`", '"', ";"]          # backtick first
FU_PARTS = 3

_trim = M._trim


def esc_q(s: str) -> str:
    for ch in AHK_CHARS:
        s = s.replace(ch, "`" + ch)
    return s


def unesc_q(s: str) -> str:
    return s.replace('`"', '"').replace("`;", ";").replace("``", "`")


def strip_prefix(s: str) -> str:
    m = re.match(r"[Ff][Uu]?\s?\d+(?:\.\d+)?[:\s]+", s, I)
    if m:
        return s[m.end():]
    m = re.match(r"\S+:(?![)(])\s*", s, A)
    if m:
        if s[:s.index(":")].lower() in PREFIX_EXCEPTIONS:
            return s
        return s[m.end():]
    return s


def branch_marker(line: str):
    m = re.match(r"::\s*([^\s:][^\s]*)\s*(.*)$", _trim(line), A)
    if not m:
        return None
    return {"name": _trim(m.group(1)), "body": _trim(m.group(2))}


def labelled_line(s: str) -> bool:
    t = _trim(s)
    m = re.match(r"(\S+)", t, A)
    if m and m.group(1).lower() in KEY_MAP:
        return True
    if re.match(r"[Ff][Uu]?\s?\d+(?:\.\d+)?[:\s]", t, I):
        return True
    if re.match(r"ppv(?:[:\s]|$)", t, I):
        return True
    return branch_marker(t) is not None


def strip_bump(line: str) -> str:
    """MassStripBump: `bump` / `(bump)` on a `!mm` line is a team tag (don't unsend
    the previous mass), dropped with the marker. `(bump)` anywhere on the line, a
    bare `bump` only straight after the marker."""
    t = _trim(line)
    if not re.match(r"!?mma?(?:[\s:]|$)", t, I):
        return line
    t = re.sub(r"\s*\(\s*bump\s*\)", "", t, flags=I)
    t = re.sub(r"^(!?mma?\s*:?)\s*bump\b\s*", r"\1 ", t, flags=I)
    return _trim(t)


def mass_header_block(lines: list[str]):
    hi = next((i for i, ln in enumerate(lines) if re.fullmatch(r"!?mm[a]?\s*:?\s*", _trim(ln), I)), None)
    if hi is None:
        return None
    block, stop = [], len(lines)
    for i in range(hi + 1, len(lines)):
        t = _trim(lines[i])
        if re.fullmatch(r"-{3,}", t):
            stop = i + 1
            break
        if t != "" and labelled_line(t):
            stop = i
            break
        block.append(t)
    while block and block[0] == "":
        block.pop(0)
    while block and block[-1] == "":
        block.pop()
    rest = [ln for i, ln in enumerate(lines) if i < hi or i >= stop]
    return {"text": "\r\n".join(block), "rest": rest}


def split_masses(raw: str) -> list[str]:
    """Triple parse: one string per `!mm` / `!mma` marker; fewer than two = [raw]."""
    chunks, cur, pre, seen = [], "", "", 0
    for line in raw.split("\n"):
        if re.match(r"!mma?(?:\s|:|$)", _trim(line), I):
            seen += 1
            if seen > 1:
                chunks.append(cur)
            cur = (pre if seen == 1 else "") + line + "\n"
            continue
        if seen == 0:
            pre += line + "\n"
        else:
            cur += line + "\n"
    if seen < 2:
        return [raw]
    chunks.append(cur)
    return chunks


def fprefix_to_slot(s: str) -> str:
    m = re.match(r"[Ff][Uu]?\s?(\d+)(?:\.(\d+))?[:\s]", s, I)
    if not m:
        return ""
    n, d = m.group(1), m.group(2) or ""
    if d in ("", "1"):
        return "fu" + n
    if d == "2" or d[0] == "5":
        return f"fu{n}_5"
    if d == "3" or d[0] == "7":
        return f"fu{n}_7"
    return ""


def positional_groups(filtered: list[str]):
    """Blank-line groups, honouring `---` multiline fences after a `ppv`."""
    groups, starts, fenced = [], [], set()
    cur, cur_start, prev_fence_end = [], 0, 0
    n = len(filtered)
    fi = 0
    while fi < n:
        fi += 1                                    # 1-based, as in AHK
        t = filtered[fi - 1]
        if re.fullmatch(r"-+", t):
            gather_start, saw_ppv = prev_fence_end + 1, False
            gs = fi - 1
            while gs > prev_fence_end:
                if re.match(r"ppv", filtered[gs - 1], I):
                    gather_start, saw_ppv = gs, True
                    break
                gs -= 1
            if not saw_ppv or len(t) < 3:
                if cur:
                    groups.append(cur)
                    starts.append(cur_start)
                    cur, cur_start = [], 0
                prev_fence_end = fi
                continue
            while groups and starts[-1] >= gather_start:
                groups.pop()
                starts.pop()
            cur, cur_start = [], 0
            block = filtered[gather_start - 1:fi - 1]
            while block and block[0] == "":
                block.pop(0)
            while block and block[-1] == "":
                block.pop()
            if block:
                groups.append(block)
                starts.append(gather_start)
                fenced.add(len(groups))
            prev_fence_end = fi
            continue
        if t == "":
            if cur:
                groups.append(cur)
                starts.append(cur_start)
                cur, cur_start = [], 0
            continue
        if not cur:
            cur_start = fi
        cur.append(t)
    if cur:
        groups.append(cur)
        starts.append(cur_start)
    return groups, fenced


def branch_group_of(field: str) -> str:
    m = re.match(r"fu(\d)", field)
    if m:
        return "fu" + m.group(1)
    return "ppv" if field.startswith("ppv") else ""


class _Fill:
    """One run of FillTab: the record being filled, its branch registry, its warnings."""

    def __init__(self) -> None:
        self.rec = M.blank()
        self.warn: list[str] = []
        self.order: list[str] = []
        self.idx: dict[str, int] = {}

    def branch_slot(self, name: str) -> int:
        key = name.lower()
        if key in self.idx:
            return self.idx[key]
        if len(self.order) >= M.BRANCH_MAX:
            self.warn.append(f"the mass names more than {M.BRANCH_MAX} branches — '{name}' was DROPPED")
            return 0
        self.order.append(name)
        self.idx[key] = len(self.order)
        self.rec[f"br{len(self.order)}_name"] = name
        return len(self.order)

    def add_branch_part(self, name: str, grp: str, body: str) -> None:
        if _trim(body) == "":
            return
        k = self.branch_slot(name)
        if not k:
            return
        f = f"br{k}_{grp}"
        cur = _trim(self.rec[f])
        if cur != "" and len(M.split_parts(cur)) >= FU_PARTS:
            self.warn.append(f"branch '{name}' already has {FU_PARTS} parts for {grp} — '{body[:30]}' was dropped")
            return
        self.rec[f] = _trim(body) if cur == "" else cur + "\r\n" + _trim(body)

    def branch_line(self, t: str, grp: str, cur_br: str, labelled: bool = False) -> tuple[bool, str]:
        """(consumed, new cur_br) — BranchLine with its by-reference argument returned."""
        mk = branch_marker(t)
        if mk:
            if grp == "":
                self.warn.append(f"'::{mk['name']}' appears before any follow-up or ppv line — dropped")
                return True, ""
            if mk["body"] != "":
                self.add_branch_part(mk["name"], grp, mk["body"])
                return True, ""
            return True, mk["name"]
        if labelled:
            return False, ""
        if cur_br != "" and grp != "":
            self.add_branch_part(cur_br, grp, t)
            return True, cur_br
        return False, cur_br

    def ppv_follow_ups(self, groups, gi: int) -> int:
        """gi is 1-based; returns the group index to skip, or 0."""
        if gi + 1 > len(groups):
            return 0
        for si, slot in enumerate(("ppv_f1", "ppv_f2", "ppv_f3"), 1):
            if si > len(groups[gi]):
                break
            self.rec[slot] = strip_prefix(_trim(groups[gi][si - 1]))
        return gi + 1

    def run(self, lines: list[str]) -> None:
        rec = self.rec
        lines = [strip_bump(ln) for ln in lines if not re.match(r"--(?!-)", _trim(ln), A)]
        mass_found = False
        hdr = mass_header_block(lines)
        if hdr:
            rec["mass"] = hdr["text"]
            lines = hdr["rest"]
            mass_found = True

        # ── keyword mode ──
        has_kw = False
        for ln in lines:
            m = re.match(r"(\S+)\s", _trim(ln), A)
            if m and m.group(1).lower() in KEY_MAP and not re.fullmatch(r"!?mm[a]?", m.group(1), I):
                has_kw = True
                break
        if has_kw:
            cur_grp, cur_br = "", ""
            for ln in lines:
                t = _trim(ln)
                if t == "":
                    continue
                # One trailing colon on the label is allowed (`!mm: text`, `ppv:`),
                # as in parser.ahk; before 2026-12-15 `!mm:` lost the mass here.
                m = re.match(r"(\S+?):?(?=\s|$)\s*(.*)", t, A)
                is_lab = bool(m) and m.group(1).lower() in KEY_MAP
                used, cur_br = self.branch_line(t, cur_grp, cur_br, is_lab)
                if used:
                    continue
                if is_lab:
                    field = KEY_MAP[m.group(1).lower()]
                    rec[field] = _trim(m.group(2))
                    cur_grp = branch_group_of(field)
            return

        # ── positional / prefix mode ──
        if not mass_found:
            for ln in lines:
                m = re.match(r"!?mm[a]?[\s:]+\s*(.*)", _trim(ln), I)
                if m:
                    rec["mass"] = _trim(m.group(1))
                    mass_found = True
                    break
        filtered = []
        for ln in lines:
            t = _trim(ln)
            if re.match(r"!?mm[a]?(?:[\s:]|$)", t, I) or re.match(r"fan\s+response[\s:]", t, I):
                continue
            filtered.append(t)
        if not mass_found:
            for i, t in enumerate(filtered):
                if t != "":
                    rec["mass"] = t
                    filtered.pop(i)
                    if len(filtered) > i and filtered[i] == "":
                        filtered.pop(i)
                    break

        # ── prefix mode ──
        if any(t != "" and re.match(r"[Ff][Uu]?\s?\d+", t, I) for t in filtered):
            cur_grp, cur_br = "", ""
            for t in filtered:
                if t == "":
                    continue
                pm = re.match(r"ppv[:\s]+\s*(.*)", t, I)
                slot = "" if pm else fprefix_to_slot(t)
                used, cur_br = self.branch_line(t, cur_grp, cur_br, bool(pm) or slot != "")
                if used:
                    continue
                if pm:
                    cur_grp = "ppv"
                    if _trim(pm.group(1)) != "":
                        rec["ppv_base"] = _trim(pm.group(1))
                    continue
                if slot == "":
                    if re.match(r"[Ff][Uu]?\s?\d+\.\d+", t, I):
                        self.warn.append(f"line SKIPPED, no field for that part (parts are .1/.2/.3 or .5/.7): {t[:60]}")
                    continue
                cur_grp = branch_group_of(slot)
                rec[slot] = strip_prefix(t)
            return

        # ── pure positional mode ──
        groups, fenced = positional_groups(filtered)
        slot_groups = [["fu1", "fu1_5", "fu1_7"], ["fu2", "fu2_5", "fu2_7"], ["fu3", "fu3_5", "fu3_7"]]
        f_idx, skip_idx, prev_br_led = 0, 0, False
        for gi, grp in enumerate(groups, 1):
            if gi == skip_idx:
                continue
            if gi in fenced:
                prev_br_led = False
                out = []
                for i, ln in enumerate(grp):
                    v = _trim(ln)
                    if i == 0:
                        pm = re.match(r"ppv[:\s]+(.*)$", v, I)
                        if pm:
                            v = _trim(pm.group(1))
                        elif re.fullmatch(r"ppv", v, I):
                            v = ""
                    out.append(v)
                rec["ppv_base"] = _join_nonleading(out)
                skip_idx = self.ppv_follow_ups(groups, gi)
                continue
            first = _trim(grp[0])
            if re.match(r"ppv", first, I):
                prev_br_led = False
                parts = []
                pm = re.match(r"ppv\s+(.*)", first, I)
                if pm and _trim(pm.group(1)) != "":
                    parts.append(_trim(pm.group(1)))
                cur_br = ""
                for ln in grp[1:]:
                    t = _trim(ln)
                    if t == "":
                        continue
                    used, cur_br = self.branch_line(t, "ppv", cur_br)
                    if used:
                        continue
                    parts.append(strip_prefix(t))
                rec["ppv_base"] = _join_nonleading(parts)
                skip_idx = self.ppv_follow_ups(groups, gi)
                continue
            is_br_led = branch_marker(first) is not None
            if not (is_br_led and prev_br_led):
                f_idx += 1
            prev_br_led = is_br_led
            if f_idx > 3:
                self.warn.append(f"more than three follow-up groups — group {f_idx} was dropped")
                continue
            slots, base, cur_br = slot_groups[f_idx - 1], 0, ""
            for ln in grp:
                t = _trim(ln)
                if t == "":
                    continue
                used, cur_br = self.branch_line(t, f"fu{f_idx}", cur_br)
                if used:
                    continue
                base += 1
                if base > len(slots):
                    self.warn.append(f"follow-up {f_idx} has more than {len(slots)} lines — '{t[:30]}' was dropped")
                    continue
                rec[slots[base - 1]] = strip_prefix(t)


def _join_nonleading(parts: list[str]) -> str:
    """AHK's `out .= (out != "" ? "`r`n" : "") v`: no separator while out is still empty."""
    out = ""
    for v in parts:
        out += ("\r\n" if out != "" else "") + v
    return out


def fill(lines: list[str]) -> tuple[dict, list[str]]:
    """FillTab on blank boxes: (record, warnings)."""
    f = _Fill()
    f.run(lines)
    return f.rec, f.warn


def parse(raw: str) -> list[tuple[dict, list[str]]]:
    """A paste -> one (record, warnings) per mass, exactly as the Parse button fills them."""
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    chunks = split_masses(raw)
    if len(chunks) >= 2:
        return [fill(c.split("\n")) for c in chunks[:M.SLOTS]]
    return [fill(raw.split("\n"))]


# ─── the Parse button's door in ──────────────────────────────────────────────
# The main window (AHK) asks for a parse in one of two ways, both through files
# so a long paste never meets a pipe or command-line limit:
#   * the runner's `parse <in>|<out>` command, which calls parse_file() in the
#     runner's own process (no Python start-up per press), or
#   * when no runner is up, `pythonw massparse.py <in> <out>`.
# <in> is the paste (UTF-8); <out> gets {"masses": [{"rec": {...}, "warn": [...]}], "total": n}, where
# total counts every mass in the paste, including any past the slot cap.

def parse_file(src: str, dst: str) -> int:
    """Parse the paste in `src`, write the answer to `dst`; returns the mass count."""
    raw = Path(src).read_text(encoding="utf-8-sig")
    norm = raw.replace("\r\n", "\n").replace("\r", "\n")
    out = {"masses": [{"rec": rec, "warn": warn} for rec, warn in parse(raw)],
           "total": max(1, len(split_masses(norm)))}     # masses in the paste, before the cap
    tmp = Path(dst + ".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    tmp.replace(dst)
    return len(out["masses"])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.stderr.write("usage: massparse.py <paste.txt> <answer.json>\n")
        sys.exit(2)
    parse_file(sys.argv[1], sys.argv[2])
