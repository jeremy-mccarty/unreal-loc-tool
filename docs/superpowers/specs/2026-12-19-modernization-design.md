# Unreal Localization Tool: modernization design

## Intent
Convert Unreal Engine localization CSV <-> PO. Two audiences, one tool:
- **Agents** (Claude etc.): need a small, fast, display-free, JSON-in/JSON-out surface. Qt is overkill here.
- **Humans**: need a real desktop app so a batch run is not a terminal chore.
Model: `blueprint-viewer` (command registry, CLI, control channel, MCP, pytest-qt, JSON e2e plans, TESTING.md, README layout).

## Goals
- Pure-Python engine with no Qt import; correct, round-trip-safe CSV<->PO.
- One command registry feeding CLI, MCP, and GUI. Every GUI action is a registry command (parity test).
- PySide6 GUI as optional install (`.[gui]`), look/feel from a designer pass, variant picked by user.
- Unit tests (engine, registry, CLI, MCP), widget tests (pytest-qt), e2e plans that drive the real GUI via an authenticated loopback control channel.
- README in blueprint-viewer layout; TESTING.md; CI runs tests then builds executables.

## Non-goals
- No new localization formats (XLIFF, JSON, .locres) this round.
- No network features, no accounts, no auto-update.
- No rewrite of release pipeline beyond adding a test job and PySide6 build.

## Anti-goals
- Agent path importing Qt or needing a display.
- A control channel with no auth, or non-loopback.
- Silent data loss on conversion (escapes, multi-line strings, missing header comments).

## Constraints
- Python 3.10+ (CI 3.12). Single repo, `app/` package kept. Open source deps only.
- Budget-limited: phases end with a usage check from the user (`/usage` is user-run).
- Commit and push to main as phases land; README updated every phase.

## Approaches considered
- A. Copy blueprint-viewer wholesale (everything inside Qt app): consistent, but agents pay Qt startup and need PySide6.
- **B. Core library + registry; CLI/MCP call the engine directly; GUI separate optional layer (chosen).**
- C. Typer CLI + Textual TUI: lightest, but no desktop executables, diverges from blueprint-viewer.

## Design (B)
```
app/
  core/        po/csv parse+write (polib-based), escape rules, scan, validate, batch; no Qt
  agent/       registry.py, commands.py, control.py, mcp.py, plans.py, headless.py (adapted from blueprint-viewer)
  cli.py       list | run | batch | plan | mcp | send   (JSON output)
  ui/          PySide6 window, widgets, theme (GUI only; imports registry)
  main.py      GUI entry (--control for e2e)
tests/         core, registry, cli, mcp, ui (pytest-qt), e2e/plans/*.json
```
Commands (draft): `convert.file`, `convert.batch`, `scan.folder`, `validate.file` (dup keys, escapes, header), `diff.preview` (what would change), `app.*`/`ui.*` for GUI state in control mode.
Core fixes: use polib for PO; proper escape/unescape of `\\ \" \n \t`; multi-line msgid/msgstr; no dependence on `#. Key:`; `datetime.now(UTC)`; conversion output dir honored from GUI.

## Phases
0. Checkpoint WIP (done) + this doc.
1. Engineer plan -> implementer: core + tests (round-trip golden fixtures from `samples/`).
2. Registry + CLI + MCP + e2e plan runner (headless), TESTING.md.
3. Designer: 3 directions (parallel with 1-2) -> user picks -> engineer plan -> implementer builds GUI + control channel + widget/e2e tests.
4. CI (test job, PySide6 build), README final pass, release notes.

## Left to the builder
Exact command schemas, module splits inside `core/`, theme token format, test fixture contents.
