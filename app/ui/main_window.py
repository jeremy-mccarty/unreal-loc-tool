"""MainWindow chrome: docks, menus, toolbar, status bar, theme/zoom, layout persistence. Data wiring comes in B7."""
from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QAccessible, QAccessibleEvent, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDockWidget, QFileDialog, QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QStackedLayout, QTabWidget, QToolTip, QTreeView, QTreeWidgetItem, QVBoxLayout, QWidget)

from app.ui import theme as themes
from app.ui.actions import build_actions, build_menus
from app.ui.controller import Controller, Options, diff_lines
from app.ui.dialogs import PreferencesDialog, ShortcutsDialog, REPO_URL, about_text, confirm_replace
from app.ui.dropzone import DropZone
from app.ui.icon import app_icon
from app.ui.preview import PreviewPanel
from app.ui.panels import DetailsPanel, FilterBar, OutputRunPanel, ProblemsPanel
from app.ui.file_model import GLYPH, ROLE, run_summary, status_right, status_text
from app.ui.settings import clear_recent, get_recent, make_settings

LAYOUT_VERSION = 2     # bump when docks/regions change: older saved layouts are ignored
PREVIEW_MIN_H = 80
HINT_EMPTY = "Drop a folder or files to begin"
HINT_LOADED = "Space toggles a row · Ctrl+Return converts"


def issue_lines(e) -> list:
    """[(tone, text)] for a file: one line per issue, using the copy from docs/design/functionality.md."""
    out = []
    if e.state == "failed":
        out.append(("err", f"Failed: {e.failure}"))
    for i in e.errors:
        code = i["code"]
        if code == "bad_format":
            out.append(("err", f"{status_text(e)}. This file will be skipped."))
        elif code == "duplicate_key":
            out += [("err", f"Duplicate key {k}. This file will be skipped.") for k in i["keys"][:3]]
            if i["count"] > 3:
                out.append(("err", f"…and {i['count'] - 3} more duplicate keys."))
        elif code == "invalid_key":
            out += [("err", f"Invalid key {k or '(empty)'}. This file will be skipped.") for k in i["keys"][:3]]
            if i["count"] > 3:
                out.append(("err", f"…and {i['count'] - 3} more invalid keys."))
        else:
            out.append(("err", i["message"]))
    for i in e.warnings:
        if i["code"] == "untranslated":
            n = i["count"]
            out.append(("warn", f"{n} row{'s' * (n != 1)} with no translation."))
        else:
            out.append(("warn", f"{i['count']} {i['code'].replace('_', ' ')}: {i['message']}"))
    return out


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Unreal Localization Tool")
        self.setWindowIcon(app_icon())
        self.resize(1100, 720)
        self.settings = make_settings()
        self.base_theme = themes.load_theme()
        self.zoom = int(self.settings.value("zoom", self.base_theme.get("font.size")))
        self.theme = self.base_theme.with_size(self.zoom)

        # central: tab "Files" over a stack of {empty page, loaded page}
        self.tabs = QTabWidget()
        self.stack_host = QWidget()
        self.stack = QStackedLayout(self.stack_host)
        empty = QWidget(); el = QVBoxLayout(empty); el.setContentsMargins(24, 24, 24, 24)
        self.dropzone = DropZone(); el.addWidget(self.dropzone)
        loaded = QWidget(); ll = QVBoxLayout(loaded); ll.setContentsMargins(0, 0, 0, 0); ll.setSpacing(6)
        self.crumb = QLabel(); self.crumb.setProperty("crumb", True); self.crumb.setAccessibleName("Current folder")
        self.strip = DropZone(); self.strip.set_compact(True)
        self.banner = QLabel(); self.banner.setProperty("tone", "err"); self.banner.setWordWrap(True); self.banner.hide()
        self.banner.setAccessibleName("Message banner")
        self.filter_bar = FilterBar()
        self.controller = Controller(self.settings, self)
        self.controller.model.theme = self.theme
        self.tree = QTreeView(); self.tree.setModel(self.controller.proxy)
        self.tree.setRootIsDecorated(True); self.tree.setUniformRowHeights(True); self.tree.setAlternatingRowColors(False)
        self.tree.setAccessibleName("Files"); self.tree.setSelectionBehavior(QTreeView.SelectRows)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        hh = self.tree.header(); hh.setStretchLastSection(True)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for w in (self.crumb, self.strip, self.banner, self.filter_bar):
            ll.addWidget(w)
        ll.addWidget(self.tree, 1)
        self.stack.addWidget(empty); self.stack.addWidget(loaded)
        self.tabs.addTab(self.stack_host, "Files")
        self.preview = PreviewPanel(self.theme)
        self.preview.set_wrap(str(self.settings.value("preview_wrap", "false")).lower() == "true")
        self.tabs.setMinimumHeight(160)
        self.setCentralWidget(self.tabs)

        # docks
        self.output_panel, self.details_panel, self.problems_panel = OutputRunPanel(self), DetailsPanel(self), ProblemsPanel(self)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.output_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.details_panel)
        self.preview_dock = QDockWidget("Preview", self)
        self.preview_dock.setWidget(self.preview)
        self.preview_dock.setMinimumHeight(PREVIEW_MIN_H)
        self.setCorner(Qt.BottomLeftCorner, Qt.BottomDockWidgetArea)
        self.setCorner(Qt.BottomRightCorner, Qt.BottomDockWidgetArea)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.preview_dock)
        self.splitDockWidget(self.preview_dock, self.problems_panel, Qt.Vertical)
        self.problems_panel.setMaximumHeight(160)
        self.docks = {"view_output": self.output_panel, "view_details": self.details_panel, "view_problems": self.problems_panel,
                      "view_preview": self.preview_dock}
        for d, n in ((self.output_panel, "outputDock"), (self.details_panel, "detailsDock"), (self.problems_panel, "problemsDock"),
                     (self.preview_dock, "previewDock")):
            d.setObjectName(n)

        # actions, menus, toolbar
        self.actions = build_actions(self)
        build_menus(self, self.actions)
        self.refresh_recent()
        self.actions["wrap"].setChecked(self.preview.wrap())
        bar = self.addToolBar("Main"); bar.setObjectName("mainToolBar"); bar.setMovable(False)
        for k in ("open_folder", "open_file", "convert"):
            bar.addAction(self.actions[k])
        self.filter_edit = QLineEdit(); self.filter_edit.setPlaceholderText("Filter files"); self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setAccessibleName("Filter files"); self.filter_edit.setMaximumWidth(240)
        bar.addWidget(self.filter_edit)
        self.addAction(self.actions["tab_details"])  # shortcut-only action (Ctrl+1)
        self.addAction(self.actions["tab_preview"])  # shortcut-only action (Ctrl+3)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_path)
        QShortcut(QKeySequence("Esc"), self, activated=lambda: self.filter_edit.clear())

        # status bar
        self.status_right = QLabel("No files"); self.status_right.setAccessibleName("Status")
        self.statusBar().addPermanentWidget(self.status_right)
        self.progress = QProgressBar(); self.progress.setMaximumWidth(180); self.progress.setTextVisible(False); self.progress.hide()
        self.progress.setAccessibleName("Progress")
        self.statusBar().addPermanentWidget(self.progress)
        self._confirm_override = None
        self.status_left, self._hint, self._dirty, self._transient = HINT_EMPTY, HINT_EMPTY, False, False
        self.statusBar().showMessage(HINT_EMPTY)
        self.statusBar().messageChanged.connect(self._status_cleared)
        self._wire()

        self.setAcceptDrops(True)
        self._tab_order()
        self.apply_theme(self.theme)
        self._default_geometry, self._default_state = self.saveGeometry(), self.saveState(LAYOUT_VERSION)
        geo, state = self.settings.value("geometry"), self.settings.value("state")
        if geo:
            self.restoreGeometry(geo)
        self._restored = bool(state) and str(self.settings.value("layout_version", "0")) == str(LAYOUT_VERSION)
        if self._restored:
            self.restoreState(state, LAYOUT_VERSION)   # layouts saved by older versions are ignored
        self._sized = False
        chip = str(self.settings.value("chip", "all") or "all")
        self.filter_bar.set_chip(chip)
        self.sync()

    # ---- theme / zoom
    def apply_theme(self, t):
        self.theme = t
        app = QApplication.instance()
        if app and app.style().objectName().lower() != "fusion":
            app.setStyle("Fusion")  # once; palette below is per-window
        QToolTip.setPalette(themes.palette(t))
        self.setPalette(themes.palette(t))
        self.setStyleSheet(themes.build_qss(t))
        if hasattr(self, "preview"):
            self.preview.set_theme(t)
        if hasattr(self, "controller"):
            self.controller.model.theme = t
            for e in self.controller.model.entries.values():
                self.controller.model.refresh(e)

    def set_zoom(self, pt):
        self.theme = self.base_theme.with_size(pt)
        self.zoom = int(self.theme.get("font.size"))
        self.settings.setValue("zoom", self.zoom)
        self.apply_theme(self.theme)

    # ---- layout
    def reset_layout(self):
        self.restoreGeometry(self._default_geometry)
        self.restoreState(self._default_state, LAYOUT_VERSION)
        for d in self.docks.values():
            d.show()
        self._default_dock_sizes()   # in case Reset runs before the first layout pass

    def showEvent(self, e):
        super().showEvent(e)
        if not self._sized:       # dock sizes only take effect once laid out: set defaults then, remember them for Reset Layout
            self._sized = True
            QTimer.singleShot(0, self._first_layout)

    def _first_layout(self):
        if not self._restored:    # restored layouts keep their saved sizes; Reset Layout re-applies the default sizes itself
            self._default_dock_sizes(); self._default_state = self.saveState(LAYOUT_VERSION)

    def _default_dock_sizes(self):
        """Files area ~top half, Preview ~40% of the height, Problems short."""
        h = max(self.height(), 400)
        prob = min(110, int(h * 0.15))
        self.resizeDocks([self.preview_dock, self.problems_panel], [int(h * 0.40), prob], Qt.Vertical)

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState(LAYOUT_VERSION))
        self.settings.setValue("layout_version", LAYOUT_VERSION)
        self.settings.setValue("zoom", self.zoom)
        self.settings.sync()
        QThreadPool.globalInstance().waitForDone(3000)
        super().closeEvent(event)

    def _tab_order(self):
        o, d, p = self.output_panel, self.details_panel, self.problems_panel
        chain = [self.filter_edit, *self.filter_bar.buttons, *self.filter_bar.links, self.tree, self.preview.editor, d.tabs, p.tabs,
                 o.rb_beside, o.rb_folder, o.path, o.btn_choose, o.skip, o.overwrite, o.btn_convert, o.toggle_cmd, o.btn_copy]
        for a, b in zip(chain, chain[1:]):
            QWidget.setTabOrder(a, b)

    # ---- drops: whole window forwards to the visible zone
    def active_zone(self):
        return self.dropzone if self.stack.currentIndex() == 0 else self.strip

    def dragEnterEvent(self, e): self.active_zone().dragEnterEvent(e)
    def dragLeaveEvent(self, e): self.active_zone().dragLeaveEvent(e)
    def dropEvent(self, e): self.active_zone().dropEvent(e)

    # ---- wiring
    def _wire(self):
        c, op, fb = self.controller, self.output_panel, self.filter_bar
        for z in (self.dropzone, self.strip):
            z.pathsDropped.connect(self.on_paths)
            z.folderRequested.connect(self.actions["open_folder"].trigger)
            z.fileRequested.connect(self.actions["open_file"].trigger)
            z.lastRequested.connect(self.open_last)
        c.changed.connect(self._schedule_sync)
        c.focusChanged.connect(lambda _e: self._schedule_sync())
        c.message.connect(lambda t, ms: self.say(t, ms))
        c.previewLoaded.connect(self.preview.set_result)
        c.previewFailed.connect(self.preview.set_error)
        c.previewCleared.connect(self.preview.set_empty)
        self.preview.loadMore.connect(c.load_more_preview)
        self._pv_timer = QTimer(self); self._pv_timer.setSingleShot(True); self._pv_timer.setInterval(0)
        self._pv_timer.timeout.connect(lambda: c.set_preview_active(self.preview_dock.isVisible()))
        self.preview_dock.visibilityChanged.connect(lambda _v: self._pv_timer.start())   # debounced: restoreState flickers
        c.runProgress.connect(self._on_progress)
        c.runFinished.connect(self._on_run_finished)
        c.needConfirm.connect(self._on_need_confirm)
        c.busyChanged.connect(lambda _b: self._schedule_sync())
        self.filter_edit.textChanged.connect(c.proxy.set_text)
        fb.chipChanged.connect(self._on_chip)
        fb.selectAll.connect(c.select_all); fb.noneSelected.connect(c.select_none); fb.onlyReady.connect(c.select_ready)
        op.optionsChanged.connect(self._on_options)
        op.chooseOutput.connect(self.choose_output)
        op.convertClicked.connect(self.act_convert)
        op.openOutput.connect(self.act_show_output)
        op.copyCommand.connect(self.act_copy_command)
        self._apply_options_to_panel()
        self.tree.selectionModel().currentChanged.connect(self._on_current)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.problems_panel.tree.itemDoubleClicked.connect(lambda it, _c: self.select_path(it.data(0, Qt.UserRole)))
        self.problems_panel.tree.itemClicked.connect(lambda it, col: col == 3 and self.select_path(it.data(0, Qt.UserRole)))

    def _apply_options_to_panel(self):
        op, o = self.output_panel, self.controller.options
        for w in (op.rb_beside, op.rb_folder, op.skip, op.overwrite, op.path):
            w.blockSignals(True)
        (op.rb_folder if o.output_mode == "folder" else op.rb_beside).setChecked(True)
        op.path.setText(o.output_dir); op.skip.setChecked(o.skip_errors); op.overwrite.setChecked(o.overwrite)
        for w in (op.rb_beside, op.rb_folder, op.skip, op.overwrite, op.path):
            w.blockSignals(False)

    def _on_options(self):
        self.controller.set_options(Options(**self.output_panel.options()))

    def _on_chip(self, chip):
        self.controller.proxy.set_chip(chip)
        self.settings.setValue("chip", chip)

    def choose_output(self):
        d = QFileDialog.getExistingDirectory(self, "Choose output folder", self.output_panel.path.text() or str(Path.home()))
        if d:
            self.output_panel.path.setText(d)
            self.output_panel.rb_folder.setChecked(True)
            self._on_options()

    # ---- status
    def say(self, text, ms=0):
        """ms > 0: transient message that survives syncs until it times out, then the hint returns."""
        self._transient = ms > 0
        self.status_left = text
        self.statusBar().showMessage(text, ms)

    def _status_cleared(self, text):
        if not text and self._hint:
            self._transient = False
            self.status_left = self._hint
            self.statusBar().showMessage(self._hint)

    def _on_progress(self, done, total):
        self.progress.setRange(0, max(total, 1)); self.progress.setValue(done)
        msg = f"Converting {done} of {total}"
        self.progress.setAccessibleName(msg)
        QAccessible.updateAccessibility(QAccessibleEvent(self.progress, QAccessible.Event.Alert))

    def _on_run_finished(self, res):
        self.problems_panel.tabs.setCurrentIndex(1)
        self._schedule_sync()

    def _on_need_confirm(self, n):
        ok = self._confirm_override if self._confirm_override is not None else confirm_replace(self, n)   # override: ui.convert
        if ok:
            self.controller.convert(True)

    # ---- sync (coalesced; also callable directly)
    def _schedule_sync(self):
        if not self._dirty:
            self._dirty = True
            QTimer.singleShot(0, self.sync)

    def sync(self):
        self._dirty = False
        c, op = self.controller, self.output_panel
        n = c.counts()
        loaded = bool(c.model.entries) or bool(c.banner)
        self.stack.setCurrentIndex(1 if loaded else 0)
        self.filter_bar.set_counts(n["files"], n["csv"], n["po"], n["attention"])
        op.set_counts(n["files"], n["selected"], n["warnings"], n["errors"])
        op.path.setEnabled(op.rb_folder.isChecked()); op.btn_choose.setEnabled(op.rb_folder.isChecked())
        self.status_right.setText(status_right(n) if n["files"] else "No files")
        # summary / convert button / command box
        converting = c.phase == "converting"
        op.set_summary(c.last_summary if c.phase == "done" and c.last_summary else c.summary())
        reqs = c.convert_requests()
        todo = sum(len(a.get("targets", [None])) for _, a in reqs)
        ready = sum(e.checked and e.state != "error" for e in c.model.entries.values())
        if converting:
            op.set_convert("Stop", True, stop=True)
        else:
            base = "Convert again" if c.phase == "done" else "Convert"
            op.set_convert(f"Convert {todo} file{'s' * (todo != 1)}" if todo else base, ready > 0 and c.phase != "scanning")
        conv = self.actions["convert"]
        conv.setText("&Stop" if converting else "&Convert"); conv.setEnabled(op.btn_convert.isEnabled())
        op.set_command(c.command_text() if n["files"] and not converting else "")
        for w in (self.filter_edit, op.rb_beside, op.rb_folder, op.skip, op.overwrite):
            w.setEnabled(not converting)
        self.progress.setVisible(converting)
        # central page
        self.banner.setText(c.banner); self.banner.setVisible(bool(c.banner))
        if len(c.sources) == 1:
            parts = Path(c.sources[0]).parts[-2:]
            self.crumb.setText(" › ".join(parts))
            self.strip.set_path(c.sources[0])
        else:
            self.crumb.setText(f"{len(c.sources)} items" if c.sources else "")
            self.strip.set_path("; ".join(c.sources))
        self._sync_empty_page()
        self._sync_tree()
        self._sync_details()
        self._sync_problems()
        # hint
        pending = sum(e.state == "pending" for e in c.model.entries.values())
        if c.phase == "scanning":
            hint = f"Scanning… {n['files']} files"
        elif c.phase == "checking":
            hint = f"Checking {n['files'] - pending} of {n['files']}"
        elif converting:
            hint = f"Converting {len(c._results)} of {c._run_total}"
        elif c.phase == "done":
            hint = "Done · Open output folder (Ctrl+Shift+E)"
        elif c.phase == "loaded":
            hint = HINT_LOADED
        else:
            hint = HINT_EMPTY
        self._hint = hint
        if not self._transient:
            self.say(hint)

    def _sync_empty_page(self):
        last = str(self.settings.value("last_folder", "") or "")
        if not last:
            self.dropzone.set_last("")
        elif Path(last).is_dir():
            self.dropzone.set_last(last)
        else:
            self.dropzone.set_last(f"The last folder is gone: {last}", link=False)

    def _sync_tree(self):
        c = self.controller
        n = len(c.model.entries)
        if n != getattr(self, "_tree_n", -1):
            self._tree_n = n
            self.tree.expandAll()
        if c.phase in ("loaded", "done") and c.focus is None and n:
            self.select_first()

    def select_first(self):
        p = self.controller.proxy
        idx = p.index(0, 0)
        while idx.isValid() and p.rowCount(idx):
            idx = p.index(0, 0, idx)
        if idx.isValid():
            self.tree.setCurrentIndex(idx)

    def select_path(self, path):
        c = self.controller
        e = c.model.entries.get(path)
        if e is None:
            return
        src = c.model.items[path].index()
        idx = c.proxy.mapFromSource(src)
        if idx.isValid():
            self.tree.setCurrentIndex(idx)
        else:
            c.focus_path(path)

    def _on_current(self, cur, _prev):
        e = self.controller.model.entry_at(cur) if cur.isValid() else None
        if e is not None and e is not self.controller.focus:
            self.controller.focus_path(e.path)

    def _sync_details(self):
        d, e, c = self.details_panel, self.controller.focus, self.controller
        d.set_empty(e is None)
        if e is None:
            d.changes.setPlainText("")
            return
        d.file_label.setText(Path(e.rel).name)
        d.facts["Direction"].setText(e.direction); d.facts["Language"].setText(e.lang); d.facts["Rows"].setText(f"{e.rows:,}")
        out = Path(e.output).name if e.output else "-"
        if e.output and e.output_exists:
            out += " (replaces existing)" if c.options.overwrite else " (exists)"
        d.facts["Output"].setText(out)
        lines = issue_lines(e)
        d.issues.clear()
        for tone, text in lines:
            d.issues.addItem(f"{'✕' if tone == 'err' else '▲'} {text}")
        if not lines:
            d.issues.addItem("No issues")
        dl = diff_lines(e.diff)
        d.digest.setText(dl[0] if dl else ("Checking…" if e.state != "pending" else ""))
        d.changes.setPlainText("\n".join(dl))

    def _sync_problems(self):
        pp, c = self.problems_panel, self.controller
        pp.tree.clear()
        rows = 0
        for e in sorted(c.model.entries.values(), key=lambda x: x.rel):
            for tone, text in issue_lines(e):
                it = QTreeWidgetItem(["✕" if tone == "err" else "▲", Path(e.rel).name, text, "Select"])
                it.setData(0, Qt.UserRole, e.path)
                pp.tree.addTopLevelItem(it); rows += 1
        pp.set_empty(rows == 0)
        pp.tabs.setTabText(0, f"Problems ({rows})" if rows else "Problems")
        pp.log.clear()
        for r in c.log:
            pp.log.addTopLevelItem(QTreeWidgetItem(["●" if r["ok"] else "✕", r["file"], r["message"]]))
        for t in (pp.tree, pp.log):
            t.resizeColumnToContents(0); t.resizeColumnToContents(1)

    # ---- row context menu
    def _tree_menu(self, pos):
        idx = self.tree.indexAt(pos)
        e = self.controller.model.entry_at(idx) if idx.isValid() else None
        if e is None:
            return
        m = QMenu(self)
        for text, fn in (("Open File", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(e.path))),
                         ("Show in Folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(e.path).parent)))),
                         ("Copy Path", lambda: QApplication.clipboard().setText(e.path)),
                         ("Copy as Command", lambda: self.copy_text(self.controller.file_command(e))),
                         ("Re-check", lambda: self.controller.recheck(e)),
                         ("Convert this file", lambda: self.controller.convert(only=e))):
            m.addAction(text).triggered.connect(lambda _c=False, f=fn: f())
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def copy_text(self, text):
        QApplication.clipboard().setText(text)
        self.say("Copied", 2000)

    # ---- drops: whole window forwards to the visible zone
    def active_zone(self):
        return self.dropzone if self.stack.currentIndex() == 0 else self.strip

    def dragEnterEvent(self, e): self.active_zone().dragEnterEvent(e)
    def dragLeaveEvent(self, e): self.active_zone().dragLeaveEvent(e)
    def dropEvent(self, e): self.active_zone().dropEvent(e)

    # ---- handlers
    def on_paths(self, paths, add=False):
        if self.controller.open_paths(paths, add):
            self.problems_panel.tabs.setCurrentIndex(0)
            self.refresh_recent()
            self.sync()

    def open_last(self):
        last = str(self.settings.value("last_folder", "") or "")
        if last and Path(last).is_dir():
            self.on_paths([last], False)

    def _start_dir(self):
        last = str(self.settings.value("last_folder", "") or "")
        return last if last and Path(last).is_dir() else str(Path.home())

    def act_open_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Open Folder", self._start_dir())
        if d:
            self.on_paths([d], False)

    def act_open_file(self):
        f = QFileDialog.getOpenFileName(self, "Open File", self._start_dir(), "Localization files (*.csv *.po)")[0]
        if f:
            self.on_paths([f], False)

    def act_convert(self):
        if self.controller.phase == "converting":
            self.controller.stop()
        else:
            self.controller.convert()

    def act_select_all(self): self.controller.select_all()
    def act_deselect_all(self): self.controller.select_none()
    def act_select_ready(self): self.controller.select_ready()
    def act_refresh(self): self.controller.refresh()
    def act_copy_command(self):
        text = self.controller.command_text()
        if text:
            self.copy_text(text)
        else:
            self.say("Nothing to copy", 2000)

    def output_folder(self):
        c = self.controller
        if c.options.output_mode == "folder" and c.options.output_dir:
            return c.options.output_dir
        e = c.focus or next(iter(c.model.entries.values()), None)
        return str(Path(e.output).parent) if e and e.output else (c.sources[0] if c.sources else "")

    def act_show_output(self):
        d = self.output_folder()
        if d and Path(d).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        else:
            self.say("No output folder yet", 3000)

    def refresh_recent(self):
        m = self.recent_menu
        m.clear()
        for p in get_recent(self.settings):
            m.addAction(p).triggered.connect(lambda _c=False, q=p: self.on_paths([q], False))
        if not m.isEmpty():
            m.addSeparator()
            m.addAction("Clear Recent").triggered.connect(lambda: (clear_recent(self.settings), self.refresh_recent()))
        m.setEnabled(not m.isEmpty())

    def focus_path(self):
        self.active_zone().setFocus()

    def act_filter(self): self.filter_edit.setFocus(); self.filter_edit.selectAll()
    def act_zoom_in(self): self.set_zoom(self.zoom + 1)
    def act_zoom_out(self): self.set_zoom(self.zoom - 1)
    def act_zoom_reset(self): self.set_zoom(self.base_theme.get("font.size"))
    def act_reset_layout(self): self.reset_layout()
    def act_quit(self): self.close()
    def act_tab_details(self): self.details_panel.show(); self.details_panel.tabs.setCurrentIndex(0)
    def _show_preview(self):
        was = self.preview_dock.isVisible()
        self.preview_dock.show()
        if was:
            self.controller.refresh_preview()   # already visible: re-read the focused file

    def act_tab_preview(self):
        self._show_preview()
        self.preview.editor.setFocus()

    def act_find_preview(self):
        self._show_preview()
        self.preview.open_find()

    def act_wrap(self):
        on = self.actions["wrap"].isChecked()
        self.preview.set_wrap(on)
        self.settings.setValue("preview_wrap", "true" if on else "false")

    def act_tab_changes(self): self.details_panel.show(); self.details_panel.tabs.setCurrentIndex(1)
    def act_fullscreen(self): self.showNormal() if self.isFullScreen() else self.showFullScreen()
    def act_docs(self): QDesktopServices.openUrl(QUrl(REPO_URL + "#readme"))
    def act_about(self): QMessageBox.about(self, "About Unreal Localization Tool", about_text())

    def act_shortcuts(self):
        ShortcutsDialog(self.actions, self).exec()

    def act_prefs(self):
        PreferencesDialog(self.settings, self).exec()

    def quit(self):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(200, QApplication.quit)
