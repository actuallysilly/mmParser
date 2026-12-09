#Requires AutoHotkey v2.0
#Warn All, StdOut
; log_quiet_dump.ahk — log.ahk's repeat collapsing and change-only lines, written
; to a temp file for mmalog_test.py.   Run with MMA_DEBUG=max in the environment.
;     AutoHotkey64.exe log_quiet_dump.ahk <log file>
#Include "../src/core/hotkeys_and_sending/shared/paths.ahk"
global MMA_LOGFILE := A_Args[1]
; 1. the same line 500 times, then a different one
Loop 500
    LOGI("proc.check", "engine already running")
LOGI("proc.check", "engine died")
; 2. two routine checks taking turns, 50 rounds each
Loop 50 {
    LOGV_Change("proc.engine", "already running")
    LOGV_Change("proc.timer", "already running")
}
; 3. news under the same tag makes the next routine line show once more
LOGI("proc.engine", "died, restarting")
Loop 5
    LOGV_Change("proc.engine", "already running")
; 4. keys that are not tags
Loop 3 {
    LOGV_Change("proc.startup", "A.ahk already running", "proc.startup|A.ahk")
    LOGV_Change("proc.startup", "B.ahk already running", "proc.startup|B.ahk")
}
LOG_ChangeReset("proc.startup|A.ahk")
LOGV_Change("proc.startup", "A.ahk already running", "proc.startup|A.ahk")
LOGI("done", "end")
ExitApp(0)
