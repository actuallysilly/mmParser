# Click wall through Screen Map

**Status:** built 2026-11-29, tests pass, **not yet seen live**. Board card: "Click wall through Screen Map".

## The problem

The click wall holds a click on the conversation list while a follow-up is still
going out, so the rest of the follow-up can't land in the wrong fan's chat. It
works, but "somewhat inconsistently", because it doesn't know where the list is.
It guesses from rectangles calibrated by hand:

1. `[ClickWall] Region` (empty on this PC)
2. `[ReplyBox] Region` (the reply-timer calibration, which is what it uses today)
3. `[NextFu] Region`, measured for a 1920-wide window (the live window is 3441 wide)

Those are fixed pixels. They don't follow the layout, and they apply to **every**
window titled "Infloww Messages", fan pop-outs included. A pop-out has no list, so
there the wall sat over the conversation itself.

## The fix

Screen Map already measures every Infloww window from its pixels once a second
and knows which window is in front, whether it is a main window or a pop-out, and
exactly where its conversation list is. It now also writes that into
`detector_status.ini`:

```
hwnd=<the window in front>
list=x,y,w,h      (relative to that window; blank = no list here)
```

The click wall uses it first:

- **list given:** wall exactly that rectangle, only while that same window is in front.
- **list blank** (pop-out, popup, Infloww not in front): no wall, silently.
- **Screen Map off** (Settings ▸ Features): the old hand-set rectangles, unchanged.

The window's position is read at click time, so moving or resizing Infloww needs
nothing.

## What done looks like

- During a follow-up, clicking another chat in the list waits and then opens it (as before).
- In a fan pop-out, clicks are never held.
- No calibration needed after a layout or scale change.

## Checks

- `tools/test/click_wall_test.ahk`: 44 checks (9 new for Screen Map), all pass.
- Screen Map's own tests pass; the mass engine and MMA.ahk validate.
- **Live:** send a 3-part follow-up and click another chat in the list mid-send; then do the same in a pop-out (should not hold).
