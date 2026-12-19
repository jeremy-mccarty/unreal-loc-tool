from app.core.errors import LocError
from app.core.files import read_any
from app.core.model import has_unsafe_chars, issue


def row_issues(rows):
    """-> (errors, warnings); pure"""
    invalid, untranslated, dups = [], [], []
    seen, dup_seen = set(), set()
    for r in rows:
        ident = r.ident()
        bad = (r.key == "" or any(has_unsafe_chars(s) for s in (r.namespace, r.key, r.location))
               or "," in r.namespace)
        if bad:
            invalid.append(ident)
        if ident in seen and ident not in dup_seen:
            dup_seen.add(ident)
            dups.append(ident)
        seen.add(ident)
        if r.translation == "":
            untranslated.append(ident)
    errors, warnings = [], []
    if invalid:
        errors.append(issue("invalid_key", "empty key, control character or line break in namespace/key/location, or comma in namespace", invalid))
    if dups:
        errors.append(issue("duplicate_key", "duplicate Namespace,Key pairs", dups))
    if untranslated:
        warnings.append(issue("untranslated", "rows with empty translation", untranslated))
    return errors, warnings


def validate_file(path) -> dict:
    from app.core.files import kind_of
    kind = kind_of(path)
    try:
        _, rows, read_warns = read_any(path)
    except LocError as exc:
        if exc.code != "bad_format":
            raise
        return {"path": str(path), "kind": kind, "ok": False, "rows": 0,
                "errors": [issue("bad_format", exc.message)], "warnings": []}
    errors, warnings = row_issues(rows)
    return {"path": str(path), "kind": kind, "ok": not errors, "rows": len(rows),
            "errors": errors, "warnings": read_warns + warnings}
