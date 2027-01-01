"""A small, transparent slanted-edge MTF50 estimator for a single clean test-chart edge.

Straight line fit, 4x normal-distance bins, centered derivative and Hamming taper.
It assumes sRGB and is intended for comparing similar captures, not ISO certification.
"""

from __future__ import annotations

import math

import cv2 as cv
import numpy as np

from .detail import InvalidRegion, Reading

_grey = np.arange(256, dtype=np.float32) / 255
_LINEAR = np.where(_grey <= 0.04045, _grey / 12.92, ((_grey + 0.055) / 1.055) ** 2.4).astype(
    np.float32
)


def _edge_positions(a):
    """Locate the half-height crossing on each scan line and reject outliers."""
    h, w = a.shape
    detect = cv.GaussianBlur(a, (0, 0), 1.1)
    side = max(4, min(w // 7, 20))
    dark, light = (np.median(v, axis=1) for v in (detect[:, :side], detect[:, -side:]))
    if np.median(light - dark) < 0:
        detect = -detect
        dark, light = -dark, -light
    delta = np.median(light - dark)
    if delta < 0.045:
        raise InvalidRegion("边缘对比度不足，请只框一条斜边")
    mid = (dark + light) * 0.5
    cross = (detect[:, 1:] >= mid[:, None]) & (detect[:, :-1] < mid[:, None])
    ii = np.arange(h)
    keep = (light - dark > 0.45 * delta) & (cross.sum(1) == 1)
    if keep.mean() < 0.85:
        raise InvalidRegion("需要一条贯穿选区的干净斜边")
    jj = np.argmax(cross, axis=1)
    left, right = detect[ii, jj], detect[ii, jj + 1]
    loc = jj + np.clip((mid - left) / np.maximum(1.0e-6, right - left), 0.0, 1.0)
    for _ in range(3):
        if keep.mean() < 0.80:
            raise InvalidRegion("边缘弯曲或干扰过多")
        m, c = np.polyfit(ii[keep], loc[keep], 1)
        residual = np.abs(loc - (m * ii + c))
        keep &= residual < max(0.45, min(1.8, 4 * np.median(residual[keep])))
    if keep.mean() < 0.80 or np.median(residual[keep]) > 0.58:
        raise InvalidRegion("边缘不够平直")
    angle = abs(math.degrees(math.atan(m)))
    if not 2.0 <= angle <= 15.0 or abs(m) * h < 2:
        raise InvalidRegion("倾角不合适，建议偏离水平或垂直 3°–7°")
    if max(np.std(dark[keep]), np.std(light[keep])) > delta * 0.16:
        raise InvalidRegion("边缘两侧应为均匀色块")
    return ii[keep], m * ii[keep] + c, float(m), angle, float(delta)


def slanted_edge(rgb) -> Reading:
    h, w = rgb.shape[:2]
    if min(w, h) < 48:
        raise InvalidRegion("斜边选区至少 48 × 48 像素")
    if max(w, h) > 4096 or w * h > 6_000_000:
        raise InvalidRegion("请缩小选区，仅保留一条斜边")
    a = (
        cv.transform(_LINEAR[rgb], np.float32([[0.2126, 0.7152, 0.0722]]))
        if rgb.ndim == 3
        else _LINEAR[rgb]
    )
    # Turn predominantly horizontal edges so that each row should cross the edge once.
    d = max(4, min(w, h) // 10)
    across = np.median(np.abs(a[:, :d].mean(axis=1) - a[:, -d:].mean(axis=1)))
    down = np.median(np.abs(a[:d].mean(axis=0) - a[-d:].mean(axis=0)))
    if down > across:
        a = np.ascontiguousarray(a.T)
    h, w = a.shape
    indices, fit, m, angle, delta = _edge_positions(a)
    norm = math.hypot(1, m)
    radius = min(60, math.floor(min(fit.min(), w - 1 - fit.max()) / norm) - 1)
    if radius < 12:
        raise InvalidRegion("请把斜边放在框中央并留出两侧空白")
    # Average many differently phased edge samples in bins normal to the fitted edge.
    k = 4
    n = radius * k * 2
    j = np.floor(fit).astype(int)[:, None] + np.arange(-radius - 5, radius + 7)
    ii = np.broadcast_to(indices[:, None], j.shape)
    b = np.floor((j - fit[:, None]) * k / norm + n / 2).astype(int)
    valid = (b >= 0) & (b < n) & (j >= 0) & (j < w)
    bins = b[valid]
    weights = np.bincount(bins, minlength=n)
    if np.mean(weights == 0) > 0.015 or min(weights[n // 2 - 12 : n // 2 + 12]) < 1:
        raise InvalidRegion("取样不足，请沿斜边拉长选框")
    esf = np.bincount(bins, weights=a[ii[valid], j[valid]], minlength=n) / np.maximum(weights, 1)
    if not weights.all():
        good = np.flatnonzero(weights)
        esf = np.interp(np.arange(n), good, esf[good])
    if abs(esf[-8:].mean() - esf[:8].mean()) < 0.68 * delta:
        raise InvalidRegion("边缘过宽或受到干扰，请调整选区")
    lsf = (esf[2:] - esf[:-2]) * 0.5
    tapered = lsf * np.hamming(len(lsf))
    f = np.fft.rfftfreq(4096, 1 / k)
    magnitude = np.abs(np.fft.rfft(tapered, 4096))
    if magnitude[0] < 1.0e-4:
        raise InvalidRegion("无法测量边缘")
    mtf = magnitude / magnitude[0]
    # Correct the attenuation of a two-sample central difference.
    mtf /= np.maximum(0.25, np.sinc(2 * f / k))
    crosses = np.flatnonzero((mtf <= 0.5) & (f <= 1.0))
    if not len(crosses):
        raise InvalidRegion("未找到可靠的 MTF50 交点")
    hi = int(crosses[0])
    t = (0.5 - mtf[hi - 1]) / (mtf[hi] - mtf[hi - 1])
    value = float(f[hi - 1] + t * (f[hi] - f[hi - 1]))
    warnings = []
    if value > 0.50:
        warnings.append("超过奈奎斯特频率")
    if (a <= 0.0004).mean() > 0.01 or (a >= 0.993).mean() > 0.01:
        warnings.append("两侧可能有剪切")
    if np.max(mtf[f < 0.5]) > 1.10:
        warnings.append("可能有锐化")
    samples = np.interp(np.linspace(0, 1, 201), f, mtf)
    return Reading(
        value=value,
        contrast=delta * 255,
        note="，".join(warnings),
        angle=angle,
        curve=tuple(float(v) for v in samples),
    )
