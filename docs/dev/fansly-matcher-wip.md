# Fansly rail matcher — WIP handoff (paused 2026-08-01)

Building a **second, fully separate** active-model detector for the Fansly
sidebar, alongside the existing Infloww one. Nothing here can retune the Infloww
detector and vice versa: separate scan, separate service, separate config
section, separate status file.

Why it can't just be the Infloww detector with new numbers:

1. **Infloww's scan is X-only.** `PILL_Scan` walks columns, groups on a
   horizontal `GapTol`, returns `minX/maxX/avgX`. The Fansly rail is vertical.
2. **The Fansly "pill" contains a photograph.** Counting card-coloured pixels
   across a row is diluted by the avatar, and a dark avatar on an *unselected*
   row scores like a selected one. Fix: only ever sample a narrow x band in the
   card's flat left margin, outside the avatar circle.
3. **Selected vs rail background is only a few levels of grey** (Infloww's is
   ~30 apart), so the tolerance has to be much tighter — and too loose here
   doesn't degrade, it makes every row match and detection go silent.
4. **Labels are truncated** ("KB FANS…", "Luxdo Fa…"), so name matching must be
   substring **both ways**. Position is the primary mode on this platform; OCR
   is the cross-check, not the answer.

## Files created

| File | What it is |
|---|---|
| [src/screen/rail_scan.ahk](../../src/screen/rail_scan.ahk) | Pure vertical scan — `RAIL_Scan`, `RAIL_GroupRuns`, `RAIL_IndexFromY`. Reuses `PILL_Grab`/`PILL_Px`/`PILL_ColorDist`/`PILL_CountIn`/`PILL_PickLit`, which are orientation-agnostic. |
| [src/screen/fansly_scan.ahk](../../src/screen/fansly_scan.ahk) | The `[Fansly]` config block + geometry. **One reader, three callers** (service, hotkey path, probe) so they cannot drift. |
| [src/screen/fansly_detector.ahk](../../src/screen/fansly_detector.ahk) | The background service. Writes `userdata/internals/fansly_status.ini`. |
| [src/core/fansly_model.ahk](../../src/core/fansly_model.ahk) | The hotkey-path resolver: `FanslyStatus()` → `{no, name, state}`, cached 250ms. `[FanslyPos]` / `[FanslyMap]`. |
| [tools/fansly_probe.ahk](../../tools/fansly_probe.ahk) | The calibrator. **Nothing works until this is run** — every geometry default is read off a screenshot, and `RegionX/RegionY` are `0,0`. |

## Files edited

- [src/core/paths.ahk](../../src/core/paths.ahk) — `MMA_FANSLY`, `MMA_PROBE_FANSLY`
- [src/core/modes.ahk](../../src/core/modes.ahk) — `FEAT_Def("fanslyDetector", …)`, its own switch
- [src/core/processes.ahk](../../src/core/processes.ahk) — `LaunchFanslyDetector` / `StopFanslyDetector` / `FanslyDetectorRunning`, + watchdog line
- [src/core/active_model.ahk](../../src/core/active_model.ahk) — **one branch** in `ActiveModelStatus()` (after manual, before positional); `ModelPlatform` now accepts `"fansly"`; `IsManualPlatform` treats a Fansly model as manual only while its detector is off
- [src/mass/runtime.ahk](../../src/mass/runtime.ahk) — `TeachFanslyRow(n)`: the `mass.select` key teaches the rail row when Fansly is in front, instead of falling through to `TeachPosition` and misfiling it under an Infloww tab
- [src/ui/settings_window.ahk](../../src/ui/settings_window.ahk) — platform dropdown is now 3 items (1=Infloww, 2=Manual, 3=Fansly — appended, so existing configs read the same)
- [src/ui/features_panel.ahk](../../src/ui/features_panel.ahk) — start/stop on the toggle

## Design decisions worth not re-litigating

- **Routing is by which window is in front**, not by a setting. `FanslyStatus()`
  returns state `"off"` unless the feature is on AND the Fansly window is
  active; only then does `ActiveModelStatus()` return it. The per-model
  `Platform` value is set by hand and only answers "what to do when nothing can
  be seen".
- **Two status files, never two sections of one.** Two services racing for one
  `active_model` key means one model's mass in another model's chat.
- **`[Fansly] Match=position` is the default** (Infloww defaults to `name`).

## Where it stopped

Syntax validation. Results so far:

- `MMA.ahk` (the full include tree) — **exit 0**. This is the meaningful check;
  everything new parses in context.
- `rail_scan`, `fansly_scan`, `fansly_detector`, `fansly_model`, `active_model`,
  `runtime`, `fansly_probe` standalone — **exit 0**.
- `settings_window.ahk`, `features_panel.ahk` — launched a GUI under `/validate`
  rather than exiting, i.e. they parsed; I killed them.
- **`src/core/processes.ahk` standalone — exit 2. UNRESOLVED.** Never got the
  error text: `/ErrorStdOut` before `/validate` hung, and every retry was killed
  by a timeout. It may well be pre-existing (that file is a library, not an
  entry point) — the committed version couldn't be tested for comparison because
  copying it to a scratch folder breaks its relative `#Include`.

### Next steps

1. ~~Get the real message for `processes.ahk`.~~ **Answered 2026-08-01, and it is
   a non-issue.** Validating a LIBRARY file standalone exits 2 as a matter of
   course: AHK resolves function calls at load time, so every call into a file it
   does not `#Include` is an undefined-function error. Measured the same day —
   `theme.ahk` (self-contained) exits 0, `model_picker.ahk` (a library) exits 2,
   and both `MMA.ahk` and `mass/engine.ahk` exit 0. **Only entry points are worth
   validating.** Two traps found while establishing that, both of which present as
   a hang rather than an error:
   - `-NoNewWindow` together with `-RedirectStandardError` never returns. Use
     `Start-Process -Wait -PassThru -RedirectStandardOutput` instead (and note that
     `-PassThru` WITHOUT `-Wait` leaves `.ExitCode` empty, which reads as success).
   - Without `/ErrorStdOut` a load error opens a **modal dialog**, so the process
     sits there forever. A `#Warn` — an undeclared global, say — does the same even
     WITH `/ErrorStdOut`, which is what `runtime.ahk`'s `MASS_DOC` comment warns
     about: "no output, no exit, no error on stdout, because a warning dialog is
     not an error".
2. Run `tools/fansly_probe.ahk` against the real Fansly window:
   `Ctrl+Alt+F9` on card 1's top-left → RegionX/Y, `Ctrl+Alt+F11` on card 2's
   top-left → RowPitch, `Ctrl+Alt+F10` to measure. Copy the suggested
   `CardColor` / `RailColor` / `CardTol` into `settings.cfg [Fansly]`.
3. Confirm the `WinMatch` default `"Fansly"` actually matches the window title.
4. **Two open questions about the rail that decide whether positional mode
   holds**, both needing the live app:
   - Does the rail **scroll** with more models than fit? Taught Y positions go
     stale if so.
   - Does an **unread badge reorder** the list (float a model to the top)? If it
     does, positional mode is dead and name mode has to carry it — with
     truncated labels.
5. ARCHITECTURE.md has no entry for any of the new files yet.

---

## Calibrated and switched on — 2026-08-27

Everything above was written before the detector had ever run a single scan. It
now runs. Three things were wrong, and only the first was the one being looked
for:

1. **`[Settings] AutoDetectFansly=0`.** The feature had never been switched on,
   so `LaunchFanslyDetector` bailed on every watchdog tick and the service had
   zero lines in `mma.log` across its entire logged history.
2. **`RegionX/RegionY` were still `0,0`** — step 2 below was never done. The scan
   was reading the top-left corner of the *primary* monitor while the Fansly
   window sat on the left one at negative coordinates.
3. **The sample-band design did not match the interface** (see below).

### The rail is not shaped the way this file assumed

The header of `fansly_scan.ahk` describes a rounded-rect card with a flat left
margin, and `SampleX`/`SampleW` exist to keep the colour test inside that margin
and off the avatar photograph. What Fansly actually draws is:

```
   x1        x20            x105   x124  x125
    |         |               |      |    |
    |    ┌────────────────┐   |      |    │  ← rail bg 0x171717
    |    │  ●  86px disc  │   |      |    │     disc      0x2C2C2C
    |    │     0x2C2C2C   │   |      |    │     avatar    ~0x060606 inset in it
    |    │   ( avatar )   │   |      |    │     badges    0xFB609F / 0x58A744
    |    └────────────────┘   |      |    │
    |        MP FANS…         |      |    │  ← label, BELOW the disc
```

There is no flat left margin — the card is a **disc**, so a fixed x band is
inside it only near the disc's vertical middle. The fix is the opposite of what
this file recommends: sample the **whole rail width** (`SampleX=2`,
`SampleW=118`) and count disc-coloured pixels. The avatar photo is near-black and
never matches `0x2C2C2C`, so the dilution this file worried about does not
happen. Measured separation is total — lit row **737px**, empty rows **0px** — and
it is stable from `CardTol=4` right up to `CardTol=16`, so the "too loose and
every row matches" failure mode is not close on this theme.

### The numbers, measured off the live window

Window `Infloww Messages` at `-2160,331  1802x2577` (AHK's own coordinates).

```ini
[Fansly]
RegionX=-2159    RegionY=644     RegionW=122
Rows=3           RowPitch=116    RowHeight=86    RowInset=4
SampleX=2        SampleW=118
CardColor=0x2C2C2C   RailColor=0x171717   CardTol=6   MinCard=200   ScanStep=2
LabelX=2         LabelW=118      LabelY=90       LabelH=26   OcrScale=4
Match=position
[FanslyPos]
Pos1=2           ; the rail's one card, "MP FANS…", is model 2 (Morgpie)
```

`FanslyLitRow` → row 1, counts `737 / 0 / 0`. `FanslySweep` independently finds
the card at y 644..728 (84px tall), which agrees with `RowHeight=86`. Label OCR
reads `MP FANS...`.

### Do NOT measure these off a screenshot

`RegionX/RegionY` are absolute screen coordinates in **AHK's** coordinate space,
and on this desk that space matches no screenshot tool: the primary monitor runs
at 125% and the Fansly monitor at 150%, so a DPI-unaware capture reports the
window at `-1728,265 1441x2061`, a per-monitor-aware one at `-2160,444
2162x3092`, and AHK at `-2160,331 1802x2577`. None converts to another by one
scale factor. Every number above was read by an AHK script using `PILL_Grab` and
`PILL_Px`. Use a screenshot to *see* the layout; never to *take a coordinate*.

### Answers to the open questions

- **`WinMatch` (step 3) cannot work here, and does not need to.** Both windows
  are the same executable and are titled `Infloww Messages` and `Infloww
  Messages - 333` — *neither contains the word "Fansly"*. The OCR cue is doing
  all of the work, and it was already configured correctly. Verified on both
  windows: Fansly reads `<Inbox S) claxv NE Q Search>` → **fansly**; Infloww
  reads `<x Search & Online Fans Notific>` → **other**. The `CueNotText=inboxes`
  guard means the dangerous direction (a false positive stealing the shared keys
  from the OnlyFans window) fails safe.
- **Step 4 is still open, and is now moot in practice.** The rail currently holds
  exactly **one** account, so neither "does it scroll" nor "does an unread badge
  reorder it" can be answered, and neither matters: row 1 is the only row.
  `Rows=3` is set so a second account is *seen* rather than silently ignored, but
  **`RowPitch=116` is an estimate** — it was derived from the one card's block
  height, with no second card to measure against. The moment a second Fansly
  account joins the rail, re-measure the pitch, and settle the question this file
  could not: **is the grey disc the SELECTED state, or is it drawn on every card?**
  If it is drawn on every card, positional mode needs a different signal entirely.

### Still not done

- `ARCHITECTURE.md` still has no entry for any of the Fansly files (step 5).
- `tools/fansly_probe.ahk` still gives the flat-left-margin advice, and its
  `SetOrigin`/`SetPitch` hotkeys write `MouseGetPos` coordinates — which are in
  AHK's space, so those two are fine. Its report text is what would mislead.

---

## Anchored + swept — 2026-08-27, later the same day

The calibration above lasted about three hours. The window was nudged from
`1802x2577` to `1800x3140` and detection went silent:

```
08:29:54  fansly.dark  'Fansly' is in front but no row reads as selected.
                       Per-row counts: r1=0 r2=0 r3=0
```

Absolute screen coordinates cannot survive a floating window, so they are no
longer used. `[Fansly] Anchor=window` switches on two changes:

**1. x is anchored to the window.** The rail sits at `RailOffsetX=1` inside the
Fansly window. That offset held across the move, and it is resolved against the
ACTIVE window at scan time — which is exact, not convenient, because nothing
scans unless `FanslyWindowUp` already said the Fansly window is in front.

**2. y is not stored at all — the card is FOUND.** This is the part worth not
undoing. The vertical offset does *not* hold:

| Window state | Rail card at window-relative y |
|---|---|
| Floating `1802x2577` | **313**..398 |
| Snapped `1800x3140` | **200**..285 |

113px of difference, cause never identified. So `FanslyLocateCards` sweeps the
rail column for runs of card-coloured pixels instead of sampling fixed slots.
That also gets rail scrolling for free, which the fixed slots could never handle.
`RowPitch` and `RegionX/RegionY` are dead in this mode; the boot line says so
rather than printing numbers nothing reads.

### Two guards, both of which earned their place on the first run

- **The card-shape filter.** The conversation tab strip along the top of the
  window is the same grey as the disc and clears `MinCard` easily — it formed a
  48px run scoring 242 against the real card's 84px/258. A run is only a card if
  it is `SweepMinPct..SweepMaxPct` (75-140%) of `RowHeight`. The disc has a known
  diameter; a strip does not.
- **The ambiguity refusal.** If two runs score within `SweepAmbiguity` (75%) of
  each other, `FanslyLocateCards` answers 0 and logs why. This is what finally
  makes the still-unanswered question safe: **if the grey disc turns out to be
  drawn behind every avatar rather than marking the selected one, this refuses
  and says so** instead of picking the wrong model. Detection going quiet with a
  line in the log is recoverable; one model's mass in another model's chat is not.

Verified live at the moved window with no recalibration:
`08:40:50  fansly  OCR read 'MP FANS...'  row 1 of 3`.

### Consequences to know about

- **The cue is now load-bearing, not optional.** `PILL_ActiveHolds` used to ask
  "is the window in front covering the rail?" — under anchoring that question
  answers itself, so the title is all the fallback has, and the title is worth
  nothing here (both windows are `Infloww Messages`).
- **`tools/fansly_probe.ahk` is now half-obsolete.** Its `Ctrl+Alt+F9`/`F11`
  write `RegionX`/`RegionY`/`RowPitch`, which anchored mode does not read. Its
  colour and OCR reporting is still useful. Not updated.
- `ARCHITECTURE.md` still has no entry for any of the Fansly files.
