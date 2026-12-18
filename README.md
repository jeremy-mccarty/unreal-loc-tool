# Unreal Localization Tool

Convert CSV localization files to Unreal .po files and back. Desktop app for Linux, Windows and macOS.

[![Python](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/) [![Latest Release](https://img.shields.io/github/v/release/jeremy-mccarty/unreal-loc-tool?logo=github&label=Release&color=blue)](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest) [![Build](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml/badge.svg)](https://github.com/jeremy-mccarty/unreal-loc-tool/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## Download

Grab the latest build for your OS from the [Releases page](https://github.com/jeremy-mccarty/unreal-loc-tool/releases/latest): Linux, Windows or macOS. No Python needed.

## Features

- Convert CSV to Unreal `.po` files, and `.po` back to CSV.
- Batch-convert whole folders, subfolders included. Folder structure is kept.
- Keeps namespace, key, source string, translation and source location.
- Detects the language from the file name.
- Skips the `.po` header and flags duplicate keys.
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

## Run from source

Requires Python 3.12.

```bash
git clone https://github.com/jeremy-mccarty/unreal-loc-tool.git
cd unreal-loc-tool
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app/main.py
```

## Build

Make a standalone executable with PyInstaller. The result lands in `dist/`.

```bash
pyinstaller --noconfirm --onefile --name UnrealLocTool app/main.py
```

Pushing a version tag such as `v1.0.0` makes GitHub Actions build Windows, macOS and Linux executables and attach them to a new release.

## License

MIT. See [LICENSE](LICENSE).
