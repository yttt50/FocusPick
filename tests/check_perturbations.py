"""Deterministic robustness checks on the 40 initially labelled Lytro pairs' ROIs.

This is a regression suite, not a blind accuracy estimate. Expected degradation
includes either a lower score or explicitly declining an unmeasurable patch.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from focuspick.align import Box, RegionMatcher
from focuspick.detail import InvalidRegion, detail
from focuspick.photos import decode


def score(im):
    try:
        return detail(im).value
    except InvalidRegion:
        return 0.0


def rgb(data):
    return np.clip(np.rint(data), 0, 255).astype("uint8")


def jpeg(data, quality):
    ok, buf = cv.imencode(
        ".jpg", cv.cvtColor(data, cv.COLOR_RGB2BGR), [cv.IMWRITE_JPEG_QUALITY, quality]
    )
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return cv.imdecode(buf, cv.IMREAD_COLOR_RGB)


def run(folder):
    labels = json.loads(Path(__file__).with_name("lytro.json").read_text("utf-8"))
    results = defaultdict(list)
    for idx, pair in enumerate(labels, 1):
        for which, rect in enumerate(pair):
            name = f"lytro-{idx:02d}-{'AB'[which]}.jpg"
            frame = decode(str(folder / name))
            box = Box(*rect)
            q = box.crop(frame)
            pixels = q.astype("float32")
            rng = np.random.default_rng(100 * idx + which)

            def blur(sigma):
                return cv.GaussianBlur(pixels, (0, 0), sigma)

            def record(case, success):
                results[case].append((success, name))

            base = score(q)
            record(
                "defocus series",
                base > score(rgb(blur(0.7))) > score(rgb(blur(1.4))) > score(rgb(blur(2.4))),
            )
            record("exposure", score(rgb(pixels * 0.65 + 15)) > score(rgb(blur(1.1))))
            record("JPEG", score(jpeg(q, 72)) > score(jpeg(rgb(blur(1.2)), 95)))
            record("motion", base > score(rgb(cv.blur(pixels, (5, 1)))))
            for s in (4, 10, 18, 25):
                n = rng.normal(0, s, (*pixels.shape[:2], 1)).astype("float32")
                grain = cv.GaussianBlur(n[:, :, 0], (0, 0), 0.88)[:, :, None]
                noisy = rgb(blur(1.4) + n)
                record(f"noise {s}", base > score(noisy))
                record(f"noise JPEG {s}", base > score(jpeg(noisy, 93)))
                record(f"correlated grain JPEG {s}", base > score(jpeg(rgb(blur(1.4) + grain), 86)))
            size = frame.shape[1::-1]
            for dx, dy in [(-12, -15), (30, 18), (-3, 4)]:
                if box.shift(dx, dy).valid(size):
                    matrix = np.float32([[1, 0, dx], [0, 1, dy]])
                    shift = cv.warpAffine(frame, matrix, size, borderMode=cv.BORDER_REFLECT)
                    shift = cv.GaussianBlur(shift, (0, 0), 1.4)
                    m = RegionMatcher(frame, box).match(shift, box)
                    record("shift", not m.failure and max(abs(m.dx - dx), abs(m.dy - dy)) <= 1)
    for kind, rows in results.items():
        print(
            kind, sum(ok for ok, _ in rows), "/", len(rows), [name for ok, name in rows if not ok]
        )
    return all(ok for rows in results.values() for ok, _ in rows)


if __name__ == "__main__":
    cv.setNumThreads(2)
    sys.exit(0 if run(Path(sys.argv[1])) else 1)
