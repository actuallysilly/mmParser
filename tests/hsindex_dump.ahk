#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  hsindex_dump.ahk — HSI_Build() as JSON, for tests/hsindex_test.py to
;  compare with the Python port (src/services/hub/hsindex.py). Reads only.
;
;      AutoHotkey64.exe hsindex_dump.ahk <out.json>
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/index.ahk"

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
    out := "["
    for i, r in HSI_Build() {
        st := ""
        for j, s in r.steps
            st .= (j > 1 ? "," : "") '{"fn":' JStr(s.fn) ',"text":' JStr(s.text) ',"ms":' JStr(s.ms) "}"
        out .= (i > 1 ? ",`n" : "`n") "{"
             . '"file":' JStr(r.file) ',"line":' r.line ',"options":' JStr(r.options)
             . ',"trigger":' JStr(r.trigger) ',"steps":[' st '],"preview":' JStr(r.preview)
             . ',"raw":' JStr(r.raw) ',"added":' JStr(r.added) ',"plain":' (r.plain ? "true" : "false") "}"
    }
    out .= "`n]`n"
    FileOpen(A_Args[1], "w", "UTF-8-RAW").Write(out)
}
DumpMain()
ExitApp 0
