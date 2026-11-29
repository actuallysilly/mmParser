# Next follow-up, reliable: Screen Map reads the chat

**Status:** built 2026-11-29, tests pass, **not yet seen live** (Infloww was closed). Board card: "Next follow-up, reliable".

## The problem

The next-follow-up key (one key: f1, then f2, then f3) decides what to send by
reading the chat. Its matching is careful and stays as it was. Its *reading* was
the weak half:

- a **fixed screen rectangle** (`[NextFu] Region*`), measured for one window size and position;
- **Windows OCR**, which guesses towards English words and mangles chat text;
- it read **both sides**, so a fan quoting your follow-up could count as "sent".

## The fix

The key now asks **Screen Map** to read the chat of the Infloww window in front:

1. AHK sets the event `Global\MMA.screenmap.readchat` and waits (at most 3 s).
2. Screen Map captures that window (PrintWindow: no focus, no clicks), finds the
   bubbles from pixels inside its measured messages pane, and reads **your**
   bubbles with MMA's own Infloww reader (v3: Inter/Roboto/Segoe UI + emoji).
3. It writes `userdata/cache/chat_now.txt` and signals `...readchat.done`.
4. AHK matches the follow-ups against that text exactly as before.

- **Screen Map can't read it** (popup, no chat open, another window in front): **nothing is sent**, and a tooltip says why. It never falls back to the fixed rectangle.
- **Screen Map off:** the old reader, unchanged.

The bubble reader is shared with Ghost OCR (`src/services/ocr/chatread.py`), so
there is one copy.

## Checks

- `python src/services/ocr/chatread.py`: bubbles, sides, last message, emoji on saved captures. All pass.
- AHK ↔ Screen Map round trip: answers in under 50 ms ("Infloww is not the window in front" when it isn't).
- Ghost's quick read unchanged through the shared reader.
- **Live:** in a chat where you sent f1, press the next-follow-up key: it should say "Last seen: f1 → sending f2".
