#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  settings_schema_dump.ahk — SETTINGS_Fields() as JSON, for the Python port.
;
;  The reference the Python copy (src/services/hub/settings_schema.py) is checked
;  against: tools/test/settings_schema_test.py runs this and compares field by
;  field. Reads the real settings, writes nothing but the output file.
;
;      AutoHotkey64.exe settings_schema_dump.ahk <out.json>
; ═══════════════════════════════════════════════════════════════════════════════
; Warnings to stdout: a #Warn dialog is modal and looks exactly like a hang.
#Warn All, StdOut
#Include "../../src/core/paths.ahk"
#Include "../../src/core/hotkeys.ahk"
#Include "../../src/core/active_model.ahk"
#Include "../../src/mass/archive.ahk"
#Include "../../src/core/processes.ahk"
#Include "../../src/core/theme.ahk"
#Include "../../src/ui/credit.ahk"
#Include "../../src/ui/settings_core.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

JStr(s) {
    s := StrReplace(s, "\", "\\")
    s := StrReplace(s, '"', '\"')
    s := StrReplace(s, "`n", "\n")
    s := StrReplace(s, "`r", "\r")
    s := StrReplace(s, "`t", "\t")
    return '"' s '"'
}

DumpMain() {
    out := "["
    for i, f in SETTINGS_Fields() {
        opts := "null"
        if IsObject(f.opts) {
            opts := "["
            for j, o in f.opts
                opts .= (j > 1 ? "," : "") "[" JStr(o[1] "") "," JStr(o[2] "") "]"
            opts .= "]"
        }
        out .= (i > 1 ? ",`n" : "`n") "{"
             . '"id":' JStr(f.id) ',"sect":' JStr(f.sect) ',"grp":' JStr(f.grp)
             . ',"iniSect":' JStr(f.iniSect) ',"iniKey":' JStr(f.iniKey) ',"type":' JStr(f.type)
             . ',"def":' JStr(f.def "") ',"label":' JStr(f.label) ',"help":' JStr(f.help)
             . ',"opts":' opts ',"warn":' (f.warn ? "true" : "false")
             . ',"file":' JStr(f.file) ',"tool":' JStr(f.tool) "}"
    }
    out .= "`n]`n"
    FileOpen(A_Args[1], "w", "UTF-8-RAW").Write(out)
}
DumpMain()
ExitApp 0
