; ═══════════════════════════════════════════════════════════════════════════════
;  usage.ahk — the usage log: one line per thing you actually used.
; ───────────────────────────────────────────────────────────────────────────────
;  userdata\data\usage\<yyyy-MM>.tsv, tab-separated, appended, never rewritten:
;
;    2026-11-28 16:40:12   engine.ahk   key        mass.active.fu1
;    2026-11-28 16:41:03   general.ahk  hotstring  ..povmppv
;    2026-11-28 16:42:30   general.ahk  typed      tool:lore
;    2026-11-28 16:42:30   main_window  tool       lore
;
;  kinds: key (a hotkey or an Actions-menu run, after the anti-fumble guards),
;  hotstring, typed (a shortcut trigger), tool (a Python tool asked to open, from
;  AHK or the Tools window), window (a Python hub window actually opened, written
;  by hub.pyw itself: see src\services\usage.py).
;
;  Why its own file and not mma.log: mma.log rotates every few hours, so it can
;  never answer "what did I use in the last two weeks?" (2026-11-28). This file
;  is tiny — a line per action, a few hundred KB a month.
;  Read it with:  python tools\usage_report.py [--days 14]
;
;  Included from paths.ahk, so every process has it. Never throws.
; ═══════════════════════════════════════════════════════════════════════════════

USAGE_Note(kind, id) {
    try {
        dir := MMA_USAGE_DIR
        if !DirExist(dir)
            DirCreate(dir)
        FileAppend(FormatTime(, "yyyy-MM-dd HH:mm:ss") "`t" A_ScriptName "`t" kind "`t" id "`t" MMA_PROFILE "`n"
                 , dir "\" FormatTime(, "yyyy-MM") ".tsv", "UTF-8-RAW")
    }
}

; How often each action was used in the last `days` days, from the usage log
; (this file): hotkey presses, Actions-menu runs and typed shortcuts, for the
; active profile: id -> count. The Actions menu ranks its rows by it.
USAGE_Counts(days, dir := "") {
    if (dir = "")
        dir := MMA_USAGE_DIR
    used := Map()
    cutoff := FormatTime(DateAdd(A_Now, -days, "Days"), "yyyy-MM-dd")
    months := Map()
    months[FormatTime(A_Now, "yyyy-MM")] := 1
    months[FormatTime(DateAdd(A_Now, -days, "Days"), "yyyy-MM")] := 1
    for month in months {
        f := dir "\" month ".tsv"
        if !FileExist(f)
            continue
        try txt := FileRead(f, "UTF-8")
        catch
            continue
        loop parse txt, "`n", "`r" {
            c := StrSplit(A_LoopField, "`t")
            if (c.Length < 4 || StrCompare(SubStr(c[1], 1, 10), cutoff) < 0)
                continue
            if (c[3] != "key" && c[3] != "typed")
                continue
            if (c.Length >= 5 && c[5] != "" && c[5] != MMA_PROFILE)
                continue
            id := c[4]
            used[id] := (used.Has(id) ? used[id] : 0) + 1
        }
    }
    return used
}
