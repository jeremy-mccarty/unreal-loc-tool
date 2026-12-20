import json
import re
import shutil

import pytest

from app.agent import registry
from app.agent.registry import CommandError
from tests.fx import SAMPLES

IDS = {"convert.file", "convert.batch", "scan.folder", "validate.file", "diff.preview", "file.rows", "file.preview", "commands.list", "app.quit"}


def run(*a, **k):
    out = registry.run(*a, **k)
    json.dumps(out)
    return out


def code(*a, **k):
    with pytest.raises(CommandError) as e:
        registry.run(*a, **k)
    return e.value.code


def test_all_ids_and_docs():
    d = {c["id"]: c for c in registry.describe()}
    assert IDS <= set(d)
    assert d["app.quit"]["needs_ctx"] and not d["scan.folder"]["mutates"]
    assert all(d[i]["doc"] for i in IDS)
    assert {c["id"] for c in run("commands.list")["commands"]} == set(d)


def test_convert_file(tmp_path):
    r = run("convert.file", {"input": str(SAMPLES / "sample.csv"), "output_dir": str(tmp_path)})
    assert set(r) == {"input", "output", "direction", "rows", "warnings"}
    assert r["direction"] == "csv_to_po" and r["rows"] == 3 and (tmp_path / "sample.po").is_file()
    assert code("convert.file", {"input": str(tmp_path / "x.txt")}) == "invalid_params"
    assert code("convert.file", {"input": str(tmp_path / "x.csv")}) == "not_found"


def test_scan_validate_rows_diff(samples_copy, tmp_path):
    r = run("scan.folder", {"folder": str(samples_copy)})
    assert (r["csv"], r["po"]) == (5, 3) and set(r["files"][0]) == {"path", "rel", "kind", "language", "size"}
    assert code("scan.folder", {"folder": str(tmp_path / "nope")}) == "not_found"
    csv = str(samples_copy / "sample.csv")
    v = run("validate.file", {"path": csv})
    assert v["ok"] and set(v) == {"path", "kind", "ok", "rows", "errors", "warnings"}
    rows = run("file.rows", {"path": csv, "limit": 2})
    assert rows["total"] == 3 and len(rows["rows"]) == 2 and set(rows["rows"][0]) == {"namespace", "key", "source", "translation", "location"}
    d = run("diff.preview", {"input": csv, "output_dir": str(tmp_path)})
    assert not d["exists"] and d["added"]["count"] == 3
    assert set(d) == {"input", "output", "exists", "added", "removed", "changed", "unchanged"}


def test_batch(samples_copy, tmp_path):
    r = run("convert.batch", {"folder": str(samples_copy), "output_dir": str(tmp_path / "o")})
    assert r["converted"] == 8 and r["failed"] == 0 and len(r["files"]) == 8
    assert code("convert.batch", {"folder": str(samples_copy), "recursive": "yes"}) == "invalid_params"
    assert code("convert.batch", {"folder": str(samples_copy), "targets": [1]}) == "invalid_params"
    assert code("convert.batch", {"folder": str(samples_copy), "direction": "x"}) == "invalid_params"


def test_quit_without_ctx():
    assert code("app.quit") == "failed"

    class C:
        quit = lambda self: None  # noqa: E731
    assert run("app.quit", ctx=C()) == {"quitting": True}


def test_tilde_expansion(monkeypatch, tmp_path):
    shutil.copy(SAMPLES / "sample.csv", tmp_path / "x.csv")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    r = run("convert.file", {"input": "~/x.csv", "output_dir": "~/out"})
    assert (tmp_path / "out" / "x.po").is_file() and not re.search("~", r["output"])


def test_batch_progress_hook(samples_copy, tmp_path):
    from app.agent.commands import batch_progress
    seen = []
    with batch_progress(lambda i, n, r: seen.append(i)):
        registry.run("convert.batch", {"folder": str(samples_copy), "output_dir": str(tmp_path / "o")})
    assert seen == list(range(1, 9))
    registry.run("convert.batch", {"folder": str(samples_copy), "output_dir": str(tmp_path / "o2")})
    assert seen == list(range(1, 9))


def test_tilde_expanded_in_output_dir_and_core(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    src = tmp_path / "a.csv"
    src.write_text("Namespace,Key,Source,Translation\nA,k,s,t\n", encoding="utf-8")
    r = run("convert.file", {"input": str(src), "output_dir": "~/o"})
    assert r["output"] == str(tmp_path / "home" / "o" / "a.po")
    from app.core import convert_batch, convert_file, plan_outputs
    from app.core.convert import output_path_for
    assert output_path_for(src, "~/p")[0] == tmp_path / "home" / "p" / "a.po"
    assert convert_file(src, "~/q")["output"] == str(tmp_path / "home" / "q" / "a.po")
    assert convert_batch(tmp_path, "~/r")["files"][0]["output"].startswith(str(tmp_path / "home" / "r"))
    assert plan_outputs([{"path": str(src), "rel": "a.csv"}], "~/s")[0]["output"] == str(tmp_path / "home" / "s" / "a.po")


@pytest.mark.parametrize("cmd,params", [
    ("convert.file", {"input": ""}), ("convert.file", {"input": "x.csv", "output_dir": ""}),
    ("convert.batch", {"folder": ""}), ("convert.batch", {"folder": ".", "output_dir": ""}),
    ("convert.batch", {"folder": ".", "targets": [""]}), ("scan.folder", {"folder": ""}),
    ("validate.file", {"path": ""}), ("file.rows", {"path": "  "}), ("diff.preview", {"input": "x.csv", "output_dir": ""}),
])
def test_empty_path_is_invalid_params(cmd, params, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert code(cmd, params) == "invalid_params"
    assert list(tmp_path.iterdir()) == []


CSV_TXT = "Namespace,Key,Source,Translation\nA,k,s,t\n"


def test_convert_file_overwrite_flag(tmp_path):
    src = tmp_path / "a.csv"
    src.write_text(CSV_TXT, encoding="utf-8")
    po = tmp_path / "a.po"
    po.write_text("HAND EDITED")
    assert code("convert.file", {"input": str(src)}) == "output_exists"
    assert po.read_text() == "HAND EDITED"
    r = run("convert.file", {"input": str(src), "overwrite": True})
    assert r["replaced"] == [str(po)] and po.read_text().startswith("msgid")
    po.unlink()
    r = run("convert.file", {"input": str(src), "overwrite": True})
    assert r["replaced"] == []
    assert "replaced" not in run("convert.file", {"input": str(src), "output_dir": str(tmp_path / "o")})


def test_convert_batch_overwrite_flag(tmp_path):
    (tmp_path / "a.csv").write_text(CSV_TXT, encoding="utf-8")
    (tmp_path / "b.csv").write_text(CSV_TXT, encoding="utf-8")
    (tmp_path / "a.po").write_text("HAND EDITED")
    r = run("convert.batch", {"folder": str(tmp_path), "direction": "csv_to_po"})
    assert (r["converted"], r["failed"]) == (1, 1)
    bad = [f for f in r["files"] if not f["ok"]][0]
    assert bad["error"]["code"] == "output_exists" and (tmp_path / "a.po").read_text() == "HAND EDITED"
    assert "replaced" not in r
    (tmp_path / "b.po").unlink()
    r = run("convert.batch", {"folder": str(tmp_path), "direction": "csv_to_po", "overwrite": True})
    assert (r["converted"], r["failed"]) == (2, 0) and r["replaced"] == [str(tmp_path / "a.po")]


def test_overwrite_schema():
    d = {c["id"]: c for c in registry.describe()}
    for i in ("convert.file", "convert.batch"):
        assert d[i]["params"]["properties"]["overwrite"]["type"] == "boolean"
