from pathlib import Path

from PySide6.QtGui import QImage

from app.main import main
from app.ui.main_window import MainWindow

SAMPLES = Path(__file__).parents[2] / "samples"


def _colors(img: QImage) -> set:
    return {img.pixel(x * img.width() // 40, y * img.height() // 40) for x in range(40) for y in range(40)}


def test_empty_state_not_blank(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.resize(1100, 720)
    w.show()
    img = w.grab().toImage()
    assert (img.width(), img.height()) == (1100, 720)
    assert len(_colors(img)) > 16


def test_loaded_state_screenshot(qtbot, tmp_path):
    w = MainWindow()
    qtbot.addWidget(w)
    w.resize(1100, 720)
    w.show()
    empty = w.grab().toImage()
    png = tmp_path / "s.png"
    assert main(["--open", str(SAMPLES), "--screenshot", str(png), "--size", "1100x720"]) == 0
    img = QImage(str(png))
    assert (img.width(), img.height()) == (1100, 720)
    assert len(_colors(img)) > 16
    assert img != empty
