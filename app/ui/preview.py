"""Read-only source preview: QPlainTextEdit + line-number gutter, light PO/CSV highlighting, find bar, truncation footer."""
import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QKeySequence, QPainter, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
                           QTextFormat, QTextOption)
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QStackedLayout, QTextEdit, QVBoxLayout,
                               QWidget)

from app.ui import theme as _theme

EMPTY = "Select a file to preview it."
MAX_MARKS = 2000          # match highlights drawn at once
PO_KEYWORD = re.compile(r"^(msgctxt|msgid_plural|msgid|msgstr(\[\d+\])?)\b")


class SourceHighlighter(QSyntaxHighlighter):
    """PO: # comments dim, msg* keywords accent. CSV: header row bold. Anything else: plain."""

    def __init__(self, document, theme):
        super().__init__(document)
        self.kind = ""
        self.set_theme(theme, rehighlight=False)

    def set_theme(self, theme, rehighlight=True):
        self.dim, self.kw, self.head = QTextCharFormat(), QTextCharFormat(), QTextCharFormat()
        self.dim.setForeground(theme.color("text.dim"))
        self.kw.setForeground(theme.color("accent"))
        self.head.setFontWeight(QFont.Bold)
        if rehighlight:
            self.rehighlight()

    def set_kind(self, kind):
        if kind != self.kind:
            self.kind = kind
            self.rehighlight()

    def highlightBlock(self, text):
        if self.kind == "po":
            if text.startswith("#"):
                self.setFormat(0, len(text), self.dim)
            else:
                m = PO_KEYWORD.match(text)
                if m:
                    self.setFormat(0, m.end(1), self.kw)
        elif self.kind == "csv" and self.currentBlock().blockNumber() == 0:
            self.setFormat(0, len(text), self.head)


class _Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self): return QSize(self.editor.gutter_width(), 0)
    def paintEvent(self, e): self.editor.paint_gutter(e)


class CodeView(QPlainTextEdit):
    """Read-only text view with the standard line-number area."""

    def __init__(self, theme):
        super().__init__()
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.gutter = _Gutter(self)
        self.theme = theme
        self.marks: list = []     # find highlights (ExtraSelections)
        self.blockCountChanged.connect(self._update_width)
        self.updateRequest.connect(self._scroll_gutter)
        self.cursorPositionChanged.connect(self._decorate)
        self.setAccessibleName("File preview")
        self.set_theme(theme)

    def set_theme(self, theme):
        self.theme = theme
        f = QFont()
        f.setFamilies(_theme.families(theme.get("font.mono")))
        f.setStyleHint(QFont.Monospace)
        f.setPointSize(int(theme.get("font.size")))
        self.setFont(f)
        self._update_width()
        self._decorate()
        self.gutter.update()

    def gutter_width(self):
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_width(self, _n=0):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self._place_gutter()

    def _place_gutter(self):
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def _scroll_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_width()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_gutter()

    def _decorate(self):
        line = QTextEdit.ExtraSelection()
        line.format.setBackground(self.theme.color("hover"))
        line.format.setProperty(QTextFormat.FullWidthSelection, True)
        line.cursor = self.textCursor()
        line.cursor.clearSelection()
        self.setExtraSelections([line] + self.marks)

    def paint_gutter(self, event):
        p = QPainter(self.gutter)
        p.fillRect(event.rect(), self.theme.color("panel.alt"))
        cur = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        n = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        h = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                p.setPen(self.theme.color("panel.fg") if n == cur else self.theme.color("text.dim"))
                p.drawText(0, top, self.gutter.width() - 6, h, Qt.AlignRight, str(n + 1))
            block = block.next()
            top, bottom, n = bottom, bottom + round(self.blockBoundingRect(block).height()), n + 1
        p.end()


class _Edit(QLineEdit):
    """Find field: Enter/Shift+Enter step, Esc closes (claims the key so the window's Esc does not also fire)."""
    escaped, stepped = Signal(), Signal(bool)

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride and e.key() == Qt.Key_Escape:
            e.accept()
            return True
        if e.type() == QEvent.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.escaped.emit()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.stepped.emit(bool(e.modifiers() & Qt.ShiftModifier))
                return True
        return super().event(e)


class PreviewPanel(QWidget):
    loadMore = Signal(int)        # first line still to fetch (1-based)

    def __init__(self, theme=None, parent=None):
        super().__init__(parent)
        self.theme = theme or _theme.load_theme()
        self.state = "empty"      # empty | error | content
        self.total = 0
        self.truncated = False
        self.path = ""
        self.matches: list = []   # start offsets of find hits
        self.match = -1
        self.setAccessibleName("Preview")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        self.find_bar = QWidget(); fl = QHBoxLayout(self.find_bar); fl.setContentsMargins(6, 4, 6, 4)
        self.find_edit = _Edit(); self.find_edit.setPlaceholderText("Find in preview"); self.find_edit.setClearButtonEnabled(True)
        self.find_edit.setAccessibleName("Find in preview")
        self.btn_prev = QPushButton("Prev"); self.btn_prev.setAccessibleName("Previous match")
        self.btn_next = QPushButton("Next"); self.btn_next.setAccessibleName("Next match")
        self.find_count = QLabel(""); self.find_count.setProperty("dim", True); self.find_count.setAccessibleName("Match count")
        for w in (self.find_edit,):
            fl.addWidget(w, 1)
        for w in (self.btn_prev, self.btn_next, self.find_count):
            fl.addWidget(w)
        self.find_bar.hide()
        outer.addWidget(self.find_bar)

        self.editor = CodeView(self.theme)
        self.highlighter = SourceHighlighter(self.editor.document(), self.theme)
        self.message = QLabel(EMPTY); self.message.setAlignment(Qt.AlignCenter); self.message.setWordWrap(True)
        self.message.setProperty("dim", True); self.message.setAccessibleName("Preview message")
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        host = QWidget(); self.pages = QStackedLayout(host)
        self.pages.addWidget(self.message); self.pages.addWidget(self.editor)
        outer.addWidget(host, 1)

        self.foot = QWidget(); gl = QHBoxLayout(self.foot); gl.setContentsMargins(8, 3, 8, 3)
        self.footer = QLabel(""); self.footer.setProperty("dim", True); self.footer.setAccessibleName("Preview truncation")
        self.more = QLabel(f'<a href="more" style="color:{self.theme.get("link")}; text-decoration:none">Load more</a>')
        self.more.setProperty("link", True); self.more.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.more.setFocusPolicy(Qt.StrongFocus); self.more.setAccessibleName("Load more")
        self.meta = QLabel(""); self.meta.setProperty("dim", True); self.meta.setProperty("mono", True)
        self.meta.setAccessibleName("Preview file info")
        gl.addWidget(self.footer); gl.addWidget(self.more); gl.addStretch(1); gl.addWidget(self.meta)
        outer.addWidget(self.foot)

        self.more.linkActivated.connect(lambda _h: self.loadMore.emit(self.editor.blockCount() + 1))
        self.find_edit.textChanged.connect(self._requery)
        self.find_edit.escaped.connect(self.close_find)
        self.find_edit.stepped.connect(lambda back: self.find_prev() if back else self.find_next())
        self.btn_next.clicked.connect(lambda: self.find_next())
        self.btn_prev.clicked.connect(lambda: self.find_prev())
        self.editor.installEventFilter(self)
        QShortcut(QKeySequence("F3"), self, activated=self.find_next)
        QShortcut(QKeySequence("Shift+F3"), self, activated=self.find_prev)
        self.set_empty()

    # ---- theme / wrap
    def set_theme(self, theme):
        self.theme = theme
        self.editor.set_theme(theme)
        self.highlighter.set_theme(theme)
        self.more.setText(f'<a href="more" style="color:{theme.get("link")}; text-decoration:none">Load more</a>')

    def set_wrap(self, on):
        self.editor.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.editor.setLineWrapMode(QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)

    def wrap(self) -> bool:
        return self.editor.lineWrapMode() == QPlainTextEdit.WidgetWidth

    # ---- states
    def _show(self, state, text="", tone=None):
        self.state = state
        self.message.setText(text); self.message.setProperty("tone", tone)
        self.message.setProperty("dim", tone is None)
        self.message.style().unpolish(self.message); self.message.style().polish(self.message)
        self.pages.setCurrentWidget(self.editor if state == "content" else self.message)
        if state != "content":
            self.editor.setPlainText("")
            self.footer.setText(""); self.more.hide(); self.meta.setText("")
            self.total, self.truncated, self.path = 0, False, "" if state == "empty" else self.path
            self.close_find(refocus=False)

    def set_empty(self):
        self._show("empty", EMPTY)

    def set_error(self, text):
        self._show("error", text, tone="err")

    def set_result(self, r, append=False):
        """r: a file.preview result. append=True adds its lines after the current ones (Load more)."""
        self._show("content")
        self.path, self.total, self.truncated = r["path"], r["total_lines"], r["truncated"]
        self.highlighter.set_kind("po" if r["path"].lower().endswith(".po") else "csv" if r["path"].lower().endswith(".csv") else "")
        text = "\n".join(r["lines"])
        if append and self.editor.document().characterCount() > 1:
            c = QTextCursor(self.editor.document()); c.movePosition(QTextCursor.End)
            c.insertText("\n" + text)
        else:
            self.editor.setPlainText(text)
            self.editor.moveCursor(QTextCursor.Start)
        shown = self.editor.blockCount() if self.editor.toPlainText() else 0
        self.footer.setText(f"Showing first {shown:,} of {self.total:,} lines." if self.truncated else "")
        self.more.setVisible(self.truncated)
        enc = "UTF-8 BOM" if r["encoding"] == "utf-8-sig" else "UTF-8"
        le = {"lf": "LF", "crlf": "CRLF", "mixed": "mixed endings", "none": "no line ends"}[r["line_ending"]]
        self.meta.setText(" · ".join([enc, le, f"{self.total:,} line{'s' * (self.total != 1)}"]
                                     + (["invalid bytes replaced"] if r.get("replaced") else [])))
        self._requery()

    # ---- find
    def open_find(self):
        self.find_bar.show()
        self.find_edit.setFocus(); self.find_edit.selectAll()

    def close_find(self, refocus=True):
        was = self.find_bar.isVisible()
        self.find_bar.hide()
        self.editor.marks = []
        self.editor._decorate()
        if was and refocus:
            self.editor.setFocus()

    def _requery(self, *_):
        q = self.find_edit.text().lower()
        self.matches, self.match = [], -1
        if q and self.state == "content":
            hay, i = self.editor.toPlainText().lower(), 0
            while True:
                i = hay.find(q, i)
                if i < 0:
                    break
                self.matches.append(i)
                i += max(1, len(q))
        self._paint_marks()
        if self.matches:
            pos = self.editor.textCursor().selectionStart()
            self._goto(next((k for k, m in enumerate(self.matches) if m >= pos), 0))
        else:
            self._label()

    def _paint_marks(self):
        n, out = len(self.find_edit.text()), []
        for m in self.matches[:MAX_MARKS]:
            s = QTextEdit.ExtraSelection()
            s.format.setBackground(QColor(self.theme.get("selection.bg")))
            s.cursor = QTextCursor(self.editor.document())
            s.cursor.setPosition(m); s.cursor.setPosition(m + n, QTextCursor.KeepAnchor)
            out.append(s)
        self.editor.marks = out
        self.editor._decorate()

    def _goto(self, k):
        self.match = k
        n = len(self.find_edit.text())
        c = QTextCursor(self.editor.document())
        c.setPosition(self.matches[k]); c.setPosition(self.matches[k] + n, QTextCursor.KeepAnchor)
        self.editor.setTextCursor(c)
        self.editor.centerCursor()
        self._label()

    def _label(self):
        if not self.find_edit.text():
            self.find_count.setText("")
        elif not self.matches:
            self.find_count.setText("No matches")
        else:
            self.find_count.setText(f"{self.match + 1} of {len(self.matches)}")

    def find_next(self):
        if self.matches:
            self._goto((self.match + 1) % len(self.matches))

    def find_prev(self):
        if self.matches:
            self._goto((self.match - 1) % len(self.matches))

    def find_state(self) -> dict:
        return {"query": self.find_edit.text(), "count": len(self.matches)}

    def eventFilter(self, obj, e):
        if obj is self.editor and self.find_bar.isVisible() and e.type() in (QEvent.ShortcutOverride, QEvent.KeyPress) \
                and e.key() == Qt.Key_Escape:
            if e.type() == QEvent.KeyPress:
                self.close_find()
            else:
                e.accept()
            return True
        return super().eventFilter(obj, e)
