"""Theme tokens (flat dotted keys, complete JSON per theme) -> QPalette and QSS. Adapted from blueprint-viewer."""
import json
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtGui import QColor, QPalette

THEMES_DIR = Path(__file__).parent / "themes"   # frozen build: --add-data app/ui/themes (see B12)
REQUIRED = ("window.bg panel.bg panel.fg panel.border accent accent.fg text.dim input.bg input.fg font.ui font.mono font.size "
            "hover primary panel.alt tab.accent ok warn err link selection.bg dropzone.border dropzone.over.bg "
            "dropzone.reject.bg radius").split()


@dataclass(frozen=True)
class Theme:
    name: str
    tokens: dict

    def get(self, k): return self.tokens[k]
    def color(self, k): return QColor(self.tokens[k])
    def with_size(self, pt): return replace(self, tokens={**self.tokens, "font.size": max(8, min(18, int(pt)))})


def load_theme(name="charcoal", directory=None) -> Theme:
    data = json.loads((Path(directory or THEMES_DIR) / f"{name}.json").read_text(encoding="utf-8"))
    return Theme(data.get("name", name), data["tokens"])


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(h):
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def families(spec): return [f.strip() for f in str(spec).split(",") if f.strip()]


def palette(t):
    pal = QPalette()
    for role, key in ((QPalette.Window, "window.bg"), (QPalette.Base, "input.bg"), (QPalette.AlternateBase, "panel.alt"),
                      (QPalette.Button, "panel.bg"), (QPalette.WindowText, "panel.fg"), (QPalette.Text, "input.fg"),
                      (QPalette.ButtonText, "panel.fg"), (QPalette.ToolTipBase, "panel.bg"), (QPalette.ToolTipText, "panel.fg"),
                      (QPalette.Highlight, "selection.bg"), (QPalette.HighlightedText, "panel.fg"),
                      (QPalette.PlaceholderText, "text.dim"), (QPalette.Link, "link"), (QPalette.LinkVisited, "link")):
        pal.setColor(role, t.color(key))
    return pal


def build_qss(t) -> str:
    g = t.get
    ui = ", ".join(f'"{f}"' for f in families(g("font.ui")))
    mono = ", ".join(f'"{f}"' for f in families(g("font.mono")))
    r = int(g("radius"))
    return f"""
QMainWindow, QDialog {{ background: {g('window.bg')}; }}
QWidget {{ color: {g('panel.fg')}; font-family: {ui}; font-size: {g('font.size')}pt; }}
QMainWindow::separator {{ background: {g('panel.border')}; width: 1px; height: 1px; }}
QSplitter::handle {{ background: {g('panel.border')}; }}
QDockWidget, QMenuBar, QMenu, QToolBar, QStatusBar {{ background: {g('panel.bg')}; color: {g('panel.fg')}; }}
QDockWidget {{ border: 1px solid {g('panel.border')}; }}
QDockWidget::title {{ background: {g('window.bg')}; padding: 6px 8px; border-bottom: 2px solid {g('tab.accent')}; }}
QMenuBar {{ background: {g('window.bg')}; }}
QMenu {{ border: 1px solid {g('panel.border')}; }}
QMenu::item {{ padding: 4px 22px; }}
QMenu::item:selected, QMenuBar::item:selected {{ background: {g('hover')}; color: {g('panel.fg')}; }}
QToolBar {{ border: none; border-bottom: 1px solid {g('panel.border')}; padding: 2px; spacing: 4px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: {r}px; padding: 3px 8px; }}
QToolButton:hover {{ background: {g('hover')}; }}
QToolButton:pressed, QToolButton:checked {{ background: {g('input.bg')}; }}
QStatusBar {{ background: {g('window.bg')}; border-top: 1px solid {g('panel.border')}; }}
QStatusBar QLabel {{ color: {g('text.dim')}; padding: 0 8px; }}
QPlainTextEdit, QTextEdit, QListWidget, QTableWidget, QTreeWidget {{ background: {g('input.bg')}; color: {g('input.fg')};
  border: 1px solid {g('panel.border')}; font-family: {mono}; selection-background-color: {g('selection.bg')};
  selection-color: {g('panel.fg')}; }}
QLineEdit, QComboBox {{ background: {g('input.bg')}; color: {g('input.fg')}; border: 1px solid {g('panel.border')};
  border-radius: {r}px; padding: 3px 6px; selection-background-color: {g('selection.bg')}; selection-color: {g('panel.fg')}; }}
QComboBox QAbstractItemView {{ background: {g('panel.bg')}; selection-background-color: {g('selection.bg')}; selection-color: {g('panel.fg')}; }}
QHeaderView::section {{ background: {g('panel.alt')}; color: {g('text.dim')}; border: none;
  border-right: 1px solid {g('panel.border')}; padding: 3px 6px; }}
QPushButton {{ background: {g('panel.alt')}; border: 1px solid {g('panel.border')}; border-radius: {r}px; padding: 5px 12px; }}
QPushButton:hover {{ background: {g('hover')}; }}
QPushButton:pressed {{ background: {g('input.bg')}; }}
QPushButton:disabled {{ color: {g('text.dim')}; }}
QPushButton[primary="true"] {{ background: {g('primary')}; color: {g('accent.fg')}; border: 1px solid {g('primary')}; }}
QPushButton[primary="true"]:hover {{ background: {g('tab.accent')}; }}
QPushButton[primary="true"]:disabled {{ background: {g('panel.alt')}; color: {g('text.dim')}; border: 1px solid {g('panel.border')}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {g('panel.border')}; }}
QTabBar {{ background: {g('window.bg')}; }}
QTabBar::tab {{ background: {g('window.bg')}; color: {g('text.dim')}; padding: 6px 16px; border-top: 2px solid transparent;
  border-right: 1px solid {g('panel.border')}; }}
QTabBar::tab:selected {{ background: {g('panel.bg')}; color: {g('panel.fg')}; border-top: 2px solid {g('tab.accent')}; }}
QTabBar::tab:hover:!selected {{ background: {g('hover')}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {g('panel.border')}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {g('text.dim')}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QToolTip {{ background: {g('panel.bg')}; color: {g('panel.fg')}; border: 1px solid {g('tab.accent')}; padding: 4px 6px; font-size: {max(8, int(g('font.size')) - 1)}pt; }}
QLabel[crumb="true"] {{ font-size: {int(g('font.size')) + 3}pt; }}
QFrame#dropzone {{ border: 1px dashed {g('dropzone.border')}; border-radius: {r}px; background: {g('input.bg')}; }}
QFrame#dropzone[state="over"] {{ border: 1px solid {g('accent')}; background: {g('dropzone.over.bg')}; }}
QFrame#dropzone[state="bad"] {{ border: 1px solid {g('err')}; background: {g('dropzone.reject.bg')}; }}
QFrame#dropzone:focus {{ border: 2px solid {g('accent')}; }}
QFrame#dropzone QLabel {{ background: transparent; }}
QFrame#dropzone[state="over"] QLabel[role="hint"] {{ color: {g('link')}; }}
QFrame#dropzone[state="bad"] QLabel[role="hint"] {{ color: {g('err')}; }}
QPushButton[seg="true"] {{ background: {g('panel.alt')}; border: 1px solid {g('panel.border')}; border-radius: 0; padding: 4px 12px; }}
QPushButton[seg="true"]:checked {{ background: {g('primary')}; color: {g('accent.fg')}; }}
QPushButton[seg="first"] {{ border-top-left-radius: {r}px; border-bottom-left-radius: {r}px; }}
QPushButton[seg="last"] {{ border-top-right-radius: {r}px; border-bottom-right-radius: {r}px; }}
QLabel[link="true"] {{ color: {g('link')}; }}
QLabel[tone="ok"] {{ color: {g('ok')}; }} QLabel[tone="warn"] {{ color: {g('warn')}; }} QLabel[tone="err"] {{ color: {g('err')}; }}
QLabel[mono="true"], QLineEdit[mono="true"] {{ font-family: {mono}; }} QLabel[dim="true"] {{ color: {g('text.dim')}; }}
QTreeView {{ background: {g('input.bg')}; border: 1px solid {g('panel.border')}; }}
QTreeView::item:selected {{ background: {g('selection.bg')}; color: {g('panel.fg')}; }}
QTreeView::indicator, QCheckBox::indicator, QRadioButton::indicator {{ width: 13px; height: 13px; background: {g('input.bg')};
  border: 1px solid {g('text.dim')}; border-radius: {min(r, 3)}px; }}
QRadioButton::indicator {{ border-radius: 7px; }}
QTreeView::indicator:hover, QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {g('accent')}; }}
QTreeView::indicator:checked, QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {g('accent')}; border: 1px solid {g('accent')}; }}
QTreeView::indicator:indeterminate, QCheckBox::indicator:indeterminate {{ background: {g('panel.border')}; border: 1px solid {g('accent')}; }}
QTreeView::indicator:unchecked, QCheckBox::indicator:unchecked, QRadioButton::indicator:unchecked {{ background: {g('input.bg')}; }}
QPushButton:focus, QLineEdit:focus, QTreeView:focus {{ border: 2px solid {g('accent')}; }}
QCheckBox:focus, QRadioButton:focus {{ border: 1px solid {g('accent')}; }}
"""
