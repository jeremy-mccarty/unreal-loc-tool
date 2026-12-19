import csv
from pathlib import Path

from app.core.errors import LocError
from app.core.model import COLUMNS, Row

REQUIRED = ("Namespace", "Key", "Source", "Translation")


def read_csv(path) -> list[Row]:
    if not Path(path).is_file():
        raise LocError("not_found", f"file not found: {path}")
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            r = csv.DictReader(f)
            missing = [c for c in REQUIRED if c not in (r.fieldnames or [])]
            if missing:
                raise LocError("bad_format", f"{path}: missing CSV column(s) {missing}")
            return [Row(d["Namespace"] or "", d["Key"] or "", d["Source"] or "", d["Translation"] or "",
                        d.get("SourceLocation") or "") for d in r]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise LocError("bad_format", f"{path}: {exc}") from exc


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({"Namespace": r.namespace, "Key": r.key, "Source": r.source,
                        "Translation": r.translation, "SourceLocation": r.location})
