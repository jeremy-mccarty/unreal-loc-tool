# GUI functionality

Variant-independent. Stock PySide6 widgets plus QSS. Every action calls a registry command; the GUI holds no conversion logic. Command ids are the draft set from the modernization spec; the engineer owns exact schemas.

## Window layout (regions)
1. **Source**: path field, `Folder…`, `File…`, drop target (whole window accepts drops).
2. **File list**: `QTreeWidget`, folder groups, checkable rows. Columns: checkbox, status icon, File, Direction, Language, Rows, Status text.
3. **Filters/selection**: `All`, `None`, `Ready only`; show-toggles for CSV → PO, PO → CSV, Warnings, Errors.
4. **Details** (for the focused row): Issues list and Changes (diff) side by side.
5. **Output**: `Next to source` / `One folder` + path + `Choose…`; `Skip errors`; `Overwrite existing`.
6. **Action**: summary line, `Convert N files`.
7. **Command bar**: read-only command text + `Copy`.
8. **Status bar**: last run, `Open output folder`.

Layout per variant: A stacks 1-3, 4+5 side by side, 7, 6. B puts 1, 3, 5, 6 in a left rail, 2 center, 4 drawer, 7 bottom bar. C puts 1-2 left, summary card (5, 6, 7) right, details inline.

## States
| State | What the user sees | Enabled | Notes |
|---|---|---|---|
| **Empty** | List area shows the drop prompt: "Drop a folder or a .csv / .po file here" and `Folder…` `File…` buttons. If a last folder exists: "Reopen `<path>`" link. | Folder, File | Convert disabled. Command bar hidden. |
| **Scanning** | Rows stream in; status bar "Scanning… 37 files". | Cancel (Esc) | `scan.folder`. Cap UI updates to ~10/s. |
| **Loaded** | Files listed, all Ready/Warning rows checked, error rows unchecked and dimmed. Counters set. First row focused, details shown. | All | Validation runs per file in a worker thread; rows show "Checking…" until done. |
| **Validating** | Per-row status "Checking…", progress in status bar "Checking 12 of 38". | All except Convert (until checks done) | `validate.file` per file. Convert may stay enabled if user wants to skip checks: see `Skip checks` note below. |
| **Ready** | Same as loaded, summary reads "12 files ready to convert. 2 skipped: 1 error, 1 unchecked." | Convert | |
| **Converting** | Convert becomes `Stop`. Progress bar in status bar "Converting 5 of 12". Rows update live: `Done`, `Failed`. List is read-only. | Stop | `convert.batch`; stop is checked between files, never mid-file (no half-written output). |
| **Done** | Summary: "Converted 11 of 12 files. 1 failed." Per-row status Done/Failed with output path as tooltip; failed rows selected first. `Open output folder` highlighted. | All; Convert reads `Convert again` | Run is added to last-run. |
| **Error (file)** | Row: red `Missing column: Key`; details show fix hint. | | File skipped, rest unaffected. |
| **Error (run)** | Modal-free banner above list: "Could not write to `<folder>`: permission denied." with `Choose another folder…`. | | |

`Skip checks`: not exposed. Validation is fast; if a run starts before it finishes, unchecked files are validated inside `convert.*` anyway (engine always validates).

## Controls and exact copy
| Control | Label | Tooltip / help |
|---|---|---|
| Path field | placeholder: `Folder or file to convert` | Accepts typed or pasted path; Enter loads it. |
| Button | `Folder…` | Choose a folder. Subfolders are included. |
| Button | `File…` | Choose a .csv or .po file. |
| Link | `Select all` / `Select none` / `Only ready` | Only ready = no warnings or errors. |
| Toggle | `CSV → PO (9)`, `PO → CSV (5)`, `Warnings`, `Errors` | Hide or show rows. Hidden rows keep their checkbox state. |
| Radio | `Next to each source file` | Writes `Game_de.po` beside `Game_de.csv`. |
| Radio | `In one folder` + path + `Choose…` | Keeps subfolder structure inside it. |
| Checkbox | `Skip files with errors` (on by default) | |
| Checkbox | `Overwrite existing files` (off by default) | Off: existing outputs are skipped and listed as "Output exists". |
| Primary | `Convert 12 files` / `Convert 1 file` | Count = checked rows without errors. |
| While running | `Stop` | Finishes the current file, then stops. |
| Command bar | label `Same as`, text, `Copy command` | Reflects the current selection and options live. Copies to clipboard; toast "Copied". |
| Link | `Open output folder` | Opens in the OS file manager. |
| Row context menu | `Open file`, `Show in folder`, `Copy path`, `Copy as command`, `Re-check` | |
| Details | headings `Issues`, `Changes` | |

Direction label: `CSV → PO` / `PO → CSV`, detected from extension; never a user choice. A file with another extension is not listed. Language comes from the filename suffix (`Game_de.csv` → `de`, `Game_es-419.csv` → `es-419`, `Game_pt-BR.csv` → `pt-BR`); if none, show `-` and use the PO header `Language` on read.

Status texts (row): `Ready`, `Checking…`, `N duplicate keys`, `N bad escapes`, `Missing column: <name>`, `Not a PO file`, `Output exists`, `Done`, `Failed: <reason>`, `Skipped`.

Settings remembered (QSettings): last source folder, output mode and folder, both checkboxes, window geometry and splitter sizes, filter toggles. Not remembered: per-file checkbox state.

## Details pane
- **Issues:** one line per issue, plain words: "Duplicate key `Menu,start_button` at rows 14 and 212. The last one is used." / "Bad escape `\q` in row 88. Kept as written." / "Missing column: Key. This file will be skipped." Click an issue to copy `file:row`.
- **Changes:** summary line "4 new · 7 changed · 0 removed · 1,185 unchanged" vs the existing output file (or "No existing file: all 1,198 rows are new"). Below it up to 200 changed entries: `+` new, `~` changed (old struck through, then new), `-` removed. Monospaced. Colors never the only cue (the sign character is).
- Fetched lazily when a row gains focus (`diff.preview`), cached until the file or options change.

## Messages
| Where | Text |
|---|---|
| Empty list after load | "No .csv or .po files found in `<folder>`." + `Choose another folder…` |
| Drop of unsupported file | "Only .csv and .po files can be converted." |
| Nothing checked | Convert disabled; summary "Nothing selected." |
| Folder missing at startup | "The last folder is gone: `<path>`." (link not shown) |
| Run finished clean | "Converted 12 files. 0 problems." |
| Run with failures | "Converted 11 of 12 files. 1 failed. See the list." |
| Unexpected exception | Banner "Something went wrong: `<message>`" + `Copy details`. Never a raw traceback in a dialog. |
| Confirm | Only one: `Overwrite existing files` turned on and Convert pressed: "This will replace 5 existing files. Continue?" `Replace` / `Cancel`. |

## Keyboard shortcuts
| Keys | Action |
|---|---|
| `Ctrl+O` | Choose folder |
| `Ctrl+Shift+O` | Choose file |
| `Ctrl+L` | Focus path field |
| `Ctrl+Enter` | Convert (or Stop while running) |
| `Ctrl+A` / `Ctrl+Shift+A` | Select all / none (list focused) |
| `Space` | Toggle focused row; on a folder row toggles its children |
| `Up/Down`, `Home/End` | Move in list |
| `Ctrl+Shift+C` | Copy command |
| `Ctrl+Shift+E` | Open output folder |
| `F5` | Re-scan and re-check |
| `Esc` | Cancel scan / clear filter focus |
| `F1` | Shortcuts list |

## Accessibility
- **Focus order:** path field → `Folder…` → `File…` → filter toggles → selection links → list → details → output radios → path → `Choose…` → checkboxes → command `Copy` → Convert. Set with `setTabOrder` explicitly; no custom focus traps.
- Every control has `setAccessibleName`; list rows expose "Game_de.csv, CSV to PO, de, 1198 rows, warning: 2 duplicate keys, checked". Status changes during a run update a hidden `QLabel` with `QAccessible` alert so screen readers announce "Converting 5 of 12".
- Visible focus ring on every control (2px, accent or black); do not remove with QSS.
- Contrast: all text/background pairs in the chosen variant ≥4.5:1 (checked values are in README.md). Status uses shape and text, never color alone.
- Keyboard only: everything reachable; drag-and-drop always has `Folder…`/`File…`/`Ctrl+O` equivalents.
- Respect OS font size and scaling: sizes in pt, rows from `fontMetrics().height() + padding`, not fixed px; text elides in the middle for paths with the full path in a tooltip.
- Motion: none beyond progress bar updates.

## GUI action → registry command
| GUI action | Command id | Notes |
|---|---|---|
| Choose folder / drop folder / `F5` | `scan.folder` | Returns files, direction, language. |
| Choose file / drop file | `scan.folder` | Called with a single file path; the same shape returns one row. If the engineer prefers, `validate.file` alone. |
| Row gains focus, `Re-check`, load | `validate.file` | Issues and row counts. |
| Row focus (Changes section) | `diff.preview` | Against existing output at the chosen location. |
| `Convert N files` (N ≥ 2) | `convert.batch` | Args: files, output mode/dir, skip_errors, overwrite. |
| `Convert 1 file` | `convert.file` | Same options. Also what the row context menu "Convert this file" uses. |
| `Stop` | (control signal, not a command) | Cooperative cancel flag checked by `convert.batch`. |
| `Copy command` / `Copy as command` | none | Renders the current args as the CLI string via the same registry schema; test that running the copied text gives the same result as the GUI. |
| `Open output folder`, `Open file`, `Show in folder`, `Copy path` | none | OS only. |
| Filters, selection, window state | `ui.*` (control mode only) | e.g. `ui.select`, `ui.set_output`, `ui.state` for the e2e plans; not exposed to the normal CLI. |

Parity rule: any action in the first six rows must be callable with the same arguments from CLI/MCP. The command bar is generated from the same argument dict the GUI sends to the registry, so the two cannot drift.
