# userdata — what every file is

Everything MMA saves on this PC. Not in git (except this file and the two `*.default.ini`).
**Back up:** `profiles/`, `masses.json`, `mass_archive.txt`, `mass_gui.cfg`, `llm.ini`,
`typelog/`, `shiftlog/`, `corpus/`, `testflow/`, `personas/`. Fan files live outside, in `D:\FanData`.

## Yours: settings and content
| | What | Written by |
|---|---|---|
| `profiles/<name>/` | **One person's keys**: `hotkeys.ini`, `shortcuts.ini` (typed `__` commands), `hotstring_key_expiry.ini`, `hotstring_usage.ini` (pins + recents). Switch with `__profile`. | Hotkeys window, you |
| `profile.ini` | Which profile is active. | `__profile` |
| `hotstrings/general.ahk` | **Your shared message hotstrings**, always running (was `content/general.ahk`). | you, Hotstrings manager |
| `hotstrings/accounts/` | **One message script per account**; `TEMP.ahk` is the scratch file (was `content/accounts/`). | you, New Script |
| `hotkeys.default.ini`, `shortcuts.default.ini` | What a new profile starts with (shipped). | MMA updates |
| `mass_gui.cfg` | Every setting: models, features on/off, detection, tuning. | Settings window |
| `masses.json` | The masses in the main window's tabs. | Save |
| `mass_archive.txt` | Every mass you archived. | Archive |
| `hotstring_overloads.ini` | Hotstrings with several wordings (shared by all profiles). | Hotstrings manager |
| `llm.ini` | The local AI: model, CPU threads, timeouts. | you |
| `autoword.ini` | Next-word suggestion settings. | you |
| `personas/` | Persona prompts for the AI. | you |
| `sounds/` | Your purchase sound. | Settings |
| `clipboard_history.txt` | Clipboard history (Ctrl+Win+V), last 25 copies. | MMA |
| `ideas.txt` | Ideas typed with `__idea`, one per line, until they move onto the todo board. | `__idea` |

## Recordings and training data (keep)
| | What |
|---|---|
| `typelog/` | Every message you SENT, per day (the AI's best training data). |
| `shiftlog/` | Every chat the chat reader saw, per shift, plus PPV/media pictures. |
| `corpus/` | Cleaned and analysed typelog data; fine-tuning sets. |
| `testflow/`, `livetrainer/` | Your ratings and rewrites from TestFlow / Live Trainer. |
| `autoword/` | Autoword's word model and dictionary, built from typelog (Aug 2026). |
| `ppvlib.json` | PPV captions ranked by how well they sold (rebuilt from shiftlog). |
| `usage/` | What you actually use, per month (`python tools\usage_report.py`). |
| `activity/` | Keystroke counts for the activity chart. |
| `ocr/` | OCR reader test material. `ocr/synth/` = ~250,000 generated practice images: **can be regenerated** (`src/services/ocr/synth.py`), the biggest thing here. `lore_keep_pages.flag` makes `__lore` keep every page picture: delete it to stop. |

## Live state (rewritten all the time; safe to delete while MMA is closed)
| | What |
|---|---|
| `detector_status.ini` | The active model, written by Screen Map, read by the sending keys. |
| `fansly_status.ini` | The same for Fansly. |
| `layout/infloww.json` | Screen Map: every Infloww window and its layout. |
| `active_now.ini` | Which account the engine resolved (for Python). |
| `chat_now.json`, `lore_last.json`, `chat_sim.json` | Last chat read / last `__lore` / chat simulator state. |
| `cache/` | Browser caches of MMA's web windows. Safe to delete any time. |

## `_retired/`
Things moved aside instead of deleted, with a `WHY.txt` in each dated folder. Safe to delete
once MMA has run fine for a while.

See also: [../docs/README.md](../docs/README.md).
