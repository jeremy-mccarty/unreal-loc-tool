# GUI design

Mockups: `variants/index.html` (all three), `variants/b.html` + `b.png` (chosen, loaded), `variants/b-empty.html` + `b-empty.png` (chosen, empty state plus dropzone drag states). `a.*` and `c.*` are the rejected alternatives. Behavior, copy, menus and command mapping: [functionality.md](functionality.md).

## Chosen direction: B "Dispatch", revised (dark, soft, docked)

Owner revisions applied: dark only; softer and more modern than the first B (rounded cards, hairline borders, tonal elevation, calm state colors, no hard black bars, no yellow); large dashed dropzone; conventional menu bar; structure and polish modeled on blueprint-viewer.

### Layout (a `QMainWindow`, like blueprint-viewer)
| Region | Qt | Contents |
|---|---|---|
| Menu bar | `menuBar()` | File, Edit, View, Help (see functionality.md) |
| Toolbar | `QToolBar` | Open Folder…, Open File…, Convert (primary), Filter files field |
| Central | `QWidget` | `DropZone` (large when empty, compact strip when loaded), filter chips, checkable file tree |
| Left dock "Output & Run" | `QDockWidget` | counters (Files, Selected, Warnings, Errors), output options, run summary, Convert, "Show as command" |
| Right dock "Details" | `QDockWidget` + `QTabWidget` | tabs Details (selected file facts + issues + changes digest) and Changes (full diff) |
| Bottom dock "Problems" | `QDockWidget` + `QTabWidget` | tabs Problems (every warning/error, click selects the file) and Run log |
| Status bar | `statusBar()` | message left; permanent right: counts, output location, Open output folder link, last run |

Docks are movable, floatable and closable; View toggles them via `toggleViewAction()`; geometry and dock state saved in `QSettings`; View > Reset Layout restores.

### Palette tokens (dark)
| Token | Hex | Use |
|---|---|---|
| `window.bg` | `#0E1317` | window, input wells, code boxes |
| `panel.bg` | `#151B21` | dock/card surface |
| `panel.alt` | `#181F25` | striped rows |
| `panel.raised` | `#1C242B` | counters, buttons, chips |
| `hover` | `#222B33` | hover rows/buttons, open menu |
| `border` | `#262F38` | 1px hairlines |
| `text` | `#E4EAEE` | body |
| `text.dim` | `#94A1AD` | labels, hints |
| `accent` | `#4DC4B5` | primary button, focus ring, selection bar, active tab |
| `accent.fg` | `#06201C` | text on accent |
| `selection.bg` | `#1B3A40` | selected row, active chip |
| `ok` / `warn` / `err` | `#6FCF97` / `#F2A65A` / `#F27D8B` | states (always with a glyph and text: ● ▲ ✕) |
| `link` | `#7BB6F5` | links, "Show as command" |
| `dropzone.border` | `#62737F` | dashed border (3.5:1 for non-text UI) |
| `dropzone.over.bg` / `dropzone.bad.bg` | `#12302F` / `#33181E` | drag-over states |

Contrast (computed): text 10.0-15.4:1 on every surface; `text.dim` 4.6:1 on the selected row, 5.4+ elsewhere; ok/warn/err/link/accent 4.7-9.8:1 including on `selection.bg` (err 4.7, the minimum); `accent.fg` on `accent` 8.0:1.

**Accent choice:** own teal, not blueprint-viewer's blue. Sharing structure (docks, toolbar, status bar, token names) makes the two apps feel like a family; sharing the color would make them indistinguishable in a task switcher, and the app's job (data checking: ok/warn/err) needs the accent to be unlike the state colors, which blue/teal is and yellow/orange is not.

### Type, density, shape
- UI: `Inter, Segoe UI Variable, Segoe UI, SF Pro Text, Noto Sans, DejaVu Sans` 9.5pt. Recommend bundling Inter (OFL, 3 weights) via `QFontDatabase.addApplicationFont` so Linux/Windows/macOS look the same. Data: `JetBrains Mono, Cascadia Mono, Menlo, DejaVu Sans Mono` 9pt (system fallback is fine). View > Zoom changes size 8-18pt.
- Density: dense but not tight. Tree rows 25px (from font metrics + 6px), 8px gaps between docks, 14px inner padding.
- Shape: cards 10px radius, controls 7px, rows 6px, chips pill. Elevation is tonal (surface steps `window.bg` < `panel.bg` < `panel.raised`); a soft shadow (`QGraphicsDropShadowEffect`, blur 16, dy 2, 35% black) only on the three dock cards, never on rows.

### Borrowed from C
1. Large dashed dropzone as empty state, compact strip once loaded.
2. Summary line: "12 files ready" / "2 skipped: 1 error, 1 unchecked" above Convert.
3. Filter chips (All, CSV → PO, PO → CSV, Needs a look) replacing checkbox toggles.
4. Language shown as a small pill.
5. Collapsible "Show as command" with `Copy command`.
6. Rounded, soft-bordered surfaces and softened state colors.
7. "Last run" and "Open output folder" in the status bar.
Not borrowed: stepper header, 38px card rows, inline row expansion (replaced by the Details dock), coral accent.

### Taken from blueprint-viewer
`QMainWindow` with left/right/bottom `QDockWidget`s (Details panel for the selected item, a Problems panel like its Compiler Results), a toolbar with a filter field, status bar with permanent right-side counts, menus built from registry commands plus Qt actions, View-menu dock toggles and Reset Layout, saved layout, dotted-key token JSON driving the stylesheet.

### Qt mapping
**Dropzone.** `class DropZone(QFrame)`: `setObjectName("dropzone")`, `setAcceptDrops(True)`. QSS: `QFrame#dropzone{border:1.5px dashed @dropzone.border; border-radius:10px; background:@window.bg}`, `QFrame#dropzone[state="over"]{border:1.5px solid @accent; background:@dropzone.over.bg}`, `[state="bad"]{border-color:@err; background:@dropzone.bad.bg}`. `dragEnterEvent`: read `event.mimeData().urls()`; accept if at least one local path is a directory or `.csv`/`.po` (set state `over`, update title/subtitle to the "accepted" copy with the count), else `event.ignore()` and state `bad`. `dragLeaveEvent`: state `idle`. `dropEvent`: reset state, emit `pathsDropped(list[str])`, controller calls `scan.folder`. State change = set property then `style().unpolish(self); style().polish(self)`. One widget, two modes via `setProperty("compact", True)` (empty page in a `QStackedLayout` shows the large layout, loaded shows the strip). The main window also `setAcceptDrops(True)` and forwards to the same handler so a drop anywhere works; the zone is just the visible target. Test with pytest-qt by calling the handlers with a synthetic `QMimeData`.

**Other widgets.** File list `QTreeWidget` (checkable items, 6 columns, `setAlternatingRowColors(True)`); chips are checkable `QPushButton`s in a `QButtonGroup` (`border-radius` large, `QPushButton:checked`); counters are four `QFrame` cards with two `QLabel`s; diff and command boxes `QPlainTextEdit`/`QLabel` with mono font; menu bar `QMenuBar::item:selected`. No custom painting, no delegates. Put the `QTreeView` inside a rounded `QFrame` card with 1px padding; if tree corners still bleed past the radius, accept square tree corners.

**Theme JSON -> QSS.** `app/ui/themes/dispatch.json` `{ "name", "tokens": {...} }` as in blueprint-viewer; `app/ui/theme.py` loads it and renders QSS from one `string.Template` plus a `QPalette`. Tokens: `window.bg panel.bg panel.alt panel.raised hover border text text.dim accent accent.fg selection.bg ok warn err link dropzone.border dropzone.over.bg dropzone.bad.bg chip.bg lang.bg` (colors); `font.ui font.mono font.size` (size in pt, zoom adds an offset); `radius.card=10 radius.control=7 radius.row=6 radius.chip=99`; `gap=8 pad=14 row.pad=6`; `shadow.color shadow.blur shadow.dy`. A unit test loads the JSON, checks every `@token` in the template is defined, and asserts the contrast pairs listed above are >= 4.5.

## Rejected alternatives
**A · Ledger** (`variants/a.html`): warm paper light theme, serif UI, roomy rows, stacked layout. Calmest and safest in Qt, but low density for 200-file batches and light only. Rejected for density and the dark-mode requirement.

**C · Steps** (`variants/c.html`): dark plum, large type, Choose/Check/Convert stepper, rounded card rows with inline expansion. Friendliest, but the stepper is ceremony for the one-file case and the card rows need custom delegates. Its best parts are borrowed above.
