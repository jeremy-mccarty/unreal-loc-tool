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


# ---- review F13 / F14
def test_pure_commands_skip_dispatch_ctx_commands_use_it(tmp_path):
    seen = []

    def disp(fn):
        seen.append(1)
        return fn()
    c = Control(object(), str(tmp_path / "c.json"), dispatch=disp)
    try:
        r, _ = req(c, id=1, token=c.token, cmd="scan.folder", params={"folder": str(SAMPLES)})
        assert r["ok"] and seen == []
        r, _ = req(c, id=2, token=c.token, cmd="commands.list")
        assert r["ok"] and seen == []
        r, _ = req(c, id=3, token=c.token, cmd="app.quit")     # needs_ctx: goes through dispatch (ctx here has no quit)
        assert seen == [1] and not r["ok"]
    finally:
        c.close()


def _silent_server(tmp_path):
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(5)
    conn = {"host": "127.0.0.1", "port": srv.getsockname()[1], "token": "t", "pid": 1}
    f = tmp_path / "silent.json"; f.write_text(json.dumps(conn))
    return srv, conn, f


def test_client_timeout_is_distinct_from_unreachable(tmp_path):
    srv, conn, f = _silent_server(tmp_path)
    try:
        with pytest.raises(client.ControlTimeout) as ei:
            client.call("commands.list", conn=conn, timeout=0.3)
        assert "may still be running" in str(ei.value) and isinstance(ei.value, ConnectionError)
        r = run_cli("send", "commands.list", "--control-file", str(f), "--timeout", "0.3")
        err = json.loads(r.stderr)["error"]
        assert r.returncode == 1 and err["code"] == "timeout" and "may still be running" in err["message"]
    finally:
        srv.close()
    with pytest.raises(ConnectionError) as ei:
        client.call("commands.list", conn=conn, timeout=0.3)
    assert not isinstance(ei.value, client.ControlTimeout) and "cannot reach" in str(ei.value)
    r = run_cli("send", "commands.list", "--control-file", str(f), "--timeout", "0.3")
    assert json.loads(r.stderr)["error"]["code"] == "no_app"


# ---- review F15 / F18 / F19 / F20 / F21
def _read_all(s):
    buf = b""
    while not buf.endswith(b"\n"):
        try:
            chunk = s.recv(65536)
        except OSError:
            break
        if not chunk:
            break
        buf += chunk
    return buf


def test_preauth_line_cap(ctl, tmp_path):
    ctl.start()
    conn = client.discover(tmp_path / "c.json")
    with socket.create_connection((conn["host"], conn["port"]), timeout=10) as s:
        try:
            s.sendall(b"x" * (200 * 1024))
        except OSError:
            pass
        assert json.loads(_read_all(s))["error"]["code"] == "bad_request"
    # authenticated clients still get the big limit
    r = client.call("scan.folder", {"folder": str(SAMPLES), "pad": "x" * (200 * 1024)}, conn=conn)
    assert r["error"]["code"] == "invalid_params"


def test_preauth_timeout_and_connection_cap(tmp_path, monkeypatch):
    import app.agent.control as control
    monkeypatch.setattr(control, "PREAUTH_TIMEOUT", 0.4)
    monkeypatch.setattr(control, "MAX_CONNECTIONS", 3)
    c = Control(path=str(tmp_path / "c.json")).start()
    try:
        conn = client.discover(tmp_path / "c.json")
        idle = [socket.create_connection((conn["host"], conn["port"]), timeout=5) for _ in range(3)]
        time.sleep(0.15)
        extra = socket.create_connection((conn["host"], conn["port"]), timeout=5)
        assert json.loads(_read_all(extra))["error"]["code"] == "bad_request"   # too many connections
        extra.close()
        assert _read_all(idle[0]) == b""     # idle pre-auth connection is dropped after the timeout
        time.sleep(0.5)
        assert client.call("commands.list", conn=conn)["ok"]   # slots are free again
        for s in idle:
            s.close()
    finally:
        c.close()


def test_nested_json_gets_bad_request(ctl):
    r, close = ctl.handle(b"[" * 100000)
    assert r["error"]["code"] == "bad_request" and not close


def test_discovery_not_written_through_symlink(tmp_path):
    victim = tmp_path / "victim.txt"; victim.write_text("precious")
    p = tmp_path / "c.json"; p.symlink_to(victim)
    c = Control(path=str(p))
    try:
        assert victim.read_text() == "precious"
        assert not p.is_symlink() and json.loads(p.read_text())["token"] == c.token
    finally:
        c.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX-only: uid/mode check and SIGTERM semantics")
def test_default_dir_checked(tmp_path, monkeypatch):
    import tempfile
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    d = tmp_path / f"unreal-loc-tool-{os.getuid()}"
    d.mkdir(mode=0o755); d.chmod(0o755)
    with pytest.raises(PermissionError, match="0700"):
        Control()
    d.chmod(0o700)
    c = Control()
    try:
        assert os.path.dirname(c.path) == str(d)
    finally:
        c.close()
    d.rmdir() if not any(d.iterdir()) else None
    target = tmp_path / "elsewhere"; target.mkdir(mode=0o700)
    d.symlink_to(target)
    with pytest.raises(PermissionError, match="symlink"):
        Control()


def test_second_instance_refuses_and_does_not_clobber(tmp_path):
    p = str(tmp_path / "c.json")
    a = Control(path=p).start()
    try:
        with pytest.raises(FileExistsError, match="already running"):
            Control(path=p)
        assert json.loads(open(p).read())["token"] == a.token
    finally:
        a.close()
    assert not os.path.exists(p)


def test_close_leaves_foreign_discovery_file(tmp_path):
    p = tmp_path / "c.json"
    a = Control(path=str(p))
    p.write_text(json.dumps({"host": "127.0.0.1", "port": 1, "token": "other", "pid": 1}))
    a.close()
    assert p.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX-only: uid/mode check and SIGTERM semantics")
def test_serve_removes_discovery_file_on_sigterm(tmp_path):
    import signal
    f = tmp_path / "ctl" / "c.json"
    proc = subprocess.Popen([sys.executable, "-m", "app.cli", "serve", "--control-file", str(f)], cwd=ROOT,
                            stdout=subprocess.PIPE, text=True)
    try:
        proc.stdout.readline()
        assert f.exists()
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 0
        assert not f.exists()
    finally:
        if proc.poll() is None:
            proc.kill(); proc.wait()
