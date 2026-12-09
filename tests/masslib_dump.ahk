#Requires AutoHotkey v2.0
#Warn All, StdOut
; ═══════════════════════════════════════════════════════════════════════════════
;  masslib_dump.ahk — the mass library as AHK sees it, for tests/masslib_test.py
;  to compare with src/core/mass_library/masslib.py.
;      AutoHotkey64.exe masslib_dump.ahk <cfg> <masses.json> <chat_sim.json> <out.json> <saved.json>
;  Every path is a temp copy. <saved.json> is what MASS_Save writes for <masses.json>.
; ═══════════════════════════════════════════════════════════════════════════════
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotkey_registry/modes.ahk"
#Include "../src/core/mass_library/store.ahk"
#Include "../src/core/mass_library/shape.ahk"
#Include "../src/core/ui/sim_notes.ahk"
#Include "../src/core/hotkeys_and_sending/shared/vendor/json.ahk"

OnError(DumpDie)
DumpDie(e, mode) {
    try FileAppend("ERROR: " e.Message "  at " e.File ":" e.Line "`n", "*")
    ExitApp(1)
}

; Plain objects (what shape.ahk returns) as Maps, so JSON.Stringify can write them.
ToJ(v) {
    if (v is Array) {
        a := []
        for x in v
            a.Push(ToJ(x))
        return a
    }
    if (v is Map) {
        m := Map()
        for k, x in v
            m[k] := ToJ(x)
        return m
    }
    if IsObject(v) {
        m := Map()
        for k, x in v.OwnProps()
            m[k] := ToJ(x)
        return m
    }
    return v
}

global MMA_CFG := A_Args[1], MODE_CFG := A_Args[1]
global MMA_MASSES := A_Args[2], SIM_FILE := A_Args[3]
global MASS_MODELS := _MASS_SlotCount()

doc := MASS_Load()
models := []
Loop doc["models"].Length {
    mi := A_Index
    slots := []
    Loop MASS_SLOTS {
        m := MASS_AsObject(MASS_Get(doc, mi, A_Index))
        nb := BranchList(m).Length
        views := []
        Loop nb + 1 {
            b := A_Index - 1
            tr := MASS_Transcript(m, mi, b)
            nx := MASS_NextEmptySlot(m, b)
            views.Push(Map("transcript", ToJ(tr), "counts", ToJ(MASS_TranscriptCounts(tr)),
                           "slots", ToJ(MASS_WriteSlots(m, b)), "next", IsObject(nx) ? nx.id : ""))
        }
        slots.Push(Map("branches", ToJ(BranchList(m)), "views", views))
    }
    models.Push(slots)
}

; the composer's write rule
writes := []
for c in [["", "a", "line"], ["x`r`ny`n`n", "z", "line"], [" `t", "q", "line"], ["old", "new", "field"]]
    writes.Push(MASS_SlotWrite(c[1], c[2], c[3]))

; the notes file: what it reads, then a round of edits written back
notes := SIM_Load()
read := Map("last", SIM_LastAt(notes))
fors := Map()
for k in ["1:1", "1:2", "2:1", "2:3", "3:3"] {
    p := StrSplit(k, ":")
    fors[k] := SIM_For(notes, Integer(p[1]), Integer(p[2]))
}
read["for"] := fors
SIM_Set(notes, 1, 1, Map("fu1", "hey you", "fu2", "  ", "ppv", ""), 2)
SIM_Set(notes, 2, 3, Map("fu1", " "), 0)
SIM_Set(notes, 3, 2, Map("mass", "ok"), 0)
SIM_SetLastAt(notes, 3, 2)
SIM_Save(notes)

out := Map("modelCount", MASS_MODELS, "models", models, "writes", writes, "sim", read,
           "fuParts3", MASS_FuParts(MASS_AsObject(MASS_Blank()), 3),
           "names", [CW_ModelNameD(1), CW_ModelNameD(2), CW_ModelNameD(3)])
f := FileOpen(A_Args[4], "w", "UTF-8-RAW")
f.Write(JSON.Stringify(out))
f.Close()
global MMA_MASSES := A_Args[5]
MASS_Save(doc)
ExitApp(0)

; chat_window.ahk's CW_ModelName (that file builds a window when included)
CW_ModelNameD(n) {
    v := Trim(IniRead(MMA_CFG, "Settings", "Model" n, ""))
    return (v = "") ? ("Model " n) : v
}
