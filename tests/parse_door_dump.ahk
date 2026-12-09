#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  parse_door_dump.ahk — the Parse button's NEW path, end to end: mass/parse_py.ahk
;  hands each paste to massparse.py (a hidden pythonw), reads the answer back and
;  writes it into fake edit boxes. massparse_test.py compares the boxes with what
;  the old AHK parser fills (massparse_dump.ahk).
;      AutoHotkey64.exe parse_door_dump.ahk <cases.json> <out.json> <work dir>
;  The runner is stubbed as DOWN, so this never sends a word to a running MMA.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotkey_registry/modes.ahk"
#Include "../src/core/mass_library/store.ahk"
#Include "../src/core/mass_library/parse_py.ahk"
#Include "../src/core/hotkeys_and_sending/shared/vendor/json.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

; ── stubs: no runner, and a python found the plain way ─────────────────────────
RUN_Up() => false
RUN_Send(cmd, timeoutMs := 3000) => ""
RUN_PythonExe() {
    static py := ""
    if (py = "") {
        for _, dir in StrSplit(EnvGet("PATH"), ";") {
            dir := RTrim(Trim(dir, " `t`""), "\")
            if (dir != "" && FileExist(dir "\pythonw.exe") && FileGetSize(dir "\pythonw.exe") > 0) {
                py := dir "\pythonw.exe"
                break
            }
        }
    }
    return py
}

global MMA_CACHE := A_Args[3]      ; the paste and answer files go here, not userdata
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
    py := PARSE_Python(raw)
    if !py
        throw Error("no answer from the Python parser for case " out.Length + 1)
    if (py.total >= 2) {
        for _, m in py.masses {
            Clear()
            PARSE_Apply(m, 1)
            recs.Push(Boxes())
        }
    } else {
        PARSE_Apply(py.masses[1], 1)
        recs.Push(Boxes())
    }
    out.Push(recs)
}
f := FileOpen(A_Args[2], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(out))
f.Close()
ExitApp(0)
