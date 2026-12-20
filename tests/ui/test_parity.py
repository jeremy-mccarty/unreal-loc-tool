"""GUI <-> registry parity: every GUI action declares the registry command it uses, and nothing drifts."""
import re
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.agent import registry
from app.agent.cli_text import render_command
from app.ui import main_window
from app.ui.actions import ACTIONS
from app.ui.main_window import MainWindow
from tests.ui.conftest import settle

ROOT = Path(__file__).parents[2]
CLI_ONLY = {"file.preview": "GUI wiring lands in the next step", "file.rows": "agents page rows; GUI shows diffs instead", "commands.list": "introspection"}
CTX_ONLY = {"app.quit"}
LOAD_FLOW = {"scan.folder", "validate.file", "diff.preview", "convert.file", "convert.batch"}
SKIP = {"quit"}                  # closes the window
USED: set = set()                # ids recorded across tests (filled by test_registry_actions_call_declared_commands)


@pytest.fixture
def recorder(monkeypatch):
    calls = []
    real = registry.run

    def run(id, params=None, ctx=None):
        calls.append((id, dict(params or {})))
        return real(id, params, ctx)
    monkeypatch.setattr(registry, "run", run)
    return calls


@pytest.fixture
def quiet(monkeypatch, samples_gui):
    """Patch every blocking dialog / desktop call."""
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(samples_gui))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(samples_gui / "sample.csv"), ""))
    monkeypatch.setattr(main_window, "confirm_replace", lambda *a: True)
    monkeypatch.setattr(QMessageBox, "about", lambda *a, **k: None)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda *a, **k: True)
    monkeypatch.setattr(main_window.ShortcutsDialog, "exec", lambda self: 0)
    monkeypatch.setattr(main_window.PreferencesDialog, "exec", lambda self: 0)


def make_win(qtbot, folder=None, out=None):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    if folder:
        w.on_paths([str(folder)])
        assert settle(w)
        w.sync()
        if out:
            w.controller.set_options(replace(w.controller.options, output_mode="folder", output_dir=str(out)))
            w.sync()
    return w


def toolbar_and_menu_actions(w):
    acts = set(w.menuBar().actions())
    stack = list(acts)
    while stack:
        a = stack.pop()
        if a.menu():
            for s in a.menu().actions():
                if s not in acts:
                    acts.add(s)
                    stack.append(s)
    for bar in w.findChildren(type(w.addToolBar("x"))):
        acts.update(bar.actions())
    return acts


def test_every_action_is_declared(qtbot):
    w = make_win(qtbot)
    docks = {d.toggleViewAction() for d in w.docks.values()}
    seen = set()
    for a in toolbar_and_menu_actions(w):
        if a.isSeparator() or a.menu() or a in docks or a.property("key") is None:
            continue
        key = a.property("key")
        assert key in ACTIONS, key
        cmd = a.property("command")
        assert cmd == "" or cmd in registry.REGISTRY, (key, cmd)
        seen.add(key)
    assert {"open_file", "open_folder", "convert", "quit", "refresh"} <= seen


def test_registry_actions_call_declared_commands(qtbot, quiet, recorder, samples_gui, tmp_path):
    for key, a in ACTIONS.items():
        if key in SKIP:
            continue
        recorder.clear()
        w = make_win(qtbot) if key.startswith("open_") else make_win(qtbot, samples_gui, tmp_path / f"out_{key}")
        recorder.clear()
        if key == "open_recent":
            w.on_paths([str(samples_gui)])
            assert settle(w)
            recorder.clear()
            w.recent_menu.actions()[0].trigger()
        else:
            w.actions[key].trigger()
        settle(w)
        w.sync()
        ids = {c for c, _ in recorder}
        if a.command:
            alt = {"convert": "convert.file", "open_file": "validate.file"}   # one file -> the single-file command
            assert a.command in ids or alt.get(key) in ids, (key, ids)
        else:
            assert not ids, (key, ids)
        USED.update(ids)
        w.close()


def _table_ids():
    text = (ROOT / "docs/design/functionality.md").read_text(encoding="utf-8")
    sec = text.split("## GUI action -> registry command", 1)[1].split("\n## ", 1)[0]
    return {i for i in re.findall(r"`([a-z_]+\.[a-z_]+)`", sec) if not i.startswith("ui.")}


def test_functionality_table_matches():
    ids = _table_ids()
    assert ids, "table parse found nothing"
    assert ids <= set(registry.REGISTRY), ids - set(registry.REGISTRY)
    assert ids <= USED | LOAD_FLOW, ids - (USED | LOAD_FLOW)


def test_every_registry_command_has_a_gui_path_or_is_listed():
    registry.load_all()
    cmds = {i for i, c in registry.REGISTRY.items() if not i.startswith("ui.") and not c.needs_ctx}
    assert not (cmds - USED - LOAD_FLOW - set(CLI_ONLY)), cmds - USED - LOAD_FLOW - set(CLI_ONLY)
    for i in CLI_ONLY:
        assert i in registry.REGISTRY, f"stale CLI_ONLY entry {i}"
    for i in CTX_ONLY:
        assert registry.REGISTRY[i].needs_ctx


def test_command_box_equals_sent_args(qtbot, quiet, recorder, samples_gui, tmp_path):
    w = make_win(qtbot, samples_gui, tmp_path / "out")
    lines = w.controller.command_text().splitlines()
    recorder.clear()
    assert w.controller.convert(confirmed=True)
    assert settle(w)
    sent = [(c, a) for c, a in recorder if c.startswith("convert.")]
    assert sent
    for c, a in sent:
        assert render_command(c, a) in lines
