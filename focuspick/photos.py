"""Read-only image access. Full resolution for measuring, reduced images only for browsing."""

from __future__ import annotations

import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2 as cv
import numpy as np
import pi_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from .jpeg import JPEG_EXTENSIONS, read_window

pi_heif.register_heif_opener(thumbnails=False)
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
RAWS = {
    ".nef",
    ".nrw",
    ".arw",
    ".sr2",
    ".srf",
    ".crw",
    ".cr2",
    ".cr3",
    ".dng",
    ".raf",
    ".orf",
    ".ori",
    ".rw2",
    ".pef",
    ".srw",
    ".rwl",
    ".3fr",
    ".iiq",
    ".dcr",
    ".mos",
    ".mrw",
    ".kdc",
    ".erf",
    ".mef",
    ".x3f",
    ".raw",
}
STANDARD = {
    ".jpg",
    ".jpeg",
    ".jpe",
    ".jfif",
    ".png",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
    ".avif",
    ".heic",
    ".heif",
    ".hif",
}
SUPPORTED = STANDARD | RAWS
FILTER = "支持的照片 (" + " ".join("*" + e for e in sorted(SUPPORTED)) + ");;所有文件 (*)"
MAX_PIXELS = 130_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
DEMO = tuple("demo:" + str(i) for i in range(6))
DEMO_RECT = (421, 190, 170, 150)


class PhotoError(Exception):
    pass


def name(key: str) -> str:
    if key in DEMO:
        return f"示例_{DEMO.index(key) + 1:02d}.jpg"
    return os.path.basename(key)


def natural(s):
    return tuple(
        int(x) if i % 2 else x.casefold() for i, x in enumerate(re.split(r"([0-9]{1,32})", str(s)))
    )


def discover(paths: Iterable[str]):
    """Only enumerate explicitly selected folders, one level deep. Never follow folder links."""
    seen, found, errors = set(), [], 0

    def add(p: Path):
        if p.suffix.lower() not in SUPPORTED:
            return
        full = os.path.abspath(p)
        norm = os.path.normcase(full)
        if norm not in seen:
            found.append(full)
            seen.add(norm)

    for filename in paths:
        p = Path(filename)
        try:
            if p.is_dir():
                for child in sorted(p.iterdir(), key=lambda x: natural(x.name)):
                    if child.suffix.lower() in SUPPORTED and child.is_file():
                        add(child)
            elif p.is_file() and p.suffix.lower() in SUPPORTED:
                add(p)
            else:
                errors += 1
        except OSError:
            errors += 1
    return found, errors


def stamp(key: str) -> tuple[int, int]:
    if key in DEMO:
        return 0, 0
    st = os.stat(key)
    return st.st_mtime_ns, st.st_size


def _check(w, h):
    if w <= 0 or h <= 0 or max(w, h) > 100000 or w * h > MAX_PIXELS:
        raise PhotoError("图像过大或尺寸无效")


def _demo(idx: int) -> np.ndarray:
    """Controlled focal plane simulation on a licensed photograph, in memory only."""
    with Image.open(ASSETS / "birds.jpg") as im:
        src = np.array(im.convert("RGB"))
    left, right, dx, dy = [
        (1.35, 1.45, 0, 0),
        (2.4, 0, -9, 5),
        (0.72, 2.1, 8, -6),
        (0, 2.7, 12, 7),
        (2.15, 0.8, -12, -3),
        (3.0, 1.8, 3, -4),
    ][idx]

    def simulate(s):
        return cv.GaussianBlur(src, (0, 0), s) if s else src

    w = np.clip((np.arange(src.shape[1], dtype=np.float32) - 590) / 110, 0, 1)[None, :, None]
    scene = np.rint(simulate(left) * (1 - w) + simulate(right) * w).astype(np.uint8)
    return cv.warpAffine(
        scene,
        np.float32([[1, 0, dx], [0, 1, dy]]),
        src.shape[1::-1],
        borderMode=cv.BORDER_REFLECT_101,
    )


def _raw(key: str):
    import rawpy

    try:
        with rawpy.imread(key) as raw:
            _check(raw.sizes.width, raw.sizes.height)
            # Use the real sensor image, never the embedded JPEG preview for scoring.
            return raw.postprocess(
                use_camera_wb=True,
                output_bps=8,
                half_size=False,
                output_color=rawpy.ColorSpace.sRGB,
                gamma=(2.4, 12.92),
                no_auto_bright=False,
                demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,
            )
    except rawpy.LibRawError as exc:
        raise PhotoError("无法解码此 RAW 文件或机型") from exc


def _standard(key: str, thumb: bool = False) -> np.ndarray:
    with Image.open(key) as im:
        _check(*im.size)
        if thumb:
            im.draft("RGB", (192, 144))
            im.thumbnail((240, 240), Image.Resampling.BILINEAR, reducing_gap=2.0)
        ImageOps.exif_transpose(im, in_place=True)
        if im.mode in ("I;16", "I;16L", "I;16B", "I;16N", "I", "F"):
            # PIL's direct 16-bit to 8-bit conversion clips most gray samples.
            a = np.asarray(im)
            if im.mode == "F":
                hi = float(np.nanmax(a))
                scale = 255 if hi <= 1.01 else (1 if hi <= 255 else 1 / 257)
                gray = np.clip(np.nan_to_num(a, copy=True) * scale, 0, 255).astype("uint8")
            elif im.mode == "I" and a.max() <= 255:
                gray = np.clip(a, 0, 255).astype("uint8")
            else:
                gray = np.right_shift(np.clip(a, 0, 65535), 8).astype("uint8")
            return cv.cvtColor(gray, cv.COLOR_GRAY2RGB)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (128, 128, 128))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            return np.asarray(bg)
        if im.mode == "RGB":
            return np.asarray(im)
        return np.asarray(im.convert("RGB"))


def decode(key: str) -> np.ndarray:
    try:
        if key in DEMO:
            return _demo(DEMO.index(key))
        if Path(key).suffix.lower() in RAWS:
            return _raw(key)
        return _standard(key)
    except UnidentifiedImageError as exc:
        raise PhotoError("照片损坏或格式不支持") from exc
    except Image.DecompressionBombError as exc:
        raise PhotoError("图像过大") from exc


def error_text(exc: Exception) -> str:
    if isinstance(exc, PhotoError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "文件已移动或不存在"
    if isinstance(exc, PermissionError):
        return "没有文件访问权限"
    if isinstance(exc, MemoryError):
        return "内存不足，尝试较小的照片"
    if isinstance(exc, OSError):
        return "文件无法读取或已损坏"
    return "无法处理此照片"


def reduced(rgb, side=180):
    h, w = rgb.shape[:2]
    scale = min(1, side / max(h, w))
    if scale < 1:
        return cv.resize(
            rgb, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv.INTER_AREA
        )
    return rgb.copy()


@dataclass(frozen=True, eq=False)
class Frame:
    key: str
    rgb: np.ndarray
    version: tuple[int, int]
    source_size: tuple[int, int] | None = None
    origin: tuple[int, int] = (0, 0)

    @property
    def size(self):
        return self.source_size or self.rgb.shape[1::-1]

    def local(self, box):
        return box.shift(-self.origin[0], -self.origin[1])


class PhotoCache:
    """Bounded in-memory LRU. Serial decoding keeps large RAW memory peaks bounded."""

    def __init__(self, megabytes=210):
        self.limit = megabytes * 1024 * 1024
        self.lock = threading.RLock()
        self.items: OrderedDict[str, Frame] = OrderedDict()
        self.generation = 0
        self.decoding = threading.Lock()

    def clear(self):
        with self.lock:
            self.generation += 1
            self.items.clear()

    def cached(self, key, version):
        with self.lock:
            v = self.items.get(key)
            if v and v.version == version:
                self.items.move_to_end(key)
                return v

    def load(self, key: str) -> Frame:
        version = stamp(key)
        hit = self.cached(key, version)
        if hit:
            return hit
        with self.decoding:
            epoch = self.generation
            hit = self.cached(key, version)
            if hit:
                return hit
            rgb = decode(key)
            if stamp(key) != version:
                raise PhotoError("读取时文件已改变，请重试")
            v = Frame(key, rgb, version)
            with self.lock:
                if epoch == self.generation and rgb.nbytes <= self.limit:
                    self.items[key] = v
                    self.items.move_to_end(key)
                    while sum(f.rgb.nbytes for f in self.items.values()) > self.limit:
                        self.items.popitem(last=False)
            return v

    def sample(self, key, select):
        """Read an analysis window, without storing a partial frame in the full-frame cache."""
        if key in DEMO or Path(key).suffix.lower() not in JPEG_EXTENSIONS:
            return self.load(key)
        version = stamp(key)
        cached = self.cached(key, version)
        if cached:
            return cached
        with self.decoding:
            try:
                result = read_window(key, select, _check)
            except (OSError, ValueError, TypeError, RuntimeError):
                result = None
            if result is not None:
                if stamp(key) != version:
                    raise PhotoError("读取时文件已改变，请重试")
                return Frame(key, result[0], version, result[1], result[2])
        return self.load(key)

    def thumbnail(self, key):
        hit = self.cached(key, stamp(key))
        if hit:
            return reduced(hit.rgb)
        if key in DEMO:
            return reduced(self.load(key).rgb)
        if Path(key).suffix.lower() in RAWS:
            import io

            import rawpy

            with self.decoding, rawpy.imread(key) as raw:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    return reduced(_standard(io.BytesIO(thumb.data), True))
                return reduced(thumb.data)
        return reduced(_standard(key, True))
