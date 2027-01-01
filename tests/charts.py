import math

import numpy as np


def edge(
    sigma=1.0,
    angle=5.0,
    flip=False,
    horizontal=False,
    wh=(184, 240),
    noise=0.0,
    shift=0.125,
    gamma=True,
):
    """Continuous ideal edge convolved by a Gaussian PSF. No sensor integration."""
    w, h = wh
    y, x = np.indices((h, w))
    a = math.radians(angle)
    normal = (x - w / 2 + shift) * math.cos(a) - (y - h / 2) * math.sin(a)
    q = np.vectorize(math.erf)(normal / (sigma * math.sqrt(2)))
    a = 0.43 + (-0.25 if flip else 0.25) * q
    if gamma:
        a = 1.055 * a ** (1 / 2.4) - 0.055
    a = np.clip(
        np.rint(a * 255 + np.random.default_rng(471).normal(0, noise, q.shape)), 0, 255
    ).astype("uint8")
    return np.repeat((a.T if horizontal else a)[:, :, None], 3, axis=2)


def ideal50(sigma):
    return math.sqrt(math.log(2)) / (math.sqrt(2) * math.pi * sigma)
