#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  ui/revolver.ahk — the feature revolver (a toy menu): gui.revolver, __revolver.
; ───────────────────────────────────────────────────────────────────────────────
;  Opens services\revolver\revolver.pyw: a slot-machine drum of every feature.
;  It spins, lands on one, and Enter hands back its target ("util.sales",
;  "tool:lore"), which is fired exactly like a typed shortcut (_SC_Run, the typed-shortcut route),
;  so whatever it lands on runs through the same route as its own key.
; ═══════════════════════════════════════════════════════════════════════════════

REVOLVER_PY := MMA_ROOT "\src\core\ui\revolver\revolver.pyw"

_revOut := ""
_revPid := 0

RevolverOpen(*) {
    global _revOut, _revPid, REVOLVER_PY
    if (_revPid && ProcessExist(_revPid))
        return                                      ; one drum at a time
    py := RUN_PythonExe()
    if (py = "") {
        LOGW("revolver", "no Python found, the revolver cannot open")
        return
    }
    _revOut := A_Temp "\mma_revolver_" A_TickCount ".txt"
    try Run('"' py '" "' REVOLVER_PY '" --out "' _revOut '"', , , &pid)
    catch as e {
        LOGW("revolver", "could not start: " e.Message)
        return
    }
    _revPid := pid
    SetTimer(_RevolverPoll, 150)
}

_RevolverPoll() {
    global _revOut, _revPid
    if ProcessExist(_revPid)
        return
    SetTimer(_RevolverPoll, 0)
    _revPid := 0
    if !FileExist(_revOut)
        return                                      ; closed with Esc: nothing chosen
    target := Trim(FileRead(_revOut, "UTF-8"))
    try FileDelete(_revOut)
    if (target != "") {
        LOGI("revolver", "landed on " target)
        _SC_Run(target)
    }
}
