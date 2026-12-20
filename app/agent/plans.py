"""Run JSON test plans against a real `serve` process (stdlib only).

Plan: {"name", "description", "steps": [{"cmd": "scan.folder", "params": {...}, "expect": {"dotted.path": check}, "note": ""}]}
`expect` is checked against the flattened reply: {"ok": true, **result} or {"ok": false, "error": {"code", "message"}}.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.agent import client

ROOT = Path(__file__).resolve().parents[2]


class Session:
    """Context manager: launch `python -m app.cli serve`, talk to it over the control channel, stop it."""

    def __init__(self, name="default", argv=None, env=None):
        if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+", name) or name in (".", ".."):
            raise ValueError(f"bad plan name {name!r}: use letters, digits, '_', '-' and '.' only (no path separators)")
        self.name = name
        self.dir = Path(tempfile.gettempdir()) / f"unreal-loc-tool-session-{name}"
        self.control_file = self.dir / "control.json"
        sub = lambda v: v.replace("{control_file}", str(self.control_file)).replace("{dir}", str(self.dir))
        self.argv = ([sys.executable, "-m", "app.cli", "serve", "--control-file", str(self.control_file)]
                     if argv is None else [sub(a) for a in argv])
        self.env = {k: sub(v) for k, v in (env or {}).items()}
        self.proc, self.conn = None, None

    def start(self, timeout=30):
        shutil.rmtree(self.dir, ignore_errors=True)  # fresh state every launch
        self.dir.mkdir(parents=True, mode=0o700)
        log = open(self.dir / "app.log", "wb")
        self.proc = subprocess.Popen(self.argv, cwd=ROOT, stdout=log, stderr=log, env={**os.environ, **self.env})
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"app exited ({self.proc.returncode}); log:\n{(self.dir / 'app.log').read_text()}")
            try:
                self.conn = client.discover(self.control_file)
                if self.call("commands.list").get("ok"):
                    return self
            except (ConnectionError, KeyError):
                time.sleep(0.1)
        self.stop()
        raise TimeoutError("app did not open its control channel")

    def call(self, cmd, params=None, timeout=30) -> dict:
        return client.call(cmd, params, conn=self.conn, timeout=timeout)

    def stop(self):
        if not self.proc:
            return
        try:
            if self.proc.poll() is None:
                try:
                    self.call("app.quit", timeout=5)
                    self.proc.wait(timeout=5)
                except (ConnectionError, subprocess.TimeoutExpired):
                    self.proc.terminate()
                    self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def _get(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def check(actual, want):
    """want: literal (==) or one operator dict: gte lte gt lt ne contains not_contains matches len."""
    if not isinstance(want, dict):
        return actual == want
    (op, v), = want.items()
    return {"gte": lambda: actual >= v, "lte": lambda: actual <= v, "gt": lambda: actual > v,
            "lt": lambda: actual < v, "ne": lambda: actual != v, "contains": lambda: v in actual,
            "not_contains": lambda: v not in actual, "matches": lambda: re.search(v, actual) is not None,
            "len": lambda: len(actual) == v}[op]()


def _subst(value, base, tmp, samples=None):
    if isinstance(value, str):
        return value.replace("$SAMPLES", str(samples or Path(base) / "samples")).replace("$ROOT", str(base)).replace("$TMP", str(tmp))
    if isinstance(value, list):
        return [_subst(v, base, tmp, samples) for v in value]
    if isinstance(value, dict):
        return {k: _subst(v, base, tmp, samples) for k, v in value.items()}
    return value


def run_plan(sess, plan, base=ROOT, samples=None):
    """-> list of failure strings (empty = pass). `$ROOT` = repo, `$TMP` = the session dir, `$SAMPLES` = `samples` (default `$ROOT/samples`)."""
    fails = []
    for n, step in enumerate(plan["steps"], 1):
        reply = sess.call(step["cmd"], _subst(step.get("params", {}), base, sess.dir, samples))
        flat = {"ok": True, **reply["result"]} if reply["ok"] else {"ok": False, "error": reply["error"]}
        want = step.get("expect", {"ok": True})
        want = {"ok": True, **want} if "ok" not in want else want
        for path, w in want.items():
            try:
                got = _get(flat, path)
                good = check(got, _subst(w, base, sess.dir, samples))
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                got, good = f"<{type(exc).__name__}: {exc}>", False
            if not good:
                shown = got if not isinstance(got, str) or len(got) < 200 else got[:200] + "..."
                fails.append(f"{plan['name']} step {n} {step['cmd']}: {path} expected {w!r}, got {shown!r}")
    return fails


def gui_session(name) -> Session:
    return Session(name, [sys.executable, "-m", "app.main", "--control", "--control-file", "{control_file}"],
                   {"QT_QPA_PLATFORM": "offscreen", "ULT_CONFIG_DIR": "{dir}/cfg"})
