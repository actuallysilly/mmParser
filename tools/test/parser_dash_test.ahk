#Requires AutoHotkey v2.0
#Warn VarUnset, StdOut
; Parser regression test: dash-only separator lines (Silly's mass, 2026-11-28:
; a trailing `---` put the whole mass into the PPV). Run:
;   AutoHotkey64.exe /ErrorStdOut tools\test\parser_dash_test.ahk
#Include "..\..\src\core\paths.ahk"
#Include "..\..\src\mass\store.ahk"
#Include "..\..\src\mass\parser.ahk"

; The parser reads these globals, which live in the main window files (copied here).
global keyMap := Map(
    "!mm", "mass", "!mma", "mass", "mm", "mass", "mma", "mass",
    "f1", "fu1", "f1.5", "fu1_5", "f1.7", "fu1_7",
    "f2", "fu2", "f2.5", "fu2_5", "f2.7", "fu2_7",
    "f3", "fu3", "f3.5", "fu3_5", "f3.7", "fu3_7",
    "f1.1", "fu1", "f1.2", "fu1_5", "f1.3", "fu1_7", "f2.1", "fu2", "f2.2", "fu2_5", "f2.3", "fu2_7",
    "f3.1", "fu3", "f3.2", "fu3_5", "f3.3", "fu3_7",
    "ppv", "ppv_base", "ppvfu1", "ppv_f1", "ppvfu2", "ppv_f2", "ppvfu3", "ppv_f3")
global AHK_CHARS := ["``", Chr(34), ";"]
global PREFIX_EXCEPTIONS := Map("http",1, "https",1, "ftp",1, "ftps",1, "mailto",1, "tel",1, "file",1)
global edCtrls := Map()
for f in ["mass", "fu1", "fu1_5", "fu1_7", "fu2", "fu2_5", "fu2_7", "fu3", "fu3_5", "fu3_7",
          "ppv_base", "ppv_f1", "ppv_f2", "ppv_f3"]
    edCtrls["m1_" f] := {Value: ""}

fails := 0
out(s) => FileAppend(s "`n", "*")
Parse(text) {
    for k, c in edCtrls
        c.Value := ""
    FillTab(StrSplit(text, "`n"), 1)
}
Check(label, field, want) {
    global fails
    got := edCtrls["m1_" field].Value
    ok := (got == want)
    fails += !ok
    out((ok ? "ok   " : "FAIL ") label ": " field " = " SubStr(StrReplace(got, "`r`n", " / "), 1, 70)
        . (ok ? "" : "   (want: " SubStr(want, 1, 60) ")"))
}

body := "!mma wanna watch me masturbate?`n`n"
      . "i really love being the worst girl imaginable and touching my body ALL over`n"
      . "and since its black friday do you think u could help me do it the easy way`n`n"
      . "i want you to get that cock wet, spit on it and then stroke it with 2 fingers`n"
      . "while watching me teasing tease myself and stripping for you.. so tell me should we do it right fucking now?`n"
f1 := "i really love being the worst girl imaginable and touching my body ALL over"
f2 := "i want you to get that cock wet, spit on it and then stroke it with 2 fingers"

for sep in ["", "-", "--", "---", "----", "------------"] {
    Parse(body (sep = "" ? "" : "`n" sep "`n"))
    tag := sep = "" ? "(no separator)" : "'" sep "' at the end"
    Check(tag, "mass", "wanna watch me masturbate?")
    Check(tag, "fu1", f1)
    Check(tag, "fu2", f2)
    Check(tag, "ppv_base", "")
}
; a separator BETWEEN groups is a group break, nothing more
Parse("!mma hi`n`nfirst`n---`nsecond`n")
Check("'---' between groups", "fu1", "first")
Check("'---' between groups", "fu2", "second")
; after a ppv marker, the fence still means "multi-line PPV caption"
Parse("!mma hi`n`nf one`n`nppv`nline one`n`nline two`n---`nthanks babe`n")
Check("fence after ppv", "ppv_base", "line one`r`n`r`nline two")
Check("fence after ppv", "ppv_f1", "thanks babe")
Check("fence after ppv", "fu1", "f one")

; .1/.2/.3 = parts 1/2/3 (Silly, 2026-11-29), same slots as bare / .5 / .7
Parse("!mma hi`nf1.1 one a`nf1.2 one b`nf1.3 one c`nf2.1 two a`nf2.2 two b`n")
Check("f1.1/.2/.3", "fu1", "one a")
Check("f1.1/.2/.3", "fu1_5", "one b")
Check("f1.1/.2/.3", "fu1_7", "one c")
Check("f2.1/.2", "fu2", "two a")
Check("f2.1/.2", "fu2_5", "two b")
; the old spelling still works
Parse("!mma hi`nf1 one`nf1.5 two`nf1.7 three`n")
Check("f1/.5/.7 unchanged", "fu1_5", "two")
Check("f1/.5/.7 unchanged", "fu1_7", "three")

out(fails ? fails " FAILED" : "ALL OK")
ExitApp fails ? 1 : 0
