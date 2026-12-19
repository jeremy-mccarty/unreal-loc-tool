from pathlib import Path

from app.core.errors import LocError


def scan_folder(folder, recursive=True, exclude=None) -> dict:
    """exclude: a folder whose files are left out of the result."""
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise LocError("not_found", f"folder not found: {folder}")
    skip = Path(exclude).resolve() if exclude else None
    files = []
    it = root.rglob("*") if recursive else root.glob("*")
    for p in it:
        if not p.is_file():
            continue
        if skip and skip in p.resolve().parents:
            continue
        rel_parts = p.relative_to(root).parts
        if any(part.startswith(".") for part in rel_parts[:-1]):
            continue
        suffix = p.suffix.lower()
        if suffix not in (".csv", ".po"):
            continue
        files.append({"path": str(p), "rel": "/".join(rel_parts), "kind": suffix[1:],
                      "language": p.stem, "size": p.stat().st_size})
    files.sort(key=lambda f: f["rel"])
    return {"folder": str(folder), "csv": sum(f["kind"] == "csv" for f in files),
            "po": sum(f["kind"] == "po" for f in files), "files": files}
