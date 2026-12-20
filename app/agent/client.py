"""Find and talk to a running app's control channel (stdlib only)."""
import getpass
import itertools
import json
import os
import socket
import tempfile
from pathlib import Path

_ids = itertools.count(1)


class ControlTimeout(ConnectionError):
    """The app was reached but did not reply in time (the command may still be running). Not the same as unreachable."""
    code = "timeout"


def default_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    uid = os.getuid() if hasattr(os, "getuid") else getpass.getuser()
    base = Path(runtime) / "unreal-loc-tool" if runtime else Path(tempfile.gettempdir()) / f"unreal-loc-tool-{uid}"
    return base / "control.json"


def discover(path=None) -> dict:
    """-> {"host", "port", "token", "pid"} from the discovery file."""
    path = Path(path) if path else default_path()
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise ConnectionError(f"no running Unreal Localization Tool: {path} not found (start it with: python -m app.cli serve)") from None
    except ValueError as exc:
        raise ConnectionError(f"bad discovery file {path}: {exc}") from None


def call(cmd, params=None, conn=None, timeout=30) -> dict:
    """Send one command; returns the full reply ({"ok": ..., "result"|"error": ...}). `conn` = discover() result."""
    conn = conn or discover()
    req = {"id": next(_ids), "token": conn["token"], "cmd": cmd, "params": params or {}}
    try:
        s = socket.create_connection((conn["host"], conn["port"]), timeout=timeout)
    except OSError as exc:
        raise ConnectionError(f"cannot reach Unreal Localization Tool at {conn['host']}:{conn['port']}: {exc}") from None
    try:
        with s:
            s.sendall(json.dumps(req).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
    except TimeoutError:
        raise ControlTimeout(f"timed out after {timeout:g}s waiting for Unreal Localization Tool to answer {cmd}; "
                             "the command may still be running (raise --timeout)") from None
    except OSError as exc:
        raise ConnectionError(f"cannot reach Unreal Localization Tool at {conn['host']}:{conn['port']}: {exc}") from None
    if not buf:
        raise ConnectionError("Unreal Localization Tool closed the connection without a reply")
    return json.loads(buf)
