#Requires AutoHotkey v2.0
; Warnings to stdout: a #Warn dialog is modal and looks exactly like a hang.
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  hotkeys_dump.ahk — the hotkey editor's rows as AHK builds them (HWV_Sync), as
;  JSON, for tools/test/hotkeys_page_test.py to compare with the Python port.
;
;  Run with MMA_HK_INI pointing at a COPY of hotkeys.ini: loading hotkeys.ahk
;  merges defaults into whichever file that is.
;
;      AutoHotkey64.exe hotkeys_dump.ahk <out.json>
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../../src/core/paths.ahk"
#Include "../../src/ui/hotkeys_core.ahk"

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
    pending := Map()
    for id in HK_ORDER
        pending[id] := HK_Key(id)
    clash := HKP_Conflicts(pending)
    out := '{"sections":['
    for i, sid in HK_SECTIONS
        out .= (i > 1 ? "," : "") '{"id":' JStr(sid) ',"label":'
             . JStr(HK_SECTION_LABEL.Has(sid) ? HK_SECTION_LABEL[sid] : sid) "}"
    out .= '],"rows":['
    for i, id in HK_ORDER {
        m := HK_META[id], key := pending[id], def := HKP_DefaultKey(id)
        toks := ""
        if (key != "")
            for j, t in HKP_KeyTokens(key)
                toks .= (j > 1 ? "," : "") JStr(t)
        out .= (i > 1 ? ",`n" : "`n") "{"
             . '"id":' JStr(id) ',"sect":' JStr(HK_Split(id).section) ',"label":' JStr(m.label)
             . ',"when":' JStr(m.when) ',"owner":' JStr(m.owner) ',"key":' JStr(key)
             . ',"tokens":[' toks '],"pretty":' JStr(HKP_KeyLabel(key))
             . ',"flag":' JStr(HKP_IsChanged(key, def) ? "custom" : "")
             . ',"hasDef":' ((def == HK_UNSET) ? 0 : 1)
             . ',"defLabel":' JStr((def == HK_UNSET) ? "" : HKP_KeyLabel(def))
             . ',"clash":' JStr(clash.Has(id) ? clash[id] : "") "}"
    }
    out .= "`n]}`n"
    FileOpen(A_Args[1], "w", "UTF-8-RAW").Write(out)
}
DumpMain()
ExitApp 0
