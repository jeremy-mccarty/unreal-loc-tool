"""Procedural app icon (no font dependency): charcoal rounded square with a pair of blue arrows."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QPainter, QPen, QPixmap, QPolygonF


def render_icon(size=256) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 100.0
    p.setPen(QPen(QColor("#0E0E0E"), max(1, 2 * s)))
    p.setBrush(QBrush(QColor("#242424")))
    p.drawRoundedRect(QRectF(4 * s, 4 * s, 92 * s, 92 * s), 16 * s, 16 * s)
    p.setPen(Qt.NoPen)
    for y, right, col in ((36, True, "#0A84FF"), (64, False, "#5AAAFF")):
        d = 1 if right else -1
        x0, x1 = (24, 76) if right else (76, 24)
        p.setBrush(QBrush(QColor(col)))
        p.drawRect(QRectF(min(x0, x1 - d * 12) * s, (y - 4) * s, abs(x1 - x0 - d * 12) * s, 8 * s))
        p.drawPolygon(QPolygonF([QPointF(x1 * s, y * s), QPointF((x1 - d * 18) * s, (y - 13) * s),
                                 QPointF((x1 - d * 18) * s, (y + 13) * s)]))
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for n in (16, 32, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(render_icon(n)))
    return icon
