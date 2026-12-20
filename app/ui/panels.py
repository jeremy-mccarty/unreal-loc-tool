"""Static panel widgets (no data wiring): filter bar, Output & Run, Details, Problems."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDockWidget, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QStackedLayout, QTabWidget, QToolButton, QTreeWidget,
                               QVBoxLayout, QWidget)

from app.ui import theme as _theme

CHIPS = [("all", "All"), ("csv_po", "CSV → PO"), ("po_csv", "PO → CSV"), ("attention", "Needs a look")]


def _link(text, key):
    color = _theme.load_theme().get("link")   # rich-text anchors ignore both QSS colour and palette here
    lbl = QLabel(f'<a href="{key}" style="color:{color}; text-decoration:none">{text}</a>')
    lbl.setProperty("link", True)
    lbl.setTextInteractionFlags(Qt.TextBrowserInteraction)
    lbl.setFocusPolicy(Qt.StrongFocus)
    lbl.setAccessibleName(text)
    return lbl


class FilterBar(QWidget):
    chipChanged = Signal(str)
    selectAll = Signal()
    noneSelected = Signal()
    onlyReady = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        self.buttons = []
        for i, (cid, label) in enumerate(CHIPS):
            b = QPushButton(label)
            b.setCheckable(True); b.setProperty("seg", "first" if i == 0 else "last" if i == len(CHIPS) - 1 else "true")
            b.setProperty("chip", cid); b.setAccessibleName(f"Filter: {label}")
            b.setChecked(i == 0)
            self.group.addButton(b); self.buttons.append(b); lay.addWidget(b)
            b.toggled.connect(lambda on, c=cid: on and self.chipChanged.emit(c))
        lay.addSpacing(16)
        self.links = [_link("Select all", "all"), _link("none", "none"), _link("only ready", "ready")]
        sigs = (self.selectAll, self.noneSelected, self.onlyReady)
        for lbl, sig in zip(self.links, sigs):
            lbl.linkActivated.connect(lambda _h, s=sig: s.emit())
            lay.addWidget(lbl); lay.addSpacing(8)
        lay.addStretch(1)
        self.set_counts(0, 0, 0, 0)

    def set_counts(self, all_, csv, po, attention):
        for b, (_, label), n in zip(self.buttons, CHIPS, (all_, csv, po, attention)):
            b.setText(f"{label} {n}")

    def set_chip(self, cid):
        for b in self.buttons:
            if b.property("chip") == cid:
                b.setChecked(True)


class OutputRunPanel(QDockWidget):
    optionsChanged = Signal()
    chooseOutput = Signal()
    convertClicked = Signal()
    openOutput = Signal()
    copyCommand = Signal()

    def __init__(self, parent=None):
        super().__init__("Output && Run", parent)  # && renders as one &
        box = QWidget(); lay = QVBoxLayout(box); lay.setSpacing(6)
        self.rb_beside = QRadioButton("Next to each source file"); self.rb_beside.setChecked(True)
        self.rb_folder = QRadioButton("In one folder")
        self.path = QLineEdit(); self.path.setProperty("mono", True); self.path.setPlaceholderText("Output folder")
        self.btn_choose = QPushButton("Choose…")
        self.skip = QCheckBox("Skip files with errors"); self.skip.setChecked(True)
        self.overwrite = QCheckBox("Overwrite existing files")
        for w, n in ((self.rb_beside, "Output next to each source file"), (self.rb_folder, "Output in one folder"),
                     (self.path, "Output folder path"), (self.btn_choose, "Choose output folder"),
                     (self.skip, "Skip files with errors"), (self.overwrite, "Overwrite existing files")):
            w.setAccessibleName(n)
        row = QHBoxLayout(); row.addWidget(self.path, 1); row.addWidget(self.btn_choose)
        for w in (self.rb_beside, self.rb_folder):
            lay.addWidget(w)
        lay.addLayout(row); lay.addWidget(self.skip); lay.addWidget(self.overwrite)
        head = QLabel("Selection"); head.setProperty("dim", True); lay.addWidget(head)
        grid = QGridLayout(); self.count_labels = []
        for i, name in enumerate(("Files", "Selected", "Warnings", "Errors")):
            k = QLabel(name); k.setProperty("dim", True)
            v = QLabel("0"); v.setProperty("mono", True); v.setAccessibleName(f"{name} count")
            grid.addWidget(k, i, 0); grid.addWidget(v, i, 1, Qt.AlignRight); self.count_labels.append(v)
        lay.addLayout(grid)
        self.summary = QLabel("Nothing to convert"); self.summary.setWordWrap(True); self.summary.setAccessibleName("Run summary")
        lay.addWidget(self.summary)
        self.toggle_cmd = QToolButton(); self.toggle_cmd.setText("Show as command"); self.toggle_cmd.setCheckable(True)
        self.toggle_cmd.setArrowType(Qt.RightArrow); self.toggle_cmd.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_cmd.setAccessibleName("Show as command")
        self.cmd_text = QPlainTextEdit(); self.cmd_text.setReadOnly(True); self.cmd_text.setMaximumHeight(110)
        self.cmd_text.setLineWrapMode(QPlainTextEdit.WidgetWidth); self.cmd_text.setAccessibleName("Command")
        self.btn_copy = QPushButton("Copy command"); self.btn_copy.setAccessibleName("Copy command")
        for w in (self.cmd_text, self.btn_copy):
            w.setVisible(False)
        self.toggle_cmd.toggled.connect(self._toggle)
        lay.addWidget(self.toggle_cmd); lay.addWidget(self.cmd_text); lay.addWidget(self.btn_copy)
        self.toggle_cmd.setVisible(False)
        lay.addStretch(1)
        bottom = QHBoxLayout()
        self.btn_convert = QPushButton("Convert"); self.btn_convert.setProperty("primary", True); self.btn_convert.setEnabled(False)
        self.btn_convert.setAccessibleName("Convert")
        self.btn_open = QPushButton("Open Output"); self.btn_open.setAccessibleName("Open output folder")
        bottom.addWidget(self.btn_convert, 1); bottom.addWidget(self.btn_open)
        lay.addLayout(bottom)
        scroll = QScrollArea(); scroll.setWidget(box); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.setWidget(scroll)   # scrolls instead of forcing a tall minimum height on the window
        for w in (self.rb_beside, self.rb_folder, self.skip, self.overwrite):
            w.toggled.connect(lambda _c: self.optionsChanged.emit())
        self.path.editingFinished.connect(self.optionsChanged)
        self.btn_choose.clicked.connect(self.chooseOutput); self.btn_convert.clicked.connect(self.convertClicked)
        self.btn_open.clicked.connect(self.openOutput); self.btn_copy.clicked.connect(self.copyCommand)
        self._cmd = ""

    def _toggle(self, on):
        self.toggle_cmd.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.cmd_text.setVisible(on and bool(self._cmd)); self.btn_copy.setVisible(on and bool(self._cmd))

    def options(self) -> dict:  # becomes controller.Options in B4
        return {"output_mode": "folder" if self.rb_folder.isChecked() else "beside", "output_dir": self.path.text(),
                "skip_errors": self.skip.isChecked(), "overwrite": self.overwrite.isChecked()}

    def set_counts(self, files, selected, warnings, errors):
        for lbl, n in zip(self.count_labels, (files, selected, warnings, errors)):
            lbl.setText(str(n))

    def set_summary(self, text): self.summary.setText(text)

    def set_command(self, text):
        self._cmd = text
        self.cmd_text.setPlainText(text)
        self.toggle_cmd.setVisible(bool(text))
        self._toggle(self.toggle_cmd.isChecked())

    def set_convert(self, label, enabled, stop=False):
        self.btn_convert.setText(label); self.btn_convert.setEnabled(enabled)
        self.btn_convert.setAccessibleName(label); self.btn_convert.setProperty("stop", stop)


class DetailsPanel(QDockWidget):
    EMPTY = "Select a file to see its details, issues and changes."

    def __init__(self, parent=None):
        super().__init__("Details", parent)
        self.tabs = QTabWidget(); self.tabs.setAccessibleName("Details tabs")
        page = QWidget(); pl = QVBoxLayout(page)
        self.empty_label = QLabel(self.EMPTY); self.empty_label.setWordWrap(True); self.empty_label.setProperty("dim", True)
        self.content = QWidget(); cl = QVBoxLayout(self.content); cl.setContentsMargins(0, 0, 0, 0)
        self.file_label = QLabel(); self.file_label.setProperty("mono", True); self.file_label.setAccessibleName("File name")
        self.file_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(self.file_label)
        grid = QGridLayout(); self.facts = {}
        for i, name in enumerate(("Direction", "Language", "Rows", "Output")):
            k = QLabel(name); k.setProperty("dim", True)
            v = QLabel("-"); v.setProperty("mono", True); v.setWordWrap(True); v.setAccessibleName(name)
            grid.addWidget(k, i, 0, Qt.AlignTop); grid.addWidget(v, i, 1); self.facts[name] = v
        grid.setColumnStretch(1, 1)
        cl.addLayout(grid)
        h1 = QLabel("Issues"); h1.setProperty("dim", True); cl.addWidget(h1)
        self.issues = QListWidget(); self.issues.setAccessibleName("Issues"); self.issues.setWordWrap(True); cl.addWidget(self.issues, 1)
        h2 = QLabel("Changes"); h2.setProperty("dim", True); cl.addWidget(h2)
        self.digest = QLabel(); self.digest.setWordWrap(True); self.digest.setAccessibleName("Changes digest"); cl.addWidget(self.digest)
        self.content.setVisible(False)
        pl.addWidget(self.empty_label); pl.addWidget(self.content, 1)
        self.changes = QPlainTextEdit(); self.changes.setReadOnly(True); self.changes.setAccessibleName("Changes")
        self.tabs.addTab(page, "Details"); self.tabs.addTab(self.changes, "Changes")
        self.setWidget(self.tabs)

    def set_empty(self, empty: bool):
        self.empty_label.setVisible(empty); self.content.setVisible(not empty)


class ProblemsPanel(QDockWidget):
    EMPTY = "No problems."

    def __init__(self, parent=None):
        super().__init__("Problems", parent)
        self.tabs = QTabWidget(); self.tabs.setAccessibleName("Problems tabs")
        holder = QWidget(); st = QStackedLayout(holder)
        self.empty_label = QLabel(self.EMPTY); self.empty_label.setAlignment(Qt.AlignCenter); self.empty_label.setProperty("dim", True)
        self.tree = QTreeWidget(); self.tree.setColumnCount(4); self.tree.setHeaderLabels(["", "File", "Message", ""])
        self.tree.setRootIsDecorated(False); self.tree.setAccessibleName("Problems")
        st.addWidget(self.empty_label); st.addWidget(self.tree); self._stack = st
        self.log = QTreeWidget(); self.log.setColumnCount(3); self.log.setHeaderLabels(["", "File", "Result"])
        self.log.setRootIsDecorated(False); self.log.setAccessibleName("Run log")
        self.tabs.addTab(holder, "Problems"); self.tabs.addTab(self.log, "Run log")
        self.setWidget(self.tabs)
        self.set_empty(True)

    def set_empty(self, empty: bool):
        self._stack.setCurrentWidget(self.empty_label if empty else self.tree)
