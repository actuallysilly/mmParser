#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  hotstrings/search_box.ahk — the in-place hotstring search (Alt+Shift+P).
; ───────────────────────────────────────────────────────────────────────────────
;  "The same as in the hotstring window, just smaller and in place." A one-line
;  box opens at the text cursor; typing filters the whole message library, with
;  the same match the manager uses (every word somewhere in the trigger or the
;  text). Enter or a click sends the picked message into the window you came
;  from. Up/Down move the selection, Esc or clicking elsewhere closes the box.
;
;  Sending goes through Hotstring_Fire, like the quick menu and the per-message
;  keys, so an overloaded trigger still asks or picks at random, and usage is
;  still counted.
;
;  It is owned by the same single script as the quick menu (HSQ_Register), for
;  the same reason: every message script loads this file, and only one of them
;  may answer the key.
; ═══════════════════════════════════════════════════════════════════════════════

#Include "index.ahk"

; Rows visible at once. The list scrolls past that.
global HSS_ROWS := 6
; How much of each message a row shows.
global HSS_PREVIEW_LEN := 70

global _hssGui := 0, _hssEdit := 0, _hssList := 0
global _hssRecs := [], _hssShown := [], _hssPrev := 0

HSS_Open(*) {
    global _hssGui, _hssEdit, _hssList, _hssRecs, _hssPrev, HSS_ROWS
    if _hssGui {
        HSS_Close()
        return
    }
    _hssPrev := WinExist("A")
    ; Rebuilt on every open, like the quick menu: the manager is another process
    ; and can reword a message at any moment.
    _hssRecs := HSI_Build()

    g := Gui("+AlwaysOnTop -Caption +ToolWindow +Border", "MMA hotstring search")
    g.BackColor := "1E1F22"
    g.MarginX := 6, g.MarginY := 6
    g.SetFont("s10 cDDDDDD", "Segoe UI")
    _hssEdit := g.AddEdit("w560 Background2B2D31 cFFFFFF -E0x200")
    _hssEdit.OnEvent("Change", (*) => SetTimer(HSS_Fill, -60))
    SendMessage(0x1501, true, StrPtr("search all messages: trigger or words"), _hssEdit)
    _hssList := g.AddListView("w560 r" HSS_ROWS " -Hdr -Multi +LV0x20 Background2B2D31 cDDDDDD -E0x200",
                              ["Trigger", "Message", "File"])
    ; One click sends, like a menu row. A click on empty space below the rows
    ; (item 0) does nothing.
    _hssList.OnEvent("Click", HSS_Clicked)
    ; Enter anywhere in the box = send the selected row.
    btn := g.AddButton("Default x-100 y-100 w1 h1", "go")
    btn.OnEvent("Click", (*) => HSS_Pick())
    g.OnEvent("Escape", (*) => HSS_Close())
    g.OnEvent("Close", (*) => HSS_Close())
    _hssGui := g

    HotIfWinActive("ahk_id " g.Hwnd)
    Hotkey("Up", HSS_Move.Bind(-1), "On")
    Hotkey("Down", HSS_Move.Bind(1), "On")
    Hotkey("PgUp", HSS_Move.Bind(-HSS_ROWS), "On")
    Hotkey("PgDn", HSS_Move.Bind(HSS_ROWS), "On")
    HotIf()

    HSS_Fill()
    HSS_Where(&x, &y)
    g.Show("x" x " y" y " AutoSize")
    _hssEdit.Focus()
    ; Clicking anywhere else closes it, like a menu.
    SetTimer(HSS_WatchFocus, 150)
    LOGV("hs.search", "opened over " _hssRecs.Length " hotstring(s)")
}

; Where the box goes: just under the text cursor, else at the mouse. Chromium
; apps (Infloww) often do not report a caret, hence the fallback.
HSS_Where(&x, &y) {
    CoordMode("Caret", "Screen")
    CoordMode("Mouse", "Screen")
    if CaretGetPos(&cx, &cy) && (cx || cy) {
        x := cx, y := cy + 22
    } else {
        MouseGetPos(&x, &y)
        y += 16
    }
    ; Keep it on the monitor it opens on.
    mon := 1
    loop MonitorGetCount() {
        MonitorGetWorkArea(A_Index, &l, &t, &r, &b)
        if (x >= l && x < r && y >= t && y < b) {
            mon := A_Index
            break
        }
    }
    MonitorGetWorkArea(mon, &l, &t, &r, &b)
    x := Max(l, Min(x, r - 590))
    if (y > b - 220)
        y := Max(t, y - 250)
}

HSS_Fill() {
    global _hssGui, _hssEdit, _hssList, _hssRecs, _hssShown
    if !_hssGui
        return
    _hssShown := HSS_Rank(_hssRecs, _hssEdit.Value)
    _hssList.Opt("-Redraw")
    _hssList.Delete()
    for r in _hssShown
        _hssList.Add(, r.trigger, HSS_Preview(r.preview), HSS_FileTag(r.file))
    _hssList.ModifyCol(1, 110), _hssList.ModifyCol(2, 380), _hssList.ModifyCol(3, 50)
    if _hssShown.Length
        _hssList.Modify(1, "Select Focus Vis")
    _hssList.Opt("+Redraw")
}

; The search itself, pure so it can be tested. Same rule as the manager's
; MatchRec: every word must appear somewhere in "trigger + text", case ignored.
; Order: trigger starts with the query, then trigger contains it, then the rest;
; ties keep the library's order. An empty query lists everything.
HSS_Rank(recs, query) {
    q := Trim(query)
    terms := []
    for t in StrSplit(q, " ")
        if (t != "")
            terms.Push(t)
    tiers := [[], [], []]
    for r in recs {
        hay := r.trigger " " r.preview
        ok := true
        for t in terms
            if !InStr(hay, t, false) {
                ok := false
                break
            }
        if !ok
            continue
        if (q != "" && InStr(r.trigger, q, false) = 1)
            tiers[1].Push(r)
        else if (q != "" && InStr(r.trigger, q, false))
            tiers[2].Push(r)
        else
            tiers[3].Push(r)
    }
    out := []
    for tier in tiers
        for r in tier
            out.Push(r)
    return out
}

HSS_Preview(s) {
    global HSS_PREVIEW_LEN
    s := StrReplace(StrReplace(s, "`r", " "), "`n", " ")
    return StrLen(s) > HSS_PREVIEW_LEN ? SubStr(s, 1, HSS_PREVIEW_LEN) Chr(0x2026) : s
}

; "accounts\CIN.ahk" -> "CIN"; the shared library reads "all".
HSS_FileTag(file) {
    SplitPath(file, , , , &name)
    return (StrLower(name) = "general") ? "all" : name
}

HSS_Clicked(lv, item) {
    if !item
        return
    lv.Modify(0, "-Select")
    lv.Modify(item, "Select Focus")
    HSS_Pick()
}

HSS_Move(step, *) {
    global _hssList, _hssShown
    if !_hssShown.Length
        return
    cur := _hssList.GetNext(0) || 1
    n := Max(1, Min(_hssShown.Length, cur + step))
    _hssList.Modify(0, "-Select -Focus")
    _hssList.Modify(n, "Select Focus Vis")
}

HSS_Pick() {
    global _hssList, _hssShown, _hssPrev
    row := _hssList.GetNext(0)
    if (!row || row > _hssShown.Length)
        return
    rec := _hssShown[row]
    prev := _hssPrev
    HSS_Close()
    ; Back to where you were typing, THEN send — the text box there still has
    ; its focus inside the page.
    if prev && WinExist("ahk_id " prev) {
        WinActivate("ahk_id " prev)
        WinWaitActive("ahk_id " prev, , 1)
    }
    Hotstring_Fire(rec.trigger, rec, "the search box")
}

HSS_WatchFocus() {
    global _hssGui
    if !_hssGui {
        SetTimer(HSS_WatchFocus, 0)
        return
    }
    if (WinExist("A") != _hssGui.Hwnd)
        HSS_Close()
}

HSS_Close() {
    global _hssGui, _hssShown
    SetTimer(HSS_WatchFocus, 0)
    if !_hssGui
        return
    HotIfWinActive("ahk_id " _hssGui.Hwnd)
    for k in ["Up", "Down", "PgUp", "PgDn"]
        try Hotkey(k, "Off")
    HotIf()
    g := _hssGui
    _hssGui := 0, _hssShown := []
    g.Destroy()
}
