import re
from collections import Counter
from pathlib import Path

from app.ui.actions import ACTIONS, MENUS

ROOT = Path(__file__).parents[2]
MN = re.compile(r"(?<!&)&(\w)")


def _mnemonics(texts):
    return [m.group(1).lower() for t in texts for m in [MN.search(t.replace("&&", ""))] if m]


def test_actions_table():
    for key, a in ACTIONS.items():
        assert a.key == key
    used = [k for _, items in MENUS for k in items if k]
    for k in used:
        assert k in ACTIONS, k
    for _, items in MENUS:
        keys = [k for k in items if k]
        ms = _mnemonics([ACTIONS[k].text for k in keys])
        assert len(ms) == len(set(ms)), (items, ms)
        assert len(ms) == len(keys)
    tops = [t for t, _ in MENUS]
    assert tops == ["&File", "&Edit", "&View", "&Help"]
    assert len(set(_mnemonics(tops))) == 4
    keys = [s.strip() for a in ACTIONS.values() for s in a.shortcut.split(",") if s.strip()]
    dup = [k for k, n in Counter(keys).items() if n > 1]
    assert dup == []


def _doc_labels():
    text = (ROOT / "docs/design/functionality.md").read_text(encoding="utf-8")
    sec = text.split("## Menus", 1)[1].split("## Keyboard", 1)[0]
    out = set()
    for line in sec.splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        label = cells[1] if len(cells) > 1 else ""
        if not label or label == "—" or label == "Item (label)":
            continue
        label = re.split(r" ▸| \(", label)[0].replace("…", "").strip()
        out.add(label.replace("&&", "\0").replace("&", "").replace("\0", "&"))
    return out


def test_menu_items_match_functionality_doc():
    used = {k for _, items in MENUS for k in items if k}
    ours = {ACTIONS[k].text.replace("…", "").replace("&&", "\0").replace("&", "").replace("\0", "&") for k in used}
    assert ours == _doc_labels()


def test_dialogs_construct(qtbot):
    from app.ui import dialogs
    from app.ui.settings import make_settings
    s = make_settings()
    p = dialogs.PreferencesDialog(s); qtbot.addWidget(p)
    p.folder.setChecked(True); p.accept()
    assert s.value("output_mode") == "folder"
    d = dialogs.ShortcutsDialog(); qtbot.addWidget(d)
    assert d.table.rowCount() > 10
    assert "MIT" in dialogs.about_text()


# ---- live window -------------------------------------------------------------------------
import pytest
from PySide6.QtCore import Qt, qInstallMessageHandler
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QCheckBox, QDockWidget, QLineEdit, QPushButton, QRadioButton, QTreeView)

from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def test_menu_titles_in_order(win):
    assert [a.text().replace("&", "") for a in win.menuBar().actions()] == ["File", "Edit", "View", "Help"]


def test_menus_have_unique_mnemonics(win):
    tops = [a.text() for a in win.menuBar().actions()]
    assert len(set(_mnemonics(tops))) == 4
    for a in win.menuBar().actions():
        ms = _mnemonics([x.text() for x in a.menu().actions() if not x.isSeparator()])
        assert len(ms) == len(set(ms)), (a.text(), ms)


def test_top_level_mnemonic_is_alt_letter(win):
    for a in win.menuBar().actions():
        letter = a.text().split("&")[1][0]
        assert QKeySequence.mnemonic(a.text()) == QKeySequence(f"Alt+{letter.upper()}")


def test_alt_key_opens_menu(win, qtbot):
    # best effort: Alt key events can be unreliable offscreen; the mnemonic assertion above is the hard check
    win.activateWindow()
    qtbot.keyClick(win.menuBar(), Qt.Key_F, Qt.AltModifier)
    act = win.menuBar().activeAction()
    if act is None:
        pytest.skip("offscreen platform did not deliver Alt+F to the menu bar")
    assert act.text().replace("&", "") == "File"


def test_docks_features_and_toggle(win):
    docks = win.findChildren(QDockWidget)
    assert {d.objectName() for d in docks} == {"outputDock", "detailsDock", "problemsDock", "previewDock"}
    for d in docks:
        f = d.features()
        assert (f & QDockWidget.DockWidgetFeature.DockWidgetMovable and f & QDockWidget.DockWidgetFeature.DockWidgetFloatable
                and f & QDockWidget.DockWidgetFeature.DockWidgetClosable)
        assert d.isVisible()
        d.toggleViewAction().trigger()
        assert not d.isVisible()
        d.toggleViewAction().trigger()
        assert d.isVisible()


def test_reset_layout_restores(win):
    for d in win.docks.values():
        d.hide()
    win.reset_layout()
    assert all(d.isVisible() for d in win.docks.values())


def test_geometry_and_state_persist(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.problems_panel.hide()
    w.set_zoom(13)
    w.close()
    w2 = MainWindow(); qtbot.addWidget(w2); w2.show()
    assert not w2.problems_panel.isVisible()
    assert w2.zoom == 13


def test_zoom_actions(win):
    base = win.zoom
    win.actions["zoom_in"].trigger(); assert win.zoom == base + 1
    win.actions["zoom_reset"].trigger(); assert win.zoom == base
    for _ in range(20):
        win.actions["zoom_out"].trigger()
    assert win.zoom == 8


def test_qss_parses_cleanly(qtbot):
    msgs = []
    old = qInstallMessageHandler(lambda t, c, m: msgs.append(m))
    try:
        w = MainWindow(); qtbot.addWidget(w); w.show(); w.grab()
    finally:
        qInstallMessageHandler(old)
    assert [m for m in msgs if "stylesheet" in m.lower() or "parse" in m.lower()] == []


def test_status_bar_and_settings_isolated(win, tmp_path):
    assert win.status_right in win.statusBar().children() or win.status_right.parent() is not None
    assert win.settings.fileName().startswith(str(tmp_path / "cfg"))


def test_every_action_has_key_and_command(win):
    from app.ui.actions import ACTIONS
    for k, a in win.actions.items():
        assert a.property("key") == k and a.property("command") == ACTIONS[k].command


def test_accessible_names(win):
    for cls in (QPushButton, QLineEdit, QTreeView, QCheckBox, QRadioButton):
        for w in win.findChildren(cls):
            if cls is QLineEdit and w.parent() is not None and w.parent().metaObject().className() == "QLineEdit":
                continue  # internal clear-button helpers
            assert w.accessibleName(), (cls.__name__, w.objectName(), getattr(w, "text", lambda: "")())


def test_tab_order_loose(win):
    win.activateWindow()
    chain, w = [], win.filter_edit
    seen = set()
    for _ in range(200):
        if w is None or id(w) in seen:
            break
        seen.add(id(w))
        chain.append(w)
        w = w.nextInFocusChain()
    names = [x.accessibleName() for x in chain]
    assert names[0] == "Filter files"
    assert names.index("Files") > 0
    assert "Convert" in names and names.index("Convert") > names.index("Overwrite existing files")
