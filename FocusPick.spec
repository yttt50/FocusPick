# -*- mode: python ; coding: utf-8 -*-
"""Windows x64 build. Use build.ps1 from the repository root."""
import os
import runpy
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable,
    VarFileInfo, VarStruct, VSVersionInfo,
)

root = Path(SPECPATH)
generated = root / "build" / "generated"
version = runpy.run_path(str(root / "focuspick" / "__init__.py"))["VERSION"]
numbers = tuple(map(int, version.split("."))) + (0,)
metadata = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, mask=63, flags=0, OS=0x40004,
                      fileType=1, subtype=0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("080404B0", [
            StringStruct("FileDescription", "焦选 · 局部清晰度选片"),
            StringStruct("InternalName", "FocusPick"),
            StringStruct("ProductName", "焦选 FocusPick"),
            StringStruct("LegalCopyright", "Copyright (c) 2027 yttt50 · GPL-3.0-only"),
            StringStruct("OriginalFilename", "FocusPick.exe"),
            StringStruct("FileVersion", version),
            StringStruct("ProductVersion", version),
        ])]),
        VarFileInfo([VarStruct("Translation", [2052, 1200])])
    ],
)
a = Analysis(
    [str(root / "app.py")],
    pathex=[str(root)],
    binaries=collect_dynamic_libs("rawpy"),
    datas=[(str(root / "assets" / "birds.jpg"), "assets"),
           (str(generated / "NOTICE.txt"), ".")],
    hiddenimports=["PIL.AvifImagePlugin", "PIL.WebPImagePlugin", "PIL.TiffImagePlugin",
                   "pi_heif", "_pi_heif", "rawpy", "rawpy._rawpy"],
    excludes=["tkinter", "PIL.ImageTk", "PIL.ImageQt", "IPython", "matplotlib", "pandas",
              "pillow_heif", "scipy", "pytest", "unittest.mock", "PyQt5", "PyQt6",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtNetwork"],
    noarchive=False,
)

# This app uses the raster QWidget backend and reads photos with Pillow / LibRaw.
# Discard video codecs, software OpenGL and non-Windows Qt platform plugins.
def needed(filename):
    f = filename.lower().replace("\\", "/")
    name = f.split("/")[-1]
    if name.startswith(("opencv_videoio_ffmpeg", "opengl32sw.", "d3dcompiler_47.")):
        return False
    if "/plugins/platforms/" in f:
        return name in ("qwindows.dll","qoffscreen.dll")
    if "/plugins/" in f:
        return name in ("qjpeg.dll", "qico.dll", "qsvg.dll", "qsvgicon.dll",
                        "qwindowsvistastyle.dll", "qmodernwindowsstyle.dll")
    if name.endswith(".qm"):
        return name == "qtbase_zh_cn.qm"
    return True

a.datas = [entry for entry in a.datas if needed(entry[0])]
a.binaries = [entry for entry in a.binaries if needed(entry[0])]
pyz = PYZ(a.pure)
opts = dict(name="FocusPick", debug=False, strip=False, upx=False, console=False,
            icon=str(generated / "FocusPick.ico"), version=metadata)
if os.environ.get("FOCUSPICK_BUNDLE") == "onefile":
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **opts)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **opts)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="FocusPick")
