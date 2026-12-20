"""Action table (single source for menus, toolbar, shortcuts dialog). Texts follow docs/design/functionality.md Menus."""
from dataclasses import dataclass

from PySide6.QtGui import QAction, QKeySequence


@dataclass
class A:
    key: str
    text: str
    shortcut: str = ""
    command: str = ""      # registry id the action ends up calling ("" = plain Qt action)
    role: str | None = None
    checkable: bool = False


_T = [
    A("open_file", "Open &File…", "Ctrl+O", "scan.folder"),
    A("open_folder", "Open Fol&der…", "Ctrl+Shift+O", "scan.folder"),
    A("open_recent", "Open &Recent", "", "scan.folder"),
    A("convert", "&Convert", "Ctrl+Return", "convert.batch"),
    A("show_output", "Show &Output Folder", "Ctrl+Shift+E"),
    A("quit", "&Quit", "Ctrl+Q", role="QuitRole"),
    A("select_all", "Select &All", "Ctrl+A"),
    A("deselect_all", "&Deselect All", "Ctrl+Shift+A"),
    A("select_ready", "Select &Ready Only"),
    A("copy_command", "Copy as Co&mmand", "Ctrl+Shift+C"),
    A("filter", "&Filter Files", "Ctrl+F"),
    A("prefs", "&Preferences…", "Ctrl+,", role="PreferencesRole"),
    A("view_output", "Output && &Run"),
    A("view_details", "&Details"),
    A("view_problems", "&Problems"),
    A("tab_details", "Details Tab", "Ctrl+1"),            # shortcut only, not in a menu (functionality.md: "Ctrl+1 = Details tab")
    A("tab_changes", "&Changes Tab", "Ctrl+2"),
    A("view_preview", "Pre&view"),
    A("tab_preview", "Show Preview", "Ctrl+3", "file.preview"),   # shortcut only, not in a menu: shows + focuses the Preview dock
    A("wrap", "&Word Wrap", checkable=True),
    A("find_preview", "Find in Pre&view", "Ctrl+Shift+F", "file.preview"),
    A("refresh", "Re&fresh", "F5", "scan.folder"),
    A("zoom_in", "Zoom &In", "Ctrl++, Ctrl+="),
    A("zoom_out", "Zoom &Out", "Ctrl+-"),
    A("zoom_reset", "Actual &Size", "Ctrl+0"),
    A("reset_layout", "Reset &Layout"),
    A("fullscreen", "F&ull Screen", "F11"),               # "&Full Screen" in the doc collides with Re&fresh
    A("shortcuts", "&Keyboard Shortcuts", "Ctrl+/"),
    A("docs", "&Documentation", "F1"),
    A("about", "&About Unreal Localization Tool", role="AboutRole"),
]
ACTIONS: dict = {a.key: a for a in _T}

MENUS: list = [
    ("&File", ["open_file", "open_folder", "open_recent", None, "convert", "show_output", None, "quit"]),
    ("&Edit", ["select_all", "deselect_all", "select_ready", None, "copy_command", "filter", "find_preview", None, "prefs"]),
    ("&View", ["view_output", "view_details", "view_problems", "view_preview", None, "tab_changes", "wrap", "refresh", None,
               "zoom_in", "zoom_out", "zoom_reset", "reset_layout", "fullscreen"]),
    ("&Help", ["shortcuts", "docs", "about"]),
]


def build_actions(win) -> dict:
    """QActions for every ACTIONS key. Each triggers win.act_<key>() if present, else a status-bar stub.
    Dock toggles use win.docks[key].toggleViewAction() (retitled) when the window has `docks`."""
    out = {}
    docks = getattr(win, "docks", {})
    for key, a in ACTIONS.items():
        if key in docks:
            act = docks[key].toggleViewAction()
            act.setText(a.text)
        else:
            act = QAction(a.text, win)
            act.setCheckable(a.checkable)
            handler = getattr(win, f"act_{key}", None) or (lambda *_a, k=key: win.statusBar().showMessage(f"{k}: not wired yet", 3000))
            act.triggered.connect(lambda _c=False, h=handler: h())
        if a.key == "fullscreen":
            act.setShortcuts(QKeySequence.keyBindings(QKeySequence.FullScreen) or [QKeySequence(a.shortcut)])
        elif a.shortcut:
            act.setShortcuts([QKeySequence(s.strip()) for s in a.shortcut.split(",")])
        if a.role:
            act.setMenuRole(getattr(QAction.MenuRole, a.role))
        act.setProperty("command", a.command)
        act.setProperty("key", key)
        out[key] = act
    return out


def build_menus(win, actions) -> dict:
    """Fill win.menuBar() from MENUS. Open Recent is a submenu (win.recent_menu) the window repopulates."""
    menus = {}
    for title, items in MENUS:
        m = win.menuBar().addMenu(title)
        menus[title] = m
        for k in items:
            if k is None:
                m.addSeparator()
            elif k == "open_recent":
                sub = m.addMenu(ACTIONS[k].text)
                win.recent_menu = sub
                actions[k] = sub.menuAction()
                sub.menuAction().setProperty("key", k)
                sub.menuAction().setProperty("command", ACTIONS[k].command)
            else:
                m.addAction(actions[k])
    return menus
