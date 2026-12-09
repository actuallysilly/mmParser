#Requires AutoHotkey v2.0
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
; ═══════════════════════════════════════════════════════════════════════════════
;  usage_counts_test.ahk — USAGE_Counts, which ranks the Actions menu (__menu).
;
;  Reads a FAKE usage folder in %TEMP%; the real log is only read, never written,
;  for the last block (prints your top 5). Exit 1 on any failure.
; ═══════════════════════════════════════════════════════════════════════════════

pass := 0, fail := 0
Check(name, cond) {
    global pass, fail
    if cond
        pass++
    else
        fail++
    FileAppend((cond ? "  ok    " : "  FAIL  ") name "`n", "*")
}

dir := A_Temp "\mma_usage_test"
try DirDelete(dir, true)
DirCreate(dir)
today := FormatTime(A_Now, "yyyy-MM-dd")
old   := FormatTime(DateAdd(A_Now, -40, "Days"), "yyyy-MM-dd")
me    := MMA_PROFILE
rows := today " 10:00:00`tengine.ahk`tkey`tmass.active.fu1`t" me "`n"
      . today " 10:00:01`tengine.ahk`tkey`tmass.active.fu1`t" me "`n"
      . today " 10:00:02`tengine.ahk`tkey`tmass.active.fu1`n"                ; old rows: no profile column
      . today " 10:00:03`tmain_window`ttyped`tgui.actions`t" me "`n"
      . today " 10:00:04`tmain_window`ttyped`tgui.actions`tSomeoneElse`n"   ; another profile
      . today " 10:00:05`tgeneral.ahk`thotstring`t..povmppv`t" me "`n"       ; a message, not an action
      . today " 10:00:06`tmain_window`ttool`tlore`t" me "`n"
FileAppend(rows, dir "\" FormatTime(A_Now, "yyyy-MM") ".tsv", "UTF-8-RAW")
FileAppend(old " 10:00:00`tengine.ahk`tkey`tnav.focusAuto`t" me "`n",
           dir "\" FormatTime(DateAdd(A_Now, -40, "Days"), "yyyy-MM") ".tsv", "UTF-8-RAW")

u := USAGE_Counts(30, dir)
Check("counts a key pressed 3 times (with and without profile column)", u.Has("mass.active.fu1") && u["mass.active.fu1"] = 3)
Check("counts a typed shortcut, mine only", u.Has("gui.actions") && u["gui.actions"] = 1)
Check("hotstrings are not actions", !u.Has("..povmppv"))
Check("tool opens are not counted", !u.Has("lore"))
Check("older than 30 days is left out", !u.Has("nav.focusAuto"))
Check("a missing folder gives an empty map", USAGE_Counts(30, dir "\nope").Count = 0)
try DirDelete(dir, true)

; the real log, read only
real := USAGE_Counts(30)
top := ""
for id, n in real
    top .= Format("{:06}", 999999 - n) "`t" id "`t" n "`n"
top := Sort(RTrim(top, "`n"))
FileAppend("`nyour top 5 (last 30 days):`n", "*")
loop parse top, "`n" {
    if (A_Index > 5)
        break
    c := StrSplit(A_LoopField, "`t")
    FileAppend("  " c[3] "  " c[2] "`n", "*")
}
FileAppend(pass " passed, " fail " failed`n", "*")
ExitApp(fail ? 1 : 0)
