"""Interactive QGraphicsView network topology canvas with zoom, pan, and drag-and-drop."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsScene,
    QGraphicsView,
)

from models.exercise import CableType, DeviceSpec, DeviceType, ExerciseProject, LinkSpec

DEVICE_COLORS: dict[DeviceType, str] = {
    DeviceType.ROUTER: "#1D4ED8",
    DeviceType.L2_SWITCH: "#0284C7",
    DeviceType.L3_SWITCH: "#2563EB",
    DeviceType.FIREWALL: "#DC2626",
    DeviceType.SERVER: "#059669",
    DeviceType.PC: "#334155",
    DeviceType.LAPTOP: "#475569",
    DeviceType.ACCESS_POINT: "#7C3AED",
    DeviceType.WIRELESS_ROUTER: "#6D28D9",
    DeviceType.IP_PHONE: "#0D9488",
    DeviceType.CLOUD: "#4F6B8E",
    DeviceType.MODEM: "#64748B",
}

DEVICE_BADGES: dict[DeviceType, str] = {
    DeviceType.ROUTER: "RTR",
    DeviceType.L2_SWITCH: "SW",
    DeviceType.L3_SWITCH: "L3SW",
    DeviceType.FIREWALL: "ASA",
    DeviceType.SERVER: "SRV",
    DeviceType.PC: "PC",
    DeviceType.LAPTOP: "LAP",
    DeviceType.ACCESS_POINT: "AP",
    DeviceType.WIRELESS_ROUTER: "WiFi",
    DeviceType.IP_PHONE: "VoIP",
    DeviceType.CLOUD: "WAN",
    DeviceType.MODEM: "DSL",
}


def _short_port(port: str) -> str:
    return (
        port.replace("GigabitEthernet", "Gi")
        .replace("FastEthernet", "Fa")
        .replace("Serial", "Se")
        .replace("Ethernet", "Et")
    )


class LinkGraphicsItem(QGraphicsItem):
    """Dynamic cable graphics item tracking two movable DeviceNodeItems."""

    def __init__(
        self,
        link: LinkSpec,
        src_node: "DeviceNodeItem",
        dst_node: "DeviceNodeItem",
        dark: bool = False,
    ) -> None:
        super().__init__()
        self.link = link
        self.src_node = src_node
        self.dst_node = dst_node
        self.dark = dark
        self.setZValue(1)

    def boundingRect(self) -> QRectF:
        p1 = self.src_node.pos()
        p2 = self.dst_node.pos()
        return QRectF(p1, p2).normalized().adjusted(-48, -30, 48, 30)

    def update_geometry(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def _clearance_from_node(self, ux: float, uy: float) -> float:
        # Downward rays pass through the hostname + model + IP pill block (y up to +82)
        if uy > 0.55 and abs(ux) < 0.65:
            return 94.0
        if uy > 0.25:
            return 66.0
        if uy < -0.55 and abs(ux) < 0.65:
            return 44.0
        return 54.0

    def _badge_points(self, p1: QPointF, p2: QPointF, total_len: float) -> tuple[QPointF, QPointF]:
        if total_len < 1.0:
            return p1, p2
        ux = (p2.x() - p1.x()) / total_len
        uy = (p2.y() - p1.y()) / total_len

        d1 = self._clearance_from_node(ux, uy)
        d2 = self._clearance_from_node(-ux, -uy)
        # Ensure the two badges never collide with each other when nodes are close
        if d1 + d2 + 26.0 > total_len:
            usable_start = min(d1, total_len * 0.48)
            usable_end = max(total_len - d2, usable_start + 24.0)
            mid = (usable_start + usable_end) / 2.0
            d1 = max(usable_start, mid - 14.0)
            d2_pos = min(total_len - 36.0, mid + 14.0)
            return (
                QPointF(p1.x() + ux * d1, p1.y() + uy * d1),
                QPointF(p1.x() + ux * d2_pos, p1.y() + uy * d2_pos),
            )
        return (
            QPointF(p1.x() + ux * d1, p1.y() + uy * d1),
            QPointF(p2.x() - ux * d2, p2.y() - uy * d2),
        )

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p1 = self.src_node.pos()
        p2 = self.dst_node.pos()

        ct = self.link.cable_type
        if ct in (CableType.SERIAL_DCE, CableType.SERIAL_DTE):
            pen = QPen(QColor("#EF4444"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        elif ct == CableType.CROSSOVER:
            pen = QPen(QColor("#3B82F6"), 2.3, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
        elif ct == CableType.FIBER:
            pen = QPen(QColor("#F59E0B"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        elif ct == CableType.WIRELESS:
            pen = QPen(QColor("#8B5CF6"), 2.1, Qt.PenStyle.DotLine, Qt.PenCapStyle.RoundCap)
        else:
            pen = QPen(
                QColor("#64748B" if self.dark else "#475569"),
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )

        painter.setPen(pen)
        painter.drawLine(p1, p2)

        length = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        painter.setFont(font)
        bg_col = QColor("#16243B" if self.dark else "#FFFFFF")
        border_col = QColor("#2D4669" if self.dark else "#CBD5E1")
        txt_col = QColor("#CBD5E1" if self.dark else "#334155")

        pt1, pt2 = self._badge_points(p1, p2, length)
        pairs = [
            (pt1, self.link.source_port),
            (pt2, self.link.target_port),
        ]
        for pt, port_str in pairs:
            if not port_str:
                continue
            sp = _short_port(port_str)
            w = max(42, len(sp) * 6 + 14)
            rect = QRectF(pt.x() - w / 2, pt.y() - 9.5, w, 19)
            painter.setBrush(QBrush(bg_col))
            painter.setPen(QPen(border_col, 1.0))
            painter.drawRoundedRect(rect, 9.5, 9.5)
            painter.setPen(QPen(txt_col))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, sp)


class DeviceNodeItem(QGraphicsObject):
    """Draggable Cisco network device node item with modern styling."""

    moved = Signal(str, float, float)
    clicked = Signal(str)
    double_clicked = Signal(str)

    def __init__(self, device: DeviceSpec, dark: bool = False) -> None:
        super().__init__()
        self.device = device
        self.dark = dark
        self.links: list[LinkGraphicsItem] = []
        self._hovered = False
        self._drag_start_pos: QPointF | None = None
        self.setPos(device.x, device.y)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setZValue(5)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def boundingRect(self) -> QRectF:
        return QRectF(-68, -42, 136, 128)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill_hex = DEVICE_COLORS.get(self.device.device_type, "#334155")
        base_col = QColor(fill_hex)
        top_col = base_col.lighter(118)
        bot_col = base_col.darker(115)
        badge = DEVICE_BADGES.get(self.device.device_type, "DEV")

        is_sel = self.isSelected()
        is_round = self.device.device_type in (DeviceType.ROUTER, DeviceType.CLOUD)

        # Selection or hover glow halo
        if is_sel or self._hovered:
            halo_col = QColor(233, 162, 59, 68) if is_sel else QColor(59, 130, 246, 48)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(halo_col))
            if is_round:
                painter.drawEllipse(QRectF(-37, -37, 74, 74))
            else:
                painter.drawRoundedRect(QRectF(-41, -32, 82, 64), 15, 15)

        # Soft layered shadow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 55 if self.dark else 28)))
        if is_round:
            painter.drawEllipse(QRectF(-29, -24, 58, 58))
        else:
            painter.drawRoundedRect(QRectF(-34, -20, 68, 50), 12, 12)

        # Gradient body fill
        grad = QLinearGradient(0, -30, 0, 30)
        grad.setColorAt(0.0, top_col)
        grad.setColorAt(1.0, bot_col)
        ring_color = QColor("#F59E0B") if is_sel else (QColor("#334155") if self.dark else QColor("#FFFFFF"))
        ring_width = 3.0 if is_sel else 2.0

        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(ring_color, ring_width))
        if is_round:
            painter.drawEllipse(QRectF(-30, -30, 60, 60))
        else:
            painter.drawRoundedRect(QRectF(-35, -25, 70, 50), 12, 12)

        # Power status LED with crisp border
        led_col = QColor("#22C55E") if self.device.power else QColor("#EF4444")
        painter.setBrush(QBrush(led_col))
        painter.setPen(QPen(QColor("#0F172A" if self.dark else "#FFFFFF"), 1.5))
        painter.drawEllipse(QRectF(17, -21, 9, 9))

        # Device type badge text inside node
        painter.setPen(QPen(QColor("#FFFFFF")))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(QRectF(-33, -14, 66, 28), Qt.AlignmentFlag.AlignCenter, badge)

        # Hostname & Model
        name_col = QColor("#F8FAFC") if self.dark else QColor("#0F172A")
        sub_col = QColor("#94A3B8") if self.dark else QColor("#64748B")

        painter.setPen(QPen(name_col))
        painter.setFont(QFont("Segoe UI", 9.5, QFont.Weight.Bold))
        painter.drawText(QRectF(-64, 31, 128, 18), Qt.AlignmentFlag.AlignCenter, self.device.hostname)

        painter.setPen(QPen(sub_col))
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(QRectF(-64, 47, 128, 15), Qt.AlignmentFlag.AlignCenter, self.device.model)

        # IP Address Pill
        ips = [ic.ip_address for ic in self.device.interfaces if ic.ip_address]
        ip_lbl = "DHCP" if self.device.dhcp_enabled else (ips[0] if ips else "")
        if ip_lbl:
            pill_bg = QColor("#172B4D" if self.dark else "#EFF6FF")
            pill_border = QColor("#2B4C7E" if self.dark else "#BFDBFE")
            ip_col = QColor("#60A5FA" if self.dark else "#1D4ED8")
            pw = min(124, max(54, len(ip_lbl) * 6.5 + 14))
            pill_rect = QRectF(-pw / 2, 63, pw, 17)
            painter.setBrush(QBrush(pill_bg))
            painter.setPen(QPen(pill_border, 1.0))
            painter.drawRoundedRect(pill_rect, 8.5, 8.5)
            painter.setPen(QPen(ip_col))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, ip_lbl)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            pos = self.pos()
            self.device.x = round(pos.x(), 1)
            self.device.y = round(pos.y(), 1)
            for lk in self.links:
                lk.update_geometry()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._drag_start_pos = self.pos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.clicked.emit(self.device.hostname)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)
        if self._drag_start_pos is not None and self.pos() != self._drag_start_pos:
            self.moved.emit(self.device.hostname, self.device.x, self.device.y)
        self._drag_start_pos = None

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit(self.device.hostname)
        super().mouseDoubleClickEvent(event)


class TopologyCanvas(QGraphicsView):
    """Interactive zoomable, pannable, drag-and-drop network topology canvas."""

    device_selected = Signal(str)
    device_moved = Signal(str, float, float)
    device_double_clicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self._scene.setSceneRect(-200, -150, 2600, 1800)
        self.setScene(self._scene)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)

        self._dark = False
        self._nodes: dict[str, DeviceNodeItem] = {}
        self._links: list[LinkGraphicsItem] = []
        self._zoom = 1.0
        self._bg_brush_light = self._make_grid_brush(dark=False)
        self._bg_brush_dark = self._make_grid_brush(dark=True)

    @staticmethod
    def _make_grid_brush(dark: bool) -> QBrush:
        step = 28
        tile = QPixmap(step, step)
        tile.fill(QColor("#0C1524" if dark else "#F8FAFC"))
        p = QPainter(tile)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#21344F" if dark else "#CBD5E1"))
        p.drawEllipse(QPointF(step / 2.0, step / 2.0), 1.25, 1.25)
        p.end()
        return QBrush(tile)

    def set_dark_mode(self, dark: bool) -> None:
        if self._dark == dark:
            return
        self._dark = dark
        for node in self._nodes.values():
            node.dark = dark
            node.update()
        for lk in self._links:
            lk.dark = dark
            lk.update()
        self.resetCachedContent()
        self.viewport().update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, self._bg_brush_dark if self._dark else self._bg_brush_light)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._nodes:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = self.viewport().rect()
            title_col = QColor("#CBD5E1") if self._dark else QColor("#334155")
            sub_col = QColor("#64748B") if self._dark else QColor("#64748B")
            p.setPen(QPen(title_col))
            p.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            p.drawText(
                QRectF(0, r.height() / 2 - 28, r.width(), 26),
                Qt.AlignmentFlag.AlignCenter,
                "No Network Topology Loaded Yet",
            )
            p.setPen(QPen(sub_col))
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(
                QRectF(0, r.height() / 2 + 2, r.width(), 24),
                Qt.AlignmentFlag.AlignCenter,
                "Load a sample lab on the Dashboard, upload an exercise, or click + Add Device.",
            )
            p.end()

    def load_project(self, project: ExerciseProject | None) -> None:
        self._scene.clear()
        self._nodes.clear()
        self._links.clear()
        if project is None:
            self.viewport().update()
            return

        for dev in project.devices:
            node = DeviceNodeItem(dev, dark=self._dark)
            node.clicked.connect(self.device_selected.emit)
            node.moved.connect(self.device_moved.emit)
            node.double_clicked.connect(self.device_double_clicked.emit)
            self._scene.addItem(node)
            self._nodes[dev.hostname] = node

        for lk in project.links:
            n1 = self._nodes.get(lk.source_device)
            n2 = self._nodes.get(lk.target_device)
            if n1 and n2:
                item = LinkGraphicsItem(lk, n1, n2, dark=self._dark)
                self._scene.addItem(item)
                n1.links.append(item)
                n2.links.append(item)
                self._links.append(item)

        self.fit_to_contents()
        self.viewport().update()

    def refresh_device(self, hostname: str) -> None:
        """Repaint a single device node (e.g. after IP edit) without resetting view/zoom."""
        node = self._nodes.get(hostname)
        if node is not None:
            node.update()

    def select_device(self, hostname: str, *, center: bool = False) -> None:
        self._scene.clearSelection()
        node = self._nodes.get(hostname)
        if node:
            node.setSelected(True)
            if center:
                self.centerOn(node)

    def zoom_in(self) -> None:
        if self._zoom < 3.0:
            self._zoom *= 1.12
            self.scale(1.12, 1.12)

    def zoom_out(self) -> None:
        if self._zoom > 0.25:
            self._zoom /= 1.12
            self.scale(1.0 / 1.12, 1.0 / 1.12)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.itemAt(event.pos()) is None and self._nodes:
            self.fit_to_contents()
            return
        super().mouseDoubleClickEvent(event)

    def reset_zoom(self) -> None:
        self.resetTransform()
        self._zoom = 1.0

    def fit_to_contents(self) -> None:
        if not self._nodes:
            self.reset_zoom()
            return
        bounds = self._scene.itemsBoundingRect().adjusted(-100, -90, 100, 100)
        self.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        self._zoom = self.transform().m11()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.angleDelta().y() > 0:
            self.zoom_in()
        else:
            self.zoom_out()
