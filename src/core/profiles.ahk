#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  profiles.ahk — whose keys MMA is using, and switching between people.
; ───────────────────────────────────────────────────────────────────────────────
;  Silly and a friend share this PC with completely different binds (2026-11-29).
;  A profile = userdata\config\profiles\<name>\ with that person's hotkeys.ini,
;  shortcuts.ini, hotstring_key_expiry.ini and hotstring_usage.ini. Which one is
;  active is userdata\config\profile.ini; paths.ahk resolves it at load in every process.
;
;  Type __profile anywhere (or bind gui.profile): a menu at the mouse lists the
;  profiles, ticks the active one, and offers "New profile…". Choosing one saves
;  it and RESTARTS MMA, because every script and service reads its keys once, at
;  start. A new profile starts with the default keys (hotkeys.default.ini) and the
;  default typed shortcuts (shortcuts.default.ini), or as a copy of the current one.
;
;  SNAPSHOT (Silly, 2026-12-04: "profiles should also remember model names, a
;  complete config snapshot"). Keys were always per profile; everything else
;  (settings.cfg with Model1..12 and the MPPV prices, llm.ini, autoword.ini,
;  hotstring_overloads.ini) was shared, so switching to a friend's keys kept your
;  models. Now a switch first files the shared config into the OLD profile's
;  snapshot\ folder, then puts the NEW profile's snapshot back (if it has one),
;  then restarts. Nothing reads from snapshot\ while MMA runs: the live files stay
;  where every reader already looks. A profile with no snapshot yet keeps the
;  config as it is. The menu shows the models each profile remembers.
;
;  Lives in the main window's process; CORE_Arm calls PROFILE_Arm.
; ═══════════════════════════════════════════════════════════════════════════════

PROFILE_Arm() {
    ; Built in rather than in shortcuts.ini: that file is per profile, and the one
    ; way out of a profile must exist in every profile.
    try Hotstring(":*X:__profile", (*) => PROFILE_Menu())
    HK_Bind("gui.profile", (*) => PROFILE_Menu())
    try A_IconTip := "MMA — profile: " MMA_PROFILE
    LOGI("profile", "active profile: " MMA_PROFILE "  (" MMA_PROFILE_DIR ")")
}

; The shared config a profile snapshot carries. Keys (hotkeys.ini, shortcuts.ini)
; already live in the profile folder itself.
global PROFILE_SNAP_FILES := ["settings.cfg", "llm.ini", "autoword.ini", "hotstring_overloads.ini"]

; Copy the snapshot files that exist from one folder to another. Returns how many.
; Pure file work, so tools\test\profile_snapshot_test.ahk runs it on temp folders.
PROFILE_SnapCopy(fromDir, toDir) {
    n := 0
    for f in PROFILE_SNAP_FILES {
        if !FileExist(fromDir "\" f)
            continue
        DirCreate(toDir)
        FileCopy(fromDir "\" f, toDir "\" f, true)
        n++
    }
    return n
}

; The model names a folder's settings.cfg remembers: "Cin, Hailey, EVA".
; Empty slots and the "Model N" placeholders are left out.
PROFILE_SnapModels(dir) {
    out := ""
    loop 12 {
        try v := Trim(IniRead(dir "\settings.cfg", "Settings", "Model" A_Index, ""))
        catch
            v := ""
        if (v = "" || RegExMatch(v, "i)^Model \d+$"))
            continue
        out .= (out = "" ? "" : ", ") v
    }
    return out
}

PROFILE_SnapDir(name) => MMA_PROFILES "\" name "\snapshot"

PROFILE_SnapNow(*) {
    n := PROFILE_SnapCopy(MMA_CONFIG, PROFILE_SnapDir(MMA_PROFILE))
    LOGI("profile", "snapshot of " MMA_PROFILE ": " n " files")
    ToolTip("Saved " MMA_PROFILE "'s settings and models (" n " files)")
    SetTimer(() => ToolTip(), -2500)
}

PROFILE_List() {
    out := []
    loop files MMA_PROFILES "\*", "D"
        out.Push(A_LoopFileName)
    return out
}

PROFILE_Menu() {
    m := Menu()
    head := "Profile: " MMA_PROFILE
    m.Add(head, (*) => 0)
    m.Disable(head)
    m.Add()
    for name in PROFILE_List() {
        m.Add(StrReplace(name, "&", "&&"), PROFILE_Pick.Bind(name))
        if (name = MMA_PROFILE)
            m.Check(StrReplace(name, "&", "&&"))
    }
    ; What each profile would bring back: its models, from its snapshot.
    for name in PROFILE_List() {
        dir := (name = MMA_PROFILE) ? MMA_CONFIG : PROFILE_SnapDir(name)
        models := FileExist(dir "\settings.cfg") ? PROFILE_SnapModels(dir) : ""
        line := "      " name ": " (models != "" ? models : "no snapshot yet, keeps today's models")
        m.Add(StrReplace(line, "&", "&&"), (*) => 0)
        m.Disable(StrReplace(line, "&", "&&"))
    }
    m.Add()
    m.Add("Save this profile's settings and models now", PROFILE_SnapNow)
    m.Add("New profile…", (*) => PROFILE_New())
    m.Add("Open this profile's folder", (*) => Run(MMA_PROFILE_DIR))
    m.Show()
}

PROFILE_Pick(name, *) {
    if (name = MMA_PROFILE)
        return
    if MsgBox("Switch to " name "'s keys?`n`nMMA restarts (a few seconds).", "MMA profile", "OKCancel Iconi") != "OK"
        return
    PROFILE_Switch(name)
}

PROFILE_New() {
    r := InputBox("Name for the new profile (e.g. your friend's name):", "New MMA profile", "w340 h130")
    if (r.Result != "OK")
        return
    name := Trim(r.Value)
    if (name = "" || RegExMatch(name, "[\\/:*?`"<>|]") || StrLen(name) > 40) {
        MsgBox("A profile name can't be empty or contain \ / : * ? `" < > |", "New MMA profile", "Iconx")
        return
    }
    dir := MMA_PROFILES "\" name
    if DirExist(dir) {
        MsgBox("There is already a profile called " name ".", "New MMA profile", "Iconx")
        return
    }
    copy := MsgBox("Start " name " with a COPY of " MMA_PROFILE "'s keys?`n`n"
                 . "Yes = copy, then change what differs.`nNo = start from MMA's default keys.",
                   "New MMA profile", "YesNoCancel Iconq")
    if (copy = "Cancel")
        return
    DirCreate(dir)
    if (copy = "Yes") {
        for f in ["hotkeys.ini", "shortcuts.ini"]
            if FileExist(MMA_PROFILE_DIR "\" f)
                FileCopy(MMA_PROFILE_DIR "\" f, dir "\" f)
        PROFILE_SnapCopy(MMA_CONFIG, PROFILE_SnapDir(name))    ; and today's models
    }
    LOGI("profile", "created profile " name (copy = "Yes" ? " (copy of " MMA_PROFILE ")" : " (defaults)"))
    if MsgBox("Profile " name " created. Switch to it now?`n`nMMA restarts.", "New MMA profile", "YesNo Iconi") = "Yes"
        PROFILE_Switch(name)
}

PROFILE_Switch(name) {
    LOGI("profile", "switching " MMA_PROFILE " -> " name ": restarting MMA")
    IniWrite(name, MMA_PROFILE_INI, "Profile", "Active")
    USAGE_Note("profile", MMA_PROFILE " -> " name)
    KillAllScripts()                     ; every script/service re-reads its keys at start
    ; Scripts are down, so nothing writes the config while it is swapped.
    PROFILE_SnapCopy(MMA_CONFIG, PROFILE_SnapDir(MMA_PROFILE))
    if FileExist(PROFILE_SnapDir(name) "\settings.cfg") {
        n := PROFILE_SnapCopy(PROFILE_SnapDir(name), MMA_CONFIG)
        LOGI("profile", "restored " name "'s settings and models (" n " files)")
    }
    Run('"' A_AhkPath '" "' MMA_ROOT '\MMA.ahk"', MMA_ROOT)
    ExitApp
}
