#Requires AutoHotkey v2.0
; hs_search_test.ahk â€” the in-place hotstring search's ranking, offline. No
; window opens. Exit 0 = all passed.
#Warn VarUnset, Off
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
#Include "../src/core/hotkeys_and_sending/hotstrings/search_box.ahk"

Out(s) => FileAppend(s "`n", "*")
OnError((e, *) => (Out("ERROR: " e.Message " @ " e.Line), ExitApp(1)))
pass := 0, fail := 0
Ck(name, got, want) {
    global pass, fail
    if (String(got) == String(want))
        pass++
    else
        fail++, Out("FAIL " name ": got <" got "> want <" want ">")
}
T(a) {
    s := ""
    for r in a
        s .= (s = "" ? "" : ",") r.trigger
    return s
}
recs := [{trigger: "..tease", preview: "i want you to edge for me rn"},
         {trigger: "..edge1", preview: "why r u scared of edging?"},
         {trigger: "_xedge", preview: "losers cum, legends edge right?"},
         {trigger: "..hi", preview: "hey you"}]
Ck("empty lists all", T(HSS_Rank(recs, "")), "..tease,..edge1,_xedge,..hi")
Ck("trigger start, trigger, text", T(HSS_Rank(recs, "..edge")), "..edge1")
Ck("tiers", T(HSS_Rank(recs, "edge")), "..edge1,_xedge,..tease")
Ck("every word", T(HSS_Rank(recs, "edge rn")), "..tease")
Ck("case", T(HSS_Rank(recs, "HEY")), "..hi")
Ck("none", T(HSS_Rank(recs, "zzz")), "")
Ck("file tag", HSS_FileTag("accounts\CIN.ahk"), "CIN")
Ck("general = all", HSS_FileTag("general.ahk"), "all")
Ck("preview folds lines", HSS_Preview("a`nb"), "a b")

; The real library parses and every record is findable by its own trigger.
lib := HSI_Build()
miss := 0
for r in lib {
    got := HSS_Rank(lib, r.trigger)
    if !got.Length || (StrLower(got[1].trigger) != StrLower(r.trigger) && InStr(got[1].trigger, r.trigger, false) != 1)
        miss++
}
Ck("library non-empty", lib.Length > 20, true)
Ck("every trigger finds itself first", miss, 0)
Out(pass " passed, " fail " failed (" lib.Length " hotstrings)")
ExitApp(fail ? 1 : 0)
