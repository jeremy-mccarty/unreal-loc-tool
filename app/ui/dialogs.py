"""Preferences, keyboard shortcuts, about text and the one confirmation."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QMessageBox, QPushButton,
                               QRadioButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from app.ui.actions import ACTIONS
from app.ui.settings import clear_recent

REPO_URL = "https://github.com/jeremy-mccarty/unreal-loc-tool"


class PreferencesDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Preferences")
        lay = QVBoxLayout(self)
        self.beside = QRadioButton("Next to each source file"); self.beside.setAccessibleName("Default output: next to each source file")
        self.folder = QRadioButton("In one folder"); self.folder.setAccessibleName("Default output: in one folder")
        self.skip = QCheckBox("Skip files with errors"); self.skip.setAccessibleName("Default: skip files with errors")
        self.overwrite = QCheckBox("Overwrite existing files"); self.overwrite.setAccessibleName("Default: overwrite existing files")
        self.reset = QPushButton("Reset remembered folders"); self.reset.setAccessibleName("Reset remembered folders")
        self.reset.clicked.connect(self._reset)
        mode = str(settings.value("output_mode", "beside"))
        (self.folder if mode == "folder" else self.beside).setChecked(True)
        self.skip.setChecked(settings.value("skip_errors", True, type=bool))
        self.overwrite.setChecked(settings.value("overwrite", False, type=bool))
        for w in (self.beside, self.folder, self.skip, self.overwrite, self.reset):
            lay.addWidget(w)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _reset(self):
        clear_recent(self.settings)
        self.settings.remove("last_folder")

    def accept(self):
        self.settings.setValue("output_mode", "folder" if self.folder.isChecked() else "beside")
        self.settings.setValue("skip_errors", self.skip.isChecked())
        self.settings.setValue("overwrite", self.overwrite.isChecked())
        super().accept()


class ShortcutsDialog(QDialog):
    def __init__(self, actions=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keyboard Shortcuts")
        rows = [a for a in ACTIONS.values() if a.shortcut]
        self.table = QTableWidget(len(rows), 2)
        self.table.setAccessibleName("Keyboard shortcuts")
        self.table.setHorizontalHeaderLabels(["Action", "Shortcut"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        for i, a in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(a.text.replace("&&", "\0").replace("&", "").replace("\0", "&")))
            self.table.setItem(i, 1, QTableWidgetItem(a.shortcut))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay = QVBoxLayout(self); lay.addWidget(self.table)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept)
        bb.button(QDialogButtonBox.Close).clicked.connect(self.accept)
        lay.addWidget(bb)
        self.resize(460, 480)


def about_text() -> str:
    try:
        from app import __version__ as v
    except ImportError:
        v = "dev"
    return f"Unreal Localization Tool {v}\nConvert Unreal Engine localization CSV and PO files.\nLicense: MIT\n{REPO_URL}"


def confirm_replace(parent, n) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle("Replace files?")
    box.setText(f"This will replace {n} existing files. Continue?")
    replace = box.addButton("Replace", QMessageBox.AcceptRole)
    box.addButton("Cancel", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is replace
