"""The start screen uses the same photograph as the interactive two-target demonstration."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QSizePolicy, QWidget

from .photos import ASSETS
from .style import AMBER, INK, MUTED, button, column, font, icon, label, row


class Example(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.img = QImage(str(ASSETS / "birds.jpg"))
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("体验模拟连拍，分别框选两只鸟的眼睛")
        self.hot = False

    def enterEvent(self, e):
        self.hot = True
        self.update()

    def leaveEvent(self, e):
        self.hot = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(-18, 0, w + 18, h), 15, 15)
        p.setClipPath(path)
        s = max(w / 1150, h / 935)
        x = min(0, w * 0.5 - 665 * s)
        y = min(0, h * 0.37 - 316 * s)
        p.drawImage(QRectF(x, y, 1280 * s, 1024 * s), self.img, QRectF(self.img.rect()))
        rect = QRectF(x + 412 * s, y + 183 * s, 185 * s, 161 * s)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        shade.addRect(rect)
        p.fillPath(shade, QColor(8, 10, 16, 18 if self.hot else 42))
        gradient = QLinearGradient(0, h - 125, 0, h)
        gradient.setColorAt(0, QColor(0, 0, 0, 0))
        gradient.setColorAt(1, QColor(0, 0, 0, 165))
        p.fillRect(self.rect(), gradient)
        p.setPen(QPen(QColor(0, 0, 0, 155), 3.5))
        p.drawRect(rect)
        p.setPen(QPen(QColor(AMBER), 1.7))
        p.drawRect(rect)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(AMBER))
        for pt in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
            p.drawRoundedRect(QRectF(pt.x() - 3, pt.y() - 3, 6, 6), 1, 1)
        badge = QRectF(rect.x() - 2, rect.y() - 27, 97, 22)
        p.drawRoundedRect(badge, 4, 4)
        p.setFont(font(12, True, True))
        p.setPen(QColor("#2C2414"))
        p.drawText(badge, Qt.AlignCenter, "185 × 161 px")
        active = self.hot or self.hasFocus()
        fill = QColor("#FFF4DC") if active else QColor(25, 25, 26, 206)
        p.setPen(QPen(QColor(255, 255, 255, 77), 1.0))
        p.setBrush(fill)
        tag = QRectF(22, h - 58, 167, 37)
        p.drawRoundedRect(tag, 8, 8)
        fg = "#282015" if active else INK
        p.setPen(QColor(fg))
        p.setFont(font(13, True))
        p.drawText(tag.adjusted(14, 0, -24, 0), Qt.AlignLeft | Qt.AlignVCenter, "试用 6 张模拟连拍")
        icon("right", fg).paint(p, 159, h - 48, 17, 17)
        p.end()


class Welcome(QWidget):
    demo = Signal()
    files = Signal()
    directory = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("welcome")
        self.hero = QFrame(self)
        self.hero.setObjectName("hero")
        self.hero.setStyleSheet(
            "QFrame#hero { background:#1E2025; border:1px solid #353840; border-radius:16px; }"
        )
        h = row(self.hero, 0, (1, 1, 1, 1))
        self.left = QWidget()
        self.left.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        v = column(self.left, 0, (46, 18, 20, 18))
        self.v = v
        v.addStretch(1)
        self.eyebrow = label("局部清晰度选片", 14, AMBER, True)
        v.addWidget(self.eyebrow)
        v.addSpacing(12)
        self.title = label("拖入一组相似照片", 29, INK, True)
        v.addWidget(self.title)
        v.addSpacing(12)
        self.subtitle = label(
            "框选眼睛、文字或其他细节，\n自动选出这一区域最清晰的一张。", 15, "#C6CBD4"
        )
        self.subtitle.setTextFormat(Qt.RichText)
        self.subtitle.setText(
            '<p style="line-height:140%">框选眼睛、文字或其他细节，<br>自动选出这一区域最清晰的一张。</p>'
        )
        self.subtitle.setMinimumHeight(54)
        v.addWidget(self.subtitle)
        v.addSpacing(26)
        actions = row(space=10)
        self.pick = button("添加照片", "new", "primary", "选择多张照片   Ctrl+O", 40)
        self.dir = button("打开文件夹", "folder", "border", "导入文件夹内的照片   Ctrl+Shift+O", 40)
        self.pick.clicked.connect(self.files.emit)
        self.dir.clicked.connect(self.directory.emit)
        actions.addWidget(self.pick)
        actions.addWidget(self.dir)
        actions.addStretch()
        v.addLayout(actions)
        v.addSpacing(19)
        self.formats = label("支持 JPG、PNG、HEIC、TIFF 和常见 RAW 等", 12, MUTED)
        v.addWidget(self.formats)
        v.addStretch(1)
        self.sample = Example()
        self.sample.setFocusPolicy(Qt.StrongFocus)
        self.sample.setAccessibleName("试用六张模拟连拍")
        self.sample.clicked.connect(self.demo.emit)
        h.addWidget(self.left, 48)
        h.addWidget(self.sample, 52)
        self.note = label("也可以拖入文件夹    ·    仅读取当前目录的照片", 12, MUTED)
        self.note.setParent(self)
        self.note.setAlignment(Qt.AlignCenter)

    def resizeEvent(self, e):
        w = min(1010, self.width() - 80)
        h = min(465, int(w * 0.49), max(310, self.height() - 94))
        y = (self.height() - h) // 2 - 12
        self.hero.setGeometry((self.width() - w) // 2, y, w, h)
        self.note.setGeometry(0, y + h + 17, self.width(), 24)
        inset = 48 if w >= 928 else 26
        self.v.setContentsMargins(inset, 8, 8, 8)
        self.title.setFont(font(30 if w >= 900 else 26, True))
        self.formats.setFont(font(12 if w >= 800 else 11))
        super().resizeEvent(e)
