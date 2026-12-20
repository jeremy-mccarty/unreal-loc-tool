# GUI functionality

Chosen direction "B revised" (see README.md). PySide6 stock widgets plus QSS. Every action that does work calls a registry command; the GUI holds no conversion logic. Command ids are the draft set from the modernization spec (`convert.file`, `convert.batch`, `scan.folder`, `validate.file`, `diff.preview`); the engineer owns exact schemas. In tables below, **R** = registry command, **Q** = plain Qt action (dialog, view, clipboard, OS).

## Window regions
Menu bar · flat toolbar (text actions `Open Folder…`, `Open File…`, `Convert`, filter field) · central tab "Files": breadcrumb, dropzone, segmented filter, file tree · left dock **Output & Run** · right dock **Details** (tabs Details, Changes) · bottom dock **Problems** (tabs Problems, Run log) · status bar. Docks are movable, floatable, closable (View menu toggles); layout saved in `QSettings`.

- **File tree columns:** checkbox, File, Direction, Lang (pill), Rows, Status. Folder rows group files and toggle their children.
- **Selection counts (Output & Run):** plain label/value rows: Files, Selected, Warnings, Errors. Bottom button row of the dock: primary `Convert N files` + `Open Output`.
- **Details tab:** file name; Direction, Language, Rows, Output (with "replaces existing" if it will overwrite); Issues list; short Changes digest. **Changes tab:** full diff.
- **Problems tab:** one row per warning/error across all files (glyph, file, message, `Select`); double-click selects that file. **Run log tab:** one row per file after a run.
- **Status bar:** left = hint text ("Space toggles a row · Ctrl+Return converts · Last run: 36 files, 2 min ago") or run progress; permanent right = `14 files | 12 selected | 3 warnings | 1 error`. "Open output folder" lives in File and the dock's `Open Output` button.

## States
| State | Central | Docks / actions | Status bar |
|---|---|---|---|
| **Empty** | Large dropzone: "Drop CSV, PO files or a folder here", "Subfolders are included. Only .csv and .po files are used.", `Open Folder…` (primary), `Open File…`, "Last folder: `<path>`" link if one is remembered. | Counters 0. Summary "Nothing to convert". Convert disabled. Details: "Select a file to see its details, issues and changes." Problems: "No problems." Command box hidden. | "Drop a folder or files to begin" |
| **Drag over (ok)** | Dropzone border turns `accent` blue (solid), tinted: "Drop to open" / "Release to load 2 files" (folder: "Release to scan this folder"). Mixed: "Release to load 2 files. 1 unsupported item will be ignored." | | |
| **Drag over (rejected)** | Dropzone border turns `err` red-ish, tinted: "Can't use this" / "Only .csv and .po files or folders". Drop does nothing. | | |
| **Scanning** | Compact strip + rows appear as found. | Cancel via `Esc`. | "Scanning… 37 files" |
| **Loaded** | Compact strip (a new drop replaces the list, see below), segmented filter, tree. Ready/warning files checked; error files unchecked and dimmed. First row selected. | Counts filled; summary "12 files ready / 2 skipped: 1 error, 1 unchecked"; Convert enabled; command box shown. | Hint text + "14 files | 12 selected | 3 warnings | 1 error" |
| **Validating** | Rows show "Checking…". | Convert enabled only after checks finish (engine validates again anyway). | "Checking 12 of 38" |
| **Converting** | Tree read-only; rows update live to Done/Failed. | Convert becomes `Stop` (finishes the current file; never leaves half-written output). | Progress bar "Converting 5 of 12" |
| **Done** | Rows Done/Failed, failed rows listed first in Problems; Run log tab shown. | Summary "Converted 11 of 12 files. 1 failed."; Convert reads `Convert again`. | "Done · Open output folder" |
| **File error** | Red row "Missing column: Key", unchecked. | Details shows the fix hint. | |
| **Run error** | Banner above the tree: "Could not write to `<folder>`: permission denied." with `Choose another folder…`. | | |

Dropping onto a loaded window **replaces** the list after confirming nothing is mid-run; hold `Shift` while dropping to **add** to the list. The strip hint on drag-over says which: "Drop to replace" / "Shift: drop to add".

## Dropzone
Same widget, two modes (large empty page, compact 54px strip when loaded). Compact strip: icon, "Drop CSV, PO files or a folder here", current path (mono, elided; takes the free width so buttons never clip), buttons `Folder…` and `File…`. Whole window accepts drops and forwards to it. After a drop with ignored items, status bar: "Ignored 1 unsupported item" (5s). Keyboard equivalent of dropping: `Ctrl+O` / `Ctrl+Shift+O`.

## Controls and exact copy
| Control | Label / copy | Notes |
|---|---|---|
| Toolbar | `Open Folder…`, `Open File…`, `Convert` (plain text buttons), field placeholder `Filter files` | Same `QAction`s as the menus; `Convert` shows `Stop` while running. |
| Segmented filter | `All 14`, `CSV → PO 9`, `PO → CSV 5`, `Needs a look 4` | Exclusive. "Needs a look" = warnings and errors. Hidden rows keep their checkbox. |
| Links | `Select all`, `none`, `only ready` | "only ready" = no warnings or errors. |
| Output radios | `Next to each source file`, `In one folder` + path + `Choose…` | One folder keeps subfolder structure. |
| Checkboxes | `Skip files with errors` (on), `Overwrite existing files` (off) | Off: existing outputs listed as "Output exists". |
| Summary | `12 files ready` / `2 skipped: 1 error, 1 unchecked` | Count = checked rows without errors. |
| Primary | `Convert 12 files` / `Convert 1 file` / `Stop` | |
| Command box | `▾ Show as command`, code, `Copy command` | Live: reflects selection and options. Toast "Copied". |
| Row menu | `Open File`, `Show in Folder`, `Copy Path`, `Copy as Command`, `Re-check` | |
| Details | headings `Issues`, `Changes` | |

Direction (`CSV → PO` / `PO → CSV`) is detected from the extension, never chosen. Language is a plain dim mono tag from the filename suffix (`Game_de.csv` → `de`, `es-419`, `pt-BR`); none: `-`.

Row status texts: `Ready`, `Checking…`, `N duplicate keys`, `N bad escapes`, `Missing column: <name>`, `Not a PO file`, `Output exists`, `Done`, `Failed: <reason>`, `Skipped`.

Issue copy: "Duplicate key `Menu,start_button` at rows 14 and 212. The last one is used." / "Bad escape `\q` in row 88. Kept as written." / "Missing column: Key. This file will be skipped." Changes: "4 new · 7 changed · 0 removed · 1,185 unchanged" or "No existing file: all 1,198 rows are new"; lines prefixed `+`, `~` (old struck through, then new), `-`; up to 200 shown. Diff fetched lazily on row focus and cached.

Remembered (`QSettings`): last folder, recent list (10), output mode/folder, checkboxes, window geometry and dock state, zoom, active chip. Not remembered: per-file checks.

## Messages
| Where | Text |
|---|---|
| No files found | "No .csv or .po files found in `<folder>`." + `Choose another folder…` |
| Unsupported drop | "Can't use this. Only .csv and .po files or folders." |
| Nothing checked | Convert disabled; summary "Nothing selected." |
| Last folder missing | "The last folder is gone: `<path>`" (no link) |
| Run clean | "Converted 12 files. 0 problems." |
| Run with failures | "Converted 11 of 12 files. 1 failed." |
| Exception | Banner "Something went wrong: `<message>`" + `Copy details`; never a raw traceback dialog. |
| Confirm (only one) | Overwrite on + Convert: "This will replace 5 existing files. Continue?" `Replace` / `Cancel`. |

## Menus
Platform-standard menu bar (`QMainWindow.menuBar()`), every item a `QAction` shared with the toolbar/context menus. Mnemonics are `&` in the label (Alt+letter on Windows/Linux, shown underlined); a pytest-qt test must assert no duplicate mnemonic within a menu and that every top-level menu opens via `Alt+<letter>` and navigates by arrow keys. Menu items that map to nothing in the table below do not exist.

| Menu | Item (label) | Shortcut | Type / command |
|---|---|---|---|
| **&File** | Open &File… | Ctrl+O | Q dialog, then **R** `scan.folder` |
| | Open Fol&der… | Ctrl+Shift+O | Q dialog, then **R** `scan.folder` |
| | Open &Recent ▸ (last 10, then `Clear Recent`) | | Q list, then **R** `scan.folder` |
| | — | | |
| | &Convert (`Stop` while running) | Ctrl+Return | **R** `convert.file` (1 file) / `convert.batch` |
| | Show &Output Folder | Ctrl+Shift+E | Q (OS file manager) |
| | — | | |
| | &Quit | Ctrl+Q | Q (`QuitRole`) |
| **&Edit** | Select &All | Ctrl+A | Q (tree check state) |
| | &Deselect All | Ctrl+Shift+A | Q |
| | Select &Ready Only | | Q |
| | — | | |
| | Copy as Co&mmand | Ctrl+Shift+C | Q (renders registry args as CLI text) |
| | &Filter Files | Ctrl+F | Q (focus toolbar field) |
| | Find in Pre&view | Ctrl+Shift+F | **R** `file.preview` (show the Preview panel, open its find bar) |
| | — | | |
| | &Preferences… | Ctrl+, | Q (`PreferencesRole`); dialog: default output mode, default Skip/Overwrite, reset remembered folders |
| **&View** | Output && &Run | | Q dock `toggleViewAction()` |
| | &Details | | Q dock toggle |
| | &Problems | | Q dock toggle |
| | Pre&view | | Q dock toggle (Preview panel below the file list; Ctrl+3 shows it and focuses the text) |
| | — | | |
| | &Changes Tab | Ctrl+2 | Q (switch tab; Ctrl+1 = Details tab) |
| | &Word Wrap | | Q (checkable; Preview text wrap, remembered) |
| | Re&fresh | F5 | **R** `scan.folder` then `validate.file` per file |
| | — | | |
| | Zoom &In | Ctrl++ (Ctrl+=) | Q (font size +1, max 18pt) |
| | Zoom &Out | Ctrl+- | Q (min 8pt) |
| | Actual &Size | Ctrl+0 | Q |
| | Reset &Layout | | Q (restore default docks) |
| | &Full Screen | F11 | Q (`QKeySequence.FullScreen`) |
| **&Help** | &Keyboard Shortcuts | Ctrl+/ | Q (dialog listing this table) |
| | &Documentation | F1 | Q (opens the README URL) |
| | &About Unreal Localization Tool | | Q (`AboutRole`): version, license, link |

**Windows/Linux:** menu bar inside the window, `Preferences…` under Edit, `Quit` and `About` as listed. **macOS:** native top-of-screen menu bar (create the menu bar on the main window; Qt makes it native). `QuitRole`, `PreferencesRole` and `AboutRole` move Quit, Preferences… (Cmd+,) and About into the application menu automatically; Ctrl in shortcuts means Cmd; Alt mnemonics do not apply (Qt strips the `&`); Full Screen is Ctrl+Meta+F there; the `Help` menu gets the system search field for free. Do not hand-build an app menu.

## Keyboard
Menu shortcuts above, plus: `Ctrl+L` focus the path (dropzone) field; `Space` toggles the focused row (on a folder row, its children); `Up/Down/Home/End` move in the tree; `Esc` cancels a scan or clears the filter; `Ctrl+Return` convert/stop. Convert is also the tree's default action on `Return` only when the Convert button has focus (no accidental runs).

## Accessibility
- **Focus order:** menu bar (Alt) → toolbar → filter field → segmented filter → select links → tree → Details dock → Problems dock → output radios → path → `Choose…` → checkboxes → Convert → `Show as command` → `Copy command`. Set explicitly with `setTabOrder`; docks are reachable by Tab even when floating.
- Every control has `setAccessibleName`. A tree row reads: "Game_de.csv, CSV to PO, de, 1198 rows, warning: 2 duplicate keys, checked". Run progress updates a `QAccessible` alert so screen readers announce "Converting 5 of 12".
- Visible 2px accent focus ring on every control (do not remove it in QSS). Dropzone is focusable; `Enter`/`Space` on it opens the folder dialog.
- Contrast: text, status and link colors >= 4.5:1 on every surface including the selected row; dropzone border 3.5:1 (values in README.md). State is never color alone: glyph ● ▲ ✕ plus text.
- Keyboard only: everything reachable; every drop has a dialog equivalent; menu bar fully operable with Alt mnemonics and arrow keys.
- Sizes in pt from `QFont`, row height from `fontMetrics`, so OS scaling and View > Zoom work; paths elide in the middle with the full path as tooltip. No animation except the progress bar.

## GUI action -> registry command
| GUI action | Command id | Notes |
|---|---|---|
| Open Folder / Open File / drop / Open Recent / Reopen last folder | `scan.folder` | Single file path returns one row (or `validate.file` alone, engineer's call). Returns direction, language, row count. |
| Refresh (`F5`), `Re-check` | `scan.folder`, then `validate.file` per file | |
| Load, row focus | `validate.file` | Issues, row counts; populates Problems. |
| Row focus while the Preview panel is visible, Ctrl+3, `Load more` | `file.preview` | Raw source text of the focused file; `Load more` pages with `start_line`. |
| Row focus (Details / Changes) | `diff.preview` | Against the existing output at the chosen location. |
| `Convert N files` (N >= 2), File > Convert | `convert.batch` | Args: files, output mode/dir, skip_errors, overwrite. |
| `Convert 1 file`, row menu "Convert this file" | `convert.file` | Same options. |
| `Stop` | none (cancel flag read by `convert.batch` between files) | |
| `Copy command`, Edit > Copy as Command, row menu | none | Renders the current args dict via the registry schema into CLI text. Test: running the copied text equals the GUI result. |
| Show Output Folder, Open File, Show in Folder, Copy Path, Documentation | none | OS / clipboard. |
| Select/Deselect, segmented filter, filter, panels, zoom, layout, preferences, about | none (`ui.*` in control mode only, e.g. `ui.select`, `ui.set_output`, `ui.state`, for e2e plans) | |

Parity rule: every row above with a command id is callable with the same arguments from CLI and MCP. The command box and Copy as Command use the same args dict the GUI sends to the registry, so they cannot drift.

## Preview
Dock `Preview` in the lower half, above `Problems`, full width and resizable (drag the splitter; size is remembered, Reset Layout restores it): read-only raw text of the focused source file (CSV or PO, never the converted output), following the tree selection. It loads only while the panel is visible (Ctrl+3 shows it and focuses the text; View > Preview toggles it) and re-reads on F5; no file focused shows "Select a file to preview it."; a read error shows its message in place of the text.
- Text view: monospace (`font.mono`), line-number gutter, horizontal scroll, `View > Word Wrap` (remembered), current-line highlight, selectable/copyable, never editable. PO comments dim and `msg*` keywords accent; CSV header row bold. Colors come from the existing theme tokens.
- Footer: `Showing first 5,000 of 12,345 lines.` plus `Load more` (pages via `file.preview` `start_line`); meta label with encoding, line endings and line count.
- Find: `Edit > Find in Preview` (Ctrl+Shift+F; Ctrl+F stays Filter Files) opens a bar with Prev/Next and "n of m" (case-insensitive); Enter / F3 next, Shift+Enter / Shift+F3 previous, Esc closes and returns focus to the text.
- Control mode: `ui.preview` returns `{path, total_lines, truncated, wrap, visible, height, find: {query, count}}`; `ui.state` carries the same under `preview`.
