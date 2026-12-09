# The folder move (2026-12-05)

**2026-12-09: second step.** Silly's note: "move ai, core, data_harv, tools to /src". The four code
folders now sit inside `src/`; everything below names them from there (`core/x` = `src/core/x`).
`tests/`, `installer/`, `packaging/`, `docs/`, `assets/`, `userdata/` and `debuglogs/` stay at the top.
Checked the same way: 513 paths the Python files build from their own place resolve exactly as
before; 92 AHK scripts parse (91 before, plus `accounts/HAIL.ahk`, whose include was still pre-move);
70 imports and every test give the same result. The new-account and wipe-TEMP templates in
`main_core.ahk` still wrote the pre-move include; fixed.

The approved tree from the Engineering Plan, page 4 (https://claude.ai/artifact/XVQcFeGRdGcmy2zp626N9r#folders),
built on branch `folder-move` in `D:\Software\Dev\Chatting\MMA3`. It was branched from `mockfloww`, so it holds
everything, including python-port and python-port-work. Local only; nothing is pushed or merged, and the live MMA is untouched.

```
MMA.ahk  install.bat
src/   (since 2026-12-09: core, data_harvesting, ai and tools live in here)
core/
  hotkeys_and_sending/  follow_ups/  hotstrings/  nav_hotkeys/  hotkey_registry/  shared/ (+ vendor/)
  mass_library/  text_capture/  ppv_picker/  ui/  system/
  screen_reading/  screen_map/  infloww_ocr_model/  model_detection/  window_capture/
data_harvesting/  chat_reader/  typed_messages/  fan_records/  video_to_chats/  database/
ai/  engine/  shift_helpers/ (+ autoword/)  chat_lab/ (mockfloww, inflowwclone)  training/ (corpus, finetune)
tools/  timer/ tab_marks/ stats_overlay/ reply_box/ idea_catcher/ sequence_recorder/ automation/
        activity_analytics/ payout_calculator/ shift_alerts/
tests/  (every self-test) debug_suite/ probes/ mockfloww/
installer/  (install scripts) packaging/
docs/ assets/ userdata/ debuglogs/
```

## How it was checked

The checks ran on the old tree first and again on the new one:

- **AHK:** 311 `#Include`s resolve. The same 91 scripts pass `/validate` as before; the only change is
  a warning one line earlier, because `paths.ahk` lost the `MMA_SRC` line.
- **Python:** 15/16 self-tests pass, as before. `mmamsg_test` failed before the move too.
  79 modules import with the same result in both trees.
- **Paths in code:** every path string that names a code folder points at something that exists. The
  exceptions are three local-only folders (see Bring-over).

How Python finds its modules: each file that imports from another MMA folder starts with a short
block, `MMA folders this file imports from`, that lists those folders. It is worked out from the
file's own imports. The old `sys.path` lines that pointed at the old `src/services` folder now
point at that folder's main heir (`core/system`, `ai/engine`, or the OCR folder).

## Choices I made (check these)

1. **`data_harvesting/database/`** holds mma.db's code (`mmadb.py`, `mmadb_build.py`). It is a new
   folder: the plan was drawn before mma.db existed.
2. **The five "check" rows from the plan are applied as drawn.** Discord import, MM Gatherer and `__dig`
   go in core/text_capture. The PPV picker is core/ppv_picker. The chat simulator notes and the actions menu
   are in core/ui. The recorder, composer and `__scriptrec` are in tools/sequence_recorder.
3. **data_harvesting stays at the top**, as drawn, not inside core.
4. **Tests that sit beside their code stay there** (autoword, typelog, screenmap, test_grammar,
   test_merge_raw). Moving them would break their same-folder imports. Every other test is in `tests/`.
5. **Small files placed by job:**

   | Files | Folder |
   |---|---|
   | `active_model` and `active_publish` (which model the keys hit) | `follow_ups/` |
   | `fansly_model` and `fansly_badge` | `model_detection/` |
   | `reply_scan` and `reply_tiers` | `tools/reply_box/` |
   | `capitalizer` | `hotstrings/` |
   | `messages.ahk` (the message IDs scripts use to talk to each other) and `coords.ahk` | `shared/` |
   | `theme.ahk` and the revolver | `core/ui/` |
   | `ai_suite.ahk` (opens Mockfloww) | `ai/chat_lab/` |
   | `purchase_alert` and `unread_ping` | `tools/shift_alerts/` |
   | `usage_report.py` | `core/system/` |
   | `bakeoff.py` | `ai/training/` |

6. **`install.bat` stays in the root** beside MMA.ahk, as a front door. Its script moved to `installer/`.

## Bring-over: things that live only in the live MMA folder

These are ignored by git, so the branch cannot move them. Move them by hand when this goes live:

| From (live MMA) | To |
|---|---|
| `src\services\ocr\model\` and `model_*\` (the trained OCR) | `src\core\screen_reading\infloww_ocr_model\` |
| `src\services\autoword\.venv\` | `src\ai\shift_helpers\autoword\.venv\` |
| `src\services\automation\testdata\` and `debug\` | `src\tools\automation\` |
| `src\services\llm\testdata\` | `src\tools\shift_alerts\testdata\` |
| `src\services\error_log.txt` | `src\core\system\error_log.txt` |

- **Hotstring files:** `userdata\hotstrings\general.ahk` and `accounts\*.ahk` include the utils
  file; their `#Include` line was updated here. Your live copies need the same one-line change, or git
  will carry it if you bring this branch over with git.
- **Saved settings:** StartupScripts holds names only, not paths, and names are still found. Nothing to do.

## The exact map (old → new)

A path ending in `/` is a whole folder. The first matching line wins.

| Old | New |
|---|---|
| `src/core/paths.ahk` | `core/hotkeys_and_sending/shared/paths.ahk` |
| `src/core/log.ahk` | `core/hotkeys_and_sending/shared/log.ahk` |
| `src/core/crashlog.ahk` | `core/hotkeys_and_sending/shared/crashlog.ahk` |
| `src/core/ini_utf8.ahk` | `core/hotkeys_and_sending/shared/ini_utf8.ahk` |
| `src/core/utils.ahk` | `core/hotkeys_and_sending/shared/utils.ahk` |
| `src/core/dpi.ahk` | `core/hotkeys_and_sending/shared/dpi.ahk` |
| `src/core/coords.ahk` | `core/hotkeys_and_sending/shared/coords.ahk` |
| `src/core/messages.ahk` | `core/hotkeys_and_sending/shared/messages.ahk` |
| `src/vendor/` | `core/hotkeys_and_sending/shared/vendor/` |
| `src/core/hotkeys.ahk` | `core/hotkeys_and_sending/hotkey_registry/hotkeys.ahk` |
| `src/core/modes.ahk` | `core/hotkeys_and_sending/hotkey_registry/modes.ahk` |
| `src/mass/engine.ahk` | `core/hotkeys_and_sending/follow_ups/engine.ahk` |
| `src/mass/runtime.ahk` | `core/hotkeys_and_sending/follow_ups/runtime.ahk` |
| `src/mass/next_fu.ahk` | `core/hotkeys_and_sending/follow_ups/next_fu.ahk` |
| `src/screen/click_wall.ahk` | `core/hotkeys_and_sending/follow_ups/click_wall.ahk` |
| `src/core/active_model.ahk` | `core/hotkeys_and_sending/follow_ups/active_model.ahk` |
| `src/core/active_publish.ahk` | `core/hotkeys_and_sending/follow_ups/active_publish.ahk` |
| `src/hotstrings/ideas.ahk` | `tools/idea_catcher/ideas.ahk` |
| `src/hotstrings/clip_history.ahk` | `core/text_capture/clip_history.ahk` |
| `src/hotstrings/` | `core/hotkeys_and_sending/hotstrings/` |
| `src/capitalizer.ahk` | `core/hotkeys_and_sending/hotstrings/capitalizer.ahk` |
| `src/services/hsindex.py` | `core/hotkeys_and_sending/hotstrings/hsindex.py` |
| `src/services/hsdata.py` | `core/hotkeys_and_sending/hotstrings/hsdata.py` |
| `src/chat/nav.ahk` | `core/hotkeys_and_sending/nav_hotkeys/nav.ahk` |
| `src/mass/store.ahk` | `core/mass_library/store.ahk` |
| `src/mass/parser.ahk` | `core/mass_library/parser.ahk` |
| `src/mass/parse_py.ahk` | `core/mass_library/parse_py.ahk` |
| `src/mass/shape.ahk` | `core/mass_library/shape.ahk` |
| `src/mass/archive.ahk` | `core/mass_library/archive.ahk` |
| `src/services/masslib.py` | `core/mass_library/masslib.py` |
| `src/services/massparse.py` | `core/mass_library/massparse.py` |
| `src/services/massarchive.py` | `core/mass_library/massarchive.py` |
| `src/services/mmamsg.py` | `core/mass_library/mmamsg.py` |
| `src/screen/ocr_grab.ahk` | `core/text_capture/ocr_grab.ahk` |
| `src/services/ocr/ocrclip.pyw` | `core/text_capture/ocrclip.pyw` |
| `src/sequences/mm_gatherer.ahk` | `core/text_capture/mm_gatherer.ahk` |
| `src/sequences/sequences.ahk` | `core/text_capture/sequences.ahk` |
| `src/services/archeologist/` | `core/text_capture/archeologist/` |
| `src/services/screenmap/` | `core/screen_reading/screen_map/` |
| `src/core/screenmap.ahk` | `core/screen_reading/screen_map/screenmap.ahk` |
| `src/services/ocr/` | `core/screen_reading/infloww_ocr_model/` |
| `src/screen/model_detector.ahk` | `core/screen_reading/model_detection/model_detector.ahk` |
| `src/screen/fansly_detector.ahk` | `core/screen_reading/model_detection/fansly_detector.ahk` |
| `src/screen/fansly_scan.ahk` | `core/screen_reading/model_detection/fansly_scan.ahk` |
| `src/screen/pill_scan.ahk` | `core/screen_reading/model_detection/pill_scan.ahk` |
| `src/screen/rail_scan.ahk` | `core/screen_reading/model_detection/rail_scan.ahk` |
| `src/core/fansly_model.ahk` | `core/screen_reading/model_detection/fansly_model.ahk` |
| `src/ui/fansly_badge.ahk` | `core/screen_reading/model_detection/fansly_badge.ahk` |
| `src/services/capture/` | `core/screen_reading/window_capture/` |
| `src/chat/ppvpick.ahk` | `core/ppv_picker/ppvpick.ahk` |
| `src/services/llm/ppvlib.py` | `core/ppv_picker/ppvlib.py` |
| `src/ui/payout_calc.ahk` | `tools/payout_calculator/payout_calc.ahk` |
| `src/ui/` | `core/ui/` |
| `src/mass/model_picker.ahk` | `core/ui/model_picker.ahk` |
| `src/mass/sim_notes.ahk` | `core/ui/sim_notes.ahk` |
| `src/core/theme.ahk` | `core/ui/theme.ahk` |
| `src/services/revolver/` | `core/ui/revolver/` |
| `src/core/processes.ahk` | `core/system/processes.ahk` |
| `src/core/profiles.ahk` | `core/system/profiles.ahk` |
| `src/core/usage.ahk` | `core/system/usage.ahk` |
| `src/core/layout_migrate.ahk` | `core/system/layout_migrate.ahk` |
| `src/core/runner.ahk` | `core/system/runner.ahk` |
| `src/updater.ahk` | `core/system/updater.ahk` |
| `src/services/runner/` | `core/system/runner/` |
| `src/services/mmapaths.py` | `core/system/mmapaths.py` |
| `src/services/mmalog.py` | `core/system/mmalog.py` |
| `src/services/mmaini.py` | `core/system/mmaini.py` |
| `src/services/mmaprofile.py` | `core/system/mmaprofile.py` |
| `src/services/error_log.txt` | `core/system/error_log.txt` |
| `tools/usage_report.py` | `core/system/usage_report.py` |
| `src/services/llm/chatreader.pyw` | `data_harvesting/chat_reader/chatreader.pyw` |
| `src/services/llm/chatview.pyw` | `data_harvesting/chat_reader/chatview.pyw` |
| `src/services/llm/scrollcap.py` | `data_harvesting/chat_reader/scrollcap.py` |
| `src/services/llm/stitch.py` | `data_harvesting/chat_reader/stitch.py` |
| `src/services/llm/transcript.py` | `data_harvesting/chat_reader/transcript.py` |
| `src/services/llm/fanid.py` | `data_harvesting/chat_reader/fanid.py` |
| `src/services/typelog/` | `data_harvesting/typed_messages/` |
| `src/services/llm/shiftlog.py` | `data_harvesting/fan_records/shiftlog.py` |
| `src/services/llm/fanrec.py` | `data_harvesting/fan_records/fanrec.py` |
| `src/services/llm/fanstore.py` | `data_harvesting/fan_records/fanstore.py` |
| `src/services/fandb.py` | `data_harvesting/fan_records/fandb.py` |
| `src/services/convo.py` | `data_harvesting/fan_records/convo.py` |
| `src/services/mmadb.py` | `data_harvesting/database/mmadb.py` |
| `src/services/mmadb_build.py` | `data_harvesting/database/mmadb_build.py` |
| `src/services/llm/video2chat.py` | `data_harvesting/video_to_chats/video2chat.py` |
| `tools/videoimport/` | `data_harvesting/video_to_chats/` |
| `src/services/llm/client.py` | `ai/engine/client.py` |
| `src/services/llm/mmacfg.py` | `ai/engine/mmacfg.py` |
| `src/services/llm/prompts/` | `ai/engine/prompts/` |
| `src/services/llm/testdata/` | `tools/shift_alerts/testdata/` |
| `src/services/llm/purchase_alert.py` | `tools/shift_alerts/purchase_alert.py` |
| `src/services/llm/unread_ping.py` | `tools/shift_alerts/unread_ping.py` |
| `src/services/llm/bakeoff.py` | `ai/training/bakeoff.py` |
| `src/services/llm/` | `ai/shift_helpers/` |
| `src/services/autoword/` | `ai/shift_helpers/autoword/` |
| `src/autoword/clean.py` | `ai/shift_helpers/autoword/clean.py` |
| `src/chat/grammar.ahk` | `ai/shift_helpers/grammar.ahk` |
| `src/chat/reword.ahk` | `ai/shift_helpers/reword.ahk` |
| `src/chat/suggest.ahk` | `ai/shift_helpers/suggest.ahk` |
| `src/core/ai_suite.ahk` | `ai/chat_lab/ai_suite.ahk` |
| `tools/mockfloww/` | `ai/chat_lab/mockfloww/` |
| `tools/inflowwclone/` | `ai/chat_lab/inflowwclone/` |
| `tests/mockfloww/` | `tests/mockfloww/` |
| `tools/corpus/` | `ai/training/corpus/` |
| `tools/finetune/` | `ai/training/finetune/` |
| `tools/livetrainer/` | `ai/chat_lab/livetrainer_leftover/` |
| `src/timer/` | `tools/timer/` |
| `src/screen/tab_marks.ahk` | `tools/tab_marks/tab_marks.ahk` |
| `src/screen/stats_overlay.ahk` | `tools/stats_overlay/stats_overlay.ahk` |
| `src/screen/reply_box.ahk` | `tools/reply_box/reply_box.ahk` |
| `src/screen/reply_scan.ahk` | `tools/reply_box/reply_scan.ahk` |
| `src/core/reply_tiers.ahk` | `tools/reply_box/reply_tiers.ahk` |
| `src/sequences/recorder.ahk` | `tools/sequence_recorder/recorder.ahk` |
| `src/sequences/composer.ahk` | `tools/sequence_recorder/composer.ahk` |
| `src/sequences/scripts.ahk` | `tools/sequence_recorder/scripts.ahk` |
| `src/services/automation/` | `tools/automation/` |
| `src/chat/sales.ahk` | `tools/automation/sales.ahk` |
| `src/services/sales.py` | `tools/automation/sales.py` |
| `src/activity/` | `tools/activity_analytics/` |
| `tools/test/` | `tests/` |
| `tools/debugsuite/` | `tests/debug_suite/` |
| `tools/detection_overlay_debug.ahk` | `tests/probes/detection_overlay_debug.ahk` |
| `tools/detector_probe.ahk` | `tests/probes/detector_probe.ahk` |
| `tools/fansly_probe.ahk` | `tests/probes/fansly_probe.ahk` |
| `tools/nextfu_probe.ahk` | `tests/probes/nextfu_probe.ahk` |
| `tools/discord_header_test.ahk` | `tests/probes/discord_header_test.ahk` |
| `tools/model_detect_test.ahk` | `tests/probes/model_detect_test.ahk` |
| `tools/screenmap_test.ahk` | `tests/probes/screenmap_test.ahk` |
| `tools/install/` | `installer/` |
| `tools/packaging/` | `installer/packaging/` |
