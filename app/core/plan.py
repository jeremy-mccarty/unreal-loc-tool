"""Plan every output path of a conversion run and flag conflicts. Used by convert.batch and reusable by the GUI."""
from pathlib import Path

from app.core.convert import output_path_for


def excluded_output_dir(folder, output_dir):
    """Resolved output_dir if it lies strictly inside folder (its files must never be scanned as inputs), else None."""
    if not output_dir:
        return None
    root, out = Path(folder).resolve(), Path(output_dir).resolve()
    return out if out != root and root in out.parents else None


def plan_outputs(entries, output_dir=None) -> list:
    """entries: dicts with "path" and "rel" (path relative to its scan root, "/" separated).
    -> one dict per entry, same order: {"input", "output", "error": None | {"code", "message"}}.
    Errors: output_collision when two inputs map to one output, or an output is itself an input of this plan."""
    output_dir = Path(output_dir).expanduser() if output_dir else None
    plan = []
    for e in entries:
        src = Path(e["path"])
        out_dir = Path(output_dir) / Path(e["rel"]).parent if output_dir else src.parent
        plan.append({"input": str(src), "output": str(output_path_for(src, out_dir)[0]), "error": None})
    inputs = {str(Path(p["input"]).resolve()) for p in plan}
    seen = set()
    for p in plan:
        key = str(Path(p["output"]).resolve())
        if key in inputs:
            p["error"] = {"code": "output_collision",
                          "message": f"would overwrite input {p['output']}; use output_dir or direction"}
        elif key in seen:
            p["error"] = {"code": "output_collision",
                          "message": f"another input also maps to {p['output']}; use output_dir or direction"}
        else:
            seen.add(key)
    return plan
