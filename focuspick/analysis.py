"""One comparison run. Independent of the UI, with explicit failure and tie states."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Callable

import cv2 as cv
import numpy as np

from .align import Box, Match, RegionMatcher, search_window
from .detail import InvalidRegion, Reading, detail
from .mtf import slanted_edge
from .photos import Frame, PhotoCache, PhotoError, error_text, reduced, stamp


@dataclass(frozen=True)
class Request:
    keys: tuple[str, ...]
    reference: str
    version: tuple[int, int]
    area: Box
    size: tuple[int, int]
    align: bool = True
    mtf: bool = False
    manual: dict[str, Box] = field(default_factory=dict)

    def measurement(self):
        return self.reference, self.version, self.area, self.size, self.align, self.mtf


@dataclass(eq=False)
class Result:
    key: str
    size: tuple[int, int] | None = None
    version: tuple[int, int] | None = None
    match: Match | None = None
    reading: Reading | None = None
    thumb: np.ndarray | None = None
    patch: np.ndarray | None = None
    notes: str = ""
    error: str = ""
    rank: int = 0
    relative: float = 0.0

    @property
    def ok(self):
        return self.reading is not None and not self.error

    @property
    def box(self):
        return self.match.box if self.match else None

    @property
    def value(self):
        return self.reading.value if self.reading else 0.0

    @property
    def offset(self):
        m = self.match
        if m and (m.dx or m.dy):
            return f"偏移 {m.dx:+d}, {m.dy:+d} px"
        return "原位置"


@dataclass(eq=False)
class Ranking:
    request: Request
    results: list[Result]
    valid: list[Result]
    by_key: dict[str, Result]

    @property
    def best(self):
        return self.valid[0] if len(self.valid) > 1 else None

    @property
    def gap(self):
        return 100 - self.valid[1].relative if self.best else None

    @property
    def close(self):
        return self.best is not None and self.gap < 3.0

    @property
    def brightness_differs(self):
        if not self.best:
            return False
        a, b = (v.reading.brightness for v in self.valid[:2])
        if a is None or b is None:
            return False
        # Avoid a relative warning for small changes in dark shadows.
        return abs(a - b) >= max(16.0, 0.25 * min(a, b))

    @property
    def skipped(self):
        return len(self.results) - len(self.valid)


def rank(request, rows):
    valid = sorted((v for v in rows if v.ok), key=lambda v: -v.value)
    for i, v in enumerate(valid):
        v.rank = i + 1
        v.relative = 100 * v.value / valid[0].value
    ordered = valid + [r for r in rows if not r.ok]
    return Ranking(request, ordered, valid, {r.key: r for r in ordered})


class Canceled(Exception):
    pass


class Analyzer:
    def __init__(self, req: Request, reference: Frame | None):
        self.req = req
        if reference is not None and (
            reference.key != req.reference
            or req.version != reference.version
            or req.size != reference.size
        ):
            raise PhotoError("框选照片已变化，请重新打开并框选")
        if not req.area.valid(req.size, 48 if req.mtf else 16):
            raise InvalidRegion("斜边选区至少 48 × 48 像素" if req.mtf else "选区至少 16 × 16 像素")
        self.matcher = (
            RegionMatcher(reference.rgb, req.area) if req.align and reference is not None else None
        )

    def window(self, key, size):
        req = self.req
        area = req.manual.get(key) or req.area.scale(req.size, size)
        if not area.valid(size):
            return None
        if req.align and key not in req.manual and key != req.reference:
            return search_window(size, area)
        return area

    def measure(self, frame: Frame, check=None, patch_limit=0) -> Result:
        r = Result(frame.key, frame.size, frame.version)
        req = self.req
        notes = []
        try:
            w, h = frame.size
            sw, sh = req.size
            if abs((w / h) / (sw / sh) - 1.0) > 0.015:
                raise InvalidRegion("照片宽高比不同")
            if req.mtf and frame.size != req.size:
                raise InvalidRegion("斜边比较需要相同分辨率")
            base = req.area.scale(req.size, frame.size)
            if not base.valid(frame.size):
                raise InvalidRegion("对应区域太小")
            if frame.key in req.manual:
                m = req.manual[frame.key]
                if not m.valid(frame.size) or (m.w, m.h) != (base.w, base.h):
                    raise InvalidRegion("手动位置无效")
                r.match = Match(m, m.x - base.x, m.y - base.y, note="手动定位")
            elif req.align and frame.key != req.reference:
                if self.matcher is None:
                    raise InvalidRegion("缺少框选基准")
                match = self.matcher.match(frame.rgb, frame.local(base), frame.size)
                r.match = replace(match, box=match.box.shift(*frame.origin))
            else:
                r.match = Match(base)
            region = frame.local(r.box).crop(frame.rgb)
            if region.shape[1::-1] != (r.box.w, r.box.h):
                raise InvalidRegion("读取选区不完整")
            r.thumb = reduced(region)
            if r.match.failure:
                raise InvalidRegion(r.match.failure)
            if r.match.note:
                notes.append(r.match.note)
            if check:
                check()
            if region.nbytes <= patch_limit:
                r.patch = r.thumb if r.thumb.shape == region.shape else region.copy()
            if frame.size != req.size:
                notes.append("已匹配参考分辨率")
                if region.shape[1::-1] != (req.area.w, req.area.h):
                    flag = cv.INTER_AREA if base.w > req.area.w else cv.INTER_CUBIC
                    region = cv.resize(region, (req.area.w, req.area.h), interpolation=flag)
            reading = slanted_edge(region) if req.mtf else detail(region, check)
            if reading.value <= 0 or not math.isfinite(reading.value):
                raise InvalidRegion("无法可靠评分")
            if reading.note:
                notes.append(reading.note)
            r.reading = reading
            r.notes = "，".join(notes)
        except InvalidRegion as exc:
            r.error = str(exc)
        return r


def analyze(
    request: Request,
    cache: PhotoCache,
    progress: Callable | None = None,
    check: Callable | None = None,
    previous: Ranking | None = None,
) -> Ranking:
    def check_run():
        if check:
            check()

    check_run()
    if previous and (
        previous.request.measurement() != request.measurement()
        or stamp(request.reference) != request.version
    ):
        previous = None
    # A manual change, removal or addition need not trigger another RAW development
    # pass for unmodified frames. Re-read file metadata even when a result can be kept.
    anchor = None
    if not previous:
        anchor = cache.load(request.reference)
    engine = Analyzer(request, anchor)
    results = []
    patch_budget = 48 * 1024 * 1024
    for idx, key in enumerate(request.keys):
        check_run()
        prior = previous.by_key.get(key) if previous else None
        try:
            if (
                prior
                and prior.version is not None
                and previous.request.manual.get(key) == request.manual.get(key)
                and stamp(key) == prior.version
            ):
                row = replace(prior, rank=0, relative=0.0)
            else:
                if anchor is None and request.align and key not in request.manual:
                    anchor = cache.load(request.reference)
                    engine = Analyzer(request, anchor)
                if anchor is not None and key == request.reference:
                    item = anchor
                else:
                    item = cache.sample(key, lambda size, k=key: engine.window(k, size))
                check_run()
                row = engine.measure(item, check_run, min(2 * 1024 * 1024, patch_budget))
                del item
        except Canceled:
            raise
        except Exception as exc:
            row = Result(key, error=error_text(exc))
        if row.patch is not None:
            if row.ok and row.patch.nbytes <= patch_budget:
                patch_budget -= row.patch.nbytes
            else:
                row.patch = None
        results.append(row)
        if progress:
            progress(idx + 1, len(request.keys), row)
    check_run()
    if stamp(request.reference) != request.version:
        raise PhotoError("分析期间框选照片已改变，请重新分析")
    return rank(request, results)
