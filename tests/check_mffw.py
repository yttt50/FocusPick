"""Optional 13-pair MFFW subset. Coordinates were marked visually on both files before testing.
The first box of each pair is expected to be sharper in near, the second in far.
These are file labels from the mirror, not inferences about scene geometry.
"""

import json
import sys
from pathlib import Path

import cv2 as cv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from focuspick.align import Box
from focuspick.analysis import Request, analyze
from focuspick.photos import PhotoCache

cv.setNumThreads(2)


def run(root, align, verbose=False):
    labels = json.loads(Path(__file__).with_name("mffw.json").read_text(encoding="utf-8"))
    counts = {"correct": 0, "wrong": 0, "declined": 0}
    for index, pair in enumerate(labels, 1):
        keys = tuple(str(root / dist / f"{index}.jpg") for dist in ["near", "far"])
        cache = PhotoCache()
        for expected, xywh in enumerate(pair):
            for ref, key in enumerate(keys):
                frame = cache.load(key)
                result = analyze(
                    Request(keys, key, frame.version, Box(*xywh), frame.size, align), cache
                )
                status = (
                    "declined"
                    if result.best is None
                    else ("correct" if result.best.key == keys[expected] else "wrong")
                )
                counts[status] += 1
                if verbose or status != "correct":
                    print(
                        index,
                        expected,
                        ref,
                        status,
                        [
                            (
                                Path(k).parent.name,
                                round(r.value, 3),
                                r.offset,
                                r.error,
                                round(r.match.confidence or 0, 2) if r.match else "-",
                            )
                            for k, r in result.by_key.items()
                        ],
                    )
    print("MFFW", "auto" if align else "fixed", counts)
    return counts


if __name__ == "__main__":
    passed = True
    for auto in [True, False]:
        counts = run(Path(sys.argv[1]), auto, "--show" in sys.argv)
        passed &= counts["wrong"] == 0 and counts["declined"] == 0
    sys.exit(0 if passed else 1)
