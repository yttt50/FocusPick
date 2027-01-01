from pathlib import Path

from PySide6.QtWidgets import QDialog, QTextBrowser

from . import VERSION
from .style import MUTED, button, column, font, label, line, row

TEXT = """
<style>
body {color: #C9CED7; font-size: 14px;}
h3 {color:#FFBE57; font-size:15px; margin-top:16px; margin-bottom:6px;}
p {line-height:143%; margin:3px 0 9px 0;}
b {color: #F2F3F5;}
small {color: #AAB1BA; font-size: 12px;}
</style>
<h3>只比较关心的地方</h3>
<p>拖入同一场景的照片或文件夹。单击列表选一张容易辨认细节的照片，在原图上<b>拖出矩形</b>。松开鼠标就会自动排名，并显示得分最高的照片。可用示例分别框两只鸟的眼睛，左鸟应选出 04，右鸟应选出 02。</p>
<p>框内拖动可移动，拖边角可改大小。在框外重新画框，或按住 <b>Shift</b> 在框内重画。调整选框会以当前照片为基准重算整组。框中尽量只放同一景深的细节，如眼睫毛、文字或羽毛。优先选取边长 64 像素以上的区域。</p>
<h3>核对位置和结果</h3>
<p><b>自动对齐</b>跟随小幅平移。适合轻微手抖和主体移动。它不补偿明显的旋转、缩放、透视或遮挡。对齐失败的图会列在底部。选择该照片，按 <b>M</b>，再单击目标中心，可单独修正位置。更换选框或位置模式会清除手动位置。</p>
<p><b>固定位置</b>直接按同一画面坐标比较，适合固定机位、重复花纹和测试卡。照片宽高比差异超过约 1.5% 时跳过。分辨率不同时，照片细节模式会将选区匹配到参考分辨率。建议使用同一相机、分辨率和处理方式。</p>
<p><b>照片细节</b>根据选区内不同尺度的边缘和纹理强度估分，补偿部分噪声和亮度差异。相对分以本组最高分为 100，只在本次比较中有效。即使整组都模糊，最高分仍是 100。过曝、暗部细节丢失、锐化、压缩、噪声或主体变化均可能影响排序。分差小于 3 分或前两张选区明暗差异较大时尤其建议核对。并列时按导入顺序列出。</p>
<p><b>局部对比</b>固定第一名在左边。点击另一张照片或按方向键切换右边，滚轮缩放、拖动同步平移。按住 <b>B</b> 或「按住看第一名」让右侧临时切换为第一名，松开恢复，便于看清细微变化。双击画面切换原始像素与适应窗口。悬停在排名条目上可查看测量位置与备注。</p>
<h3>用斜边测试卡估算 MTF50</h3>
<p>选择<b>斜边 MTF50</b>和<b>固定位置</b>，使用相同分辨率、曝光和处理设置。让一条清晰、平直的边界穿过选框中央，偏离水平或垂直约 3°–7°，两边留出均匀色块，避免过曝与纯黑。最小选区 48 × 48 像素，建议 100–300 像素。避免同时框住边角、刻度或文字。</p>
<p>数值是调制度降至低频一半时的空间频率，单位为周期/像素（cy/px）。比较时曲线与各自标题同色。计算假设 sRGB 输出，采用直线拟合、4 倍分箱和加窗傅里叶变换。结果仅用于同组参考，未经仪器校准或 ISO 一致性认证。</p>
<h3>原片与导出</h3>
<p>处理在本机进行。文件夹只读第一层，拖入的照片会追加到本组。支持 JPEG、PNG、TIFF、BMP、WebP、HEIC、AVIF 及 LibRaw 可解码的常见 RAW。多页文件只看当前主图或首帧，分析使用 8 位 RGB。RAW 用完整尺寸显影，与相机 JPEG 可能有差异。</p>
<p><b>复制第一名</b>会把完整原文件复制到指定目录。同名文件自动编号。右键列表还可定位原片、复制其他候选或仅从列表移除。<b>导出 CSV</b>包含路径、排名、选区坐标和跳过原因，坐标以自动旋转后的左上角为原点。分享表格前请注意文件路径隐私。关闭窗口即清空本组。</p>
<h3>常用快捷键</h3>
<p><b>Ctrl+O</b> 添加照片　 <b>Ctrl+Shift+O</b> 添加文件夹　 <b>Ctrl+N</b> 清空列表<br>
<b>Ctrl+A</b> 比较全图　 <b>R</b> 精确选框　 <b>F5</b> 重新分析　 <b>Esc</b> 取消或返回<br>
<b>C</b> 切换对比　 <b>1</b> 原始像素　 <b>0</b> 适应窗口　 <b>+ / −</b> 缩放<br>
<b>右键拖动 / 空格拖动</b> 平移　 <b>Ctrl+S</b> 复制第一名　 <b>Ctrl+E</b> 导出 CSV</p>
<h3>开源许可与示例</h3>
<p><small>焦选 FocusPick © 2027 yttt50。原创代码按 GNU GPL 第 3 版（GPL-3.0-only）授权，可按该许可修改和再分发。程序不提供担保。源码与构建方法见 https://github.com/yttt50/FocusPick 。</small></p>
<p><small>示例原图 “Merops pair – Hungary” © Andy Morffew，CC BY 2.0。取自 Wikimedia Commons，同一原图在内存中模拟局部失焦和平移。<br>
commons.wikimedia.org/wiki/File:Merops_pair_-_Hungary_(54081123474).jpg<br>
creativecommons.org/licenses/by/2.0/</small></p>
<p><small>本软件使用 Qt / PySide6、NumPy、OpenCV、Pillow、pi-heif 和 rawpy / LibRaw。点击下方「开源与许可」查看源码获取方式和许可条款。</small></p>
"""


class Help(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("焦选 · 使用说明")
        self.resize(min(675, parent.width() - 60), min(730, parent.height() - 48))
        self.setMinimumSize(440, 340)
        layout = column(self, 12, (24, 20, 20, 17))
        head = row()
        head.addWidget(label("使用说明", 20, bold=True))
        head.addStretch()
        head.addWidget(label(f"FocusPick  {VERSION}", 13, MUTED, True, True))
        layout.addLayout(head)
        layout.addWidget(line())
        self.body = QTextBrowser()
        self.body.setOpenExternalLinks(False)
        self.body.setFont(font(14))
        self.body.setHtml(TEXT)
        layout.addWidget(self.body, 1)
        bottom = row()
        self.license_button = button("开源与许可", None, "soft", width=110)
        self.license_button.clicked.connect(self.licenses)
        bottom.addWidget(self.license_button)
        bottom.addStretch()
        ok = button("关闭", None, "primary", width=88)
        ok.clicked.connect(self.accept)
        bottom.addWidget(ok)
        layout.addLayout(bottom)

    def licenses(self):
        root = Path(__file__).resolve().parent.parent
        path = next(
            (
                p
                for p in (
                    root / "NOTICE.txt",
                    root / "build" / "generated" / "NOTICE.txt",
                )
                if p.is_file()
            ),
            None,
        )
        dialog = QDialog(self)
        dialog.setWindowTitle("开源与许可 · FocusPick")
        dialog.resize(self.size())
        layout = column(dialog, 12, (18, 18, 18, 18))
        view = QTextBrowser()
        view.setFont(font(13))
        files = [path] if path else [root / "THIRD_PARTY.md", root / "LICENSE"]
        view.setPlainText("\n\n".join(p.read_text(encoding="utf-8") for p in files if p.is_file()))
        layout.addWidget(view, 1)
        ok = button("关闭", None, "primary", width=88)
        ok.clicked.connect(dialog.accept)
        layout.addWidget(ok)
        dialog.exec()
        dialog.deleteLater()
