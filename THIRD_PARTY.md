# FocusPick · 第三方组件及示例

## 照片

“Merops pair – Hungary” © Andy Morffew · CC BY 2.0
https://commons.wikimedia.org/wiki/File:Merops_pair_-_Hungary_%2854081123474%29.jpg
https://creativecommons.org/licenses/by/2.0/

应用使用一张缩小版照片，示例和相应界面截图对照片局部模拟失焦和轻微平移。此许可仅适用于该照片。测试时使用的其他外部样片不在本仓库及安装文件中。

## 库及源代码

- CPython 3.11.9 · PSF License · https://www.python.org/downloads/release/python-3119/
- NumPy 2.4.6 · BSD-3-Clause 及随附许可 · https://github.com/numpy/numpy/tree/v2.4.6
- OpenCV 4.13.0 和 opencv-python-headless 4.13.0.92 · Apache-2.0、MIT 及随附许可 · https://github.com/opencv/opencv/tree/4.13.0 和 https://github.com/opencv/opencv-python
- Pillow 13.0.0 · HPND 及随附许可 · https://github.com/python-pillow/Pillow/tree/13.0.0
- rawpy 0.28.0 · MIT · https://github.com/letmaik/rawpy/tree/v0.28.0
- LibRaw 0.22.2 · LGPL-2.1 · https://github.com/LibRaw/LibRaw/tree/0.22.2
- pi-heif 1.4.0 · https://pypi.org/project/pi-heif/1.4.0/
- libheif 1.23.0 与 libde265 1.1.1 · LGPL-3.0 · https://github.com/strukturag/libheif/tree/v1.23.0 和 https://github.com/strukturag/libde265/tree/v1.1.1
- Qt 6.10.3 · Qt Group 及其他贡献者 · LGPL-3.0 · https://download.qt.io/archive/qt/6.10/6.10.3/single/
- Qt for Python 6.10.3，包括 PySide6 Essentials、Shiboken6 · LGPL-3.0 · https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.10.3
- PyInstaller 6.22.3 引导程序 · GPL-2.0-or-later，含打包例外条款 · https://github.com/pyinstaller/pyinstaller/tree/v6.22.3

pi-heif wheel 许可文件中附有旧版组件的链接。上面的解码库版本按此构建实际查询到的版本列出。完整许可文本见发行版 F1 → 第三方许可，来自对应 Python 发行包及 Qt 上游。Qt 的 GPL 与 LGPL 文本来自 https://github.com/qt/qtbase/tree/v6.10.3/LICENSES 。

以上库由各自作者提供。程序未修改所用动态库，保留按适用许可替换、调试及修改 LGPL 组件的权利。目录版将依赖放在 _internal，可用兼容的动态库替换。单文件版可按 README 使用相同源代码与替代依赖重建。程序和第三方组件均不提供担保。第三方许可不用于授予本项目原创部分的授权。
