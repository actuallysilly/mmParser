#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  calc_dump.ahk — the payout calculator's arithmetic and text as JSON, for
;  tools/test/calc_test.py to compare with src/services/hub/calc_page.py.
;      AutoHotkey64.exe calc_dump.ahk <cfg> <inputs.txt> <rate> <out.json>
;  The cfg is a temp copy; nothing is written. The window is never built.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../../src/core/paths.ahk"
#Include "../../src/core/theme.ahk"
#Include "../../retired/ahk/src/ui/payout_calc.ahk"
#Include "../../src/vendor/json.ahk"

; window-only helpers payout_calc.ahk calls; never reached here
ArchiveDarkTheme(*) {
}
ArchiveCueBanner(*) {
}
ClearArchiveTip(*) {
}

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

global MMA_CFG := A_Args[1]
rate := Number(A_Args[3])
inputs := StrSplit(FileRead(A_Args[2], "UTF-8"), "`n", "`r")

; Recalc's two lines, built exactly as payout_calc.ahk builds them
fees := ""
for f in CALC_Fees()
    fees .= " × " f
how := "input" fees " × " Round(rate, 5) " − " CALC_IniNum("Subtract", 150)
rline := "USD→EUR " Round(rate, 5)

rows := []
for s in inputs {
    n := CALC_Num(s)
    r := ""
    if (n != "") {
        v := n
        for f in CALC_Fees()
            v *= f
        r := v * rate - CALC_IniNum("Subtract", 150)
    }
    rows.Push(Map("in", s, "num", n = "" ? "" : String(n),
                  "out", (r = "") ? "—" : "€ " CALC_Money(r),
                  "copy", (r = "") ? "" : Format("{:.2f}", r)))
}
f := FileOpen(A_Args[4], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(Map("how", how, "rate", rline, "rows", rows)))
f.Close()
ExitApp(0)
