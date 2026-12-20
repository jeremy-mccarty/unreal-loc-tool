import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from app.ui.dropzone import BAD, IDLE, DropZone


@pytest.fixture
def zone(qtbot):
    z = DropZone()
    qtbot.addWidget(z)
    z.show()
    return z


def mime(paths):
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    return m


def enter(z, paths, mod=Qt.NoModifier):
    m = mime(paths)
    ev = QDragEnterEvent(QPoint(5, 5), Qt.CopyAction, m, Qt.LeftButton, mod)
    QApplication.sendEvent(z, ev)
    return ev, m


def drop(z, paths, mod=Qt.NoModifier):
    m = mime(paths)
    ev = QDropEvent(QPointF5(), Qt.CopyAction, m, Qt.LeftButton, mod)
    z.dropEvent(ev)  # Qt only routes Drop/Leave to a target that accepted the enter, so call the handler
    return ev


def QPointF5():
    from PySide6.QtCore import QPointF
    return QPointF(5, 5)


@pytest.fixture
def files(tmp_path):
    d = tmp_path / "d"; d.mkdir()
    out = {"dir": d}
    for n in ("a.csv", "b.po", "c.txt"):
        (tmp_path / n).write_text("x")
        out[n] = tmp_path / n
    return out


def texts(z):
    return z.title.text(), z.sub.text()


def test_idle(zone):
    assert zone.property("state") == "idle" and texts(zone) == IDLE


def test_dir_over(zone, files):
    ev, _ = enter(zone, [files["dir"]])
    assert ev.isAccepted() and zone.property("state") == "over"
    assert texts(zone) == ("Drop to open", "Release to scan this folder")


def test_two_csv(zone, files):
    enter(zone, [files["a.csv"], files["b.po"]])
    assert texts(zone) == ("Drop to open", "Release to load 2 files")


def test_mixed(zone, files):
    enter(zone, [files["a.csv"], files["c.txt"]])
    assert zone.property("state") == "over"
    assert texts(zone)[1] == "Release to load 1 file. 1 unsupported item will be ignored."


def test_txt_bad_and_leave(zone, files):
    ev, _ = enter(zone, [files["c.txt"]])
    assert not ev.isAccepted() and zone.property("state") == "bad" and texts(zone) == BAD
    zone.dragLeaveEvent(QDragLeaveEvent())
    assert zone.property("state") == "idle" and texts(zone) == IDLE


def test_leave_after_over(zone, files):
    enter(zone, [files["a.csv"]])
    zone.dragLeaveEvent(QDragLeaveEvent())
    assert zone.property("state") == "idle" and texts(zone) == IDLE


def test_drop_ok_and_shift(zone, files, qtbot):
    got = []
    zone.pathsDropped.connect(lambda p, a: got.append((p, a)))
    enter(zone, [files["a.csv"]])
    drop(zone, [files["a.csv"]])
    assert got == [([str(files["a.csv"])], False)] and zone.property("state") == "idle" and texts(zone) == IDLE
    drop(zone, [files["a.csv"]], Qt.ShiftModifier)
    assert got[-1][1] is True and len(got) == 2


def test_drop_txt_only(zone, files):
    got = []
    zone.pathsDropped.connect(lambda p, a: got.append(1))
    enter(zone, [files["c.txt"]])
    drop(zone, [files["c.txt"]])
    assert got == [] and zone.property("state") == "idle"


def test_compact_copy(zone, files):
    zone.set_compact(True)
    enter(zone, [files["a.csv"]])
    assert zone.property("state") == "over" and texts(zone) == ("Drop to replace", "Shift: drop to add")
    zone.dragLeaveEvent(QDragLeaveEvent())
    enter(zone, [files["a.csv"]], Qt.ShiftModifier)
    assert zone.title.text() == "Drop to add"
    assert zone.height() == 54


def test_keys_and_buttons(zone, qtbot):
    with qtbot.waitSignal(zone.folderRequested):
        qtbot.keyClick(zone, Qt.Key_Return)
    with qtbot.waitSignal(zone.folderRequested):
        qtbot.keyClick(zone, Qt.Key_Space)
    with qtbot.waitSignal(zone.folderRequested):
        zone.btn_folder.click()
    with qtbot.waitSignal(zone.fileRequested):
        zone.btn_file.click()


def test_set_path_elides(zone):
    zone.set_compact(True)
    zone.set_path("/very/long/" + "x" * 300)
    assert zone.path.toolTip().endswith("x" * 300) and "…" in zone.path.text()


def test_classify_expands_tilde(tmp_path, monkeypatch):
    from app.ui.dropzone import classify
    monkeypatch.setenv("HOME", str(tmp_path))
    ok, bad = classify(["~"])
    assert ok == [str(tmp_path)] and bad == 0
