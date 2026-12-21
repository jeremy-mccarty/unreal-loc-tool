# Unreal Localization Tool

Convert CSV localization files to Unreal .po files and back. Desktop app for Linux, Windows and macOS.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/) [![Latest Release](https://img.shields.io/github/v/release/jeremy-mccarty/unreal-loc-tool?logo=github&label=Release&color=blue)](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest) [![Build](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml/badge.svg)](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Unreal Localization Tool screenshot](assets/screenshot.png)

## Download

Grab the latest build from the [Releases page](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest). No Python needed.

| OS | File | To run |
|---|---|---|
| Linux (x86_64) | `UnrealLocTool-Linux.AppImage` | `chmod +x UnrealLocTool-Linux.AppImage`, then `./UnrealLocTool-Linux.AppImage` |
| Windows | `UnrealLocTool.exe` | Double-click. The build is unsigned: if SmartScreen warns, choose **More info** > **Run anyway**. |
| macOS (Apple Silicon) | `UnrealLocTool-macOS` | `chmod +x UnrealLocTool-macOS`, `xattr -d com.apple.quarantine UnrealLocTool-macOS` (the build is unsigned), then `./UnrealLocTool-macOS` |

On Linux, the AppImage needs FUSE 2 (`libfuse2`, or `libfuse2t64` on Ubuntu 24.04+). If Qt reports that the xcb platform plugin cannot load, install `libxcb-cursor0`.

## Features

- Convert CSV to Unreal `.po` files, and `.po` back to CSV.
- Batch-convert whole folders, subfolders included. Folder structure is kept.
- Keeps namespace, key, source string, translation and source location.
- Writes the PO `Language:` header from the file name suffix (`Game_fr.csv` gives `fr`) or the Unreal layout `Localization/Game/fr/Game.csv`; otherwise the file stem.
- Correct escapes (quotes, backslashes, newlines, tabs) and multi-line strings; reads `.po` files that lack `#. Key:` comments.
- Validate files (invalid or duplicate keys, untranslated rows) and preview a conversion as a diff before writing.
- Read-only Preview panel below the file list (resizable): the raw CSV/PO text of the selected file, with line numbers, word wrap, find and paging for large files.
- Dark, keyboard-friendly desktop app (PySide6): drag in files or a folder, filter with chips, review problems, convert, see the exact command it ran.
- JSON command line, MCP server and a loopback control channel for scripts and agents.

## CSV format

UTF-8 (with or without BOM), with a header row:

```csv
Namespace,Key,Source,Translation,SourceLocation
LocalizedStrings,start_button,Start Game,Démarrer le jeu,/Game/Content/StringTables/ST_LocalizedStrings.ST_LocalizedStrings
```

`Namespace`, `Key`, `Source` and `Translation` are required; `SourceLocation` is optional. Quote any field that contains a comma, quote or line break. Rows with too many or too few fields are rejected with the line number.

## Usage

**Desktop app**

1. Drop files or a folder onto the window, or use the Open actions in the File menu. Hold **Shift** while dropping to add to the current list instead of replacing it.
2. Check or uncheck files in the list. The filter chips and filter box narrow the list.
3. Select a row to see its details and the diff against the existing output.
4. Problems (invalid or duplicate keys, untranslated rows) show in the Problems dock.
5. Output is written next to each source file by default; choose one output folder instead if you like. Click **Convert** (Ctrl+Return). Click **Stop** to end a run early.
6. **Preview** (Ctrl+3; panel below the file list, drag its top edge to resize) shows the selected file's source text read-only; **Ctrl+Shift+F** searches it (F3 / Shift+F3 step through matches), View > Word Wrap wraps long lines.
7. **Show as command** (Ctrl+Shift+C copies it) displays the exact CLI command for the current selection.

**From the command line**

```bash
python -m app.cli convert samples/sample.csv --out-dir out/              # one file
python -m app.cli convert samples/ --out-dir out/                       # a folder
python -m app.cli convert samples/ --out-dir out/ --overwrite           # re-run: replace existing outputs
```

Output is JSON; the exit code is nonzero on errors or failed files. Behavior change: the CLI, `convert.*` commands and MCP no longer overwrite existing output by default. An existing output fails with `output_exists`; pass `--overwrite` (CLI) or `"overwrite": true` to replace it, and the result lists the `replaced` paths.

## Run from source

Requires Python 3.10+ (CI uses 3.12).

```bash
git clone https://github.com/jeremy-mccarty/unreal-loc-tool.git
cd unreal-loc-tool
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements-gui.txt
python -m app.main
```

CLI/agents only (no Qt): `pip install -r requirements.txt`, then `python -m app.cli ...`.

## Test

```bash
pip install -r requirements-gui-dev.txt   # GUI + core tests (GUI tests run offscreen)
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

Core only (no Qt): `pip install -r requirements-dev.txt`; `tests/ui` is then skipped.

End-to-end plans that drive a real process (also usable by agents): see [TESTING.md](TESTING.md).

## Built for agents

Every capability is a command in one registry, reachable from the command line, a loopback control channel and an MCP
server. No display or Qt needed.

```bash
python -m app.cli list                                   # every command, with its docs
python -m app.cli run convert.file --params '{"input":"samples/sample.csv","output_dir":"/tmp/out","overwrite":true}'
python -m app.cli convert samples/ --out-dir /tmp/out --overwrite   # file or folder; --overwrite replaces existing output
python -m app.cli serve                                  # authenticated loopback JSON channel (127.0.0.1)
python -m app.cli send scan.folder --params '{"folder":"samples"}'
```

MCP (one tool per command; add `"--connect"` to use a running `serve`):

```json
{"command": "python", "args": ["-m", "app.cli", "mcp"]}
```

Details, the control protocol and its security notes, and the JSON test plans: [TESTING.md](TESTING.md).

## Build

Make a standalone executable with PyInstaller. `build.py` runs it, smoke-tests the result, and puts the artifact in `release/` (an AppImage on Linux, which needs network access to fetch linuxdeploy).

```bash
pip install -r requirements-gui.txt
python build.py
```

Pushing a version tag such as `v1.0.0` makes GitHub Actions build Windows, macOS and Linux executables and attach them to a new release.

## A note

Built with help from Claude (Anthropic).

## License

MIT. See [LICENSE](LICENSE).
