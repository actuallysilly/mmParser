#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  hsdata_dump.ahk — OL_Load, HSU_Uses and HSU_Pinned as JSON, for
;  tests/hsdata_test.py to compare with src/services/hub/hsdata.py. Reads only.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/overloads.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/usage.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

JStr(s) {
    o := ""
    Loop Parse, s {
        c := A_LoopField, n := Ord(c)
        if (c = "\")
            o .= "\\"
        else if (c = '"')
            o .= '\"'
        else if (n < 32)
            o .= Format("\u{:04x}", n)
        else
            o .= c
    }
    return '"' o '"'
}

DumpMain() {
    out := '{"overloads":{'
    first := true
    for trg, e in OL_Load() {
        vs := ""
        for vi, steps in e.variants {
            st := ""
            for si, s in steps
                st .= (si > 1 ? "," : "") '{"fn":' JStr(s.fn) ',"text":' JStr(s.text) "}"
            vs .= (vi > 1 ? "," : "") "[" st "]"
        }
        out .= (first ? "" : ",") JStr(trg) ':{"file":' JStr(e.file) ',"options":' JStr(e.options)
             . ',"mode":' JStr(e.mode) ',"variants":[' vs "]}"
        first := false
    }
    out .= '},"uses":{'
    first := true
    for trg, u in HSU_Uses() {
        out .= (first ? "" : ",") JStr(trg) ':{"at":' JStr(u.at) ',"count":' u.count "}"
        first := false
    }
    out .= '},"pinned":['
    for i, p in HSU_Pinned()
        out .= (i > 1 ? "," : "") '{"trigger":' JStr(p.trigger) ',"at":' JStr(p.at) "}"
    out .= "]}"
    FileOpen(A_Args[1], "w", "UTF-8-RAW").Write(out)
}
DumpMain()
ExitApp 0
