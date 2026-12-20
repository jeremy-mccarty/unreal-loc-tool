import atexit
import csv
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.core.model import COLUMNS, Row

REPO = Path(__file__).parents[1]


def _pristine_samples():
    """Per-session copy of the git-tracked samples/ (the live dir may hold stray generated outputs)."""
    tmp = Path(tempfile.mkdtemp(prefix="uloc-samples-"))
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    try:
        out = subprocess.run(["git", "ls-files", "-z", "samples"], cwd=REPO, capture_output=True, check=True, timeout=30)
        files = [f for f in out.stdout.decode().split("\0") if f]
    except (OSError, subprocess.SubprocessError):
        files = []
    if not files:  # no git: copy everything
        shutil.copytree(REPO / "samples", tmp / "samples")
    for f in files:
        (tmp / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / f, tmp / f)
    return tmp / "samples"


SAMPLES = _pristine_samples()

TRICKY_ROWS = [
    Row("", "no_namespace", "Plain", "Simple", ""),
    Row("UI", "comma,key", "Line1\nLine2", "Ligne1\nLigne2", "/Game/UI/ST_UI.ST_UI"),
    Row("UI", "quote", 'He said "hi"', 'Il a dit "salut"', ""),
    Row("UI", "backslash", "C:\\temp\\new", "C:\\temp\\new", ""),
    Row("UI", "literal_backslash_n", "a\\nb", "a\\nb", ""),  # backslash + n, NOT a newline
    Row("UI", "tab_crlf", "a\tb\r\nc", "d\te", ""),
    Row("UI", "unicode", "日本語 é ü 🎮", "Привет", "/Game/My Folder/ST.ST"),
    Row("UI", "empty_translation", "Untranslated", "", ""),
    Row("UI", "trailing_backslash", "end\\", "end\\", ""),
    Row("UI", "braces", "{0} of {1} %s", "{0} / {1}", ""),
]


def rows_to_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({"Namespace": r.namespace, "Key": r.key, "Source": r.source,
                        "Translation": r.translation, "SourceLocation": r.location})
