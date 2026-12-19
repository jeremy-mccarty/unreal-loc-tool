# GUI design

Mockups: `variants/index.html` (all three), `variants/b.html` + `b.png` (chosen, loaded), `variants/b-empty.html` + `b-empty.png` (chosen, empty state plus idle/over/reject dropzone). `a.*` and `c.*` are the rejected alternatives. Behavior, copy, menus and command mapping: [functionality.md](functionality.md).

## Chosen direction: B "Dispatch", in the blueprint-viewer family

Owner direction: this app looks like blueprint-viewer (flat charcoal, 1px dark borders, blue accent, same fonts, radius <= 3px, no shadows), with B's information density, an obvious dropzone, standard menus, and the summary line / segmented filter / "Show as command" ideas from C. Copy `app/theme.py` and `themes/editor.json` from blueprint-viewer and add the few tokens below; `build_qss` already provides `QMenuBar`, `QToolBar`, `QDockWidget::title`, `QTabBar`, `QPushButton[primary="true"]`, `QStatusBar`.

### Layout (a `QMainWindow`, same as blueprint-viewer's screenshot)
| Region | Qt | Contents |
|---|---|---|
| Menu bar | `menuBar()` | File, Edit, View, Help (blueprint-viewer has no Help; standard UX wants it) |
| Toolbar | `QToolBar` | plain text actions `Open Folder…`, `Open File…`, `Convert`; `QLineEdit` "Filter files" |
| Central | `QTabWidget` (tab "Files") | breadcrumb label, `DropZone` (large when empty, compact strip when loaded), segmented filter, checkable file tree |
| Left dock "Output & Run" | `QDockWidget` | output options, Selection counts, run summary, `Show as command`; button row at bottom: primary `Convert N files` + `Open Output` |
| Right dock | `QDockWidget` + `QTabWidget` | tabs `Details` (file facts, issues, changes digest) and `Changes` (full diff) |
| Bottom dock "Problems" | `QDockWidget` | every warning/error (click selects the file); tab `Run log`; 1px `tab.accent` line under its title |
| Status bar | `statusBar()` | hint text left; permanent right: `14 files | 12 selected | 3 warnings | 1 error` |

Docks movable/floatable/closable; View toggles via `toggleViewAction()`; geometry and dock state in `QSettings`; View > Reset Layout restores.

### Tokens
**From `editor.json` unchanged (use the file's values):** `window.bg #1B1B1B`, `panel.bg #242424`, `panel.fg #D8D8D8`, `panel.border #0E0E0E`, `accent #0A84FF`, `accent.fg #FFFFFF`, `text.dim #8A8A8A`, `input.bg #141414`, `input.fg`, `font.ui` (Roboto, Segoe UI, SF Pro Text, Noto Sans, DejaVu Sans), `font.mono` (Cascadia Mono, Menlo, DejaVu Sans Mono), `font.size 10`, `hover #3A3A3A`, `primary #0F6FDA`, `panel.alt #2A2A2A`, `tab.accent #0A84FF`. Radius comes from `build_qss` (`min(3, node.radius)`). Mono is used for file names, paths, keys, counts and the command.

**New tokens (not in `editor.json`):**
| Token | Hex | Use |
|---|---|---|
| `ok` | `#6CC35E` | Ready, `+` in diff |
| `warn` | `#E0A030` | warnings, `~` in diff |
| `err` | `#FF7B7B` | errors, reject state |
| `link` | `#5AAAFF` | links on panels ("Select all", "Show as command"); `accent` is only 4.3:1 on `panel.bg` |
| `selection.bg` | `#1E3A5F` | selected tree row (all its text renders in `panel.fg`) |
| `dropzone.border` | `#6A6A6A` | dashed outline (3.4:1 on `input.bg`) |
| `dropzone.over.bg` | `#0F2238` | drag-over accepted (border and hint use `accent`) |
| `dropzone.reject.bg` | `#2B1818` | drag-over rejected (border and hint use `err`) |

Rules from the contrast check: no striped rows (`text.dim` is 4.2:1 on `panel.alt`, 3.3:1 on `hover` and `selection.bg`); `text.dim` only on `panel.bg` (4.5), `window.bg` (5.0), `input.bg` (5.3); `warn`/`err`/`ok`/`link` are 4.6-8.4:1 on every surface incl. `selection.bg`; white on `primary` 4.9:1; selected segmented filter uses `primary`, not `accent` (white on `accent` is 3.9:1). State always has glyph and text (● ▲ ✕).

### Borrowed from C
Large dashed dropzone (empty) and compact strip (loaded); summary line "12 files ready / 2 skipped: 1 error, 1 unchecked"; filter as a flat segmented control (All, CSV → PO, PO → CSV, Needs a look); collapsible "Show as command" with Copy; Last run in the status bar. Language is a plain dim mono tag. Not borrowed: stepper, rounded cards, inline row expansion, coral/soft look.

### Qt mapping
**Dropzone.** `class DropZone(QFrame)`: `setObjectName("dropzone")`, `setAcceptDrops(True)`. QSS: `QFrame#dropzone{border:1px dashed @dropzone.border; border-radius:3px; background:@input.bg}`, `QFrame#dropzone[state="over"]{border:1px solid @accent; background:@dropzone.over.bg}`, `[state="bad"]{border:1px solid @err; background:@dropzone.reject.bg}`. `dragEnterEvent`: read `event.mimeData().urls()`; accept if at least one local path is a directory or `.csv`/`.po` (set state `over`, update title/subtitle to the "accepted" copy with the count), else `event.ignore()` and state `bad`. `dragLeaveEvent`: state `idle`. `dropEvent`: reset state, emit `pathsDropped(list[str])`, controller calls `scan.folder`. State change = set property then `style().unpolish(self); style().polish(self)`. One widget, two modes via `setProperty("compact", True)` (empty page in a `QStackedLayout` shows the large layout, loaded shows the strip). The main window also `setAcceptDrops(True)` and forwards to the same handler so a drop anywhere works; the zone is just the visible target. Test with pytest-qt by calling the handlers with a synthetic `QMimeData`.

**Other widgets.** File list `QTreeWidget` (checkable items, 6 columns, flat, no alternating colors, `input.bg` well); the segmented filter is four checkable `QPushButton`s in an exclusive `QButtonGroup` (`QPushButton:checked` uses `primary`, only the outer corners rounded); Selection counts are a `QGridLayout` of `QLabel`s; diff and command boxes `QPlainTextEdit`/`QLabel` in mono. No custom painting, no delegates, no shadows.

**Theme JSON -> QSS.** Reuse blueprint-viewer's `Theme`/`build_qss` (copy `app/theme.py`, `themes/editor.json` to `app/ui/themes/editor.json`), add the eight new tokens to the defaults dict and a small `build_qss` extension for `QFrame#dropzone`, `[state]` variants, the segmented `QPushButton`s and `QLabel[link="true"]`. View > Zoom changes `font.size` (8-18). A unit test loads the JSON, asserts every new token exists and the contrast pairs above are >= 4.5 (3.0 for `dropzone.border`).

## Rejected alternatives
**A · Ledger** (`variants/a.html`): warm paper light theme, serif UI, roomy rows, stacked layout. Calmest and safest in Qt, but low density for 200-file batches and light only. Rejected for density and the dark-mode requirement. (a.* and c.* mockups are not updated to the revised direction.)

**C · Steps** (`variants/c.html`): dark plum, large type, Choose/Check/Convert stepper, rounded card rows with inline expansion. Friendliest, but the stepper is ceremony for the one-file case and the card rows need custom delegates. Its best parts are borrowed above.
