<#
    MMA installer.

    Installs what MMA needs and, just as importantly, CONFIGURES MMA for what you
    chose to skip. Run it by double-clicking install.bat.

    What MMA actually needs
    ───────────────────────
      AutoHotkey v2   REQUIRED. Everything core is AHK: masses, follow-ups, alts,
                      branches, PPV, the GUI, the archive, the parser, and even the
                      OCR — srcendor\OCR.ahk drives the OCR engine already built into
                      Windows, so model detection and the stats overlay need nothing
                      extra.

      Python          OPTIONAL, for the four background services:
                        • src\tools\automation\automation.py — the ^!k / ^!u / ^!s
                          hotkeys. Needs numpy; ^!s (count sales) also needs Pillow.
                        • src\services\pinger\pinger.pyw — beeps when a fan tab goes
                          unread. Needs numpy and opencv-python.
                        • src\data_harvesting\typed_messages\typelog.pyw — records what you type in
                          Infloww, to mine for hotstrings. Needs pynput.
                        • src\ai\shift_helpers\autoword\autoword.pyw — next-word suggestions
                          from that corpus. Needs pynput 1.8+.

    Decline Python and this script writes AutomationListener=0 and Pinger=0 into
    userdata\mass_gui.cfg. It is the LISTENER that matters: AutomationListener defaults
    to ON and MMA launches it at startup, so on a machine with no Python you would
    otherwise get a WScript error box every single time MMA starts. Pinger already
    defaults to off, and so do typelog and autoword — those three are written or left
    alone for tidiness, not to prevent anything.

    Usage:
        install.bat                 interactive
        install.bat -WithPython     assume yes to the optional Python features
        install.bat -NoPython       assume no  (configures MMA to not ask for them)
#>
[CmdletBinding()]
param(
    [switch]$WithPython,
    [switch]$NoPython,
    # Make the desktop shortcut and nothing else. This is what createShortcut.bat
    # runs, so the shortcut exists in ONE place rather than being written once
    # here and once again inline in a .bat that drifts out of step with it.
    [switch]$ShortcutOnly
)

$ErrorActionPreference = 'Stop'
# install.ps1 lives in installer\, directly in the MMA folder, so the root is
# ONE level up (it said two until 2026-12-09, wrong since the 12-05 move, and
# every install then failed with "MMA.ahk not found").
# Everything below joins onto $root, so this one line is what moves the
# installer if the file is ever relocated again.
$root = Split-Path $PSScriptRoot -Parent

function Say    { param($m) Write-Host $m }
function Step   { param($m) Write-Host ''; Write-Host "==> $m" -ForegroundColor Cyan }
function Ok     { param($m) Write-Host "    OK   $m" -ForegroundColor Green }
function Warn   { param($m) Write-Host "    WARN $m" -ForegroundColor Yellow }
function Fail   { param($m) Write-Host "    FAIL $m" -ForegroundColor Red }

# The desktop shortcut, in one place. Points at MMA.ahk in the repo root — never
# at anything under tools\ — because the shortcut is how most people start MMA
# and a shortcut aimed at a moved file is a silent, permanent breakage. (It has
# happened: a stale build once shipped a shortcut to mass_gui.ahk, a file the
# tree it had just installed no longer contained.)
function New-DesktopShortcut {
    try {
        $target = Join-Path $root 'MMA.ahk'
        if (-not (Test-Path $target)) { throw "MMA.ahk not found in $root" }
        $desktop = [Environment]::GetFolderPath('Desktop')
        $ws = New-Object -ComObject WScript.Shell
        $sc = $ws.CreateShortcut((Join-Path $desktop 'MMA.lnk'))

        # Point at the INTERPRETER with the script as an argument, not at the
        # .ahk itself. A shortcut to a .ahk only works while .ahk files are
        # ASSOCIATED, and 'not associated' is the usual state immediately after
        # the winget install this same script may have just performed - so the
        # shortcut it left behind opened Notepad, or nothing.
        # installer/packaging/MMA.iss has always done it this way. This was the copy
        # that was wrong, and it is the third thing the two installers disagreed
        # about, after the pip list and the folder name.
        $exe = Find-AutoHotkey
        if ($exe) {
            $sc.TargetPath = $exe
            $sc.Arguments  = "`"$target`""
        } else {
            # No v2 interpreter anywhere. The association is the only remaining
            # hope, so aim at the script and let Windows try.
            $sc.TargetPath = $target
        }
        $sc.WorkingDirectory = $root
        $icon = Join-Path $root 'src\assets\icon.ico'
        if (Test-Path $icon) { $sc.IconLocation = $icon }
        $sc.Save()
        Ok "created: $(Join-Path $desktop 'MMA.lnk')"
    } catch {
        Warn "could not create the shortcut: $($_.Exception.Message)"
    }
}

# ── capability probes ────────────────────────────────────────────────────────
# Detect by CAPABILITY, never by `winget list`. winget only knows what winget
# installed: this very machine has a working Python 3.14 on PATH that
# `winget list --id Python.Python.3.12` reports as "no installed package found".
# Asking the tool itself is the only answer that is actually true.

function Find-AutoHotkey {
    $candidates = @(
        "$env:ProgramFiles\AutoHotkey\v2\AutoHotkey64.exe",
        "$env:ProgramFiles\AutoHotkey\v2\AutoHotkey32.exe",
        "${env:ProgramFiles(x86)}\AutoHotkey\v2\AutoHotkey64.exe",
        "$env:LOCALAPPDATA\Programs\AutoHotkey\v2\AutoHotkey64.exe"
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path $c)) { return $c }
    }
    # Fall back to PATH, but only accept a v2 binary — a v1 AutoHotkey.exe would
    # load every MMA script and fail on the first line, which looks like MMA is
    # broken rather than like the wrong AHK is installed.
    $cmd = Get-Command 'AutoHotkey64.exe' -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Get-AhkVersion {
    param($exe)
    try { return (Get-Item $exe).VersionInfo.ProductVersion } catch { return '?' }
}

function Find-Python {
    # The launcher first: `py -3` picks a real install and ignores the Store stub.
    # Then plain python. A bare WindowsApps\python.exe is often an App Execution
    # Alias that opens the Microsoft Store and prints nothing — running it with
    # --version is what tells the difference.
    foreach ($try in @(@{exe='py'; args=@('-3','--version')}, @{exe='python'; args=@('--version')})) {
        $cmd = Get-Command $try.exe -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        try {
            $out = & $try.exe $try.args 2>&1 | Out-String
        } catch { continue }
        if ($out -match 'Python\s+(\d+)\.(\d+)\.(\d+)') {
            $major = [int]$Matches[1]; $minor = [int]$Matches[2]
            if ($major -eq 3 -and $minor -ge 9) {
                if ($try.exe -eq 'py') { return @{ Cmd = 'py'; Prefix = @('-3'); Version = "$major.$minor.$($Matches[3])" } }
                return @{ Cmd = 'python'; Prefix = @(); Version = "$major.$minor.$($Matches[3])" }
            }
            Warn "found Python $major.$minor, but MMA's dependencies want 3.9+"
        }
    }
    return $null
}

function Test-Winget {
    return [bool](Get-Command winget -ErrorAction SilentlyContinue)
}

function Update-SessionPath {
    # A winget install edits the PATH in the registry, but THIS process keeps the
    # environment it started with — so a freshly installed python is invisible
    # until we re-read it. Without this the script installs Python and then
    # reports it cannot find Python.
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user    = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($machine, $user) | Where-Object { $_ }) -join ';'
}

function Invoke-Winget {
    <#
      --no-upgrade is the important flag. WITHOUT it, `winget install <id>` on a
      package you already have does NOT no-op: it finds the existing install and
      tries to UPGRADE it, so someone with a working AutoHotkey 2.0.19 would get
      silently moved to 2.0.26 by an installer they ran to set up something else.
      With it, an existing install is left completely alone.

      Exit codes are not worth decoding here (an "already installed, nothing to
      do" run exits non-zero, e.g. 0x8A15002B). The caller re-probes for the tool
      afterwards instead, which is the thing we actually care about.
    #>
    param([string]$Id, [string]$Label)

    Say "    installing $Label via winget (existing installs are left alone)..."
    # NOT $args — that is an automatic variable in PowerShell.
    $wgArgs = @(
        'install', '--id', $Id, '--exact',
        '--no-upgrade',
        '--accept-package-agreements', '--accept-source-agreements',
        '--disable-interactivity'
    )
    & winget @wgArgs 2>&1 | ForEach-Object { Say "      $_" }
}

# ── ini writing ──────────────────────────────────────────────────────────────
# mass_gui.cfg is UTF-16LE. Set-Content/Add-Content would write UTF-8 or ANSI and
# corrupt it, so use the same Win32 call AHK's IniWrite uses — it respects the
# file's existing encoding.
if (-not ([System.Management.Automation.PSTypeName]'MmaIni').Type) {
    Add-Type -Namespace '' -Name 'MmaIni' -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode, SetLastError = true)]
public static extern bool WritePrivateProfileString(string section, string key, string val, string filePath);
'@
}

function Set-IniValue {
    param([string]$Path, [string]$Section, [string]$Key, [string]$Value)
    if (-not [System.IO.Path]::IsPathRooted($Path)) {
        throw "Set-IniValue needs a full path (Windows resolves a bare name against the Windows directory)"
    }
    [void][MmaIni]::WritePrivateProfileString($Section, $Key, $Value, $Path)
}

# ── shortcut only ────────────────────────────────────────────────────────────
# createShortcut.bat's entire job. It sits here, below the probes, because
# New-DesktopShortcut calls Find-AutoHotkey - and above the run section, so
# nothing has happened yet: no winget call, no cfg write, no Python. Exactly
# what someone who installed AutoHotkey by hand asked for.
if ($ShortcutOnly) {
    Step 'Desktop shortcut'
    New-DesktopShortcut
    exit 0
}

# ── run ──────────────────────────────────────────────────────────────────────
Say ''
Say '  MMA installer'
Say '  ============='
Say "  folder: $root"

if ($WithPython -and $NoPython) {
    Fail 'pass either -WithPython or -NoPython, not both'
    exit 1
}

$hasWinget = Test-Winget
if (-not $hasWinget) {
    Warn 'winget not found (needs Windows 10 1809+ / Windows 11, or "App Installer" from the Store).'
    Warn 'Nothing can be installed automatically — the checks below still tell you what is missing.'
}

# ── 1. AutoHotkey v2 (required) ──────────────────────────────────────────────
Step 'AutoHotkey v2  (required)'
$ahk = Find-AutoHotkey
if ($ahk) {
    Ok "already installed: $ahk  (v$(Get-AhkVersion $ahk)) — left untouched"
} elseif ($hasWinget) {
    Invoke-Winget -Id 'AutoHotkey.AutoHotkey' -Label 'AutoHotkey v2'
    Update-SessionPath
    $ahk = Find-AutoHotkey
    if ($ahk) { Ok "installed: $ahk  (v$(Get-AhkVersion $ahk))" }
    else       { Fail 'AutoHotkey still not found after the install attempt.' }
} else {
    Fail 'not installed. Get it from https://www.autohotkey.com/  (choose v2)'
}

# ── 2. optional Python features ──────────────────────────────────────────────
Step 'Python  (optional — 3 automation hotkeys + the unread pinger)'
Say '    Skipping this is fine. Everything else in MMA works without it:'
Say '    masses, follow-ups, alts, branches, PPV, archive, parser, hotkeys,'
Say '    model detection and the stats overlay are all pure AutoHotkey.'
Say ''

$wantPython = $false
if ($WithPython)   { $wantPython = $true }
elseif ($NoPython) { $wantPython = $false }
else {
    $answer = Read-Host '    Install the optional Python features? [y/N]'
    $wantPython = ($answer -match '^[Yy]')
}

$pythonReady = $false
if ($wantPython) {
    $py = Find-Python
    if ($py) {
        Ok "already installed: Python $($py.Version) — left untouched"
    } elseif ($hasWinget) {
        Invoke-Winget -Id 'Python.Python.3.12' -Label 'Python 3.12'
        Update-SessionPath
        $py = Find-Python
        if ($py) { Ok "installed: Python $($py.Version)" }
        else     { Fail 'Python still not found after the install attempt.' }
    } else {
        Fail 'not installed. Get it from https://www.python.org/downloads/'
    }

    if ($py) {
        # ONE list, and it is not this file's. requirements.txt at the repo root
        # pulls in each service's own requirements.txt, so a dependency is
        # declared next to the code that imports it and both installers get it.
        # This script and installer/packaging/MMA.iss each used to carry their own
        # hand-written copy, and they had already drifted: the .exe installed no
        # pynput, so typelog and autoword refused to start on machines whose
        # owner had been told Python was set up.
        $reqs = Join-Path $root 'requirements.txt'
        if (-not (Test-Path $reqs)) { throw "requirements.txt not found at $reqs" }
        Say '    installing Python packages from requirements.txt ...'
        # Deliberately NOT --upgrade: if numpy/opencv are already present and
        # working, moving them to a new major version is a good way to break
        # automation.py for someone who only ran this to get a shortcut.
        $pipArgs = @($py.Prefix) + @('-m', 'pip', 'install', '--quiet', '-r', $reqs)

        # Two PowerShell 5.1 traps in these four lines:
        #  • `2>&1` on a NATIVE command wraps each stderr line in an ErrorRecord,
        #    which with $ErrorActionPreference='Stop' throws — so a pip that merely
        #    prints a warning would be reported as a hard failure. Drop to
        #    'Continue' for the duration of the native calls.
        #  • Embedded double quotes are STRIPPED on the way to a native command:
        #    -c 'import x; print("ok")' arrives as print(ok) and dies with a
        #    SyntaxError. So the probe carries no quotes and is judged by its
        #    exit code instead.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & $py.Cmd @pipArgs 2>&1 | ForEach-Object { Say "      $_" }
            $pipCode = $LASTEXITCODE

            # A smoke test of the four modules the services import, NOT a second
            # copy of the list — requirements.txt is the source of truth. A new
            # package that is not named here still installs; it simply is not
            # smoke-tested, which is the safe direction for this to drift in.
            $probe = @($py.Prefix) + @('-c', 'import numpy, PIL, cv2, pynput')
            & $py.Cmd @probe 2>&1 | ForEach-Object { Say "      $_" }
            if ($LASTEXITCODE -eq 0) {
                Ok 'numpy, pillow, opencv-python and pynput are importable'
                $pythonReady = $true
            } elseif ($pipCode -ne 0) {
                Fail "pip install failed (exit $pipCode) - are you online?"
            } else {
                Fail 'packages installed but could not be imported'
            }
        } catch {
            Fail "pip failed: $($_.Exception.Message)"
        } finally {
            $ErrorActionPreference = $prevEap
        }
    }
} else {
    Say '    skipping Python.'
}

# ── 3. configure MMA to match ────────────────────────────────────────────────
Step 'Configuring MMA'
# userdata\config\settings.cfg since 2026-11-29; MMA moves an old mass_gui.cfg on start.
$cfg = Join-Path $root 'userdata\config\settings.cfg'
$oldCfg = Join-Path $root 'userdata\mass_gui.cfg'
if (-not (Test-Path $cfg) -and (Test-Path $oldCfg)) { $cfg = $oldCfg }
if (-not (Test-Path $cfg)) {
    Warn 'userdata\config\settings.cfg not found — MMA will create it with defaults on first run.'
    if (-not $pythonReady) {
        Warn 'Without Python, turn OFF "Automation listener" in Settings on first launch.'
    }
} elseif ($pythonReady) {
    Set-IniValue -Path $cfg -Section 'Settings' -Key 'AutomationListener' -Value '1'
    Ok 'automation listener enabled (AutomationListener=1)'
    Say '    The unread pinger stays off by default — it makes noise. Turn it on in Settings.'
} else {
    # This is the whole reason the installer touches the cfg. Both default to on
    # for the listener, and MMA launches it at startup, so a Python-less machine
    # gets a WScript error dialog on every single launch until this is set.
    Set-IniValue -Path $cfg -Section 'Settings' -Key 'AutomationListener' -Value '0'
    Set-IniValue -Path $cfg -Section 'Settings' -Key 'Pinger' -Value '0'
    Ok 'automation listener and pinger disabled (no Python) — no startup error box'
    Say '    Re-run this installer with -WithPython later to turn them on.'
}

# ── 4. desktop shortcut ──────────────────────────────────────────────────────
Step 'Desktop shortcut'
New-DesktopShortcut

# ── summary ──────────────────────────────────────────────────────────────────
Say ''
Say '  --------------------------------------------------------------'
if ($ahk) {
    Say '  MMA is ready. Launch it from the desktop shortcut, or run MMA.ahk.'
    if ($pythonReady) {
        Say '  Automation hotkeys (^!k / ^!u / ^!s) are available.'
        Say '  The unread pinger is installed but off — enable it in Settings.'
    } else {
        Say '  Running without the Python extras: the 3 automation hotkeys and the'
        Say '  unread pinger are off. Everything else works.'
    }
} else {
    Say '  AutoHotkey v2 is still missing — MMA cannot run until it is installed.'
}
Say '  --------------------------------------------------------------'

if (-not $ahk) { exit 1 }
exit 0
