# userdata — what every file is

Everything MMA saves on this PC. Not in git, except this file, `hotstrings\` and `config\defaults\`.
Four folders, by who uses them (since 2026-11-29; MMA moved the old flat layout itself on start).
Since 2026-11-30: `live\` is called `internals\`, and everything AI is in `data\ai\`.

| Folder | What | You |
|---|---|---|
| `config\` | **Everything you set.** The only folder you ever need to open. | edit, back up |
| `data\` | What MMA records: masses, typed messages, shift recordings, training data. | **back up** |
| `hotstrings\` | Your message scripts. | edit, back up |
| `internals\` | MMA's programs talking to each other, rewritten every second. | never open; safe to delete while MMA is closed |
| `cache\` | Rebuilt when missing. | safe to delete any time |

**Back up:** `config\`, `data\`, `hotstrings\`. Fan files live outside, in `D:\FanData`.
**Something acting weird:** close MMA, delete `internals\` and `cache\`; MMA rebuilds both.
The Tools window (System ▸ Your files) has buttons that open `config\` and `data\`.

## `config\` — yours to edit
| | What | Written by |
|---|---|---|
| `settings.cfg` | Every setting: models, features on/off, detection, tuning (was `mass_gui.cfg`). | Settings window |
| `profiles\<name>\` | **One person's keys**: `hotkeys.ini`, `shortcuts.ini` (typed `__` commands), `hotstring_key_expiry.ini`, `hotstring_usage.ini` (pins + recents). Switch with `__profile`. | Hotkeys window, you |
| `profile.ini` | Which profile is active. | `__profile` |
| `hotstring_overloads.ini` | Hotstrings with several wordings (shared by all profiles). | Hotstrings manager |
| `llm.ini` | The local AI: model, CPU threads, timeouts. | you, Settings |
| `autoword.ini` | Next-word suggestion settings. | you, Settings |
| `personas\` | Persona prompts for the AI. | you |
| `sounds\` | Your purchase sound. | Tools window |
| `defaults\` | `hotkeys.default.ini`, `shortcuts.default.ini`: what a new profile starts with. | MMA updates (in git) |

## `hotstrings\` — your messages
| | What |
|---|---|
| `general.ahk` | Your shared message hotstrings, always running. |
| `accounts\` | One message script per account; `TEMP.ahk` is the scratch file. |

## `data\` — recordings and training data (back up)
| | What |
|---|---|
| `masses.json` | The masses in the main window's tabs. |
| `mass_archive.txt` | Every mass you archived. |
| `typelog\` | Every message you SENT, per day (the AI's best training data). |
| `shiftlog\` | Every chat the chat reader saw, per shift, plus PPV/media pictures. |
| `ocr\` | OCR reader test material and benchmark results. `lore_keep_pages.flag` makes `__lore` keep every page picture: delete it to stop. |
| `ppvlib.json` | PPV captions ranked by how well they sold (rebuilt from shiftlog). |
| `usage\` | What you actually use, per month (`python src\core\system\usage_report.py`). |
| `activity\` | Keystroke counts for the activity chart. |
| `clipboard_history.txt` | Clipboard history (Ctrl+Win+V), last 25 copies. |
| `ideas.txt` | Ideas typed with `__idea`, until they move onto the todo board. |
| `chat_sim.json`, `gathered\`, `ppv_picks.jsonl` | Chat simulator, MM Gatherer, PPV picker. |
| `ai\` | Everything AI, below. |

### `data\ai\` — everything AI
| | What |
|---|---|
| `corpus\` | Cleaned and analysed typelog data, fine-tuning sets, and `models\` (autoword's two fine-tuned models, 2 GB). |
| `autoword\` | Autoword's word model and dictionary, built from typelog. |
| `testflow\`, `livetrainer\` | Your ratings and rewrites from TestFlow (and Arena) / Live Trainer. |
| `suggest_ratings.jsonl` | Your grades of AI suggestions. |

## `internals\` — MMA's programs talking (never open)
| | What |
|---|---|
| `detector_status.ini`, `fansly_status.ini` | The active model, written by Screen Map / the Fansly detector, read by the sending keys. |
| `active_now.ini` | Which account the engine resolved (for Python). |
| `layout\infloww.json` | Screen Map: every Infloww window and its layout. |
| `chat_now.json`, `chat_now.txt` | Last chat read (chat reader) / Screen Map's "read the chat now" answer. |
| `lore_last.json`, `suggest_last.json` | Last `__lore` / last suggestion. |

## `cache\` — rebuilt on demand
| | What |
|---|---|
| `ocr_synth\` | OCR practice pictures, made again by `src/core/screen_reading/infloww_ocr_model/synth.py` when retraining (deleted 2026-11-30). |
| `webview\`, `hub\`, `debugsuite\` | Browser storage of MMA's web windows (TestFlow and Live Trainer's moved here from data\ on 2026-11-30). |

For code: every path is named once, in `src/core/hotkeys_and_sending/shared/paths.ahk` (AHK) and `src/core/system/mmapaths.py` (Python).
See also: [../docs/README.md](../docs/README.md).
