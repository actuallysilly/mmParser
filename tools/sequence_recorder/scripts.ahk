#Requires AutoHotkey v2.0
#Include "../../core/screen_reading/screen_map/screenmap.ahk"
; ═══════════════════════════════════════════════════════════════════════════════
;  sequences/scripts.ahk — the scripting tool (was: recorded click sequences).
; ───────────────────────────────────────────────────────────────────────────────
;  Silly, 2026-12-04: "Scripting tool (was recorded sequences) -> build it".
;
;  A script is a text file in userdata\config\scripts\, one step per line, by
;  NAME, never by pixel. Positions come from the Screen Map, so a script survives
;  a resized window, another monitor, a fan pop-out. The old recorder wrote fixed
;  coordinates and broke the first time the window moved.
;
;      ; remind.txt: open the top unread chat and nudge him
;      click list 50% 8%          ; a region, then where in it (default: middle)
;      wait 400
;      click composer
;      type ..rem1                ; typed like your hands do, so hotstrings fire
;      key Enter
;      do util.sales              ; any MMA action id, tool:x or run:x
;
;  Steps:
;      click | rclick | dblclick  <region> [center|top|bottom|left|right | X% Y%]
;      wait <ms>
;      type <text>      typed (hotstrings fire)      paste <text>  via the clipboard
;      key <keys>       Enter, Tab, ^a, {Down 3} ...  (AHK Send syntax)
;      do <target>      what a shortcut can name: an action id, tool:<name>, run:<path>
;      need <region>    stop here unless this window has that region right now
;  Regions: strip, active_tab, tabs_row, list, list_heading, conversation,
;  header, messages, composer, insights (core/screenmap.ahk).
;
;  Run one by typing a shortcut that names it: `..dorem = script:remind` in
;  shortcuts.ini. Any step the Screen Map can't vouch for STOPS the script and
;  says which step and why: never a guess, the same rule as every other click.
;
;  Recording: gui.scriptRecord (also __scriptrec) starts; every click you make
;  becomes a `click <region> X% Y%` step in the region under the pointer, with
;  the pause before it as a `wait`. Press it again to stop: the script is saved
;  as scripts\recorded-<date-time>.txt for you to name and add type/key steps.
; ═══════════════════════════════════════════════════════════════════════════════

global SCRIPT_DIR := MMA_CONFIG "\scripts"
global SCRIPT_REGIONS := ["composer", "header", "messages", "list_heading", "list",
                          "insights", "active_tab", "tabs_row", "strip", "conversation"]
global _scriptRec := false
global _scriptSteps := []
global _scriptLast := 0

; ── parsing (pure: tests\scripts_test.ahk) ────────────────────────────────
; Text -> [{line, cmd, arg}]. Throws Error("line N: why") on the first bad line,
; so a script with a typo never runs half of itself.
SCRIPT_Parse(text) {
    steps := []
    for n, raw in StrSplit(text, "`n", "`r") {
        line := Trim(RegExReplace(raw, "\s;.*$"))     ; a ; after a space starts a comment
        if (line = "" || SubStr(line, 1, 1) = ";")
            continue
        sp := InStr(line, " ")
        cmd := StrLower(sp ? SubStr(line, 1, sp - 1) : line)
        arg := sp ? Trim(SubStr(line, sp + 1)) : ""
        switch cmd {
            case "click", "rclick", "dblclick":
                parts := StrSplit(RegExReplace(arg, "\s+", " "), " ")
                if (arg = "" || !_SCRIPT_IsRegion(parts[1]))
                    throw Error("line " n ": click needs a region (" _SCRIPT_RegionList() ")")
                _SCRIPT_Spec(parts.Length > 1 ? SubStr(arg, StrLen(parts[1]) + 2) : "", n)
            case "wait":
                if !RegExMatch(arg, "^\d+$")
                    throw Error("line " n ": wait needs milliseconds, like wait 400")
            case "type", "paste", "key", "do":
                if (arg = "")
                    throw Error("line " n ": " cmd " needs something after it")
            case "need":
                if !_SCRIPT_IsRegion(arg)
                    throw Error("line " n ": need needs a region (" _SCRIPT_RegionList() ")")
            default:
                throw Error("line " n ": '" cmd "' is not a step (click, wait, type, paste, key, do, need)")
        }
        steps.Push({line: n, cmd: cmd, arg: arg})
    }
    return steps
}

; "center" | "top" ... | "30% 70%" -> {fx, fy} as fractions of the region.
_SCRIPT_Spec(spec, n := 0) {
    spec := Trim(StrLower(spec))
    switch spec {
        case "", "center", "middle": return {fx: 0.5, fy: 0.5}
        case "top":    return {fx: 0.5, fy: 0.1}
        case "bottom": return {fx: 0.5, fy: 0.9}
        case "left":   return {fx: 0.1, fy: 0.5}
        case "right":  return {fx: 0.9, fy: 0.5}
    }
    if RegExMatch(spec, "^(\d{1,3}(?:\.\d+)?)%\s+(\d{1,3}(?:\.\d+)?)%$", &m)
        && m[1] <= 100 && m[2] <= 100
        return {fx: m[1] / 100, fy: m[2] / 100}
    throw Error("line " n ": where in the region? center, top, bottom, left, right or X% Y%")
}

; A region's rectangle {x, y, w, h} and a spec -> the screen point to click.
SCRIPT_Point(rect, spec) {
    s := _SCRIPT_Spec(spec)
    return {x: rect.x + Round(rect.w * s.fx), y: rect.y + Round(rect.h * s.fy)}
}

_SCRIPT_IsRegion(name) {
    for r in SCRIPT_REGIONS
        if (r = name)
            return true
    return false
}

_SCRIPT_RegionList() {
    out := ""
    for r in SCRIPT_REGIONS
        out .= (out = "" ? "" : ", ") r
    return out
}

; ── running ───────────────────────────────────────────────────────────────────
SCRIPT_Run(name) {
    path := SCRIPT_DIR "\" name ".txt"
    if !FileExist(path)
        return _SCRIPT_Stop(name, 0, "there is no " name ".txt in userdata\config\scripts")
    try steps := SCRIPT_Parse(FileRead(path, "UTF-8"))
    catch as e
        return _SCRIPT_Stop(name, 0, e.Message)
    LOGI("script", "running " name " (" steps.Length " steps)")
    hwnd := WinExist("A")
    for st in steps {
        switch st.cmd {
            case "click", "rclick", "dblclick":
                parts := StrSplit(st.arg, " ", , 2)
                w := SM_Require(parts[1], hwnd, false)
                if !w
                    return _SCRIPT_Stop(name, st.line, "this window has no " parts[1] " the Screen Map can vouch for")
                pt := SCRIPT_Point(w, parts.Length > 1 ? parts[2] : "")
                prev := DPI_Enter()
                try {
                    CoordMode("Mouse", "Screen")
                    Click(pt.x, pt.y, st.cmd = "rclick" ? "Right" : "Left", st.cmd = "dblclick" ? 2 : 1)
                } finally DPI_Leave(prev)
            case "need":
                if !SM_Require(st.arg, hwnd, false)
                    return _SCRIPT_Stop(name, st.line, "no " st.arg " here right now")
            case "wait":
                Sleep(Integer(st.arg))
            case "type":
                ; SendLevel 1, so MMA's own hotstrings see it: `type ..rem1` sends the message.
                SendLevel 1
                SendEvent("{Text}" st.arg)
                SendLevel 0
            case "paste":
                saved := ClipboardAll()
                A_Clipboard := st.arg
                ClipWait(0.5)
                Send("^v")
                Sleep(80)
                A_Clipboard := saved
            case "key":
                Send(RegExMatch(st.arg, "^[A-Za-z]\w+$") && StrLen(st.arg) > 1 ? "{" st.arg "}" : st.arg)
            case "do":
                _SC_Run(st.arg)
        }
    }
    LOGI("script", name " done")
    return true
}

_SCRIPT_Stop(name, line, why) {
    msg := "Script " name (line ? " stopped at line " line : " did not run") ": " why
    LOGW("script", msg)
    ToolTip(msg)
    SetTimer(() => ToolTip(), -4000)
    return false
}

; ── recording ─────────────────────────────────────────────────────────────────
SCRIPT_RecordToggle(*) {
    global _scriptRec, _scriptSteps, _scriptLast
    if !_scriptRec {
        _scriptRec := true, _scriptSteps := [], _scriptLast := A_TickCount
        Hotkey("~LButton", _SCRIPT_RecClick, "On")
        ToolTip("Recording a script: click through it, then press the key again")
        SetTimer(() => ToolTip(), -2500)
        return
    }
    _scriptRec := false
    try Hotkey("~LButton", "Off")
    if !_scriptSteps.Length {
        ToolTip("Script recording stopped: no clicks on Infloww were recorded")
        SetTimer(() => ToolTip(), -2500)
        return
    }
    DirCreate(SCRIPT_DIR)
    name := "recorded-" FormatTime(, "yyyy-MM-dd-HHmm")
    text := "; recorded " FormatTime(, "yyyy-MM-dd HH:mm") ". Rename me, add type/key steps.`n"
    for s in _scriptSteps
        text .= s "`n"
    FileAppend(text, SCRIPT_DIR "\" name ".txt", "UTF-8")
    LOGI("script", "recorded " _scriptSteps.Length " steps -> " name ".txt")
    ToolTip("Saved scripts\" name ".txt (" _scriptSteps.Length " steps)")
    SetTimer(() => ToolTip(), -3000)
}

_SCRIPT_RecClick(*) {
    global _scriptSteps, _scriptLast
    prev := DPI_Enter()
    try {
        CoordMode("Mouse", "Screen")
        MouseGetPos(&mx, &my, &hwnd)
    } finally DPI_Leave(prev)
    step := SCRIPT_StepAt(hwnd, mx, my)
    if (step = "")
        return                                          ; not on a mapped Infloww region
    gap := A_TickCount - _scriptLast
    _scriptLast := A_TickCount
    if (_scriptSteps.Length && gap > 150)
        _scriptSteps.Push("wait " Min(gap, 5000))
    _scriptSteps.Push(step)
}

; The click at a screen point as a step: the smallest named region under it,
; and where in it, in whole percent. "" when no mapped region is there.
SCRIPT_StepAt(hwnd, x, y) {
    doc := SM_Load()
    rec := SM_Window(DllCall("GetAncestor", "Ptr", hwnd, "UInt", 2, "Ptr"), doc)
    if !IsObject(rec) || rec["status"] != "ok"
        return ""
    best := "", area := 0
    for name in SCRIPT_REGIONS {
        if !rec["regions"].Has(name)
            continue
        r := rec["regions"][name]
        tl := SM_ToScreen(rec["hwnd"], r[1], r[2])
        if (x >= tl.x && x < tl.x + r[3] && y >= tl.y && y < tl.y + r[4]) {
            if (best = "" || r[3] * r[4] < area)
                best := {name: name, x: tl.x, y: tl.y, w: r[3], h: r[4]}, area := r[3] * r[4]
        }
    }
    return best = "" ? "" : SCRIPT_StepFor(best, x, y)
}

; Pure: {name, x, y, w, h} + a point -> "click name X% Y%".
SCRIPT_StepFor(region, x, y) {
    fx := Round(100 * (x - region.x) / Max(1, region.w))
    fy := Round(100 * (y - region.y) / Max(1, region.h))
    return "click " region.name " " fx "% " fy "%"
}
