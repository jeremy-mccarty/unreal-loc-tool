from pathlib import Path

from app.core.csv_io import write_csv
from app.core.errors import LocError
from app.core.files import kind_of, read_any
from app.core.po_io import write_po
from app.core.validate import row_issues


def output_path_for(input_path, output_dir=None):
    """-> (Path, direction)"""
    src = Path(input_path)
    kind = kind_of(src)
    base = Path(output_dir).expanduser() if output_dir else src.parent
    if kind == "csv":
        return base / f"{src.stem}.po", "csv_to_po"
    return base / f"{src.stem}.csv", "po_to_csv"


def convert_file(input_path, output_dir=None, project_name="Unreal Project", now=None, overwrite=False) -> dict:
    """overwrite=False: an existing output raises LocError output_exists. Result "replaced" is True if one was overwritten."""
    input_path = Path(input_path).expanduser()
    existing = output_path_for(input_path, output_dir)[0]
    if existing.exists() and not overwrite:
        raise LocError("output_exists", f"output exists: {existing}; pass overwrite to replace it")
    kind, rows, read_warns = read_any(input_path)
    errors, warnings = row_issues(rows)
    if errors:
        raise LocError(errors[0]["code"], errors[0]["message"])
    out, direction = output_path_for(input_path, output_dir)
    replaced = out.exists()
    if kind == "csv":
        write_po(out, rows, Path(input_path).stem, project_name, now)
    else:
        write_csv(out, rows)
    return {"input": str(input_path), "output": str(out), "direction": direction,
            "rows": len(rows), "replaced": replaced, "warnings": read_warns + warnings}
