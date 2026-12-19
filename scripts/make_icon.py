"""Render assets/UnrealLocTool.png (256px) from the procedural app icon."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtGui import QGuiApplication  # noqa: E402

from app.ui.icon import render_icon  # noqa: E402

if __name__ == "__main__":
    app = QGuiApplication.instance() or QGuiApplication([])
    out = os.path.join(ROOT, "assets", "UnrealLocTool.png")
    assert render_icon(256).save(out), out
    print(out)
