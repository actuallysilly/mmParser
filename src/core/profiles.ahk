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
    m.Add()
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
    Run('"' A_AhkPath '" "' MMA_ROOT '\MMA.ahk"', MMA_ROOT)
    ExitApp
}
