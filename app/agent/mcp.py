"""Stdio MCP server: one tool per registry command. JSON-RPC 2.0, newline-delimited, stdlib only.

Headless (default): runs commands in-process, no window. Bridge (--connect): forwards to a running `serve` process.
Protocol goes to stdout only; diagnostics go to stderr.
"""
import json
import sys

from app.agent import client, registry

DEFAULT_PROTOCOL = "2025-06-18"


def tool_name(cmd_id) -> str:
    return cmd_id.replace(".", "_")


def tools() -> list:
    out = []
    for c in registry.describe():
        if c["needs_ctx"]:
            continue
        schema = dict(c["params"], additionalProperties=False)
        out.append({"name": tool_name(c["id"]), "description": c["doc"], "inputSchema": schema,
                    "annotations": {"readOnlyHint": not c["mutates"], "title": c["title"] or c["id"]}})
    return out


class Backend:
    """call(cmd_id, params) -> (ok, result | {"code", "message"})"""

    def __init__(self, connect=False, control_file=None, timeout=30):
        self.connect, self.control_file, self.timeout = connect, control_file, timeout

    def call(self, cmd_id, params):
        if self.connect:
            try:
                reply = client.call(cmd_id, params, conn=client.discover(self.control_file), timeout=self.timeout)
            except ConnectionError as exc:
                return False, {"code": "timeout" if isinstance(exc, client.ControlTimeout) else "no_app", "message": str(exc)}
            return (True, reply["result"]) if reply["ok"] else (False, reply["error"])
        from app.agent import headless
        try:
            return True, headless.run(cmd_id, params)
        except registry.CommandError as exc:
            return False, {"code": exc.code, "message": exc.message}


def _tool_result(ok, result) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": not ok}


def handle(req, backend):
    """-> response dict, or None for notifications."""
    rid, method, params = req.get("id"), req.get("method"), req.get("params")
    if "id" not in req:
        return None  # notifications (e.g. notifications/initialized) get no reply
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "params must be an object"}}
    if not isinstance(method, str):
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32600, "message": "method must be a string"}}

    def ok(result):
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "unreal-loc-tool", "version": "1"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tools()})
    if method == "tools/call":
        by_name = {tool_name(c["id"]): c["id"] for c in registry.describe() if not c["needs_ctx"]}
        name = params.get("name")
        if not isinstance(name, str):
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "name must be a string"}}
        if name not in by_name:
            return ok(_tool_result(False, {"code": "unknown_command", "message": f"unknown tool {name!r}"}))
        return ok(_tool_result(*backend.call(by_name[name], params.get("arguments") or {})))
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve(backend, stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("not an object")
        except ValueError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            try:
                resp = handle(req, backend)
            except Exception as exc:  # noqa: BLE001 - one bad request must not kill the server
                resp = {"jsonrpc": "2.0", "id": req.get("id"), "error": {"code": -32603, "message": f"internal error: {type(exc).__name__}: {exc}"}} if "id" in req else None
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
