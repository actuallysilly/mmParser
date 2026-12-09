#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  scripts_test.ahk — the scripting tool's parser and position maths.
; ───────────────────────────────────────────────────────────────────────────────
;  Offline: nothing is clicked or typed. SCRIPT_Run itself needs a live Infloww
;  window and the Screen Map, so it is tested by hand; everything it decides
;  before it clicks is tested here. Prints to stdout. Exit 0 = all passed.
; ═══════════════════════════════════════════════════════════════════════════════

#Warn VarUnset, StdOut
#Include "../src/core/hotkeys_and_sending/hotkey_registry/hotkeys.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/shortcuts.ahk"
#Include "../src/tools/sequence_recorder/scripts.ahk"

Out(s) => FileAppend(s "`n", "*")
OnError(Err)
Err(e, mode) {
    Out("ERROR: " e.Message " | " (e.HasProp("Extra") ? e.Extra : "") " @ " e.File ":" e.Line)
    ExitApp(1)
}
pass := 0, fail := 0
Ck(name, got, want) {
    global pass, fail
    if (String(got) == String(want))
        pass++
    else
        fail++, Out("FAIL " name ": got <" got "> want <" want ">")
}
; A throwaway cfg, so no LOGE can open a dialog (see shortcuts_test.ahk).
MMA_CFG := A_Temp "\mma_scripts_test_cfg.ini"
_LOG_T  := 0

ParseErr(text) {
    try {
        SCRIPT_Parse(text)
        return ""
    } catch as e {
        return e.Message
    }
}

; ── parsing ───────────────────────────────────────────────────────────────────
s := SCRIPT_Parse("`; a comment`n`nclick list 50% 8%   `; top row`nwait 400`r`nclick composer`n"
                . "type ..rem1`nkey Enter`ndo util.sales`nneed messages`npaste hi there`n")
Ck("steps counted, comments and blanks skipped", s.Length, 8)
Ck("line numbers kept", s[1].line, 3)
Ck("trailing comment stripped", s[1].arg, "list 50% 8%")
Ck("type keeps its text", s[4].arg, "..rem1")
Ck("CRLF ok", s[2].arg, "400")
Ck("unknown step names its line", ParseErr("click list`njump list"), "line 2: 'jump' is not a step (click, wait, type, paste, key, do, need)")
Ck("click needs a known region", SubStr(ParseErr("click sidebar"), 1, 28), "line 1: click needs a region")
Ck("bad position refused", InStr(ParseErr("click list 150% 2%"), "line 1: where in the region?") = 1, 1)
Ck("wait needs a number", ParseErr("wait soon"), "line 1: wait needs milliseconds, like wait 400")
Ck("type needs text", ParseErr("type"), "line 1: type needs something after it")

; ── positions ─────────────────────────────────────────────────────────────────
r := {x: 100, y: 200, w: 400, h: 600}
p := SCRIPT_Point(r, "")
Ck("default is the middle", p.x "," p.y, "300,500")
p := SCRIPT_Point(r, "25% 10%")
Ck("percent position", p.x "," p.y, "200,260")
p := SCRIPT_Point(r, "bottom")
Ck("named position", p.x "," p.y, "300,740")

; ── recording: a click becomes a step, and plays back to the same spot ────────
step := SCRIPT_StepFor({name: "list", x: 100, y: 200, w: 400, h: 600}, 200, 260)
Ck("click -> step", step, "click list 25% 10%")
back := SCRIPT_Point(r, SubStr(step, StrLen("click list ") + 1))
Ck("step plays back to the same point", back.x "," back.y, "200,260")
Ck("a recorded step parses", SCRIPT_Parse(step).Length, 1)

try FileDelete(MMA_CFG)
Out(pass " passed, " fail " failed")
ExitApp(fail ? 1 : 0)
