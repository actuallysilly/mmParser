#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  ideas.ahk — catch an idea mid-shift in one line, before it is gone.
; ───────────────────────────────────────────────────────────────────────────────
;  Silly, 2026-11-29: ideas arrive during shifts, get written into a .md by hand
;  or forgotten. Type __idea anywhere (or bind gui.idea): a one-line box at the
;  mouse, Enter saves, Esc forgets. Each idea is one line in userdata\data\ideas.txt:
;
;      2026-11-29 15:42<TAB>Silly<TAB>the idea, as typed
;
;  Claude moves each line onto the todo board as a card and marks it there; this
;  file is only the inbox. Built in (not in shortcuts.ini) so every profile has it.
;
;  Lives in the main window's process; CORE_Arm calls IDEA_Arm.
; ═══════════════════════════════════════════════════════════════════════════════

; MMA_IDEAS (userdata\data\ideas.txt) is named in core\paths.ahk.

IDEA_Arm() {
    try Hotstring(":*X:__idea", (*) => IDEA_Ask())
    HK_Bind("gui.idea", (*) => IDEA_Ask())
}

IDEA_Ask() {
    static open := false
    if open                         ; a second __idea while the box is up: ignore
        return
    open := true
    USAGE_Note("key", "gui.idea")
    CoordMode "Mouse", "Screen"
    MouseGetPos(&mx, &my)
    ; Never "Infloww Messages" in a title: MMA's own detectors match on it.
    r := InputBox("One line. Enter saves, Esc forgets.", "MMA idea", "w420 h110 x" (mx - 200) " y" (my - 60))
    open := false
    text := Trim(StrReplace(StrReplace(r.Value, "`r", " "), "`n", " "))
    if (r.Result != "OK" || text = "")
        return
    line := FormatTime(, "yyyy-MM-dd HH:mm") "`t" MMA_PROFILE "`t" StrReplace(text, "`t", " ") "`n"
    try {
        FileAppend(line, MMA_IDEAS, "UTF-8")
    } catch as e {
        LOGW("idea", "could not save the idea to " MMA_IDEAS ": " e.Message)
        MsgBox("The idea could not be saved:`n`n" text, "MMA idea", "Icon!")
        return
    }
    LOGI("idea", "saved an idea (" StrLen(text) " chars)")
    ToolTip("Idea saved", mx + 16, my + 16)
    SetTimer(() => ToolTip(), -1200)
}
