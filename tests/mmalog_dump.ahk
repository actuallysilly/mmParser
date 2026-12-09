#Requires AutoHotkey v2.0
#Warn All, StdOut
; mmalog_dump.ahk — log.ahk writes a few lines into a temp file, for
; mmalog_test.py to compare the line shape with mmalog.py's.
;     AutoHotkey64.exe mmalog_dump.ahk <log file>
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
global MMA_LOGFILE := A_Args[1]
LOGI("map.read", "found 2 windows")
LOGW("a.very.long.tag.that.is.cut.at.22", "multi`nline`tmessage")
LOG_Ok("proc.engine", "started")
LOG_Bail("gui.parse", "nothing to do")
ExitApp(0)
