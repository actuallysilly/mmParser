#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  massparse_dump.ahk — parser.ahk run the way the Parse button runs it, into fake
;  edit boxes, for tests/massparse_test.py to compare with massparse.py.
;      AutoHotkey64.exe massparse_dump.ahk <cases.json> <out.json>
;  cases.json is an array of pasted texts; out.json is, per case, the records the
;  boxes held after each mass in it (one, or one per mass for a triple parse).
;  The test never sends a case with an f1.4-style line: that one shows a tooltip.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotkey_registry/modes.ahk"
#Include "../src/core/mass_library/store.ahk"
#Include "../src/core/mass_library/parser.ahk"
#Include "../src/core/hotkeys_and_sending/shared/vendor/json.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

; the main window's globals parser.ahk reads (copied from webview_main_window.ahk)
global keyMap := Map(
    "!mm",    "mass",    "!mma",   "mass",    "mm",     "mass",    "mma",    "mass",
    "f1",     "fu1",     "f1.5",   "fu1_5",   "f1.7",   "fu1_7",
    "f1.1",   "fu1",     "f1.2",   "fu1_5",   "f1.3",   "fu1_7",
    "f2",     "fu2",     "f2.5",   "fu2_5",   "f2.7",   "fu2_7",
    "f2.1",   "fu2",     "f2.2",   "fu2_5",   "f2.3",   "fu2_7",
    "f3",     "fu3",     "f3.5",   "fu3_5",   "f3.7",   "fu3_7",
    "f3.1",   "fu3",     "f3.2",   "fu3_5",   "f3.3",   "fu3_7",
    "ppv",    "ppv_base",
    "ppvfu1", "ppv_f1",  "ppvfu2", "ppv_f2",  "ppvfu3", "ppv_f3")
global AHK_CHARS := ["``", Chr(34), ";"]
global PREFIX_EXCEPTIONS := Map("http",1, "https",1, "ftp",1, "ftps",1, "mailto",1, "tel",1, "file",1)
global edCtrls := Map()
for f in MASS_Fields()
    edCtrls["m1_" f] := {Value: ""}

Boxes() {
    rec := Map()
    for f in MASS_Fields()
        rec[f] := edCtrls["m1_" f].Value
    return rec
}
Clear() {
    for k, c in edCtrls
        c.Value := ""
}

cases := JSON.Parse(FileRead(A_Args[1], "UTF-8"))
out := []
for raw in cases {
    raw := StrReplace(StrReplace(raw, "`r`n", "`n"), "`r", "`n")
    recs := []
    Clear()
    chunks := SplitMasses(raw)
    if (chunks.Length >= 2) {
        Loop Min(chunks.Length, MASS_SLOTS) {
            Clear()
            FillTab(StrSplit(chunks[A_Index], "`n"), 1)
            recs.Push(Boxes())
        }
    } else {
        FillTab(StrSplit(raw, "`n"), 1)
        recs.Push(Boxes())
    }
    out.Push(recs)
}
f := FileOpen(A_Args[2], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(out))
f.Close()
ExitApp(0)
