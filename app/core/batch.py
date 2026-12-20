from pathlib import Path

from app.core.convert import convert_file
from app.core.errors import LocError
from app.core.plan import excluded_output_dir, plan_outputs
from app.core.scan import scan_folder


def convert_batch(folder, output_dir=None, recursive=True, direction="auto", targets=None,
                  project_name="Unreal Project", now=None, progress=None, overwrite=False) -> dict:
    folder = Path(folder).expanduser()
    output_dir = Path(output_dir).expanduser() if output_dir else None
    scan = scan_folder(folder, recursive, exclude=excluded_output_dir(folder, output_dir))
    items = scan["files"]
    if targets is not None:
        by_path = {str(Path(f["path"]).resolve()): f for f in items}
        picked = []
        for t in targets:
            f = by_path.get(str(Path(t).resolve()))
            if f is None:
                raise LocError("invalid_params", f"unknown target (not found by scan.folder): {t}")
            if f not in picked:
                picked.append(f)
        items = picked
    if direction == "csv_to_po":
        items = [f for f in items if f["kind"] == "csv"]
    elif direction == "po_to_csv":
        items = [f for f in items if f["kind"] == "po"]

    plan = plan_outputs(items, output_dir or None)
    results, converted, failed, replaced = [], 0, 0, []
    stopped = False
    for i, pl in enumerate(plan, 1):
        src, out = Path(pl["input"]), Path(pl["output"])
        res = {"input": pl["input"], "output": pl["output"]}
        if pl["error"]:
            res.update(ok=False, error=pl["error"])
        else:
            try:
                r = convert_file(src, out.parent, project_name, now, overwrite)
                res.update(ok=True, rows=r["rows"], warnings=r["warnings"])
                if r["replaced"]:
                    replaced.append(pl["output"])
            except LocError as exc:
                res.update(ok=False, error={"code": exc.code, "message": exc.message})
            except Exception as exc:  # noqa: BLE001
                res.update(ok=False, error={"code": "failed", "message": f"{type(exc).__name__}: {exc}"})
        if res["ok"]:
            converted += 1
        else:
            failed += 1
        results.append(res)
        if progress and progress(i, len(plan), res) is False:
            stopped = i < len(plan)
            break
    out = {"folder": str(folder), "converted": converted, "failed": failed, "files": results}
    if overwrite:
        out["replaced"] = replaced
    if stopped:
        out.update(stopped=True, skipped=len(plan) - len(results))
    return out
