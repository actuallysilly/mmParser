# MMA docs — start here

Cut down 2026-12-04 to what stays true. Everything else was deleted and lives in git history.

| Start with | |
|---|---|
| **[ROADMAP.md](ROADMAP.md)** | The one plan: where MMA is going, the hard no's, what got done. |
| **[features.html](features.html)** | Every feature: what state it's in, your verdict, and the proposal. |
| **[todo.html](todo.html)** | The todo board's page (live at the board artifact). |

## [user/](user/) — using MMA
- [guide.html](user/guide.html) — the full guide (the main window's **How to Use** button opens it)
- [mass-format.md](user/mass-format.md) — how to write a mass so the parser reads it
- [shift-capture-guide.html](user/shift-capture-guide.html) — recording shifts and turning video into chats

## [chatting/](chatting/) — how you chat, and what the AI may do
- [chatting-process.md](chatting/chatting-process.md) — **your** spec for every AI chatting feature
- [how-to-chat.md](chatting/how-to-chat.md) — Claude's understanding of how you chat, for you to check
- [ai-dev-phase-requirements.md](chatting/ai-dev-phase-requirements.md) — hardware and model limits for the AI phase

## [reports/](reports/) — dated reports, newest last
Session and test reports. Four of them (`*-lore-report`, `*-ocr-report`, `*-ocr-lesson`,
`*-ocr-answers`) contain fan data and stay **on this PC only** (gitignored).
[2026-11-28-catalogue-answers.md](reports/2026-11-28-catalogue-answers.md) is your verdict on
every feature.

## Deleted docs (2026-12-04)
`docs/dev/` (ARCHITECTURE, decisions, the 12-chapter devguide, traps), `docs/proposals/`
(capture, click wall, fan memory, hotstring search, lore_gatherer decisions, next follow-up,
ramp ⚠ unsolved, reply time, snapping, layout layer), `docs/archive/` and
`chatting/nlp-in-mma.html`. Code comments still name some of them. To read one:

    git log --oneline -1 -- docs/dev/decisions.md      # the commit that deleted it
    git show <that commit>^:docs/dev/decisions.md

## Outside docs/
- [../README.md](../README.md) — install and run
- [../CHANGELOG.md](../CHANGELOG.md) — every release
- `src/services/automation/UI-ELEMENT-MAP.md` — Infloww's screen, measured
- `src/services/llm/prompts/` — the AI's prompts (part of the code, not docs)
