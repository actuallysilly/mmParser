"""
autoword — configuration.

Every knob lives in userdata\\config\\autoword.ini, never in code. The file is written
with commented defaults the first time the service starts, so the ini itself is
the documentation and nothing has to be edited here to retune the feature.

The two mode knobs are the reason this file exists: `predict` and `render` each
select a strategy class at startup, so adding a mode never touches the engine.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[4] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import configparser
from dataclasses import dataclass, field
from pathlib import Path
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[4] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

MMA_ROOT = Path(__file__).resolve().parents[4]
MMA_USERDATA = UD.USERDATA
MMA_DEBUGLOGS = MMA_ROOT / "userdata" / "debuglogs"
INI = UD.AUTOWORD_INI

# [Suggest] StopWords when the ini has none; the same list DEFAULT_INI writes.
DEFAULT_STOP_WORDS = "i, me, my, myself, we, our, ours, you, your, yours, yourself, he, him, his, she, her, hers, it, its, they, them, their, what, which, who, whom, this, that, these, those, am, is, are, was, were, be, been, being, have, has, had, having, do, does, did, doing, a, an, the, and, but, if, or, because, as, until, while, of, at, by, for, with, about, against, between, into, through, during, before, after, above, below, to, from, up, down, in, out, on, off, over, under, again, further, then, once, here, there, when, where, why, how, all, any, both, each, few, more, most, other, some, such, no, nor, not, only, own, same, so, than, too, very, can, will, just, should, now, i'm, you're, it's, that's, don't, can't, i'll, im, u, ur, dont, ill"

DEFAULT_INI = """\
; autoword — next-word suggestions while you type.
; Written automatically with defaults. Edit freely; the service re-reads it on
; start. Delete the file to get these defaults back.

[Mode]
; what to predict:  nextword | completion | both
;   nextword   after MinChars of a word, suggest the whole word from context
;   completion complete the word you are typing, ignoring context
;   both       nextword, falling back to completion when context is unknown
Predict = nextword

; how to show it:  off | strip | ghost
;   off    predict but draw nothing — writes what it WOULD have said to
;          debuglogs\\autoword_shadow.log so accuracy can be measured before
;          committing to any UI. Start here.
;   strip  small always-on-top row of suggestions near the message box
;   ghost  grey text at the caret (not implemented yet — see README)
Render = off

[Suggest]
; characters of the target word typed before suggesting. 1 is the measured
; sweet spot: 0 fires on every word and is right 15% of the time, 1 is right
; 35%, 2 is right 45% but you have already typed most of a 3.7-char word.
MinChars = 1

; how many candidates to offer. Measured keystroke saving: 1 -> 14.8%,
; 2 -> 17.0%, 3 -> 17.6%, 5 -> 17.8%. Past 3 you are paying attention for
; nothing.
ListSize = 3

; never suggest unless it saves at least this many characters. Accepting costs
; one keystroke, so the payoff is (word - what you have typed) - 1 and it shrinks
; as you type. Threshold the SAVING, not the word length.
;
; Raising this looks like it should trade saving for precision. It does the
; opposite — measured held-out, both get worse, because the short words it cuts
; (`to`, `so`, `me`, `it`) are the most predictable words in the corpus:
;
;     MinSaving 1   20.5% saved   46.3% precision   <- default
;     MinSaving 2   18.5%         37.7%
;     MinSaving 3   12.7%         25.0%
;     MinSaving 4    6.0%         14.5%
MinSaving = 1

; drop candidates below this share of the context's total count
MinProbability = 0.03

; rank real words above stop words (to, the, you, it, and...). Half of what you
; type is ~60 short words that are quicker to type than to pick, so the list is
; better spent on the longer words you would actually take.
;   off      plain ranking
;   empty    only while no letter of the word is typed yet (needs MinChars = 0
;            to show anything there); once you type a letter it ranks as usual
;   always   before and after the first letter
; Each candidate's probability is multiplied by StopWordWeight or
; ContentWordWeight and the list is re-sorted: a stop word still wins when it
; is far more likely, it just no longer wins every close call.
PreferContentWords = off
StopWordWeight = 0.3
ContentWordWeight = 2.0
; what counts as a stop word. Comma separated, lowercase.
StopWords = i, me, my, myself, we, our, ours, you, your, yours, yourself, he, him, his, she, her, hers, it, its, they, them, their, what, which, who, whom, this, that, these, those, am, is, are, was, were, be, been, being, have, has, had, having, do, does, did, doing, a, an, the, and, but, if, or, because, as, until, while, of, at, by, for, with, about, against, between, into, through, during, before, after, above, below, to, from, up, down, in, out, on, off, over, under, again, further, then, once, here, there, when, where, why, how, all, any, both, each, few, more, most, other, some, such, no, nor, not, only, own, same, so, than, too, very, can, will, just, should, now, i'm, you're, it's, that's, don't, can't, i'll, im, u, ur, dont, ill

; type the word with no keypress at all when it is obvious: when NO other word
; in your corpus has ever followed this context with this prefix, you have typed
; this many characters of it, and it has been seen AutoCompleteSeen times.
; 0 = off, and off is the shipped default — this one writes into a live message.
;
; "Obvious" is uniqueness, not probability. Measured held-out on 5 unseen days,
; a probability gate is a bad one (p >= 0.9 after one character is still wrong
; 37% of the time). Having no alternative at all is a good one:
;
;     chars  seen   fires/day  right   wrong/day
;       3     3        841     95.4%      39
;       3     5        609     97.2%      17     <- a sane place to start
;       3    10        391     98.1%       7
;       2     5        454     94.0%      27
;
; Typing the rest of the word yourself is free — those keystrokes are swallowed
; because the letters are already on screen. Backspace immediately after takes
; the whole insertion back and stops it re-firing on that word.
AutoCompleteChars = 0
AutoCompleteSeen = 5

; wait until you have stopped typing for this many milliseconds before it types
; anything. 0 = the instant it decides, which is what produced `feelinging`:
; the decision is made a keystroke or two behind your fingers, so `feel` -> `ing`
; arrived after you had already typed the `i` yourself. A gap in your typing is
; the only moment nothing of yours is in flight — and the only moment you would
; notice a word appear. Mid-word gaps are rarely over 200ms even at speed, so
; 250 costs you almost no completions; raise it if you still get caught out,
; lower it if completions feel late.
AutoCompleteIdleMs = 250

; never extend a word you had already finished. `do` -> `does`, `you` -> `your`,
; `leg` -> `legs`, `nothing` -> `nothingness`: right most of the time and still
; wrong to do, because you were done — you just had not typed the space yet.
; A word counts as finished when the Windows dictionary knows it AND either the
; completion only adds a suffix, or you demonstrably type it on its own (`you`
; 10,189 times against `your` 2,267). Both halves are needed: the dictionary
; alone calls `jus`, `wan` and `nee` words, and your own counts alone cannot,
; because the typelog leaves truncation debris that looks like short words.
; Fragments are untouched — `jus` -> `just`, `wou` -> `would`, `thi` -> `this`.
AutoCompleteOnlyFragments = true

; and never these, whatever the rules above decide. Comma separated, and it is
; the finished word that goes here, not what you typed: `does, your, legs`.
; userdata\\data\\ai\\autoword\\vocabulary.tsv lists every word you use, commonest first —
; that is the file to skim when this list needs adding to.
AutoCompleteNever =

[Keys]
; accept the highlighted candidate. Swallowed only while a suggestion is on
; screen, so Tab still tabs everywhere else.
Accept = tab
; move the highlight down the list; wraps. Must NOT be the same key as Accept —
; one keydown cannot mean both "move the highlight" and "take it", and if they
; match, cycling is disabled and only the first candidate is reachable.
; Accepting rank k therefore costs k presses, which is what the saving table in
; the README is measured against.
; Recognised: tab, shift+tab, ctrl+tab. Empty turns cycling off.
Cycle = shift+tab

[Reword]
; Ctrl+Tab on the word you have just typed offers other words for it —
; `touched` -> `caressed`, `stroked`, `grazed`. Tab takes the highlighted one,
; Ctrl+Tab again moves the highlight, Esc puts the list away, and typing
; anything at all forgets it. Nothing is written until you take one.
;
; Swallowed only when there is something to offer, so Ctrl+Tab keeps doing
; whatever it normally does in the app the rest of the time. Empty = off.
Key = ctrl+tab

; how many alternatives to offer. Rank k costs k presses of Ctrl+Tab, but the
; whole list is on screen either way, so this is about what you can read at a
; glance rather than what you can reach.
ListSize = 5

; the words themselves live in userdata\\data\\ai\\autoword\\reword.txt — one group per
; line, comma separated, symmetric, written with a starter set the first time
; the service runs. Edit it freely; it is re-read on start.

[Scope]
; only suggest while one of these is the foreground process (comma separated).
; Empty = everywhere.
Processes = infloww.exe
; also suggest in any window whose title contains one of these (comma separated).
; Mockfloww, the local Infloww clone in src\\ai\\chat_lab\\mockfloww (it replaced TestFlow),
; runs as pythonw.exe and is let in this way instead of by process.
Titles = Mockfloww

[Model]
; rebuild the n-gram model from the typelog corpus on every start. The corpus is
; ~190k words and trains in a couple of seconds, so this is usually fine.
RetrainOnStart = true
; extra corpus files (one sentence per line) to train on, comma separated
ExtraCorpora =
; what the n-gram learns from:
;   repaired  userdata\\data\\ai\\corpus\\repaired (the merged, repaired old logs) plus the
;             new typelog's sent messages - the default
;   legacy    the old raw keystroke dumps, repaired on the fly. They are full of
;             deleted drafts; kept only to compare against
Corpus = repaired
; which model ranks the suggestions:
;   ngram   counts of what you typed after the last two words (fast, no extras)
;   lm      a fine-tuned language model re-ranks the n-gram's candidates using
;           the whole sentence and your previous message. Needs autoword's .venv
;           (requirements-lm.txt) and an NVIDIA GPU; falls back to ngram without
;   shadow  shows the n-gram's suggestions, runs the LM silently beside them and
;           logs both hit rates to debuglogs\\autoword_lm_shadow.log
Predictor = ngram
; the fine-tuned model folder, relative to the MMA folder or absolute
LmPath = userdata\\data\\ai\\corpus\\models\\qwen05-ft
; how much the n-gram counts in the mix: LM + weight * log(n-gram)
LmWeight = 0.5
; what the language model reads before the message you are typing:
;   typed   your previous sent message, as you typed it
;   chat    the open chat's last few bubbles, fan and model, as the chat reader
;           OCR'd them (userdata\\internals\\chat_now.json). Needs Settings > Features >
;           "Chat reader" on; falls back to typed whenever its read is missing
;           or for another window. Only lm and shadow use it.
Context = typed

[Strip]
; where the strip sits:
;   click   above the line you last clicked on in the window, sliding right as
;           you type so it stays over the word. Rough: it counts characters, it
;           does not see the text, so it drifts on long lines and wraps.
;   window  a fixed spot: the window's bottom-left plus OffsetX / OffsetY
Follow = click
; position is relative to the foreground window, in pixels. With Follow = click,
; OffsetX is where the message box's text starts (clicks left of it, on the fan
; list, are ignored) and OffsetY is only used until the first click.
OffsetX = 40
OffsetY = -90
; Follow = click: the average width of one typed character, and the gap between
; the strip and the line. Raise CharWidth if the strip lags behind the word.
CharWidth = 8
Gap = 10
FontSize = 11
FontName = Segoe UI
Background = #202020
Foreground = #b0b0b0
Highlight = #ffffff
"""


@dataclass
class Config:
    predict: str = "nextword"
    render: str = "off"

    min_chars: int = 1
    list_size: int = 3
    min_saving: int = 1
    min_probability: float = 0.03
    auto_chars: int = 0
    auto_seen: int = 5
    auto_idle_ms: int = 250
    auto_only_fragments: bool = True
    auto_never: list[str] = field(default_factory=list)
    prefer_content: str = "off"           # off | empty | always
    stop_weight: float = 0.3
    content_weight: float = 2.0
    stop_words: list[str] = field(default_factory=lambda: _csv(DEFAULT_STOP_WORDS))

    accept_key: str = "tab"
    cycle_key: str = "shift+tab"
    reword_key: str = "ctrl+tab"
    reword_list_size: int = 5

    processes: list[str] = field(default_factory=lambda: ["infloww.exe"])
    titles: list[str] = field(default_factory=lambda: ["Mockfloww"])

    retrain_on_start: bool = True
    extra_corpora: list[str] = field(default_factory=list)
    corpus: str = "repaired"
    predictor: str = "ngram"
    lm_path: str = r"userdata\data\ai\corpus\models\qwen05-ft"
    lm_weight: float = 0.5
    lm_context: str = "typed"

    strip_offset_x: int = 40
    strip_offset_y: int = -90
    strip_follow: str = "click"
    strip_char_width: float = 8
    strip_gap: int = 10
    strip_font_size: int = 11
    strip_font_name: str = "Segoe UI"
    strip_bg: str = "#202020"
    strip_fg: str = "#b0b0b0"
    strip_hl: str = "#ffffff"


def _csv(raw: str) -> list[str]:
    return [p.strip() for p in raw.split(",") if p.strip()]


def _prefer(raw: str) -> str:
    """PreferContentWords: off | empty | always. It started as a true/false
    switch, so those still mean always and off."""
    v = raw.strip().lower()
    if v in ("1", "true", "yes", "on", "always"):
        return "always"
    return "empty" if v == "empty" else "off"


def load(path: Path = INI) -> Config:
    """Read the ini, writing it with defaults first if it is missing.

    A malformed ini must never take the service down — it falls back to defaults
    and the caller logs it, the same rule clean.py uses for overrides.ini.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_INI, encoding="utf-8")

    cp = configparser.ConfigParser(strict=False, inline_comment_prefixes=(";",))
    try:
        cp.read_string(path.read_text(encoding="utf-8-sig", errors="replace"))
    except configparser.Error:
        return Config()

    def get(sec, key, fallback):
        try:
            return cp.get(sec, key)
        except (configparser.NoSectionError, configparser.NoOptionError):
            return fallback

    def num(sec, key, fallback, cast=int):
        try:
            return cast(get(sec, key, fallback))
        except (TypeError, ValueError):
            return fallback

    return Config(
        predict=get("Mode", "Predict", "nextword").strip().lower(),
        render=get("Mode", "Render", "off").strip().lower(),
        min_chars=num("Suggest", "MinChars", 1),
        list_size=max(1, num("Suggest", "ListSize", 3)),
        min_saving=num("Suggest", "MinSaving", 1),
        min_probability=num("Suggest", "MinProbability", 0.03, float),
        auto_chars=max(0, num("Suggest", "AutoCompleteChars", 0)),
        auto_seen=max(1, num("Suggest", "AutoCompleteSeen", 5)),
        auto_idle_ms=max(0, num("Suggest", "AutoCompleteIdleMs", 250)),
        auto_only_fragments=get("Suggest", "AutoCompleteOnlyFragments", "true")
        .strip().lower() in ("1", "true", "yes", "on"),
        auto_never=[w.lower() for w in _csv(get("Suggest", "AutoCompleteNever", ""))],
        prefer_content=_prefer(get("Suggest", "PreferContentWords", "off")),
        stop_weight=num("Suggest", "StopWordWeight", 0.3, float),
        content_weight=num("Suggest", "ContentWordWeight", 2.0, float),
        stop_words=[w.lower() for w in _csv(get("Suggest", "StopWords", DEFAULT_STOP_WORDS))],
        accept_key=get("Keys", "Accept", "tab").strip().lower(),
        cycle_key=get("Keys", "Cycle", "shift+tab").strip().lower(),
        reword_key=get("Reword", "Key", "ctrl+tab").strip().lower(),
        reword_list_size=max(1, num("Reword", "ListSize", 5)),
        processes=[p.lower() for p in _csv(get("Scope", "Processes", "infloww.exe"))],
        titles=_csv(get("Scope", "Titles", "Mockfloww")),
        retrain_on_start=get("Model", "RetrainOnStart", "true").strip().lower()
        in ("1", "true", "yes", "on"),
        extra_corpora=_csv(get("Model", "ExtraCorpora", "")),
        corpus=get("Model", "Corpus", "repaired").strip().lower(),
        predictor=get("Model", "Predictor", "ngram").strip().lower(),
        lm_path=get("Model", "LmPath", r"userdata\data\ai\corpus\models\qwen05-ft").strip(),
        lm_weight=num("Model", "LmWeight", 0.5, float),
        lm_context=get("Model", "Context", "typed").strip().lower(),
        strip_offset_x=num("Strip", "OffsetX", 40),
        strip_offset_y=num("Strip", "OffsetY", -90),
        strip_follow=get("Strip", "Follow", "click").strip().lower(),
        strip_char_width=num("Strip", "CharWidth", 8, float),
        strip_gap=num("Strip", "Gap", 10),
        strip_font_size=num("Strip", "FontSize", 11),
        strip_font_name=get("Strip", "FontName", "Segoe UI"),
        strip_bg=get("Strip", "Background", "#202020"),
        strip_fg=get("Strip", "Foreground", "#b0b0b0"),
        strip_hl=get("Strip", "Highlight", "#ffffff"),
    )


def save_keys(section: str, values: dict[str, object], path: Path = INI) -> None:
    """Set keys in one section of the ini, in place: comments, order and the
    other keys stay as they are, a missing key goes at the end of its section,
    and a byte-order mark the file had is kept. For what the service changes on
    its own (the strip dragged somewhere) — everything else is hand-edited or
    written by MMA's Settings."""
    raw = path.read_bytes() if path.exists() else b""
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig", errors="replace")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    todo = {k.lower(): (k, v) for k, v in values.items()}
    start = end = None
    for i, line in enumerate(lines):
        t = line.strip()
        if t.startswith("[") and t.endswith("]"):
            if start is not None and end is None:
                end = i
            if t[1:-1].strip().lower() == section.lower():
                start = i
            continue
        if start is not None and end is None and "=" in t and not t.startswith(";"):
            key = t.split("=", 1)[0].strip().lower()
            if key in todo:
                k, v = todo.pop(key)
                lines[i] = f"{k} = {v}"
    if start is None:
        lines += ["", f"[{section}]"]
        end = len(lines)
    elif end is None:
        end = len(lines)
    # new keys go after the section's last non-blank line
    at = end
    while at > (start or 0) + 1 and not lines[at - 1].strip():
        at -= 1
    lines[at:at] = [f"{k} = {v}" for k, v in todo.values()]
    out = nl.join(lines) + nl
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8"))
