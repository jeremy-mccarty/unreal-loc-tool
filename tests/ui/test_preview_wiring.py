import json

import pytest
from PySide6.QtGui import QKeySequence

from app.agent import registry
from app.ui.main_window import MainWindow
from tests.ui.conftest import settle


@pytest.fixture
def calls(monkeypatch):
    seen = []
    real = registry.run

    def run(id, params=None, ctx=None):
        seen.append((id, dict(params or {})))
        return real(id, params, ctx)
    monkeypatch.setattr(registry, "run", run)
    return seen


@pytest.fixture
def win(qtbot, samples_gui):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.on_paths([str(samples_gui)])
    assert settle(w)
    w.sync()
    return w


def previews(calls):
    return [p for c, p in calls if c == "file.preview"]


def test_tab_order_and_no_load_while_hidden(win, calls):
    assert [win.tabs.tabText(i) for i in range(win.tabs.count())] == ["Files", "Preview"]
    win.select_path(win.controller.focus.path)
    win.controller.focus_path(next(p for p in win.controller.model.entries if p != win.controller.focus.path))
    settle(win)
    assert previews(calls) == []


def test_showing_tab_loads_focused_file_then_follows_selection(win, calls):
    win.actions["tab_preview"].trigger()
    assert settle(win)
    first = win.controller.focus.path
    assert previews(calls)[-1]["path"] == first
    assert win.preview.path == first and win.preview.editor.toPlainText()
    other = next(p for p in win.controller.model.entries if p != first)
    win.select_path(other)
    assert settle(win)
    assert win.preview.path == other


def test_empty_when_nothing_focused(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.actions["tab_preview"].trigger()
    assert w.preview.state == "empty"


def test_late_result_dropped(win):
    c = win.controller
    c.set_preview_active(True)
    a, b = list(c.model.entries)[:2]
    c.request_preview(a)
    c.request_preview(b)       # newer request: a's result must not land
    assert settle(win)
    assert win.preview.path == b


def test_refresh_rereads(win, calls):
    win.actions["tab_preview"].trigger(); settle(win)
    n = len(previews(calls))
    win.actions["refresh"].trigger(); settle(win); win.sync(); settle(win)
    assert len(previews(calls)) > n and win.preview.state == "content"


def test_error_state_when_file_missing(win):
    import os
    win.actions["tab_preview"].trigger(); settle(win)
    e = win.controller.model.entries
    victim = next(p for p in e if p != win.controller.focus.path)
    os.remove(victim)
    win.select_path(victim); settle(win)
    assert win.preview.state == "error" and "not found" in win.preview.message.text()


def test_load_more(qtbot, tmp_path):
    f = tmp_path / "big.csv"
    f.write_text("key,en\n" + "".join(f"k{i},v{i}\n" for i in range(6000)))
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.on_paths([str(f)]); settle(w)
    w.actions["tab_preview"].trigger(); settle(w)
    assert w.preview.editor.blockCount() == 5000 and "Showing first 5,000 of 6,001" in w.preview.footer.text()
    w.preview.more.linkActivated.emit("more"); settle(w)
    assert w.preview.editor.blockCount() == 6001 and w.preview.footer.text() == ""


def test_wrap_action_persists(win):
    assert not win.preview.wrap()
    win.actions["wrap"].trigger()
    assert win.preview.wrap() and win.actions["wrap"].isChecked()
    win.settings.sync()
    w2 = MainWindow()
    try:
        assert w2.preview.wrap() and w2.actions["wrap"].isChecked()
    finally:
        w2.close()


def test_shortcuts(win):
    assert win.actions["find_preview"].shortcut() == QKeySequence("Ctrl+Shift+F")
    assert win.actions["tab_preview"].shortcut() == QKeySequence("Ctrl+3")
    assert win.actions["filter"].shortcut() == QKeySequence("Ctrl+F")


def test_find_action_opens_bar(win):
    win.actions["find_preview"].trigger(); settle(win)
    assert win.tabs.currentWidget() is win.preview and win.preview.find_bar.isVisible()


def test_ui_preview_command(win):
    win.actions["tab_preview"].trigger()
    r = registry.run("ui.preview", {}, win)
    json.dumps(r)
    assert set(r) == {"path", "total_lines", "truncated", "wrap", "visible", "find"}
    assert r["visible"] and r["total_lines"] > 0 and r["path"] == win.controller.focus.path
    win.preview.open_find(); win.preview.find_edit.setText("msgid")
    assert registry.run("ui.state", {}, win)["preview"]["find"]["query"] == "msgid"
