# Dead features

Features that were built, then removed. Each says what it did, why it went, and where the
code is if it is ever wanted back (`git show <commit>` restores the files).

## Reply timers — removed 2026-12-10 (3.0.0)

**What it did.** Drew a coloured border round every unread conversation in Infloww's list,
by how long the fan had waited (tiers: minutes → colour). Needed the list calibrated by
hand ("Calibrate the list…", "Calibrate a row…") and found the unread dot by pixel scan.

**Why it went.** Silly, 2026-12-10, testing notes: "completely remove this feature".
features.html verdict before that: half working, "needs heavy reworking". It only worked at
the window size it was calibrated for, and the Infloww window is no longer 1920×1032.

**Where it was.** `src/tools/reply_box/` (`reply_box.ahk`, `reply_scan.ahk`,
`reply_tiers.ahk`), `tests/reply_tiers_test.ahk`, the Reply timers section of the Tools
window, feature `replyBox`, hotkey `gui.toggleReplyBox`. Last present in 3.0.0's parent
commit. The click wall no longer reads `[ReplyBox] Region`; it uses Screen Map, then
`[ClickWall] Region`, then the `[NextFu]` pane.

## Open Farmolijer DM — removed 2026-12-10 (3.0.0)

**What it did.** Ctrl+Shift+Win+F opened Discord and clicked through to the Farmolijer DM
with fixed screen coordinates.

**Why it went.** Farmolijer is long gone. Its successor is fan memory (fandata), see
`docs/ROADMAP.md`.

**Where it was.** `openFarmolijerSeq` in `src/core/text_capture/sequences.ahk`, hotkey
`seq.openFarmolijer`.

## Navigation keys, Send + remember, Recover last message — removed 2026-12-12

**What it did.** `nav.ahk`, loaded by the engine, bound the `[nav]` keys: mark unread
(drag left, Alt+- / Shift+Left), focus textbox or top chat (Alt+Space), next chat (Down),
focus top chat (Up), click unread / home / PPV notification (Del / End / PgDn). Every one
clicked fixed 1920×1032 coordinates. It also owned `chat.captureEnter`: in Chrome, Enter
copied the box before sending so `util.recoverMsg` (Ctrl+Shift+Z) could paste it back.

**Why it went.** Silly, 2026-12-12: "delete everything regarding nav.ahk and the nav
hotkeys". features.html verdict before that: "completely broken uses absolute positioning";
Recover: "i think its broken" (CaptureEnter was Chrome-only, so it never saw an Infloww send).

**Where it was.** `src/core/hotkeys_and_sending/nav_hotkeys/nav.ahk`; `Unread`, `focusAuto`,
`focusTop`, `focusTextbox`, `nextChat`, `RecoverLastMsg`, `_lastTyped` in
`shared/utils.ahk`; `home`, `ppvOpenNotif`, `unreadBtn`, `topChat` in `shared/coords.ahk`;
the `[nav]` and `[chat]` sections and `[util] recoverMsg` in `hotkeys.default.ini`. The
other `[util]` keys nav.ahk bound now bind in `UtilBind` in `follow_ups/engine.ahk`.
