"""Optional validation on separately obtained Lytro Multi-focus Dataset photos.
M. Nejati, S. Samavi & S. Shirani (2015), doi:10.1016/j.inffus.2014.10.004
The rectangles in these files were marked by visual inspection, not supplied by the authors.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2

from focuspick.analysis import Box, Request, analyze
from focuspick.photos import PhotoCache

cv2.setNumThreads(2)


def run(folder, count, align=True, verbose=False):
    filename = "lytro.json" if count == 2 else "lytro3.json"
    folder = folder if count == 2 else folder / "Triple Series"
    samples = json.loads(Path(__file__).with_name(filename).read_text("utf-8"))
    score = 0
    cases = 0
    failures = 0
    for idx, regions in enumerate(samples, 1):
        cache = PhotoCache()
        keys = tuple(str(folder / f"lytro-{idx:02d}-{c}.jpg") for c in "ABC"[:count])
        for i, roi in enumerate(regions):
            for j, key in enumerate(keys):
                img = cache.load(key)
                req = Request(keys, key, img.version, Box(*roi), img.size, align)
                ranking = analyze(req, cache)
                cases += 1
                if ranking.best and ranking.best.key == keys[i]:
                    score += 1
                if ranking.skipped:
                    failures += 1
                if verbose or ranking.skipped or not ranking.best or ranking.best.key != keys[i]:
                    print(
                        idx,
                        "expected",
                        "ABC"[i],
                        "reference",
                        "ABC"[j],
                        [
                            (Path(r.key).stem[-1], round(r.value, 3), r.offset, r.error)
                            for r in ranking.results
                        ],
                    )
    print(
        f"Set size {count}, align {align}, correct {score}/{cases}, groups with skipped files {failures}"
    )
    return score, cases, failures


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    passed = True
    for n in (2, 3):
        for aligned in (True, False):
            ok, total, skipped = run(folder, n, aligned, "--show" in sys.argv)
            passed &= ok == total and skipped == 0
    sys.exit(0 if passed else 1)
