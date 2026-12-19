import csv
from pathlib import Path

from app.core.model import COLUMNS, Row

SAMPLES = Path(__file__).parents[1] / "samples"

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
