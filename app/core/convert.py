import re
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


_SUFFIX = re.compile(r"_([a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)$")
_LANG_DIR = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")


def language_for(path) -> str:
    """PO `Language:` header for a CSV: the `_xx` stem suffix (Game_fr.csv), else the parent folder in Unreal's
    Localization/<Target>/<lang>/<Target>.csv layout (or a hyphenated tag like zh-Hans), else the file stem."""
    p = Path(path)
    m = _SUFFIX.search(p.stem)
    if m:
        return m.group(1)
    parent = p.parent.name
    if _LANG_DIR.fullmatch(parent) and ("-" in parent or p.parent.parent.name == p.stem):
        return parent
    return p.stem


def convert_file(input_path, output_dir=None, project_name="Unreal Project", now=None, overwrite=False, language=None) -> dict:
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
        write_po(out, rows, language or language_for(input_path), project_name, now)
    else:
        write_csv(out, rows)
    return {"input": str(input_path), "output": str(out), "direction": direction,
            "rows": len(rows), "replaced": replaced, "warnings": read_warns + warnings}
