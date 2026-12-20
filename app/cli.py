"""Headless command line over the same command registry the control channel and MCP use. Run as `python -m app.cli`.

All output is JSON on stdout; errors are JSON on stderr with a nonzero exit.
"""
import argparse
import json
import sys
import threading
from pathlib import Path

from app.agent import registry


def fail(code, message, status=1):
    print(json.dumps({"ok": False, "error": {"code": code, "message": message}}), file=sys.stderr)
    return status


def exit_code(result):
    return 1 if isinstance(result, dict) and result.get("failed", 0) else 0


def emit(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _load_params(text):
    """-> dict. Raises ValueError (bad JSON / not an object)."""
    if text is None:
        return {}
    if text == "-":
        text = sys.stdin.read()
    params = json.loads(text)
    if not isinstance(params, dict):
        raise ValueError("--params must be a JSON object")
    return params


def _run(cmd, params):
    from app.agent import headless
    result = headless.run(cmd, params)
    emit(result)
    return exit_code(result)


def cmd_list(a):
    rows = registry.describe()
    if not a.json:
        rows = [{"id": r["id"], "title": r["title"], "doc": r["doc"]} for r in rows]
    emit(rows)
    return 0


def cmd_run(a):
    try:
        params = _load_params(a.params)
    except ValueError as exc:
        return fail("bad_request", f"bad --params: {exc}")
    try:
        return _run(a.command, params)
    except registry.CommandError as exc:
        return fail(exc.code, exc.message)


def cmd_batch(a):
    from app.agent import headless
    try:
        actions = json.loads(Path(a.actions).read_text(encoding="utf-8"))
        steps = [(x["cmd"], x.get("params", {})) for x in actions]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return fail("bad_request", f"bad --actions file: {exc}")
    results, bad = [], False
    for cmd, params in steps:
        try:
            res = headless.run(cmd, params)
            results.append({"cmd": cmd, "ok": True, "result": res})
            bad = bad or bool(exit_code(res))
        except registry.CommandError as exc:
            results.append({"cmd": cmd, "ok": False, "error": {"code": exc.code, "message": exc.message}})
            bad = True
            if not a.keep_going:
                break
    emit(results)
    return 1 if bad else 0


def cmd_convert(a):
    params = {"output_dir": a.out_dir} if a.out_dir else {}
    if a.overwrite:
        params["overwrite"] = True
    if a.project_name:
        params["project_name"] = a.project_name
    if Path(a.path).expanduser().is_dir():
        cmd, params = "convert.batch", {**params, "folder": a.path}
    else:
        cmd, params = "convert.file", {**params, "input": a.path}
    try:
        return _run(cmd, params)
    except registry.CommandError as exc:
        return fail(exc.code, exc.message)


def cmd_plan(a):
    from app.agent.plans import Session, run_plan
    failed = 0
    for f in a.files:
        try:
            plan = json.loads(Path(f).read_text(encoding="utf-8"))
            name = plan["name"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return fail("bad_request", f"bad plan {f}: {exc}")
        try:
            session = Session(f"cli-{name}")
        except ValueError as exc:
            return fail("bad_request", f"bad plan {f}: {exc}")
        with session as s:
            fails = run_plan(s, plan)
        print(json.dumps({"plan": name, "ok": not fails, "failures": fails}, ensure_ascii=False))
        failed += bool(fails)
    return 1 if failed else 0


def cmd_mcp(a):
    from app.agent import mcp
    mcp.serve(mcp.Backend(connect=a.connect, control_file=a.control_file, timeout=a.timeout))
    return 0


def cmd_send(a):
    from app.agent import client
    try:
        params = _load_params(a.params)
        reply = client.call(a.command, params, conn=client.discover(a.control_file), timeout=a.timeout)
    except (ConnectionError, ValueError) as exc:
        code = "timeout" if isinstance(exc, client.ControlTimeout) else "no_app" if isinstance(exc, ConnectionError) else "bad_request"
        return fail(code, str(exc))
    emit(reply)
    return 0 if reply.get("ok") and not exit_code(reply.get("result")) else 1


class Quitter:
    """ctx for `serve`: app.quit sets the event shortly after the reply goes out."""

    def __init__(self):
        self.event = threading.Event()

    def quit(self):
        threading.Timer(0.2, self.event.set).start()


def cmd_serve(a):
    from app.agent.control import Control
    import signal
    ctx = Quitter()
    try:
        ctl = Control(ctx, a.control_file).start()
    except (OSError, RuntimeError) as exc:     # FileExistsError / PermissionError carry a clear message
        return fail("failed", str(exc))
    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if sig is not None:
            signal.signal(sig, lambda *_: ctx.event.set())     # so the discovery file (and its token) is removed
    print(json.dumps({"control_file": ctl.path, "port": ctl.server.server_address[1]}), flush=True)
    try:
        ctx.event.wait()
    except KeyboardInterrupt:
        pass
    ctl.close()
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__)
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("list", help="list commands")
    p.add_argument("--json", action="store_true", help="full descriptions with parameter schemas")
    p = sub.add_parser("run", help="run one command headless")
    p.add_argument("command")
    p.add_argument("--params", metavar="JSON", help="JSON object, or - to read it from stdin")
    p = sub.add_parser("batch", help="run a list of commands from a JSON file, in order")
    p.add_argument("--actions", required=True, help='JSON file: [{"cmd": ..., "params": {...}}, ...]')
    p.add_argument("--keep-going", action="store_true", help="continue after a failed command")
    p = sub.add_parser("convert", help="convert a file (convert.file) or a folder (convert.batch)")
    p.add_argument("path")
    p.add_argument("--out-dir")
    p.add_argument("--project-name")
    p.add_argument("--overwrite", action="store_true", help="replace existing output files (default: fail with output_exists)")
    p = sub.add_parser("plan", help="run JSON plans against a fresh serve process each")
    p.add_argument("files", nargs="+")
    p = sub.add_parser("mcp", help="stdio MCP server")
    p.add_argument("--connect", action="store_true", help="bridge to a running serve process instead of running headless")
    p.add_argument("--control-file")
    p.add_argument("--timeout", type=float, default=30, help="seconds to wait for each reply when bridging (default 30)")
    p = sub.add_parser("send", help="send one command to a running serve process")
    p.add_argument("command")
    p.add_argument("--params", help="JSON object")
    p.add_argument("--control-file")
    p.add_argument("--timeout", type=float, default=30, help="seconds to wait for the reply (default 30)")
    p = sub.add_parser("serve", help="run the authenticated loopback control channel until app.quit")
    p.add_argument("--control-file")
    return ap


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    return {"list": cmd_list, "run": cmd_run, "batch": cmd_batch, "convert": cmd_convert, "plan": cmd_plan,
            "mcp": cmd_mcp, "send": cmd_send, "serve": cmd_serve}[a.verb](a)


if __name__ == "__main__":
    sys.exit(main())
