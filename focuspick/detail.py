"""Relative sharpness for natural photographs. All filters stay inside the chosen ROI."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Callable

import cv2 as cv
import numpy as np


class InvalidRegion(ValueError):
    """The input does not support a meaningful measurement."""


@dataclass(frozen=True)
class Reading:
    value: float
    noise: float = 0
    contrast: float = 0
    note: str = ""
    angle: float | None = None
    curve: tuple[float, ...] = ()
    brightness: float | None = None


def _gk(sigma, radius):
    return cv.getGaussianKernel(2 * radius + 1, sigma, cv.CV_32F).ravel()


_FINE, _MID, _WIDE = _gk(0.65, 2), _gk(1.55, 5), _gk(3.2, 10)
_SECOND = np.float32([1, -2, 1])
_BORDER = cv.BORDER_REFLECT_101


def _energies(x):
    """Squared RMS responses before subtracting the predicted white noise floor."""

    def smooth(k):
        return cv.sepFilter2D(x, cv.CV_32F, k, k, borderType=_BORDER)

    def gradient(t):
        sx = cv.Sobel(t, cv.CV_32F, 1, 0, ksize=3, scale=1 / 8, borderType=_BORDER)
        sy = cv.Sobel(t, cv.CV_32F, 0, 1, ksize=3, scale=1 / 8, borderType=_BORDER)
        return sx * sx + sy * sy

    fine = smooth(_FINE)
    mid = smooth(_MID)
    wide = smooth(_WIDE)
    fine_g = gradient(fine)
    mid_g = gradient(mid)
    band = fine - mid
    energies = np.array(
        (
            cv.sumElems(fine_g)[0],
            cv.sumElems(mid_g)[0],
            cv.norm(band, cv.NORM_L2SQR),
            cv.norm(mid, wide, cv.NORM_L2SQR),
            cv.norm(wide, cv.NORM_L2SQR),
        )
    )
    # Spatially correlated sensor grain survives smoothing. Estimate the diffuse
    # part of gradient energy with the median of a squared Rayleigh magnitude,
    # and of bandpass energy with the median absolute Gaussian response.
    step = max(1, x.size // 18000)

    def med(a):
        return float(np.median(a.ravel()[::step]))

    floor = np.array(
        [med(fine_g) / 0.693147, med(mid_g) / 0.693147, (med(abs(band)) / 0.67449) ** 2]
    )
    values = band.ravel()[::step]
    sq = values * values
    kurtosis = float(np.mean(sq * sq)) / max(1.0e-12, float(np.mean(sq)) ** 2)
    return energies, floor, kurtosis


def _noise_gains():
    impulse = np.zeros((41, 41), dtype=np.float32)
    impulse[20, 20] = 1.0
    return _energies(impulse)[0]


_GAINS = _noise_gains()


def _summarize(a: np.ndarray):
    # A separable second difference is nearly zero on regular edges and gradients.
    # Its standard deviation on white noise is 6 times the original standard deviation.
    high = cv.sepFilter2D(a, cv.CV_32F, _SECOND, _SECOND, borderType=_BORDER)
    samples = np.abs(high[1:-1, 1:-1]).ravel()
    if len(samples) > 180000:
        samples = samples[:: max(1, len(samples) // 140000)]
    noise = float(np.median(samples, overwrite_input=True)) / (6 * 0.67448975)
    mu, sd = (float(v[0, 0]) for v in cv.meanStdDev(a))
    powers, floor, kurtosis = _energies(a)
    e = powers / a.size
    texture = max(0.0, e[4] - mu * mu)
    diffuse = floor / np.maximum(1.0e-8, e[:3])
    clean = np.maximum(0.0, e[:4] - _GAINS[:4] * (noise**2) * 1.06)
    return np.array(
        [
            mu,
            sd * sd + mu * mu,
            noise * noise,
            texture + mu * mu,
            *clean,
            *np.clip(diffuse, 0.0, 1.3),
            min(kurtosis, 20.0),
        ],
        dtype=float,
    )


def detail(rgb: np.ndarray, check: Callable[[], None] | None = None) -> Reading:
    """Evaluate all original pixels in tiles, with memory independent of the image size."""
    h, w = rgb.shape[:2]
    if min(w, h) < 16:
        raise InvalidRegion("选区太小，至少 16 × 16 像素")
    # Distribute the remainder so even a final tile has enough samples for robust statistics.
    tiles = np.zeros(12)
    for row in np.array_split(rgb, (h + 767) // 768, axis=0):
        for block in np.array_split(row, (w + 767) // 768, axis=1):
            if check:
                check()
            a = cv.cvtColor(block, cv.COLOR_RGB2GRAY) if block.ndim == 3 else block
            tiles += _summarize(a) * a.size
    mu, raw2, noise2, base2, g0, g1, band1, band2, d0, d1, d2, kurtosis = tiles / (w * h)
    contrast = sqrt(max(0.0, raw2 - mu * mu - noise2))
    stable = sqrt(max(0.0, base2 - mu * mu - _GAINS[4] * noise2))
    noise = sqrt(noise2)
    fine, mid, hi, lo = (sqrt(max(0.0, v)) for v in (g0, g1, band1, band2))
    diffuse = float(np.clip(0.5 * d0 + 0.2 * d1 + 0.3 * d2, 0.0, 1.0))
    if (
        contrast < 1.5
        or (stable < 1.0 and mid < 0.28)
        or hi + lo < 0.26
        or (diffuse > 0.85 and mid < 0.68 and fine < 1.8 and contrast < 14)
        or (
            diffuse > 0.92
            and 2.55 < kurtosis < 3.55
            and (stable < 0.51 * contrast or contrast < 4.2)
        )
        or (fine < 0.085 and mid < 0.085)
        or (noise > 3 and contrast < 0.5 * noise)
    ):
        raise InvalidRegion("选区缺少有效纹理")
    # A common intensity gain multiplies all gradients, bands and contrast by
    # the same factor. Scale the regularizers by the low-pass RMS brightness so
    # that the score is invariant to that gain above the dark-patch floor.
    # Keep some contrast sensitivity: defocus also flattens local contrast.
    gain = max(0.125, sqrt(max(0.0, base2)) / 128.0)
    scale = (contrast + 5.0 * gain) ** 0.82 * (40.0 * gain) ** 0.18
    edge = (0.70 * fine + 0.30 * mid) / scale
    band = (0.72 * hi + 0.28 * lo) / scale
    ratio = np.clip((fine + 0.08 * gain) / (mid + 0.08 * gain), 0.85, 4.0)
    strength = 100 * (edge**0.62) * (band**0.38) * (ratio**0.18)
    strength /= 1 + 0.42 * (noise / (contrast + 4.0 * gain)) ** 1.45
    # Regular sine/line targets have a bounded response with low kurtosis.
    # Do not mistake their dense, non-Gaussian texture for random grain.
    diffuse *= float(np.clip((kurtosis - 2.3) / 0.6, 0.0, 1.0))
    strength *= sqrt(1.0 - 0.86 * diffuse**1.5)
    messages = []
    if contrast < 6 or stable < 2:
        messages.append("纹理较弱")
    if noise >= max(5, contrast * 0.32) or diffuse > 0.91:
        messages.append("高噪声或细密纹理")
    if min(w, h) < 36:
        messages.append("选区偏小")
    return Reading(float(strength), noise, contrast, "，".join(messages), brightness=float(mu))
