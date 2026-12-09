#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  next_fu.ahk — one key that sends whichever follow-up comes next.
; ───────────────────────────────────────────────────────────────────────────────
;  Reads the conversation, finds the LAST follow-up already sent in it, and sends
;  the one after. So f1 → f2 → f3 is one button pressed three times instead of
;  three buttons you have to keep track of.
;
;  ─── WHY IT READS THE SCREEN INSTEAD OF REMEMBERING ──────────────────────────
;  The obvious implementation is for MMA to remember what it sent. It cannot, not
;  usefully: "which follow-up is next" is per FAN, and MMA has no fan identity —
;  it would need to OCR the chat header to get one, which is the same cost as
;  this and gives an answer that is still wrong after a restart, after you send
;  from your phone, or the first time you open a chat you were mid-way through.
;
;  The conversation already holds the answer. The follow-up text is known — it is
;  in masses.json, MMA wrote it — so finding it is a substring search, not
;  recognition. Reading it back means:
;
;    • per chat for free. You are looking at the chat; there is nothing to key.
;    • per model for free. Matching is against THAT model's follow-ups, so the
;      same key does the right thing on either model's tab.
;    • correct after a restart, and correct in a chat MMA never sent in.
;
;  ─── WHAT IT REFUSES TO DO ───────────────────────────────────────────────────
;  nothing found, mass visible   → sends f1. The sequence genuinely starts here.
;  nothing found, no mass either → sends NOTHING. Either the pane is scrolled away
;                  from a thread that IS underway, or the mass never went to this
;                  chat at all; both look identical to a substring search, and f1
;                  is wrong in both. See NFU_MassPresence.
;  last one found → sends NOTHING. There is no f4, and wrapping back to f1 would
;                  re-send a message this fan has already had.
;
;  Every refusal here is the same trade: a key that does nothing costs a keypress,
;  a key that guesses costs a real message to a real person.
; ═══════════════════════════════════════════════════════════════════════════════

#Include "../shared/vendor/OCR.ahk"
#Include "../shared/dpi.ahk"
#Include "../../mass_library/shape.ahk"

; ── tunables ──────────────────────────────────────────────────────────────────
; The conversation pane, in SCREEN coordinates. Default is automation.py's
; R_MESSAGES, the same measured rectangle its unsend flow reads, so the two agree
; about where the messages are.
NFU_Cfg() {
    return {
        x:     _IniInt(MMA_CFG, "NextFu", "RegionX", 401),
        y:     _IniInt(MMA_CFG, "NextFu", "RegionY", 135),
        w:     _IniInt(MMA_CFG, "NextFu", "RegionW", 1237),
        h:     _IniInt(MMA_CFG, "NextFu", "RegionH", 727),
        scale: _IniInt(MMA_CFG, "NextFu", "Scale",   1),
        ; Shortest normalised needle worth trusting. Below this, a follow-up like
        ; "hey" would match half the conversation and pick a group at random.
        minNeedle: _IniInt(MMA_CFG, "NextFu", "MinNeedle", 12),
        ; ... and for the MASS check only, a whole mass this long is enough.
        minMass: _IniInt(MMA_CFG, "NextFu", "MinMass", 8),
        ; More of your own letters than this after the mass, and no follow-up
        ; out yet = you are off-script: f1 is refused. Measured on real chats:
        ; 0-10 when you did send f1, 57 when you didn't.
        maxAfterMass: _IniInt(MMA_CFG, "NextFu", "MaxAfterMass", 40),
        ; How much of a message to match on. Long enough to be distinctive,
        ; short enough that one OCR slip does not sink it — and three slices are
        ; taken at different offsets, so a slip has to hit all three.
        needleLen: _IniInt(MMA_CFG, "NextFu", "NeedleLen", 24)}
}

; ── matching ──────────────────────────────────────────────────────────────────

; Everything that survives OCR reliably: letters and digits, folded to lower case.
;
; Spaces go too. OCR engines disagree about them constantly — RapidOCR drops them
; outright (see the notes on the unsend flow), Windows OCR inserts them inside
; words at line breaks — so any needle containing one is a coin flip. Punctuation
; and emoji go for the same reason. What is left still identifies a message: two
; different follow-ups do not share twenty-four consecutive letters by accident.
; RegExReplace, not a character loop with `c >= "a" && c <= "z"`. In AHK v2 the
; relational operators are NUMERIC — comparing two non-numeric strings with >=
; throws "Expected a Number but got a String", so that loop did not filter
; letters, it crashed on the first one. (Use StrCompare for ordering strings.)
; This is also the faster of the two on a pane's worth of OCR text.
NFU_Norm(s) {
    return RegExReplace(StrLower(s), "[^a-z0-9]", "")
}

; Up to three needles from one message part, taken at the start, middle and end.
;
; One needle would be enough if OCR were perfect. It is not, and a single mangled
; character inside a 24-character window silently turns "already sent" into "not
; sent" — which sends the fan the same follow-up twice. Three windows spread
; across the message means a slip has to land in all three to do that.
NFU_Needles(part, cfg) {
    n := NFU_Norm(part)
    if (StrLen(n) < cfg.minNeedle)
        return []                       ; too short to identify anything
    L := cfg.needleLen
    if (StrLen(n) <= L)
        return [n]
    mid  := ((StrLen(n) - L) // 2) + 1
    last := StrLen(n) - L + 1
    out  := [SubStr(n, 1, L)]
    if (mid > 1)
        out.Push(SubStr(n, mid, L))
    if (last > mid)
        out.Push(SubStr(n, last, L))
    return out
}

; Where in `hay` this group's text was last seen, or 0 for "not there".
;
; The LAST occurrence, not the first: a long thread can hold the same follow-up
; from a previous round, and what matters is the most recent one. InStr with a
; negative StartingPos searches backwards from the end.
NFU_GroupAt(m, group, hay, cfg) {
    best := 0
    ; _FuParts, not the three stored fields.
    ;
    ; They are the same thing for groups 1 and 2, and NOT for group 3: a mass with
    ; no f3 of its own sends the Default FU3 text from Settings instead (see
    ; _FuParts in runtime.ahk). So the message that lands in the conversation is
    ; the default — and matching the stored fields, which are blank, meant the
    ; walker could never find its own f3.
    ;
    ; The result was the exact failure this whole file is built to avoid. On such
    ; a mass: press 3 sends the default, press 4 still reads f2 as the last one
    ; sent and sends the default AGAIN, to a fan who has already had it. Match
    ; what will actually be SENT, not what happens to be stored.
    for part in MASS_FuParts(m, group) {
        if (Trim(part) = "")
            continue
        for needle in NFU_Needles(part, cfg) {
            at := InStr(hay, needle, true, -1)
            if (at > best)
                best := at
        }
    }
    return best
}

; The highest-numbered follow-up present in the conversation, by POSITION.
;
; Position, not group number: what is wanted is the last one SENT, and the pane
; reads top to bottom, so furthest down is most recent. Taking the highest group
; number instead would get this wrong the moment you deliberately re-send an
; earlier follow-up — the thing this key exists to let you do.
;
; Returns {group: 0..3, at: position, hits: [pos,pos,pos]}. group 0 = none found.
NFU_LastGroup(m, hay, cfg) {
    hits := [], best := 0, bestAt := 0
    Loop 3 {
        at := NFU_GroupAt(m, A_Index, hay, cfg)
        hits.Push(at)
        if (at > bestAt)
            best := A_Index, bestAt := at
    }
    return {group: best, at: bestAt, hits: hits}
}

; ── reading the conversation ──────────────────────────────────────────────────

; ── Screen Map reads it (2026-11-29) ────────────────────────────────────────────
;  The fixed [NextFu] rectangle + Windows OCR was the unreliable half of this key:
;  screen pixels measured for one window size, and an OCR that guesses English.
;  Screen Map knows where the messages are in the window in front, at any size,
;  and reads them with MMA's own Infloww reader. Only YOUR bubbles are returned
;  (follow-ups and the mass are yours), so a fan quoting your text can't count.
;
;  Returns {ok: true, text} / {ok: false, why} when Screen Map answered, or 0
;  when it is not running (then the old reader below is used).
NFU_ReadChatSM() {
    static SYNC := 0x00100000, MODIFY := 0x0002
    req := DllCall("OpenEvent", "UInt", MODIFY, "Int", 0, "Str", "Global\MMA.screenmap.readchat", "Ptr")
    if !req
        return 0                                    ; Screen Map is not running
    done := DllCall("OpenEvent", "UInt", SYNC | MODIFY, "Int", 0, "Str", "Global\MMA.screenmap.readchat.done", "Ptr")
    if !done {
        DllCall("CloseHandle", "Ptr", req)
        return 0
    }
    file := MMA_CHAT_NOW_TXT
    try FileDelete(file)
    DllCall("ResetEvent", "Ptr", done)
    DllCall("SetEvent", "Ptr", req)
    r := DllCall("WaitForSingleObject", "Ptr", done, "UInt", 3000)
    DllCall("CloseHandle", "Ptr", req), DllCall("CloseHandle", "Ptr", done)
    if (r != 0)
        return {ok: false, why: "Screen Map did not answer in 3 seconds"}
    try body := FileRead(file, "UTF-8")
    catch
        return {ok: false, why: "Screen Map's answer could not be read"}
    status := "", hwnd := 0, text := "", n := 0
    for line in StrSplit(body, "`n", "`r") {
        if (SubStr(line, 1, 7) = "status=")
            status := SubStr(line, 8)
        else if (SubStr(line, 1, 5) = "hwnd=")
            hwnd := SubStr(line, 6)
        else if (SubStr(line, 1, 6) = "model`t")
            text .= SubStr(line, 7) "`n", n++
    }
    if (status != "ok")
        return {ok: false, why: status}
    if (hwnd && !WinActive("ahk_id " hwnd))
        return {ok: false, why: "the window in front changed while reading"}
    LOGI("nextfu", "Screen Map read " n " of your messages from the chat in front")
    return {ok: true, text: text}
}

; OCR the pane to one string, or "" if it could not be read.
NFU_ReadChat(cfg := 0) {
    ; Per-monitor DPI for the length of this call — see core/dpi.ahk. Without
    ; it every coordinate below is virtualised on any monitor whose scaling
    ; differs from the primary's, and the wrong numbers stay self-consistent
    ; while disagreeing with the screen.
    _dpi := DpiScope()
    if !cfg
        cfg := NFU_Cfg()
    if (cfg.w < 8 || cfg.h < 8)
        return ""
    try {
        res := OCR.FromRect(cfg.x, cfg.y, cfg.w, cfg.h, {scale: cfg.scale})
        return res.Text
    } catch {
        return ""
    }
}

; Is the mass itself — the opening message every follow-up follows up ON — in what
; we just read? "seen", "absent", or "uncheckable" when there is no mass text long
; enough to identify.
;
; This is the gate on f1, and it exists because "no follow-up found" has two very
; different causes that look identical to a substring search:
;
;   the sequence has not started  — the mass is there, no follow-up yet. Send f1.
;   we cannot see the sequence    — scrolled up, or a chat the mass never went to.
;                                   Sending f1 here either repeats a follow-up
;                                   that IS in the thread just out of view, or
;                                   opens with "did you see what I sent?" to
;                                   someone who was sent nothing.
;
; The mass is the evidence that tells them apart, so f1 waits for it. Matched with
; the same needles as the follow-ups, so a long mass whose top has scrolled off
; still registers on its middle or tail.
NFU_MassPresence(m, hay, cfg) {
    needles := NFU_Needles(m.mass, cfg)
    ; A SHORT mass is matched whole. "titty = pretty?" is 11 letters, one under
    ; MinNeedle, so f1 was refused on every chat it went to (the replay of real
    ; chats, 2026-12-04: 4 of 4 refusals). The pane holds only YOUR bubbles, so a
    ; whole short opener is far less ambiguous here than a short follow-up would be.
    whole := NFU_Norm(m.mass)
    if (!needles.Length && StrLen(whole) >= cfg.minMass)
        needles := [whole]
    if !needles.Length
        return "uncheckable"
    for needle in needles
        if InStr(hay, needle, true)
            return "seen"
    return "absent"
}

; The next group AFTER this one that actually has something to send, or 0.
;
; Not simply group + 1. A mass is not required to carry all three follow-ups —
; plenty are f1 only, and f1 + f3 with a gap in the middle is just as legitimate.
; So "next" means the next follow-up THAT EXISTS, which is what the key promises.
;
; Counting blindly broke both ends of that. On an f1-only mass, press two resolved
; to f2, and sndFu returns silently when every part is empty — so the key did
; nothing at all while the toast said "sending f2". A key that lies about having
; sent is worse than one that refuses, because you believe it and move on.
NFU_NextWithContent(m, after) {
    g := after
    while (++g <= 3)
        for part in MASS_FuParts(m, g)
            if (Trim(part) != "")
                return g
    return 0
}

; ── the decision (pure) ────────────────────────────────────────────────────────
;  Everything DoNextFu decides from the text it read, in one function with no
;  screen and no keys, so the key and tests\nextfu_replay.py (your real
;  chats, replayed) run the SAME code. Returns
;    {send: 0..3, last: 0..3, why: log line, tip: toast text when send = 0}
;
;  Replay of real chats, 2026-12-04 (73 sends, 60 with a known screen):
;  98.3% agree / 0 wrong before the improvising rule, and the one wrong pick it
;  had is what that rule turns into a refusal.
NFU_Decide(m, hay, cfg) {
    r := NFU_LastGroup(m, hay, cfg)
    ; Starting the sequence is the one move that needs corroboration. Once a
    ; follow-up is on screen the thread speaks for itself; before that, the mass
    ; being visible is the only thing separating "not started yet" from "cannot
    ; see it from here". Refuse rather than guess — the numbered f1 key is right
    ; there when you know better than MMA does.
    if (r.group = 0) {
        seen := NFU_MassPresence(m, hay, cfg)
        if (seen != "seen")
            return {send: 0, last: 0
                , why: "no follow-up in this chat AND the mass is " seen
                     . " — refusing to send f1, because that would either repeat a"
                     . " follow-up scrolled out of view or open on a fan who was"
                     . " never sent the mass"
                , tip: seen = "absent"
                     ? "No follow-up here, and the mass is not on screen either."
                     . "`nScroll to it, or send f1 by hand if this chat is right."
                     : (Trim(m.mass) = ""
                        ? "This model has no mass text stored, so there is nothing to"
                        . " check f1 against.`nSend it by hand."
                        : "This mass is too short to recognise on screen, so f1 is"
                        . " not sent blind.`nSend it by hand.")}
        ; You wrote your own messages after the mass and no follow-up is out yet:
        ; you are chatting off-script, and the mass's f1 may no longer fit. The
        ; replay's one wrong pick was exactly this (her own line, then f2).
        tail := NFU_AfterMass(m, hay, cfg)
        if (tail > cfg.maxAfterMass)
            return {send: 0, last: 0
                , why: "you wrote " tail " letters of your own after the mass and no"
                     . " follow-up is out — off-script, so f1 is not sent blind"
                , tip: "You've written your own messages since the mass.`n"
                     . "Send the follow-up you want by hand."}
    }
    next := NFU_NextWithContent(m, r.group)
    if !next
        ; The end of the line — either the last follow-up this mass HAS is already
        ; in the chat, or the mass has none at all. Wrapping back to f1 would
        ; re-send a message this fan has already had, which is worse than doing
        ; nothing. Say which of the two it is, or the beep is just a mystery.
        return {send: 0, last: r.group
            , why: r.group
                ? "f" r.group " is already in this chat and is the LAST follow-up this"
                . " mass has — nothing sent, rather than re-sending it"
                : "this mass has no follow-ups at all — nothing sent"
            , tip: r.group
                ? "f" r.group " is the last follow-up this mass has,"
                . " and it is already in this chat.`nNothing sent."
                : "This mass has no follow-ups to send.`nNothing sent."}
    return {send: next, last: r.group, why: "", tip: ""}
}

; How many normalised letters of YOUR text come after the mass on screen
; (-1 when the mass isn't there).
NFU_AfterMass(m, hay, cfg) {
    needles := NFU_Needles(m.mass, cfg)
    whole := NFU_Norm(m.mass)
    if (!needles.Length && StrLen(whole) >= cfg.minMass)
        needles := [whole]
    best := 0
    for needle in needles {
        at := InStr(hay, needle, true, -1)
        if (at && at + StrLen(needle) > best)
            best := at + StrLen(needle)
    }
    return best ? StrLen(hay) - best + 1 : -1
}

; ── the key ───────────────────────────────────────────────────────────────────
;  Bound like any other mass slot, so it inherits the model wiring for free:
;  _ModelFire sets the model for a per-model key, _ActiveFire resolves it from the
;  screen for the shared one. By the time this runs, CurMass() is the right mass.
DoNextFu() {
    global MASS_CUR_MODEL
    LOGD("nextfu", "DoNextFu entered — about to OCR the chat")
    cfg := NFU_Cfg()
    m   := CurMass()
    LOGI("nextfu", "reading the chat for model " MASS_CUR_MODEL
                 . "  region=" cfg.x "," cfg.y " " cfg.w "x" cfg.h
                 . "  scale=" cfg.scale)

    sm := NFU_ReadChatSM()
    if IsObject(sm) {
        if !sm.ok {
            ; Screen Map is running and says it can't read this chat. Do NOT fall
            ; back to the fixed rectangle: that is the guess this replaced.
            LOG_Bail("nextfu", "Screen Map could not read the chat: " sm.why " — nothing sent")
            _NextFuFail("Could not read this chat:`n" sm.why "`nNothing sent.")
            return
        }
        text := sm.text
        if (Trim(text) = "")
            text := " "         ; read fine, none of your messages on screen: not a failed read
    } else
        text := NFU_ReadChat(cfg)
    if (text = "") {
        ; This key DECIDES WHAT TO SEND by looking at the screen, so a failed read
        ; is the one case where doing nothing is unambiguously right — and it is
        ; also the case a user is most likely to retry three times before asking.
        LOGE("nextfu", "OCR read NOTHING from the chat pane — cannot tell which"
                     . " follow-up comes next, so nothing was sent",
                     "region " cfg.x "," cfg.y " " cfg.w "x" cfg.h
                   . " — check [NextFu] Region* in settings.cfg, or run"
                   . " tests\\probes\\nextfu_probe.ahk")
        _NextFuFail("Could not read the conversation."
                  . "`nCheck [NextFu] Region* in settings.cfg, or run"
                  . " tests\probes\nextfu_probe.ahk to see what it reads.")
        return
    }

    hay := NFU_Norm(text)
    d   := NFU_Decide(m, hay, cfg)
    LOGI("nextfu", "OCR returned " StrLen(text) " chars; last follow-up found in"
                 . " the chat: " (d.last ? "f" d.last : "none"))
    LOGV("nextfu", "normalised chat text: " SubStr(hay, 1, 400))

    if !d.send {
        LOG_Bail("nextfu", d.why)
        SoundBeep(300, 250)
        _MassToast(d.tip)
        return
    }

    handlers := Map(1, DoFu1, 2, DoFu2, 3, DoFu3)
    LOGI("nextfu", "decision: last seen " (d.last ? "f" d.last : "none")
                 . " → sending f" d.send
                 . ((d.send > d.last + 1) ? "  (skipped f" (d.last + 1)
                                          . " — this mass has none)" : ""))
    ; Name the gap when there is one, so skipping f2 on a mass that has no f2
    ; reads as a decision rather than as the key losing count.
    _MassToast((d.last ? "Last seen: f" d.last : "No follow-up in this chat")
             . "  →  sending f" d.send
             . ((d.send > d.last + 1) ? "   (this mass has no f" (d.last + 1) ")" : ""))
    handlers[d.send]()
}

_NextFuFail(msg) {
    SoundBeep(300, 250)
    _MassToast(msg)
}
