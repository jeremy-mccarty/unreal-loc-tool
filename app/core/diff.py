
from app.core.convert import output_path_for
from app.core.errors import LocError
from app.core.files import read_any
from app.core.validate import row_issues

_FIELDS = ("source", "translation", "location")


def diff_preview(input_path, output_dir=None, limit=50) -> dict:
    kind, rows, _ = read_any(input_path)
    errors, _w = row_issues(rows)
    if errors:
        raise LocError(errors[0]["code"], errors[0]["message"])
    out, _direction = output_path_for(input_path, output_dir)
    new = {r.ident(): r for r in rows}
    result = {"input": str(input_path), "output": str(out), "exists": out.is_file()}
    old = {}
    if result["exists"]:
        _, old_rows, _ = read_any(out)
        old = {r.ident(): r for r in old_rows}
    added = [k for k in new if k not in old]
    removed = [k for k in old if k not in new]
    changed, unchanged = [], 0
    for k, r in new.items():
        if k not in old:
            continue
        fields = [f for f in _FIELDS if getattr(r, f) != getattr(old[k], f)]
        if fields:
            changed.append({"key": k, "fields": fields})
        else:
            unchanged += 1
    result.update(added={"count": len(added), "keys": added[:limit]},
                  removed={"count": len(removed), "keys": removed[:limit]},
                  changed={"count": len(changed), "items": changed[:limit]},
                  unchanged=unchanged)
    return result
