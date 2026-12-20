"""Authenticated loopback control channel (stdlib). Protocol identical to blueprint-viewer: newline-delimited JSON over TCP on 127.0.0.1.
request {"id","token","cmd","params"} -> {"id","ok":true,"result"} | {"id","ok":false,"error":{"code","message"}}. Everything is a registry command."""
import hmac
import json
import os
import re
import secrets
import socket
import socketserver
import stat
import threading

from app.agent import registry
from app.agent.client import default_path

MAX_LINE = 16 * 1024 * 1024
MAX_PREAUTH_LINE = 64 * 1024     # until a request carries the right token
PREAUTH_TIMEOUT = 10             # seconds an unauthenticated connection may sit idle
MAX_CONNECTIONS = 64


def _error(rid, code, message):
    return {"id": rid, "ok": False, "error": {"code": code, "message": message}}


def _check_private_dir(directory):
    """The default discovery directory must be a real directory we own with mode 0700 (it may have been pre-created by someone else)."""
    if not hasattr(os, "getuid"):
        return
    st = os.lstat(directory)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise PermissionError(f"{directory} is a symlink or not a directory; refusing to use it for the control file")
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
        raise PermissionError(f"{directory} must be owned by you with mode 0700 (found uid {st.st_uid}, mode {stat.S_IMODE(st.st_mode):o}); "
                              "fix it or pass --control-file")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = True, True
    active = 0
    lock = threading.Lock()


class _Handler(socketserver.StreamRequestHandler):
    def setup(self):
        super().setup()
        with self.server.lock:
            self.server.active += 1
            self.too_many = self.server.active > MAX_CONNECTIONS

    def finish(self):
        with self.server.lock:
            self.server.active -= 1
        try:
            super().finish()
        except OSError:
            pass

    def handle(self):
        ctl = self.server.control
        if self.too_many:
            self._send(_error(None, "bad_request", f"too many connections (max {MAX_CONNECTIONS})"))
            return
        authed = False
        while True:
            self.request.settimeout(None if authed else PREAUTH_TIMEOUT)
            cap = MAX_LINE if authed else MAX_PREAUTH_LINE
            try:
                line = self.rfile.readline(cap + 1)
            except OSError:     # includes the pre-auth timeout: drop the connection
                return
            if not line:
                return
            if len(line) > cap and not authed and cap < MAX_LINE and self._token_in_prefix(ctl, line):
                authed = True       # big first request from a client that proves the token up front: allow the large cap
                rest = self.rfile.readline(MAX_LINE + 1 - len(line))
                line, cap = line + rest, MAX_LINE
            if len(line) > cap:
                self._send(_error(None, "bad_request", f"request line exceeds {cap // 1024} KiB" + ("" if authed else " before authentication")))
                return
            if not line.strip():
                continue
            reply, close, ok = ctl._handle(line)
            authed = authed or ok
            self._send(reply)
            if close:
                return

    @staticmethod
    def _token_in_prefix(ctl, line) -> bool:
        m = re.search(rb'"token"\s*:\s*"([A-Za-z0-9_-]{1,128})"', line[:512])
        return bool(m) and hmac.compare_digest(m.group(1), ctl.token.encode())

    def _send(self, reply):
        try:
            self.wfile.write(json.dumps(reply, default=str).encode() + b"\n")
            self.wfile.flush()
        except OSError:
            pass


class Control:
    def __init__(self, ctx=None, path=None, dispatch=None):
        """dispatch(fn) runs fn on the right thread (phase 3 GUI passes a Qt main-thread marshaller); default: call directly."""
        self.ctx, self.dispatch, self.token = ctx, dispatch or (lambda fn: fn()), secrets.token_urlsafe(24)
        self.server = _Server(("127.0.0.1", 0), _Handler)
        self.server.control = self
        self._started = False
        self.path = self._write_discovery(path)

    def _write_discovery(self, path):
        explicit = bool(path)
        path = os.path.abspath(path) if path else str(default_path())
        directory = os.path.dirname(path)
        os.makedirs(directory, mode=0o700, exist_ok=True)
        if not explicit:
            _check_private_dir(directory)
        self._refuse_if_running(path)
        self.pid = os.getpid()
        info = {"host": "127.0.0.1", "port": self.server.server_address[1], "token": self.token, "pid": self.pid}
        tmp = f"{path}.{self.pid}.{secrets.token_hex(4)}.tmp"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(tmp, flags, 0o600)         # never follows a planted symlink; the token is only ever in a 0600 file
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(info, f)
            os.replace(tmp, path)               # replaces a symlink at `path`, never writes through it
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return path

    def _refuse_if_running(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            host, port = old["host"], int(old["port"])
        except (OSError, ValueError, KeyError, TypeError):
            return      # missing or stale/garbage file: take it over
        try:
            socket.create_connection((host, port), timeout=0.5).close()
        except OSError:
            return      # nobody answers: stale file from a crashed instance
        raise FileExistsError(f"another Unreal Localization Tool is already running (pid {old.get('pid')}, {path}); "
                              "stop it or pass --control-file with a different path")

    def start(self):
        self._started = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def close(self):
        if self._started:  # shutdown() blocks forever if serve_forever never ran
            self.server.shutdown()
        self.server.server_close()
        try:   # only remove our own file: a second instance (or a restart) may own the path now
            with open(self.path, encoding="utf-8") as f:
                mine = json.load(f).get("token") == self.token
            if mine:
                os.unlink(self.path)
        except (OSError, ValueError, AttributeError):
            pass

    def handle(self, raw) -> tuple:
        """-> (reply, close_connection)"""
        return self._handle(raw)[:2]

    def _handle(self, raw) -> tuple:
        """-> (reply, close_connection, authenticated)"""
        try:
            req = json.loads(raw)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
        except (ValueError, RecursionError) as exc:
            return _error(None, "bad_request", f"malformed request: {exc}"), False, False
        rid = req.get("id")
        token = req.get("token")
        if not isinstance(token, str) or not hmac.compare_digest(token.encode(), self.token.encode()):
            return _error(rid, "unauthorized", "missing or wrong token"), True, False
        cmd = req.get("cmd")
        if not isinstance(cmd, str):
            return _error(rid, "bad_request", "'cmd' must be a string"), False, True
        try:
            run = lambda: registry.run(cmd, req.get("params"), self.ctx)  # noqa: E731
            registry.load_all()
            spec = registry.REGISTRY.get(cmd)
            # only commands that touch the app (ui.*, app.quit) need the GUI thread; pure core work runs on this handler thread
            result = self.dispatch(run) if spec is not None and spec.needs_ctx else run()
            return {"id": rid, "ok": True, "result": result}, False, True
        except registry.CommandError as exc:
            return _error(rid, exc.code, exc.message), False, True
