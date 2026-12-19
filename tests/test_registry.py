import json
import re

import pytest

from app.agent import registry
from app.agent.registry import REGISTRY, Command, CommandError
from app.core.errors import LocError


def add(monkeypatch, id, fn, params=None, required=(), needs_ctx=False, mutates=True):
    monkeypatch.setitem(REGISTRY, id, Command(id, "doc", params or {}, tuple(required), fn, mutates=mutates, needs_ctx=needs_ctx))


def code_of(*a, **k):
    with pytest.raises(CommandError) as e:
        registry.run(*a, **k)
    return e.value.code


def test_unknown_and_bad_params(monkeypatch):
    add(monkeypatch, "t.x", lambda **k: k, {"a": {"type": "integer"}}, ["a"])
    assert code_of("nope.nope") == "unknown_command"
    assert code_of("t.x", [1]) == "invalid_params"
    assert code_of("t.x", {"a": 1, "zz": 2}) == "invalid_params"
    assert code_of("t.x", {}) == "invalid_params"
    assert code_of("t.x", {"a": "2"}) == "invalid_params"
    assert code_of("t.x", {"a": True}) == "invalid_params"
    with pytest.raises(CommandError) as e:
        registry.run("t.x", {"zz": 1})
    assert "allowed" in e.value.message


def test_array_and_enum(monkeypatch):
    add(monkeypatch, "t.y", lambda **k: k, {"l": {"type": "array", "items": {"type": "string"}},
                                          "e": {"type": "string", "enum": ["a", "b"]}})
    assert code_of("t.y", {"l": "s"}) == "invalid_params"
    assert code_of("t.y", {"l": [1]}) == "invalid_params"
    assert code_of("t.y", {"e": "c"}) == "invalid_params"
    assert registry.run("t.y", {"l": ["a"], "e": "a"}) == {"l": ["a"], "e": "a"}


def test_errors_mapped(monkeypatch):
    def nf():
        raise LocError("not_found", "gone")

    def boom():
        raise RuntimeError("bad")
    add(monkeypatch, "t.nf", nf)
    add(monkeypatch, "t.boom", boom)
    add(monkeypatch, "t.none", lambda: None)
    assert code_of("t.nf") == "not_found"
    with pytest.raises(CommandError) as e:
        registry.run("t.boom")
    assert e.value.code == "failed" and e.value.message == "RuntimeError: bad"
    assert registry.run("t.none") == {}


def test_ctx(monkeypatch):
    add(monkeypatch, "t.ctx", lambda ctx, **k: {"ctx": ctx}, needs_ctx=True)
    assert code_of("t.ctx") == "failed"
    assert registry.run("t.ctx", ctx="W") == {"ctx": "W"}


def test_duplicate(monkeypatch):
    add(monkeypatch, "t.dup", lambda: None)
    with pytest.raises(ValueError):
        registry.command("t.dup", "dup")(lambda: None)


def test_describe_sane():
    d = registry.describe()
    json.dumps(d)
    ids = [c["id"] for c in d]
    assert ids == sorted(ids)
    for c in d:
        assert c["doc"] and re.match(r"^[a-z]+\.[a-z]+$", c["id"])
        assert set(c["params"]["required"]) <= set(c["params"]["properties"])
        assert "needs_ctx" in c
