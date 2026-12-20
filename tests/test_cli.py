import json

from tests.conftest import run_cli
from tests.fx import SAMPLES

CSV = str(SAMPLES / "sample.csv")


def out(r):
    return json.loads(r.stdout)


def err(r):
    return json.loads(r.stderr)["error"]


def test_list():
    r = run_cli("list")
    assert r.returncode == 0
    rows = out(r)
    assert {"id", "title", "doc"} == set(rows[0])
    full = out(run_cli("list", "--json"))
    assert full[0]["params"]["type"] == "object"


def test_run_scan():
    r = run_cli("run", "scan.folder", "--params", json.dumps({"folder": str(SAMPLES)}))
    assert r.returncode == 0 and out(r)["csv"] == 5


def test_run_convert_and_stdin(tmp_path):
    r = run_cli("run", "convert.file", "--params", json.dumps({"input": CSV, "output_dir": str(tmp_path)}))
    assert r.returncode == 0 and (tmp_path / "sample.po").is_file()
    r = run_cli("run", "convert.file", "--params", "-", stdin=json.dumps({"input": CSV, "output_dir": str(tmp_path / "s")}))
    assert r.returncode == 0 and (tmp_path / "s" / "sample.po").is_file()


def test_errors(tmp_path):
    r = run_cli("run", "scan.folder", "--params", "{bad")
    assert r.returncode == 1 and r.stdout == "" and err(r)["code"] == "bad_request"
    r = run_cli("run", "nope.nope")
    assert r.returncode == 1 and err(r)["code"] == "unknown_command"
    r = run_cli("run", "convert.file", "--params", json.dumps({"input": str(tmp_path / "missing.csv")}))
    assert r.returncode == 1 and r.stdout == "" and err(r)["code"] == "not_found"
    r = run_cli("run", "scan.folder", "--params", "[1]")
    assert r.returncode == 1 and err(r)["code"] == "bad_request"
    assert run_cli("bogus").returncode == 2


def test_batch_failed_exit_1(samples_copy, tmp_path):
    (samples_copy / "bad.csv").write_text("Foo,Bar\n1,2\n")
    r = run_cli("run", "convert.batch", "--params", json.dumps({"folder": str(samples_copy), "output_dir": str(tmp_path / "o")}))
    assert r.returncode == 1 and out(r)["failed"] == 1 and out(r)["converted"] == 8


def test_batch_actions(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(json.dumps([{"cmd": "scan.folder", "params": {"folder": str(SAMPLES)}}, {"cmd": "nope.nope"},
                             {"cmd": "commands.list"}]))
    r = run_cli("batch", "--actions", str(f))
    res = out(r)
    assert r.returncode == 1 and [x["ok"] for x in res] == [True, False]
    assert res[0]["result"]["csv"] == 5 and res[1]["error"]["code"] == "unknown_command"
    r = run_cli("batch", "--actions", str(f), "--keep-going")
    assert r.returncode == 1 and [x["ok"] for x in out(r)] == [True, False, True]


def test_convert_verb(samples_copy, tmp_path):
    r = run_cli("convert", CSV, "--out-dir", str(tmp_path / "f"))
    assert r.returncode == 0 and out(r)["direction"] == "csv_to_po" and (tmp_path / "f" / "sample.po").is_file()
    r = run_cli("convert", str(samples_copy), "--out-dir", str(tmp_path / "d"))
    assert r.returncode == 0 and out(r)["converted"] == 8


def test_convert_overwrite_flag(tmp_path):
    assert run_cli("convert", CSV, "--out-dir", str(tmp_path)).returncode == 0
    r = run_cli("convert", CSV, "--out-dir", str(tmp_path))
    assert r.returncode == 1 and err(r)["code"] == "output_exists"
    r = run_cli("convert", CSV, "--out-dir", str(tmp_path), "--overwrite")
    assert r.returncode == 0 and out(r)["replaced"] == [str(tmp_path / "sample.po")]
