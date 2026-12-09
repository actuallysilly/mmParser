#Requires AutoHotkey v2.0
; profile_snapshot_test.ahk — a profile switch carries the whole config, models included.
; Offline: temp folders only, never userdata. Prints to stdout. Exit 0 = all passed.
#Warn VarUnset, Off      ; profiles.ahk names MMA functions this test does not load
global MMA_PROFILES := A_Temp "\mma_snap_test\profiles"
global MMA_CONFIG   := A_Temp "\mma_snap_test\config"
global MMA_PROFILE  := "Silly"
#Include "../src/core/system/profiles.ahk"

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

root := A_Temp "\mma_snap_test"
try DirDelete(root, true)
DirCreate(MMA_CONFIG)
; settings.cfg is UTF-16 in real life: write it that way.
FileAppend("[Settings]`nModel1=Cin`nModel2=Hailey`nModel3=`nModel4=EVA`nModel6=Model 6`n[SalesTally]`nMppv1=25`n",
           MMA_CONFIG "\settings.cfg", "UTF-16")
FileAppend("[llm]`nModel=artemis`n", MMA_CONFIG "\llm.ini", "UTF-8")

Ck("models read, blanks and placeholders skipped", PROFILE_SnapModels(MMA_CONFIG), "Cin, Hailey, EVA")
Ck("copies what exists", PROFILE_SnapCopy(MMA_CONFIG, PROFILE_SnapDir("Silly")), 2)
Ck("snapshot remembers the models", PROFILE_SnapModels(PROFILE_SnapDir("Silly")), "Cin, Hailey, EVA")

; The friend's profile has its own models; switching puts them back live.
DirCreate(PROFILE_SnapDir("Friend"))
FileAppend("[Settings]`nModel1=Vera`n", PROFILE_SnapDir("Friend") "\settings.cfg", "UTF-16")
Ck("restore copies the friend's config", PROFILE_SnapCopy(PROFILE_SnapDir("Friend"), MMA_CONFIG), 1)
Ck("live config now has the friend's models", PROFILE_SnapModels(MMA_CONFIG), "Vera")
Ck("files the friend lacks are left alone", FileExist(MMA_CONFIG "\llm.ini") != "", true)
; ... and back: Silly's snapshot is intact.
PROFILE_SnapCopy(PROFILE_SnapDir("Silly"), MMA_CONFIG)
Ck("switching back restores Silly's models", PROFILE_SnapModels(MMA_CONFIG), "Cin, Hailey, EVA")
Ck("other sections come back too", IniRead(MMA_CONFIG "\settings.cfg", "SalesTally", "Mppv1", ""), "25")
Ck("no snapshot folder, nothing copied", PROFILE_SnapCopy(PROFILE_SnapDir("Nobody"), MMA_CONFIG), 0)

try DirDelete(root, true)
Out(pass " passed, " fail " failed")
ExitApp(fail ? 1 : 0)
