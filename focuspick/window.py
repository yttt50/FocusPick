"""Desktop interaction, import, region selection, ranking and non-destructive export."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QPointF, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QDesktopServices,
    QImage,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMenu,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QWidget,
)

from .align import Box
from .analysis import Ranking, Request, Result, analyze
from .canvas import PhotoView, Surface, image_copy
from .compare import Comparison, Curve
from .detail import InvalidRegion
from .export import copy_photo, write_csv
from .listing import PhotoList
from .photos import (
    DEMO,
    DEMO_RECT,
    FILTER,
    Frame,
    PhotoCache,
    PhotoError,
    discover,
    error_text,
    name,
    reduced,
    stamp,
)
from .style import (
    AMBER,
    DARK,
    INK,
    MINT,
    MUTED,
    Choice,
    button,
    column,
    font,
    icon,
    label,
    line,
    mark_svg,
    row,
    surround,
    vector_pixmap,
)
from .tasks import Jobs
from .welcome import Welcome


def set_color(w, col):
    w.setStyleSheet("color:" + col + ";background:transparent;")


def stretch_label(text="", px=13, color=INK, bold=False):
    w = label(text, px, color, bold)
    w.setMinimumWidth(1)
    w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return w


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("焦选 FocusPick  ·  局部清晰度选片")
        bounds = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(870, 525)
        self.resize(
            min(1380, max(870, bounds.width() - 80)), min(882, max(525, bounds.height() - 82))
        )
        self.move(bounds.center() - self.rect().center())
        self.setAcceptDrops(True)
        self.cache = PhotoCache()
        self.jobs = Jobs()
        self.keys = []
        self.focus = ""
        self.rank: Ranking | None = None
        self.previous: Ranking | None = None
        self.request: Request | None = None
        self.live = False
        self.running = False
        self.comparing = False
        self.manual = False
        self.demo = False
        self.seconds = 0
        self.done_count = 0
        self.pending_demo = False
        self.pending_command = None
        self.copying = False
        self.last_dir = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
        self.last_destination = ""
        self.anchor_label = ""
        self.shortcuts = []
        self.started = 0.0
        self.last_seen = None
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.start)
        self._build()
        self._wire()
        self._home()

    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = column(root, 0)
        self.header = surround("#1B1C20")
        self.header.setFixedHeight(66)
        h = row(self.header, 9, (20, 0, 17, 0))
        brand = QLabel()
        brand.setPixmap(vector_pixmap(mark_svg(), 32, 3))
        h.addWidget(brand)
        h.addWidget(label("焦选", 19, INK, True))
        self.english = label("FocusPick", 16, "#D5D8DF", True, True)
        h.addWidget(self.english)
        h.addSpacing(10)
        self.imports = QWidget()
        r = row(self.imports, 7)
        r.addWidget(line(True, 25))
        r.addSpacing(10)
        self.add = button("添加照片", "new", "soft", "将照片加入当前组   Ctrl+O")
        self.add_dir = button("添加文件夹", "folder", "soft", "添加当前目录中的照片   Ctrl+Shift+O")
        self.restart = button("清空列表", None, "muted", "开始新的一组，不会删除文件   Ctrl+N")
        for w in (self.add, self.add_dir, self.restart):
            r.addWidget(w)
        h.addWidget(self.imports)
        h.addStretch(1)
        self.private = label("仅本机处理   ·   不修改原片", 13, MUTED)
        self.shield = QLabel()
        self.shield.setPixmap(icon("shield", MINT, 18).pixmap(18, 18))
        h.addWidget(self.shield)
        h.addWidget(self.private)
        self.csv = button(
            "导出 CSV", "csv", "border", "保存清晰度排名、选框位置与备注   Ctrl+E", 36
        )
        self.copy = button(
            "复制第一名", "copy", "primary", "选择目标文件夹，复制未修改的第一名原文件   Ctrl+S", 36
        )
        self.demo_badge = label("模拟连拍", 13, AMBER, True)
        self.real_pick = button("选择自己的照片", "new", "primary", "退出示例并打开照片", 36)
        for w in (self.demo_badge, self.csv, self.copy, self.real_pick):
            h.addWidget(w)
        h.addSpacing(3)
        h.addWidget(line(True, 21))
        self.help = button("", "help", "muted", "使用说明与快捷键   F1", 34, 34, 20)
        h.addWidget(self.help)
        layout.addWidget(self.header)
        layout.addWidget(line())
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.welcome = Welcome()
        self.pages.addWidget(self.welcome)
        self.workspace = QWidget()
        self.pages.addWidget(self.workspace)
        center = row(self.workspace, 0)
        self.left = surround(DARK)
        self.left.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        center.addWidget(self.left, 1)
        center.addWidget(line(True))
        self.sidebar = surround()
        center.addWidget(self.sidebar)
        self._left_pane()
        self._right_pane()
        self.toast = label("", 13, INK, False)
        self.toast.setParent(root)
        self.toast.setStyleSheet(
            "background:#333840; color:#F4F6FA; border:1px solid #535A65; border-radius:8px; padding:11px 16px;"
        )
        self.toast.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.toast.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.toast.hide)
        self.drop_hint = QLabel("松开鼠标以导入照片", root)
        self.drop_hint.setStyleSheet(
            "background:rgba(24,27,32,224); color:#FFCA73; border:2px dashed #FFBE57; border-radius:14px;"
        )
        self.drop_hint.setFont(font(22, True))
        self.drop_hint.setAlignment(Qt.AlignCenter)
        self.drop_hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.drop_hint.hide()
        self._responsive()

    def _left_pane(self):
        v = column(self.left, 0)
        bar = surround("#1A1C20")
        bar.setFixedHeight(54)
        h = row(bar, 3, (14, 0, 12, 0))
        tab = QFrame()
        tab.setObjectName("tabs")
        tab.setFixedHeight(36)
        tab.setStyleSheet("QFrame#tabs{background:#111215;border-radius:7px;}")
        seg = row(tab, 2, (3, 3, 3, 3))
        self.full_btn = button("框选区域", "box", "seg", "回到原图框选   C", 30)
        self.comp_btn = button("局部对比", "compare", "seg", "左右同步放大第一名与所选照片   C", 30)
        for btn in (self.full_btn, self.comp_btn):
            btn.setCheckable(True)
            seg.addWidget(btn)
        h.addWidget(tab)
        h.addSpacing(8)
        self.all_btn = button("全图", None, "muted", "比较完整画面   Ctrl+A", 31)
        self.exact_btn = button("精确选框", None, "muted", "输入选框位置和尺寸   R", 31)
        self.peek_btn = button(
            "按住看第一名",
            None,
            "soft",
            "按住鼠标或 B 键，在右侧显示第一名。松开返回候选照片。",
            31,
        )
        self.erase = button("", "refresh", "muted", "清除选框，重新开始   Esc", 31, 31)
        h.addWidget(self.all_btn)
        h.addWidget(self.exact_btn)
        h.addWidget(self.peek_btn)
        h.addWidget(self.erase)
        h.addStretch(1)
        self.out_btn = button("", "minus", "muted", "缩小   −", 31, 29)
        self.in_btn = button("", "plus", "muted", "放大   +", 31, 29)
        self.percent = label("—", 13, "#D3D6DC", False, True)
        self.percent.setAlignment(Qt.AlignCenter)
        self.percent.setFixedWidth(55)
        self.actual_btn = button("1:1", None, "muted", "原图一像素对应屏幕一像素   1", 31, 46)
        self.actual_btn.setFont(font(13, True, True))
        self.fit_btn = button("", "fit", "muted", "适应显示区域   0", 31, 31, 18)
        for b in (
            self.out_btn,
            self.percent,
            self.in_btn,
            line(True, 17),
            self.actual_btn,
            self.fit_btn,
        ):
            h.addWidget(b)
        v.addWidget(bar)
        v.addWidget(line())
        self.views = QStackedWidget()
        self.photo = PhotoView()
        self.compare = Comparison()
        self.views.addWidget(self.photo)
        self.views.addWidget(self.compare)
        v.addWidget(self.views, 1)
        self.curve = Curve()
        v.addWidget(self.curve)
        self.curve.hide()
        self.manual_bar = surround("#233633")
        mh = row(self.manual_bar, 8, (15, 0, 8, 0))
        self.manual_bar.setFixedHeight(42)
        self.manual_msg = stretch_label("在目标中心单击，只修正当前这一张的位置", 13, MINT, True)
        self.manual_cancel = button("取消", None, "soft", "Esc", 29)
        mh.addWidget(self.manual_msg, 1)
        mh.addWidget(self.manual_cancel)
        v.addWidget(self.manual_bar)
        self.manual_bar.hide()
        v.addWidget(line())
        lower = surround("#1B1D21")
        footer = row(lower, 10, (16, 0, 10, 0))
        lower.setFixedHeight(44)
        self.filename = stretch_label("", 13, "#E5E8EE", True)
        self.file_size = label("", 12, MUTED, False, True)
        self.region_label = label("", 12, AMBER)
        self.menu_btn = button("", "dots", "flat", "当前照片的更多操作", 29, 32, 20)
        footer.addWidget(self.filename, 1)
        footer.addWidget(self.file_size)
        footer.addWidget(self.region_label)
        footer.addWidget(self.menu_btn)
        v.addWidget(lower)

    def _right_pane(self):
        main = column(self.sidebar, 0)
        self.top_options = QWidget()
        grid = row(self.top_options, 12, (16, 13, 16, 16))
        self.method_box = Choice(["照片细节", "斜边 MTF50"], 148)
        self.method_box.setToolTip("普通照片选「照片细节」，单条斜边测试卡选「斜边 MTF50」")
        self.location = Choice(["自动对齐", "固定位置"], 148)
        self.location.setToolTip("自动对齐可跟随小幅平移。三脚架或规则测试图可用固定位置")
        for title, c in (("评分方式", self.method_box), ("选区位置", self.location)):
            box = column(space=7)
            c.setAccessibleName(title)
            box.addWidget(label(title, 12, MUTED))
            box.addWidget(c)
            grid.addLayout(box, 1)
        main.addWidget(self.top_options)
        main.addWidget(line())
        title = row(space=7, margins=(17, 12, 17, 10))
        self.list_title = label("照片", 15, INK, True)
        self.total = label("", 12, MUTED)
        self.unit = label("", 12, MUTED)
        title.addWidget(self.list_title)
        title.addWidget(self.total)
        title.addStretch()
        title.addWidget(self.unit)
        main.addLayout(title)
        self.list = PhotoList()
        self.model = self.list.data_model
        lst = row(space=0, margins=(4, 0, 4, 0))
        lst.addWidget(self.list)
        main.addLayout(lst, 1)
        main.addWidget(line())
        self.summary = surround("#202227")
        inf = column(self.summary, 6, (17, 13, 17, 15))
        self.headline = stretch_label("", 14, INK, True)
        self.headline.setFixedHeight(23)
        self.detail = label("", 12, MUTED)
        self.detail.setWordWrap(True)
        self.detail.setMinimumWidth(0)
        self.detail.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.detail.setMinimumHeight(36)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        self.action = button("", None, "border", "", 34)
        self.action.setFont(font(13, True))
        for w in (self.headline, self.detail, self.progress, self.action):
            inf.addWidget(w)
        main.addWidget(self.summary)
        self.summary_act = None

    def _wire(self):
        self.add.clicked.connect(self.choose_files)
        self.real_pick.clicked.connect(self.choose_files)
        self.add_dir.clicked.connect(self.choose_folder)
        self.restart.clicked.connect(self._home)
        self.welcome.files.connect(self.choose_files)
        self.welcome.directory.connect(self.choose_folder)
        self.welcome.demo.connect(self.open_demo)
        self.csv.clicked.connect(self.export_csv)
        self.copy.clicked.connect(self.copy_best)
        self.help.clicked.connect(self.show_help)
        self.full_btn.clicked.connect(self.show_full)
        self.comp_btn.clicked.connect(self.show_compare)
        self.erase.clicked.connect(self.reset_region)
        self.all_btn.clicked.connect(self.all_pixels)
        self.exact_btn.clicked.connect(self.exact_box)
        self.peek_btn.pressed.connect(lambda: self.compare.peek(True))
        self.peek_btn.released.connect(lambda: self.compare.peek(False))
        self.list.installEventFilter(self)
        self.out_btn.clicked.connect(lambda: self.view.set_zoom(self.view.zoom() / 1.28))
        self.in_btn.clicked.connect(lambda: self.view.set_zoom(self.view.zoom() * 1.28))
        self.actual_btn.clicked.connect(lambda: self.view.set_zoom(1.0))
        self.fit_btn.clicked.connect(lambda: self.view.set_zoom(0.0))
        self.photo.chosen.connect(self.choose_box)
        self.photo.placed.connect(self.set_position)
        self.photo.zoomed.connect(lambda z: self._zoom(z, False))
        self.compare.left.view.zoomed.connect(lambda z: self._zoom(z, True))
        self.photo.hint.connect(self.tell)
        self.photo.drawing.connect(self._area_label)
        self.list.clickedKey.connect(self.show_key)
        self.list.doubleClicked.connect(lambda idx: self.inspect(idx.data(Qt.UserRole)))
        self.list.wantPreview.connect(self.thumbnails)
        self.list.customContextMenuRequested.connect(self.row_menu)
        self.manual_cancel.clicked.connect(self.stop_manual)
        self.menu_btn.clicked.connect(
            lambda: self.menu(self.focus, self.menu_btn.mapToGlobal(QPoint(4, 0)))
        )
        self.method_box.currentIndexChanged.connect(self.retune)
        self.location.currentIndexChanged.connect(self.retune)
        self.action.clicked.connect(lambda: self.summary_act() if self.summary_act else None)
        for key, action in [
            ("Ctrl+O", self.choose_files),
            ("Ctrl+Shift+O", self.choose_folder),
            ("Ctrl+N", self._home),
            ("Ctrl+A", self.all_pixels),
            ("Ctrl+S", self.copy_best),
            ("Ctrl+E", self.export_csv),
            ("F1", self.show_help),
            ("F5", self.redo),
            ("C", self.toggle),
            ("R", self.exact_box),
            ("Escape", self.escape),
            ("1", lambda: self.view.set_zoom(1.0)),
            ("0", lambda: self.view.set_zoom(0.0)),
            ("M", self.manual_position),
            ("Left", lambda: self.step(-1)),
            ("Right", lambda: self.step(1)),
            ("+", lambda: self.view.set_zoom(self.view.zoom() * 1.28)),
            ("=", lambda: self.view.set_zoom(self.view.zoom() * 1.28)),
            ("-", lambda: self.view.set_zoom(self.view.zoom() / 1.28)),
        ]:
            s = QShortcut(QKeySequence(key), self)
            s.activated.connect(action)
            self.shortcuts.append(s)

    @property
    def view(self):
        return self.compare.left.view if self.comparing else self.photo

    def eventFilter(self, watched, event):
        if self.comparing and event.type() in (QEvent.KeyPress, QEvent.KeyRelease):
            if event.key() == Qt.Key_B and not event.modifiers():
                if not event.isAutoRepeat():
                    self.compare.peek(event.type() == QEvent.KeyPress)
                return True
        return super().eventFilter(watched, event)

    def changeEvent(self, e):
        if (
            e.type() == QEvent.ActivationChange
            and not self.isActiveWindow()
            and hasattr(self, "compare")
        ):
            self.compare.peek(False)
            self.photo.space = False
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if self.comparing and e.key() == Qt.Key_B and not e.modifiers():
            if not e.isAutoRepeat():
                self.compare.peek(True)
        elif e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.photo.space = True
            if self.photo.surface:
                self.photo.setCursor(Qt.OpenHandCursor)
        elif e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.step(1 if e.key() == Qt.Key_Down else -1)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.comparing and e.key() == Qt.Key_B:
            if not e.isAutoRepeat():
                self.compare.peek(False)
        elif e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.photo.space = False
            self.photo.setCursor(Qt.CrossCursor)
        else:
            super().keyReleaseEvent(e)

    def _responsive(self):
        width = self.width()
        aside = max(305, min(386, round(width * 0.287)))
        self.sidebar.setFixedWidth(aside)
        for choice in (self.location, self.method_box):
            choice.setFixedWidth((aside - 44) // 2)
        self.english.setVisible(width >= 1005 or not self.keys)
        self.demo_badge.setVisible(self.demo and width >= 1020)
        self.all_btn.setVisible(width >= 920 and not self.comparing)
        self.exact_btn.setVisible(width >= 1015 and not self.comparing)
        self.peek_btn.setVisible(self.comparing)
        self.file_size.setVisible(width >= 950 and not self.comparing)
        self.header.setFixedHeight(58 if self.height() < 700 else 66)

    def resizeEvent(self, e):
        if hasattr(self, "method_box"):
            self._responsive()
            self._update_caption()
            if self.toast.isVisible():
                self._move_toast()
        super().resizeEvent(e)

    def _move_toast(self):
        self.toast.move(
            (self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 57
        )

    def tell(self, text, msec=3600):
        self.toast.setText(
            self.toast.fontMetrics().elidedText(str(text), Qt.ElideMiddle, self.width() - 108)
        )
        self.toast.adjustSize()
        self._move_toast()
        self.toast.show()
        self.toast.raise_()
        self.toast_timer.start(msec)

    def _zoom(self, z, compare):
        if self.comparing == compare:
            self.percent.setText(f"{z * 100:.0f}%" if z >= 0.1 else f"{z * 100:.1f}%")

    def _area_label(self, box):
        if self.comparing:
            self.region_label.setText("同步缩放")
            self.region_label.setToolTip("两侧可同步缩放、拖动，按住 B 临时查看第一名")
        elif box:
            self.region_label.setText(f"选区  {box.w} × {box.h} px")
            self.region_label.setToolTip(f"左上角 ({box.x}, {box.y})   ·   {box.w} × {box.h} px")
        elif self.photo.surface:
            self.region_label.setText("拖动框选")
            self.region_label.setToolTip("")
        else:
            self.region_label.clear()

    def _update_caption(self):
        if not hasattr(self, "filename"):
            return
        key = self.focus
        title = (
            "按住 B 在右侧查看第一名，松开恢复" if self.comparing else (name(key) if key else "")
        )
        if key and not self.comparing and self.rank:
            result = self.rank.by_key.get(key)
            if result and result.rank and self.rank.best:
                title = f"#{result.rank:02d}    " + title
        self.filename.setToolTip(key if key not in DEMO else title)
        self.anchor_label = title
        room = max(95, self.filename.width() - 6)
        self.filename.setText(self.filename.fontMetrics().elidedText(title, Qt.ElideMiddle, room))
        if self.photo.surface and not self.comparing:
            w, h = self.photo.surface.size
            self.file_size.setText(f"{w} × {h}")
        else:
            self.file_size.setText("")
        self._area_label(self.photo.box)

    def _header_state(self):
        active = bool(self.keys)
        self.pages.setCurrentWidget(self.workspace if active else self.welcome)
        self.imports.setVisible(active)
        self.add.setVisible(not self.demo)
        self.add_dir.setVisible(not self.demo)
        self.restart.setText("退出示例" if self.demo else "清空列表")
        self.private.setVisible(not active)
        self.shield.setVisible(not active)
        self.real_pick.setVisible(self.demo)
        self.csv.setVisible(active)
        self.copy.setVisible(active and not self.demo)
        self._responsive()

    def controls(self):
        have = bool(self.rank and self.rank.best)
        self.comp_btn.setEnabled(have)
        self.comp_btn.setChecked(self.comparing)
        self.full_btn.setChecked(not self.comparing)
        self.copy.setEnabled(have and not self.copying)
        self.csv.setEnabled(bool(self.rank) and "csv" not in self.jobs.current)
        self.erase.setEnabled(bool(self.request))
        self.erase.setVisible(not self.comparing)
        self.all_btn.setEnabled(bool(self.photo.surface))
        self.exact_btn.setEnabled(bool(self.photo.surface) and not self.running)
        self.menu_btn.setEnabled(bool(self.focus))
        self.list_title.setText("清晰度排名" if self.rank and self.rank.best else "照片列表")
        self.total.setText(str(len(self.keys)) + " 张")
        self.unit.setText(
            ("MTF50 · cy/px" if self.request.mtf else "组内相对分")
            if self.rank
            else ("分析中" if self.running else "")
        )
        self._responsive()
        self._update_caption()

    def status(self, title, body, action="", func=None, color=INK):
        self.headline.setText(
            self.headline.fontMetrics().elidedText(title, Qt.ElideRight, self.sidebar.width() - 36)
        )
        self.headline.setToolTip(title)
        set_color(self.headline, color)
        self.detail.setText(body)
        self.detail.setToolTip(body)
        self.progress.setVisible(self.running)
        self.action.setVisible(bool(action))
        self.action.setText(action)
        self.action.setAccessibleName(action)
        self.summary_act = func

    def instructions(self):
        if len(self.keys) < 2:
            self.status(
                "再添加至少一张照片",
                "选择相同场景的连拍或对焦包围照片。",
                "继续添加照片",
                self.choose_files,
            )
        elif self.method_box.currentIndex():
            self.status(
                "框选测试卡上的一条斜边",
                "建议倾斜 3°–7°，选区至少 48 × 48 像素。两侧留出均匀色块。",
                "查看测量说明",
                self.show_help,
                AMBER,
            )
        else:
            self.status(
                "在照片上拖动框选",
                "松开鼠标自动排名。滚轮缩放，右键拖动平移。",
                "比较整张照片",
                self.all_pixels,
                AMBER,
            )

    def verdict(self):
        r = self.rank
        if not r:
            return
        skipped = f"{r.skipped} 张未排名。 " if r.skipped else ""
        if not r.best:
            errors = [v.error for v in r.results if v.error]
            common = max(set(errors), key=errors.count) if errors else "再导入相同场景的照片"
            if any("对齐" in m or "位置" in m for m in errors) and r.request.align:
                self.status(
                    "可比较的照片不足两张",
                    common + "。可选中问题照片手动定位。",
                    "改用固定位置",
                    lambda: self.location.setCurrentIndex(1),
                    AMBER,
                )
            else:
                self.status(
                    "可比较的照片不足两张",
                    common + "。请查看列表中的提示。",
                    "重新框选",
                    self.reset_region,
                    AMBER,
                )
            return
        n = len(r.valid)
        if self.comparing:
            self.status(
                "左侧固定第一名",
                skipped + "在上方列表选择右侧照片，滚轮缩放，拖动可同步平移。",
                "返回原图框选",
                self.show_full,
            )
            return
        elapsed = f"{self.seconds:.1f} 秒" if self.seconds >= 0.1 else "少于 0.1 秒"
        title = f"{n} 张已排名   ·   {elapsed}"
        if r.gap < 0.05:
            title = "前两张几乎相同"
        elif r.close:
            title = f"前两张仅相差 {r.gap:.1f} 分"
        body = "最高分为 100，仅表示本组内的相对清晰度。"
        if r.request.mtf:
            body = "数值为 MTF50 估算值，单位为周期/像素。"
            if r.close:
                title = "前两张的 MTF50 很接近"
        if r.best.notes:
            body = r.best.notes + "，建议放大核对。"
        if r.close:
            body = "分差较小，建议并排放大后再决定。"
        if r.brightness_differs:
            body = "前两张选区明暗差异较大，建议放大复核。"
        if self.demo and not r.request.mtf and not r.close:
            body = "试着改框另一只鸟的眼睛，看看哪张会排到第一。"
        if r.skipped:
            if any(v.match and v.match.failure for v in r.results):
                body = "选中未对齐的照片，按 M 重新定位。"
            else:
                body = "具体原因见列表末尾。" + ("前两张请放大复核。" if r.close else "")
        self.status(
            title,
            skipped + body,
            "对比前两名",
            self.top_two,
            AMBER if r.close or r.skipped or r.brightness_differs else INK,
        )

    def _home(self):
        self.pending_command = None
        self.debounce.stop()
        self.jobs.cancel("scan", "thumbnail", "view", "analyze", "patch")
        self.cache.clear()
        self.live = False
        self.pending_demo = False
        self.demo = self.manual = self.comparing = self.running = False
        self.keys = []
        self.focus = ""
        self.request = self.rank = self.previous = None
        self.model.pending.clear()
        self.model.fail.clear()
        self.model.thumbs.clear()
        self.model.assign([])
        self.photo.clear()
        self.compare.reset()
        self.views.setCurrentIndex(0)
        self.manual_bar.hide()
        self.curve.hide()
        self.toast.hide()
        self._header_state()
        self.controls()
        self.live = True

    def open_demo(self):
        self._home()
        self.demo = True
        self.method_box.setCurrentIndex(0)
        self.location.setCurrentIndex(0)
        self.pending_demo = True
        self.ingest(list(DEMO))

    def choose_files(self):
        keys, _ = QFileDialog.getOpenFileNames(self, "选择一组相似照片", self.last_dir, FILTER)
        if keys:
            self.last_dir = os.path.dirname(keys[0])
            self.import_paths(keys)

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "选择照片文件夹（不包括子文件夹）", self.last_dir
        )
        if path:
            self.last_dir = path
            self.import_paths([path])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self.drop_hint.setGeometry(self.centralWidget().rect().adjusted(12, 12, -12, -12))
            self.drop_hint.raise_()
            self.drop_hint.show()

    def dragLeaveEvent(self, e):
        self.drop_hint.hide()

    def dropEvent(self, e):
        self.drop_hint.hide()
        items = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if items:
            self.import_paths(items)
            e.acceptProposedAction()

    def import_paths(self, items):
        if not items:
            return

        def loaded(data):
            files, skipped = data
            if not files:
                self.tell("未找到支持的照片。文件夹仅扫描第一层。")
                return
            if self.demo:
                self._home()
            self.last_dir = os.path.dirname(files[0])
            self.ingest(files)
            if skipped:
                self.tell(f"已略过 {skipped} 个无法导入的项目")

        self.jobs.start("scan", lambda t: discover(items), loaded, self.warn)

    def ingest(self, files):
        seen = {os.path.normcase(k) for k in self.keys}
        added = []
        for k in files:
            normalized = os.path.normcase(k)
            if normalized not in seen:
                seen.add(normalized)
                added.append(k)
        if not added:
            self.tell("这些照片已在列表中")
            return
        first = not self.keys
        self.keys.extend(added)
        self._header_state()
        if self.request and not first:
            self.plan(replace(self.request, keys=tuple(self.keys)), reuse=self.rank)
        else:
            self.model.assign(self.keys)
            self.show_key(self.keys[0] if first or not self.focus else self.focus)
            self.instructions()
        self.controls()
        self.list.timer.start(140)

    def thumbnails(self, keys):
        if self.running or self.rank or not keys:
            self.model.pending.difference_update(keys)
            return
        self.model.pending.intersection_update(keys)

        def run(ticket):
            for k in keys:
                ticket.check()
                try:
                    thumb = image_copy(self.cache.thumbnail(k))
                except Exception:
                    thumb = QImage()
                ticket.report(k, thumb)

        self.jobs.start(
            "thumbnail",
            run,
            done=lambda _: self.list.timer.start(60),
            progress=self.model.set_thumb,
        )

    def warn(self, error):
        self.tell(
            str(error) if isinstance(error, (InvalidRegion, PhotoError)) else error_text(error)
        )

    def show_key(self, key, keep=False, reset=False):
        if key not in self.model.indices:
            return
        if self.pending_command and self.pending_command[0] != key:
            self.pending_command = None
        self.stop_manual()
        if self.comparing:
            if self.rank and key in self.rank.by_key and self.rank.by_key[key].ok:
                self.show_compare(key)
                return
            self.comparing = False
            self.jobs.cancel("patch")
            self.compare.reset()
            self.views.setCurrentIndex(0)
            self.verdict()
        last = self.photo.surface
        nav = None
        if not reset and last and (last.key == key or keep or (self.rank and self.photo.z)):
            center = QPointF(self.photo.center)
            # Preserve the inspected point when switching between shifted photos.
            if last.key != key and self.rank and self.photo.z:
                a = self.rank.by_key.get(last.key)
                b = self.rank.by_key.get(key)
                if a and b and a.box and b.box and a.ok and b.ok:
                    center += QPointF(
                        (b.box.x + b.box.w / 2) / b.size[0] - (a.box.x + a.box.w / 2) / a.size[0],
                        (b.box.y + b.box.h / 2) / b.size[1] - (a.box.y + a.box.h / 2) / a.size[1],
                    )
            nav = (self.photo.z, center)
        self.focus = key
        self.list.choose(key)
        self.curve.hide()
        self.photo.clear("正在读取照片…")
        self.percent.setText("—")
        self.controls()

        def fetched(data):
            surface, thumb = data
            if key != self.focus or self.comparing:
                return
            self.model.fail.pop(key, None)
            self.model.set_thumb(key, thumb)
            self.photo.load(surface)
            if nav:
                self.photo.sync(*nav)
            self._overlay()
            self.controls()
            if self.pending_command and self.pending_command[0] == key:
                _, cmd = self.pending_command
                self.pending_command = None
                cmd()
            if self.pending_demo:
                self.pending_demo = False
                self.choose_box(Box(*DEMO_RECT))

        def fetch(ticket):
            frame = self.cache.load(key)
            ticket.check()
            return Surface.build(frame), image_copy(reduced(frame.rgb))

        def broken(exc):
            self.pending_command = None
            text = error_text(exc)
            self.model.fail[key] = text
            self.model.set_thumb(key, QImage())
            self.photo.clear(text + "，请切换其他照片")
            self.controls()
            if not self.rank and not self.request and not last:
                following = next((k for k in self.keys if k not in self.model.fail), None)
                if following and self.focus == key:
                    self.show_key(following)
                else:
                    self.status(
                        "没有可读取的照片",
                        "请检查文件是否完好，或者选择其他照片。",
                        "重新选择",
                        self.choose_files,
                        AMBER,
                    )

        self.jobs.start("view", fetch, fetched, broken)

    def _overlay(self):
        s = self.photo.surface
        if not s:
            return
        k = s.key
        box = None
        warn = False
        self.curve.hide()
        if self.rank:
            r = self.rank.by_key.get(k)
            if r:
                box = r.box
                warn = bool(r.error)
                if r.version and s.version != r.version:
                    self.tell("照片已更新，按 F5 重新分析")
                    box = None
                elif r.ok and self.rank.request.mtf and not self.comparing:
                    self.curve.plot([r.reading])
        elif self.request:
            req = self.request
            box = req.manual.get(k, req.area.scale(req.size, s.size))
        self.photo.area(box, warn)
        self._update_caption()

    def step(self, delta):
        if not self.keys:
            return
        order = self.model.files
        if self.comparing and self.rank:
            order = [r.key for r in self.rank.valid[1:]]
        if not order:
            return
        i = order.index(self.focus) if self.focus in order else 0
        self.show_key(order[max(0, min(len(order) - 1, i + delta))])

    def choose_box(self, box):
        s = self.photo.surface
        if not s or self.comparing or not self.keys or self.manual:
            return
        limit = 48 if self.method_box.currentIndex() else 16
        if not box.valid(s.size, limit):
            self.tell(f"请框选至少 {limit} × {limit} 像素的区域")
            self._overlay()
            return
        self.photo.area(box)
        self.plan(
            Request(
                tuple(self.keys),
                s.key,
                s.version,
                box,
                s.size,
                self.location.currentIndex() == 0,
                self.method_box.currentIndex() == 1,
            )
        )

    def all_pixels(self):
        if self.comparing:
            self.when_full(self.focus, self.all_pixels)
        elif self.photo.surface:
            self.stop_manual()
            self.choose_box(Box(0, 0, *self.photo.surface.size))

    def when_full(self, key, func):
        if self.photo.surface and self.photo.surface.key == key and not self.comparing:
            func()
            return
        self.pending_command = (key, func)
        if self.comparing:
            self.focus = key
            self.show_full()
        else:
            self.show_key(key)

    def exact_box(self):
        if self.running or not self.keys:
            return
        if self.comparing:
            self.when_full(self.focus, self.exact_box)
            return
        frame = self.photo.surface
        if not frame:
            return
        from .coordinates import Coordinates

        limit = 48 if self.method_box.currentIndex() else 16
        if min(frame.size) < limit:
            self.tell("照片太小，无法框选")
            return
        self.stop_manual()
        dialog = Coordinates(self, frame.size, self.photo.box, limit)
        if dialog.exec() and self.photo.surface is frame:
            self.choose_box(dialog.box())
        dialog.deleteLater()

    def redo(self):
        if not self.keys:
            return
        if self.request:
            try:
                version = stamp(self.request.reference)
            except OSError:
                self.reset_region()
                self.tell("框选照片已无法读取，请重选")
                return
            self.plan(replace(self.request, version=version), 0)
        else:
            self.show_key(self.focus)

    def retune(self, *_):
        if not self.live or not self.keys:
            return
        if self.request:
            req = self.request
            new = replace(
                req,
                align=self.location.currentIndex() == 0,
                mtf=self.method_box.currentIndex() == 1,
                manual=req.manual if req.align == (self.location.currentIndex() == 0) else {},
            )
            if new.mtf and min(req.area.w, req.area.h) < 48:
                self.reset_region()
                self.tell("斜边选区至少 48 × 48 像素，请重新框选")
            else:
                self.plan(new)
        else:
            self.instructions()

    def plan(self, request, delay=145, reuse=None):
        self.stop_manual()
        self.jobs.cancel("analyze", "thumbnail", "patch")
        self.debounce.stop()
        self.model.pending.clear()
        self.request = request
        self.previous = reuse
        self.rank = None
        self.running = False
        self.compare.reset()
        self.curve.hide()
        self.model.assign(self.keys)
        self.list.choose(self.focus)
        if self.comparing:
            self.show_full()
        elif self.photo.surface:
            self._overlay()
        if len(self.keys) < 2:
            self.previous = None
            self.instructions()
            self.controls()
            return
        self.running = True
        self.done_count = 0
        self.progress.setRange(0, len(self.keys))
        self.progress.setValue(0)
        self.controls()
        self.status(
            f"准备分析 {len(self.keys)} 张照片",
            "按 Esc 可取消，重新框选会更新排名。",
            "取消分析",
            self.stop_analysis,
            AMBER,
        )
        self.debounce.start(delay)

    def start(self):
        req = self.request
        if not req:
            return
        self.started = time.perf_counter()
        old, self.previous = self.previous, None
        self.jobs.start(
            "analyze",
            lambda t: analyze(req, self.cache, t.report, t.check, previous=old),
            self.finished,
            self.analysis_error,
            self.update_progress,
        )

    def update_progress(self, n, total, item):
        if not self.running:
            return
        self.progress.setValue(n)
        self.done_count = n
        self.headline.setText(f"正在分析    {n} / {total}")
        self.detail.setText(
            self.detail.fontMetrics().elidedText(
                name(item.key), Qt.ElideMiddle, self.sidebar.width() - 38
            )
        )

    def analysis_error(self, exc):
        self.stop_analysis()
        self.warn(exc)
        self.status(
            "未能完成分析",
            "请确认框选的照片能正常打开，或切换照片后重新框选。",
            "清除选区",
            self.reset_region,
            AMBER,
        )

    def finished(self, result):
        if self.request is not result.request or not self.running or self.jobs.closing:
            return
        if self.photo.drag:
            QTimer.singleShot(55, lambda: self.finished(result))
            return
        self.seconds = time.perf_counter() - self.started
        self.running = False
        self.rank = result
        self.model.assign([r.key for r in self.rank.results], self.rank)
        self.verdict()
        k = self.rank.best.key if self.rank.best else self.request.reference
        self.show_key(k, keep=True)
        self.controls()
        self.list.scrollToTop()

    def stop_analysis(self):
        self.previous = None
        self.jobs.cancel("analyze")
        self.debounce.stop()
        self.running = False
        self.controls()
        self.status("分析已取消", "保留当前选框，可直接调整位置或重新分析。", "重新分析", self.redo)
        self.list.timer.start(80)

    def reset_region(self):
        if not self.keys:
            return
        self.stop_manual()
        self.jobs.cancel("analyze", "patch")
        self.debounce.stop()
        self.compare.reset()
        self.running = False
        self.request = self.rank = self.previous = None
        self.curve.hide()
        self.photo.area(None)
        self.model.assign(self.keys)
        if self.comparing:
            self.show_full()
        self.list.choose(self.focus)
        self.instructions()
        self.controls()

    def escape(self):
        if self.photo.cancel():
            return
        if self.manual:
            self.stop_manual()
        elif self.running:
            self.stop_analysis()
        elif self.comparing:
            self.show_full()
        elif self.request:
            self.reset_region()
        elif self.demo:
            self._home()

    def toggle(self):
        if self.comparing:
            self.show_full()
        else:
            self.show_compare()

    def inspect(self, key):
        if self.rank and self.rank.best and key in self.rank.by_key and self.rank.by_key[key].ok:
            self.show_compare(key)
        elif self.photo.surface:
            self.photo.set_zoom(1.0)

    def top_two(self):
        if self.rank and self.rank.best:
            self.show_compare(self.rank.valid[1].key)

    def show_compare(self, key=None):
        ranking = self.rank
        if not ranking or not ranking.best:
            self.controls()
            return
        self.stop_manual()
        if not isinstance(key, str):
            key = self.focus
        first = ranking.best
        other = ranking.by_key.get(key)
        if not other or other is first or not other.ok:
            other = ranking.valid[1]
        reset = not self.comparing
        self.compare.peek(False)
        self.comparing = True
        self.jobs.cancel("view")
        self.curve.hide()
        self.photo.clear()
        self.views.setCurrentWidget(self.compare)
        self.focus = other.key
        self.list.choose(self.focus)
        self.controls()
        self.verdict()
        left = self.compare.left.view.surface
        if reset:
            self.compare.left.view.clear("读取第一名…")
        self.compare.right.view.clear("读取选区…")
        self.compare.right.caption(other, ranking.request.mtf)
        self.compare.left.caption(first, ranking.request.mtf)
        if reset:
            self.percent.setText("—")

        def fetch(t):
            def get_patch(r):
                t.check()
                if stamp(r.key) != r.version:
                    raise PhotoError("原图已改变，请按 F5 重新分析")
                if r is first and left and left.key == r.key and left.version == r.version:
                    return r, left
                if r.patch is not None:
                    return r, Surface.build(Frame(r.key, r.patch, r.version))
                frame = self.cache.sample(r.key, lambda size: r.box)
                if frame.version != r.version:
                    raise PhotoError("原图已改变，请按 F5 重新分析")
                return r, Surface.build(frame, frame.local(r.box))

            return get_patch(first), get_patch(other)

        def show(pair):
            self.compare.display(*pair, ranking.request.mtf, reset)
            self._update_caption()

        def fail(exc):
            self.show_full()
            self.warn(exc)

        self.jobs.start("patch", fetch, show, fail)

    def show_full(self):
        change = self.comparing
        self.stop_manual()
        self.comparing = False
        self.jobs.cancel("patch")
        self.compare.reset()
        self.views.setCurrentWidget(self.photo)
        if change:
            self.show_key(self.focus)
        self.controls()
        self.verdict()

    def manual_position(self):
        if not self.rank or self.focus not in self.rank.by_key:
            return
        if self.comparing:
            self.when_full(self.focus, self.manual_position)
            return
        s = self.photo.surface
        if not s:
            self.tell("请等原图读取完成")
            return
        r = self.rank.by_key[s.key]
        req = self.request
        if s.key == req.reference:
            self.tell("这是框选基准。拖动选框会更新全部照片。")
            return
        if not r.box:
            self.tell("尺寸不匹配或文件无法读取")
            return
        if r.box.w == s.size[0] and r.box.h == s.size[1]:
            self.tell("已选择整张图片")
            return
        self.manual = True
        self.manual_bar.show()
        self.photo.set_manual((r.box.w, r.box.h))

    def stop_manual(self):
        self.manual = False
        self.photo.set_manual(None)
        self.manual_bar.hide()

    def set_position(self, box):
        if not self.request:
            return
        areas = {**self.request.manual, self.focus: box}
        self.stop_manual()
        self.reposition(areas)

    def reposition(self, areas):
        self.plan(replace(self.request, manual=areas), 0, reuse=self.rank)

    def remove(self, key):
        if key not in self.keys:
            return
        if len(self.keys) == 1:
            self._home()
            return
        self.stop_manual()
        idx = self.keys.index(key)
        self.keys.remove(key)
        self.model.thumbs.pop(key, None)
        self.model.fail.pop(key, None)
        target = self.focus if self.focus != key else self.keys[min(idx, len(self.keys) - 1)]
        if self.request and key != self.request.reference:
            self.focus = target
            self.plan(
                replace(
                    self.request,
                    keys=tuple(self.keys),
                    manual={k: r for k, r in self.request.manual.items() if k != key},
                ),
                reuse=self.rank,
            )
            self.show_key(target)
        else:
            anchor = bool(self.request)
            self.focus = target
            self.reset_region()
            self.show_key(target)
            if anchor:
                self.tell("已移除框选基准，请重新框选")
        self.controls()

    def row_menu(self, pos):
        ix = self.list.indexAt(pos)
        if ix.isValid():
            self.menu(ix.data(Qt.UserRole), self.list.viewport().mapToGlobal(pos))

    def menu(self, key, where):
        if key not in self.keys:
            return
        m = QMenu(self)

        def choice(text, func, enabled=True):
            a = m.addAction(text)
            a.setEnabled(enabled)
            a.triggered.connect(lambda checked=False: func())

        def activate():
            if self.comparing:
                self.focus = key
                self.show_full()
            elif self.focus != key:
                self.show_key(key)

        def position():
            self.when_full(key, self.manual_position)

        choice("精确选框    R", lambda: self.when_full(key, self.exact_box), not self.running)
        choice("比较全图    Ctrl+A", lambda: self.when_full(key, self.all_pixels))
        if self.rank:
            r = self.rank.by_key[key]
            if self.rank.best and r.ok and r is not self.rank.best:
                choice("与第一名对比", lambda: self.show_compare(key))
            choice("查看原图", activate)
            if key != self.request.reference and r.box:
                choice("只调整这张的位置    M", position)
                if key in self.request.manual:
                    choice(
                        "恢复自动位置",
                        lambda: self.reposition(
                            {k: b for k, b in self.request.manual.items() if k != key}
                        ),
                    )
            choice("重新分析整组    F5", self.redo)
            m.addSeparator()
        if not self.demo:
            choice("在文件夹中显示", lambda: self.reveal(key))
            choice("复制文件路径", lambda: QApplication.clipboard().setText(key))
            choice("复制这张原片到…", lambda: self.save_picture(key), not self.copying)
            m.addSeparator()
        choice("从列表移除（保留文件）", lambda: self.remove(key))
        m.exec(where)
        m.deleteLater()

    def reveal(self, key):
        if not os.path.isfile(key):
            self.tell("找不到原文件")
            return
        try:
            explorer = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "explorer.exe")
            subprocess.Popen([explorer, "/select,", os.path.normpath(key)])
        except OSError:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(key)))

    def copy_best(self):
        if self.rank and self.rank.best and not self.demo:
            self.save_picture(self.rank.best.key)
        elif self.demo:
            self.tell("示例不会生成原片，请先添加自己的照片")
        else:
            self.tell("请先框选并完成排名")

    def save_picture(self, key):
        if self.copying or key not in self.keys or key in DEMO:
            return
        result = self.rank.by_key.get(key) if self.rank else Result(key)
        dest = QFileDialog.getExistingDirectory(
            self,
            "复制 " + name(key) + " 到文件夹（重名自动编号）",
            self.last_destination or os.path.dirname(key),
        )
        if not dest:
            return
        self.copying = True
        self.controls()

        def ok(path):
            self.copying = False
            self.last_destination = os.path.dirname(path)
            self.controls()
            self.tell("原片已复制到  " + str(path), 5500)

        def failed(exc):
            self.copying = False
            self.controls()
            self.tell(
                str(exc)
                if isinstance(exc, PhotoError)
                else "无法复制原片，请检查源文件、可用空间和写入权限"
            )

        self.jobs.start("copy", lambda t: copy_photo(result, dest), ok, failed)
        self.tell("正在复制原片…")

    def export_csv(self):
        ranking = self.rank
        if not ranking or "csv" in self.jobs.current:
            return
        folder = self.last_dir if self.demo else os.path.dirname(self.focus)
        preferred = os.path.join(folder, "焦选排名_" + time.strftime("%Y%m%d_%H%M%S") + ".csv")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出排名（重名自动编号）",
            preferred,
            "CSV 表格 (*.csv)",
            options=QFileDialog.DontConfirmOverwrite,
        )
        if not path:
            return

        def ok(dest):
            self.controls()
            self.tell("已保存表格  " + str(dest), 5500)

        def failed(exc):
            self.controls()
            self.tell("导出失败，请检查写入权限或选择其他位置")

        self.jobs.start("csv", lambda t: write_csv(ranking, path), ok, failed)
        self.controls()

    def show_help(self):
        from .help import Help

        dialog = Help(self)
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self, e):
        self.debounce.stop()
        self.list.timer.stop()
        self.toast_timer.stop()
        self.jobs.shutdown()
        self.cache.clear()
        super().closeEvent(e)
