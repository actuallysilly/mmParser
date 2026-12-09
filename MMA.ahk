#Requires AutoHotkey v2.0
; ═══════════════════════════════════════════════════════════════════════════════
;  MMA.ahk — the one thing you double-click.
; ───────────────────────────────────────────────────────────────────────────────
;  A launcher, not the app. The GUI is src\core\ui\main_window.ahk; this only exists so
;  the front door stays at the top of the tree while the code lives in src\.
;
;  Why Run and not #Include: an AHK script's main window is TITLED WITH ITS FULL
;  PATH, and three things depend on that title being the GUI's real path —
;  HK_Broadcast (which finds MMA's scripts by it), processes.ahk (which closes
;  them by it) and sequences.ahk (which builds a WinTitle from MMA_SRC_GUI to post
;  the auto-parse message). #Include would run the GUI under the title "MMA.ahk"
;  and all three would quietly stop matching. Run keeps one canonical identity.
; ═══════════════════════════════════════════════════════════════════════════════

#Include "src\core\hotkeys_and_sending\shared\paths.ahk"
#Include "src\core\system\layout_migrate.ahk"

; userdata\ into config\, data\, live\, cache\ (2026-11-29). Before anything else
; starts, so no window or service has a file open. Does nothing once done.
if LAYOUT_Migrate()
    MMA_CFG := MMA_At(MMA_CONFIG "\settings.cfg", "mass_gui.cfg")

if !FileExist(MMA_SRC_GUI) {
    MsgBox "Cannot find the main window at:`n`n" MMA_SRC_GUI
         . "`n`nMMA.ahk must sit in the repo root, beside src\.", "MMA", 0x10
    ExitApp
}

Run '"' A_AhkPath '" "' MMA_SRC_GUI '"'
ExitApp
