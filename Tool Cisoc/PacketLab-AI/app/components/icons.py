"""Crisp, HiDPI-ready vector QIcon generator for PacketLab AI (zero external dependencies)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def make_icon(name: str, color: str = "#CBD5E1", size: int = 18) -> QIcon:
    """Render a crisp 2x-supersampled Feather/Lucide-style stroke icon (cached)."""
    cache_key = (name, color, size)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached
    scale = 2
    px = size * scale
    pm = QPixmap(px, px)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24.0, size / 24.0)

    pen = QPen(QColor(color), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "dashboard":
        p.drawRoundedRect(QRectF(3, 3, 7.5, 8.5), 2, 2)
        p.drawRoundedRect(QRectF(13.5, 3, 7.5, 5.5), 2, 2)
        p.drawRoundedRect(QRectF(13.5, 11.5, 7.5, 9.5), 2, 2)
        p.drawRoundedRect(QRectF(3, 14.5, 7.5, 6.5), 2, 2)

    elif name == "new_exercise":
        p.drawRoundedRect(QRectF(4, 3, 16, 18), 2.5, 2.5)
        p.drawLine(QPointF(12, 8.5), QPointF(12, 15.5))
        p.drawLine(QPointF(8.5, 12), QPointF(15.5, 12))

    elif name == "topology":
        p.drawEllipse(QPointF(12, 5.5), 2.5, 2.5)
        p.drawEllipse(QPointF(5.5, 18.5), 2.5, 2.5)
        p.drawEllipse(QPointF(18.5, 18.5), 2.5, 2.5)
        p.drawLine(QPointF(10.8, 7.8), QPointF(6.7, 16.2))
        p.drawLine(QPointF(13.2, 7.8), QPointF(17.3, 16.2))
        p.drawLine(QPointF(8.0, 18.5), QPointF(16.0, 18.5))

    elif name == "config":
        p.drawRoundedRect(QRectF(3, 4, 18, 16), 2.5, 2.5)
        path = QPainterPath()
        path.moveTo(7.5, 9.5)
        path.lineTo(10.5, 12)
        path.lineTo(7.5, 14.5)
        p.drawPath(path)
        p.drawLine(QPointF(12.5, 14.5), QPointF(16.5, 14.5))

    elif name == "ip_table":
        p.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        p.drawLine(QPointF(3, 9.5), QPointF(21, 9.5))
        p.drawLine(QPointF(3, 14.8), QPointF(21, 14.8))
        p.drawLine(QPointF(9.5, 4), QPointF(9.5, 20))

    elif name == "validation":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(19.5, 6)
        path.lineTo(19.5, 12.2)
        path.quadTo(19.5, 17.5, 12, 21)
        path.quadTo(4.5, 17.5, 4.5, 12.2)
        path.lineTo(4.5, 6)
        path.closeSubpath()
        p.drawPath(path)
        chk = QPainterPath()
        chk.moveTo(8.5, 12.2)
        chk.lineTo(11, 14.7)
        chk.lineTo(15.8, 9.5)
        p.drawPath(chk)

    elif name == "history":
        p.drawArc(QRectF(4, 4, 16, 16), 30 * 16, 300 * 16)
        p.drawLine(QPointF(12, 7.5), QPointF(12, 12.2))
        p.drawLine(QPointF(12, 12.2), QPointF(15.2, 14))
        p.drawLine(QPointF(4, 6), QPointF(4, 10.5))
        p.drawLine(QPointF(4, 10.5), QPointF(8.5, 10.5))

    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 7.4, 7.4)
        for dx, dy in ((0, -9.5), (0, 9.5), (-9.5, 0), (9.5, 0), (-6.7, -6.7), (6.7, 6.7), (-6.7, 6.7), (6.7, -6.7)):
            p.drawLine(QPointF(12 + dx * 0.76, 12 + dy * 0.76), QPointF(12 + dx, 12 + dy))

    elif name == "analyze":
        p.drawEllipse(QPointF(10.5, 10.5), 6.2, 6.2)
        p.drawLine(QPointF(15.2, 15.2), QPointF(20.5, 20.5))

    elif name == "build":
        p.drawRoundedRect(QRectF(4, 4, 6.5, 6.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(13.5, 4, 6.5, 6.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(4, 13.5, 6.5, 6.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(13.5, 13.5, 6.5, 6.5), 1.5, 1.5)

    elif name == "save":
        p.drawRoundedRect(QRectF(4, 3.5, 16, 17), 2, 2)
        p.drawRect(QRectF(7.5, 3.5, 9, 5.5))
        p.drawRoundedRect(QRectF(7.5, 13, 9, 7.5), 1, 1)

    elif name == "export":
        p.drawLine(QPointF(12, 15), QPointF(12, 4))
        p.drawLine(QPointF(8, 8), QPointF(12, 4))
        p.drawLine(QPointF(16, 8), QPointF(12, 4))
        path = QPainterPath()
        path.moveTo(4, 14)
        path.lineTo(4, 18.5)
        path.quadTo(4, 20, 5.5, 20)
        path.lineTo(18.5, 20)
        path.quadTo(20, 20, 20, 18.5)
        path.lineTo(20, 14)
        p.drawPath(path)

    elif name == "play":
        path = QPainterPath()
        path.moveTo(7, 5)
        path.lineTo(19, 12)
        path.lineTo(7, 19)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "moon":
        path = QPainterPath()
        path.moveTo(18.5, 14.2)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), -20, -250)
        path.quadTo(11.5, 13.5, 18.5, 14.2)
        p.drawPath(path)

    elif name == "sun":
        p.drawEllipse(QPointF(12, 12), 4.2, 4.2)
        for dx, dy in ((0, -9), (0, 9), (-9, 0), (9, 0), (-6.4, -6.4), (6.4, 6.4), (-6.4, 6.4), (6.4, -6.4)):
            p.drawLine(QPointF(12 + dx * 0.72, 12 + dy * 0.72), QPointF(12 + dx, 12 + dy))

    elif name == "panel_right":
        p.drawRoundedRect(QRectF(3, 4, 18, 16), 2.5, 2.5)
        p.drawLine(QPointF(15, 4), QPointF(15, 20))

    elif name == "panel_bottom":
        p.drawRoundedRect(QRectF(3, 4, 18, 16), 2.5, 2.5)
        p.drawLine(QPointF(3, 14.5), QPointF(21, 14.5))

    elif name == "upload":
        p.drawLine(QPointF(12, 16), QPointF(12, 5))
        p.drawLine(QPointF(8, 9), QPointF(12, 5))
        p.drawLine(QPointF(16, 9), QPointF(12, 5))
        p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))

    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))

    elif name == "link":
        p.drawRoundedRect(QRectF(3.5, 8.5, 9, 7), 3.5, 3.5)
        p.drawRoundedRect(QRectF(11.5, 8.5, 9, 7), 3.5, 3.5)

    elif name == "zoom_in":
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
        p.drawLine(QPointF(15, 15), QPointF(20, 20))
        p.drawLine(QPointF(10.5, 7.8), QPointF(10.5, 13.2))
        p.drawLine(QPointF(7.8, 10.5), QPointF(13.2, 10.5))

    elif name == "zoom_out":
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
        p.drawLine(QPointF(15, 15), QPointF(20, 20))
        p.drawLine(QPointF(7.8, 10.5), QPointF(13.2, 10.5))

    elif name == "fit":
        for x, y, dx, dy in ((4, 4, 4, 4), (20, 4, -4, 4), (4, 20, 4, -4), (20, 20, -4, -4)):
            p.drawLine(QPointF(x, y), QPointF(x + dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy))

    elif name == "copy":
        p.drawRoundedRect(QRectF(9, 9, 11, 11), 2, 2)
        p.drawRoundedRect(QRectF(4, 4, 11, 11), 2, 2)

    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 7.5)
        path.lineTo(3.5, 18.5)
        path.quadTo(3.5, 19.8, 4.8, 19.8)
        path.lineTo(19.2, 19.8)
        path.quadTo(20.5, 19.8, 20.5, 18.5)
        path.lineTo(20.5, 9.2)
        path.quadTo(20.5, 7.8, 19.2, 7.8)
        path.lineTo(11.5, 7.8)
        path.lineTo(9.5, 5.5)
        path.lineTo(4.8, 5.5)
        path.quadTo(3.5, 5.5, 3.5, 7.5)
        p.drawPath(path)

    elif name == "trash":
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawLine(QPointF(9, 6.5), QPointF(9.8, 4))
        p.drawLine(QPointF(9.8, 4), QPointF(14.2, 4))
        p.drawLine(QPointF(14.2, 4), QPointF(15, 6.5))
        p.drawRoundedRect(QRectF(6, 6.5, 12, 13.5), 1.8, 1.8)
        p.drawLine(QPointF(10, 10.5), QPointF(10, 16.5))
        p.drawLine(QPointF(14, 10.5), QPointF(14, 16.5))

    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 290 * 16)
        p.drawLine(QPointF(16.5, 4.5), QPointF(19.5, 7.5))
        p.drawLine(QPointF(19.5, 7.5), QPointF(15.5, 8.8))

    elif name == "sparkles":
        p.drawLine(QPointF(12, 3), QPointF(12, 21))
        p.drawLine(QPointF(3, 12), QPointF(21, 12))
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))

    elif name == "key":
        p.drawEllipse(QPointF(8.2, 15.8), 4.2, 4.2)
        p.drawLine(QPointF(11.3, 12.7), QPointF(20, 4))
        p.drawLine(QPointF(17.5, 6.5), QPointF(20.2, 9.2))
        p.drawLine(QPointF(15, 9), QPointF(17.4, 11.4))

    elif name == "eye":
        path = QPainterPath()
        path.moveTo(2.5, 12)
        path.quadTo(12, 4.5, 21.5, 12)
        path.quadTo(12, 19.5, 2.5, 12)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 2.7, 2.7)

    elif name == "answer":
        p.drawRoundedRect(QRectF(4, 3, 16, 18), 2.5, 2.5)
        p.drawLine(QPointF(8, 8.5), QPointF(16, 8.5))
        p.drawLine(QPointF(8, 12.5), QPointF(16, 12.5))
        p.drawLine(QPointF(8, 16.5), QPointF(13, 16.5))

    elif name == "file_pdf":
        path = QPainterPath()
        path.moveTo(6, 3)
        path.lineTo(14.5, 3)
        path.lineTo(19, 7.5)
        path.lineTo(19, 21)
        path.lineTo(6, 21)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(14.5, 3), QPointF(14.5, 7.5))
        p.drawLine(QPointF(14.5, 7.5), QPointF(19, 7.5))
        p.drawLine(QPointF(9, 13), QPointF(16, 13))
        p.drawLine(QPointF(9, 16.5), QPointF(14, 16.5))

    else:
        p.drawEllipse(QPointF(12, 12), 6, 6)

    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[cache_key] = icon
    return icon
