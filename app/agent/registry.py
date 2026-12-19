"""One registry of commands. The CLI, the control channel and MCP (and later the GUI) all run commands from here."""
import importlib
from dataclasses import dataclass

from app.core.errors import LocError

REGISTRY: dict = {}
_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


@dataclass(frozen=True)
class Command:
    id: str  # "convert.file"
    doc: str  # one sentence, shown to agents
    params: dict  # JSON-Schema "properties"
    required: tuple
    fn: callable  # fn(**params) or, with needs_ctx, fn(ctx, **params) -> dict | None
    title: str = ""
    shortcut: str = ""
    mutates: bool = True
    needs_ctx: bool = False


class CommandError(Exception):
    """code: unknown_command | invalid_params | not_found | bad_format | duplicate_key | invalid_key | failed"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def command(id, doc, params=None, required=(), title="", shortcut="", mutates=True, needs_ctx=False):
    def deco(fn):
        if id in REGISTRY:
            raise ValueError(f"duplicate command {id}")
        REGISTRY[id] = Command(id, doc, params or {}, tuple(required), fn, title, shortcut, mutates, needs_ctx)
        return fn
    return deco


def _check(cmd, name, value):
    spec = cmd.params[name]
    want = spec.get("type")
    if want:
        ok = isinstance(value, _TYPES[want]) and not (want in ("integer", "number") and isinstance(value, bool))
        if not ok:
            raise CommandError("invalid_params", f"{cmd.id}: '{name}' must be {want}")
        if want == "array" and "items" in spec:
            item = spec["items"].get("type")
            if item and not all(isinstance(v, _TYPES[item]) for v in value):
                raise CommandError("invalid_params", f"{cmd.id}: '{name}' items must be {item}")
    if "enum" in spec and value not in spec["enum"]:
        raise CommandError("invalid_params", f"{cmd.id}: '{name}' must be one of {spec['enum']}")


def run(id, params=None, ctx=None) -> dict:
    load_all()
    cmd = REGISTRY.get(id)
    if cmd is None:
        raise CommandError("unknown_command", f"unknown command {id!r}; try commands.list")
    params = params or {}
    if not isinstance(params, dict):
        raise CommandError("invalid_params", f"{id}: params must be an object")
    extra = sorted(set(params) - set(cmd.params))
    if extra:
        raise CommandError("invalid_params", f"{id}: unknown params {extra}; allowed {sorted(cmd.params)}")
    missing = [k for k in cmd.required if k not in params]
    if missing:
        raise CommandError("invalid_params", f"{id}: missing params {missing}")
    for k, v in params.items():
        _check(cmd, k, v)
    if cmd.needs_ctx and ctx is None:
        raise CommandError("failed", f"{id}: needs a running app (use `serve` and `send`)")
    try:
        return (cmd.fn(ctx, **params) if cmd.needs_ctx else cmd.fn(**params)) or {}
    except CommandError:
        raise
    except LocError as exc:
        raise CommandError(exc.code, exc.message) from exc
    except Exception as exc:
        raise CommandError("failed", f"{type(exc).__name__}: {exc}") from exc


def schema(cmd) -> dict:
    return {"type": "object", "properties": cmd.params, "required": list(cmd.required)}


def describe() -> list:
    load_all()
    return [{"id": c.id, "doc": c.doc, "title": c.title, "shortcut": c.shortcut, "params": schema(c),
             "mutates": c.mutates, "needs_ctx": c.needs_ctx} for c in sorted(REGISTRY.values(), key=lambda c: c.id)]


def load_all():
    importlib.import_module("app.agent.commands")
