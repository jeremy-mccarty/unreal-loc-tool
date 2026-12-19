from pathlib import Path

from app.core.csv_io import read_csv
from app.core.errors import LocError
from app.core.po_io import read_po


def kind_of(path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        return "csv"
    if suffix == ".po":
        return "po"
    raise LocError("invalid_params", f"unsupported file type {suffix or '(none)'}: {path}; use .csv or .po")


def read_any(path):
    """-> (kind, rows, warnings)"""
    kind = kind_of(path)
    if kind == "csv":
        return kind, read_csv(path), []
    rows, warns = read_po(path)
    return kind, rows, warns


def read_rows(path, offset=0, limit=100) -> dict:
    if offset < 0 or limit < 1:
        raise LocError("invalid_params", "offset must be >= 0 and limit >= 1")
    kind, rows, warns = read_any(path)
    return {"path": str(path), "kind": kind, "total": len(rows), "offset": offset,
            "rows": [r.to_dict() for r in rows[offset:offset + limit]], "warnings": warns}
