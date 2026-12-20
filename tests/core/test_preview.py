import json

import pytest

from app.agent import registry
from app.agent.registry import CommandError
from tests.conftest import run_cli


def run(path, **kw):
    return registry.run("file.preview", {"path": str(path), **kw})


def code(**params):
    with pytest.raises(CommandError) as e:
        registry.run("file.preview", params)
    return e.value.code


def write(tmp_path, data, name="a.csv"):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_basic_lf(tmp_path):
    r = run(write(tmp_path, b"a,b\n1,2\n"))
    assert r["lines"] == ["a,b", "1,2"] and r["total_lines"] == 2 and r["line_ending"] == "lf"
    assert r["encoding"] == "utf-8" and r["replaced"] is False and r["truncated"] is False
    assert r["start_line"] == 1 and r["size"] == 8
    json.dumps(r)


def test_no_trailing_newline_and_none(tmp_path):
    r = run(write(tmp_path, b"abc"))
    assert r["lines"] == ["abc"] and r["total_lines"] == 1 and r["line_ending"] == "none"


def test_bom(tmp_path):
    r = run(write(tmp_path, b"\xef\xbb\xbfk,v\r\n"))
    assert r["encoding"] == "utf-8-sig" and r["lines"] == ["k,v"] and r["line_ending"] == "crlf"


def test_mixed(tmp_path):
    r = run(write(tmp_path, b"a\r\nb\nc\r\n"))
    assert r["line_ending"] == "mixed" and r["lines"] == ["a", "b", "c"]


def test_invalid_utf8(tmp_path):
    r = run(write(tmp_path, b"ok\n\xff\xfe bad\n"))
    assert r["replaced"] is True and "\ufffd" in r["lines"][1]


def test_empty(tmp_path):
    r = run(write(tmp_path, b""))
    assert r["lines"] == [] and r["total_lines"] == 0 and r["line_ending"] == "none" and r["truncated"] is False


def test_truncation_and_paging(tmp_path):
    p = write(tmp_path, "".join(f"l{i}\n" for i in range(1, 11)).encode())
    r = run(p, max_lines=4)
    assert r["lines"] == ["l1", "l2", "l3", "l4"] and r["truncated"] is True and r["total_lines"] == 10
    r = run(p, start_line=5, max_lines=4)
    assert r["lines"][0] == "l5" and r["start_line"] == 5 and r["truncated"] is True
    r = run(p, start_line=9, max_lines=4)
    assert r["lines"] == ["l9", "l10"] and r["truncated"] is False
    r = run(p, start_line=50)
    assert r["lines"] == [] and r["total_lines"] == 10


def test_bad_params(tmp_path):
    p = write(tmp_path, b"x\n")
    assert code(path="") == "invalid_params"
    assert code(path=str(tmp_path)) == "invalid_params"      # directory
    assert code(path=str(p), start_line=0) == "invalid_params"
    assert code(path=str(p), max_lines=0) == "invalid_params"
    assert code(path=str(p), max_lines=100001) == "invalid_params"
    assert code(path=str(p), max_lines="3") == "invalid_params"


def test_not_found(tmp_path):
    assert code(path=str(tmp_path / "nope.csv")) == "not_found"


def test_tilde(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    write(tmp_path, b"hi\n", "t.po")
    assert run("~/t.po")["lines"] == ["hi"]


def test_listed_in_cli():
    r = run_cli("list")
    assert r.returncode == 0 and "file.preview" in r.stdout


def test_cli_run(tmp_path):
    p = write(tmp_path, b"a\nb\n")
    r = run_cli("run", "file.preview", "--params", json.dumps({"path": str(p)}))
    assert json.loads(r.stdout)["lines"] == ["a", "b"], (r.stdout, r.stderr)


def test_in_mcp_tools():
    from app.agent import mcp
    assert any("file.preview" in t["name"] or "file_preview" in t["name"] for t in mcp.tools())
