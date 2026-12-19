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
