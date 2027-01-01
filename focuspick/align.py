"""Local translation matching. No registered/resampled pixels are used as a photo measurement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

import cv2 as cv
import numpy as np

from .detail import InvalidRegion


class Box(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    def crop(self, image):
        return image[self.y : self.bottom, self.x : self.right]

    def valid(self, size, min_dim=16):
        return (
            self.x >= 0
            and self.y >= 0
            and self.w >= min_dim
            and self.h >= min_dim
            and self.right <= size[0]
            and self.bottom <= size[1]
        )

    def scale(self, source, dest):
        sw, sh = source
        dw, dh = dest
        x, y = round(self.x * dw / sw), round(self.y * dh / sh)
        return Box(x, y, round(self.right * dw / sw) - x, round(self.bottom * dh / sh) - y)

    def shift(self, dx, dy):
        return Box(self.x + dx, self.y + dy, self.w, self.h)


@dataclass(frozen=True)
class Match:
    box: Box
    dx: int = 0
    dy: int = 0
    confidence: float | None = None
    note: str = ""
    failure: str = ""


def _grey(rgb, dst_w, dst_h):
    if rgb.shape[1::-1] != (dst_w, dst_h):
        rgb = cv.resize(rgb, (dst_w, dst_h), interpolation=cv.INTER_AREA)
    return cv.cvtColor(rgb, cv.COLOR_RGB2GRAY).astype(np.float32)


def _blur(a, sigma):
    return cv.GaussianBlur(a, (0, 0), sigma)


def search_radii(size):
    return tuple(min(768, max(24, round(side * 0.085))) for side in size)


def search_window(size, box):
    """Leave room for the coarse search and the fine search at either extreme."""
    rx, ry = search_radii(size)
    pad = 4 + max(size) // 125
    x0, y0 = max(0, box.x - rx - pad), max(0, box.y - ry - pad)
    x1, y1 = min(size[0], box.right + rx + pad), min(size[1], box.bottom + ry + pad)
    return Box(x0, y0, x1 - x0, y1 - y0)


class RegionMatcher:
    def __init__(self, image, box: Box):
        self.size = image.shape[1::-1]
        if not box.valid(self.size):
            raise InvalidRegion("请在照片内框选至少 16 × 16 像素")
        self.box = box
        self.whole = (box.w, box.h) == self.size
        self.grey = None
        if not self.whole:
            s = min(1.0, 760 / max(box.w, box.h))
            self.grey = _grey(box.crop(image), max(8, round(box.w * s)), max(8, round(box.h * s)))

    def match(self, rgb, nominal: Box, full_size=None) -> Match:
        if self.whole:
            return Match(nominal)
        ih, iw = rgb.shape[:2]
        base = nominal
        w, h = base.w, base.h
        rx, ry = search_radii(full_size or (iw, ih))
        x0, y0 = max(0, base.x - rx), max(0, base.y - ry)
        x1, y1 = min(iw, base.right + rx), min(ih, base.bottom + ry)
        if x1 - x0 == w and y1 - y0 == h:
            return Match(base)
        # Two passes. Keep small targets large enough to see their shape in coarse search.
        s = min(1.0, max(22 / min(w, h), min(520 / max(x1 - x0, y1 - y0), 250 / max(w, h))))
        tw, th = max(8, round(w * s)), max(8, round(h * s))
        sx, sy = tw / w, th / h
        sw, sh = max(tw, round((x1 - x0) * sx)), max(th, round((y1 - y0) * sy))

        def smooth(a):
            return _blur(a, min(1.55, max(0.85, min(tw, th) * 0.032)))

        template = smooth(cv.resize(self.grey, (tw, th), interpolation=cv.INTER_AREA))
        if cv.meanStdDev(template)[1][0, 0] < 1.05:
            return Match(base, failure="参考区纹理太弱，改用固定位置")
        target = smooth(_grey(rgb[y0:y1, x0:x1], sw, sh))
        response = cv.matchTemplate(target, template, cv.TM_CCOEFF_NORMED)
        _, peak, _, (mx, my) = cv.minMaxLoc(response)
        cx = min(sw - tw, round((base.x - x0) * sx))
        cy = min(sh - th, round((base.y - y0) * sy))
        center = float(response[cy, cx])
        # Prefer zero displacement on near-ties. Thin lines and repeated patterns can
        # otherwise match identical details arbitrarily far from the clicked object.
        dist = max(abs(mx - cx), abs(my - cy))
        if center >= peak - 0.007 and dist > 2:
            mx, my = cx, cy
        px = min(iw - w, max(0, x0 + round(mx / sx)))
        py = min(ih - h, max(0, y0 + round(my / sy)))
        radius = max(3, round(2 / s))
        xa, ya = max(0, px - radius), max(0, py - radius)
        xb, yb = min(iw, px + w + radius), min(ih, py + h + radius)
        # For large selections use a finer second pyramid level without a full-frame warp.
        fw, fh = self.grey.shape[1], self.grey.shape[0]
        fx, fy = fw / w, fh / h
        target2 = _grey(
            rgb[ya:yb, xa:xb], max(fw, round((xb - xa) * fx)), max(fh, round((yb - ya) * fy))
        )
        a, b = _blur(self.grey, 1.1), _blur(target2, 1.1)
        refined = cv.matchTemplate(b, a, cv.TM_CCOEFF_NORMED)
        _, quality, _, (tx, ty) = cv.minMaxLoc(refined)
        nx, ny = min(iw - w, max(0, xa + round(tx / fx))), min(ih - h, max(0, ya + round(ty / fy)))
        if abs(nx - base.x) <= 1 and abs(ny - base.y) <= 1 and center >= peak - 0.005:
            nx, ny = base.x, base.y
        dx, dy = nx - base.x, ny - base.y
        confidence = min(1.0, max(quality, peak))
        issue, note = "", ""
        # A match at the search limit can be a small visible fragment of an absent object.
        if confidence < 0.50 or (max(abs(dx) / rx, abs(dy) / ry) >= 0.99 and confidence < 0.92):
            issue = "未能可靠对齐"
        elif dist > max(5, min(tw, th) * 0.13):
            r = max(3, round(min(tw, th) * 0.09))
            response[max(0, my - r) : my + r + 1, max(0, mx - r) : mx + r + 1] = -2
            alt = cv.minMaxLoc(response)[1]
            if peak - alt < 0.010 and center < peak - 0.007:
                issue = "有多个相似位置"
        if confidence < 0.73:
            note = "请核对对齐位置"
        return Match(Box(nx, ny, w, h), dx, dy, confidence, note, issue)
