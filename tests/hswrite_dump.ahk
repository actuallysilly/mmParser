#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  hswrite_dump.ahk — run the HSI_* writers on a COPY of the message folder, for
;  tests/hsindex_test.py to compare with the Python writers byte for byte.
;
;      AutoHotkey64.exe hswrite_dump.ahk <folder copy>
;  The folder must be a copy: this rewrites the files in it.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/index.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

global HSI_DIR := A_Args[1]
global MMA_CONTENT := A_Args[1]
global MMA_ACC_DIR := A_Args[1] "\accounts"

Say(s) {
    try FileAppend(s "`n", "*")
}

WriteOps() {
    ; 1. rewrite the first hotstring: escape-heavy text in all three send kinds
    r := HSI_Build()[1]
    ; "``" is ONE literal backtick in AHK (a lone `t would be a tab).
    steps := [{fn: "snd", text: 'He said "hi"; ok ``tick', ms: ""},
              {fn: "Sendt", text: "tab`there`nnew line", ms: ""},
              {fn: "SendText", text: "plain", ms: ""}]
    Say("replace " HSI_ReplaceBlock(r.file, r.line, r.trigger, "*", r.trigger, HSI_RenderBody(steps), "2026-11-29 18:00").ok)
    ; 2. delete the fourth
    r := HSI_Build()[4]
    Say("delete " HSI_DeleteBlock(r.file, r.line, r.trigger).ok)
    ; 3. append one to accounts\TEMP.ahk
    Say("append " HSI_AppendBlock("accounts\TEMP.ahk", "", "zz_test_new", HSI_RenderBody([{fn: "snd", text: "new one", ms: ""}]), "2026-11-29").ok)
    ; 4. rename the tenth, keeping its body verbatim
    r := HSI_Build()[10]
    Say("rename " HSI_ReplaceBlock(r.file, r.line, r.trigger, r.options, r.trigger "x", r.raw, r.added).ok)
    ; 5. a stale line number is refused
    r := HSI_Build()[2]
    Say("stale " HSI_DeleteBlock(r.file, r.line + 1, r.trigger).ok)
}
WriteOps()
ExitApp 0
