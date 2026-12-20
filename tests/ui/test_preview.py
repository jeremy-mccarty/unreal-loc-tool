import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from app.ui.preview import EMPTY, PreviewPanel


def res(lines, path="/x/a.po", total=None, truncated=False, **kw):
    return {"path": path, "size": 1, "encoding": "utf-8", "line_ending": "lf", "total_lines": total or len(lines),
            "start_line": 1, "truncated": truncated, "lines": lines, "replaced": False, **kw}


@pytest.fixture
def panel(qtbot):
    p = PreviewPanel()
    qtbot.addWidget(p)
    p.resize(600, 400)
    p.show()
    return p


def test_empty_state(panel):
    assert panel.state == "empty" and panel.message.text() == EMPTY
    assert panel.pages.currentWidget() is panel.message


def test_error_state(panel):
    panel.set_error("file not found: /x/a.po")
    assert panel.state == "error" and "not found" in panel.message.text()
    assert panel.pages.currentWidget() is panel.message


def test_read_only_and_selectable(panel):
    panel.set_result(res(["a", "b"]))
    assert panel.editor.isReadOnly()
    panel.editor.keyClicked = None
    qt = panel.editor.textInteractionFlags()
    assert qt & Qt.TextSelectableByMouse
    panel.editor.selectAll()
    assert panel.editor.textCursor().selectedText() == "a\u2029b"
    assert panel.editor.toPlainText() == "a\nb"


def test_mono_font_from_token(panel):
    panel.set_result(res(["a"]))
    fam = panel.theme.get("font.mono").split(",")[0]
    assert fam in panel.editor.font().families() or panel.editor.font().styleHint() == QFont.Monospace


def test_gutter_grows_with_digits(panel):
    panel.set_result(res(["x"] * 9))
    w1 = panel.editor.gutter_width()
    panel.set_result(res(["x"] * 12345))
    w2 = panel.editor.gutter_width()
    assert w2 > w1
    assert panel.editor.viewportMargins().left() == w2


def test_wrap_toggle(panel):
    panel.set_wrap(False)
    assert not panel.wrap()
    panel.set_wrap(True)
    assert panel.wrap()


def test_find_next_prev_wrap_and_count(panel):
    panel.set_result(res(["Foo bar", "foo", "x FOO"]))
    panel.open_find()
    assert panel.find_bar.isVisible()
    panel.find_edit.setText("foo")
    assert panel.find_state() == {"query": "foo", "count": 3}
    assert panel.find_count.text() == "1 of 3"
    panel.find_next(); panel.find_next()
    assert panel.find_count.text() == "3 of 3"
    panel.find_next()
    assert panel.find_count.text() == "1 of 3"
    panel.find_prev()
    assert panel.find_count.text() == "3 of 3"
    assert panel.editor.textCursor().selectedText() == "FOO"
    panel.find_edit.setText("zzz")
    assert panel.find_count.text() == "No matches" and panel.find_state()["count"] == 0


def test_escape_closes_find_and_returns_focus(panel, qtbot):
    panel.set_result(res(["foo"]))
    panel.open_find()
    qtbot.keyClick(panel.find_edit, Qt.Key_Escape)
    assert not panel.find_bar.isVisible()
    assert panel.editor.hasFocus() or panel.editor.isAncestorOf(panel.focusWidget())


def test_truncation_footer_and_load_more(panel, qtbot):
    panel.set_result(res(["l"] * 5000, total=12345, truncated=True))
    assert panel.footer.text() == "Showing first 5,000 of 12,345 lines."
    assert not panel.more.isHidden()
    with qtbot.waitSignal(panel.loadMore) as sig:
        panel.more.linkActivated.emit("more")
    assert sig.args == [5001]
    panel.set_result(res(["m"] * 5000, total=12345, truncated=True), append=True)
    assert panel.editor.blockCount() == 10000
    assert panel.footer.text() == "Showing first 10,000 of 12,345 lines."
    panel.set_result(res(["z"] * 2345, total=12345), append=True)
    assert panel.editor.blockCount() == 12345 and panel.footer.text() == "" and panel.more.isHidden()


def test_meta_label(panel):
    panel.set_result(res(["a"], encoding="utf-8-sig", line_ending="crlf", replaced=True))
    t = panel.meta.text()
    assert "BOM" in t and "CRLF" in t and "1 line" in t and "replaced" in t


def _fmts(panel, n):
    b = panel.editor.document().findBlockByNumber(n)
    return [(f.start, f.length, f.format.foreground().color(), f.format.fontWeight())
            for f in b.layout().formats()]


def test_highlighter_po(panel):
    panel.set_result(res(['# comment', 'msgid "x"', '"cont"'], path="/x/a.po"))
    dim = _fmts(panel, 0)
    assert dim and dim[0][2] == panel.theme.color("text.dim")
    kw = _fmts(panel, 1)
    assert kw and kw[0][:2] == (0, 5) and kw[0][2] == panel.theme.color("accent")
    assert _fmts(panel, 2) == []


def test_highlighter_csv_header_bold(panel):
    panel.set_result(res(["key,en", "a,b"], path="/x/a.csv"))
    h = _fmts(panel, 0)
    assert h and h[0][3] == QFont.Bold
    assert _fmts(panel, 1) == []
