import re

import pytest
from PySide6.QtCore import qInstallMessageHandler
from PySide6.QtWidgets import QMainWindow

from app.ui import theme

T = theme.load_theme()
COLORS = [k for k in theme.REQUIRED if not k.startswith("font.") and k not in ("radius",)]


def test_required_tokens_present_and_hex():
    for k in theme.REQUIRED:
        assert k in T.tokens, k
    for k in COLORS:
        assert re.match(r"^#[0-9A-Fa-f]{6}$", T.get(k)), k


SURFACES = ["panel.bg", "window.bg", "input.bg"]
ALL_SURF = SURFACES + ["panel.alt", "selection.bg"]


@pytest.mark.parametrize("fg,bg", [("text.dim", s) for s in SURFACES]
                         + [(t, s) for t in ("ok", "warn", "err", "link") for s in ALL_SURF]
                         + [("link", "dropzone.over.bg"), ("err", "dropzone.reject.bg")]
                         + [("panel.fg", s) for s in ALL_SURF + ["hover", "dropzone.over.bg", "dropzone.reject.bg"]]
                         + [("accent.fg", "primary")])
def test_contrast_text(fg, bg):
    assert theme.contrast(T.get(fg), T.get(bg)) >= 4.5, (fg, bg)


def test_contrast_dropzone_border():
    assert theme.contrast(T.get("dropzone.border"), T.get("input.bg")) >= 3.0


def test_qss_rules_and_parses(qtbot):
    q = theme.build_qss(T)
    for s in ('QFrame#dropzone[state="over"]', 'QPushButton[seg="true"]:checked', 'QLabel[link="true"]'):
        assert s in q
    msgs = []
    old = qInstallMessageHandler(lambda t, c, m: msgs.append(m))
    try:
        w = QMainWindow()
        qtbot.addWidget(w)
        w.setStyleSheet(q)
        w.show()
        w.grab()
    finally:
        qInstallMessageHandler(old)
    assert [m for m in msgs if "stylesheet" in m.lower() or "parse" in m.lower()] == []


def test_with_size():
    assert T.with_size(99).get("font.size") == 18
    assert T.with_size(1).get("font.size") == 8


def test_qss_has_indicator_rules():
    q = theme.build_qss(theme.load_theme())
    for sel in ("QTreeView::indicator", "QCheckBox::indicator", "QRadioButton::indicator",
                "::indicator:checked", "::indicator:unchecked", "::indicator:indeterminate"):
        assert sel in q
