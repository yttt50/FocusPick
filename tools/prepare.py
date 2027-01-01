"""Generate the multi-size Windows icon and aggregate installed notices without networking."""

import struct
import sys
from importlib.metadata import distribution
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication

from focuspick.style import mark_svg, vector_pixmap

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "generated"


def write_icon(path):
    images = []
    for dim in [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]:
        pixmap = vector_pixmap(mark_svg(), dim, 1)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not pixmap.save(buf, "PNG"):
            raise ValueError("Could not encode icon")
        images.append((dim, bytes(buf.data())))
    offset = 6 + 16 * len(images)
    with path.open("wb") as output:
        output.write(struct.pack("<HHH", 0, 1, len(images)))
        for size, png in images:
            output.write(
                struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
            )
            offset += len(png)
        for size, png in images:
            output.write(png)


def notices(path):
    sources = [
        ("FocusPick", ROOT / "THIRD_PARTY.md"),
        ("FocusPick · GPL-3.0-only", ROOT / "LICENSE"),
        ("Python", Path(sys.base_prefix) / "LICENSE.txt"),
    ]
    for file in sorted((ROOT / "licenses").glob("*.txt")):
        sources.append(("Qt / Qt for Python · " + file.name, file))
    for package in ("numpy", "pillow", "opencv-python-headless", "rawpy", "pi-heif", "pyinstaller"):
        dist = distribution(package)
        info = [
            f
            for f in dist.files
            if ".dist-info/" in str(f)
            and any(word in f.name.lower() for word in ["license", "copying", "notice", "licence"])
        ]
        if not info:
            raise RuntimeError("Missing license files for " + package)
        for f in sorted(info, key=str):
            label = f"{package} {dist.version} · {f}"
            sources.append((label, dist.locate_file(f)))
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for label, file in sources:
            stream.write(label + "\n" + "=" * 60 + "\n\n")
            stream.write(file.read_text(encoding="utf-8-sig") + "\n\n")


if __name__ == "__main__":
    app = QApplication([])
    OUT.mkdir(exist_ok=True, parents=True)
    write_icon(OUT / "FocusPick.ico")
    notices(OUT / "NOTICE.txt")
