import os

import pytest
from app.core.csv_io import write_csv
from app.core.model import Row
from app.core.po_io import write_po

ROWS = [Row("A", "k", "s", "t")]


@pytest.mark.parametrize("writer,name", [(lambda p: write_po(p, ROWS, "fr"), "a.po"), (lambda p: write_csv(p, ROWS), "a.csv")])
@pytest.mark.parametrize("fail_at", ["replace", "write"])
def test_failed_write_keeps_old_file_and_cleans_tmp(tmp_path, monkeypatch, writer, name, fail_at):
    p = tmp_path / name
    p.write_bytes(b"OLD GOOD CONTENT")
    if fail_at == "replace":
        def boom(*a, **k):
            raise OSError(28, "No space left")
        monkeypatch.setattr(os, "replace", boom)
    else:
        import app.core.atomic as atomic
        monkeypatch.setattr(atomic, "_write_tmp", lambda f, text, newline: (f.write(text[:3]), (_ for _ in ()).throw(OSError(27, "too big"))))
    with pytest.raises(OSError):
        writer(p)
    assert p.read_bytes() == b"OLD GOOD CONTENT"
    assert [x.name for x in tmp_path.iterdir()] == [name]


def test_success_replaces_and_leaves_no_tmp(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("old")
    write_csv(p, ROWS)
    assert p.read_text().startswith("Namespace,Key")
    assert [x.name for x in tmp_path.iterdir()] == ["a.csv"]
