import json
import re

import pytest

import app.ui.commands  # noqa: F401
from app.agent import registry
from app.agent.registry import CommandError
from app.ui.main_window import MainWindow

UI_IDS = {"ui.open", "ui.drop", "ui.drag", "ui.select", "ui.check", "ui.filter", "ui.focus", "ui.output", "ui.convert",
          "ui.stop", "ui.wait", "ui.action", "ui.state", "ui.screenshot", "ui.preview"}


@pytest.fixture
def win(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    return w


def run(win, cmd, params=None):
    out = registry.run(cmd, params, win)
    json.dumps(out)
    return out


def err(win, cmd, params=None):
    with pytest.raises(CommandError) as e:
        registry.run(cmd, params, win)
    return e.value.code


def test_registered_ctx_only_and_documented():
    d = {c["id"]: c for c in registry.describe()}
    assert UI_IDS <= set(d)
    for i in UI_IDS:
        assert d[i]["needs_ctx"] and d[i]["doc"] and re.match(r"^[a-z]+\.[a-z]+$", i)
    from app.agent import mcp
    assert not any(t["name"].startswith("ui_") for t in mcp.tools())
    assert err(None, "ui.state") == "failed"


def test_open_state_and_filter(win, samples_copy):
    r = run(win, "ui.open", {"paths": [str(samples_copy)]})
    assert r["counts"]["files"] == 8 and r["phase"] == "loaded" and r["summary"] == "8 files ready"
    assert run(win, "ui.filter", {"chip": "csv_po"})["visible"] == 5
    assert run(win, "ui.filter", {"chip": "po_csv"})["visible"] == 3
    assert run(win, "ui.filter", {"chip": "all", "text": "vo"})["visible"] == 3
    run(win, "ui.filter", {"text": ""})
    s = run(win, "ui.state")
    assert s["status_right"].startswith("8 files | 8 selected") and len(s["files"]) == 8
    assert s["docks"] == {"output": True, "details": True, "problems": True} and s["zoom"] == 10
    assert s["files"][0]["status"] in ("Ready", "Output exists") and s["convert"]["enabled"]
    assert run(win, "ui.select", {"mode": "none"})["selected"] == 0
    assert not run(win, "ui.state")["convert"]["enabled"]
    assert run(win, "ui.select", {"mode": "paths", "paths": ["sample.csv"]})["selected"] == 1
    assert run(win, "ui.check", {"path": "sample.po", "checked": True})["selected"] == 2
    assert run(win, "ui.select", {"mode": "ready"})["selected"] == 8


def test_focus_and_details(win, samples_copy):
    run(win, "ui.open", {"paths": [str(samples_copy)]})
    d = run(win, "ui.focus", {"path": "sample.csv"})
    assert d["title"] == "sample.csv" and d["facts"]["Rows"] == "3" and d["changes"]


def test_convert_flow(win, samples_copy, tmp_path):
    out = tmp_path / "out"
    run(win, "ui.open", {"paths": [str(samples_copy)]})
    o = run(win, "ui.output", {"mode": "folder", "dir": str(out)})
    assert o["output_mode"] == "folder"
    assert "convert.batch" in run(win, "ui.state")["command"]
    r = run(win, "ui.convert")
    assert (r["converted"], r["failed"], r["summary"]) == (8, 0, "Converted 8 files. 0 problems.")
    assert len(run(win, "ui.state")["run_log"]) == 8 and len(list(out.rglob("*.po"))) + len(list(out.rglob("*.csv"))) == 8
    run(win, "ui.output", {"overwrite": True})
    assert run(win, "ui.convert", {"confirm": False})["summary"].startswith("Needs confirmation: 8")
    assert run(win, "ui.convert", {"confirm": True})["failed"] == 0
    run(win, "ui.select", {"mode": "none"})
    assert run(win, "ui.convert") == {"summary": "Nothing selected.", "converted": 0, "failed": 0, "stopped": False}


def test_drag_and_drop(win, samples_copy, tmp_path):
    (tmp_path / "x.txt").write_text("x")
    z = run(win, "ui.drag", {"paths": [str(tmp_path / "x.txt")]})
    assert z["state"] == "bad" and z["title"] == "Can't use this"
    assert run(win, "ui.drag", {"paths": [], "action": "leave"})["state"] == "idle"
    z = run(win, "ui.drag", {"paths": [str(samples_copy)]})
    assert z["state"] == "over" and z["sub"] == "Release to scan this folder"
    run(win, "ui.drag", {"paths": [], "action": "leave"})
    assert run(win, "ui.drop", {"paths": [str(samples_copy / "sample.csv")]})["counts"]["files"] == 1
    assert run(win, "ui.drop", {"paths": [str(samples_copy / "sample.po")], "shift": True})["counts"]["files"] == 2


def test_actions(win, samples_copy):
    assert run(win, "ui.state")["docks"]["problems"]
    assert run(win, "ui.action", {"name": "view_problems"})["checked"] is False
    assert not run(win, "ui.state")["docks"]["problems"]
    run(win, "ui.action", {"name": "view_problems"})
    assert run(win, "ui.state")["docks"]["problems"]
    run(win, "ui.action", {"name": "zoom_in"}); assert run(win, "ui.state")["zoom"] == 11
    run(win, "ui.action", {"name": "zoom_reset"}); assert run(win, "ui.state")["zoom"] == 10
    run(win, "ui.action", {"name": "reset_layout"})
    assert run(win, "ui.wait", {"timeout_ms": 100}) == {"idle": True}
    assert run(win, "ui.stop")["phase"] == "empty"


def test_screenshot(win, tmp_path):
    r = run(win, "ui.screenshot", {"path": str(tmp_path / "w.png")})
    assert (tmp_path / "w.png").stat().st_size > 1000 and r["width"] > 0
    assert run(win, "ui.screenshot", {"target": "dropzone"})["png_base64"]


def test_bad_params(win, samples_copy):
    assert err(win, "ui.select", {"mode": "x"}) == "invalid_params"
    assert err(win, "ui.action", {"name": "nope"}) == "invalid_params"
    assert err(win, "ui.action", {"name": "prefs"}) == "invalid_params"
    assert err(win, "ui.open", {"paths": [str(samples_copy / "x.txt")]}) == "invalid_params"
    run(win, "ui.open", {"paths": [str(samples_copy)]})
    assert err(win, "ui.focus", {"path": "nope.csv"}) == "not_found"
    assert err(win, "ui.check", {"path": "nope.csv", "checked": True}) == "not_found"
    assert err(win, "ui.filter", {"chip": "zzz"}) == "invalid_params"
