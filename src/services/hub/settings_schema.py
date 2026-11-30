r"""
hub/settings_schema.py — every Settings row, for the Python hub.

Ported 2026-11-29 from SETTINGS_Fields() in src/ui/settings_core.ahk (AHK). The
fixed rows are data (ROWS); the rows that build themselves from other values are
the functions under it, in the order AHK built them:

    models   one name + one site row per active model
    order    which model is on Infloww tab N / Fansly card N
    mppv     one MPPV-prices row per model (sales tally)
    credit   the corner pictures in assets\\decoration\\, plus the current one
    lmpath   the fine-tuned models in data\ai\corpus\models, plus the current one

tools/test/settings_schema_test.py proves this matches the AHK list field for
field, against your real settings. Until the AHK windows are deleted, a row added
there must be added here too, and that test is what notices.

    rows = build(cur)        cur(id, iniSect, iniKey, default) -> the value to show
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
from typing import Callable

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import mmapaths as UD  # noqa: E402  every userdata path, named once
import mmaini         # noqa: E402

MASS_MODELS_MAX = 12          # src/mass/store.ahk
DECOR = UD.MMA_ROOT / "assets" / "decoration"

# ── the fixed rows, in AHK order; ("dyn", name) = a computed block goes here ──
ROWS: list = [
    {'id': 'waitTime', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'WaitTime', 'type': 'int', 'def': '1500', 'label': 'Wait between sent messages (ms)', 'help': 'How long MMA pauses between the parts of a follow-up. Lower is faster and more likely to outrun the page. Changing it restarts MMA.', 'opts': None, 'warn': True, 'file': '', 'tool': ''},
    {'id': 'DefaultHotkeyFile', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'DefaultHotkeyFile', 'type': 'text', 'def': 'TEMP.ahk', 'label': 'Default file for new hotstrings', 'help': 'Which account file the Add-hotstring dialog writes to unless you pick another.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'HotkeyExpiryDays', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'HotkeyExpiryDays', 'type': 'int', 'def': '10', 'label': 'Hotstring keys expire after (days)', 'help': "What the Add-hotstring dialog's Expires box starts at. When a key's date passes, the key is released and the hotstring is kept. 0 = never.", 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'AutoRestart', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'AutoRestart', 'type': 'bool', 'def': '0', 'label': 'Restart scripts that die', 'help': 'A watchdog checks every 5 seconds and relaunches anything on the startup list that has stopped.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'AutoRecordShift', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'AutoRecordShift', 'type': 'bool', 'def': '1', 'label': 'Record every shift with OBS', 'help': 'When the Infloww Messages window opens, start OBS on its Shifts profile, recording to D:\\ShiftRecordings. Once per window; if OBS is already open it is left alone.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'StartupScripts', 'sect': 'General', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'StartupScripts', 'type': 'text', 'def': 'general.ahk', 'label': 'Scripts started with MMA', 'help': 'Comma-separated. general.ahk holds your hotstrings, so it belongs here unless you know otherwise.', 'opts': None, 'warn': True, 'file': '', 'tool': ''},
    {'id': 'ModelCount', 'sect': 'Models', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'ModelCount', 'type': 'choice', 'def': '3', 'label': 'Active models', 'help': 'Changing this restarts MMA.', 'opts': [[str(n), str(n)] for n in range(1, MASS_MODELS_MAX + 1)], 'warn': True, 'file': '', 'tool': ''},
    ("dyn", "models"),
    {'id': 'SharedKeys', 'sect': 'Models', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'SharedKeys', 'type': 'bool', 'def': '1', 'label': 'Enabled - the shared [mass.active] keys resolve to the model you are working on', 'help': 'Off: the shared keys go quiet and only the numbered per-model keys send. Applies to the next keypress - no restart.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'inflowwMatch', 'sect': 'Models', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'ModelMatch', 'type': 'choice', 'def': 'name', 'label': 'OnlyFans (Infloww)', 'help': 'How MMA decides which model is on screen in Infloww. Says nothing about Fansly.', 'opts': [['manual', 'Manual - I pick with the GUI'], ['name', 'by name (OCR)'], ['position', 'by tab position']], 'warn': False, 'file': '', 'tool': ''},
    {'id': 'fanslyMatch', 'sect': 'Models', 'grp': '', 'iniSect': 'Fansly', 'iniKey': 'Match', 'type': 'choice', 'def': 'position', 'label': 'Fansly', 'help': 'How MMA decides which model is on the Fansly rail. Says nothing about Infloww.', 'opts': [['manual', 'Manual - I pick with the GUI'], ['name', 'by name (OCR)'], ['position', 'by rail position']], 'warn': False, 'file': '', 'tool': ''},
    ("dyn", "order"),
    {'id': 'WalletCheckFu3', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'WalletCheckFu3', 'type': 'bool', 'def': '0', 'label': 'Check the wallet before FU3', 'help': "Reads the fan's balance and skips FU3 if there is nothing in it.", 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'OpenTabFu2', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'OpenTabFu2', 'type': 'bool', 'def': '0', 'label': 'Open a new tab after FU2', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'OpenTabFu3', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'OpenTabFu3', 'type': 'bool', 'def': '0', 'label': 'Open a new tab after FU3', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'OpenTabPpv', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'OpenTabPpv', 'type': 'bool', 'def': '0', 'label': 'Open a new tab after a PPV', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'DefaultFu3', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'DefaultFu3', 'type': 'text', 'def': '', 'label': 'Default FU3', 'help': 'Sent as FU3 when the mass does not define one. Leave empty to send nothing.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'AltStageNoGui', 'sect': 'Sending', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'AltStageNoGui', 'type': 'bool', 'def': '0', 'label': 'Stage branches without the picker window', 'help': 'TAB walks the staged alternatives in the chat box instead of opening the Variants grid.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    {'id': 'Theme', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'Theme', 'type': 'choice', 'def': 'pink', 'label': 'Theme', 'help': 'Applies to every MMA window.', 'opts': [['pink', 'Pink'], ['dark', 'Dark'], ['classic', 'Classic']], 'warn': False, 'file': '', 'tool': ''},
    {'id': 'MainWindowShell', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'MainWindowShell', 'type': 'choice', 'def': 'webview', 'label': 'Main window', 'help': 'WebView draws the panel with Edge and CSS and is what MMA opens. Classic is the Win32 window — pick it if WebView2 will not start on this machine.', 'opts': [['webview', 'WebView (Edge)'], ['legacy', 'Classic (Win32)']], 'warn': True, 'file': '', 'tool': ''},
    {'id': 'SettingsShell', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'SettingsShell', 'type': 'choice', 'def': 'python', 'label': 'Settings window', 'help': 'This window, or the Win32 tabs. Classic Settings is the only place the calibration drags, the region pickers and the detector probes live, so it stays reachable either way from the link below.', 'opts': [['python', 'Python (new)'], ['webview', 'WebView (Edge)'], ['legacy', 'Classic (Win32)']], 'warn': False, 'file': '', 'tool': ''},
    {'id': 'HotkeysShell', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'HotkeysShell', 'type': 'choice', 'def': 'python', 'label': 'Hotkey editor', 'help': 'Both read and write the same hotkeys.ini and capture keys the same way — the WebView one draws them as keycaps and puts the clashes on the row. If Edge will not start it opens the Win32 one for you.', 'opts': [['python', 'Python (new)'], ['webview', 'WebView (Edge)'], ['legacy', 'Classic (Win32)']], 'warn': False, 'file': '', 'tool': ''},
    {'id': 'LegacyLoadSaveUI', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'LegacyLoadSaveUI', 'type': 'bool', 'def': '0', 'label': 'Use the legacy Load/Save grid', 'help': 'Off gives one Load and one Save for the tab in front of you. On gives the per-model grid, which is the only way to load a model you are not looking at.', 'opts': None, 'warn': True, 'file': '', 'tool': ''},
    {'id': 'ArchiveOnParse', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'ArchiveOnParse', 'type': 'bool', 'def': '1', 'label': 'Archive every mass you Parse', 'help': 'Keeps a dated copy of each pasted mass so you can find it again.', 'opts': None, 'warn': False, 'file': '', 'tool': 'archive'},
    {'id': 'ArchiveSeparator', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'default_archive_separator', 'type': 'text', 'def': '\\n', 'label': 'Export separator', 'help': 'Goes between masses in an exported .txt. \\n is a line break, \\t a tab. Empty means \\n.', 'opts': None, 'warn': False, 'file': '', 'tool': 'archive'},
    {'id': 'CreditPicture', 'sect': 'Interface', 'grp': '', 'iniSect': 'Settings', 'iniKey': 'CreditPicture', 'type': 'bool', 'def': '1', 'label': 'Show the corner picture', 'help': 'The artwork in the bottom-right of the main window.', 'opts': None, 'warn': False, 'file': '', 'tool': ''},
    ("dyn", "credit"),
    {'id': 'awRender', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Mode', 'iniKey': 'Render', 'type': 'choice', 'def': 'off', 'label': 'Show suggestions', 'help': 'Off still predicts, and logs what it would have said to debuglogs\\autoword_shadow.log.', 'opts': [['strip', 'Strip near the message box'], ['off', 'Off (measure only)']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awPredict', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Mode', 'iniKey': 'Predict', 'type': 'choice', 'def': 'nextword', 'label': 'What to predict', 'help': 'Completion ignores the words before; Both uses them and falls back to completion when it has never seen them.', 'opts': [['nextword', 'Next word, from the words before it'], ['completion', 'Complete the word being typed'], ['both', 'Both']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awMinChars', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Suggest', 'iniKey': 'MinChars', 'type': 'choice', 'def': '1', 'label': 'When to suggest', 'help': 'Before any letter, the right word is in the list about 47% of the time; after one letter, 73%.', 'opts': [['1', 'After the first letter (measured best)'], ['0', 'Right after space, before any letter'], ['2', 'After two letters']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awListSize', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Suggest', 'iniKey': 'ListSize', 'type': 'int', 'def': '3', 'label': 'How many to show', 'help': 'Measured: 3 saves the most keystrokes; past 3 you are reading for nothing.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awMinSaving', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Suggest', 'iniKey': 'MinSaving', 'type': 'int', 'def': '1', 'label': 'Least letters saved', 'help': 'Hide a suggestion that saves fewer letters than this. 1 measured best; higher cuts to, so, me — the easiest words to predict.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awPreferContent', 'sect': 'Autoword', 'grp': 'Suggestions', 'iniSect': 'Suggest', 'iniKey': 'PreferContentWords', 'type': 'choice', 'def': 'off', 'label': 'Prefer real words', 'help': 'Rank real words above stop words (to, the, you, it), which are quicker to type than to pick. Before the first letter needs When to suggest = right after space. Weights and the word list are in autoword.ini.', 'opts': [['off', 'Off (plain ranking)'], ['empty', 'Only before the first letter'], ['always', 'Always']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awPredictor', 'sect': 'Autoword', 'grp': 'Model', 'iniSect': 'Model', 'iniKey': 'Predictor', 'type': 'choice', 'def': 'ngram', 'label': 'Who ranks them', 'help': 'The language model reads the whole sentence and your previous message; it needs the GPU. Shadow shows the n-gram and logs both, to debuglogs\\autoword_lm_shadow.log.', 'opts': [['ngram', 'n-gram (fast, no GPU)'], ['lm', 'Language model'], ['shadow', 'Shadow (n-gram shown, both measured)']], 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    ("dyn", "lmpath"),
    {'id': 'awLmContext', 'sect': 'Autoword', 'grp': 'Model', 'iniSect': 'Model', 'iniKey': 'Context', 'type': 'choice', 'def': 'typed', 'label': 'What it reads first', 'help': "The open chat needs Features ▸ Chat reader on; it uses the reader's OCR and falls back to your last message when that is missing.", 'opts': [['typed', 'Your last sent message'], ['chat', 'The open chat (OCR, fan and model)']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awLmWeight', 'sect': 'Autoword', 'grp': 'Model', 'iniSect': 'Model', 'iniKey': 'LmWeight', 'type': 'text', 'def': '0.5', 'label': 'n-gram weight in the mix', 'help': 'Suggestions are ranked by LM + weight × log(n-gram). 0.5 to 1 measured best.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awAutoChars', 'sect': 'Autoword', 'grp': 'Typing for you', 'iniSect': 'Suggest', 'iniKey': 'AutoCompleteChars', 'type': 'int', 'def': '0', 'label': 'Type the word after', 'help': 'Letters typed before an obvious word (the only one you have ever typed here) is typed for you. 0 = never; 3 is a sane start.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awAutoSeen', 'sect': 'Autoword', 'grp': 'Typing for you', 'iniSect': 'Suggest', 'iniKey': 'AutoCompleteSeen', 'type': 'int', 'def': '5', 'label': 'Only words seen at least', 'help': 'Times. Measured at 3 letters: 5 is right 97% of the time, 10 is 98% but fires a third less.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awAutoIdle', 'sect': 'Autoword', 'grp': 'Typing for you', 'iniSect': 'Suggest', 'iniKey': 'AutoCompleteIdleMs', 'type': 'int', 'def': '250', 'label': 'Wait for a pause of', 'help': "Milliseconds of no typing before it types. 0 typed 'feelinging': it acted a keystroke behind your fingers.", 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awAutoFrag', 'sect': 'Autoword', 'grp': 'Typing for you', 'iniSect': 'Suggest', 'iniKey': 'AutoCompleteOnlyFragments', 'type': 'choice', 'def': 'true', 'label': 'Finished words', 'help': 'do → does is right most of the time and still wrong: you were done.', 'opts': [['true', 'Never extend a word you had finished'], ['false', 'Extend them too']], 'warn': False, 'file': 'autoword', 'tool': 'autoword', 'keep_current': True},
    {'id': 'awAutoNever', 'sect': 'Autoword', 'grp': 'Typing for you', 'iniSect': 'Suggest', 'iniKey': 'AutoCompleteNever', 'type': 'text', 'def': '', 'label': 'Never type these', 'help': 'Comma separated, the finished word: does, your, legs. userdata\\data\\ai\\autoword\\vocabulary.tsv lists your words, commonest first.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'awProcesses', 'sect': 'Autoword', 'grp': 'Where', 'iniSect': 'Scope', 'iniKey': 'Processes', 'type': 'text', 'def': 'infloww.exe', 'label': 'Only in', 'help': 'Programs it suggests in, comma separated. Empty = everywhere.', 'opts': None, 'warn': False, 'file': 'autoword', 'tool': 'autoword'},
    {'id': 'soVisible', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'Visible', 'type': 'bool', 'def': '1', 'label': 'Show the overlay', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'soPoll', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'PollMs', 'type': 'int', 'def': '10000', 'label': 'Read every (ms)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'soScale', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'OcrScale', 'type': 'int', 'def': '2', 'label': 'OCR scale', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'soRed', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'RedAt', 'type': 'text', 'def': '0.30', 'label': 'Ratio is red under', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'soYellow', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'YellowAt', 'type': 'text', 'def': '0.40', 'label': 'Yellow under', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'soGreen', 'sect': 'Tools', 'grp': 'Stats overlay', 'iniSect': 'StatsOverlay', 'iniKey': 'GreenAt', 'type': 'text', 'def': '0.50', 'label': 'Green from', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'statsOverlay'},
    {'id': 'tmMin', 'sect': 'Tools', 'grp': 'Timer', 'iniSect': 'Timer', 'iniKey': 'Minutes', 'type': 'int', 'def': '5', 'label': 'Minutes', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'timer'},
    {'id': 'tmSec', 'sect': 'Tools', 'grp': 'Timer', 'iniSect': 'Timer', 'iniKey': 'Seconds', 'type': 'int', 'def': '0', 'label': 'Seconds', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'timer'},
    {'id': 'tmRepeat', 'sect': 'Tools', 'grp': 'Timer', 'iniSect': 'Timer', 'iniKey': 'Repeat', 'type': 'bool', 'def': '0', 'label': 'Repeat', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'timer'},
    {'id': 'tmBeep', 'sect': 'Tools', 'grp': 'Timer', 'iniSect': 'Timer', 'iniKey': 'Beep', 'type': 'bool', 'def': '1', 'label': 'Beep when done', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'timer'},
    {'id': 'tmBeeps', 'sect': 'Tools', 'grp': 'Timer', 'iniSect': 'Timer', 'iniKey': 'Beeps', 'type': 'int', 'def': '3', 'label': 'Beeps', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'timer'},
    {'id': 'upAt', 'sect': 'Tools', 'grp': 'Unread ping', 'iniSect': 'UnreadPing', 'iniKey': 'At', 'type': 'int', 'def': '10', 'label': 'Ping at (unread chats)', 'help': "The number on Infloww's Unread pill. Read every 5s; applies live.", 'opts': None, 'warn': False, 'file': '', 'tool': 'unreadPing'},
    {'id': 'upEvery', 'sect': 'Tools', 'grp': 'Unread ping', 'iniSect': 'UnreadPing', 'iniKey': 'EveryMin', 'type': 'int', 'def': '3', 'label': 'Repeat every (minutes)', 'help': 'While it stays at or above that. 0 = once, until it drops back under.', 'opts': None, 'warn': False, 'file': '', 'tool': 'unreadPing'},
    {'id': 'stStop', 'sect': 'Tools', 'grp': 'Sales tally', 'iniSect': 'SalesTally', 'iniKey': 'StopAfter', 'type': 'int', 'def': '3', 'label': 'Stop after (in a row)', 'help': 'The shift ends when this many purchases in a row were answered by someone else.', 'opts': None, 'warn': False, 'file': '', 'tool': 'automation'},
    ("dyn", "mppv"),
    {'id': 'detWin', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'WinMatch', 'type': 'text', 'def': 'Infloww Messages', 'label': 'Window title has', 'help': 'Restart the detector after changing anything here.', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detPoll', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'PollMs', 'type': 'int', 'def': '500', 'label': 'Check every (ms)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detX', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'RegionX', 'type': 'int', 'def': '0', 'label': 'Tab strip left', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detY', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'RegionY', 'type': 'int', 'def': '0', 'label': 'Tab strip top', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detW', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'RegionW', 'type': 'int', 'def': '330', 'label': 'Tab strip width', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detH', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'RegionH', 'type': 'int', 'def': '50', 'label': 'Tab strip height', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detOrigin', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'TabOrigin', 'type': 'int', 'def': '30', 'label': 'First tab starts at', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detPitch', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'TabPitch', 'type': 'int', 'def': '150', 'label': 'Tab width', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detGrey', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'GreyColor', 'type': 'text', 'def': '0x2B2C30', 'label': 'Selected-tab colour', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detTol', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'GreyTol', 'type': 'int', 'def': '22', 'label': 'Colour tolerance', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'detScale', 'sect': 'Tools', 'grp': 'Model detector (Infloww)', 'iniSect': 'Detector', 'iniKey': 'OcrScale', 'type': 'int', 'def': '3', 'label': 'OCR scale', 'help': 'Only used when Models reads the model by name.', 'opts': None, 'warn': False, 'file': '', 'tool': 'modelDetector'},
    {'id': 'fanWin', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'WinMatch', 'type': 'text', 'def': 'Fansly', 'label': 'Window title has', 'help': 'Restart the detector after changing anything here.', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanPoll', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'PollMs', 'type': 'int', 'def': '500', 'label': 'Check every (ms)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanRows', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'Rows', 'type': 'int', 'def': '3', 'label': 'Cards on the rail', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanPitch', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'RowPitch', 'type': 'int', 'def': '116', 'label': 'Card spacing (px)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanRowH', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'RowHeight', 'type': 'int', 'def': '86', 'label': 'Card height (px)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanCard', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'CardColor', 'type': 'text', 'def': '0x2C2C2C', 'label': 'Selected-card colour', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanTol', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'CardTol', 'type': 'int', 'def': '6', 'label': 'Colour tolerance', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'fanScale', 'sect': 'Tools', 'grp': 'Model detector (Fansly)', 'iniSect': 'Fansly', 'iniKey': 'OcrScale', 'type': 'int', 'def': '4', 'label': 'OCR scale', 'help': 'Only used when Models reads the model by name.', 'opts': None, 'warn': False, 'file': '', 'tool': 'fanslyDetector'},
    {'id': 'actIdle', 'sect': 'Tools', 'grp': 'Activity tracker', 'iniSect': 'Activity', 'iniKey': 'IdleMs', 'type': 'int', 'def': '2000', 'label': 'Idle after (ms)', 'help': 'A pause longer than this stops the typing clock.', 'opts': None, 'warn': False, 'file': '', 'tool': 'activity'},
    {'id': 'actKeep', 'sect': 'Tools', 'grp': 'Activity tracker', 'iniSect': 'Activity', 'iniKey': 'KeepDays', 'type': 'int', 'def': '0', 'label': 'Keep logs (days)', 'help': '0 = keep everything.', 'opts': None, 'warn': False, 'file': '', 'tool': 'activity'},
    {'id': 'actRange', 'sect': 'Tools', 'grp': 'Activity tracker', 'iniSect': 'Activity', 'iniKey': 'Range', 'type': 'int', 'def': '30', 'label': 'Chart shows (days)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'activity'},
    {'id': 'mkVisible', 'sect': 'Tools', 'grp': 'Tab bars', 'iniSect': 'Marks', 'iniKey': 'Visible', 'type': 'bool', 'def': '1', 'label': 'Show the bars', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'tabMarks'},
    {'id': 'mkW', 'sect': 'Tools', 'grp': 'Tab bars', 'iniSect': 'Marks', 'iniKey': 'SepWidth', 'type': 'int', 'def': '5', 'label': 'Bar width (px)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'tabMarks'},
    {'id': 'mkH', 'sect': 'Tools', 'grp': 'Tab bars', 'iniSect': 'Marks', 'iniKey': 'SepHeight', 'type': 'int', 'def': '36', 'label': 'Bar height (px)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'tabMarks'},
    {'id': 'mkCol', 'sect': 'Tools', 'grp': 'Tab bars', 'iniSect': 'Marks', 'iniKey': 'SepColor', 'type': 'text', 'def': 'FF6B7A', 'label': 'Bar colour (hex)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'tabMarks'},
    {'id': 'cwHold', 'sect': 'Tools', 'grp': 'Click wall', 'iniSect': 'ClickWall', 'iniKey': 'HoldMaxMs', 'type': 'int', 'def': '6000', 'label': 'Hold a click at most (ms)', 'help': 'A click held longer than this is dropped, never replayed late.', 'opts': None, 'warn': False, 'file': '', 'tool': 'clickWall'},
    {'id': 'cwVerify', 'sect': 'Tools', 'grp': 'Click wall', 'iniSect': 'ClickWall', 'iniKey': 'Verify', 'type': 'bool', 'def': '1', 'label': 'Check the chat list first', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'clickWall'},
    {'id': 'cwWin', 'sect': 'Tools', 'grp': 'Click wall', 'iniSect': 'ClickWall', 'iniKey': 'WinMatch', 'type': 'text', 'def': 'Infloww Messages', 'label': 'Window title has', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'clickWall'},
    {'id': 'calcFees', 'sect': 'Tools', 'grp': 'Payout calculator', 'iniSect': 'Calculator', 'iniKey': 'Fees', 'type': 'text', 'def': '0.97, 0.97', 'label': 'Multiply by', 'help': 'Comma separated; each is applied in turn.', 'opts': None, 'warn': False, 'file': '', 'tool': 'calc'},
    {'id': 'calcSub', 'sect': 'Tools', 'grp': 'Payout calculator', 'iniSect': 'Calculator', 'iniKey': 'Subtract', 'type': 'text', 'def': '150', 'label': 'Then subtract (EUR)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'calc'},
    {'id': 'calcRate', 'sect': 'Tools', 'grp': 'Payout calculator', 'iniSect': 'Calculator', 'iniKey': 'UsdToEur', 'type': 'text', 'def': '0.91', 'label': 'USD→EUR rate', 'help': 'Updated from the live rate each time the calculator opens; used as is when it cannot fetch.', 'opts': None, 'warn': False, 'file': '', 'tool': 'calc'},
    {'id': 'recSleep', 'sect': 'Tools', 'grp': 'Coordinate recorder', 'iniSect': 'Recorder', 'iniKey': 'DefaultSleep', 'type': 'int', 'def': '500', 'label': 'Pause between steps (ms)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'recorder'},
    {'id': 'hsFont', 'sect': 'Tools', 'grp': 'Hotstrings manager', 'iniSect': 'Hotstrings', 'iniKey': 'FontSize', 'type': 'int', 'def': '11', 'label': 'Font size', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'hotstrings'},
    {'id': 'hsOverload', 'sect': 'Tools', 'grp': 'Hotstrings manager', 'iniSect': 'Hotstrings', 'iniKey': 'OverloadMode', 'type': 'choice', 'def': 'ask', 'label': 'A trigger with several texts', 'help': 'The default for triggers that do not set their own.', 'opts': [['ask', 'Ask which one'], ['random', 'Pick one at random']], 'warn': False, 'file': '', 'tool': 'hotstrings'},
    {'id': 'dcX', 'sect': 'Tools', 'grp': 'Discord import', 'iniSect': 'Discord', 'iniKey': 'HeaderX', 'type': 'int', 'def': '460', 'label': 'Channel name left', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'dcY', 'sect': 'Tools', 'grp': 'Discord import', 'iniSect': 'Discord', 'iniKey': 'HeaderY', 'type': 'int', 'def': '42', 'label': 'Channel name top', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'dcW', 'sect': 'Tools', 'grp': 'Discord import', 'iniSect': 'Discord', 'iniKey': 'HeaderW', 'type': 'int', 'def': '500', 'label': 'Channel name width', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'dcH', 'sect': 'Tools', 'grp': 'Discord import', 'iniSect': 'Discord', 'iniKey': 'HeaderH', 'type': 'int', 'def': '38', 'label': 'Channel name height', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgLeft', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherLeft', 'type': 'int', 'def': '460', 'label': 'Messages start at x', 'help': 'Right of the channel sidebar.', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgTop', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherTop', 'type': 'int', 'def': '80', 'label': 'Messages start at y', 'help': 'Below the channel header.', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgRight', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherRight', 'type': 'int', 'def': '260', 'label': 'Trim from the right', 'help': 'The member list. 0 if you hide it.', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgBottom', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherBottom', 'type': 'int', 'def': '90', 'label': 'Trim from the bottom', 'help': 'The message box.', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgWheel', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherWheel', 'type': 'int', 'def': '4', 'label': 'Scroll per step (notches)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgSettle', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherSettleMs', 'type': 'int', 'def': '450', 'label': 'Wait after a scroll (ms)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgChars', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherMinChars', 'type': 'int', 'def': '80', 'label': 'A mass is at least (chars)', 'help': '', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgParas', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherMinParas', 'type': 'int', 'def': '2', 'label': 'A mass has paragraphs', 'help': 'Or a ppv / !mm line.', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'mmgDebug', 'sect': 'Tools', 'grp': 'MM Gatherer', 'iniSect': 'Discord', 'iniKey': 'GatherDebug', 'type': 'bool', 'def': '1', 'label': 'Dump every screen read', 'help': 'To debuglogs\\mm_gatherer_frames.txt', 'opts': None, 'warn': False, 'file': '', 'tool': 'discord'},
    {'id': 'llmHost', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Ollama', 'iniKey': 'Host', 'type': 'text', 'def': 'http://127.0.0.1:11434', 'label': 'Ollama address', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmModel', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Ollama', 'iniKey': 'Model', 'type': 'text', 'def': 'mistral-nemo:12b', 'label': 'Model', 'help': "Must fit in the GPU's memory, or it is many times slower.", 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmKeep', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Ollama', 'iniKey': 'KeepAlive', 'type': 'text', 'def': '30m', 'label': 'Keep loaded for', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmTimeout', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Ollama', 'iniKey': 'TimeoutMs', 'type': 'int', 'def': '300000', 'label': 'Give up after (ms)', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmCount', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Draft', 'iniKey': 'Count', 'type': 'int', 'def': '3', 'label': 'Drafts per request', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmTemp', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Draft', 'iniKey': 'Temperature', 'type': 'text', 'def': '0.9', 'label': 'Draft temperature', 'help': 'Higher is more varied, lower is safer.', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmMax', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Draft', 'iniKey': 'MaxTokens', 'type': 'int', 'def': '80', 'label': 'Draft length (tokens)', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmPersona', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Draft', 'iniKey': 'Persona', 'type': 'text', 'def': 'a flirty, playful adult creator talking to a paying fan', 'label': 'Persona', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmGModel', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Grammar', 'iniKey': 'Model', 'type': 'text', 'def': 'mistral-nemo:12b', 'label': 'Grammar model', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
    {'id': 'llmGTemp', 'sect': 'Tools', 'grp': 'Local AI (Ollama)', 'iniSect': 'Grammar', 'iniKey': 'Temperature', 'type': 'text', 'def': '0.2', 'label': 'Grammar temperature', 'help': '', 'opts': None, 'warn': False, 'file': 'llm', 'tool': 'llm'},
]


def file_of(row: dict) -> _Path:
    """Which ini a row lives in."""
    return {"autoword": UD.AUTOWORD_INI, "llm": UD.LLM_INI}.get(row.get("file", ""), UD.SETTINGS)


def saved(row: dict) -> str:
    """The value on disk, or the row's default."""
    if not row["iniSect"]:
        return row["def"]
    return mmaini.read(file_of(row), row["iniSect"], row["iniKey"], row["def"]).strip()


def _int(v: str, fallback: int, lo: int = 0) -> int:
    v = str(v).strip()
    if not v.isdigit():
        return int(fallback)
    n = int(v)
    return int(fallback) if n < lo else n


def saved_model_count() -> int:
    """_MASS_SlotCount: the SAVED ModelCount, clamped 3..12 (what MMA is running with)."""
    return max(3, min(_int(mmaini.read(UD.SETTINGS, "Settings", "ModelCount", "3"), 3), MASS_MODELS_MAX))


def _row(id, sect, grp, iniSect, iniKey, type, def_, label, help="", opts=None, warn=False, file="", tool=""):
    return {"id": id, "sect": sect, "grp": grp, "iniSect": iniSect, "iniKey": iniKey, "type": type,
            "def": def_, "label": label, "help": help, "opts": opts, "warn": warn, "file": file, "tool": tool}


def build(cur: Callable[[str, str, str, str], str] | None = None) -> list[dict]:
    """Every row, as SETTINGS_Fields(cur) returns it. `cur` sees pending edits."""
    def c(id, sect, key, d):
        if cur is not None:
            return cur(id, sect, key, d)
        if not sect:
            return d
        return mmaini.read(UD.SETTINGS, sect, key, d).strip()

    n = max(1, min(_int(c("ModelCount", "Settings", "ModelCount", "3"), 3, 1), saved_model_count()))
    out: list[dict] = []
    for r in ROWS:
        if isinstance(r, tuple):
            out.extend(_DYN[r[1]](c, n))
            continue
        r = dict(r)
        r.pop("keep_current", None)
        if r["opts"] is not None:
            r["opts"] = [list(o) for o in r["opts"]]
        if ROWS_KEEP.get(r["id"]):
            have = mmaini.read(file_of(r), r["iniSect"], r["iniKey"], r["def"])
            if have != "" and not any(o[0] == have for o in r["opts"]):
                r["opts"].append([have, have])
        out.append(r)
    return out


ROWS_KEEP = {r["id"]: True for r in ROWS if isinstance(r, dict) and r.get("keep_current")}

_SITES = [["infloww", "Infloww (detect)"], ["fansly", "Fansly (detect)"]]


def _models(c, n):
    out = []
    for i in range(1, n + 1):
        out.append(_row(f"Model{i}", "Models", "", "Settings", f"Model{i}", "text", f"Model {i}", f"Model {i}"))
        out.append(_row(f"Platform{i}", "Models", "", "Settings", f"Platform{i}", "choice", "infloww",
                        f"Model {i} platform", "", [list(s) for s in _SITES]))
    return out


def _order(c, n):
    def on_site(want):
        return [i for i in range(1, n + 1) if c(f"Platform{i}", "Settings", f"Platform{i}", "infloww") == want]

    def slot_opts(slots):
        return [[str(s), c(f"Model{s}", "Settings", f"Model{s}", f"Model {s}").strip()] for s in slots]

    out = []
    for sect, prefix, label, site in (("Positional", "Positional", "Infloww tab", "infloww"),
                                      ("FanslyPos", "FanslyPos", "Fansly card", "fansly")):
        slots = on_site(site)
        opts = slot_opts(slots)
        for pos, sl in enumerate(slots, 1):
            out.append(_row(f"{prefix}.Pos{pos}", "Models", "", sect, f"Pos{pos}", "choice", str(sl),
                            f"{label} {pos}", "", [list(o) for o in opts]))
    return out


def _mppv(c, n):
    out = []
    for i in range(1, n + 1):
        name = c(f"Model{i}", "Settings", f"Model{i}", f"Model {i}")
        out.append(_row(f"stMppv{i}", "Tools", "Sales tally", "SalesTally", f"Mppv{i}", "text", "",
                        f"{name} MPPV prices",
                        "Mass PPV prices, comma separated (20, 25). Those sales are not the chatter's"
                        " and are listed apart." if i == 1 else "", tool="automation"))
    return out


def _credit(c, n):
    opts = [["", "Automatic — an anime_girl GIF in assets\\decoration\\, else the PNG"]]
    have = mmaini.read(UD.SETTINGS, "Settings", "CreditImage", "").strip()
    names = []
    for pat in ("*.gif", "*.png"):
        names += sorted((p.name for p in DECOR.glob(pat)), key=str.lower)
    for nm in names:
        opts.append([nm, nm])
    if have and have not in names:
        opts.append([have, have])
    return [_row("CreditImage", "Interface", "", "Settings", "CreditImage", "choice", "", "Which picture",
                 "Anything in assets\\decoration\\ shows up here. Pick a file from elsewhere in the"
                 " Classic Settings — this list is the folder.", opts)]


def _lmpath(c, n):
    have = mmaini.read(UD.AUTOWORD_INI, "Model", "LmPath", "")
    rel = str(UD.CORPUS.relative_to(UD.MMA_ROOT))
    opts, seen = [], False
    d = UD.CORPUS / "models"
    for p in sorted((d.iterdir() if d.is_dir() else []), key=lambda p: p.name.lower()):
        if p.is_dir() and (p / "config.json").exists():
            v = f"{rel}\\models\\{p.name}"
            opts.append([v, p.name])
            seen = seen or v == have
    if have and not seen:
        opts.append([have, have])
    return [_row("awLmPath", "Autoword", "Model", "Model", "LmPath", "choice", "", "Language model",
                 "Which fine-tuned model, from userdata\\data\\ai\\corpus\\models. Used by Language model and"
                 " Shadow; ignored by n-gram.", opts, file="autoword", tool="autoword")]


_DYN = {"models": _models, "order": _order, "mppv": _mppv, "credit": _credit, "lmpath": _lmpath}
