import pytest
from PySide6.QtWidgets import QPushButton

from app.ui import theme
from app.ui.panels import DetailsPanel, FilterBar, OutputRunPanel, ProblemsPanel


def styled(qtbot, w):
    qtbot.addWidget(w)
    w.setStyleSheet(theme.build_qss(theme.load_theme()))
    w.show()
    return w


def test_filter_bar_counts_and_chips(qtbot):
    f = styled(qtbot, FilterBar())
    f.set_counts(14, 9, 5, 4)
    assert [b.text() for b in f.buttons] == ["All 14", "CSV → PO 9", "PO → CSV 5", "Needs a look 4"]
    got = []
    f.chipChanged.connect(got.append)
    f.buttons[1].click()
    assert got == ["csv_po"]
    assert [b.isChecked() for b in f.buttons] == [False, True, False, False]
    f.buttons[3].click()
    assert got == ["csv_po", "attention"] and sum(b.isChecked() for b in f.buttons) == 1


def test_filter_links_emit(qtbot):
    f = styled(qtbot, FilterBar())
    got = []
    f.selectAll.connect(lambda: got.append("all")); f.noneSelected.connect(lambda: got.append("none"))
    f.onlyReady.connect(lambda: got.append("ready"))
    for lbl in f.links:
        lbl.linkActivated.emit("x")
    assert got == ["all", "none", "ready"]
    assert [(f'href="{k}"' in l.text(), t in l.text()) for l, k, t in zip(f.links, ("all", "none", "ready"), ("Select all", "none", "only ready"))] == [(True, True)] * 3


def test_output_panel_defaults_and_convert(qtbot):
    p = styled(qtbot, OutputRunPanel())
    o = p.options()
    assert (o["output_mode"], o["skip_errors"], o["overwrite"]) == ("beside", True, False)
    p.set_convert("Convert 12 files", True)
    assert p.btn_convert.text() == "Convert 12 files" and p.btn_convert.isEnabled()
    p.set_convert("Stop", True, stop=True)
    assert p.btn_convert.text() == "Stop"
    p.set_convert("Convert", False)
    assert not p.btn_convert.isEnabled()
    got = []
    p.optionsChanged.connect(lambda: got.append(1))
    p.rb_folder.setChecked(True)
    assert got and p.options()["output_mode"] == "folder"
    p.set_counts(14, 12, 3, 1)
    assert [l.text() for l in p.count_labels] == ["14", "12", "3", "1"]


def test_command_box(qtbot):
    p = styled(qtbot, OutputRunPanel())
    p.set_command("python -m app.cli run x")
    assert p.cmd_text.toPlainText() == "python -m app.cli run x"
    p.toggle_cmd.setChecked(True)
    assert p.cmd_text.isVisible()
    p.toggle_cmd.setChecked(False)
    assert not p.cmd_text.isVisible()


def test_details_and_problems_empty(qtbot):
    d = styled(qtbot, DetailsPanel())
    assert d.empty_label.text() == "Select a file to see its details, issues and changes."
    assert [d.tabs.tabText(i) for i in range(d.tabs.count())] == ["Details", "Changes"]
    p = styled(qtbot, ProblemsPanel())
    assert p.empty_label.text() == "No problems."
    assert [p.tabs.tabText(i) for i in range(p.tabs.count())] == ["Problems", "Run log"]
    assert p.tree.columnCount() == 4


@pytest.mark.parametrize("cls", [FilterBar, OutputRunPanel, DetailsPanel, ProblemsPanel])
def test_buttons_have_accessible_names(qtbot, cls):
    w = styled(qtbot, cls())
    for b in w.findChildren(QPushButton):
        assert b.accessibleName(), b.text()
