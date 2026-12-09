#Requires AutoHotkey v2.0
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/system/layout_migrate.ahk"
; ═══════════════════════════════════════════════════════════════════════════════
;  layout_migrate_test.ahk — the userdata\ moves: into config\ data\ internals\ cache\
;  (from the old flat layout), then live\ -> internals\ and AI data -> data\ai\
;  (from the 2026-11-29 layout).
;
;  Runs against a FAKE userdata folder in %TEMP%, never the real one, and never
;  stops the runner (LAYOUT_STOP_SERVICES). Exit 1 on any failure.
; ═══════════════════════════════════════════════════════════════════════════════

global LAYOUT_STOP_SERVICES := false
pass := 0, fail := 0
Check(name, cond) {
    global pass, fail
    if cond
        pass++
    else
        fail++
    FileAppend((cond ? "  ok    " : "  FAIL  ") name "`n", "*")
}
Put(rel, text := "x") {
    p := MMA_USERDATA "\" rel
    SplitPath(p, , &dir)
    DirCreate(dir)
    try FileDelete(p)
    FileAppend(text, p, "UTF-8-RAW")
}
Has(rel) {
    return FileExist(MMA_USERDATA "\" rel) != ""
}
Body(rel) {
    return FileRead(MMA_USERDATA "\" rel, "UTF-8")
}

fake := A_Temp "\mma_layout_test"
try DirDelete(fake, true)
DirCreate(fake)
global MMA_USERDATA := fake

; the old flat layout
Put("mass_gui.cfg", "[Settings]`nModelCount=4")
Put("llm.ini", "llm")
Put("autoword.ini", "[Model]`nLmPath = userdata\corpus\models\qwen05-ft-llm`n")
Put("profiles\Silly\hotkeys.ini", "keys")
Put("profile.ini", "[Profile]`nActive=Silly")
Put("hotkeys.default.ini", "old default")
Put("config\defaults\hotkeys.default.ini", "new default")
Put("masses.json", "OLD masses")
Put("data\masses.json", "NEW masses")
Put("detector_status.ini", "old live")
Put("internals\detector_status.ini", "new live")
Put("shiftlog\chats\BRI\fan.json", "chat")
Put("ocr\synth\train\p1.png", "pic")
Put("ocr\real\r1.png", "real")
Put("cache\chat_now.txt", "status=ok")
Put("cache\debugsuite\webview\x", "browser")
Put("usage\2026-11.tsv", "old usage")
Put("data\usage\2026-12.tsv", "new usage")
Put("layout\infloww.json", "{}")
Put("hotstrings\general.ahk", "messages")
Put("README.md", "map")
Put("typelog\messages\2026-11-29.log", "typed")

; a file a running program holds open: its folder cannot move in one go
held := FileOpen(fake "\typelog\messages\2026-11-29.log", "r -rwd")

Check("something is pending", LAYOUT_Pending())
n := LAYOUT_Migrate()
Check("moved some entries (" n ")", n > 10)

Check("mass_gui.cfg became config\settings.cfg", Has("config\settings.cfg") && !Has("mass_gui.cfg")
      && InStr(Body("config\settings.cfg"), "ModelCount=4"))
Check("llm.ini in config", Has("config\llm.ini") && !Has("llm.ini"))
Check("profiles folder in config", Has("config\profiles\Silly\hotkeys.ini") && !Has("profiles"))
Check("profile.ini in config", Has("config\profile.ini"))
Check("autoword.ini LmPath now points into data\ai", InStr(Body("config\autoword.ini"),
      "LmPath = userdata\data\ai\corpus\models\qwen05-ft-llm"))
Check("shipped default: the new one kept, old removed",
      Body("config\defaults\hotkeys.default.ini") = "new default" && !Has("hotkeys.default.ini"))
Check("masses in both places: new untouched", Body("data\masses.json") = "NEW masses")
Check("masses in both places: old copy left alone", Body("masses.json") = "OLD masses")
Check("live file in both places: old deleted", !Has("detector_status.ini")
      && Body("internals\detector_status.ini") = "new live")
Check("shiftlog moved whole", Has("data\shiftlog\chats\BRI\fan.json") && !Has("shiftlog"))
Check("practice pictures went to cache", Has("cache\ocr_synth\train\p1.png"))
Check("rest of ocr went to data", Has("data\ocr\real\r1.png") && !Has("data\ocr\synth") && !Has("ocr"))
Check("chat_now.txt left cache for internals", Has("internals\chat_now.txt") && !Has("cache\chat_now.txt"))
Check("the rest of cache stays", Has("cache\debugsuite\webview\x"))
Check("usage merged", Has("data\usage\2026-11.tsv") && Has("data\usage\2026-12.tsv") && !Has("usage"))
Check("layout in internals", Has("internals\layout\infloww.json"))
Check("hotstrings untouched", Body("hotstrings\general.ahk") = "messages")
Check("README untouched", Has("README.md"))
Check("held file stays in the old place", Has("typelog\messages\2026-11-29.log"))

held.Close()
n2 := LAYOUT_Migrate()
Check("next start moves the held file", Has("data\typelog\messages\2026-11-29.log") && !Has("typelog"))
Check("next start moved 1 (" n2 ")", n2 = 1)
; only the kept-on-purpose masses.json is still in an old place
Check("pending only because of the kept masses.json", LAYOUT_Pending() && Has("masses.json"))
FileDelete(fake "\masses.json")
Check("nothing pending after that", !LAYOUT_Pending())
Check("a run with nothing to do moves 0", LAYOUT_Migrate() = 0)

; ── the 2026-11-30 move, from the 2026-11-29 layout ──────────────────────────
Put("live\fansly_status.ini", "fansly")
Put("live\layout\infloww.json", "{map}")
Put("data\corpus\models\qwen05-ft\w.bin", "weights")
Put("data\autoword\model.json", "ngram")
Put("data\testflow\ratings.jsonl", "r")
Put("data\testflow\webview\EBWebView\x", "edge")
Put("data\livetrainer\webview\y", "edge2")
Put("data\suggest_ratings.jsonl", "s")
Put("data\shiftlog\chats\333\fan.json", "chat")
Put("config\autoword.ini", "[Model]`nLmPath = userdata\data\corpus\models\qwen05-ft`n")
Check("the 11-29 layout is pending", LAYOUT_Pending())
n3 := LAYOUT_Migrate()
Check("live\ became internals\ and is gone", Body("internals\fansly_status.ini") = "fansly"
      && Has("internals\layout\infloww.json") && !Has("live"))
Check("corpus (with models) in data\ai", Has("data\ai\corpus\models\qwen05-ft\w.bin") && !Has("data\corpus"))
Check("autoword, testflow, ratings in data\ai", Has("data\ai\autoword\model.json")
      && Has("data\ai\testflow\ratings.jsonl") && Has("data\ai\suggest_ratings.jsonl")
      && !Has("data\autoword") && !Has("data\testflow") && !Has("data\suggest_ratings.jsonl"))
Check("Edge storage went to cache\webview, not data\ai", Has("cache\webview\testflow\EBWebView\x")
      && Has("cache\webview\livetrainer\y") && !Has("data\ai\testflow\webview"))
Check("recordings stay in data", Has("data\shiftlog\chats\333\fan.json"))
Check("LmPath follows the models into data\ai", InStr(Body("config\autoword.ini"),
      "LmPath = userdata\data\ai\corpus\models\qwen05-ft"))
Check("then nothing is pending", !LAYOUT_Pending())

; MMA_At: new place, unless only the old one exists
Check("MMA_At picks the new place", MMA_At(fake "\config\settings.cfg", "mass_gui.cfg") = fake "\config\settings.cfg")
Put("ideas.txt", "old idea")
Check("MMA_At falls back to an old-only file", MMA_At(fake "\data\ideas.txt", "ideas.txt") = fake "\ideas.txt")

try DirDelete(fake, true)
FileAppend(pass " passed, " fail " failed`n", "*")
ExitApp(fail ? 1 : 0)
