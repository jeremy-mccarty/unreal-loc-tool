"""MainWindow chrome: docks, menus, toolbar, status bar, theme/zoom, layout persistence. Data wiring comes in B7."""
from PySide6.QtCore import Qt, QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices, QShortcut, QKeySequence, QStandardItemModel
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QStackedLayout,
                               QTabWidget, QToolTip, QTreeView, QVBoxLayout, QWidget)

from app.ui import theme as themes
from app.ui.actions import build_actions, build_menus
from app.ui.dialogs import PreferencesDialog, ShortcutsDialog, REPO_URL, about_text
from app.ui.dropzone import DropZone
from app.ui.icon import app_icon
from app.ui.panels import DetailsPanel, FilterBar, OutputRunPanel, ProblemsPanel
from app.ui.settings import clear_recent, get_recent, make_settings

HINT_EMPTY = "Drop a folder or files to begin"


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
        self.tree = QTreeView(); self.tree.setModel(QStandardItemModel(0, 5, self.tree))
        self.tree.model().setHorizontalHeaderLabels(["File", "Direction", "Lang", "Rows", "Status"])
        self.tree.setUniformRowHeights(True); self.tree.setAlternatingRowColors(False); self.tree.setAccessibleName("Files")
        for w in (self.crumb, self.strip, self.banner, self.filter_bar):
            ll.addWidget(w)
        ll.addWidget(self.tree, 1)
        self.stack.addWidget(empty); self.stack.addWidget(loaded)
        self.tabs.addTab(self.stack_host, "Files")
        self.setCentralWidget(self.tabs)

        # docks
        self.output_panel, self.details_panel, self.problems_panel = OutputRunPanel(self), DetailsPanel(self), ProblemsPanel(self)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.output_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.details_panel)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.problems_panel)
        self.problems_panel.setMaximumHeight(160)
        self.docks = {"view_output": self.output_panel, "view_details": self.details_panel, "view_problems": self.problems_panel}
        for d, n in ((self.output_panel, "outputDock"), (self.details_panel, "detailsDock"), (self.problems_panel, "problemsDock")):
            d.setObjectName(n)

        # actions, menus, toolbar
        self.actions = build_actions(self)
        build_menus(self, self.actions)
        self.refresh_recent()
        bar = self.addToolBar("Main"); bar.setObjectName("mainToolBar"); bar.setMovable(False)
        for k in ("open_folder", "open_file", "convert"):
            bar.addAction(self.actions[k])
        self.filter_edit = QLineEdit(); self.filter_edit.setPlaceholderText("Filter files"); self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setAccessibleName("Filter files"); self.filter_edit.setMaximumWidth(240)
        bar.addWidget(self.filter_edit)
        self.addAction(self.actions["tab_details"])  # shortcut-only action (Ctrl+1)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_path)
        QShortcut(QKeySequence("Esc"), self, activated=lambda: self.filter_edit.clear())

        # status bar
        self.status_right = QLabel("No files"); self.status_right.setAccessibleName("Status")
        self.statusBar().addPermanentWidget(self.status_right)
        self.statusBar().showMessage(HINT_EMPTY)

        self.dropzone.pathsDropped.connect(self.on_paths); self.strip.pathsDropped.connect(self.on_paths)
        for z in (self.dropzone, self.strip):
            z.folderRequested.connect(self.actions["open_folder"].trigger); z.fileRequested.connect(self.actions["open_file"].trigger)
        self.setAcceptDrops(True)
        self._tab_order()
        self.apply_theme(self.theme)
        self._default_geometry, self._default_state = self.saveGeometry(), self.saveState()
        geo, state = self.settings.value("geometry"), self.settings.value("state")
        if geo:
            self.restoreGeometry(geo)
        if state:
            self.restoreState(state)

    # ---- theme / zoom
    def apply_theme(self, t):
        self.theme = t
        app = QApplication.instance()
        if app and app.style().objectName().lower() != "fusion":
            app.setStyle("Fusion")  # once; palette below is per-window
        QToolTip.setPalette(themes.palette(t))
        self.setPalette(themes.palette(t))
        self.setStyleSheet(themes.build_qss(t))

    def set_zoom(self, pt):
        self.theme = self.base_theme.with_size(pt)
        self.zoom = int(self.theme.get("font.size"))
        self.settings.setValue("zoom", self.zoom)
        self.apply_theme(self.theme)

    # ---- layout
    def reset_layout(self):
        self.restoreGeometry(self._default_geometry)
        self.restoreState(self._default_state)
        for d in self.docks.values():
            d.show()

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        self.settings.setValue("zoom", self.zoom)
        self.settings.sync()
        QThreadPool.globalInstance().waitForDone(3000)
        super().closeEvent(event)

    def _tab_order(self):
        o, d, p = self.output_panel, self.details_panel, self.problems_panel
        chain = [self.filter_edit, *self.filter_bar.buttons, *self.filter_bar.links, self.tree, d.tabs, p.tabs,
                 o.rb_beside, o.rb_folder, o.path, o.btn_choose, o.skip, o.overwrite, o.btn_convert, o.toggle_cmd, o.btn_copy]
        for a, b in zip(chain, chain[1:]):
            QWidget.setTabOrder(a, b)

    # ---- drops: whole window forwards to the visible zone
    def active_zone(self):
        return self.dropzone if self.stack.currentIndex() == 0 else self.strip

    def dragEnterEvent(self, e): self.active_zone().dragEnterEvent(e)
    def dragLeaveEvent(self, e): self.active_zone().dragLeaveEvent(e)
    def dropEvent(self, e): self.active_zone().dropEvent(e)

    # ---- handlers (data ones are stubs until B7 wires the Controller)
    def on_paths(self, paths, add=False):
        self.statusBar().showMessage(f"{'Add' if add else 'Open'} {len(paths)} item(s): not wired yet", 3000)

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
