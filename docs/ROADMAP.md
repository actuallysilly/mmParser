# MMA roadmap

**The one plan.** Merged on 2026-11-29 from every scattered note: `development.md`,
`devnotes.md`, `latest_unbaked_development.md`, the Nov 20 "unfinished work" answers,
`forClaude/tasks.md`, `.claude/Plan.md` + `STATE.md`, the consolidation inventory, the
feature catalogue answers, and the 2026-11-28 session. Those originals are kept word for
word in [archive/](archive/) and [reports/](reports/). If this file and an old note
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
   [archive/2026-11-20-unfinished-work-answers.md](archive/2026-11-20-unfinished-work-answers.md),
   decisions: [proposals/lore-gatherer.md](proposals/lore-gatherer.md). Built as `__lore`.
3. **fandata (#2).** Farmolijer/baller-DB reborn locally: every chat recorded per fan,
   farm logging, farm reminders, maybe Discord messages. Plan:
   [proposals/fan-memory.md](proposals/fan-memory.md). Base built: fan recorder + `D:\FanData`.
4. **The Python move.** AHK keeps the *hands* (hotkeys, hotstrings, sending, click wall,
   model select). Python takes the *eyes* (all screen reading, through Screen Map), the
   *data*, and every *window* (as local web pages like TestFlow and the Debug Suite).
   Moved piece by piece; every step leaves MMA working.
5. **Private code.** The last public version is branch `fallback-2026-11-28` / tag
   `fallback-public-final`. New work stays private (mmParser to be made private).

---

## 2. Proven on 2026-11-29? Check these first

| What | State | How to check |
|---|---|---|
| Model detection via Screen Map + wrong-model guard | **proven live** in the 2026-11-29 morning shift: 108 shared-key sends; 60 resolved CIN/HAIL correctly, the guard stopped 6 wrong-model sends right after model switches; 4 HAIL presses failed on the misread "Hall" (fixed same day: near-miss names snap to the known model) | Debug Suite ▸ Status |
| Profiles (`__profile`) | built, migration tested | `__profile` lists "Silly"; New profile… for your friend |
| Parser: `---` separator | done, tested on the real mass | paste a mass ending in `---` |
| `__lore` past big PPVs (playing preview / chat jump) | built, simulated; not re-run live | `__lore` on a fan with a video PPV |
| Clipboard history, OCR to clipboard, Debug Suite | built | Ctrl+Win+V · Ctrl+Shift+Win+R · Ctrl+Shift+Win+K (moved off +B 2026-11-29: Windows owns it) |

If the shared keys do nothing: Settings ▸ Features ▸ untick **Screen Map** (the old detector returns).

---

## 2½. Questions waiting for you

1. **Make mmParser private** so the work can be pushed (nothing new is on GitHub).
2. ~~`f1.1` meaning~~ decided: 1st part (done). ~~Triple parse slots~~ decided: current model, tabs 1-2-3 (done).
4. **Roboto:** OK to download the font and retrain the OCR reader on Infloww's real chat font?
5. **`userdata/cache/ocr_synth/`** (~250,000 generated images, regenerable): delete, or move off to another drive?
6. **Stray fan folders** `D:\FanData\Morgan`, `HaIL`: merge into CIN/HAIL (shown to you first)?
7. **Cloud AI:** may fan chats leave the PC at all?
8. Design sessions: keyboard navigation workflow; AFK rework.

## 3. Next, in order

1. **Your morning check** (table above); fix whatever it shows first.
2. **Next follow-up, reliable.** If unsure it does nothing and shows a tooltip. (Catalogue answer.)
3. **Click wall through Screen Map.** Its window lookup fails ~84×/min today (the background
   publisher); "works but somewhat inconsistent".
4. **Parser:** `f1.1` / `f1.2` / `f1.3` are silently dropped (only `.5`/`.7` work), known
   since July ([archive/2026-07-29-what-2.0-needed.md](archive/2026-07-29-what-2.0-needed.md)).
   **Triple parse:** several `!mm`/`!mma` masses in one paste → sequential slots
   *(waiting: which slots? the current model's mass tabs 1–3?)*.
5. **Archive** stopped saving new masses (CIN stuck at 313).
6. **Editable-send button** instead of a Settings toggle.
7. **Quick access for forgotten keys.** "A lot of the features got buried because I forgot
   the hotkey" — the Quick Actions menu exists but is itself forgotten. A typed `__menu` /
   one well-known key that lists everything, plus buttons for typed shortcuts.
8. **Automation toolkit:** sales tally (important), unsend (doesn't work), fast Infloww actions.
9. **TestFlow modes:** manual review + on-demand notes / AI arena (bots talk) / fan view;
   and a faithful copy of Infloww's look. Today it opens straight into the arena.
10. **Python hub:** Settings, Tools, Hotkeys and the other windows as web pages; retire the
    duplicate WebView/Classic AHK windows (16,700 lines).

## 4. Later

- **Screen readers onto Screen Map**, one by one: stats overlay, reply timers, next follow-up,
  Discord import, then retire their own geometry (the root of "geometry keeps tripping us").
- **OCR:** retrain the Infloww reader on Roboto (Infloww's real chat font) *(waiting for your OK
  to download Roboto)*; emojis are recognised as ◆ only; live chat reader onto the new reader.
- **Video → chat on the pixel-stitch core**, then mine the 206 recordings for agent data.
- **Fan identity:** chat-list @handle roster; merge the stray `D:\FanData\Morgan` and `HaIL`
  folders (show you first).
- **Fansly detector:** Fansly stays. Today it can only see the selected row
  ([dev/fansly-matcher-wip.md](dev/fansly-matcher-wip.md)); needs a Fansly screen session.
- **Stats overlay** (PPV/fans ratio is a key shift health number) — small rework, low priority.
- **Reply timers** — heavy rework.
- **Tab bars** — solid idea, underbaked and heavy; add "star a tab" that follows it as it moves.
- **Timer / payout calculator** — underbaked.
- **Activity tracker** — rewrite from scratch.
- **Hotstrings:** "replace follow-up" takes 4 windows → one "are you sure"; an AI pass to build
  a common hotstring corpus; overloads + expiring keys are fine.
- **Capitalizer** — deprecated; maybe a small string-tools library later.
- **MM Gatherer** — never tested; use Discord's `!mm` search panel ([img](img/mm_gatherer_1.png)).
- **OBS auto-record** — add a log line when it starts/skips/fails (one day had no recording).
- **AI:** try Artemis at 3-bit (IQ3, ~12 GB, fits the GPU, 5–10× faster) in a blind test;
  cloud AI only if fan chats may leave the PC *(your call)*.

## 5. Ideas (need a design session with you first)

- **Keyboard workflow** for moving around Infloww (today's nav keys use absolute positions and are broken).
- **AFK rework:** Infloww goes idle at 15 min and alerts your supervisor → idle-proof trivial
  actions, count unreads, alert when an important fan answers ("sometimes I like to nap").
- **A scripting tool** to replace the old recorded click sequences.
- **MMA lite:** a small public core (parse, models, detection, import, hotstrings) beside the
  private full MMA ([archive/2026-10-22-infloww-clone-and-repo-split.md](archive/2026-10-22-infloww-clone-and-repo-split.md)).

## 6. Unsolved — do not build

- **Ramp mode.** Four failed designs. Ask "Silly, teach me how you actually chat" first
  ([proposals/ramp.md](proposals/ramp.md)).

## 7. Decided and dropped

| What | Why |
|---|---|
| macOS support | dropped (Nov 2026) |
| WebView AHK windows | shelved; new windows are Python web pages |
| Cloud OCR | never: "out, never upload" |
| Reading Infloww internals (DOM/CDP/network) | never: pixels only |
| Identifying models by avatar | never: by NAME only |
| Branch builder | removed 2026-11-28 ("could be revisited sometime": [dev/decisions.md](dev/decisions.md) §9) |
| AFK click, old unread pinger | removed 2026-11-28 (AFK to be reworked, see §5) |
| Numbered model keys | **kept on purpose**: the fallback when shared keys fail, and per-model manual keys some people prefer |

---

## 8. Done (recent)

| Date | What |
|---|---|
| 2026-11-29 | `f1.1/.2/.3` = parts 1/2/3; triple parse (several `!mm` masses in one paste → the current model's mass 1, 2, 3, saved); Profiles (`__profile`); docs reorganised into this structure; userdata mapped + leftovers retired; Screen Map snaps misread model names; Variants-window crash fixed; parser warns on skipped `f1.1` lines; first live shift on Screen Map detection analysed |
| 2026-11-28 | Screen Map owns model detection + wrong-model guard; PC-wheeze fix; parser `---` fix; Debug Suite; OCR to clipboard; clipboard history; usage log; auto anti-CC + `__acc`; pitches → hotstrings; Branch builder / AFK / pinger removed; Ollama CPU cap; public fallback |
| 2026-11-27/28 | Screen Map step 0; Infloww OCR reader; `__lore` rebuilt on pixel stitching; Ghost OCR |
| 2026-11 | Fan recorder, `__lore`, Fan Viewer, video → chat (2.1.0); purchase sound (2.0.6) |

Full history: [../CHANGELOG.md](../CHANGELOG.md).
