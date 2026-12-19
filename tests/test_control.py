import json
import os
import socket
import subprocess
import sys
import time

import pytest

from app.agent import client
from app.agent.control import Control
from tests.conftest import ROOT, run_cli
from tests.fx import SAMPLES


@pytest.fixture
def ctl(tmp_path):
    c = Control(path=str(tmp_path / "c.json"))
    yield c
    try:
        c.close()
    except Exception:
        pass


def req(c, **kw):
    return c.handle(json.dumps(kw).encode())


def test_handle_auth_and_shapes(ctl):
    r, close = req(ctl, id=1, token="wrong", cmd="commands.list")
    assert r["error"]["code"] == "unauthorized" and close
    r, close = req(ctl, id=2, cmd="commands.list")
    assert r["error"]["code"] == "unauthorized" and close
    for r in (req(ctl, id=1, token="x", cmd="commands.list"), req(ctl, id=2, cmd="commands.list")):
        assert ctl.token not in json.dumps(r[0])
    r, close = ctl.handle(b"{nope")
    assert r["error"]["code"] == "bad_request" and not close
    r, close = ctl.handle(b"[1]")
    assert r["error"]["code"] == "bad_request" and not close
    r, close = req(ctl, id=3, token=ctl.token, cmd=5)
    assert r["error"]["code"] == "bad_request" and not close
    r, close = req(ctl, id="abc", token=ctl.token, cmd="scan.folder", params={"folder": str(SAMPLES)})
    assert r["ok"] and r["id"] == "abc" and r["result"]["csv"] == 5 and not close
    r, _ = req(ctl, id=4, token=ctl.token, cmd="nope.nope")
    assert r["error"]["code"] == "unknown_command"
    assert ctl.token not in json.dumps(r)


def test_discovery_file(ctl, tmp_path):
    p = tmp_path / "c.json"
    if os.name != "nt":
        assert (p.stat().st_mode & 0o777) == 0o600
    info = json.loads(p.read_text())
    assert info["host"] == "127.0.0.1" and info["token"] == ctl.token
    ctl.close()
    assert not p.exists()


def test_discovery_file_tightens_existing_mode(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("old")
    p.chmod(0o644)
    c = Control(path=str(p))
    try:
        if os.name != "nt":
            assert (p.stat().st_mode & 0o777) == 0o600
    finally:
        c.close()


def test_socket_roundtrip(ctl, tmp_path):
    ctl.start()
    conn = client.discover(tmp_path / "c.json")
    assert conn["host"] == "127.0.0.1"
    assert ctl.server.server_address[0] == "127.0.0.1"
    assert client.call("commands.list", conn=conn)["ok"]
    bad = dict(conn, token="tampered")
    assert client.call("commands.list", conn=bad)["error"]["code"] == "unauthorized"


def test_big_lines(ctl, tmp_path):
    ctl.start()
    conn = client.discover(tmp_path / "c.json")
    r = client.call("scan.folder", {"folder": str(SAMPLES), "pad": "x" * (2 * 1024 * 1024)}, conn=conn)
    assert r["error"]["code"] == "invalid_params"  # parsed fine (2 MiB), rejected by the registry
    with socket.create_connection((conn["host"], conn["port"]), timeout=30) as s:
        try:
            s.sendall(b"x" * (17 * 1024 * 1024))
        except OSError:
            pass  # server may close once it has read enough
        buf = b""
        while not buf.endswith(b"\n"):
            try:
                chunk = s.recv(65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
    assert json.loads(buf)["error"]["code"] == "bad_request"


def test_serve_process(tmp_path):
    f = tmp_path / "ctl" / "c.json"
    proc = subprocess.Popen([sys.executable, "-m", "app.cli", "serve", "--control-file", str(f)], cwd=ROOT,
                            stdout=subprocess.PIPE, text=True)
    try:
        line = json.loads(proc.stdout.readline())
        assert line["control_file"] == str(f) and f.exists()
        r = run_cli("send", "commands.list", "--control-file", str(f))
        assert r.returncode == 0 and json.loads(r.stdout)["ok"]
        r = run_cli("send", "app.quit", "--control-file", str(f))
        assert r.returncode == 0
        assert proc.wait(timeout=5) == 0
        assert not f.exists()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_send_no_app(tmp_path):
    r = run_cli("send", "commands.list", "--control-file", str(tmp_path / "none.json"))
    assert r.returncode == 1 and json.loads(r.stderr)["error"]["code"] == "no_app"
