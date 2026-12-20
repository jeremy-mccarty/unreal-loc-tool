"""Legacy function API (csv_to_po, po_to_csv, batch_convert*); kept for existing scripts and tests."""
import os

from app import core
from app.core import LocError, convert_batch, read_po, write_csv
from app.core.escape import po_escape
from app.core.validate import row_issues

SUPPORTED_BATCH_EXTENSIONS = (".csv", ".po")

escape_po = po_escape


def detect_language_from_filename(filename):
    name = os.path.basename(filename)
    return os.path.splitext(name)[0]


def build_batch_output_path(input_path, output_dir):
    if not output_dir:
        return None

    os.makedirs(output_dir, exist_ok=True)
    base_name, extension = os.path.splitext(os.path.basename(input_path))

    if extension == ".csv":
        return output_dir
    if extension == ".po":
        return os.path.join(output_dir, f"{base_name}.csv")

    raise ValueError(f"Unsupported file type for batch conversion: {input_path}")


def csv_to_po(csv_path: str, output_dir: str | None = None, project_name: str = "Unreal Project") -> str:
    try:
        output = core.convert_file(csv_path, output_dir, project_name, overwrite=True)["output"]
    except LocError as exc:
        raise ValueError(exc.message) from exc
    result = f"Generated {output}"
    print(result)
    return result


def po_to_csv(po_path: str, output_path: str | None = None) -> str:
    try:
        if output_path:
            rows = read_po(po_path)[0]
            errors, _ = row_issues(rows)      # same checks as convert_file: no duplicate/invalid keys written
            if errors:
                raise LocError(errors[0]["code"], errors[0]["message"])
            write_csv(output_path, rows)
            output = output_path
        else:
            output = core.convert_file(po_path, overwrite=True)["output"]
    except LocError as exc:
        raise ValueError(exc.message) from exc
    result = f"Generated {output}"
    print(result)
    return result


def _batch(folder_path, output_dir, recursive, targets=None):
    try:
        r = convert_batch(folder_path, output_dir=output_dir or None, recursive=recursive, targets=targets,
                          overwrite=True)
    except LocError as exc:
        raise ValueError(exc.message) from exc
    bad = [f for f in r["files"] if not f["ok"]]
    if bad:
        raise ValueError(bad[0]["error"]["message"])
    return summarize_batch_results([f"Generated {f['output']}" for f in r["files"]])


def batch_convert(folder_path, output_dir=None):
    return _batch(folder_path, output_dir, recursive=False)


def batch_convert_recursive(folder_path, targets=None, output_dir=None):
    return _batch(folder_path, output_dir, recursive=True, targets=targets)


def summarize_batch_results(results):
    n = len(results)
    if n == 0:
        result = "Batch convert failed"
    else:
        result = f"Batch convert successful for {n} files:\n"
        result += "\n".join(results) + "\n"

    print(result)
    return result
