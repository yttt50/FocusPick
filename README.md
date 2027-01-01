# 焦选 FocusPick

**框一次，找出这组照片中同一处细节最清晰的一张。** 适合相同场景的连拍、对焦包围、镜头对焦测试。中文 Windows 桌面应用，照片在本机分析。

**[下载 Windows x64 免安装版](https://github.com/yttt50/FocusPick/releases/latest)** · [校验下载文件](docs/download.md) · [反馈问题](https://github.com/yttt50/FocusPick/issues/new/choose) · [GPL 3.0](LICENSE)

在最新版本的 Assets 中选择文件名以 `Windows-x64.zip` 结尾的压缩包，完整解压后双击 `FocusPick.exe`。无需安装 Python。GitHub 自动生成的 Source code 包供开发者使用。

Windows 版未做代码签名，系统可能提示未知发布者。请核对下载来源和发布页上的 SHA-256，无需安装证书或关闭系统安全防护。

![选中左侧鸟眼后自动显示第一名和每张照片的实际选区](docs/screens/rank.jpg)

## 试一下

1. 打开便携版里的 `FocusPick.exe`，保留同目录的 `_internal`。也可以单独运行单文件版。两者都免安装，目标平台为 Windows x64。
2. 点击「试用 6 张模拟连拍」。左鸟的眼睛应选中 **示例_04**，在右鸟的眼睛上重新拖一个框，应选中 **示例_02**。示例只在内存中生成。
3. 拖入自己的照片或文件夹。单击一张便于辨认细节的照片，在原图上拖动框选。松开鼠标就会分析，本组第一名自动显示在主画面。
4. 按 `C` 并排看局部。左侧固定第一名，右侧可用列表或方向键换片。按住 `B` 把右侧暂时切换为第一名，松开时恢复。建议用 `1` 核对原始像素。
5. 点击「复制第一名」另存完整原片，或右键任意候选在资源管理器中定位。复制和导出均按重名自动编号。清空列表和移除条目不删除磁盘文件。

![局部对比时两幅照片可以同步缩放和平移](docs/screens/compare.jpg)

截图使用另一个四张样片的对照实验，文件名与内置六张示例不同。照片来源和改动见[示例授权说明](assets/README.md)。

## 怎样框得准

| 场景 | 推荐设置 |
|---|---|
| 眼睛、羽毛、文字、布料纹理 | 照片细节 + 自动对齐。尽量只包含同一景深的细节，优先选择边长 64 像素以上的区域。 |
| 三脚架、规则花纹、完全相同的机位 | 固定位置。用 `R` 输入左上角坐标、宽度和高度，原点为按 EXIF 定向后的左上角。 |
| 个别照片有较大偏移 | 在排名列表中选择该照片，按 `M`，再点击目标中心。其他未变化照片的结果可以复用。 |
| 斜边测试卡 | 斜边 MTF50 + 固定位置。让一条平直的高反差边缘穿过选区中心，偏离水平或垂直约 3°–7°，两侧留匀色色块。 |

照片细节使用多尺度边缘与纹理能量，补偿部分噪声和亮度差异。**100 分只代表该次比较的第一名**，整组都失焦时也会有一个最高分。前两张相差不到 3 分或选区明暗差异较大时，建议放大复核。过曝、高噪声、过度锐化、反光、遮挡和主体变化可能影响排序。没有有效纹理、文件不可读或无法可靠匹配时会说明原因。可评分照片不足两张时不会指定第一名。

自动对齐按选区附近的平移寻找相同内容。旋转、明显缩放和透视变化需要人工核对。同宽高比的不同分辨率照片将按基准选区尺寸比较。建议同一组使用相同分辨率和处理方式。宽高比相差超过约 1.5% 会被跳过。

斜边模式要求相同分辨率、单条边、最小 48 × 48 像素，建议边长 100–300 像素。它假设 sRGB 输出，估计 MTF 降至低频值一半时的空间频率，单位为周期/像素。结果只作同组对比参考，未经计量校准或 ISO 一致性认证。

![估算测试卡的 MTF50，查看两条曲线和交点](docs/screens/mtf.jpg)

## 操作速查

| 目的 | 操作 |
|---|---|
| 添加照片、添加文件夹、清空本组 | `Ctrl+O`、`Ctrl+Shift+O`、`Ctrl+N` |
| 移动、调整、重画选框 | 拖动框内、拖动边角、框外拖动或 `Shift` 拖动 |
| 精确框选、比较全图、修正单张 | `R`、`Ctrl+A`、`M` |
| 重新分析、取消分析或返回 | `F5`、`Esc` |
| 对比、同一位置快速切换 | `C`、按住 `B` |
| 缩放、按像素显示、适应窗口 | 滚轮或 `+` / `-`、`1`、`0` |
| 平移 | 右键拖动、空格拖动，对比时可直接拖动 |
| 复制第一名、导出 CSV、帮助 | `Ctrl+S`、`Ctrl+E`、`F1` |

文件夹只读第一层，追加时按路径去重。支持常见 JPEG、PNG、TIFF、BMP、WebP、HEIC、AVIF 和 LibRaw 能解码的 RAW。多帧和多页文件只分析主图或首帧。应用使用 8 位 RGB，RAW 按完整尺寸显影，可能与机内 JPEG 的锐度和亮度不同。单张上限为 1.3 亿像素，超大图仍需足够内存。CSV 含本机路径，共享表格前请检查。

## 从源代码运行

使用 Windows 64 位 CPython 3.11。在仓库根目录打开 PowerShell，无需激活虚拟环境。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe app.py
```

仅运行程序可将安装清单换为 `requirements.txt`。安装依赖需要网络或本地 wheel。程序离线运行，无需账号、云端模型或显卡加速。

## 测试和构建

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format . --check
.\.venv\Scripts\python.exe app.py --self-test
.\build.ps1 -Format both
```

目录版生成在 `dist/onedir/FocusPick/`，单文件版在 `dist/onefile/`。构建脚本仅更新本仓库的构建目录，并对生成的每个程序执行自检。目标名称固定，不要把照片存放到构建目录。另可传 `-Python` 指定虚拟环境解释器。

命令行接受一组照片或文件夹路径。传 `--demo` 打开演示。传 `--self-test` 可无界面自检，成功退出码为 0。其后可附加照片或目录做只读解码检查。自检用系统临时目录写入并清理自己的测试文件。

[版本记录](CHANGELOG.md) · [实测方法与复核步骤](docs/validation.md) · [组件来源与许可](THIRD_PARTY.md)

## 开源许可

Copyright © 2027 yttt50。FocusPick 原创代码按 [GNU General Public License 第 3 版](LICENSE)（`GPL-3.0-only`）发布。可以按照该许可使用、修改和再分发。本程序不提供担保。此授权也覆盖仓库中 v1.0.0 和 v1.0.1 的原创代码，旧标签保留原始提交。

内置照片与截图中的照片来自 [Andy Morffew，Merops pair – Hungary](https://commons.wikimedia.org/wiki/File:Merops_pair_-_Hungary_%2854081123474%29.jpg)，采用 [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) 许可。对照片缩放并模拟不同区域的失焦，内置示例另加轻微位移。第三方组件保留各自的许可，获取源码和更换组件的方法见 [THIRD_PARTY.md](THIRD_PARTY.md)。
