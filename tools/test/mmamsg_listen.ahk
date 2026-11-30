#Requires AutoHotkey v2.0
#SingleInstance Off
; mmamsg_listen.ahk — a stand-in MMA script for mmamsg_test.py: writes every MMA
; message it receives to <out file>, one "msg wparam" line each. Hidden window
; only; ends by itself after 30 s.     AutoHotkey64.exe mmamsg_listen.ahk <out>
Persistent
out := A_Args[1]
Loop 0x23
    OnMessage(0x8000 + A_Index, Got)
Got(wp, lp, msg, hwnd) {
    global out
    FileAppend(Format("0x{:X}", msg) " " wp "`n", out, "UTF-8-RAW")
    return 1
}
FileAppend("ready`n", out, "UTF-8-RAW")
SetTimer(() => ExitApp(), -30000)
