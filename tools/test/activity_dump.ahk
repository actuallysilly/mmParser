#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  activity_dump.ahk — ACT_Report as JSON, for tools/test/activity_test.py to
;  compare with src/services/hub/activity_page.py. Reads only.
;      AutoHotkey64.exe activity_dump.ahk <activity folder> <focus yyyy-MM-dd> <days> <out.json>
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../../src/core/paths.ahk"
#Include "../../src/activity/record.ahk"
#Include "../../src/vendor/json.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

ACT_DIR := A_Args[1]
r := ACT_Report(A_Args[2], Integer(A_Args[3]))
r.Delete("generated")          ; the minute it ran, not data
f := FileOpen(A_Args[4], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(r))
f.Close()
ExitApp(0)
