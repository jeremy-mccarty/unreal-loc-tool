import pytest

from app.agent.plans import _get, _subst, check, run_plan


@pytest.mark.parametrize("actual,want,res", [
    (5, {"gte": 5}, True), (5, {"gte": 6}, False), (5, {"lte": 5}, True), (5, {"gt": 5}, False), (4, {"lt": 5}, True),
    (5, {"ne": 4}, True), ("abc", {"contains": "b"}, True), ("abc", {"not_contains": "b"}, False),
    ("abc", {"matches": "^a.c$"}, True), ([1, 2], {"len": 2}, True), ([1], {"len": 2}, False),
    (3, 3, True), ("a", "b", False)])
def test_check(actual, want, res):
    assert check(actual, want) is res


def test_get_and_subst():
    assert _get({"rows": [{"k": 1}, {"k": 2}]}, "rows.1.k") == 2
    with pytest.raises(IndexError):
        _get({"rows": []}, "rows.0")
    assert _subst({"a": ["$ROOT/x", {"b": "$TMP"}], "n": 1}, "/r", "/t") == {"a": ["/r/x", {"b": "/t"}], "n": 1}


class Fake:
    dir = "/tmp/fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def call(self, cmd, params=None):
        self.calls.append((cmd, params))
        return self.replies.pop(0)


def test_run_plan_pass_and_fail():
    plan = {"name": "p", "steps": [
        {"cmd": "a.b", "params": {"path": "$TMP/x"}, "expect": {"n": 3, "rows.0.k": {"contains": "z"}}},
        {"cmd": "c.d", "expect": {"ok": False, "error.code": "not_found"}},
        {"cmd": "e.f"}]}
    s = Fake([{"ok": True, "result": {"n": 3, "rows": [{"k": "xyz"}]}},
              {"ok": False, "error": {"code": "not_found", "message": "m"}},
              {"ok": True, "result": {}}])
    assert run_plan(s, plan) == [] and s.calls[0][1] == {"path": "/tmp/fake/x"}
    s = Fake([{"ok": True, "result": {"n": 4, "rows": []}},
              {"ok": True, "result": {}},
              {"ok": False, "error": {"code": "failed", "message": "m"}}])
    fails = run_plan(s, plan)
    assert len(fails) == 5  # n, rows.0 (IndexError), ok, error.code (missing), step 3 ok
    assert "p step 1 a.b: n expected 3, got 4" in fails[0]


def test_session_placeholders():
    from app.agent.plans import Session, gui_session
    s = Session("x", ["a", "{control_file}", "{dir}/y"], {"E": "{dir}/cfg"})
    assert s.argv == ["a", str(s.control_file), f"{s.dir}/y"] and s.env == {"E": f"{s.dir}/cfg"}
    g = gui_session("g")
    assert "app.main" in g.argv and str(g.control_file) in g.argv and g.env["QT_QPA_PLATFORM"] == "offscreen"
    assert Session("d").argv[-2:] == ["--control-file", str(Session("d").control_file)]


@pytest.mark.parametrize("name", ["q/../x", "..", ".", "", "a/b", "a\\b", "x y", "a\x00b"])
def test_plan_name_rejected(name):
    from app.agent.plans import Session
    with pytest.raises(ValueError, match="plan name"):
        Session(name)


def test_cli_plan_with_evil_name_deletes_nothing(tmp_path):
    import json
    from tests.conftest import run_cli
    victim = tmp_path / "victim_dir"; victim.mkdir(); (victim / "f.txt").write_text("x")
    plan = tmp_path / "evil.json"
    plan.write_text(json.dumps({"name": f"q/../{victim}", "steps": []}))
    r = run_cli("plan", str(plan))
    assert r.returncode == 1 and json.loads(r.stderr)["error"]["code"] == "bad_request"
    assert (victim / "f.txt").read_text() == "x"
