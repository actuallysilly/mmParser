#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  layout_migrate.ahk — the one-time move of userdata\ into its four groups.
; ───────────────────────────────────────────────────────────────────────────────
;  Silly, 2026-11-29: "I have no way of checking the config files because there's
;  so much junk here." userdata\ was 35 entries in one flat list. Now:
;
;      config\   what you set           data\    what MMA records (back this up)
;      live\     MMA's programs talking  cache\   rebuilt on demand
;      hotstrings\, README.md, _retired\ stay at the top.
;
;  Run by MMA.ahk BEFORE any window or service starts, on every start. When
;  nothing is left in the old places it costs one FileExist per entry and does
;  nothing. Every move is written to the log.
;
;  Never overwrites. If a file is already in the new place AND the old one:
;    • a live file (rewritten every second anyway): the old copy is deleted;
;    • anything else: the old copy stays, and the log says so. paths.ahk and
;      mmapaths.py already use the new one.
;  A folder that exists in both places is merged entry by entry under the same
;  rule, so a file a running program held open is picked up on the next start.
; ═══════════════════════════════════════════════════════════════════════════════

global LAYOUT_STOP_SERVICES := true

; old (relative to userdata\)  →  new (relative to userdata\), and whether it is live.
LAYOUT_Moves() {
    m := []
    ; cache first: the practice pictures leave ocr\ before ocr\ itself moves.
    m.Push(["ocr\synth", "cache\ocr_synth", 0])
    m.Push(["cache\chat_now.txt", "live\chat_now.txt", 1])
    m.Push(["mass_gui.cfg", "config\settings.cfg", 0])
    for f in ["llm.ini", "autoword.ini", "hotstring_overloads.ini", "profile.ini",
              "profiles", "personas", "sounds"]
        m.Push([f, "config\" f, 0])
    for f in ["hotkeys.default.ini", "shortcuts.default.ini"]
        m.Push([f, "config\defaults\" f, 1])        ; shipped files: the new copy wins
    for f in ["masses.json", "mass_archive.txt", "typelog", "shiftlog", "corpus",
              "autoword", "ocr", "testflow", "livetrainer", "activity", "usage",
              "ppvlib.json", "clipboard_history.txt", "chat_sim.json", "ideas.txt",
              "gathered", "ppv_picks.jsonl", "suggest_ratings.jsonl", "sales_tally.txt"]
        m.Push([f, "data\" f, 0])
    for f in ["detector_status.ini", "fansly_status.ini", "active_now.ini",
              "chat_now.json", "lore_last.json", "suggest_last.json", "layout"]
        m.Push([f, "live\" f, 1])
    return m
}

; True when something is still in an old place (cheap: one FileExist each).
LAYOUT_Pending() {
    for mv in LAYOUT_Moves()
        if FileExist(MMA_USERDATA "\" mv[1])
            return true
    return false
}

; Moves everything it can. Returns the number of entries moved.
LAYOUT_Migrate() {
    if !LAYOUT_Pending()
        return 0
    LOGI("layout", "userdata\ has entries in the old flat layout — moving them"
                 . " into config\, data\, live\ and cache\")
    ; Python services hold their files open; ask the runner to stop them first.
    ; (Not from the test, which runs while the real MMA is up.)
    if LAYOUT_STOP_SERVICES
        try RunWait('pythonw "' MMA_SRC '\services\runner\runner.pyw" --quit', MMA_ROOT, "Hide")
    moved := 0, kept := 0
    for mv in LAYOUT_Moves() {
        old := MMA_USERDATA "\" mv[1], new := MMA_USERDATA "\" mv[2], live := mv[3]
        attr := FileExist(old)
        if (attr = "")
            continue
        SplitPath(new, , &parent)
        try DirCreate(parent)
        if InStr(attr, "D")
            _LAYOUT_MoveDir(old, new, live, &moved, &kept)
        else
            _LAYOUT_MoveFile(old, new, live, &moved, &kept)
    }
    _LAYOUT_FixLmPath()
    LOGI("layout", "moved " moved " entr" (moved = 1 ? "y" : "ies")
                 . (kept ? "; " kept " left in the old place (see above)" : ""))
    return moved
}

_LAYOUT_MoveFile(old, new, live, &moved, &kept) {
    if !FileExist(new) {
        try {
            FileMove(old, new)
            moved++
            LOGI("layout", "moved " _LAYOUT_Rel(old) " → " _LAYOUT_Rel(new))
            return
        } catch as e {
            kept++
            LOGW("layout", "could not move " _LAYOUT_Rel(old) " (" LOG_Err(e) ") —"
                         . " it is tried again next start")
            return
        }
    }
    if live {
        try FileDelete(old)
        return
    }
    kept++
    LOGW("layout", _LAYOUT_Rel(old) " is in both places — MMA uses "
                 . _LAYOUT_Rel(new) "; the old copy was left alone")
}

_LAYOUT_MoveDir(old, new, live, &moved, &kept) {
    if !FileExist(new) {
        try {
            DirMove(old, new)
            moved++
            LOGI("layout", "moved " _LAYOUT_Rel(old) "\ → " _LAYOUT_Rel(new) "\")
            return
        }
        ; A file inside is held open: create the folder and merge entry by entry.
        try DirCreate(new)
    }
    ; Listed first, moved after: a folder must not change under its own loop.
    items := []
    Loop Files, old "\*", "FD"
        items.Push([A_LoopFileFullPath, A_LoopFileName, InStr(A_LoopFileAttrib, "D")])
    for it in items {
        if it[3]
            _LAYOUT_MoveDir(it[1], new "\" it[2], live, &moved, &kept)
        else
            _LAYOUT_MoveFile(it[1], new "\" it[2], live, &moved, &kept)
    }
    try DirDelete(old)          ; only when empty: anything left behind stays visible
}

_LAYOUT_Rel(p) {
    return SubStr(p, StrLen(MMA_USERDATA) + 2)
}

; autoword.ini names its language model by a path from the MMA folder
; (userdata\corpus\models\…). The corpus is in data\ now.
_LAYOUT_FixLmPath() {
    ini := MMA_USERDATA "\config\autoword.ini"
    if !FileExist(ini)
        return
    try {
        txt := FileRead(ini, "UTF-8")
        fixed := RegExReplace(txt, "im)^(\s*LmPath\s*=\s*)userdata\\corpus\\", "$1userdata\data\corpus\")
        if (fixed != txt) {
            f := FileOpen(ini, "w", "UTF-8-RAW")      ; autoword.ini has no BOM
            f.Write(fixed), f.Close()
            LOGI("layout", "autoword.ini: LmPath now points into data\corpus\")
        }
    }
}
