# Unreal Localization Tool

Convert CSV localization files to Unreal .po files and back. Desktop app for Linux, Windows and macOS.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/) [![Latest Release](https://img.shields.io/github/v/release/jeremy-mccarty/unreal-loc-tool?logo=github&label=Release&color=blue)](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest) [![Build](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml/badge.svg)](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## Download

Grab the latest build for your OS from the [Releases page](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest): Linux, Windows or macOS. No Python needed.

## Features

- Convert CSV to Unreal `.po` files, and `.po` back to CSV.
- Batch-convert whole folders, subfolders included. Folder structure is kept.
- Keeps namespace, key, source string, translation and source location.
- Detects the language from the file name.
- Correct escapes (quotes, backslashes, newlines, tabs) and multi-line strings; reads `.po` files that lack `#. Key:` comments.
- Validate files (invalid or duplicate keys, untranslated rows) and preview a conversion as a diff before writing.
- JSON command line and MCP server for scripts and agents.
- Light and dark themes. Built with Tkinter and sv_ttk.

## Usage

**One file**

1. Click **Select CSV File** or **Select PO File**.
2. Choose the output folder or file.
3. Click **Convert**.

**A folder**

1. Select a folder of CSV or PO files.
2. Subfolders are processed too.

Check the **Output Log** for messages or errors.

**From the command line**

```bash
python -m app.cli convert samples/sample.csv --out-dir out/   # one file
python -m app.cli convert samples/ --out-dir out/            # a folder
```

Output is JSON; the exit code is nonzero on errors or failed files.

## Run from source

Requires Python 3.10+ (CI uses 3.12).

```bash
git clone https://github.com/jeremy-mccarty/unreal-loc-tool.git
cd unreal-loc-tool
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app/main.py
```

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

End-to-end plans that drive a real process (also usable by agents): see [TESTING.md](TESTING.md).

## Built for agents

Every capability is a command in one registry, reachable from the command line, a loopback control channel and an MCP
server. No display or Qt needed.

```bash
python -m app.cli list                                   # every command, with its docs
python -m app.cli run convert.file --params '{"input":"samples/sample.csv","output_dir":"/tmp/out"}'
python -m app.cli convert samples/ --out-dir /tmp/out    # file or folder
python -m app.cli serve                                  # authenticated loopback JSON channel (127.0.0.1)
python -m app.cli send scan.folder --params '{"folder":"samples"}'
```

MCP (one tool per command; add `"--connect"` to use a running `serve`):

```json
{"command": "python", "args": ["-m", "app.cli", "mcp"]}
```

Details, the control protocol and its security notes, and the JSON test plans: [TESTING.md](TESTING.md).

## Build

Make a standalone executable with PyInstaller. The result lands in `dist/`.

```bash
pyinstaller --noconfirm --onefile --name UnrealLocTool app/main.py
```

Pushing a version tag such as `v1.0.0` makes GitHub Actions build Windows, macOS and Linux executables and attach them to a new release.

## A note

Built with help from Claude (Anthropic).

## License

MIT. See [LICENSE](LICENSE).
