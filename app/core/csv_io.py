import csv
import io
from pathlib import Path

from app.core.atomic import atomic_write_text
from app.core.errors import LocError
from app.core.model import COLUMNS, Row

csv.field_size_limit(2**31 - 1)     # long Unreal strings exceed the 128 KiB default

REQUIRED = ("Namespace", "Key", "Source", "Translation")


def read_csv(path) -> list[Row]:
    if not Path(path).is_file():
        raise LocError("not_found", f"file not found: {path}")
    r, good = None, 0
    # `good`: last line of the last fully-read record; a csv.Error is on the next one
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            r = csv.DictReader(f, strict=True, restkey="__extra")
            names = r.fieldnames or []
            missing = [c for c in REQUIRED if c not in names]
            if missing:
                raise LocError("bad_format", f"{path}: missing CSV column(s) {missing}")
            dups = sorted({n for n in names if names.count(n) > 1})
            if dups:
                raise LocError("bad_format", f"{path}: duplicate CSV column(s) {dups}")
            rows, good = [], r.line_num
            for d in r:
                if "__extra" in d:
                    raise LocError("bad_format", f"{path}: line {r.line_num}: too many fields "
                                   f"(unquoted comma or stray quote?)")
                if any(v is None for v in d.values()):
                    raise LocError("bad_format", f"{path}: line {r.line_num}: too few fields")
                rows.append(Row(d["Namespace"], d["Key"], d["Source"], d["Translation"],
                                d.get("SourceLocation") or ""))
                good = r.line_num
            return rows
    except UnicodeDecodeError as exc:
        raise LocError("bad_format", f"{path}: {exc}") from exc
    except csv.Error as exc:
        where = f"line {good + 1}: " if r is not None else ""
        raise LocError("bad_format", f"{path}: {where}{exc}") from exc


def write_csv(path, rows):
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=COLUMNS)
    w.writeheader()
    for r in rows:
        w.writerow({"Namespace": r.namespace, "Key": r.key, "Source": r.source,
                    "Translation": r.translation, "SourceLocation": r.location})
    atomic_write_text(path, buf.getvalue(), newline="")
