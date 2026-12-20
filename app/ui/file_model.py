"""File tree model: one FileEntry per file, folder grouping, filter proxy, and the status/summary strings."""
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel

COLS = ["File", "Direction", "Lang", "Rows", "Status"]   # checkbox lives in the File column (Qt tree norm): 5 columns, not 6
ROLE = Qt.UserRole + 1
GLYPH = {"ready": "●", "warn": "▲", "error": "✕", "done": "●", "failed": "✕", "pending": "…", "skipped": "–"}
TONE = {"ready": "ok", "done": "ok", "warn": "warn", "error": "err", "failed": "err"}


@dataclass
class FileEntry:
    path: str
    rel: str
    root: str
    kind: str                 # "csv" | "po"
    state: str = "pending"    # pending ready warn error done failed skipped
    rows: int = 0
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    checked: bool = True
    output: str = ""
    output_exists: bool = False
    failure: str = ""
    collision: str = ""       # rel of another input that maps to the same output (never run)
    diff: dict | None = None

    @property
    def direction(self):
        return "CSV → PO" if self.kind == "csv" else "PO → CSV"

    @property
    def lang(self):
        return lang_tag(PurePosixPath(self.rel).stem)


def lang_tag(stem):
    m = re.search(r"_([a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)$", stem)
    return m.group(1) if m else "-"


def _n(count, noun):
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def status_text(e, overwrite=False) -> str:
    if e.state == "pending":
        return "Checking…"
    if e.state == "done":
        return "Done"
    if e.state == "failed":
        return f"Failed: {e.failure}"
    if e.state == "skipped":
        return "Skipped"
    if e.errors:
        i = e.errors[0]
        if i["code"] == "bad_format":
            m = re.search(r"missing CSV column\(s\) \[(.+?)\]", i["message"])
            return f"Missing column: {m.group(1).replace(chr(39), '')}" if m else ("Not a PO file" if e.kind == "po" else "Unreadable CSV")
        return _n(i["count"], i["code"].replace("_", " "))
    if e.collision:
        return f"Output collides with {e.collision}"
    if e.output_exists and not overwrite:
        return "Output exists"
    if e.warnings:
        i = e.warnings[0]
        return f"{i['count']} {i['code']}"
    return "Ready"


def chip_match(e, chip) -> bool:
    if chip == "csv_po":
        return e.kind == "csv"
    if chip == "po_csv":
        return e.kind == "po"
    if chip == "attention":
        return e.state in ("warn", "error", "failed")
    return True


def counts(entries) -> dict:
    es = list(entries)
    return {"files": len(es), "selected": sum(e.checked for e in es),
            "warnings": sum(e.state == "warn" for e in es), "errors": sum(e.state in ("error", "failed") for e in es),
            "csv": sum(e.kind == "csv" for e in es), "po": sum(e.kind == "po" for e in es),
            "attention": sum(e.state in ("warn", "error", "failed") for e in es)}


def summary_text(entries, skip_errors=True) -> str:
    es = list(entries)
    if not es:
        return "Nothing to convert"
    ready = sum(e.checked and e.state != "error" for e in es)
    if ready == 0:
        return "Nothing selected."
    text = _n(ready, "file") + " ready"
    errs = sum(e.state == "error" for e in es)
    unchecked = sum((not e.checked) and e.state != "error" for e in es)
    parts = [p for p in ((f"{errs} error" + "s" * (errs != 1)) if errs else "",
                         f"{unchecked} unchecked" if unchecked else "") if p]
    if parts:
        text += f" / {errs + unchecked} skipped: " + ", ".join(parts)
    return text


def run_summary(results) -> str:
    total = len(results)
    failed = sum(not r.get("ok") for r in results)
    if failed:
        return f"Converted {total - failed} of {total} files. {failed} failed."
    return f"Converted {_n(total, 'file')}. 0 problems."


def status_right(c) -> str:
    return f"{_n(c['files'], 'file')} | {c['selected']} selected | {_n(c['warnings'], 'warning')} | {_n(c['errors'], 'error')}"


def _tone_color(theme, tone):
    return QColor(theme.get(tone)) if theme else None


class FileModel(QStandardItemModel):
    def __init__(self, theme=None, parent=None):
        super().__init__(0, len(COLS), parent)
        self.setHorizontalHeaderLabels(COLS)
        self.theme, self.overwrite, self.locked = theme, False, False   # locked: no check toggling (during a run)
        self.entries: dict = {}
        self.items: dict = {}       # path -> col0 item
        self._folders: dict = {}    # rel dir -> col0 item
        self._busy = False
        self.itemChanged.connect(self._on_item_changed)

    def flags(self, index):
        f = super().flags(index)
        return f & ~Qt.ItemIsUserCheckable if self.locked else f

    # ---- structure
    def _folder(self, rel_dir):
        if rel_dir in self._folders:
            return self._folders[rel_dir]
        p = PurePosixPath(rel_dir)
        parent = self._folder(str(p.parent)) if str(p.parent) != "." else self.invisibleRootItem()
        it = QStandardItem(p.name)
        it.setFlags(Qt.ItemIsEnabled)
        it.setCheckable(True); it.setAutoTristate(True)
        it.setCheckState(Qt.Checked)
        it.setData(rel_dir, Qt.AccessibleTextRole)
        parent.appendRow([it] + [self._plain("") for _ in COLS[1:]])
        self._folders[rel_dir] = it
        return it

    @staticmethod
    def _plain(text):
        it = QStandardItem(text)
        it.setFlags(Qt.ItemIsEnabled)
        return it

    def add_entries(self, entries):
        self._busy = True
        try:
            for e in entries:
                if e.path in self.entries:
                    continue
                self.entries[e.path] = e
                parent_rel = str(PurePosixPath(e.rel).parent)
                parent = self._folder(parent_rel) if parent_rel != "." else self.invisibleRootItem()
                first = QStandardItem()
                first.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                first.setData(e, ROLE)
                row = [first] + [self._plain("") for _ in COLS[1:]]
                for c in row[1:]:
                    c.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    c.setData(e, ROLE)
                parent.appendRow(row)
                self.items[e.path] = first
                self._fill(e)
            self._recompute_folders()
        finally:
            self._busy = False

    def _recompute_folders(self):
        for it in reversed(list(self._folders.values())):   # children before parents
            states = {it.child(r, 0).checkState() for r in range(it.rowCount())}
            it.setCheckState(next(iter(states)) if len(states) == 1 else Qt.PartiallyChecked)

    def _fill(self, e):
        """Set every cell with model signals blocked, then emit ONE dataChanged for the row (the filter proxy and
        the header re-evaluate once per row, not once per setText: that was quadratic for thousands of files)."""
        was = self.blockSignals(True)
        try:
            first = self._fill_cells(e)
        finally:
            self.blockSignals(was)
        last = first.parent().child(first.row(), len(COLS) - 1) if first.parent() else self.item(first.row(), len(COLS) - 1)
        self.dataChanged.emit(first.index(), last.index())

    def _fill_cells(self, e):
        first = self.items[e.path]
        row = [first] + [first.parent().child(first.row(), c) if first.parent() else self.item(first.row(), c)
                         for c in range(1, len(COLS))]
        text = status_text(e, self.overwrite)
        row[0].setText(PurePosixPath(e.rel).name)
        row[0].setCheckState(Qt.Checked if e.checked else Qt.Unchecked)
        row[1].setText(e.direction)
        row[2].setText(e.lang)
        row[3].setText(f"{e.rows:,}" if e.state != "pending" else "")
        row[3].setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row[4].setText(f"{GLYPH[e.state]} {text}")
        tone = "err" if e.collision and e.state not in ("error", "done", "failed") else "warn" if text == "Output exists" else TONE.get(e.state)
        dim = e.state in ("error", "failed", "skipped", "pending")
        for i, c in enumerate(row):
            col = None
            if self.theme:
                if i == 4 and tone:
                    col = _tone_color(self.theme, tone)
                elif i in (2,) or dim or e.state == "skipped":
                    col = QColor(self.theme.get("text.dim"))
            c.setData(QBrush(col) if col else None, Qt.ForegroundRole)   # None = theme default (an empty QBrush paints dark)
        mark = "checked" if e.checked else "unchecked"
        kind = {"ready": "ready", "done": "done"}.get(e.state)
        status = text if kind else {"warn": "warning: ", "error": "error: ", "failed": "error: "}.get(e.state, "") + text
        row[0].setData(f"{PurePosixPath(e.rel).name}, {'CSV to PO' if e.kind == 'csv' else 'PO to CSV'}, {e.lang}, "
                       f"{e.rows} rows, {status}, {mark}", Qt.AccessibleTextRole)
        return first

    def refresh(self, entry):
        if entry.path not in self.items:
            return
        self._busy = True
        try:
            self._fill(entry)
        finally:
            self._busy = False

    def set_overwrite(self, on):
        self.overwrite = bool(on)
        for e in self.entries.values():
            self.refresh(e)

    def clear_all(self):
        self._busy = True
        try:
            self.removeRows(0, self.rowCount())
            self.entries.clear(); self.items.clear(); self._folders.clear()
        finally:
            self._busy = False

    # ---- check state
    def _on_item_changed(self, item):
        if self._busy or item.column() != 0:
            return
        self._busy = True   # QStandardItem does not propagate tristate itself: do it here
        try:
            if item.data(ROLE) is None and item.checkState() != Qt.PartiallyChecked:
                self._set_descendants(item, item.checkState())
            parent = item.parent()
            while parent is not None:
                states = {parent.child(r, 0).checkState() for r in range(parent.rowCount())}
                parent.setCheckState(next(iter(states)) if len(states) == 1 else Qt.PartiallyChecked)
                parent = parent.parent()
        finally:
            self._busy = False
        self._sync_checks()

    def _set_descendants(self, item, state):
        for r in range(item.rowCount()):
            ch = item.child(r, 0)
            ch.setCheckState(state)
            self._set_descendants(ch, state)

    def _sync_checks(self):
        for path, it in self.items.items():
            self.entries[path].checked = it.checkState() == Qt.Checked

    def checked_entries(self):
        self._sync_checks()
        return [e for e in self.entries.values() if e.checked]

    def set_checked(self, pred):
        self._busy = True
        try:
            for path, e in self.entries.items():
                e.checked = bool(pred(e))
                self.items[path].setCheckState(Qt.Checked if e.checked else Qt.Unchecked)
            self._recompute_folders()
        finally:
            self._busy = False

    def set_checked_paths(self, paths, on):
        paths = set(paths)
        self.set_checked(lambda e: on if e.path in paths else e.checked)

    def entry_at(self, index):
        """index may belong to this model or a proxy over it"""
        m = index.model()
        if isinstance(m, QSortFilterProxyModel):
            index = m.mapToSource(index)
        item = self.itemFromIndex(index.siblingAtColumn(0)) if index.isValid() else None
        return item.data(ROLE) if item else None


class FileFilterProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.chip, self.text = "all", ""
        self._bulk = False
        self.setRecursiveFilteringEnabled(True)   # re-check ancestors when rows arrive later

    def set_bulk(self, on):
        """True while thousands of rows are being filled: recursive filtering re-evaluates every ancestor (and the
        header's resize-to-contents) on each cell change, which is quadratic. Turning it back on refilters once."""
        if on != self._bulk:
            self._bulk = on
            self.setRecursiveFilteringEnabled(not on)

    def set_chip(self, chip):
        self.chip = chip
        self._refilter()

    def set_text(self, text):
        self.text = text
        self._refilter()

    def _refilter(self):
        if hasattr(self, "endFilterChange"):  # invalidateFilter() is deprecated in newer Qt
            self.beginFilterChange(); self.endFilterChange()
        else:
            self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        m = self.sourceModel()
        idx = m.index(row, 0, parent)
        e = idx.data(ROLE)
        if e is None:   # folder: accepted if any child is
            return any(self.filterAcceptsRow(r, idx) for r in range(m.rowCount(idx)))
        return chip_match(e, self.chip) and self.text.lower() in e.rel.lower()
