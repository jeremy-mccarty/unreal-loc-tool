"""Registry commands: thin wrappers over app.core. Every path param has ~ expanded."""
import threading
from contextlib import contextmanager
from pathlib import Path

from app.agent import registry
from app.agent.registry import command
from app.core import (convert_batch, convert_file, diff_preview, read_rows, scan_folder, validate_file)
from app.core.preview import preview_file

PATH = {"type": "string", "description": "File or folder path (~ is expanded)"}
OUT = {"type": "string", "description": "Output folder (default: beside the input)"}
OVERWRITE = {"type": "boolean", "description": "Replace existing output files (default false: an existing output fails with output_exists)"}
PROJECT = {"type": "string", "description": "Project name for the PO header (CSV to PO only; default 'Unreal Project')"}


_hooks = threading.local()


@contextmanager
def batch_progress(cb):
    """Make convert.batch (on this thread) call cb(i, total, result) after each file; cb returning False stops the run."""
    _hooks.progress = cb
    try:
        yield
    finally:
        _hooks.progress = None


def _p(path):
    if path is None:
        return None
    if not str(path).strip():
        raise registry.CommandError("invalid_params", "path must not be empty (omit the parameter for the default)")
    return str(Path(path).expanduser())


@command("convert.file", "Convert one .csv to .po or one .po to .csv (by extension); an existing output fails with "
         "output_exists unless overwrite is true.",
         {"input": PATH, "output_dir": OUT, "project_name": PROJECT, "overwrite": OVERWRITE}, ["input"])
def convert_file_cmd(input, output_dir=None, project_name="Unreal Project", overwrite=False):
    r = convert_file(_p(input), _p(output_dir), project_name, overwrite=overwrite)
    replaced = r.pop("replaced")
    if overwrite:
        r["replaced"] = [r["output"]] if replaced else []
    return r


@command("convert.batch", "Convert every .csv/.po in a folder; per-file failures are reported in the result, and files that would "
         "overwrite an input fail with output_collision, and existing outputs fail with output_exists unless overwrite is true "
         "(then the result lists `replaced`).",
         {"folder": PATH, "output_dir": {**OUT, "description": "Output folder; subfolders are mirrored (default: beside inputs)"},
          "recursive": {"type": "boolean", "description": "Descend into subfolders (default true)"},
          "direction": {"type": "string", "enum": ["auto", "csv_to_po", "po_to_csv"], "description": "auto converts both kinds (default)"},
          "targets": {"type": "array", "items": {"type": "string"}, "description": "Only these files (paths from scan.folder)"},
          "project_name": PROJECT, "overwrite": OVERWRITE}, ["folder"])
def convert_batch_cmd(folder, output_dir=None, recursive=True, direction="auto", targets=None, project_name="Unreal Project",
                      overwrite=False):
    return convert_batch(_p(folder), _p(output_dir), recursive, direction,
                         None if targets is None else [_p(t) for t in targets], project_name,
                         progress=getattr(_hooks, "progress", None), overwrite=overwrite)


@command("scan.folder", "List the .csv and .po files in a folder (read-only).",
         {"folder": PATH, "recursive": {"type": "boolean", "description": "Descend into subfolders (default true)"}},
         ["folder"], mutates=False)
def scan_folder_cmd(folder, recursive=True):
    return scan_folder(_p(folder), recursive)


@command("validate.file", "Check a .csv or .po for invalid or duplicate keys and untranslated rows (read-only).",
         {"path": PATH}, ["path"], mutates=False)
def validate_file_cmd(path):
    return validate_file(_p(path))


@command("diff.preview", "Show which rows a conversion would add, remove or change versus the existing output file (read-only).",
         {"input": PATH, "output_dir": OUT, "limit": {"type": "integer", "description": "Max keys listed per group (default 50)"}},
         ["input"], mutates=False)
def diff_preview_cmd(input, output_dir=None, limit=50):
    return diff_preview(_p(input), _p(output_dir), limit)


@command("file.rows", "Read rows of a .csv or .po with pagination (read-only).",
         {"path": PATH, "offset": {"type": "integer", "description": "First row (default 0)"},
          "limit": {"type": "integer", "description": "Max rows (default 100)"}}, ["path"], mutates=False)
def file_rows_cmd(path, offset=0, limit=100):
    return read_rows(_p(path), offset, limit)


@command("file.preview", "Read the raw text lines of a .csv or .po source file with paging (read-only; streams, so huge files are fine).",
         {"path": PATH, "start_line": {"type": "integer", "description": "First line, 1-based (default 1)"},
          "max_lines": {"type": "integer", "description": "Max lines returned (default 5000, hard cap 100000)"}}, ["path"], mutates=False)
def file_preview_cmd(path, start_line=1, max_lines=5000):
    return preview_file(_p(path), start_line, max_lines)


@command("commands.list", "List every command with its parameter schema (read-only).", mutates=False)
def commands_list():
    return {"commands": registry.describe()}


@command("app.quit", "Quit the running app (only available through a running `serve` process or the GUI).", needs_ctx=True)
def app_quit(ctx):
    ctx.quit()
    return {"quitting": True}
