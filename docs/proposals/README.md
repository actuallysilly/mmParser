# Proposals

> Active plans only. Built or superseded briefs live in [../archive/proposals](../archive/proposals); the overall plan is [../ROADMAP.md](../ROADMAP.md).

A brief per feature, written before the code. When one ships, annotate it in place — the way
[branching.md](../archive/proposals/branching.md) was — and move the reasoning into
[docs/decisions.md](../dev/decisions.md). The brief is kept, including the parts it got wrong;
that is the useful bit later.

| | Feature | Status |
|---|---|---|
| | [branching.md](../archive/proposals/branching.md) | built, then **removed 2026-11-28** (archived; branches in masses still work) |
| 0 | [capture.md](capture.md) — OCR swaths arrive mis-split into messages | planned, v2.1.4 — **a defect** |
| 1 | [ramp.md](ramp.md) — ramps accrete from saved messages; address them without naming them | ⚠ **UNSOLVED** — do not build; ask for a chatting walkthrough first |
| 2 | [hotstring-search.md](hotstring-search.md) — search a trigger in place | planned, v2.1.4 |
| 3 | [snapping.md](snapping.md) — fractional coords, semantic targets | planned, v2.1.4 (prediction deferred) |
| 4 | [replytime.md](replytime.md) — where the time in Infloww goes | planned, v2.1.4 |
| 5 | [fantools.md](../archive/proposals/fantools.md) — fan profiles from their messages | superseded by fan-memory.md |
| 6 | [fan-memory.md](fan-memory.md) — fan identity (handle, not header name) + per-fan memory | planned — decision entry first |
| 7 | [layout-layer.html](layout-layer.html) — one Screen Map: window recognition + live layout, mandatory for every screen tool; replaces snapping.md part A | **step 0 BUILT** 2026-11-27 (`src/services/screenmap/`, `core/screenmap.ahk`); model detection moved onto it 2026-11-28 (writes detector_status.ini) |
| 8 | [ocr.html](../reports/2026-11-27-ocr-lesson.html) — OCR lesson + 14 questions for Silly; engineering calls (test bench, exact-match scoring, handle letter-matcher, one shared reader) stated in it | **answered** 2026-11-27 ([answers](../reports/2026-11-27-ocr-answers.md)); on this PC only |
| 9 | [ocr-report.html](../reports/2026-11-28-ocr-report.html) — the Infloww reader built and tested (98.7% practice, real list rows 11/11, video: every real fan one chat, no fake fans) | **BUILT** 2026-11-28 — only `video2chat --names infloww` uses it; live wiring + chat-list roster next |
| 10 | [lore-report.html](../reports/2026-11-28-lore-report.html) — __lore rebuilt: capture by pixels (scrollcap.py), read once, two readers + evidence, account from lit tab, scroll back; Ghost-OCR overlay (`__ghost`) | **BUILT** 2026-11-28, tested on OBS recordings; NOT run live yet |

---

## The domain rule these all answer to

**The ramping process is a pipeline** — `mm → fu → fu → fu → ppv → filler → ppv → filler` —
and that shape is real. **Chatting is not.** 90% of a shift is freestyle, typed by hand, and
MMA has no rules about it.

So: **there is structure, but MMA's code is not the structure.** It *represents* the ramp so
you can find your own material; it does not enforce an order, track where you are, or make
the shape into schema law. When those are confused the code starts telling you how to chat.

The law that does hold is already in [mass-format.md](../user/mass-format.md): **sparse is normal,
and nothing treats a gap as an error.** That sits fine beside a real pipeline — a half-built
ramp is a ramp. See [ramp.md](ramp.md) §1.

## The road to v2.1.4

Items 1–4 are the release. Dependencies run in one direction only:

```
snapping A  ─────────────────┐         (fractional coordinates)
 fixes next_fu, reply_box,   │
 stats_overlay, click_wall,  ▼
 tab_marks, automation    replytime · vault detection


hotstring search   ── the 90% tool ──▶  freestyle: find the wording
                                        you half-remember, by searching it
        │
        └── also how a ramp slot is pointed at an existing trigger

ramp               ── the 10% tool ──▶  planned pitches, addressed by
                                        number so nothing must be named
```

The two do not compete and neither replaces the other. Search covers the majority of the
shift; `__pre{n}` is the fast path for the handful you planned.

**Suggested order.** Each stage leaves the tree shippable.

| | Work | Why here |
|---|---|---|
| 1 | **capture** — group OCR into messages | a live defect: every swath grabbed today is mis-split into one message per visual line. Everything else stores material that comes through this pipe. |
| 2 | **snapping A** — fractional coordinates | a live bug on a 3441×1381 window; six subsystems point at 1920×1032 pixels. Nothing should be built on the old numbers — capture's grouping thresholds included. |
| 3 | **hotstring search** | small, self-contained, serves the 90% — the biggest daily win per line of code here |
| — | ~~ramp~~ | ⚠ **BLOCKED — unsolved.** Ask for the chatting walkthrough before any ramp work. Everything else in this list is independent of it. |
| 4 | **snapping B + C** — semantic targets, zone recording | independent of everything above |
| 5 | **replytime** | wants snapping A done for the vault region |

## Releasing

`version.txt` is the single source — the installer reads it at build time
([tools/packaging/MMA.iss](../../tools/packaging/MMA.iss) `#define MyAppVersion`). Bumping it
to `2.1.4` and writing the `CHANGELOG.md` entry is the last step, not the first; the
`## Unreleased` section already holds the chat simulator, which ships in the same release.
