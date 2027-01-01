"""Linked, original-pixel crop viewers and optional SFR display."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .canvas import PhotoView
from .photos import name
from .style import (
    AMBER,
    INK,
    LINE,
    MINT,
    MUTED,
    column,
    font,
    label,
    line,
    row,
    surround,
)


class Curve(QWidget):
    def __init__(self):
        super().__init__()
        self.readings = []
        self.setFixedHeight(150)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def plot(self, readings):
        self.readings = readings
        self.setVisible(bool(readings))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#181A1F"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(11, False, True))
        maxf = 1 if any(r.value > 0.50 for r in self.readings) else 0.5
        left, t, w, h = 58, 17, self.width() - 86, self.height() - 46
        maxy = max([1.15] + [min(2.0, max(r.curve) * 1.06) for r in self.readings])

        def x(f):
            return left + w * f / maxf

        def y(v):
            return t + h * (1 - v / maxy)

        p.setPen(QColor(MUTED))
        p.drawText(9, 18, "MTF")
        for c in [0, 0.5, 1]:
            p.setPen(
                QPen(
                    QColor("#505562" if c == 0.5 else LINE),
                    1,
                    Qt.DashLine if c == 0.5 else Qt.SolidLine,
                )
            )
            p.drawLine(QPointF(left, y(c)), QPointF(left + w, y(c)))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(9, y(c) - 8, 40, 16), Qt.AlignRight | Qt.AlignVCenter, str(c))
        for i in range(6):
            q = maxf * i / 5
            p.setPen(QColor(LINE))
            p.drawLine(QPointF(x(q), y(0)), QPointF(x(q), t))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(x(q) - 35, t + h + 5, 65, 16),
                Qt.AlignCenter,
                f"{q:.1f}" + (" cy/px" if i == 5 else ""),
            )
        for r, color in zip(self.readings, (AMBER, MINT)):
            path = QPainterPath()
            for i, val in enumerate(r.curve[: int(maxf * 200) + 1]):
                (path.lineTo if i else path.moveTo)(x(i / 200), y(min(maxy, val)))
            p.setPen(QPen(QColor(color), 1.8, Qt.DashLine if color == MINT else Qt.SolidLine))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(QPen(QColor(color), 1.1, Qt.DashLine))
            p.drawLine(QPointF(x(r.value), y(0.5)), QPointF(x(r.value), y(0)))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x(r.value), y(0.5)), 3.2, 3.2)
        p.end()


class Panel(QWidget):
    def __init__(self, first):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.info = ""
        self.result = None
        self.tint = AMBER if first else MINT
        v = column(self, 0)
        strip = surround("#191B1F")
        strip.setFixedHeight(41)
        h = row(strip, 9, (12, 0, 12, 0))
        self.position = label("", 13, self.tint, True)
        self.name = label("", 13, INK)
        self.name.setMinimumWidth(1)
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.value = label("", 14, self.tint, True, True)
        h.addWidget(self.position)
        h.addWidget(self.name, 1)
        h.addWidget(self.value)
        v.addWidget(strip)
        self.view = PhotoView(inspect=True)
        v.addWidget(self.view, 1)

    def caption(self, result, mtf):
        self.result = result
        self.position.setText(f"#{result.rank:02d}" if result.rank else "未排名")
        self.info = name(result.key)
        self.name.setToolTip(result.key)
        score = (
            (f"{result.value:.3f} cy/px" if mtf else f"{result.relative:.1f}") if result.ok else "—"
        )
        self.value.setText(score)
        self.elide()

    def resizeEvent(self, e):
        self.elide()
        super().resizeEvent(e)

    def elide(self):
        self.name.setText(
            self.name.fontMetrics().elidedText(
                self.info,
                Qt.ElideMiddle,
                max(
                    50,
                    self.width()
                    - self.position.sizeHint().width()
                    - self.value.sizeHint().width()
                    - 48,
                ),
            )
        )


class Comparison(QWidget):
    def __init__(self):
        super().__init__()
        v = column(self, 0)
        h = row(space=0)
        self.left, self.right = Panel(True), Panel(False)
        h.addWidget(self.left, 1)
        h.addWidget(line(True))
        h.addWidget(self.right, 1)
        v.addLayout(h, 1)
        self.chart = Curve()
        self.backup = None
        self.mtf = False
        v.addWidget(self.chart)
        self.left.view.navigated.connect(self.right.view.sync)
        self.right.view.navigated.connect(self.left.view.sync)

    def reset(self):
        self.backup = None
        for pane in (self.left, self.right):
            pane.view.clear()
            pane.result = None
        self.chart.plot([])

    def peek(self, pressed):
        """Show the leader at the candidate's exact screen position only while held."""
        if pressed:
            if self.backup or not self.left.view.surface or not self.right.view.surface:
                return
            self.backup = (self.right.result, self.right.view.surface)
            candidate = self.left.result
            surface = self.left.view.surface
        elif self.backup:
            candidate, surface = self.backup
            self.backup = None
        else:
            return
        self.right.caption(candidate, self.mtf)
        if pressed:
            self.right.position.setText("第一名")
            self.right.elide()
        self.right.view.load(surface, keep=True)
        if self.mtf:
            series = [self.left.result.reading]
            if not pressed:
                series.append(candidate.reading)
            self.chart.plot(series)

    def display(self, left, right, mtf, reset):
        self.mtf = mtf
        self.backup = None
        nav = self.left.view.z, self.left.view.center
        for pane, (r, s) in zip((self.left, self.right), (left, right)):
            pane.caption(r, mtf)
            pane.view.load(s)
        self.chart.plot([r.reading for r in (left[0], right[0]) if r.ok] if mtf else [])
        self.left.view.set_zoom(0)
        if not reset and nav[0]:
            for pane in (self.left, self.right):
                pane.view.sync(*nav)
