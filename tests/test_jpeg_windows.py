from dataclasses import replace

import cv2 as cv
import numpy as np
import pytest
from PIL import Image

from focuspick.align import Box
from focuspick.analysis import Request, analyze
from focuspick.photos import DEMO, PhotoCache, decode, stamp


@pytest.fixture(scope="module")
def original():
    return decode(DEMO[3])


@pytest.mark.parametrize("orientation", range(1, 9))
@pytest.mark.parametrize("subsampling,progressive", [(0, False), (1, True), (2, False), (2, True)])
def test_window_equivalence(tmp_path, original, orientation, subsampling, progressive):
    path = str(tmp_path / f"场景 {orientation}.jpg")
    exif = Image.Exif()
    exif[274] = orientation
    Image.fromarray(original[:385, :615]).save(
        path, quality=89, exif=exif, subsampling=subsampling, progressive=progressive
    )
    cache = PhotoCache()
    full = decode(path)
    size = full.shape[1::-1]
    w, h = size
    for area in (
        Box(0, 0, 78, 61),
        Box(197, 119, 131, 118),
        Box(w - 69, h - 77, 69, 77),
        Box(w - 151, 0, 151, 56),
        Box(0, h - 91, 123, 91),
    ):
        frame = cache.sample(path, lambda sz, roi=area: roi)
        assert frame.source_size == size and frame.origin == (area.x, area.y)
        assert np.array_equal(frame.rgb, area.crop(full))
        assert frame.rgb.flags.c_contiguous
        assert frame.local(area) == Box(0, 0, area.w, area.h)
        assert not cache.items
    entire = cache.load(path)
    assert entire.size == size and entire.origin == (0, 0) and np.array_equal(entire.rgb, full)


@pytest.mark.parametrize("orientation", [1, 6, 7, 8])
def test_registration_and_region_scores_equal_full_decode(tmp_path, orientation):
    files = tuple(str(tmp_path / f"{n}.jpg") for n in range(4))
    transforms = {
        1: lambda a: a,
        6: lambda a: cv.rotate(a, cv.ROTATE_90_COUNTERCLOCKWISE),
        7: lambda a: cv.flip(a.transpose((1, 0, 2)), -1),
        8: lambda a: cv.rotate(a, cv.ROTATE_90_CLOCKWISE),
    }
    for i, key in enumerate(files):
        exif = Image.Exif()
        exif[274] = orientation
        Image.fromarray(transforms[orientation](decode(DEMO[i]))).save(key, quality=91, exif=exif)
    all_loaded = PhotoCache()
    for path in files:
        all_loaded.load(path)
    req = Request(files, files[0], stamp(files[0]), Box(422, 190, 170, 150), (1280, 1024))
    for request in [
        req,
        replace(req, align=False),
        replace(req, manual={files[-1]: Box(429, 196, 170, 150)}),
    ]:
        full = analyze(request, all_loaded)
        cache = PhotoCache()
        partial = analyze(request, cache)
        assert list(cache.items.keys()) == [files[0]]
        assert full.best.key == partial.best.key == files[-1]
        for a, b in zip(full.results, partial.results):
            assert a.key == b.key and a.box == b.box and a.offset == b.offset
            assert a.value == pytest.approx(b.value, abs=1.0e-6)
            assert np.array_equal(a.patch, b.patch)
            assert np.array_equal(b.patch, b.box.crop(all_loaded.load(b.key).rgb))


def test_fallback_for_non_jpeg_payload(tmp_path, original):
    path = str(tmp_path / "wrong-extension.jpg")
    Image.fromarray(original[:200, :320]).save(path, format="PNG")
    frame = PhotoCache().sample(path, lambda size: Box(32, 36, 120, 60))
    assert frame.origin == (0, 0) and frame.rgb.shape[:2] == (200, 320)
