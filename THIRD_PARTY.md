# FocusPick · 第三方组件及示例

FocusPick © 2027 yttt50。原创代码依照 GNU General Public License 第 3 版（GPL-3.0-only）发布。允许按该许可复制、修改和再分发。本软件按现状提供，不附带任何担保。完整条款见仓库根目录 LICENSE 和发行包的 NOTICE.txt。第三方组件和照片保留各自的许可。

## 取得源代码并重建

源码、依赖版本和构建脚本位于 https://github.com/yttt50/FocusPick 。在 Releases 中选择与程序版本一致的标签，下载 Source code (zip)。例如 1.0.2 的源代码为 https://github.com/yttt50/FocusPick/archive/refs/tags/v1.0.2.zip 。依照 README.md 安装依赖后，执行 build.ps1 -Format both 可重建程序。运行和重建均无需原作者的签名密钥。

以下链接提供构建所用的第三方组件版本与源码。发行包中保留原始库文件，未对其进行源码改动。如对应版本源码无法取得，请到 https://github.com/yttt50/FocusPick/issues 留下组件名和发行版本，以便补充下载路径。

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
- pi-heif 1.4.0 · Python 封装为 BSD-3-Clause，二进制 wheel 标明 LGPL-3.0 · https://pypi.org/project/pi-heif/1.4.0/ · https://github.com/bigcat88/pillow_heif/tree/v1.4.0
- libheif 1.23.0 与 libde265 1.1.1 · LGPL-3.0 · https://github.com/strukturag/libheif/tree/v1.23.0 和 https://github.com/strukturag/libde265/tree/v1.1.1
- Qt 6.10.3 · Qt Group 及其他贡献者 · LGPL-3.0 · https://download.qt.io/archive/qt/6.10/6.10.3/single/qt-everywhere-src-6.10.3.tar.xz
- Qt for Python 6.10.3，包括 PySide6 Essentials、Shiboken6 · LGPL-3.0 · https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.10.3-src/pyside-setup-everywhere-src-6.10.3.tar.xz
- PyInstaller 6.22.3 引导程序 · GPL-2.0-or-later，含打包例外条款 · https://github.com/pyinstaller/pyinstaller/tree/v6.22.3

pi-heif wheel 许可文件中附有旧版组件的链接。上面的解码库版本按此构建实际查询到的版本列出。许可文本见发行版 F1 → 开源与许可，来自对应 Python 发行包及 Qt 上游。Qt 的 GPL 与 LGPL 文本来自 https://github.com/qt/qtbase/tree/v6.10.3/LICENSES 。

## 更换 LGPL 组件

可按适用许可修改、替换相关库，允许为调试这些修改而进行逆向工程。目录版关闭应用后，在副本的 _internal 下替换同名、二进制接口兼容的动态库，保留插件相对路径。对单文件版，可以在独立构建环境中换用自己编译的兼容 wheel 或动态库，随后按 README.md 重新打包，并用 FocusPick.exe --self-test 检查。修改程序会改变原始文件校验值，重建的程序可以不签名。
