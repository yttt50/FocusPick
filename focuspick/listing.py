"""A virtualized photo list. One row per file, with the measured patch after ranking."""

from __future__ import annotations

import os
from collections import OrderedDict

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from .canvas import image_copy
from .photos import DEMO, name
from .style import AMBER, DIM, INK, MUTED, font, icon


class PhotoModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.files = []
        self.indices = {}
        self.thumbs = OrderedDict()
        self.fail = {}
        self.ranking = None
        self.pending = set()
        self.double_names = set()

    def assign(self, files, ranking=None):
        self.beginResetModel()
        self.files = list(files)
        self.indices = {k: i for i, k in enumerate(files)}
        self.ranking = ranking
        names = set()
        self.double_names = set()
        for k in self.files:
            short = name(k).lower()
            if short in names:
                self.double_names.add(short)
            names.add(short)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.files)

    def index_for(self, key):
        return self.index(self.indices.get(key, -1), 0)

    def set_thumb(self, key, pic):
        self.pending.discard(key)
        if key not in self.indices:
            return
        self.thumbs[key] = pic
        self.thumbs.move_to_end(key)
        if len(self.thumbs) > 300:
            self.thumbs.popitem(last=False)
        ix = self.index_for(key)
        self.dataChanged.emit(ix, ix)

    def data(self, ix, role=Qt.DisplayRole):
        if not ix.isValid() or not 0 <= ix.row() < len(self.files):
            return
        k = self.files[ix.row()]
        if role == Qt.UserRole:
            return k
        if role == Qt.DisplayRole:
            return name(k)
        if role == Qt.AccessibleTextRole:
            if self.ranking:
                r = self.ranking.by_key[k]
                if r.ok and self.ranking.best:
                    value = (
                        f"MTF50 {r.value:.3f}"
                        if self.ranking.request.mtf
                        else f"{r.relative:.1f} 分"
                    )
                    return f"第 {r.rank} 名，{name(k)}，{value}，{r.notes}"
                return name(k) + "，" + (r.error or "未排名")
            return name(k) + "，未分析"
        if role == Qt.ToolTipRole:
            s = k if k not in DEMO else "模拟连拍 · " + name(k)
            if self.ranking:
                r = self.ranking.by_key[k]
                if r.size:
                    s += f"\n原图  {r.size[0]} × {r.size[1]} px"
                if r.box:
                    x, y, w, h = r.box
                    s += f"\n选区  ({x}, {y}) · {w} × {h} px  ·  {r.offset}"
                if r.match and r.match.confidence is not None:
                    s += f"\n对齐相关系数  {r.match.confidence:.3f}"
                if r.ok:
                    if self.ranking.request.mtf:
                        s += f"\nMTF50  {r.value:.4f} cy/px    斜边  {r.reading.angle:.2f}°"
                    else:
                        s += f"\n细节值  {r.value:.3f}    估计噪声  {r.reading.noise:.2f}"
                s += "\n" + (r.error or r.notes)
            return s.strip()


def clipped_image(p, img, area, cover=False, radius=5):
    p.save()
    path = QPainterPath()
    path.addRoundedRect(area, radius, radius)
    p.setClipPath(path)
    p.fillRect(area, QColor("#101113"))
    if img and not img.isNull():
        scale = (max if cover else min)(area.width() / img.width(), area.height() / img.height())
        w, h = img.width() * scale, img.height() * scale
        target = QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(target, img, QRectF(img.rect()))
    else:
        icon("photo", DIM).paint(p, int(area.center().x() - 9), int(area.center().y() - 9), 18, 18)
    p.restore()


class PhotoRow(QStyledItemDelegate):
    def sizeHint(self, option, ix):
        return QSize(260, 77)

    def paint(self, p, option, ix):
        if not ix.isValid():
            return
        model = ix.model()
        k = ix.data(Qt.UserRole)
        if k is None:
            return
        rank = model.ranking
        result = rank.by_key[k] if rank else None
        valid = bool(result and result.ok)
        leader = bool(valid and rank.best is result)
        selected = bool(option.state & QStyle.State_Selected)
        hot = bool(option.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(option.rect)
        p.translate(option.rect.topLeft())
        width = option.rect.width()
        if hot or selected:
            p.setPen(QPen(QColor("#62513A") if selected else QColor("#32363C"), 1))
            p.setBrush(QColor("#342E25") if selected else QColor("#272A30"))
            p.drawRoundedRect(QRectF(4, 2, width - 9, 72), 7, 7)
        num = str(result.rank) if valid and rank.best else ("–" if rank else str(ix.row() + 1))
        p.setPen(QColor(AMBER if leader else (INK if selected else MUTED)))
        p.setFont(font(14 if len(num) < 4 else 11, leader, True))
        p.drawText(QRect(6, 0, 31, 75), Qt.AlignCenter, num)
        img = model.thumbs.get(k)
        if result and result.thumb is not None:
            img = image_copy(result.thumb)
        clipped_image(p, img, QRectF(41, 12, 68, 52), not bool(result and result.thumb is not None))
        x = 121
        error = result.error if result else model.fail.get(k, "")
        end = width - 16
        y = 10 if valid else 15
        score = ""
        if valid:
            score = (
                f"{result.value:.3f}"
                if rank.request.mtf
                else (f"{result.relative:.1f}" if rank.best else "—")
            )
            p.setFont(font(16, True, True))
            p.setPen(QColor(AMBER if leader else INK))
            p.drawText(QRect(end - 63, 9, 63, 23), Qt.AlignRight | Qt.AlignVCenter, score)
            end -= p.fontMetrics().horizontalAdvance(score) + 9
        p.setFont(font(13, leader or selected))
        p.setPen(QColor(INK if not error else MUTED))
        p.drawText(
            QRect(x, y, max(0, end - x), 22),
            Qt.AlignLeft | Qt.AlignVCenter,
            p.fontMetrics().elidedText(name(k), Qt.ElideMiddle, max(0, end - x)),
        )
        if valid:
            track = width - x - 16
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#474239" if selected else "#393D43"))
            p.drawRoundedRect(QRectF(x, 36, track, 3.5), 1.75, 1.75)
            if rank.best:
                p.setBrush(QColor(AMBER if leader else "#8893A5"))
                p.drawRoundedRect(
                    QRectF(x, 36, max(3, track * result.relative / 100), 3.5), 1.75, 1.75
                )
            info = "最高分" if leader else ""
            if leader and rank.gap < 0.05:
                info = "并列最高"
            if not leader and rank.best and result.relative >= 99.95:
                info = "并列最高"
            if rank.request.mtf:
                extra = result.notes or f"斜边 {result.reading.angle:.1f}°"
            elif result.notes:
                extra = result.notes
            elif name(k).lower() in model.double_names:
                extra = os.path.basename(os.path.dirname(k))
            elif k == rank.request.reference:
                extra = "框选基准"
            else:
                extra = result.offset
            detail = "  ·  ".join(t for t in (info, extra) if t)
            color = AMBER if leader else ("#E0B47E" if result.notes else MUTED)
        else:
            detail = error or (
                os.path.basename(os.path.dirname(k))
                if name(k).lower() in model.double_names
                else (
                    "模拟连拍" if k in DEMO else os.path.splitext(k)[1][1:].upper() + "  ·  未分析"
                )
            )
            color = "#F19A85" if error else MUTED
        p.setFont(font(12))
        p.setPen(QColor(color))
        p.drawText(
            QRect(x, 45 if valid else 38, width - x - 13, 20),
            Qt.AlignLeft | Qt.AlignVCenter,
            p.fontMetrics().elidedText(detail, Qt.ElideRight, width - x - 14),
        )
        p.restore()


class PhotoList(QListView):
    clickedKey = Signal(str)
    wantPreview = Signal(object)

    def __init__(self):
        super().__init__()
        self.data_model = PhotoModel(self)
        self.setModel(self.data_model)
        self.setItemDelegate(PhotoRow(self))
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setMinimumWidth(260)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("照片列表与清晰度排名")
        self.block = False
        self.selectionModel().currentChanged.connect(self._current)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.ask_thumbs)
        self.verticalScrollBar().valueChanged.connect(lambda: self.timer.start(100))
        self.data_model.modelReset.connect(lambda: self.timer.start(70))

    def _current(self, ix, old):
        if not self.block and ix.isValid():
            key = ix.data(Qt.UserRole)
            if key:
                self.clickedKey.emit(key)

    def choose(self, key):
        ix = self.data_model.index_for(key)
        self.block = True
        try:
            self.setCurrentIndex(ix)
            if ix.isValid():
                self.scrollTo(ix)
        finally:
            self.block = False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "timer"):
            self.timer.start(65)

    def ask_thumbs(self):
        m = self.data_model
        if m.ranking or not m.files or not self.isVisible():
            return
        lo = max(0, self.indexAt(self.viewport().rect().topLeft()).row())
        keys = [
            k
            for k in m.files[lo : lo + max(4, self.viewport().height() // 77 + 3)]
            if k not in m.pending and k not in m.thumbs
        ]
        if keys:
            m.pending.update(keys)
            self.wantPreview.emit(keys)
