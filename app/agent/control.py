"""Authenticated loopback control channel (stdlib). Protocol identical to blueprint-viewer: newline-delimited JSON over TCP on 127.0.0.1.
request {"id","token","cmd","params"} -> {"id","ok":true,"result"} | {"id","ok":false,"error":{"code","message"}}. Everything is a registry command."""
import hmac
import json
import os
import secrets
import socketserver
import threading

from app.agent import registry
from app.agent.client import default_path

MAX_LINE = 16 * 1024 * 1024


def _error(rid, code, message):
    return {"id": rid, "ok": False, "error": {"code": code, "message": message}}


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = True, True


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        ctl = self.server.control
        while True:
            line = self.rfile.readline(MAX_LINE + 1)
            if not line:
                return
            if len(line) > MAX_LINE:
                self._send(_error(None, "bad_request", "request line exceeds 16 MiB"))
                return
            if not line.strip():
                continue
            reply, close = ctl.handle(line)
            self._send(reply)
            if close:
                return

    def _send(self, reply):
        self.wfile.write(json.dumps(reply, default=str).encode() + b"\n")
        self.wfile.flush()


class Control:
    def __init__(self, ctx=None, path=None, dispatch=None):
        """dispatch(fn) runs fn on the right thread (phase 3 GUI passes a Qt main-thread marshaller); default: call directly."""
        self.ctx, self.dispatch, self.token = ctx, dispatch or (lambda fn: fn()), secrets.token_urlsafe(24)
        self.server = _Server(("127.0.0.1", 0), _Handler)
        self.server.control = self
        self._started = False
        self.path = self._write_discovery(path)

    def _write_discovery(self, path):
        path = os.path.abspath(path) if path else str(default_path())
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        info = {"host": "127.0.0.1", "port": self.server.server_address[1], "token": self.token, "pid": os.getpid()}
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)  # before the token is written, even if the file already existed
        with os.fdopen(fd, "w") as f:
            json.dump(info, f)
        os.chmod(path, 0o600)
        return path

    def start(self):
        self._started = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def close(self):
        if self._started:  # shutdown() blocks forever if serve_forever never ran
            self.server.shutdown()
        self.server.server_close()
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass

    def handle(self, raw) -> tuple:
        """-> (reply, close_connection)"""
        try:
            req = json.loads(raw)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
        except ValueError as exc:
            return _error(None, "bad_request", f"malformed request: {exc}"), False
        rid = req.get("id")
        token = req.get("token")
        if not isinstance(token, str) or not hmac.compare_digest(token.encode(), self.token.encode()):
            return _error(rid, "unauthorized", "missing or wrong token"), True
        cmd = req.get("cmd")
        if not isinstance(cmd, str):
            return _error(rid, "bad_request", "'cmd' must be a string"), False
        try:
            run = lambda: registry.run(cmd, req.get("params"), self.ctx)  # noqa: E731
            registry.load_all()
            spec = registry.REGISTRY.get(cmd)
            # only commands that touch the app (ui.*, app.quit) need the GUI thread; pure core work runs on this handler thread
            result = self.dispatch(run) if spec is not None and spec.needs_ctx else run()
            return {"id": rid, "ok": True, "result": result}, False
        except registry.CommandError as exc:
            return _error(rid, exc.code, exc.message), False
