from pathlib import Path

from app.core.convert import convert_file, output_path_for
from app.core.errors import LocError
from app.core.scan import scan_folder


def convert_batch(folder, output_dir=None, recursive=True, direction="auto", targets=None,
                  project_name="Unreal Project", now=None, progress=None) -> dict:
    scan = scan_folder(folder, recursive)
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

    plan = []
    for f in items:
        src = Path(f["path"])
        if output_dir:
            out_dir = Path(output_dir) / Path(f["rel"]).parent
        else:
            out_dir = src.parent
        plan.append((src, output_path_for(src, out_dir)[0]))

    inputs = {str(s.resolve()) for s, _ in plan}
    planned_out = set()
    results, converted, failed = [], 0, 0
    stopped = False
    for i, (src, out) in enumerate(plan, 1):
        res = {"input": str(src), "output": str(out)}
        key = str(out.resolve())
        if key in inputs or key in planned_out:
            res.update(ok=False, error={"code": "output_collision",
                       "message": f"would overwrite {out}; use output_dir or direction"})
        else:
            planned_out.add(key)
            try:
                r = convert_file(src, out.parent, project_name, now)
                res.update(ok=True, rows=r["rows"], warnings=r["warnings"])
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
    if stopped:
        out.update(stopped=True, skipped=len(plan) - len(results))
    return out
