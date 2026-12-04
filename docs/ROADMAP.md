# MMA roadmap

**The one plan.** Merged on 2026-11-29 from every scattered note: `development.md`,
`devnotes.md`, `latest_unbaked_development.md`, the Nov 20 "unfinished work" answers,
`forClaude/tasks.md`, `.claude/Plan.md` + `STATE.md`, the consolidation inventory, the
feature catalogue answers, and the 2026-11-28 session. Those originals are kept word for
word in [reports/](reports/) and in git history (docs/archive, docs/proposals and docs/dev
were deleted 2026-12-04; see [README.md](README.md)). If this file and an old note
disagree, this file wins.

Status words: **done** · **built, not proven live** · **next** · **later** · **idea** · **unsolved** · **dropped**.

---

## 1. Where MMA is going

1. **Chatting agent.** Supervised first, autonomous later. ~90% of the work is mass
   follow-ups; humans keep bundles, prices and angry fans; the AI does sexting only
   ([chatting/chatting-process.md](chatting/chatting-process.md), [chatting/how-to-chat.md](chatting/how-to-chat.md)).
   Data today: enough for your *voice* (28,500 distinct sent messages), not yet for an
   agent that chats alone (~270 real threads). The 206 OBS recordings are the biggest
   untapped source.
2. **lore_gatherer (#1 priority since 2026-11-20).** Read a fan's whole chat and tell
   you who he is, quick (during a shift) or deep (off shift, many windows). Spec:
   `docs/archive/2026-11-20-unfinished-work-answers.md`, decisions: `docs/proposals/lore-gatherer.md`
   (both in git history). Built as `__lore`.
3. **fandata (#2).** Farmolijer/baller-DB reborn locally: every chat recorded per fan,
   farm logging, farm reminders, maybe Discord messages. Plan:
   `docs/proposals/fan-memory.md` (git history). Base built: fan recorder + `D:\FanData`.
4. **The Python move.** AHK keeps the *hands* (hotkeys, hotstrings, sending, click wall,
   model select). Python takes the *eyes* (all screen reading, through Screen Map), the
   *data*, and every *window* (as local web pages like TestFlow and the Debug Suite).
   Moved piece by piece; every step leaves MMA working.
   **The plan (inventory, five phases, gates, measures):**
   <https://claude.ai/artifact/VBFZV8c75uEn8KVr384p7L>
5. **Private code.** The last public version is branch `fallback-2026-11-28` / tag
   `fallback-public-final`. New work stays private (mmParser to be made private).

---

## 2. What's next: the todo board

Since 2026-11-29 the live list (next, later, ideas, things to try, your verdicts, and a
thread per item) is the **todo board**: <https://claude.ai/artifact/K2ai16ELJydh1m8Sa7zYEP>
(page source [todo.html](todo.html)). This file keeps the direction (§1), the hard no's
(§6, §7) and what got done (§8). The old next/later/ideas lists are in git history.

How work flows (idea, questions, proposal, your yes, build, try, usage check a week
later): [Vibecoding MMA, lazy edition](https://claude.ai/artifact/Vbr3msf8s3ETZbnm4Hw9i2).

---

## 6. Unsolved — do not build

- **Ramp mode.** Four failed designs. Ask "Silly, teach me how you actually chat" first
  (`docs/proposals/ramp.md`, git history).

## 7. Decided and dropped

| What | Why |
|---|---|
| macOS support | dropped (Nov 2026) |
| WebView windows | **deleted 2026-12-04** ("forget every webview page, all trash"); windows are Win32, a Python/HTML window only as a 1:1 copy or an approved design |
| Cloud OCR | never: "out, never upload" |
| Reading Infloww internals (DOM/CDP/network) | never: pixels only |
| Identifying models by avatar | never: by NAME only |
| Branch builder | removed 2026-11-28 ("could be revisited sometime": see [features.html](features.html)) |
| AFK click, old unread pinger | removed 2026-11-28 (AFK to be reworked, see §5) |
| Numbered model keys | **kept on purpose**: the fallback when shared keys fail, and per-model manual keys some people prefer |

---

## 8. Done (recent)

| Date | What |
|---|---|
| 2026-12-04 pm (work copy) | Next follow-up proven on real chats (95% agree, 0 wrong); Unsend last on Screen Map, any window size; `mma.db` (sales + every PPV, search, his-words suggest); `__sales`; `_200`; `__dig` MM Archeologist (Discord search); scripting tool (`__scriptrec`, `script:` shortcuts); profiles carry the whole config; `__revolver`; runner toggle tools. Report: [reports/2026-12-04-while-you-were-away.html](reports/2026-12-04-while-you-were-away.html) |
| 2026-12-04 (work copy) | Every WebView page wiped (main window shell, Settings, hotkey editor, Activity chart, Chat simulator, the Python hub); Win32 Hotkeys, Hotstrings and Payout calculator back; dead probes gone; docs cut to the plan, the features list and the user guides ([features.html](features.html)) |
| 2026-11-30 (work copy) | Windows in Python: Activity chart, payout calculator, chat simulator (old AHK windows moved to `retired/`); mass library, parser, archive and Export in Python with parity tests; **Parse button uses the Python parser** (kill switch `MassParser=ahk`); **one window host** for every Python window; **one Python logger** (`mmalog.py`, mma.log's shape, crashes alone in error_log.txt) and a quiet mma.log (today's 72,753 lines → ~1,600); **one Python message sender** (`mmamsg.py`, numbers from `messages.ahk`); usage log counts Python windows. Report: <https://claude.ai/artifact/JdRimUQCLs8bLS5AnFCsyE> |
| 2026-11-29 (pm) | OCR reader v3 live (Inter + Roboto + Segoe, 210 emoji); click wall and next follow-up through Screen Map; `__idea`; one-shot editable follow-up key; archive re-enabled; Morgan merged into CIN; fan recorder only files known models; message scripts in `userdata/hotstrings/`; **userdata in four folders** (config, data, live, cache; `settings.cfg`); `__menu` (Actions menu ranked by use); OBS recording check; todo board + vibecode guide |
| 2026-11-29 | `f1.1/.2/.3` = parts 1/2/3; triple parse (several `!mm` masses in one paste → the current model's mass 1, 2, 3, saved); Profiles (`__profile`); docs reorganised into this structure; userdata mapped + leftovers retired; Screen Map snaps misread model names; Variants-window crash fixed; parser warns on skipped `f1.1` lines; first live shift on Screen Map detection analysed |
| 2026-11-28 | Screen Map owns model detection + wrong-model guard; PC-wheeze fix; parser `---` fix; Debug Suite; OCR to clipboard; clipboard history; usage log; auto anti-CC + `__acc`; pitches → hotstrings; Branch builder / AFK / pinger removed; Ollama CPU cap; public fallback |
| 2026-11-27/28 | Screen Map step 0; Infloww OCR reader; `__lore` rebuilt on pixel stitching; Ghost OCR |
| 2026-11 | Fan recorder, `__lore`, Fan Viewer, video → chat (2.1.0); purchase sound (2.0.6) |

Full history: [../CHANGELOG.md](../CHANGELOG.md).
