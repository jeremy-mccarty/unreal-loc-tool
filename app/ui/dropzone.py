"""Drop target: one widget, large (empty page) or compact 54px strip (loaded)."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

IDLE = ("Drop CSV, PO files or a folder here", "Subfolders are included. Only .csv and .po files are used.")
BAD = ("Can't use this", "Only .csv and .po files or folders")
_QWIDGETSIZE_MAX = 16777215


def classify(urls) -> tuple:
    """-> (accepted local paths, ignored count). Accepted: existing dir, or any path ending .csv/.po."""
    ok, bad = [], 0
    for u in urls:
        p = u.toLocalFile() if hasattr(u, "toLocalFile") else str(u)
        if p.startswith("~"):
            p = str(Path(p).expanduser())
        if p and (Path(p).is_dir() or Path(p).suffix.lower() in (".csv", ".po")):
            ok.append(p)
        else:
            bad += 1
    return ok, bad


def copy_for(ok, bad, compact, shift) -> tuple:
    if not ok:
        return BAD
    files = [p for p in ok if not Path(p).is_dir()]
    if not files:
        sub = "Release to scan this folder" if len(ok) == 1 else f"Release to scan {len(ok)} folders"
    else:
        sub = f"Release to load {len(files)} file{'s' * (len(files) != 1)}"
    if bad:
        sub += f". {bad} unsupported item{'s' * (bad != 1)} will be ignored."
    if compact:
        return ("Drop to add" if shift else "Drop to replace", sub if shift else "Shift: drop to add")
    return ("Drop to open", sub)


class DropZone(QFrame):
    pathsDropped = Signal(list, bool)       # paths, add (Shift held)
    folderRequested = Signal()
    fileRequested = Signal()
    lastRequested = Signal()       # "Last folder" link clicked

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropzone"); self.setAcceptDrops(True); self.setFocusPolicy(Qt.StrongFocus)
        self.setProperty("state", "idle"); self.setProperty("compact", False)
        self.setAccessibleName("Drop zone")
        self.title, self.sub, self.path, self.last = QLabel(), QLabel(), QLabel(), QLabel()
        self.sub.setProperty("role", "hint"); self.title.setProperty("role", "hint")
        self.path.setProperty("mono", True); self.path.setProperty("dim", True)
        self.last.setProperty("link", True); self.last.setProperty("mono", True); self.last.hide()
        self.last.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        self.last.linkActivated.connect(lambda _l: self.lastRequested.emit())
        self.btn_folder, self.btn_file = QPushButton("Open Folder…"), QPushButton("Open File…")
        self.btn_folder.setProperty("primary", True)
        self.btn_folder.clicked.connect(self.folderRequested); self.btn_file.clicked.connect(self.fileRequested)
        for w, n in ((self.title, "Drop zone title"), (self.sub, "Drop zone hint"), (self.path, "Current path"),
                     (self.last, "Last folder"), (self.btn_folder, "Open Folder"), (self.btn_file, "Open File")):
            w.setAccessibleName(n)
        self.title.setAlignment(Qt.AlignCenter); self.sub.setAlignment(Qt.AlignCenter); self.last.setAlignment(Qt.AlignCenter)
        self.path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._full_path = ""
        self._big, self._row = QWidget(), QWidget()
        self._bl, self._rl = QVBoxLayout(self._big), QHBoxLayout(self._row)
        self._bl.setContentsMargins(24, 24, 24, 24); self._bl.setSpacing(8)
        self._rl.setContentsMargins(12, 4, 12, 4); self._rl.setSpacing(10)
        self._btns = QHBoxLayout()
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._big); outer.addWidget(self._row)
        self._arrange(False)
        self.reset()

    def _arrange(self, compact):
        if compact:
            self.btn_folder.setText("Folder…"); self.btn_file.setText("File…")
            self._rl.addWidget(self.title); self._rl.addWidget(self.path, 1)
            self._rl.addWidget(self.btn_folder); self._rl.addWidget(self.btn_file)
            self.title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        else:
            self.btn_folder.setText("Open Folder…"); self.btn_file.setText("Open File…")
            while self._bl.count():
                self._bl.takeAt(0)
            self._bl.addStretch(1)
            self._bl.addWidget(self.title); self._bl.addWidget(self.sub)
            row = QHBoxLayout(); row.addStretch(1); row.addWidget(self.btn_folder); row.addWidget(self.btn_file); row.addStretch(1)
            self._bl.addLayout(row); self._bl.addWidget(self.last); self._bl.addStretch(1)
            self.title.setAlignment(Qt.AlignCenter)
        self._big.setVisible(not compact); self._row.setVisible(compact)
        self.sub.setVisible(not compact)

    def set_state(self, state):
        if self.property("state") != state:
            self.setProperty("state", state); self.style().unpolish(self); self.style().polish(self); self.update()

    def set_compact(self, on):
        on = bool(on)
        if on == bool(self.property("compact")):
            return
        self.setProperty("compact", on)
        if on:
            self.setFixedHeight(54)
        else:
            self.setMinimumHeight(0); self.setMaximumHeight(_QWIDGETSIZE_MAX)
        self._arrange(on)
        self.style().unpolish(self); self.style().polish(self)

    def set_path(self, text):
        self._full_path = text or ""
        self.path.setToolTip(self._full_path)
        self._elide()

    def set_last(self, text, link=True):
        self.last.setVisible(bool(text))
        self.last.setText(f"Last folder: <a href=\"#\">{text}</a>" if link else text)

    def _elide(self):
        w = self.path.width() if self.path.width() > 20 else 200
        self.path.setText(self.path.fontMetrics().elidedText(self._full_path, Qt.ElideMiddle, w))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._full_path:
            self._elide()

    def reset(self): self.set_state("idle"); self.title.setText(IDLE[0]); self.sub.setText(IDLE[1])

    def preview(self, urls, shift=False) -> str:
        ok, bad = classify(urls)
        title, sub = copy_for(ok, bad, self.property("compact"), shift)
        self.title.setText(title); self.sub.setText(sub)
        self.set_state("over" if ok else "bad"); return self.property("state")

    @staticmethod
    def _shift(e): return bool((e.modifiers() | QGuiApplication.keyboardModifiers()) & Qt.ShiftModifier)

    def dragEnterEvent(self, e):
        if self.preview(e.mimeData().urls(), self._shift(e)) == "over": e.acceptProposedAction()
        else: e.ignore()

    def dragLeaveEvent(self, e): self.reset(); e.accept()

    def dropEvent(self, e):
        ok, _ = classify(e.mimeData().urls()); shift = self._shift(e)
        self.reset()
        if ok: e.acceptProposedAction(); self.pathsDropped.emit(ok, shift)
        else: e.ignore()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space): self.folderRequested.emit()
        else: super().keyPressEvent(e)
