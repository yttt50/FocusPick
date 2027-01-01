"""Optional lossless-in-resolution JPEG region read with safety margins.

The source-pixel coordinate system follows EXIF display orientation. The JPEG reader
operates in encoded coordinates. Only exact crops are returned; no pixel interpolation
or implicit image scaling is requested here.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
from PIL import Image
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QImageIOHandler, QImageReader

from .align import Box

JPEG_EXTENSIONS = {".jpg", ".jpeg", ".jpe", ".jfif"}


def encoded_box(b: Box, width: int, height: int, orientation: int) -> Box:
    """Map a displayed rectangle back to the original JPEG before EXIF transforms."""
    x, y, w, h = b
    if orientation >= 5:
        x, y, w, h = y, x, h, w
    if orientation in (2, 3, 7, 8):
        x = width - x - w
    if orientation in (3, 4, 6, 7):
        y = height - y - h
    return Box(x, y, w, h)


def orient(pixels, orientation):
    if orientation in (2, 3, 7, 8):
        pixels = pixels[:, ::-1]
    if orientation in (3, 4, 6, 7):
        pixels = pixels[::-1]
    if orientation >= 5:
        pixels = pixels.transpose((1, 0, 2))
    return pixels


def read_window(key: str, select: Callable, check_size: Callable):
    """Return (RGB copy, displayed size, offset) or None to use the normal decoder."""
    with open(key, "rb") as fh:
        # A truncated stream can yield a partly gray JPEG with permissive decoders.
        # Leave such files to the normal decoder and its stricter error handling.
        fh.seek(-2, 2)
        if fh.read(2) != b"\xff\xd9":
            return None
        fh.seek(0)
        with Image.open(fh, formats=("JPEG",)) as im:
            width, height = im.size
            check_size(width, height)
            if im.mode != "RGB" or im.format != "JPEG":
                return None
            orientation = int(im.getexif().get(274, 1))
            if not 1 <= orientation <= 8:
                return None
    size = (height, width) if orientation >= 5 else (width, height)
    area = select(size)
    if area is None or not area.valid(size) or area.w * area.h > 0.5 * width * height:
        return None
    stored = encoded_box(area, width, height, orientation)
    # Decode beyond both sides so chroma interpolation never sees a synthetic
    # border in the requested area, even for subsampled JPEG files.
    x0, y0 = max(0, stored.x - 24), max(0, stored.y - 24)
    x1, y1 = min(width, stored.right + 24), min(height, stored.bottom + 24)
    reader = QImageReader(key, b"jpeg")
    reader.setAutoTransform(False)
    if not reader.canRead() or not reader.supportsOption(QImageIOHandler.ImageOption.ClipRect):
        return None
    reader.setClipRect(QRect(x0, y0, x1 - x0, y1 - y0))
    image = reader.read()
    if image.isNull() or (image.width(), image.height()) != (x1 - x0, y1 - y0):
        return None
    image = image.convertToFormat(QImage.Format_RGB888)
    if image.isNull():
        return None
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    rgb = rows[:, : image.width() * 3].reshape(image.height(), image.width(), 3)
    piece = stored.shift(-x0, -y0).crop(rgb)
    return orient(piece, orientation).copy(order="C"), size, (area.x, area.y)
