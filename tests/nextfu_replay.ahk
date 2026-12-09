#Requires AutoHotkey v2.0
; nextfu_replay.ahk — the AHK half of nextfu_replay.py: the key's REAL decision
; (src/core/hotkeys_and_sending/follow_ups/next_fu.ahk, the same functions DoNextFu calls) on each case.
;   in:  want <TAB> visible text <TAB> mass fu1 fu1_5 fu1_7 fu2 ... fu3_7
;   out: what it would send (0 = nothing) <TAB> why
#Include "../src/core/hotkeys_and_sending/follow_ups/runtime.ahk"

OnError((e, m) => (FileAppend("ERROR: " e.Message " @ " e.File ":" e.Line "`n", "*"), ExitApp(1)))
FIELDS := ["mass", "fu1", "fu1_5", "fu1_7", "fu2", "fu2_5", "fu2_7", "fu3", "fu3_5", "fu3_7"]
cfg := NFU_Cfg()
out := ""
for line in StrSplit(FileRead(A_Args[1], "UTF-8"), "`n", "`r") {
    if (line = "")
        continue
    col := StrSplit(line, "`t")
    m := {}
    for i, f in FIELDS
        m.%f% := col.Length >= i + 2 ? col[i + 2] : ""
    d := NFU_Decide(m, NFU_Norm(col[2]), cfg)          ; exactly what DoNextFu decides
    out .= d.send "`t" (d.send ? "last on screen f" d.last : d.why) "`n"
}
FileAppend(out, A_Args[2], "UTF-8")
ExitApp(0)
