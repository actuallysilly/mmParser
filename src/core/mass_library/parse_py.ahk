#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  mass/parse_py.ahk — the Parse button asks the Python parser.
; ───────────────────────────────────────────────────────────────────────────────
;  src\core\mass_library\massparse.py is the mass parser now: proven equal to parser.ahk
;  on the whole archive (tests\massparse_test.py), and testable without a
;  window. This file is the main window's door to it:
;
;    PARSE_Python(raw)  -> {masses: [{rec: Map, warn: Array}, ...], total: n}
;                          or 0 when Python did not answer
;    PARSE_Apply(m, mNo)   writes one parsed mass into model mNo's edit boxes
;
;  The paste and the answer go through two files in userdata\cache, so a long
;  paste never meets a pipe or command-line limit. The runner parses in its own
;  process (no Python start-up per press); with no runner up, a hidden pythonw
;  does it. Either way the window waits at most PARSE_TIMEOUT_MS.
;
;  Kill switch, for the few days both run side by side:
;      settings.cfg  [Settings]  MassParser=ahk
;  puts the old AHK parser back. The default is python, and a Python failure
;  falls back to the AHK parser on its own, with a WARN in mma.log.
; ═══════════════════════════════════════════════════════════════════════════════

global PARSE_PY_SCRIPT  := MMA_ROOT "\src\core\mass_library\massparse.py"
global PARSE_TIMEOUT_MS := 8000

; "python" or "ahk", from settings.cfg. Anything else reads as python.
PARSE_Engine() {
    v := ""
    try v := Trim(IniRead(MMA_CFG, "Settings", "MassParser", "python"))
    return (StrLower(v) = "ahk") ? "ahk" : "python"
}

PARSE_Python(raw) {
    if !DirExist(MMA_CACHE)
        try DirCreate(MMA_CACHE)
    src := MMA_CACHE "\parse_in.txt"
    dst := MMA_CACHE "\parse_out.json"
    try FileDelete(dst)
    try {
        f := FileOpen(src, "w", "UTF-8-RAW")      ; no BOM; Python reads utf-8-sig anyway
        f.Write(raw)
        f.Close()
    } catch as e {
        LOGW("gui.parse", "python parser: could not write the paste file" " — " LOG_Err(e))
        return 0
    }

    t0 := A_TickCount
    how := ""
    if RUN_Up() {
        reply := RUN_Send("parse " src "|" dst, PARSE_TIMEOUT_MS)
        if (SubStr(reply, 1, 2) = "ok")
            how := "runner"
        else
            LOGW("gui.parse", "python parser: the runner said '" reply "', trying pythonw")
    }
    if (how = "") {
        py := RUN_PythonExe()
        if (py = "")
            return 0
        try {
            Run('"' py '" "' PARSE_PY_SCRIPT '" "' src '" "' dst '"', MMA_ROOT, "Hide", &pid)
        } catch as e {
            LOGW("gui.parse", "python parser: could not start pythonw" " — " LOG_Err(e))
            return 0
        }
        if ProcessWaitClose(pid, PARSE_TIMEOUT_MS / 1000) {
            try ProcessClose(pid)
            LOGW("gui.parse", "python parser: no answer in " PARSE_TIMEOUT_MS " ms, stopped it")
            return 0
        }
        how := "pythonw"
    }
    if !FileExist(dst) {
        LOGW("gui.parse", "python parser (" how "): wrote no answer")
        return 0
    }
    try doc := JSON.Parse(FileRead(dst, "UTF-8"))
    catch as e {
        LOGW("gui.parse", "python parser (" how "): unreadable answer" " — " LOG_Err(e))
        return 0
    }
    if !(doc is Map) || !doc.Has("masses") || !(doc["masses"] is Array) || doc["masses"].Length < 1 {
        LOGW("gui.parse", "python parser (" how "): answer has no masses")
        return 0
    }
    out := {masses: [], total: doc.Has("total") ? doc["total"] : doc["masses"].Length}
    for _, m in doc["masses"]
        out.masses.Push({rec: m["rec"], warn: m.Has("warn") ? m["warn"] : []})
    LOGV("gui.parse", "python parser (" how "): " out.masses.Length " of " out.total
                    . " masses in " (A_TickCount - t0) " ms")
    return out
}

; One parsed mass into model mNo's boxes. Every field the record has and the
; window has a box for is written, blanks included, so nothing from the last
; mass is left behind (the branch fields especially: see NewBranchReg).
PARSE_Apply(m, mNo) {
    global edCtrls
    pfx := "m" mNo "_"
    for field, val in m.rec {
        ck := pfx field
        if edCtrls.Has(ck)
            edCtrls[ck].Value := val
    }
    for _, w in m.warn {
        LOGW("gui.parse", "model " mNo ": " w)
        if InStr(w, "line SKIPPED") {
            ToolTip("Skipped: " SubStr(w, InStr(w, "): ") + 3, 50)
                  . "`nParts are f1.1/f1.2/f1.3 or f1.5/f1.7")
            SetTimer(() => ToolTip(), -4000)
        }
    }
}
