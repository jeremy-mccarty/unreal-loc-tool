from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from app.ui.file_model import status_right
from app.ui.main_window import MainWindow
from tests.ui.conftest import settle


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def load(win, folder, **opt):
    win.on_paths([str(folder)])
    assert settle(win)
    win.sync()


def visible_files(win):
    p, out = win.controller.proxy, []

    def walk(parent):
        for r in range(p.rowCount(parent)):
            i = p.index(r, 0, parent)
            if win.controller.model.entry_at(i) is not None:
                out.append(i)
            walk(i)
    walk(p.index(-1, -1))
    return out


def folder_mode(win, out):
    win.output_panel.path.setText(str(out)); win.output_panel.rb_folder.setChecked(True); 
    win.output_panel.optionsChanged.emit()
    win.sync()


def test_empty_state(win):
    assert win.stack.currentIndex() == 0 and win.dropzone.title.text() == "Drop CSV, PO files or a folder here"
    assert win.output_panel.summary.text() == "Nothing to convert" and not win.output_panel.btn_convert.isEnabled()
    assert win.details_panel.empty_label.text().startswith("Select a file") and win.problems_panel.empty_label.text() == "No problems."
    assert win.statusBar().currentMessage() == "Drop a folder or files to begin" and win.status_right.text() == "No files"
    assert not win.output_panel.toggle_cmd.isVisibleTo(win.output_panel)


def test_loaded_and_chips(win, samples_copy):
    load(win, samples_copy)
    assert win.stack.currentIndex() == 1 and len(visible_files(win)) == 8
    assert [b.text() for b in win.filter_bar.buttons] == ["All 8", "CSV → PO 5", "PO → CSV 3", "Needs a look 0"]
    win.filter_bar.buttons[1].click(); assert len(visible_files(win)) == 5
    win.filter_bar.buttons[2].click(); assert len(visible_files(win)) == 3
    win.filter_bar.buttons[0].click()
    win.filter_edit.setText("vo"); assert len(visible_files(win)) == 3
    win.filter_edit.clear(); assert len(visible_files(win)) == 8
    assert win.output_panel.summary.text() == "8 files ready"
    assert win.status_right.text() == "8 files | 8 selected | 0 warnings | 0 errors" == status_right(win.controller.counts())
    assert win.statusBar().currentMessage().startswith("Space toggles")
    assert win.crumb.text() == f"{samples_copy.parent.name} › samples"


def test_error_file_summary_and_problems(win, samples_copy):
    bad = samples_copy / "Content/StringTables/Game/Game.csv"
    bad.write_text("Namespace,Source,Translation,SourceLocation\nA,b,c,d\n", encoding="utf-8")
    load(win, samples_copy)
    assert win.output_panel.summary.text() == "7 files ready / 1 skipped: 1 error"
    assert win.filter_bar.buttons[3].text() == "Needs a look 1"
    pt = win.problems_panel.tree
    assert pt.topLevelItemCount() == 1 and pt.topLevelItem(0).text(2).startswith("Missing column: Key")
    assert win.problems_panel.tabs.tabText(0) == "Problems (1)"
    pt.itemDoubleClicked.emit(pt.topLevelItem(0), 0)
    assert win.controller.focus.path == str(bad)
    assert settle(win); win.sync()
    assert win.details_panel.file_label.text() == "Game.csv"
    assert any("Missing column: Key" in win.details_panel.issues.item(i).text() for i in range(win.details_panel.issues.count()))


def test_details_and_changes(win, samples_copy):
    load(win, samples_copy)
    e = win.controller.model.entries[str(samples_copy / "sample.csv")]
    win.select_path(e.path)
    assert settle(win); win.sync()
    d = win.details_panel
    assert d.file_label.text() == "sample.csv" and d.facts["Direction"].text() == "CSV → PO"
    assert d.facts["Language"].text() == "-" and d.facts["Rows"].text() == "3"
    assert d.changes.toPlainText() and d.digest.text() and "unchanged" in d.digest.text() or "rows are new" in d.digest.text()
    de = win.controller.model.entries[str(samples_copy / "Content/Localization/Game/Game.csv")]
    win.select_path(de.path); assert settle(win); win.sync()
    assert d.file_label.text() == "Game.csv" and d.facts["Rows"].text() == "2"


def test_selection_and_convert_label(win, samples_copy, tmp_path):
    load(win, samples_copy)
    folder_mode(win, tmp_path / "out")
    b = win.output_panel.btn_convert
    assert b.text() == "Convert 8 files" and b.isEnabled()
    one = str(samples_copy / "sample.csv")
    win.controller.model.set_checked(lambda e: e.path == one); win.sync()
    assert b.text() == "Convert 1 file" and win.output_panel.summary.text() == "1 file ready / 7 skipped: 7 unchecked"
    win.controller.select_none(); win.sync()
    assert not b.isEnabled() and win.output_panel.summary.text() == "Nothing selected."
    msgs = []; win.controller.message.connect(lambda t, ms: msgs.append(t))
    win.act_convert(); assert msgs == ["Nothing selected."]


def test_command_box_and_copy(win, samples_copy, tmp_path):
    load(win, samples_copy)
    folder_mode(win, tmp_path / "out")
    op = win.output_panel
    assert op.cmd_text.toPlainText().startswith("python -m app.cli run convert.batch")
    op.copyCommand.emit()
    assert QApplication.clipboard().text() == win.controller.command_text() and win.status_left == "Copied"


def test_convert_flow(win, samples_copy, tmp_path):
    out = tmp_path / "out"
    load(win, samples_copy)
    folder_mode(win, out)
    win.act_convert(); win.sync()
    assert win.output_panel.btn_convert.text() == "Stop" and win.controller.phase == "converting"
    assert settle(win); win.sync()
    c = win.controller
    assert {e.state for e in c.model.entries.values()} == {"done"} and win.problems_panel.log.topLevelItemCount() == 8
    assert win.output_panel.summary.text() == "Converted 8 files. 0 problems." and win.statusBar().currentMessage().startswith("Done")
    assert len([p for p in out.rglob("*") if p.is_file()]) == 8
    assert win.output_panel.btn_convert.text().startswith("Convert")
    assert win.problems_panel.tabs.currentIndex() == 1 and not win.progress.isVisible()


def test_overwrite_confirm(win, samples_copy, tmp_path, monkeypatch):
    out = tmp_path / "out"
    load(win, samples_copy); folder_mode(win, out)
    win.act_convert(); assert settle(win)
    win.output_panel.overwrite.setChecked(True)
    asked = []
    monkeypatch.setattr("app.ui.main_window.confirm_replace", lambda parent, n: asked.append(n) or False)
    win.act_convert(); assert asked == [8] and win.controller.phase == "done"
    monkeypatch.setattr("app.ui.main_window.confirm_replace", lambda parent, n: asked.append(n) or True)
    win.act_convert(); assert settle(win); win.sync()
    assert asked == [8, 8] and win.output_panel.summary.text() == "Converted 8 files. 0 problems."


def test_missing_last_folder_and_banner(win, tmp_path):
    win.settings.setValue("last_folder", str(tmp_path / "gone"))
    win.sync()
    assert win.dropzone.last.text() == f"The last folder is gone: {tmp_path / 'gone'}"
    (tmp_path / "e").mkdir()
    win.on_paths([str(tmp_path / "e")]); assert settle(win); win.sync()
    assert win.banner.text() == f"No .csv or .po files found in {tmp_path / 'e'}." and win.banner.isVisibleTo(win)


def test_drop_replace_vs_add(win, samples_copy):
    win.strip.pathsDropped.emit([str(samples_copy / "sample.csv")], False); assert settle(win)
    assert len(win.controller.model.entries) == 1
    win.strip.pathsDropped.emit([str(samples_copy / "sample.po")], True); assert settle(win)
    assert len(win.controller.model.entries) == 2
    win.strip.pathsDropped.emit([str(samples_copy / "sample.po")], False); assert settle(win)
    assert len(win.controller.model.entries) == 1


def test_open_dialogs(win, samples_copy, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(samples_copy))
    win.actions["open_folder"].trigger(); assert settle(win)
    assert len(win.controller.model.entries) == 8
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(samples_copy / "sample.po"), ""))
    win.actions["open_file"].trigger(); assert settle(win)
    assert list(win.controller.model.entries) == [str(samples_copy / "sample.po")]
    assert win.recent_menu.actions()[0].text() == str(samples_copy / "sample.po")


def test_edit_actions_and_zoom(win, samples_copy):
    load(win, samples_copy)
    win.actions["deselect_all"].trigger(); assert win.controller.counts()["selected"] == 0
    win.actions["select_all"].trigger(); assert win.controller.counts()["selected"] == 8
    z = win.zoom; win.actions["zoom_in"].trigger(); assert win.zoom == z + 1
    win.actions["zoom_reset"].trigger(); assert win.zoom == 10


def test_row_context_actions(win, samples_copy, tmp_path):
    load(win, samples_copy)
    e = win.controller.model.entries[str(samples_copy / "sample.csv")]
    assert win.controller.file_command(e).startswith("python -m app.cli run convert.file")
    win.controller.recheck(e); assert settle(win); assert e.state == "ready"
    folder_mode(win, tmp_path / "o")
    assert win.controller.convert(only=e) and settle(win)
    assert (tmp_path / "o" / "sample.po").is_file() and e.state == "done"
    others = [x for x in win.controller.model.entries.values() if x is not e]
    assert all(x.state == "ready" for x in others)


def test_open_2000_files_window_is_not_quadratic(win, tmp_path):
    import time
    for i in range(2000):
        d = tmp_path / "big" / f"d{i // 50:03d}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"f{i:05d}.csv").write_text("Namespace,Key,Source,Translation,SourceLocation\nN,k,s,t,\n", encoding="utf-8")
    t = time.monotonic()
    win.on_paths([str(tmp_path / "big")])
    assert settle(win, 120000)
    win.sync()
    took = time.monotonic() - t
    print(f"window open 2000 files: {took:.2f}s")
    assert len(win.controller.model.entries) == 2000
    assert took < 5, f"opening 2000 files took {took:.1f}s"


def test_duplicate_key_copy_says_skipped():
    from app.ui.file_model import FileEntry
    from app.ui.main_window import issue_lines
    e = FileEntry("/a.csv", "a.csv", "/", "csv", errors=[{"code": "duplicate_key", "message": "m", "count": 1, "keys": ["N,k"]}])
    assert issue_lines(e) == [("err", "Duplicate key N,k. This file will be skipped.")]
