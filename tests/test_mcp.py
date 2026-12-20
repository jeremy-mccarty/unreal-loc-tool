import json
import subprocess
import sys

from app.agent import mcp, registry
from tests.conftest import ROOT
from tests.fx import SAMPLES


def rpc(lines):
    """Send raw lines to `python -m app.cli mcp`, return parsed stdout lines."""
    r = subprocess.run([sys.executable, "-m", "app.cli", "mcp"], cwd=ROOT, input="\n".join(lines) + "\n",
                       capture_output=True, text=True, timeout=60)
    return [json.loads(x) for x in r.stdout.splitlines()]


def call(i, name, args):
    return json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}})


def test_session(tmp_path):
    csv = tmp_path / "s.csv"
    csv.write_text((SAMPLES / "sample.csv").read_text(encoding="utf-8"), encoding="utf-8")
    out = rpc([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
        call(4, "convert_file", {"input": str(csv)}),
        call(5, "convert_file", {"input": 5}),
        call(6, "nope_nope", {}),
        call(7, "app_quit", {}),
        json.dumps({"jsonrpc": "2.0", "id": 8, "method": "bogus"}),
        "garbage{",
        json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}),
    ])
    by = {o["id"]: o for o in out}
    assert out[0]["id"] == 1 and out[1]["id"] == 2  # no reply to the notification
    assert by[1]["result"]["protocolVersion"] == "2024-11-05" and by[1]["result"]["serverInfo"]["name"] == "unreal-loc-tool"
    tools = {t["name"]: t for t in by[3]["result"]["tools"]}
    want = {c["id"].replace(".", "_") for c in registry.describe() if not c["needs_ctx"]}
    assert set(tools) == want and "app_quit" not in tools
    assert all(t["inputSchema"]["additionalProperties"] is False for t in tools.values())
    assert tools["scan_folder"]["annotations"]["readOnlyHint"] is True
    assert tools["convert_file"]["annotations"]["readOnlyHint"] is False
    res = by[4]["result"]
    assert res["isError"] is False and json.loads(res["content"][0]["text"])["rows"] == 3
    assert (tmp_path / "s.po").is_file()
    assert by[5]["result"]["isError"] and json.loads(by[5]["result"]["content"][0]["text"])["code"] == "invalid_params"
    assert json.loads(by[6]["result"]["content"][0]["text"])["code"] == "unknown_command"
    assert json.loads(by[7]["result"]["content"][0]["text"])["code"] == "unknown_command"
    assert by[8]["error"]["code"] == -32601
    assert any(o["id"] is None and o["error"]["code"] == -32700 for o in out)
    assert by[9]["result"] == {}


def test_handle_in_process(tmp_path):
    b = mcp.Backend()
    assert mcp.handle({"method": "notifications/initialized"}, b) is None
    r = mcp.handle({"id": 1, "method": "tools/call", "params": {"name": "scan_folder", "arguments": {"folder": str(SAMPLES)}}}, b)
    assert json.loads(r["result"]["content"][0]["text"])["csv"] == 5
    r = mcp.handle({"id": 2, "method": "tools/call", "params": {"name": "scan_folder", "arguments": {}}}, b)
    assert r["result"]["isError"]


def test_connect_backend(tmp_path):
    f = tmp_path / "c.json"
    proc = subprocess.Popen([sys.executable, "-m", "app.cli", "serve", "--control-file", str(f)], cwd=ROOT,
                            stdout=subprocess.PIPE, text=True)
    try:
        proc.stdout.readline()
        ok, res = mcp.Backend(connect=True, control_file=str(f)).call("scan.folder", {"folder": str(SAMPLES)})
        assert ok and res["csv"] == 5
        ok, res = mcp.Backend(connect=True, control_file=str(f)).call("scan.folder", {})
        assert not ok and res["code"] == "invalid_params"
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    ok, res = mcp.Backend(connect=True, control_file=str(tmp_path / "none.json")).call("scan.folder", {})
    assert not ok and res["code"] == "no_app"


def test_malformed_requests_get_errors_and_server_survives():
    out = rpc([
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[1]}',
        '{"jsonrpc":"2.0","id":2,"method":"initialize","params":"x"}',
        '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":["a"]}}',
        '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"scan_folder","arguments":[1]}}',
        '{"jsonrpc":"2.0","id":5,"method":["x"]}',
        '{"jsonrpc":"2.0","id":6,"method":"ping"}',
    ])
    by_id = {o["id"]: o for o in out}
    assert [by_id[i]["error"]["code"] for i in (1, 2, 3)] == [-32602] * 3
    assert by_id[4]["result"]["isError"] is True
    assert "error" in by_id[5]
    assert by_id[6]["result"] == {}


def test_serve_catches_backend_crash():
    import io

    class Boom:
        def call(self, *a):
            raise KeyError("x")
    out = io.StringIO()
    req = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "scan_folder", "arguments": {"folder": "."}}})
    mcp.serve(Boom(), io.StringIO(req + "\n" + '{"jsonrpc":"2.0","id":8,"method":"ping"}\n'), out)
    resp = [json.loads(x) for x in out.getvalue().splitlines()]
    assert resp[0]["error"]["code"] == -32603 and resp[1]["result"] == {}
