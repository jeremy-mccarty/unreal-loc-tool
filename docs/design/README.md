# GUI design: three directions

Mockups: `variants/index.html` (side by side), `variants/{a,b,c}.html` (full size), `variants/{a,b,c}.png` (screenshots).
All three show the same state: a 14-file folder loaded, 3 warnings, 1 error, `Game_de.csv` selected with its issues and diff. Behavior is in [functionality.md](functionality.md) and is identical across variants; only look, density and layout differ.

Derived from the app's job, not from blueprint-viewer (dark neutral grey, blue `#0A84FF`, Roboto, 10pt): a data utility used mid-pipeline, either for one file many times a day or for a 200-file batch. Content is text, keys, language codes and counts, so type and tables carry the design.

## A · Ledger: "proofreader's desk"
Warm paper, serif UI, monospaced data, roomy rows. Stacked layout: source, list, then a bottom row with the preview (left) and output (right). Reads like an annotated manuscript; the least intimidating for one-file use.

| Token | Hex | | Token | Hex |
|---|---|---|---|---|
| bg | `#F4EFE4` | | accent (ink blue) | `#1F3A5F` |
| surface | `#FBF8F1` | | ok | `#2F6B45` |
| ink | `#23201B` | | warn | `#8A5A00` |
| dim | `#6F675A` | | error | `#B3261E` |
| rule | `#D8CFBC` | | row selected | `#E9DFC8` |

- **Type:** UI `Charter, Bitstream Charter, Iowan Old Style, Georgia, serif` 10.5pt (Georgia is the Windows fallback; macOS has Charter). Data: `Cascadia Mono, Menlo, Consolas, Liberation Mono, DejaVu Sans Mono` 9.5pt. Column headers small caps.
- **Density:** comfortable. Rows 30px, ~11 rows visible at 720px.
- **Contrast:** body 15.3:1, dim 5.3:1, status colors 5.6-6.2:1 on surface; warn on selected row 4.5:1 (borderline, fine at 10.5pt, darken if tightened).
- **Qt mapping:** easiest of the three. `QTreeWidget` (checkable, 5 columns), `QSplitter`, `QPlainTextEdit` for diff, stock `QRadioButton`/`QCheckBox`. All QSS: colors, 1px borders, 3px radius. Selected-row left bar: `QTreeView::item:selected` + `border-left` works on the first column only; acceptable to drop. Serif UI font in Qt is unusual but works (`QFont.setFamilies`). Checkbox check mark needs `image:` assets from QSS (ship 2 small SVGs).
- **Pros:** calm, legible, distinctive; very safe in Qt.
- **Cons:** low density (a 200-file batch scrolls a lot); serif fallback differs per OS; warm light-only, no dark mode without a second token set.

## B · Dispatch: "shipping board"
Cool steel with hard black bars and one safety-yellow action. Condensed sans, dense 23px rows, live counters in the top bar, controls in a left rail, issues and diff in a bottom drawer. Built for scanning 200 files at a glance.

| Token | Hex | | Token | Hex |
|---|---|---|---|---|
| bg | `#DDE2E7` | | accent (action) | `#FFC700` |
| panel | `#EEF1F4` | | ok | `#17794A` |
| bar | `#101418` | | warn | `#9C4A00` |
| text | `#11161B` | | error | `#C0152B` |
| dim | `#4B5661` | | row selected | `#FFE9A0` |
| rule | `#AEB7C0` | | row stripe | `#E6EAEE` |

- **Type:** UI `Bahnschrift, Arial Narrow, Nimbus Sans Narrow, Liberation Sans Narrow, sans-serif` 9.5pt (condensed; `QFont.setStretch(75)` where the family is not natively narrow). Data: `Consolas, Menlo, Liberation Mono, DejaVu Sans Mono` 9pt. Section/column headers uppercase, letter-spaced.
- **Density:** compact. Rows 23px, ~16 rows visible plus drawer.
- **Contrast:** body 16:1, dim 6.6:1, ok 4.8:1, warn 5.1-5.5:1, error 5.5:1; black on yellow 11.8:1. Status never color-only: shape differs (square ready, diamond warn, circle error) plus text.
- **Qt mapping:** straightforward. `QTreeWidget`, `QSplitter` (rail | table, table | drawer), black section headers are `QLabel#section` with QSS background, status bar black via `QStatusBar`. Shape glyphs: unicode `■ ◆ ●` in the status column (no custom painting). Alternate row colors: `setAlternatingRowColors(True)`. Primary button: `QPushButton#primary` yellow, 2px black border.
- **Pros:** best for large batches; counters and filters in view; maps to stock widgets; strongest identity vs. its sibling app.
- **Cons:** loud (black/yellow); condensed fonts are the weakest cross-platform point (Linux/mac fallbacks have different widths, so give columns minimum widths and elide); more chrome for the one-file case; light only.

## C · Steps: "guided flow"
Dark plum, large friendly type, Choose / Check / Convert header, rounded card rows with language chips, one coral action in a summary card. The selected row expands inline with its issues and diff. The command ("Show as command") lives under the button.

| Token | Hex | | Token | Hex |
|---|---|---|---|---|
| bg | `#15111C` | | accent (coral) | `#FF7A59` |
| surface | `#1F1A29` | | ok | `#5FD3A0` |
| raised | `#2A2338` | | warn | `#FFC857` |
| text | `#F1ECF8` | | error | `#FF6B81` |
| dim | `#A399B5` | | chip / link (lavender) | `#B79CFF` |
| rule | `#352D46` | | chip bg | `#3A2F55` |

- **Type:** UI `Avenir Next, Segoe UI Variable, Segoe UI, Noto Sans, Cantarell, DejaVu Sans` 10.5pt; summary heading 16pt bold. Data: `Cascadia Code, SF Mono, Menlo, DejaVu Sans Mono` 9pt. Recommend bundling one OFL sans (Nunito Sans or Inter) so it looks the same everywhere.
- **Density:** spacious. Rows 38px plus 6px gaps, ~11 rows visible.
- **Contrast:** body 14.6:1, dim 6.3:1, status 6.2-11:1, dark text on coral 7.3:1.
- **Qt mapping:** hardest. Stock: `QListView`/`QTreeWidget` with QSS `item` padding and `border-radius`, chips as a delegate or a plain text column, stepper as 3 `QLabel`s. The expanding inline detail and pill chips need a delegate or per-row `setItemWidget` (heavy at 200 rows; fallback is a detail pane below the list, which loses the signature look). Rounded window corners are not portable; use normal window chrome.
- **Pros:** friendliest; clear next action; best first impression and dark-mode ready.
- **Cons:** a 3-step header is ceremony for the "one file, many times a day" case; fewest rows on screen; real implementation drifts from the mockup unless custom delegates are accepted.

## Recommendation: B, with two borrowings

Pick **B (Dispatch)**.
- The app's hard case is the 200-file batch, and B is the only one where counts, filters, per-file status and the issue/diff drawer are all visible without scrolling or expanding. The easy case (one file) still works: drop a file, one row, `Ctrl+Enter`. Nothing there needs a wizard.
- It maps to stock widgets plus QSS with no delegates, which is what a medium-effort implementer can ship and test reliably (pytest-qt reads plain `QTreeWidget` items).
- It looks nothing like the sibling app.
- Borrow from C: the "12 files ready to convert, 2 skipped (1 error, 1 unchecked)" summary line above the Convert button, and C's collapsible "Show as command" wording. Borrow from A: its plain sentence-style issue messages.

Honest tradeoffs: B is the loudest and its condensed-font look will vary by OS; mitigate by bundling no font, setting minimum column widths, and checking on all three CI platforms. If you value calm over density, pick A (safest in Qt). Pick C only if you accept delegate work and want the dark, guided feel; it is also the best fit if non-technical translators become the main users.

Implementation note for any pick: put the tokens above in `app/ui/themes/<name>.json` (same shape as blueprint-viewer's `editor.json`) and generate the QSS from them, so a second palette (e.g. dark B) is a JSON file, not a rewrite.
