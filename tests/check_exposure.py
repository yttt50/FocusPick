"""Measure slight defocus at different brightness levels on two public photo sets.

The decoded sharp frame is always the source for *both* versions. Blur before
quantisation and JPEG encoding. Fix the box to isolate the scoring function.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from focuspick.align import Box
from focuspick.detail import detail
from focuspick.photos import decode
from tests.check_perturbations import jpeg, rgb


def patches(lytro, mffw):
    def marked(filename):
        return json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8"))

    for group, folder, filename in [
        ("lytro-pair", lytro, "lytro.json"),
        ("lytro-triple", lytro / "Triple Series", "lytro3.json"),
        ("mffw", mffw, "mffw.json"),
    ]:
        for i, group_boxes in enumerate(marked(filename), 1):
            for j, xywh in enumerate(group_boxes):
                if group == "mffw":
                    path = folder / ("near", "far")[j] / f"{i}.jpg"
                else:
                    path = folder / f"lytro-{i:02d}-{'ABC'[j]}.jpg"
                yield group, path, Box(*xywh)


def run(lytro, mffw):
    results = defaultdict(list)
    for group, path, box in patches(lytro, mffw):
        frame = decode(str(path)).astype("float32")

        def measure(data):
            return detail(box.crop(jpeg(rgb(data), 93))).value

        same = measure(frame)
        darker = measure(0.85 * frame)
        for sigma in (0.3, 0.4, 0.5, 0.6, 0.8):
            soft = measure(cv.GaussianBlur(frame, (0, 0), sigma))
            for gain, sharp in ((1, same), (0.85, darker)):
                gap = 100 * (sharp - soft) / max(sharp, soft)
                results[group, gain, sigma].append(gap)
    passed = True
    for (group, gain, sigma), values in sorted(results.items()):
        x = np.array(values)
        print(
            f"{group:13} gain={gain:.2f} sigma={sigma} "
            f"sharp={np.sum(x > 0):2}/{x.size} close={np.sum(abs(x) < 3):2} "
            f"min={np.min(x):.3f} median={np.median(x):.3f}"
        )
        # At 0.3 pixels rounding and recompression can outweigh the actual difference.
        # Require a close-call warning at that limit; no specific winner is expected.
        passed &= bool(np.all(np.abs(x) < 3) if sigma == 0.3 else np.all(x > 0))
    return passed


if __name__ == "__main__":
    cv.setNumThreads(2)
    sys.exit(0 if run(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
