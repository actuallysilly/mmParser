# MMA docs — start here

Reorganised 2026-11-29. Every document MMA has, by what it is for.

| Start with | |
|---|---|
| **[ROADMAP.md](ROADMAP.md)** | The one plan: where MMA is going, what's next, known bugs, what was dropped. |
| **[FEATURES.html](FEATURES.html)** | Every feature, why it exists, its health, and the debt ranked by real usage. |
| **[reports/2026-11-28-session-report.html](reports/2026-11-28-session-report.html)** | The latest session: what changed and the morning check. |

## [user/](user/) — using MMA
- [guide.html](user/guide.html) — the full guide (the main window's **How to Use** button opens it)
- [mass-format.md](user/mass-format.md) — how to write a mass so the parser reads it
- [shift-capture-guide.html](user/shift-capture-guide.html) — recording shifts and turning video into chats

## [chatting/](chatting/) — how you chat, and what the AI may do
- [chatting-process.md](chatting/chatting-process.md) — **your** spec for every AI chatting feature
- [how-to-chat.md](chatting/how-to-chat.md) — Claude's understanding of how you chat, for you to check
- [ai-dev-phase-requirements.md](chatting/ai-dev-phase-requirements.md) — hardware and model limits for the AI phase
- [nlp-in-mma.html](chatting/nlp-in-mma.html) — how language models fit into MMA (long read)

## [proposals/](proposals/) — plans not built yet
Index with statuses: [proposals/README.md](proposals/README.md) (Screen Map, fan memory,
lore_gatherer decisions, OCR capture, hotstring search, reply time, snapping, ramp ⚠ unsolved).

## [reports/](reports/) — dated reports, newest last
Session and test reports. Four of them (`*-lore-report`, `*-ocr-report`, `*-ocr-lesson`,
`*-ocr-answers`) contain fan data and stay **on this PC only** (gitignored).
[2026-11-28-catalogue-answers.md](reports/2026-11-28-catalogue-answers.md) is your verdict on
every feature: the to-do list behind the roadmap.

## [dev/](dev/) — how the code works
- [ARCHITECTURE.md](dev/ARCHITECTURE.md) — what is where, present tense
- [decisions.md](dev/decisions.md) — why things are the way they are (the record of arguments)
- [devguide/](dev/devguide/index.html) — a 12-chapter developer course ([cover](dev/devguide/cover.html), [learning path](dev/devguide/learning-path.html))
- [traps-dpi-ocr-tooling.md](dev/traps-dpi-ocr-tooling.md) — the DPI root cause, past OCR bugs, tooling traps (was `devnotes.md`)
- [screen-automation-lessons.txt](dev/screen-automation-lessons.txt) — what worked and didn't when automating a chat app's screen
- [fansly-matcher-wip.md](dev/fansly-matcher-wip.md) — the paused Fansly detector work
- [ahk-gui.html](dev/ahk-gui.html) — AHK v2 GUI, the advanced bits
- Next to the code: `src/services/automation/UI-ELEMENT-MAP.md` (Infloww's screen measured), `src/services/*/README.md`, `tools/*/README.md`.

## [archive/](archive/) — kept word for word, not current
Old notes and finished or superseded proposals, named by date. Their still-open points are
in the roadmap.

## Outside docs/
- [../README.md](../README.md) — install and run
- [../CHANGELOG.md](../CHANGELOG.md) — every release
- `src/services/llm/prompts/` — the AI's prompts (part of the code, not docs)
