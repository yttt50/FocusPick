"""Keyboard-accessible source-pixel region editor."""

from PySide6.QtWidgets import QDialog, QGridLayout, QSpinBox

from .align import Box
from .style import AMBER, INK, MUTED, button, column, font, label, line, row


class Coordinates(QDialog):
    def __init__(self, parent, size, area, minimum):
        super().__init__(parent)
        self.setWindowTitle("精确选框")
        self.setFixedWidth(408)
        self.bounds = size
        self.minimum = minimum
        w, h = size
        default_w = min(w, max(minimum, round(w / 5)))
        default_h = min(h, max(minimum, round(h / 5)))
        default = Box((w - default_w) // 2, (h - default_h) // 2, default_w, default_h)
        if not area or not area.valid(size, minimum):
            area = default
        layout = column(self, 14, (22, 20, 22, 20))
        layout.addWidget(label("精确选框", 18, INK, True))
        layout.addWidget(label(f"原图  {w} × {h} px    ·    左上角为坐标原点 (0, 0)", 13, MUTED))
        layout.addWidget(line())
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        self.fields = []
        for i, (title, value, low, high) in enumerate(
            zip(
                ("左上角 X", "左上角 Y", "宽度", "高度"),
                area,
                (0, 0, minimum, minimum),
                (w - minimum, h - minimum, w, h),
            )
        ):
            widget = QSpinBox()
            widget.setFont(font(15, False, True))
            widget.setAccessibleName(title)
            widget.setStyleSheet(
                "QSpinBox{background:#292C32; border:1px solid #4D535D; border-radius:5px; padding:4px 7px;} QSpinBox:focus{border-color:#FFBE57;}"
            )
            widget.setRange(low, high)
            widget.setValue(value)
            widget.setMinimumHeight(34)
            widget.setSuffix(" px")
            widget.valueChanged.connect(self.validate_box)
            self.fields.append(widget)
            grid.addWidget(label(title, 13), i // 2 * 2, i % 2)
            grid.addWidget(widget, i // 2 * 2 + 1, i % 2)
        layout.addLayout(grid)
        self.message = label("", 12, AMBER)
        layout.addWidget(self.message)
        bottom = row()
        cancel = button("取消", kind="soft", width=88)
        self.ok = button("应用选框", kind="primary", width=105)
        self.ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self.accept)
        bottom.addStretch()
        bottom.addWidget(cancel)
        bottom.addWidget(self.ok)
        layout.addLayout(bottom)
        self.fields[0].setFocus()
        self.fields[0].selectAll()
        self.validate_box()

    def box(self):
        return Box(*(v.value() for v in self.fields))

    def validate_box(self):
        b = self.box()
        valid = b.valid(self.bounds, self.minimum)
        self.ok.setEnabled(valid)
        self.message.setText(
            f"宽和高至少为 {self.minimum} 像素" if valid else "选框超出了原图，请调整坐标或尺寸。"
        )
