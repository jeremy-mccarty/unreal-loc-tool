import threading

import pytest

import app.ui.commands  # noqa: F401
from app.agent import client
from app.agent.control import Control
from app.agent.registry import CommandError
from app.ui.dispatch import MainThreadDispatcher
from app.ui.main_window import MainWindow


def in_thread(qtbot, fn):
    box = {}

    def run():
        try:
            box["ok"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["err"] = exc
    t = threading.Thread(target=run); t.start()
    qtbot.waitUntil(lambda: bool(box), timeout=10000)
    t.join()
    return box


def test_runs_on_main_thread(qtbot):
    d = MainThreadDispatcher()
    box = in_thread(qtbot, lambda: d(lambda: threading.get_ident()))
    assert box["ok"] == threading.get_ident()


def test_exception_propagates(qtbot):
    d = MainThreadDispatcher()

    def boom():
        raise CommandError("not_found", "x")
    box = in_thread(qtbot, lambda: d(boom))
    assert isinstance(box["err"], CommandError) and box["err"].code == "not_found"


def test_inline_on_main_thread(qtbot):
    d = MainThreadDispatcher()
    me = threading.get_ident()
    assert d(lambda: threading.get_ident()) == me


def test_control_round_trip(qtbot, tmp_path):
    win = MainWindow(); qtbot.addWidget(win); win.show()
    ctl = Control(win, str(tmp_path / "c.json"), dispatch=MainThreadDispatcher()).start()
    try:
        conn = client.discover(ctl.path)
        box = in_thread(qtbot, lambda: client.call("ui.state", conn=conn))
        assert box["ok"]["ok"] and box["ok"]["result"]["phase"] == "empty"
        box = in_thread(qtbot, lambda: client.call("convert.file", {"input": "/nope/x.csv"}, conn=conn))
        assert box["ok"]["error"]["code"] == "not_found"
    finally:
        ctl.close()
