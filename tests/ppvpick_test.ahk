#Requires AutoHotkey v2.0
; ppvpick_test.ahk — the PPV picker's search and ordering, offline. No window is
; created: only the pure helpers are called. Exit 0 = all passed.
#Warn VarUnset, Off      ; ppvpick.ahk names MMA functions this test does not load
#Include "../src/core/ppv_picker/ppvpick.ahk"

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

t := "Steam on the glass and NOTHING on me, want to join my shower?"
Ck("word start matches", _PpvMatches(t, ["show"]), true)
Ck("every word must match", _PpvMatches(t, ["show", "glass"]), true)
Ck("one missing word = no match", _PpvMatches(t, ["show", "bath"]), false)
Ck("not inside a word", _PpvMatches(t, ["ower"]), false)
Ck("case does not matter", _PpvMatches(t, ["nothing"]), true)
Ck("regex characters are literal", _PpvMatches("only $33 tonight (promise)", ["(promise"]), true)

rows := [Map("n", 1, "bought", 2, "last", 30), Map("n", 2, "bought", 9, "last", 10),
         Map("n", 3, "bought", 5, "last", 20)]
order(a) {
    s := ""
    for r in a
        s .= r["n"]
    return s
}
Ck("best sellers first", order(_PpvSortBy(rows, "bought")), "231")
Ck("newest first", order(_PpvSortBy(rows, "last")), "132")
Ck("no date", _PpvDay(0), "?")
r := _PpvLibRow(Map("text", "x", "price", 30.0, "bought", 1, "sent", 4, "id", "db1"), "custom")
Ck("$ per send from the sales", r.per, "7.50")
r := _PpvLibRow(Map("text", "x", "price", 30.0, "bought", 0, "sent", 0, "id", "db2"), "custom")
Ck("never sent: no $ per send", r.per, "")

Out(pass " passed, " fail " failed")
ExitApp(fail ? 1 : 0)
