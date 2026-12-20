"""Read-only text preview of a source file: streamed, paged, never loads the whole file."""
import os
from pathlib import Path

from app.core.errors import LocError

MAX_LINES_CAP = 100000
BOM = b"\xef\xbb\xbf"


def preview_file(path, start_line=1, max_lines=5000) -> dict:
    if not str(path).strip():
        raise LocError("invalid_params", "path must not be empty")
    if not isinstance(start_line, int) or isinstance(start_line, bool) or start_line < 1:
        raise LocError("invalid_params", "start_line must be an integer >= 1")
    if not isinstance(max_lines, int) or isinstance(max_lines, bool) or not 1 <= max_lines <= MAX_LINES_CAP:
        raise LocError("invalid_params", f"max_lines must be an integer from 1 to {MAX_LINES_CAP}")
    p = Path(path)
    if p.is_dir():
        raise LocError("invalid_params", f"{p} is a folder, not a file")
    if not p.exists():
        raise LocError("not_found", f"file not found: {p}")
    end = start_line + max_lines          # exclusive
    lines, total, lf, crlf, replaced = [], 0, 0, 0, False
    try:
        with open(p, "rb") as f:
            bom = f.read(3) == BOM
            if not bom:
                f.seek(0)
            for raw in f:                  # streams; a line is split on b"\n" only
                total += 1
                if raw.endswith(b"\n"):
                    if raw.endswith(b"\r\n"):
                        crlf += 1
                        raw = raw[:-2]
                    else:
                        lf += 1
                        raw = raw[:-1]
                if start_line <= total < end:
                    try:
                        lines.append(raw.decode("utf-8"))
                    except UnicodeDecodeError:
                        replaced = True
                        lines.append(raw.decode("utf-8", errors="replace"))
            size = os.fstat(f.fileno()).st_size
    except OSError as exc:
        raise LocError("failed", f"could not read {p}: {exc.strerror or exc}") from exc
    ending = "none" if not (lf or crlf) else "mixed" if lf and crlf else "crlf" if crlf else "lf"
    return {"path": str(p), "size": size, "encoding": "utf-8-sig" if bom else "utf-8", "line_ending": ending,
            "total_lines": total, "start_line": start_line, "truncated": total >= end, "lines": lines, "replaced": replaced}
