"""Compact dark theme and vector controls that scale with the display."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

INK = "#F1F2F5"
MUTED = "#A3A8B1"
DIM = "#777E89"
AMBER = "#FFBE57"
DARK = "#17181B"
CANVAS = "#101113"
PANEL = "#1B1D21"
LINE = "#303339"
WARM = "#322C23"
MINT = "#7ED6B2"
BG = QColor(CANVAS)

_ICONS = {
    "frame": "M9 3H5Q3 3 3 5V9 M15 3H19Q21 3 21 5V9 M3 15V19Q3 21 5 21H9 M21 15V19Q21 21 19 21H15 M6.9 12A5.1 5.1 0 1 1 17.1 12A5.1 5.1 0 1 1 6.9 12 M10.8 12A1.2 1.2 0 1 1 13.2 12A1.2 1.2 0 1 1 10.8 12",
    "plus": "M12 5V19M5 12H19",
    "minus": "M5 12H19",
    "new": "M14 3H5Q3 3 3 5V19Q3 21 5 21H19Q21 21 21 19V10 M3 17L9 11L13 15L15 13L21 19 M18 2V8M15 5H21 M7 7H7.1",
    "folder": "M3 6Q3 4 5 4H10L12 7H19Q21 7 21 9V18Q21 20 19 20H5Q3 20 3 18Z M3 10H21",
    "photo": "M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3 M3 17L9 11L13 15L16 12L21 17 M14 7.7A1.6 1.6 0 1 0 17.2 7.7A1.6 1.6 0 1 0 14 7.7",
    "copy": "M10 8H19Q21 8 21 10V19Q21 21 19 21H10Q8 21 8 19V10Q8 8 10 8 M15 5Q15 3 13 3H5Q3 3 3 5V13Q3 15 5 15",
    "save": "M4 14V18Q4 20 6 20H18Q20 20 20 18V14 M12 3V15M7 10L12 15L17 10",
    "locate": "M7 5H4Q3 5 3 6V19Q3 21 5 21H18Q19 21 19 20V16 M10 14L21 3 M13 3H21V11",
    "help": "M2.5 12A9.5 9.5 0 1 0 21.5 12A9.5 9.5 0 1 0 2.5 12 M9 9A3 3 0 1 1 13 11.9Q12 12.5 12 14 M12 17V17.3",
    "compare": "M4 4H20Q21 4 21 5V19Q21 20 20 20H4Q3 20 3 19V5Q3 4 4 4M12 4V20 M15.4 15L18 12L21 15 M3 16L7.5 11L12 16",
    "fit": "M9 4H5Q4 4 4 5V9 M15 4H19Q20 4 20 5V9 M4 15V19Q4 20 5 20H9 M20 15V19Q20 20 19 20H15",
    "box": "M4 5V8M8 4H5M11 4H13M16 4H19M20 5V8M20 11V13M20 16V19M19 20H16M13 20H11M8 20H5M4 19V16M4 13V11",
    "move": "M3 12H21M12 3V21M6 9L3 12L6 15M18 9L21 12L18 15M9 6L12 3L15 6M9 18L12 21L15 18",
    "trash": "M3 6H21M6 6L7 20Q7 21 8 21H16Q17 21 17 20L18 6M9 6V4Q9 3 10 3H14Q15 3 15 4V6M10 10V17M14 10V17",
    "refresh": "M4 10A8 8 0 1 1 5 16M4 4V10H10",
    "csv": "M5 4H19Q21 4 21 6V18Q21 20 19 20H5Q3 20 3 18V6Q3 4 5 4M3 9H21M3 14H21M9 9V20",
    "right": "M5 12H19M13 6L19 12L13 18",
    "chev": "M6 9L12 15L18 9",
    "check": "M4 12L9.5 17.5L20 6.5",
    "close": "M6 6L18 18M18 6L6 18",
    "dots": "M5 12v.3 M12 12v.3 M19 12v.3",
    "shield": "M12 3L4 6V11Q4 18 12 21Q20 18 20 11V6Z M8.8 11.5L11 13.6L15.5 9.2",
    "rank": "M4 6H20M4 12H16M4 18H12",
    "focus": "M4 12A8 8 0 1 0 20 12A8 8 0 1 0 4 12M9 12H15M12 9V15M12 2V5M2 12H5M19 12H22M12 19V22",
    "chart": "M3 4V20H21 M5 7C13 7 11 16 21 16 M5 11C13 11 11 18 21 18",
    "star": "M12 2L15 8.4L22 9.4L16.8 14.5L18 21.5L12 18L6 21.5L7.2 14.5L2 9.4L9 8.4Z",
}


def stroke(name, color=INK, weight=1.7):
    path = _ICONS[name]
    return f'<path d="{path}" stroke="{color}" stroke-width="{weight}" fill="none" stroke-linejoin="round" stroke-linecap="round"/>'


def svg(contents):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
        + contents
        + "</svg>"
    ).encode()


def mark_svg():
    return svg(
        '<rect x="0" y="0" width="24" height="24" rx="6" fill="'
        + AMBER
        + '"/>'
        + '<g transform="translate(2.2 2.2) scale(.8167)">'
        + stroke("frame", "#201A11", 2.2)
        + "</g>"
    )


def vector_pixmap(data, size, scale=2):
    p = QPixmap(size * scale, size * scale)
    p.fill(Qt.transparent)
    canvas = QPainter(p)
    QSvgRenderer(QByteArray(data)).render(canvas)
    canvas.end()
    p.setDevicePixelRatio(scale)
    return p


@lru_cache(maxsize=150)
def icon(key, color=INK, size=18):
    if key == "brand":
        v = QIcon()
        for dim in (16, 24, 32, 48, 64, 128, 256):
            v.addPixmap(vector_pixmap(mark_svg(), dim, 1))
        return v
    w = 2.9 if key == "dots" else 1.75
    v = QIcon(vector_pixmap(svg(stroke(key, color, w)), size))
    v.addPixmap(vector_pixmap(svg(stroke(key, "#686D77", w)), size), QIcon.Disabled)
    return v


def font(size=13, bold=False, latin=False):
    f = QFont("Segoe UI" if latin else "Microsoft YaHei UI")
    f.setPixelSize(size)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def label(text="", size=13, color=INK, bold=False, latin=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setFont(font(size, bold, latin))
    w.setStyleSheet(f"color:{color};background:transparent;")
    return w


def button(text="", glyph=None, kind="soft", tip="", height=34, width=0, sz=17):
    w = QPushButton(text)
    w.setProperty("kind", kind)
    w.setCursor(Qt.PointingHandCursor)
    w.setFont(font(13, kind == "primary"))
    w.setFixedHeight(height)
    if width:
        w.setFixedWidth(width)
    if tip:
        w.setToolTip(tip)
    w.setAccessibleName(text or tip)
    if glyph:
        fg = (
            "#221B12"
            if kind == "primary"
            else (AMBER if kind == "gold" else (MUTED if kind == "muted" else INK))
        )
        w.setIcon(icon(glyph, fg, sz))
        w.setIconSize(QSize(sz, sz))
        if text:
            w.setText(" " + text)
        else:
            w.setProperty("square", "1")
    return w


def row(w=None, space=8, margins=(0, 0, 0, 0)):
    v = QHBoxLayout(w)
    v.setSpacing(space)
    v.setContentsMargins(*margins)
    return v


def column(w=None, space=8, margins=(0, 0, 0, 0)):
    v = QVBoxLayout(w)
    v.setSpacing(space)
    v.setContentsMargins(*margins)
    return v


def surround(col=PANEL):
    w = QFrame()
    w.setObjectName("panel")
    w.setStyleSheet("QFrame#panel{background:" + col + ";border:0;}")
    return w


def line(vertical=False, length=0):
    w = QFrame()
    w.setStyleSheet("background:" + LINE + ";border:none;")
    if vertical:
        w.setFixedWidth(1)
        if length:
            w.setFixedHeight(length)
    else:
        w.setFixedHeight(1)
    return w


class Choice(QComboBox):
    def __init__(self, options, width):
        super().__init__()
        self.addItems(options)
        self.setFont(font(13))
        self.setFixedSize(width, 33)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)

    def wheelEvent(self, e):
        e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        icon("chev", MUTED, 16).paint(p, self.width() - 23, (self.height() - 16) // 2, 16, 16)
        p.end()


QSS = """
QMainWindow, QDialog { background:#17181B; }
QWidget { color:#F1F2F5; outline:none; }
QLabel { background:transparent; }
QPushButton { background:#2A2D33; border:1px solid transparent; border-radius:6px; padding:0px 12px; }
QPushButton[kind=flat], QPushButton[kind=muted], QPushButton[kind=gold] { background:transparent; }
QPushButton[kind=muted] { color:#ADB2BC; }
QPushButton[kind=gold] { color:#FFBE57; }
QPushButton[kind=border] { background:#22252A; border:1px solid #3A3E46; }
QPushButton[kind=seg] { background:transparent; color:#ADB2BC; padding:0px 10px; border-radius:5px; }
QPushButton[square="1"] { padding:0; }
QPushButton:hover { background:#383B43; color:#FFFFFF; }
QPushButton:pressed { background:#454A52; }
QPushButton:checked { background:#383B42; color:#FFF; }
QPushButton:focus { border:1px solid #717887; }
QPushButton:disabled { color:#686E78; background:transparent; }
QPushButton[kind=primary] { color:#201910; background:#FFBE57; }
QPushButton[kind=primary]:hover { color:#211909; background:#FFCE7D; }
QPushButton[kind=primary]:pressed { background:#F1AC40; }
QPushButton[kind=primary]:disabled { background:#37342E; color:#948974; }
QPushButton::menu-indicator { width:0px; height:0px; }
QComboBox { background:#25282E; color:#F0F1F4; border:1px solid #3A3F46; border-radius:6px; padding-left:10px; }
QComboBox::drop-down { width:23px; border:none; }
QComboBox::down-arrow { image:none; width:0; }
QComboBox:hover { border-color:#636973; }
QComboBox QAbstractItemView { background:#25282E; border:1px solid #414650; selection-background-color:#424750; padding:3px; }
QComboBox QAbstractItemView::item { min-height:29px; padding:3px; }
QListView { border:0; background:transparent; }
QScrollBar:vertical { background:transparent; width:9px; margin:1px; border:0; }
QScrollBar::handle:vertical { background:#484D55; border-radius:3px; min-height:35px; }
QScrollBar::handle:vertical:hover { background:#676E79; }
QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QProgressBar { background:#31343A; border:0; border-radius:2px; }
QProgressBar::chunk { background:#FFBE57; border-radius:2px; }
QMenu { background:#24272D; border:1px solid #42464F; padding:5px; }
QMenu::item { padding:7px 25px 7px 15px; border-radius:4px; }
QMenu::item:selected { background:#3D414A; }
QMenu::item:disabled { color:#838792; }
QMenu::separator { height:1px; background:#393D45; margin:4px 6px; }
QToolTip { background:#353941; border:1px solid #515866; padding:5px; color:#F1F2F5; }
QTextBrowser { border:0;background:transparent; }
"""


def setup(app: QApplication):
    app.setApplicationName("焦选 FocusPick")
    app.setStyle("Fusion")
    app.setFont(font(13))
    pal = app.palette()
    for role, c in [
        (QPalette.Window, DARK),
        (QPalette.Base, PANEL),
        (QPalette.Text, INK),
        (QPalette.WindowText, INK),
        (QPalette.Button, "#282B30"),
        (QPalette.ButtonText, INK),
        (QPalette.Highlight, "#454C58"),
        (QPalette.HighlightedText, INK),
        (QPalette.ToolTipBase, "#30343A"),
        (QPalette.ToolTipText, INK),
    ]:
        pal.setColor(role, QColor(c))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
    app.setWindowIcon(icon("brand"))
