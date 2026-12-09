#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  chat/sales.ahk — your shift's sales so far, as a tooltip.
; ───────────────────────────────────────────────────────────────────────────────
;  hotkeys.ini [util] sales, or type __sales. Asks services\sales.py, which
;  totals the purchase popups mma.db has recorded inside your shift window
;  ([Sales] Shift in settings.cfg; empty = since your first message today),
;  sets MPPV prices aside per model, and lists the sales of $88+ to thank:
;
;      Sales 22:00-03:14 (shift 22:00-06:00): 14 = $1,258.70
;         AW $980.00   CIN $278.70
;      MPPV set aside: 3 = $99.00
;      Thank ($88.00+): Ryan $199.51 (AW), Eli $200.00 (CIN)
;
;  A tooltip, not a window: nothing to close, gone in 10 seconds.
; ═══════════════════════════════════════════════════════════════════════════════

SALES_PY := MMA_ROOT "\src\tools\automation\sales.py"

_salesOut   := ""
_salesStart := 0

SalesShow(*) {
    global _salesOut, _salesStart, SALES_PY
    py := RUN_PythonExe()
    if (py = "") {
        ToolTip("Sales: no Python on this PC")
        SetTimer(() => ToolTip(), -3000)
        return
    }
    _salesOut := A_Temp "\mma_sales_" A_TickCount ".json"
    _salesStart := A_TickCount
    try Run('"' py '" "' SALES_PY '" --json "' _salesOut '"', , "Hide")
    catch as e {
        LOGW("sales", "could not start sales.py: " e.Message)
        return
    }
    ToolTip("Sales: counting…")
    SetTimer(_SalesPoll, 100)
}

_SalesPoll() {
    global _salesOut, _salesStart
    if !FileExist(_salesOut) {
        if (A_TickCount - _salesStart > 10000) {
            SetTimer(_SalesPoll, 0)
            ToolTip("Sales: no answer from sales.py (see debuglogs)")
            SetTimer(_SalesTipOff, -4000)
        }
        return
    }
    SetTimer(_SalesPoll, 0)
    try {
        res := JSON.Parse(FileRead(_salesOut, "UTF-8"))
        FileDelete(_salesOut)
    } catch as e {
        LOGW("sales", "could not read the answer: " e.Message)
        return
    }
    LOGI("sales", res["count"] " sales = $" res["total"] " (" res["how"] ")")
    ToolTip(res["text"])
    SetTimer(_SalesTipOff, -10000)
}

_SalesTipOff() {
    ToolTip()
}
