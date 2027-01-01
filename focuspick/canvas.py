"""Photo viewer: painter units are logical, coordinates are source pixels, zoom is physical."""

from __future__ import annotations

from dataclasses import dataclass

import cv2 as cv
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .align import Box
from .style import AMBER, BG, MUTED, font


def wrap(data: np.ndarray):
    a = np.ascontiguousarray(data)
    return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888)


def image_copy(data):
    return wrap(data).copy()


@dataclass(eq=False)
class Surface:
    key: str
    version: tuple
    rgb: np.ndarray
    full: QImage
    preview: QImage | None

    @classmethod
    def build(cls, frame, area=None):
        # QImage shares packed RGB memory held alive through this object.
        if area is not None:
            data = (
                np.ascontiguousarray(area.crop(frame.rgb)).copy()
                if area.w == frame.size[0]
                else np.ascontiguousarray(area.crop(frame.rgb))
            )
        else:
            data = np.ascontiguousarray(frame.rgb)
        h, w = data.shape[:2]
        preview = None
        if max(w, h) > 2850:
            s = 2400 / max(w, h)
            small = cv.resize(
                data, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv.INTER_AREA
            )
            preview = image_copy(small)
        return cls(frame.key, frame.version, data, wrap(data), preview)

    @property
    def size(self):
        return self.full.width(), self.full.height()


def handles(r):
    x, y, c, d, e, f = r.left(), r.top(), r.center().x(), r.center().y(), r.right(), r.bottom()
    points = {"lt": (x, y), "rt": (e, y), "rb": (e, f), "lb": (x, f)}
    if r.width() >= 45:
        points.update({"t": (c, y), "b": (c, f)})
    if r.height() >= 45:
        points.update({"l": (x, d), "r": (e, d)})
    return points


def clamp(x, lo, hi):
    return min(max(x, lo), hi)


class PhotoView(QWidget):
    chosen = Signal(object)
    placed = Signal(object)
    zoomed = Signal(float)
    navigated = Signal(float, object)
    hint = Signal(str)
    drawing = Signal(object)
    aborted = Signal()

    def __init__(self, inspect=False):
        super().__init__()
        self.inspect = inspect
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.surface = None
        self.wait_text = ""
        self.box = None
        self.manual_size = None
        self.ghost = None
        self.drag = ""
        self.move_mode = False
        self.space = False
        self.center = QPointF(0.5, 0.5)
        self.z = 0.0
        self.grab_mode = ""
        self.tint = AMBER
        self.setAccessibleName("局部放大查看" if inspect else "拖动框选区域")

    def load(self, surface, box=None, keep=False):
        self.surface = surface
        self.wait_text = ""
        self.box = box
        self.manual_size = self.ghost = None
        self.drag = ""
        if not keep:
            self.z = 0.0
            self.center = QPointF(0.5, 0.5)
        self.refresh()

    def clear(self, message=""):
        self.load(None)
        self.wait_text = message
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def area(self, box, warning=False):
        self.box = box
        self.tint = "#F29383" if warning else AMBER
        self.update()

    def set_manual(self, size):
        self.manual_size = size
        self.ghost = None
        self.drag = ""
        self.setCursor(Qt.CrossCursor if size else Qt.ArrowCursor)
        self.update()

    def fit_scale(self):
        if not self.surface:
            return 1.0
        w, h = self.surface.size
        margin = 24 if self.inspect else 32
        return max(0.0001, min((self.width() - margin) / w, (self.height() - margin) / h))

    def scale(self):
        return self.z / self.devicePixelRatioF() if self.z else self.fit_scale()

    def zoom(self):
        return self.scale() * self.devicePixelRatioF()

    def bounds(self):
        w, h = self.surface.size
        s = self.scale()
        return QRectF(
            self.width() / 2 - self.center.x() * w * s,
            self.height() / 2 - self.center.y() * h * s,
            w * s,
            h * s,
        )

    def display(self, box):
        r = self.bounds()
        s = self.scale()
        return QRectF(r.x() + box.x * s, r.y() + box.y * s, box.w * s, box.h * s)

    def at(self, p):
        r = self.bounds()
        w, h = self.surface.size
        return (
            clamp((p.x() - r.x()) / self.scale(), 0, w),
            clamp((p.y() - r.y()) / self.scale(), 0, h),
        )

    def refresh(self, link=False):
        if self.surface:
            # During zoom/pan, keep the image centered on axes that fit the viewport.
            w, h = self.surface.size
            vx = min(0.5, max(0.0, self.width() - 12) / (2 * w * self.scale()))
            vy = min(0.5, max(0.0, self.height() - 12) / (2 * h * self.scale()))
            self.center = QPointF(
                clamp(self.center.x(), vx, 1 - vx), clamp(self.center.y(), vy, 1 - vy)
            )
            self.zoomed.emit(self.zoom())
            if link:
                self.navigated.emit(self.z, QPointF(self.center))
        self.update()

    def sync(self, z, center):
        self.z = z
        self.center = QPointF(center)
        self.refresh()

    def set_zoom(self, z, p=None):
        if not self.surface:
            return
        if not z:
            self.z = 0.0
            self.center = QPointF(0.5, 0.5)
        else:
            anchor = self.at(p) if p is not None else None
            self.z = clamp(
                z,
                min(0.05, 0.7 * self.fit_scale() * self.devicePixelRatioF()),
                max(24.0, 2 * self.fit_scale() * self.devicePixelRatioF()),
            )
            w, h = self.surface.size
            if anchor:
                self.center = QPointF(
                    (anchor[0] - (p.x() - self.width() / 2) / self.scale()) / w,
                    (anchor[1] - (p.y() - self.height() / 2) / self.scale()) / h,
                )
            elif self.box and self.z == 1 and not self.inspect:
                self.center = QPointF(
                    (self.box.x + self.box.w * 0.5) / w, (self.box.y + self.box.h * 0.5) / h
                )
        self.refresh(True)

    def resizeEvent(self, e):
        self.refresh()
        super().resizeEvent(e)

    def wheelEvent(self, e):
        if self.surface and not self.drag:
            delta = e.angleDelta().y() or e.pixelDelta().y() * 4
            self.set_zoom(self.zoom() * 1.22 ** (clamp(delta, -600, 600) / 120), e.position())
        e.accept()

    def _kind(self, p):
        if self.inspect or self.space or self.move_mode:
            return "pan"
        if self.manual_size:
            return "place"
        if self.box:
            r = self.display(self.box)
            if not self.box.w == self.surface.size[0] or not self.box.h == self.surface.size[1]:
                for k, (x, y) in handles(r).items():
                    if abs(p.x() - x) < 6 and abs(p.y() - y) < 6:
                        return k
                if r.contains(p):
                    return "move"
        return "new"

    def _cursor(self, p):
        if not self.surface:
            return
        mode = self.drag or self._kind(p)
        self.setCursor(
            {
                "pan": Qt.ClosedHandCursor if self.drag else Qt.OpenHandCursor,
                "move": Qt.SizeAllCursor,
                "lt": Qt.SizeFDiagCursor,
                "rb": Qt.SizeFDiagCursor,
                "rt": Qt.SizeBDiagCursor,
                "lb": Qt.SizeBDiagCursor,
                "l": Qt.SizeHorCursor,
                "r": Qt.SizeHorCursor,
                "t": Qt.SizeVerCursor,
                "b": Qt.SizeVerCursor,
            }.get(mode, Qt.CrossCursor)
        )

    def _manual_box(self, p):
        x, y = self.at(p)
        w, h = self.manual_size
        W, H = self.surface.size
        return Box(clamp(round(x - w / 2), 0, W - w), clamp(round(y - h / 2), 0, H - h), w, h)

    def mousePressEvent(self, e):
        if not self.surface or self.drag:
            return
        self.setFocus()
        pos = e.position()
        if e.button() in (Qt.RightButton, Qt.MiddleButton):
            mode = "pan"
        elif e.button() == Qt.LeftButton:
            mode = self._kind(pos)
            if not self.bounds().adjusted(-2, -2, 2, 2).contains(pos) and mode != "pan":
                return
            if e.modifiers() & Qt.ShiftModifier and not self.inspect and not self.manual_size:
                mode = "new"
        else:
            return
        self.drag = mode
        self.start = pos
        self.start_center = QPointF(self.center)
        self.first = self.at(pos)
        self.old = self.box
        self._cursor(pos)
        if mode == "place":
            self.ghost = self._manual_box(pos)
        self.update()

    def mouseMoveEvent(self, e):
        if not self.surface:
            return
        p = e.position()
        self._cursor(p)
        if self.manual_size and self.drag in ("place", ""):
            self.ghost = self._manual_box(p) if self.bounds().contains(p) else None
            self.update()
            return
        if not self.drag:
            return
        if self.drag == "pan":
            d = p - self.start
            r = self.bounds()
            self.center = self.start_center - QPointF(d.x() / r.width(), d.y() / r.height())
            self.refresh(True)
            return
        W, H = self.surface.size
        x, y = self.at(p)
        sx, sy = self.first
        if self.drag == "move":
            ox, oy, w, h = self.old
            self.box = Box(
                clamp(ox + round(x - sx), 0, W - w), clamp(oy + round(y - sy), 0, H - h), w, h
            )
        else:
            if self.drag != "new":
                old = self.old
                sx = old.right if "l" in self.drag else old.x
                sy = old.bottom if "t" in self.drag else old.y
                if self.drag in ("l", "r"):
                    y = old.bottom
                if self.drag in ("t", "b"):
                    x = old.right
            x0, y0, x1, y1 = map(round, (min(sx, x), min(sy, y), max(sx, x), max(sy, y)))
            self.box = Box(x0, y0, x1 - x0, y1 - y0)
        self.drawing.emit(self.box)
        self.update()

    def mouseReleaseEvent(self, e):
        if not self.drag or not self.surface:
            return
        mode = self.drag
        if mode not in ("pan", "place") and (e.position() - self.start).manhattanLength() >= 2:
            self.mouseMoveEvent(e)
        self.drag = ""
        if mode == "place":
            if self.bounds().contains(e.position()):
                box = self._manual_box(e.position())
                self.set_manual(None)
                self.placed.emit(box)
        elif mode != "pan":
            if (e.position() - self.start).manhattanLength() < 2:
                self.box = self.old
            elif not self.box or not self.box.valid(self.surface.size):
                self.box = self.old
                self.hint.emit("请框选更大范围，最小为 16 × 16 像素")
            elif self.old != self.box:
                self.chosen.emit(self.box)
            self.drawing.emit(self.box)
        self._cursor(e.position())
        self.update()

    def cancel(self):
        if self.drag:
            if self.drag not in ("pan", "place"):
                self.box = self.old
            self.drag = ""
            self.drawing.emit(self.box)
            self.update()
            return True
        return False

    def mouseDoubleClickEvent(self, e):
        if self.surface and not self.manual_size and e.button() == Qt.LeftButton:
            self.cancel()
            self.set_zoom(1.0 if abs(self.zoom() - 1) > 0.01 else 0.0, e.position())

    def leaveEvent(self, e):
        self.ghost = None
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), BG)
        try:
            if not self.surface:
                p.setFont(font(14))
                p.setPen(QColor(MUTED))
                p.drawText(self.rect(), Qt.AlignCenter, self.wait_text)
                return
            r = self.bounds()
            img = self.surface.full
            small = self.surface.preview
            if small and self.zoom() * img.width() <= small.width() * 1.08:
                img = small
            p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom() < 0.999)
            p.drawImage(r, img, QRectF(img.rect()))
            if self.inspect:
                return
            if self.manual_size and self.ghost:
                self._paint_box(p, self.ghost, "#88DACC", False)
            elif self.box:
                self._paint_box(p, self.box, self.tint, True)
        finally:
            p.end()

    def _paint_box(self, p, box, color, knobs):
        rect = self.display(box)
        path = QPainterPath()
        path.addRect(self.bounds())
        path.addRect(rect)
        p.fillPath(path, QColor(0, 0, 0, 68))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(0, 0, 0, 135), 3.0))
        p.drawRect(rect)
        p.setPen(QPen(QColor(color), 1.65))
        p.drawRect(rect)
        if knobs and not self.drag:
            p.setPen(QPen(QColor("#201E1C"), 0.9))
            p.setBrush(QColor(color))
            for k, (x, y) in handles(rect).items():
                sz = 6 if len(k) == 2 else 5
                p.drawRoundedRect(QRectF(x - sz / 2, y - sz / 2, sz, sz), 1.2, 1.2)
        if (self.drag and self.drag != "pan") or self.manual_size:
            caption = f"{box.w} × {box.h} px"
            p.setFont(font(12, True, True))
            width = p.fontMetrics().horizontalAdvance(caption) + 16
            x = clamp(rect.left(), 4, self.width() - width - 4)
            y = (
                rect.top() - 29
                if rect.top() >= 30
                else clamp(rect.bottom() + 5, 4, self.height() - 26)
            )
            tag = QRectF(x, y, width, 23)
            p.setBrush(QColor(color))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(tag, 4, 4)
            p.setPen(QColor("#191A1D"))
            p.drawText(tag, Qt.AlignCenter, caption)
